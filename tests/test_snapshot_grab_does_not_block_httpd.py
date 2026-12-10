"""Execute polaris-httpd and prove a live-view grab cannot block the accept thread.

Why this exists (measured, not assumed)
---------------------------------------
#370 stopped /api/snapshot from re-grabbing on every poll by serving a cached frame
that is fresh enough. It could not stop the grabs that genuinely have to happen, and
each of those still ran inline on polaris-httpd's single select() thread for the whole
6 s SO_RCVTIMEO.

Measured on 192.168.0.1 with a K-1 II attached (astro-v128). Each probe was issued from
its own thread, so nothing queued behind another of my own requests -- an earlier
sequential version of this measurement produced a wrong conclusion and is the reason for
that care. While one /api/snapshot grab was in flight:

    /api/state          6141 ms   (25 ms idle)
    /api/version        6141 ms   (4 ms idle)
    /api/media/list     6141 ms   (10 ms idle)
    POST /api/link/send 6140 ms   (26 ms idle)

That last line is the one that matters. /api/link/send is how every order leaves this
process -- shutter release (264), AF/MF drive (262), jog, everything. So a single overlay
image polling once a second could delay a shutter press by the full grab timeout. The
user-visible symptom is "the shutter feels slow when live view is on", which had never
been attributed to the snapshot path.

The fix runs the grab in a child and answers every poll immediately from whatever is on
disk. These tests run the real binary against a controllable MJPEG source, because
"responds quickly while a grab is running" is a property of a live process and cannot be
checked by reading the source. Skips are loud: an unexecuted gate test is the #292/#299
failure mode this repo has been bitten by twice.

Offline-safe: everything runs on 127.0.0.1 with a fake MJPEG server started by the test.
"""
from __future__ import annotations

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
HTTPD = ASTRO / "polaris-httpd.c"
SOURCES = [
    ASTRO / "polaris-httpd.c",
    ASTRO / "polaris-link.c",
    ASTRO / "polaris-jog.c",
    ASTRO / "polaris-prog.c",
    ASTRO / "polaris-astro.c",
]

# liveview_grab() used to talk to a hard-coded :8080, which meant this path could only
# be exercised by taking that port over -- and on a developer machine something else
# usually owns it. polaris-httpd now takes --mjpeg-port (default 8080, unchanged on the
# head), so the tests bind a free port instead of skipping or colliding.
SOI = b"\xff\xd8\xff"
EOI = b"\xff\xd9"


def _frame(n: int) -> bytes:
    """A JPEG that jpeg_frame_end() accepts, with a payload that differs per call so a
    test can tell one delivered frame from another instead of just counting bytes.

    The shape matters. jpeg_frame_end() walks markers and returns -1 on anything it
    cannot follow, which liveview_grab() treats as corruption and refuses to write -- so
    a fake frame with a bogus segment length produces "no live-view frame" forever and
    the test would be measuring its own fixture instead of the server. This is SOI, one
    DQT segment whose declared length matches the bytes that follow, then EOI.
    """
    payload = bytes([(n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])
    return SOI + b"\xdb\x00\x05" + payload + EOI


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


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


class MjpegSource:
    """A stand-in for pgphoto's MJPEG stream, on whatever port the server was told to use.

    mode="stall"  accepts and reads the request, then sends nothing. This is the case
                  that blocked the accept thread for the full SO_RCVTIMEO in production,
                  so it is the one the timing tests need.
    mode="frames" serves a complete, distinct frame on every connection.
    """

    def __init__(self, mode: str, port: int, stall_s: float = 30.0):
        self.mode = mode
        self.port = port
        self.stall_s = stall_s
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
        # Each connection gets its own thread. If the handler ran inline, a stalled
        # connection would block accept() and the second grab could never connect --
        # the test would then be measuring the fixture's queue, not the server.
        try:
            c.settimeout(2.0)
            c.recv(4096)                      # read the request, then act on mode
            if self.mode == "frames":
                body = _frame(self.connections)
                c.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace"
                          b"\r\n\r\n--boundary\r\nContent-Type: image/jpeg\r\n\r\n")
                c.sendall(body)
            elif self.mode == "stall":
                # Hold the connection open and send NOTHING. This is the production case
                # that blocked the accept thread for the full SO_RCVTIMEO: pgphoto answers
                # the GET with its 200 header and then goes quiet, so the client's recv()
                # sits there for 6 s. Closing immediately instead would make recv() return
                # 0 and the grab fail in milliseconds -- which is exactly what an earlier
                # version of this fixture did, letting the pre-fix inline grab pass a test
                # that was supposed to catch it.
                time.sleep(self.stall_s)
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


