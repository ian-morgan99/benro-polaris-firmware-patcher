#!/usr/bin/env python3
"""Offline tests for scripts/api-soak.py -- the harness, not the device.

api-soak.py is how we turn "the UI says connecting again" into numbers, so a bug in it
is worse than no harness: it would report a healthy driver as broken, or the reverse.
Two behaviours in particular are load-bearing and were both wrong while being written:

  * HTTP error bodies must be captured. /api/snapshot answers 502 both while live view
    is warming up and when the only cached frame is stale; without the body those collapse
    into one class and a warm-up artefact is indistinguishable from a real defect.
  * --ignore-cold-start must fail on steady-state failures but not warm-up ones. Failing
    on cold start made every real device run red for a known, documented artefact.

Everything runs against a throwaway http.server on 127.0.0.1, so no Polaris is needed.
"""

import importlib.util
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOAK = ROOT / "scripts" / "api-soak.py"


def load_soak():
    spec = importlib.util.spec_from_file_location("api_soak", SOAK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Handler(BaseHTTPRequestHandler):
    # Paths are chosen by the test via the server's shared state.
    state = {"fail_first": 0, "code": 502, "body": b"no live-view frame"}

    def do_GET(self):  # noqa: N802
        n = Handler.counter = getattr(Handler, "counter", 0) + 1
        if n <= self.state["fail_first"]:
            self.send_response(self.state["code"])
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(self.state["body"])
        else:
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.end_headers()
            self.wfile.write(b"\xff\xd8\xff\xd9")

    def log_message(self, *args):  # silence the server
        pass


def serve(state):
    Handler.state = state
    Handler.counter = 0
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


class RequestClassification(unittest.TestCase):
    def test_success_is_ok(self):
        soak = load_soak()
        httpd = serve({"fail_first": 0})
        try:
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            ok, cls, ms = soak.one(base, "/api/snapshot", 5.0)
            self.assertTrue(ok)
            self.assertEqual("200", cls)
            self.assertGreaterEqual(ms, 0.0)
        finally:
            # shutdown() stops serving; only server_close() releases the listening socket.
            httpd.shutdown()
            httpd.server_close()

    def test_http_error_carries_the_body(self):
        """The body is the whole point: 502-warm-up and 502-stale-frame are different bugs."""
        soak = load_soak()
        httpd = serve({"fail_first": 1, "code": 502, "body": b"no live-view frame"})
        try:
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            ok, cls, _ = soak.one(base, "/api/snapshot", 5.0)
            self.assertFalse(ok)
            self.assertIn("http-502", cls)
            self.assertIn("no live-view frame", cls)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_unreachable_host_is_classified_not_raised(self):
        """A soak must classify a dead head, not crash on it."""
        soak = load_soak()
        # Port 1 is reserved; nothing listens there.
        ok, cls, _ = soak.one("http://127.0.0.1:1", "/api/version", 1.0)
        self.assertFalse(ok)
        self.assertTrue(cls.startswith("urlerror-"), cls)


class Percentiles(unittest.TestCase):
    def test_empty_is_nan_not_crash(self):
        import math
        soak = load_soak()
        self.assertTrue(math.isnan(soak.pct([], 95)))

    def test_single_value(self):
        soak = load_soak()
        self.assertEqual(7.0, soak.pct([7.0], 95))

    def test_p95_picks_high_not_low(self):
        soak = load_soak()
        vals = list(range(1, 101))
        self.assertGreater(soak.pct(vals, 95), soak.pct(vals, 50))


class ColdStartHandling(unittest.TestCase):
    """--ignore-cold-start is what lets a real device run be green.

    /api/snapshot answers 502 "no live-view frame" until the first grab lands, so a harness
    that fails on it reports every cold start as a defect -- and an operator stops trusting it.
    """

    def _run(self, argv_extra, state, duration=3.0):
        import subprocess
        soak = load_soak()
        httpd = serve(state)
        try:
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            host, port = base.split("//")[1].split(":")
            cmd = ["python3", str(SOAK), "--host", host, "--port", port,
                   "--duration", str(duration), "--interval", "0.2",
                   "--cold-window", "2", *argv_extra]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            return proc
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_cold_failure_ignored_when_asked(self):
        # Fail the first request only; it lands inside the 2 s cold window.
        proc = self._run(["--ignore-cold-start", "--endpoints", "/api/snapshot"],
                         {"fail_first": 1})
        self.assertIn("warm-up (first 2s): 1", proc.stdout, proc.stdout + proc.stderr)
        self.assertIn("steady-state: 0", proc.stdout)
        self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
        self.assertIn("SOAK: PASS", proc.stdout)

    def test_cold_failure_still_counted_by_default(self):
        proc = self._run(["--endpoints", "/api/snapshot"], {"fail_first": 1})
        self.assertIn("warm-up (first 2s): 1", proc.stdout, proc.stdout + proc.stderr)
        self.assertEqual(1, proc.returncode, proc.stdout)
        self.assertIn("SOAK: FAIL", proc.stdout)

    def test_steady_state_failure_fails_even_when_ignoring_cold(self):
        # Fail enough requests that some land after the 2 s cold window.
        proc = self._run(["--ignore-cold-start", "--endpoints", "/api/snapshot"],
                         {"fail_first": 40}, duration=6.0)
        self.assertIn("steady-state:", proc.stdout, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"steady-state: [1-9]")
        self.assertEqual(1, proc.returncode, proc.stdout)

    def test_clean_run_is_green(self):
        proc = self._run(["--endpoints", "/api/version"], {"fail_first": 0}, duration=2.0)
        self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
        self.assertIn("SOAK: PASS", proc.stdout)


class DefaultsAreSafe(unittest.TestCase):
    def test_camera_endpoints_not_in_default_set(self):
        """Default must not start a preview or an autofocus run on someone's body."""
        src = SOAK.read_text()
        self.assertIn("SAFE_ENDPOINTS", src)
        self.assertIn("CAMERA_ENDPOINTS", src)
        # The default list is built from SAFE_ENDPOINTS only unless --include-camera.
        self.assertRegex(src, r"eps = list\(SAFE_ENDPOINTS\)")
        camera_block = src.split("CAMERA_ENDPOINTS")[1].split("]")[0]
        for ep in ("/api/snapshot", "/api/astro/autofocus"):
            self.assertIn(ep, camera_block)
        safe_block = src.split("SAFE_ENDPOINTS")[1].split("]")[0]
        for ep in ("/api/snapshot", "/api/astro/autofocus"):
            self.assertNotIn(ep, safe_block)

    def test_user_agent_is_the_required_one(self):
        self.assertIn("VSCode-LMStudio-Bridge", SOAK.read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
