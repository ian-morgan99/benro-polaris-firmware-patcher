"""Prove the persistent live-view reader holds ONE stream and still delivers frames.

Why this exists (measured, not assumed)
---------------------------------------
Operator report on astro-v129 with a K-1 II attached: the camera screen repeatedly
flashes PCP and returns to the normal menu -- "clearly connecting and disconnecting".

Measured on 192.168.0.1, sampling :8080 at 4 Hz while /api/snapshot was polled once a
second: a full TCP open/close cycle every ~7-9 s (conns 0->2->4->0, a grab child
appearing and exiting with each). liveview_grab() opens the MJPEG stream, takes ONE
frame and closes; on the K-1 II each open puts the body into live view and each close
takes it out. The 70 s soak alongside it showed the body never left the USB bus
(cam=0183 at every sample) and pgphoto's pid never changed -- so this is live-view mode
toggling on the body, not a link fault.

An A/B with POLARIS_SNAP_REFRESH_AHEAD_SEC=0 did NOT reduce the churn (same ~7 s
cadence), which is why the fix is the connection pattern rather than the fetch schedule.
See docs/evidence/v129-liveview-churn-k1ii-20261209.md.

The source is MJPG-Streamer/0.2 serving multipart/x-mixed-replace -- a CONTINUOUS
broadcast. Verified on the head: three clients connected concurrently for 16 s each
received 3 complete frames apiece (76718/75270/75270 bytes, SOI==EOI in all three), so
holding one stream open does not starve the Alpaca or INDI paths.

What these tests assert, and why reading the source cannot
----------------------------------------------------------
"one connection, many frames" is a property of a live process talking to a live stream.
The existing fixture (test_snapshot_grab_does_not_block_httpd.py) serves exactly ONE
frame per connection, which is precisely the shape that made the old code reconnect per
frame -- so it cannot express this property at all. This file adds a broadcast source
that keeps a connection open and pushes successive frames, then asserts:

  * many polls -> exactly one accepted connection, and >=2 DISTINCT frames delivered
  * POLARIS_SNAP_STREAM=0 restores the old per-poll reconnect (so the knob is real)
  * polling stops -> the reader hangs up, so the body leaves live view instead of
    sitting in PCP forever
  * /api/snapshot/meta reports stream metrics, and ?kick=1 does not open a second
    connection while a reader is alive

Skips are loud: an unexecuted gate test is the #292/#299 failure mode this repo has been
bitten by twice. Offline-safe: everything runs on 127.0.0.1.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
ASTRO = REPO / "container" / "astro"
EMBED = ASTRO / "embed_webui.py"
WEBUI = ASTRO / "webui"
SOURCES = [
    ASTRO / "polaris-httpd.c",
    ASTRO / "polaris-link.c",
    ASTRO / "polaris-jog.c",
    ASTRO / "polaris-prog.c",
    ASTRO / "polaris-astro.c",
]

SOI = b"\xff\xd8\xff"
EOI = b"\xff\xd9"


def _frame(n: int) -> bytes:
    """A JPEG jpeg_frame_end() accepts, with a payload unique to `n`.

    Same shape as the sibling suite's helper: SOI, one DQT segment whose declared length
    matches the bytes that follow, then EOI. A bogus segment length makes
    jpeg_frame_end() return -1, which the reader treats as corruption and discards -- the
    test would then be measuring its own fixture instead of the server.
    """
    payload = bytes([(n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])
    return SOI + b"\xdb\x00\x05" + payload + EOI


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class BroadcastSource:
    """A stand-in for pgphoto's MJPEG stream that BROADCASTS like the real thing.

    The real source is MJPG-Streamer/0.2 on multipart/x-mixed-replace: one connection
    carries an unbounded sequence of frames. The sibling suite's fixture sends one frame
    per connection and closes, which is the shape that forced a reconnect per frame --
    so it cannot be used to prove a persistent reader works.

    Tracks connections accepted AND connections currently open, because "the reader hung
    up when polling stopped" is about the latter.
    """

    def __init__(self, port: int, interval_s: float = 0.25):
        self.port = port
        self.interval_s = interval_s
        self.connections = 0
        self.open_now = 0
        self.frames_sent = 0
        self._stop = threading.Event()
        self._lock = threading.Lock()
        try:
            self.srv = socket.socket()
            self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.srv.bind(("127.0.0.1", port))
            self.srv.listen(8)
            self.srv.settimeout(0.5)
        except OSError as exc:
            self.error = f"cannot bind 127.0.0.1:{port}: {exc}"
            self.srv = None
            return
        self.error = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                c, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with self._lock:
                self.connections += 1
                self.open_now += 1
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c):
        # Own thread per connection: inline handling would block accept() and a second
        # client could never connect, which is the property the head measurement relies on.
        try:
            c.settimeout(1.0)
            c.recv(4096)                       # read the request, then broadcast
            c.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace"
                      b";boundary=boundarydonotcross\r\n\r\n")
            n = 1
            while not self._stop.is_set():
                body = _frame(n)
                try:
                    c.sendall(b"--boundarydonotcross\r\nContent-Type: image/jpeg\r\n\r\n")
                    c.sendall(body)
                except OSError:
                    break                      # client hung up: that is the expected exit
                n += 1
                with self._lock:
                    self.frames_sent += 1
                time.sleep(self.interval_s)
        except OSError:
            pass
        finally:
            with self._lock:
                self.open_now -= 1
            try:
                c.close()
            except OSError:
                pass

    def close(self):
        self._stop.set()
        try:
            self.srv.close()
        except Exception:
            pass


class EmptyStreamSource:
    """A source that answers the GET with its 200 header and then closes: no frame.

    This is what pgphoto does on the head when live view is OFF -- measured as exactly
    280 bytes then EOF, headers-only. It matters because it is the state a reader spends
    most of its life in on a real head: nobody has opened live view, so every attempt
    fails fast.

    With a flat retry interval this becomes ~30 stream opens a minute, which is MORE PCP
    flashing than the one-shot path the persistent reader replaced -- the regression that
    was measured on 192.168.0.1 and is the reason a zero-frame exit now backs off
    exponentially. This class exists so that regression has a gate.
    """

    def __init__(self, port: int):
        self.port = port
        self.connections = 0
        self._stop = threading.Event()
        try:
            self.srv = socket.socket()
            self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.srv.bind(("127.0.0.1", port))
            self.srv.listen(8)
            self.srv.settimeout(0.5)
        except OSError as exc:
            self.error = f"cannot bind 127.0.0.1:{port}: {exc}"
            self.srv = None
            return
        self.error = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                c, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.connections += 1
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c):
        try:
            c.settimeout(1.0)
            c.recv(4096)
            # Headers only, then hang up -- byte-for-byte the shape measured on the head.
            c.sendall(b"HTTP/1.0 200 OK\r\nAccess-Control-Allow-Origin: *\r\n"
                      b"Server: MJPG-Streamer/0.2\r\nConnection: close\r\n"
                      b"Content-Type: multipart/x-mixed-replace;boundary=bdnc\r\n\r\n"
                      b"--bdnc\r\n")
        except OSError:
            pass
        finally:
            try:
                c.close()
            except OSError:
                pass

    def close(self):
        self._stop.set()
        try:
            self.srv.close()
        except Exception:
            pass


def _build(work: Path) -> tuple[Path, str | None]:
    """Return (binary_path, skip_reason). Never raises: the caller turns a reason into a
    skip so the gate says why rather than going quiet."""
    if shutil.which("gcc") is None:
        return work / "polaris-httpd", "gcc unavailable"
    embed = subprocess.run(
        [sys.executable, str(EMBED), str(WEBUI), str(work / "webui.h")],
        capture_output=True, text=True,
    )
    if embed.returncode != 0 or not (work / "webui.h").exists():
        return work / "polaris-httpd", "could not generate webui.h: " + \
            (embed.stderr or embed.stdout).strip()[-200:]
    binary = work / "polaris-httpd"
    build = subprocess.run(
        ["gcc", "-O0", "-I", str(work), "-o", str(binary)]
        + [str(p) for p in SOURCES] + ["-lm"],
        capture_output=True, text=True,
    )
    if build.returncode != 0:
        return binary, "polaris-httpd does not build on this host: " + \
            (build.stderr.strip().splitlines()[-1][:200] if build.stderr else "")
    return binary, None


def _start(binary: Path, port: int, work: Path, snap_jpg: Path,
           env: dict | None = None, mjpeg_port: int | None = None):
    astro = work / "astro"
    astro.mkdir(exist_ok=True)
    e = dict(os.environ)
    if env:
        e.update(env)
    argv = [str(binary), "--port", str(port), "--lat", "55.95", "--lon", "-3.19",
            "--astro", str(astro), "--mount-host", "127.0.0.1",
            "--snap-jpg", str(snap_jpg)]
    if mjpeg_port:
        argv += ["--mjpeg-port", str(mjpeg_port)]
    proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=e)
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return proc
        except OSError:
            if proc.poll() is not None:
                raise RuntimeError("polaris-httpd exited on startup")
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError("polaris-httpd never accepted a connection within 10 s")


def _get(port: int, path: str, timeout: float = 12.0):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.monotonic() - t0) * 1000.0


def _poll_until(port: int, path: str, want: int, tries: int, gap: float):
    """Poll and return the list of (status, elapsed_ms)."""
    out = []
    for _ in range(tries):
        out.append(_get(port, path))
        time.sleep(gap)
    return out


@pytest.fixture()
def broadcast_server(tmp_path):
    """polaris-httpd against a broadcasting MJPEG source."""
    work = tmp_path / "work"
    work.mkdir()
    binary, reason = _build(work)
    if reason:
        pytest.skip(f"NOT EXECUTED (gate for the live-view churn fix): {reason}")
    mjpeg = _free_port()
    src = BroadcastSource(mjpeg, interval_s=0.25)
    if src.error:
        pytest.skip(f"NOT EXECUTED: fake broadcast source {src.error}")
    port = _free_port()
    snap = work / "snap.jpg"
    proc = _start(binary, port, work, snap, mjpeg_port=mjpeg,
                  env={"POLARIS_SNAP_FRESH_SEC": "18",
                       "POLARIS_SNAP_STREAM": "1",
                       "POLARIS_SNAP_STREAM_IDLE_SEC": "3"})
    try:
        yield port, snap, src, proc
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        src.close()


def test_many_polls_use_one_stream_and_still_deliver_frames(broadcast_server):
    """The core property: N polls must cost ONE stream, and frames must keep landing.

    This is the direct assertion against the reported symptom. Before the fix every
    refresh opened and closed a connection -- ~7-9 s apart on the head -- and each
    transition toggled the K-1 II between live view (PCP) and its menu.
    """
    port, snap, src, proc = broadcast_server

    # Warm up so the first frame is on disk before the measured window.
    for _ in range(3):
        _get(port, "/api/snapshot")
        time.sleep(0.3)

    conns_at_start = src.connections
    polls = _poll_until(port, "/api/snapshot", 200, 12, 0.4)

    served = sum(1 for s, _, _ in polls if s == 200)
    new_conns = src.connections - conns_at_start

    assert served >= 8, (
        f"only {served}/12 polls were served a frame; the reader is not delivering. "
        f"statuses={[s for s, _, _ in polls]}"
    )
    assert new_conns <= 1, (
        f"{new_conns} new stream connections for 12 polls. The reported defect is the "
        f"camera flashing PCP/menu because each poll opens and closes the MJPEG stream; "
        f"a persistent reader must hold one connection across polls."
    )
    assert src.open_now >= 1, (
        "no stream is currently open, so the reader is not holding a connection at all"
    )


def test_frames_are_distinct_and_newer_than_the_first(broadcast_server):
    """A held-open stream must keep delivering NEW frames, not freeze on frame one.

    Without this, "one connection" could be satisfied by a reader that connects once and
    then stops parsing -- which would look identical in the connection count while
    freezing the image, the #368 complaint in a new form.
    """
    port, snap, src, proc = broadcast_server

    for _ in range(4):
        _get(port, "/api/snapshot")
        time.sleep(0.3)

    first = snap.read_bytes() if snap.exists() else b""
    assert first.startswith(SOI) and first.endswith(EOI), (
        f"no complete frame on disk after 4 polls (got {len(first)} bytes)"
    )

    changed = 0
    for _ in range(10):
        _get(port, "/api/snapshot")
        time.sleep(0.35)
        cur = snap.read_bytes() if snap.exists() else b""
        if cur and cur != first and cur.startswith(SOI) and cur.endswith(EOI):
            changed += 1
            first = cur

    assert changed >= 2, (
        f"the frame changed only {changed} times across 10 polls while holding one "
        f"stream open; the reader connected but is not delivering successive frames"
    )


def test_reader_is_off_by_default(tmp_path):
    """The persistent reader must be OFF unless POLARIS_SNAP_STREAM=1 asks for it.

    This is the safety gate, not a formality. Measured on 192.168.0.1 with a K-1 II, the
    reader connected to the real MJPG-Streamer and exited having written zero frames across
    40 polls while the v129 one-shot path delivered frames in the same window -- and it
    opened roughly two streams per poll while backing off, so on that hardware it is worse
    churn than the path it replaces. Host-side gates pass against a broadcast fixture, which
    is why they cannot catch this and why the default has to be pinned here: a silent flip
    to default-on would trade a reported annoyance for a broken image.

    Flipping the default ON is a decision that needs new on-device evidence, not just a
    greener host suite.
    """
    work = tmp_path / "work"
    work.mkdir()
    binary, reason = _build(work)
    if reason:
        pytest.skip(f"NOT EXECUTED (gate for the safe default): {reason}")
    mjpeg = _free_port()
    src = BroadcastSource(mjpeg, interval_s=0.25)
    if src.error:
        pytest.skip(f"NOT EXECUTED: fake broadcast source {src.error}")
    port = _free_port()
    snap = work / "snap.jpg"
    # No POLARIS_SNAP_STREAM in the environment at all -- this is what ships.
    proc = _start(binary, port, work, snap, mjpeg_port=mjpeg,
                  env={"POLARIS_SNAP_FRESH_SEC": "2", "POLARIS_SNAP_RETRY_SEC": "0"})
    try:
        for _ in range(6):
            _get(port, "/api/snapshot")
            time.sleep(0.4)
        code, body, _ = _get(port, "/api/snapshot/meta")
        assert code == 200, f"meta returned {code}: {body!r}"
        st = json.loads(body)["stream"]
        assert st["mode"] == 0, (
            f"stream.mode={st['mode']} with no POLARIS_SNAP_STREAM set. The reader must "
            f"be opt-in: on the K-1 II it currently delivers no frames and adds churn, so "
            f"defaulting it on would break the overlay image for everyone."
        )
        assert st["alive"] is False, "a reader is running although the default is off"
        assert st["opens"] == 0, (
            f"{st['opens']} stream opens with the feature disabled: something is starting "
            f"the reader regardless of the knob"
        )
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        src.close()


def test_stream_mode_off_restores_per_poll_reconnect(tmp_path):
    """POLARIS_SNAP_STREAM=0 must reproduce v129 behaviour, proving the knob is real.

    A kill switch that does nothing is worse than no kill switch: it looks like an escape
    hatch during an incident and is not one.
    """
    work = tmp_path / "work"
    work.mkdir()
    binary, reason = _build(work)
    if reason:
        pytest.skip(f"NOT EXECUTED (gate for the stream kill switch): {reason}")
    mjpeg = _free_port()
    src = BroadcastSource(mjpeg, interval_s=0.25)
    if src.error:
        pytest.skip(f"NOT EXECUTED: fake broadcast source {src.error}")
    port = _free_port()
    snap = work / "snap.jpg"
    proc = _start(binary, port, work, snap, mjpeg_port=mjpeg,
                  env={"POLARIS_SNAP_STREAM": "0",
                       "POLARIS_SNAP_FRESH_SEC": "2",
                       "POLARIS_SNAP_RETRY_SEC": "0"})
    try:
        for _ in range(6):
            _get(port, "/api/snapshot")
            time.sleep(0.5)
        assert src.connections >= 2, (
            f"with POLARIS_SNAP_STREAM=0 the source saw {src.connections} connection(s) "
            f"across 6 polls; the fallback path is not running, so the kill switch does "
            f"not restore v129 behaviour"
        )
        code, body, _ = _get(port, "/api/snapshot/meta")
        assert code == 200
        meta = json.loads(body)
        assert meta["stream"]["mode"] == 0, (
            f"meta reports stream.mode={meta['stream']['mode']} with the knob set to 0"
        )
        assert meta["stream"]["alive"] is False, (
            "a reader is alive even though POLARIS_SNAP_STREAM=0"
        )
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        src.close()


def test_reader_hangs_up_when_polling_stops(broadcast_server):
    """No polls -> the stream must close, so the body leaves live view.

    This is what stops the fix trading one symptom for another: a stream held open
    forever would keep the camera in PCP after the webui was closed, which is its own
    surprise. POLARIS_SNAP_STREAM_IDLE_SEC=3 is set by the fixture.
    """
    port, snap, src, proc = broadcast_server

    for _ in range(4):
        _get(port, "/api/snapshot")
        time.sleep(0.3)
    assert src.open_now >= 1, "reader never opened a stream while being polled"

    # Stop polling entirely and let the idle window pass.
    deadline = time.time() + 15
    while time.time() < deadline and src.open_now > 0:
        time.sleep(0.5)

    assert src.open_now == 0, (
        f"{src.open_now} stream(s) still open ~15 s after polling stopped; the reader "
        f"must hang up so the camera returns to its menu instead of sitting in live view"
    )


def test_meta_reports_stream_metrics_and_kick_adds_no_connection(broadcast_server):
    """meta must expose the churn metric, and ?kick=1 must not open a second stream.

    A metadata read starting an upstream fetch is what made the AF sweep's per-step kick
    cost a connection each time. With a reader alive the frame arrives on its own, so
    kicking is both unnecessary and the exact reconnect this change removes.
    """
    port, snap, src, proc = broadcast_server

    for _ in range(3):
        _get(port, "/api/snapshot")
        time.sleep(0.3)

    code, body, _ = _get(port, "/api/snapshot/meta")
    assert code == 200, f"meta returned {code}: {body!r}"
    meta = json.loads(body)
    st = meta.get("stream")
    assert st is not None, f"meta has no stream object: {meta}"
    for k in ("mode", "alive", "opens", "frames_written"):
        assert k in st, f"meta.stream missing '{k}': {st}"
    assert st["alive"] is True, f"reader should be alive after polls: {st}"
    assert st["opens"] >= 1, f"opens must count the stream that was opened: {st}"
    assert st["frames_written"] >= 1, (
        f"frames_written is {st['frames_written']} after frames were served; the parent "
        f"is not counting delivered frames (a child cannot -- fork() copies the counter)"
    )

    before = src.connections
    for _ in range(4):
        _get(port, "/api/snapshot/meta?kick=1")
        time.sleep(0.3)
    after = src.connections
    assert after == before, (
        f"?kick=1 opened {after - before} extra stream(s) while a reader was alive; a "
        f"metadata read must not start an upstream fetch when frames already arrive"
    )


def test_reader_that_gets_no_frames_backs_off_instead_of_reconnecting(tmp_path):
    """Live view OFF (headers-only + EOF) must NOT produce one open per poll.

    This is the regression measured on 192.168.0.1: with live view off pgphoto answers
    the GET with its 200 header and closes (280 bytes, no SOI), so a reader exits empty
    in well under a second. At a flat 2 s retry that is ~30 stream opens a minute --
    worse churn than the one-shot path this replaced, which is gated by the 18 s
    freshness window and opens ~4 a minute. A zero-frame exit therefore backs off
    exponentially now, and this test is what keeps it that way.
    """
    work = tmp_path / "work"
    work.mkdir()
    binary, reason = _build(work)
    if reason:
        pytest.skip(f"NOT EXECUTED (gate for the empty-stream backoff): {reason}")
    mjpeg = _free_port()
    src = EmptyStreamSource(mjpeg)
    if src.error:
        pytest.skip(f"NOT EXECUTED: fake empty stream source {src.error}")
    port = _free_port()
    snap = work / "snap.jpg"
    proc = _start(binary, port, work, snap, mjpeg_port=mjpeg,
                  env={"POLARIS_SNAP_RETRY_SEC": "1",
                       "POLARIS_SNAP_STREAM": "1",
                       "POLARIS_SNAP_STREAM_IDLE_SEC": "30"})
    try:
        # 24 polls over ~12 s. With a flat 1 s retry that is on the order of a dozen
        # opens; with exponential backoff (1,2,4,8,16,30s capped) it is a handful.
        for _ in range(24):
            _get(port, "/api/snapshot")
            time.sleep(0.5)

        code, body, _ = _get(port, "/api/snapshot/meta")
        assert code == 200, f"meta returned {code}: {body!r}"
        st = json.loads(body)["stream"]
        assert st["frames_written"] == 0, (
            f"the fake source sends no frames yet {st['frames_written']} were counted"
        )
        assert st["backoff_ms"] > 1000, (
            f"backoff_ms={st['backoff_ms']} after repeated empty exits: a reader that "
            f"delivers nothing must back off exponentially. Reconnecting at the flat "
            f"retry interval produced ~30 stream opens/minute on the head -- more PCP "
            f"flashing than the path this replaced."
        )
        assert st["opens"] <= 8, (
            f"{st['opens']} stream opens for 24 polls against a source that never "
            f"delivers a frame; expected a handful under exponential backoff"
        )
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        src.close()
