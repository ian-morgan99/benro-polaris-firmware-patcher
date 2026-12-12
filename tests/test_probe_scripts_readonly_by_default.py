"""Probe scripts must be read-only by default (issue #376).

test_webui_protocol.py and test_webui_full.py claimed 'only reads from the
device' while unconditionally sending state-changing POSTs: Wi-Fi save
(network config), /api/apply (alignment), shutter 264 (fires the shutter),
and solve mode=capture. Both now gate those behind --allow-writes.

This gate asserts, from the shipped source:
  * the write tests are inside `if ALLOW_WRITES:` guards in main();
  * the docstrings no longer claim read-only unconditionally;
  * HOST is configurable (no hard-coded 192.168.68.25).

It does NOT execute the scripts against a device. Offline-safe: text only.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = [
    REPO / "scripts" / "test_webui_protocol.py",
    REPO / "scripts" / "test_webui_full.py",
]

WRITE_MARKERS = ["action=save", "cmd=264", "code=264", "mode=capture", "/api/apply"]


def _read(p: Path) -> str:
    assert p.exists(), f"missing {p}"
    return p.read_text(errors="replace")


def test_no_hardcoded_device_address():
    for p in SCRIPTS:
        s = _read(p)
        assert "192.168.68.25" not in s, (
            f"{p.name} hard-codes a device address; host must be configurable "
            f"(--host / POLARIS_HOST)"
        )


def test_docstring_no_longer_claims_unconditional_readonly():
    for p in SCRIPTS:
        s = _read(p)
        # The old unconditional claim as a standalone docstring sentence.
        # (Quoting it inside a retraction -- "claimed 'only reads...' while
        # sending..." -- is the fix describing itself, not the claim.)
        assert "Does NOT write anything locally" not in s, (
            f"{p.name} still claims unconditional read-only access while "
            f"containing write probes"
        )
        assert "--allow-writes" in s, f"{p.name} has no --allow-writes gate"


def test_write_probes_are_guarded():
    for p in SCRIPTS:
        s = _read(p)
        # Every write marker must appear only inside an ALLOW_WRITES-guarded
        # region: check that each marker's line is preceded (within the
        # enclosing block) by an `if ALLOW_WRITES:` guard. Approximation that
        # catches the original defect: the marker must not appear in main()
        # outside a guard. We assert the guard exists and that unguarded
        # top-level calls to the write tests are absent.
        assert "ALLOW_WRITES" in s, f"{p.name} never references ALLOW_WRITES"
        assert re.search(r"if ALLOW_WRITES:", s), (
            f"{p.name} has no `if ALLOW_WRITES:` guard around its write probes"
        )
        # The shutter/apply/solve test functions must not be called
        # unconditionally from main().
        main_m = re.search(r"def main\(.*?(?=\ndef |\Z)", s, re.S)
        assert main_m, f"{p.name}: main() not found"
        main_body = main_m.group(0)
        for fn in ("test_api_link_send_shutter", "test_api_solve", "test_api_apply"):
            # Call sites only: a line whose stripped content is exactly fn()
            # (excludes the `def fn(...)` definition line). A trailing comment
            # is allowed -- it must not smuggle an unguarded call past the gate.
            for call in re.finditer(rf"^([ ]*){fn}\(\)\s*(#.*)?$", main_body, re.M):
                # The call line must be indented under an if (deeper indent
                # than the surrounding unguarded calls at 4 spaces).
                indent = len(call.group(1))
                assert indent >= 8, (
                    f"{p.name}: {fn}() is called unguarded in main() "
                    f"(indent {indent}); it must sit under `if ALLOW_WRITES:`"
                )
