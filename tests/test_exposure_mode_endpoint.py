"""Execute polaris-httpd and prove /api/exposure-mode serves the loader's cached dial.

Why this exists (measured, not assumed)
---------------------------------------
#420: scripts/canary-probe.py needs the camera's real exposure mode to gate ordinary
timed shots when the dial is in B (modes 9/12). Its only prior path opened a fresh
gphoto2 session over SSH against a body pgphoto already owns, and on a live K-1 II that
loses at USB claim before any PTP transaction starts (-53 'Could not claim the USB
device'); pgphoto also refuses a second instance outright. So the probe fell open to the
268 list-shape heuristic, which #251/#413 show is unreliable in B.

The Stage-2 loader already holds the authoritative value in process and now publishes it
to a run-dir file (STAGE2_USB_BINDING_DIR). polaris-httpd serves that file at
/api/exposure-mode so a diagnostic reads the SAME number the loader used with a plain
HTTP GET -- no USB claim, no PTP request.

These tests run the real binary against a fixture cache file, because "the endpoint
returns the loader's value and labels it a cache" is a property of a live process and
cannot be checked by reading the source. Skips are loud: an unexecuted gate test is the
#292/#299 failure mode this repo has been bitten by twice.

Offline-safe: everything runs on 127.0.0.1 with --exposure-cache-file pointed at a
fixture, so no real loader or camera is involved.
"""
from __future__ import annotations

import contextlib
import json
import os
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


def _start(binary: Path, port: int, work: Path, cache_file: Path):
    astro = work / "astro"
    astro.mkdir(exist_ok=True)
    snap = work / "snap.jpg"
    argv = [str(binary), "--port", str(port), "--lat", "55.95", "--lon", "-3.19",
            "--astro", str(astro), "--mount-host", "127.0.0.1",
            "--snap-jpg", str(snap), "--exposure-cache-file", str(cache_file)]
    proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8", "replace"))


CACHE_BULB = (
    "exposure_mode_raw=9\nstep=3\nseconds=0\ntimer=1\nchangeable=1\n"
    "software=0\nreadonly=0\ngeneration=42\ncached_at_epoch_ms=%d\n"
)


@contextlib.contextmanager
def _server(tmp_path, cache_body: str | None):
    binary, reason = _build(tmp_path)
    if reason:
        pytest.skip(reason)
    cache = tmp_path / "exposure-mode-cache"
    if cache_body is None:
        cache.unlink(missing_ok=True)
    else:
        cache.write_text(cache_body)
    port = _free_port()
    proc = _start(binary, port, tmp_path, cache)
    try:
        yield port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_exposure_mode_endpoint_serves_loader_cache(tmp_path):
    """The endpoint returns the loader's dial and every field, labelled as a cache."""
    now_ms = int(time.time() * 1000) - 2500  # pretend it was cached 2.5 s ago
    with _server(tmp_path, CACHE_BULB % now_ms) as port:
        code, data = _get(port, "/api/exposure-mode")
    assert code == 200, data
    assert data["ok"] is True and data["available"] is True
    assert data["source"] == "cache", "must be labelled a cache, never a live read"
    assert data["exposure_mode_raw"] == 9
    assert data["step"] == 3 and data["seconds"] == 0
    assert data["timer"] == 1 and data["changeable"] == 1
    assert data["software"] == 0 and data["readonly"] == 0
    assert data["generation"] == 42
    # Age is derived from the head's clock vs the stamp; allow generous slack for a
    # slow CI box but it must be a real, non-negative number near 2500 ms.
    assert isinstance(data["age_ms"], int) and 0 <= data["age_ms"] < 60_000


def test_exposure_mode_endpoint_reports_no_cache_without_inventing(tmp_path):
    """No cache file yet -> available:false, and NOT a fabricated mode. The caller keeps
    its documented fail-open fallback; the endpoint must not pretend to know."""
    with _server(tmp_path, None) as port:
        code, data = _get(port, "/api/exposure-mode")
    assert code == 200, data
    assert data["available"] is False
    assert "exposure_mode_raw" not in data or data.get("exposure_mode_raw") is None
    assert data.get("reason"), "must say why there is no value"


def test_exposure_mode_endpoint_is_get_and_read_only(tmp_path):
    """A diagnostic must not be able to change the dial through this endpoint. It is a
    timing hint only, never an admission decision (#420)."""
    now_ms = int(time.time() * 1000)
    with _server(tmp_path, CACHE_BULB % now_ms) as port:
        before = _get(port, "/api/exposure-mode")[1]
        # A stray query string must not alter the served value.
        after = _get(port, "/api/exposure-mode?exposure_mode_raw=1&apply=1")[1]
    assert before["exposure_mode_raw"] == after["exposure_mode_raw"] == 9