def _start(binary: Path, port: int, work: Path, snap_jpg: Path, env: dict | None = None,
           mjpeg_port: int | None = None):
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
    proc = subprocess.Popen(
        argv,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=e,
    )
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


def _post(port: int, path: str, data: bytes, timeout: float = 12.0):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.monotonic() - t0) * 1000.0


@pytest.fixture()
def live_server(tmp_path):
    """polaris-httpd with a controllable MJPEG source on a free port that never answers."""
    mjpeg = _free_port()
    src = MjpegSource("stall", mjpeg)
    if src.error:
        pytest.skip(f"cannot run the fake MJPEG source, so grab blocking cannot be "
                    f"measured here: {src.error}")
    binary, reason = _build(tmp_path)
    if reason:
        pytest.skip(f"cannot execute polaris-httpd here: {reason}")
    snap = tmp_path / "snap.jpg"
    port = _free_port()
    # A short watchdog so the wedged-child path is reachable inside a test run; the
    # default is 15 s, which no test should sit through. The persistent reader gets
    # the same treatment: its silence bound defaults to 30 s, and without shortening
    # it here a wedged reader would never be observed recovering in a 6 s test.
    proc = _start(binary, port, tmp_path, snap,
                  env={"POLARIS_SNAP_FRESH_SEC": "1",
                       "POLARIS_SNAP_RETRY_SEC": "0",
                       "POLARIS_SNAP_BG_MAX_MS": "2000",
                       "POLARIS_SNAP_STREAM_IDLE_SEC": "2"},
                  mjpeg_port=mjpeg)
    try:
        yield port, snap, src, proc
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        src.close()


def test_snapshot_does_not_block_other_endpoints(live_server):
    """The core regression. A grab is running and cannot finish quickly -- the source
    accepts the connection and sends nothing, exactly as measured on the device. Every
    other endpoint must still answer in milliseconds.

    Pre-fix this is where the 6 s stall lived: /api/state was 6141 ms and POST
    /api/link/send 6140 ms while a snapshot grab was in flight, so one overlay image
    could delay a shutter press by the whole SO_RCVTIMEO.
    """
    port, snap, src, proc = live_server
    snap.write_bytes(_frame(1))
    old = time.time() - 30                      # older than the 1 s window -> refresh due
    os.utime(snap, (old, old))

    grab: dict = {}

    def do_grab():
        grab["r"] = _get(port, "/api/snapshot", timeout=30)

    t = threading.Thread(target=do_grab)
    t.start()
    time.sleep(0.4)                             # let the child get into recv()

    probes = {}
    for name, path in (("state", "/api/state"), ("version", "/api/version")):
        probes[name] = _get(port, path, timeout=15)
    # /api/link/send answers 503 "control link is down" here because there is no device
    # to talk to. That is fine and expected: the property under test is that the request
    # was *handled promptly*, not that an order reached a camera. A 6 s delay would show
    # up in the timing regardless of the status code.
    probes["linksend"] = _post(port, "/api/link/send", b"cmd=292&args=", timeout=15)

    t.join(timeout=30)
    assert "r" in grab, "the snapshot request never returned"

    for name, (code, _body, ms) in probes.items():
        assert code in (200, 503), (
            f"{name} returned {code} while a grab was running; expected it to be served "
            f"(200, or 503 for /api/link/send with no control link)"
        )
        assert ms < 1500.0, (
            f"/api/{name} took {ms:.0f} ms while a live-view grab was in flight. It "
            f"should be milliseconds: the grab now runs in a child process. A value "
            f"near 6000 ms means it is back on the accept thread, which is what made "
            f"shutter release (264) and AF/MF drive (262) wait behind an overlay image."
        )


