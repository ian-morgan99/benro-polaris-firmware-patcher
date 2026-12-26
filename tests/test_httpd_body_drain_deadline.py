"""A slow or lying client must not be able to starve the web UI.

polaris-httpd is a single-threaded select() server (polaris-httpd.c:973 says so
explicitly), so any request that holds the thread holds *everybody*. The header phase
already knows this and uses a 3 s deadline, with a comment recording a v110 reproduction:
one silent connection made four consecutive GETs time out at 8 s.

The body-drain phase did not. It relaxed SO_RCVTIMEO to 15 s and looped while
`body_have < clen && have < sizeof req - 1`. That bound is in BYTES, not time, so a client
that claims a large Content-Length and then dribbles one byte per read gets a fresh 15 s
budget on every iteration -- up to ~8191 iterations. Measured on the live v139 head:

    silent client claiming Content-Length: 999999999
        -> an unrelated GET /api/version answered in 14202 ms (baseline ~10 ms)
    client dribbling 1 byte every 2 s, Content-Length: 999999
        -> GET /api/version TIMED OUT entirely at 25030 ms

Both were reproduced against 192.168.0.1 before this fix existed. The second one is the
important one: it is not bounded by the timeout at all, so a single client can hold the
head's entire web UI for as long as it likes.

handle_test_upload() carried the same bug in a larger form: its loop is bounded by
content_length, which may be TEST_MAX_UPLOAD (32 MB), and it used one 30 s SO_RCVTIMEO with
no absolute deadline. Measured against this same source on a host build -- and reproducible
by setting POLARIS_UPLOAD_READ_MS=30000 -- GET /api/version timed out at ~25 s for as long
as such an upload was in flight.

These tests build polaris-httpd with host gcc and run it, so they need no device. If gcc
or the webui embed step is unavailable they skip with a reason rather than going quiet.
"""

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


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _build(work: Path) -> tuple[Path, str | None]:
    """Return (binary_path, skip_reason). Never raises."""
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


