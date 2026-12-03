"""Run the Astro WebUI reply-correlation tests under node (#407).

The bug: polaris-link caches ONE frame per opcode, and opcode 262 carries both AF (mod:0)
and MF (mod:1). On rig d13e86 at 2026-12-03 21:32Z the head answered an AF request with
mod:0;f:0;ret:-8 and a mod:1 reply arrived 5 ms later and replaced it, before the UI's next
500 ms poll. reconcileFocus() then could not find its own answer and reported "no reply" at
the 20 s bound -- a camera failure that really happened was shown as a dead link.

The fix correlates replies by sequence: /api/link/send returns rx_seq, /api/link returns a
newest-first recent array carrying seq, and findReply() takes the newest frame for an opcode
with seq greater than the request's.

The skip is deliberately loud, matching tests/test_astro_shutter_node.py: if node is missing
the suite reports a skip with the reason rather than passing silently. A guard that never runs
protects nothing -- that exact blindness let five suites sit unrun while this gate reported
GREEN (see the maintenance note in run_prerelease_gate.sh).

Offline-safe: no device, no network, no browser. findReply is lifted out of app.js by source
extraction, so a rename or deletion fails here instead of testing nothing.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
JS_TESTS = REPO / "tests" / "test-webui-reply-correlation.js"


def test_correlation_suite_exists():
    """The drift guard checks .py files only; a missing JS suite would pass unnoticed."""
    assert JS_TESTS.is_file(), f"missing {JS_TESTS}"


@pytest.mark.skipif(shutil.which("node") is None,
                    reason="node not on PATH -- run scripts/build-doctor.sh")
def test_webui_reply_correlation_under_node():
    """Execute the real acceptance tests against the real app.js."""
    proc = subprocess.run(
        ["node", str(JS_TESTS)], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, (
        f"reply-correlation tests failed\n{proc.stdout}\n{proc.stderr}")
    assert "ok:" in proc.stdout, f"unexpected output: {proc.stdout!r}"
    assert "FAILED" not in proc.stdout, f"a check regressed: {proc.stdout!r}"


@pytest.mark.skipif(shutil.which("node") is None,
                    reason="node not on PATH -- run scripts/build-doctor.sh")
def test_app_js_syntax():
    """app.js is served straight out of .rodata; a syntax error means no UI at all."""
    app = REPO / "container" / "astro" / "webui" / "app.js"
    proc = subprocess.run(
        ["node", "--check", str(app)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, f"app.js does not parse:\n{proc.stderr}"