def test_snapshot_response_completes_while_child_runs(live_server):
    """The child must not inherit the accepted client socket.

    fork() hands the child a copy of the connection. If it is left open, the parent
    writes the response but the socket never reaches EOF and the browser hangs on a
    request that was already answered -- the exact bug documented at polaris-httpd.c:543
    for long-lived jobs. A hang here would look like "live view spins forever", not like
    an error, so it has to be asserted by timing the response itself.
    """
    port, snap, src, proc = live_server
    snap.write_bytes(_frame(2))
    os.utime(snap, (time.time() - 30, time.time() - 30))

    code, body, ms = _get(port, "/api/snapshot", timeout=10)
    assert ms < 2000.0, (
        f"/api/snapshot took {ms:.0f} ms to complete. The response must finish even "
        f"though a grab is running: if the child kept the client socket open the "
        f"connection never reaches EOF and the request hangs."
    )
    assert code in (200, 502)


def test_no_zombie_children_accumulate(live_server):
    """Background grabs must be reaped.

    SIGCHLD is deliberately not SIG_IGN in this process (see the note in main()), so an
    unreaped child stays as a zombie forever. A head left running live view all night
    would accumulate one zombie per expired freshness window.
    """
    port, snap, src, proc = live_server
    snap.write_bytes(_frame(3))

    for _ in range(6):
        os.utime(snap, (time.time() - 30, time.time() - 30))   # force a refresh each time
        _get(port, "/api/snapshot", timeout=15)
        time.sleep(0.4)

    # Give the accept loop a few ticks to collect them; it reaps every iteration.
    deadline = time.time() + 8
    zombies = []
    while time.time() < deadline:
        out = subprocess.run(
            ["ps", "-o", "pid=,stat=,ppid=", "--ppid", str(proc.pid)],
            capture_output=True, text=True,
        ).stdout
        zombies = [ln for ln in out.splitlines() if "Z" in ln.split()[1:2]]
        if not zombies:
            break
        time.sleep(0.5)

    assert not zombies, (
        f"{len(zombies)} zombie child(ren) of polaris-httpd after 6 snapshot refreshes: "
        f"{zombies}. Background grabs must be reaped by snap_reap() in the accept loop."
    )


def test_wedged_grab_does_not_stop_refreshing_forever(live_server):
    """A child stuck in connect() must be killed, not left to wedge live view.

    SO_RCVTIMEO bounds recv() but not connect(). Against a mount host that silently drops
    SYNs the child can sit in TCP retries for minutes; if it is never killed,
    g_snap_bg_pid stays non-zero and no new grab is ever started -- live view stops
    refreshing until the head reboots. The watchdog makes that recoverable, and this
    proves the process keeps spawning new children instead of pinning one.
    """
    port, snap, src, proc = live_server
    snap.write_bytes(_frame(4))

    seen_pids: set[int] = set()
    for _ in range(5):
        os.utime(snap, (time.time() - 30, time.time() - 30))
        _get(port, "/api/snapshot", timeout=15)
        out = subprocess.run(
            ["ps", "-o", "pid=", "--ppid", str(proc.pid)],
            capture_output=True, text=True,
        ).stdout
        seen_pids.update(int(p) for p in out.split())
        time.sleep(1.2)

    assert src.connections >= 2, (
        f"the fake MJPEG source saw {src.connections} connection(s) across 5 refresh "
        f"cycles. Only one grab ever started, which means the first child was never "
        f"killed and live view is permanently stuck on it."
    )