def _start(binary: Path, port: int, work: Path):
    astro = work / "astro"
    astro.mkdir(exist_ok=True)
    # --media-root must point somewhere writable. It defaults to /app/sd, which does
    # not exist on a dev host, so without this handle_test_upload() returns 507 before
    # it ever reaches the body read loop -- and a probe that looks like "no defect" is
    # really a probe that never exercised the code. That mistake was made writing this
    # file; the flag below is what makes the upload tests real.
    (work / "sd").mkdir(exist_ok=True)
    # --mount-host 127.0.0.1 with nothing listening on 8080 makes liveview_grab()
    # fail fast on connect() instead of burning SO_RCVTIMEO.
    proc = subprocess.Popen(
        [str(binary), "--port", str(port), "--lat", "55.95", "--lon", "-3.19",
         "--astro", str(astro), "--mount-host", "127.0.0.1",
         "--snap-jpg", str(work / "snap.jpg"), "--media-root", str(work / "sd")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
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


@pytest.fixture()
def server(tmp_path):
    binary, reason = _build(tmp_path)
    if reason:
        pytest.skip(f"cannot execute polaris-httpd here, so the body-drain starvation "
                    f"defect cannot be checked: {reason}")
    port = _free_port()
    proc = _start(binary, port, tmp_path)
    try:
        yield port, tmp_path
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def _get(port: int, path: str, timeout: float):
    """Return (status_or_class, elapsed_ms). Never raises."""
    t0 = time.monotonic()
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            return r.status, (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, (time.monotonic() - t0) * 1000.0
    except Exception as e:  # noqa: BLE001 - the class IS the result here
        return type(e).__name__, (time.monotonic() - t0) * 1000.0


def _claim_body(port: int, claim: int, dribble_bytes: int = 0,
                dribble_gap: float = 0.2, hold: float = 30.0) -> threading.Thread:
    """Open a connection that claims `claim` body bytes and then either goes silent or
    dribbles. Returns the thread so the caller can join it."""
    def run():
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=5)
            s.sendall(b"POST /api/focal HTTP/1.0\r\nContent-Length: %d\r\n\r\n"
                      % claim)
            for _ in range(dribble_bytes):
                s.sendall(b"x")
                time.sleep(dribble_gap)
            time.sleep(hold)
            s.close()
        except OSError:
            pass
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


# The drain deadline must be short enough that a page load is still possible behind a
# hostile client, but long enough for a legitimate second TCP segment on the head's own
# AP. 3 s matches the header phase, which already reasons about exactly this trade-off.
DEADLINE_S = 3.0
# Generous: post-fix the victim should be answered in roughly one deadline. Pre-fix it
# is starved for the whole dribble window, so this assertion is what fails.
VICTIM_LIMIT_MS = 8000.0


def test_silent_huge_body_does_not_starve_other_requests(server):
    """A client that promises a body and never sends it must be shed promptly.

    Pre-fix this cost one full 15 s SO_RCVTIMEO per hostile connection; measured on the
    live head, an unrelated /api/version took 14202 ms.
    """
    port, _ = server
    # Baseline first, so a slow CI box cannot be mistaken for the defect.
    base_status, base_ms = _get(port, "/api/version", timeout=10)
    assert base_status == 200, f"server not answering at all: {base_status}"

    t = _claim_body(port, claim=999_999_999, dribble_bytes=0, hold=25.0)
    time.sleep(0.5)  # let the hostile request reach the drain loop
    status, ms = _get(port, "/api/version", timeout=VICTIM_LIMIT_MS / 1000.0)

    assert status == 200, (
        f"/api/version returned {status!r} instead of 200 while one client held a "
        f"Content-Length: 999999999 request open. The body-drain loop waits the full "
        f"SO_RCVTIMEO for bytes that will never arrive."
    )
    assert ms < VICTIM_LIMIT_MS, (
        f"/api/version took {ms:.0f} ms behind one silent client (baseline "
        f"{base_ms:.0f} ms). The drain phase has no absolute deadline, so a single "
        f"connection costs the whole single-threaded server."
    )
    t.join(timeout=1)


def test_dribbling_body_does_not_starve_other_requests(server):
    """The amplification: each dribbled byte re-arms the per-read timeout.

    This is the case that is NOT bounded by SO_RCVTIMEO. The loop condition is in bytes
    (`have < sizeof req - 1`), so a client sending 1 byte every 2 s gets ~8191 fresh
    timeouts -- hours, not seconds. Measured on the live head: /api/version timed out
    outright at 25030 ms.
    """
    port, _ = server
    base_status, base_ms = _get(port, "/api/version", timeout=10)
    assert base_status == 200, f"server not answering at all: {base_status}"

    # 40 bytes at 200 ms = ~8 s of dribbling, well beyond the drain deadline.
    t = _claim_body(port, claim=999_999, dribble_bytes=40, dribble_gap=0.2, hold=1.0)
    time.sleep(0.5)
    status, ms = _get(port, "/api/version", timeout=VICTIM_LIMIT_MS / 1000.0)

    assert status == 200, (
        f"/api/version returned {status!r} behind a client dribbling 1 byte per 200 ms. "
        f"The drain loop is bounded by bytes, not time, so every byte re-arms the "
        f"timeout and one client can hold the web UI indefinitely."
    )
    assert ms < VICTIM_LIMIT_MS, (
        f"/api/version took {ms:.0f} ms behind a dribbling client (baseline "
        f"{base_ms:.0f} ms). The drain phase needs an absolute wall-clock deadline, "
        f"not just a per-read SO_RCVTIMEO."
    )
    t.join(timeout=1)


def test_legitimate_two_segment_body_is_still_read(server):
    """The fix must not reintroduce the bug the drain loop exists to prevent.

    The original comment is explicit: closing with unread body data in flight makes the
    kernel send RST, so the client sees "connection reset by peer" even though we
    answered. A body arriving in a second segment must still get a clean HTTP response.
    """
    port, _ = server
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        s.sendall(b"POST /api/focal HTTP/1.0\r\nContent-Length: 11\r\n\r\n")
        time.sleep(0.3)              # force a genuine second TCP segment
        s.sendall(b"focal=70&x=y")
        s.settimeout(10)
        data = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
            if b"\r\n\r\n" in data:
                break
    finally:
        s.close()

    head = data.split(b"\r\n")[0] if data else b"<no response>"
    assert b"HTTP/1.1 " in head, (
        f"a two-segment POST body produced {head!r}. Expected a clean HTTP response; "
        f"an empty one means the socket was closed with unread bytes, which is the RST "
        f"bug the drain loop exists to fix."
    )
    # Any real status is fine here -- focal validation is not what this pins. What must
    # NOT happen is a hang or a reset before a status line.
    assert head != b"<no response>"


def test_normal_requests_are_not_slowed_by_the_deadline(server):
    """Guard against the fix itself regressing the common path."""
    port, _ = server
    worst = 0.0
    for _ in range(15):
        status, ms = _get(port, "/api/version", timeout=10)
        assert status == 200, f"expected 200, got {status!r}"
        worst = max(worst, ms)
    assert worst < 2000.0, f"/api/version worst was {worst:.0f} ms over 15 requests"


# ------------------------------------------------------------------ upload path
#
# handle_test_upload() is the one endpoint that legitimately reads a large body, so it
# must keep working. What changed is its per-read SO_RCVTIMEO: 30 s -> 3 s. That is the
# fix that matters -- a client that dies mid-upload releases the single thread in 3 s
# instead of 30 -- and it is the case these tests can actually prove in seconds.
#
# The absolute total deadline (UPLOAD_TOTAL_DEADLINE_MS, 5 minutes) is deliberately NOT
# asserted here: proving it would mean holding a connection open for five minutes. It is a
# backstop that converts an effectively unbounded hold into a bounded one; it does not make
# a steady dribbler harmless, and the source says so.

def test_stalled_upload_releases_thread_promptly(server):
    """A client that claims 32 MB and then stops sending must be shed in ~3 s, not 30 s.

    This is the ordinary failure mode -- a phone app backgrounding or the radio dropping
    mid-upload -- and pre-fix it held the entire web UI for the full 30 s SO_RCVTIMEO.
    """
    port, work = server
    base_status, _ = _get(port, "/api/version", timeout=10)
    assert base_status == 200, f"server not answering at all: {base_status}"

    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.sendall(b"POST /api/test/upload?name=x.jpg HTTP/1.0\r\n"
              b"Content-Length: 33554432\r\n\r\n")

    # The server is single-threaded, so this GET is served only after the stalled
    # upload's handle() returns -- its latency therefore measures exactly the hold we
    # are trying to bound (drain deadline + per-read upload timeout).
    status, ms = _get(port, "/api/version", timeout=12.0)

    # Now read the upload's own response. It is the real proof that the body read loop
    # was entered: a stalled body ends in 400 "upload was not a complete JPEG". An early
    # rejection (413 bad length, 507 unwritable media root) would mean the loop never
    # ran and the latency above proved nothing about it. The temp file cannot be used for
    # this -- the failure path unlinks it by design.
    s.settimeout(12)
    body = b""
    try:
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            body += chunk
            if b"\r\n\r\n" in body:
                break
    except OSError:
        pass
    s.close()

    resp_head = body.split(b"\r\n")[0] if body else b"<no response>"
    assert b"not a complete JPEG" in body, (
        f"the stalled upload answered {resp_head!r} instead of 400 'upload was not a "
        f"complete JPEG'. Anything earlier than that (413/507) means handle_test_upload() "
        f"never reached its read loop, so this test would be measuring the wrong thing. "
        f"Check --media-root in _start()."
    )

    assert status == 200, (
        f"/api/version returned {status!r} while one upload had claimed 33554432 bytes "
        f"and sent nothing. The body read is still waiting on the full SO_RCVTIMEO."
    )
    # Worst legitimate hold is the drain deadline plus the per-read upload timeout
    # (3 s + 3 s). Pre-fix it was 15 s + 30 s, so this fails loudly on the old
    # behaviour and names the knobs that regressed if it ever creeps back.
    assert ms < 9000.0, (
        f"/api/version took {ms:.0f} ms behind one stalled upload. The bounds are "
        f"BODY_DRAIN_DEADLINE_MS and UPLOAD_READ_TIMEOUT_MS; together they should keep "
        f"this near 6 s, not the 45 s the old 15 s + 30 s pair allowed."
    )


def test_legitimate_upload_still_succeeds(server):
    """The new deadline must not break the real use case: a complete small JPEG lands."""
    port, work = server
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00\x10JFIF\x00\x01\x01\x00\x00\x01" \
        + b"\x00\x01\x00\x00" + b"\x22" * 512 + b"\xff\xd9"

    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        s.sendall(b"POST /api/test/upload?name=historic.jpg HTTP/1.0\r\n"
                  b"Content-Type: image/jpeg\r\n"
                  + b"Content-Length: %d\r\n\r\n" % len(jpeg)
                  + jpeg)
        s.settimeout(15)
        data = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
            if b"\r\n\r\n" in data:
                break
    finally:
        s.close()

    head = data.split(b"\r\n")[0] if data else b"<no response>"
    assert head.startswith(b"HTTP/1.1 200"), (
        f"a complete small JPEG upload produced {head!r}, not 200. The upload deadline "
        f"is rejecting or truncating legitimate bodies."
    )
    landed = list((work / "sd" / "test-input").glob("*historic.jpg")) if \
        (work / "sd" / "test-input").exists() else []
    assert landed, (
        f"the upload answered 200 but no file landed under test-input; the body was "
        f"accepted and then discarded."
    )
    assert landed[0].stat().st_size == len(jpeg), (
        f"uploaded file is {landed[0].stat().st_size} bytes, expected {len(jpeg)} -- "
        f"the deadline truncated the body mid-transfer."
    )
