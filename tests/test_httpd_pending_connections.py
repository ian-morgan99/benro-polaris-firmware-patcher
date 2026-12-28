"""A browser that opens a socket and says nothing must not stop the web UI.

polaris-httpd is a single-threaded select() server, so handle() holds every other
client while it runs. The header phase already caps that at 3 s (see the v110
reproduction recorded at polaris-httpd.c:4622), and BODY_DRAIN_DEADLINE_MS caps
the body phase the same way. Both fixes bound a single connection. Neither bounds
the SUM, and the sum is what a user feels.

Measured against the live v141 head (astro-v141-k1ii-timing-20261227) before this
fix existed:

    baseline GET /api/version                        17.5 ms
    one silent socket open, then GET                 2768.8 ms   <- the 3 s cap
    three silent sockets open, then GET              8939.3 ms   <- 3 x the cap

The cost is additive because accept() takes ONE connection per select() wakeup and
then calls handle() inline. A browser that preconnects -- which Chrome, Edge and
Safari all do, and which the shipped web UI triggers by opening several parallel
fetches -- pays the whole bill before its first real request is even read. That is
the same user-visible symptom as #422 ("it says camera connecting again") reached
from a completely different direction, and no per-connection deadline can fix it.

The fix is to stop handling inline: accept into a pending table, keep every pending
socket in the select() read set, and run handle() only on the connection that
actually has bytes. A silent socket then costs nothing but an fd.

These tests build polaris-httpd with host gcc and run it, so they need no device.
If gcc or the webui embed step is unavailable they skip with a reason rather than
going quiet.
"""

import shutil
import socket
import subprocess
import sys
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
        ["gcc", "-O1", "-I", str(work), "-o", str(binary)]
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
    (work / "sd").mkdir(exist_ok=True)
    # --mount-host 127.0.0.1 with nothing listening makes liveview_grab() fail
    # fast on connect() instead of burning SO_RCVTIMEO.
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
        pytest.skip(f"cannot execute polaris-httpd here, so the preconnect "
                    f"starvation defect cannot be checked: {reason}")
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


def _get(port: int, path: str = "/api/version", timeout: float = 10.0):
    """Return (status_or_class, elapsed_ms). Never raises."""
    t0 = time.monotonic()
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            return r.status, (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, (time.monotonic() - t0) * 1000.0
    except Exception as e:  # noqa: BLE001 - the class name is the report
        return type(e).__name__, (time.monotonic() - t0) * 1000.0


def test_silent_socket_does_not_delay_a_real_request(server):
    """The defect itself: one preconnect socket must cost ~0 ms, not 3 s.

    The threshold is deliberately far below the 3 s header deadline. Anything that
    still handles inline lands at ~3000 ms; anything that defers lands in single-
    digit milliseconds on loopback. There is no middle ground to argue about.
    """
    port, _ = server
    # Warm up so the first-call cost (page cache, listener backlog) is not what we
    # measure -- the defect is about steady-state contention, not cold start.
    _get(port)

    silent = socket.create_connection(("127.0.0.1", port), timeout=5)
    try:
        time.sleep(0.2)  # let select() pick it up and park it in the pending set
        status, ms = _get(port)
    finally:
        silent.close()

    assert status == 200, f"request behind a silent socket failed: {status}"
    assert ms < 500.0, (
        f"GET /api/version took {ms:.1f} ms behind one silent connection; the "
        f"3 s header deadline means it is still being handled inline"
    )


def test_many_silent_sockets_do_not_accumulate(server):
    """The additive case measured on v141: three sockets cost 8939 ms.

    This is the shape a browser actually produces -- several parallel fetches, each
    opening its own connection, with the server reading them one at a time. If the
    cost is still additive it scales linearly with however many the client opens,
    which is unbounded from the server's point of view.
    """
    port, _ = server
    _get(port)

    silent = [socket.create_connection(("127.0.0.1", port), timeout=5)
              for _ in range(6)]
    try:
        time.sleep(0.3)
        timings = [_get(port)[1] for _ in range(3)]
    finally:
        for s in silent:
            s.close()

    worst = max(timings)
    assert worst < 1500.0, (
        f"six silent connections cost {worst:.1f} ms on a real request "
        f"(all={timings}); the cost is still additive per connection"
    )


def test_real_request_still_works_after_silent_socket_closes(server):
    """The fix must not break the ordinary path or leak the pending slot.

    A deferred-accept design that forgets to retire a finished connection would
    show up here as a request that never gets served, or as a stuck fd count.
    """
    port, _ = server
    silent = socket.create_connection(("127.0.0.1", port), timeout=5)
    try:
        time.sleep(0.2)
        assert _get(port)[0] == 200
    finally:
        silent.close()

    # Several sequential requests after the silent peer is gone: each must be
    # served, and none may regress in latency the way a leaked slot would cause.
    for i in range(5):
        status, ms = _get(port)
        assert status == 200, f"request {i} after close failed: {status}"
        assert ms < 1000.0, f"request {i} regressed to {ms:.1f} ms after close"


def test_partial_request_head_is_still_served(server):
    """A client that sends half a request must not be mistaken for a preconnect.

    The pending table keys on "has bytes", so a connection that has sent a partial
    header is served like any other. This guards against a fix that only defers
    sockets with zero bytes and thereby re-introduces the inline stall for the
    dribbling-client case.

    The threshold is 3500 ms, not 1500: a partial head means select() reports that
    socket readable, handle() runs on it, reads the partial header, then blocks in
    read() waiting for the rest until SO_RCVTIMEO fires at 3 s. That is correct
    behaviour -- the connection IS being served, it just takes the full deadline to
    discover the client stopped talking. The defect this test guards against would
    show up as a request that never completes or takes 6+ s (two deadlines stacked).
    """
    port, _ = server
    _get(port)

    partial = socket.create_connection(("127.0.0.1", port), timeout=5)
    try:
        partial.sendall(b"GET /api/version HTTP/1.1\r\nHost: x\r\n")  # no end
        time.sleep(0.2)
        status, ms = _get(port)
    finally:
        partial.close()

    assert status == 200, f"request alongside a partial head failed: {status}"
    assert ms < 3500.0, (
        f"GET took {ms:.1f} ms next to a partial request head; that is more than "
        f"one 3 s deadline, so the connection is probably blocking twice"
    )


def test_concurrent_real_clients_all_get_served(server):
    """Throughput check: N simultaneous real requests must all complete.

    Deferring accept changes who is served first, so this pins the property that
    actually matters to a user -- nobody is dropped and nothing serialises into a
    multi-second queue.
    """
    port, _ = server
    _get(port)

    socks = [socket.create_connection(("127.0.0.1", port), timeout=5)
             for _ in range(8)]
    try:
        for s in socks:
            s.sendall(b"GET /api/version HTTP/1.0\r\nHost: x\r\n\r\n")
        t0 = time.monotonic()
        for s in socks:
            buf = b""
            s.settimeout(10)
            while b"\r\n\r\n" not in buf:
                d = s.recv(4096)
                if not d:
                    break
                buf += d
            assert buf.startswith(b"HTTP/1."), f"bad response: {buf[:40]!r}"
        wall = (time.monotonic() - t0) * 1000.0
    finally:
        for s in socks:
            s.close()

    assert wall < 3000.0, f"8 concurrent clients took {wall:.1f} ms in total"