def test_frame_is_written_atomically(tmp_path):
    """A delivered frame must land complete, with no temp file left behind.

    serve_snapshot() can now have a child writing while another request is reading, so
    liveview_grab() writes to a sibling .tmp and renames it into place. A direct fopen(path,
    "wb") would let a reader see a truncated JPEG -- the "top of the frame decodes, rest
    is grey" symptom this file already documents at :973.
    """
    src = MjpegSource("frames", _free_port())
    if src.error:
        pytest.skip(f"cannot run the fake MJPEG source: {src.error}")
    try:
        binary, reason = _build(tmp_path)
        if reason:
            pytest.skip(f"cannot execute polaris-httpd here: {reason}")
        snap = tmp_path / "snap.jpg"
        port = _free_port()
        proc = _start(binary, port, tmp_path, snap,
                      env={"POLARIS_SNAP_FRESH_SEC": "1",
                           "POLARIS_SNAP_RETRY_SEC": "0"},
                      mjpeg_port=src.port)
        try:
            deadline = time.time() + 15
            body = b""
            while time.time() < deadline:
                code, body, _ms = _get(port, "/api/snapshot", timeout=10)
                if code == 200 and body:
                    break
                time.sleep(0.5)
            assert code == 200 and body, (
                f"no frame was ever served from a source that is answering correctly "
                f"(last status {code}, {len(body)} bytes)"
            )
            on_disk = snap.read_bytes()
            assert on_disk.startswith(SOI) and on_disk.endswith(EOI), (
                "the frame on disk is not a complete JPEG; a concurrent reader could "
                "have been handed a truncated file"
            )
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

        # Checked after the server has stopped. While it is running a .tmp sibling is
        # expected -- that IS the atomic write, with a refresh legitimately in flight --
        # so asserting during the run would either race a correct implementation or force
        # the test to disable the very behaviour it is checking. What must not survive is
        # garbage: a half-written frame left by a child that was killed mid-write.
        #
        # The settle loop is not decoration: terminating the parent does not kill the
        # grab child, which is reparented to init and may still be writing when we get
        # here. Against this source a grab completes in milliseconds, so waiting for the
        # temp file to stop appearing keeps the assertion honest instead of flaky.
        deadline = time.time() + 3.0
        leftovers = []
        while True:
            leftovers = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
            if not leftovers or time.time() >= deadline:
                break
            time.sleep(0.2)
        assert not leftovers, (
            f"temp frame(s) survived shutdown: {[p.name for p in leftovers]}. A child "
            f"killed during a write must have its partial file removed by snap_reap()."
        )
    finally:
        src.close()


def test_grab_runs_in_a_child_not_the_accept_thread():
    """Source-level guard for the mechanism, so a refactor back to an inline grab fails
    here even if the timing tests are skipped (no gcc, or the fake source cannot bind).

    This asserts the minimum structure that makes the timing property possible: the grab
    is forked, the child closes inherited descriptors before running it, and the parent
    reaps it from the accept loop rather than only when a snapshot is requested.
    """
    src = HTTPD.read_text()
    region = src[src.index("static void snap_start_background"):]
    region = region[:region.index("static void snap_limits")]
    assert "fork()" in region, (
        "snap_start_background() no longer forks; the live-view grab is back on the "
        "accept thread and every order will queue behind it"
    )
    assert "close(i)" in region, (
        "the child no longer closes inherited descriptors; it would keep the client "
        "socket open and hang the request that was already answered (see :543)"
    )
    assert "_exit(" in region, (
        "the child must _exit, not exit: exit() runs the parent's atexit handlers and "
        "flushes buffers the child inherited but does not own"
    )
    body = src[src.index("for (;;) {", src.index("polaris-httpd on :")):]
    assert "snap_reap()" in body, (
        "snap_reap() is not called from the accept loop; background grabs would become "
        "zombies whenever nothing is polling /api/snapshot"
    )
