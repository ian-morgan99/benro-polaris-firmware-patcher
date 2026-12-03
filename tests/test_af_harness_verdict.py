"""Regression tests for scripts/af-iteration-harness.py's verdict logic (#400).

Why this file exists: on 2026-12-03 the harness reported `tally: {'PASS': 8}` with
`262@mod:0;f:0;ret:0`, and minutes later real-world testing showed AF was completely dead.
Both were true. The harness keyed PASS on the control leg's return code and never asserted
that AF reached libgphoto2, so "accepted" was reported as "worked".

The device-side evidence that settles it (docs/evidence/rig-install-v126-20261203/
logs-realworld/FINDINGS.md): in the operator's window there were 4 AF enable calls and
0 `Pentax autofocus drive` lines, while my own harness window had 40 enables and 40 drives.
pgphoto answered ret:0 in both cases. Only the drive line distinguishes them.

These tests are offline and need no camera -- the decision logic was extracted into pure
functions precisely so it could be tested. Non-vacuity is checked at the bottom: if the
drive requirement is removed, these tests must fail.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "af-iteration-harness.py"


def _load():
    spec = importlib.util.spec_from_file_location("af_harness", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["af_harness"] = mod
    spec.loader.exec_module(mod)
    return mod


H = _load()


def test_accepted_but_not_driven_is_not_a_pass():
    """The exact v126 field failure: ret=0, control healthy, zero camlib drive lines."""
    status, reason = H.classify_iteration(af_ret="0", ctl_ret="0", drives=0)
    assert status != "PASS", (
        f"ret:0 with no camlib drive line must never be PASS; got {status} ({reason})"
    )
    assert status == "FAIL_AF_NOT_DRIVEN"
    assert "Pentax autofocus drive" in reason


def test_pass_requires_a_camlib_drive_line():
    status, reason = H.classify_iteration(af_ret="0", ctl_ret="0", drives=1)
    assert status == "PASS"
    assert "driven" in reason


def test_refusal_path_still_fails_af_specifically():
    """AF refused by our gate returns ret:-1 while the control leg stays healthy."""
    status, _ = H.classify_iteration(af_ret="-1", ctl_ret="0", drives=0)
    assert status == "FAIL_AF_ONLY"


def test_session_wide_failure_is_distinguished():
    status, _ = H.classify_iteration(af_ret="-1", ctl_ret="-1", drives=0)
    assert status == "FAIL_BOTH"


def test_missing_reply_frame_is_blocked_not_passed():
    for af, ctl in [(None, "0"), ("0", None), (None, None)]:
        status, _ = H.classify_iteration(af_ret=af, ctl_ret=ctl, drives=0)
        assert status == "BLOCKED"


def test_reason_carries_gate_diagnosis():
    """A FAIL must say whether our gate was implicated, or the triage is guesswork."""
    _, reason = H.classify_iteration(
        af_ret="0", ctl_ret="0", drives=0, refusals=46,
        af_site_refusals=7, config_owner_refusals=28)
    assert "gate_refusals=46" in reason
    assert "config_owner_refusals=28" in reason


def test_drive_marker_string_matches_the_shipped_binary():
    """AF_DRIVE_LINE must be the literal ptp2.so prints, or every run reports drives=0
    and the whole guard silently reverts to the bug it was written to fix."""
    assert H.AF_DRIVE_LINE == "Pentax autofocus drive"


def test_exit_code_is_zero_only_when_every_iteration_passed():
    code, _ = H.verdict_exit_code({"PASS": 8}, 8)
    assert code == 0
    # The bug this replaces returned 0 for all of these.
    code, _ = H.verdict_exit_code({"FAIL_AF_NOT_DRIVEN": 8}, 8)
    assert code == 1, "all iterations failing must not exit 0"
    code, _ = H.verdict_exit_code({"PASS": 3, "FAIL_AF_NOT_DRIVEN": 5}, 8)
    assert code == 1, "a partial run must not exit 0"
    code, _ = H.verdict_exit_code({"BLOCKED": 8}, 8)
    assert code == 1, "an inconclusive run must not read as success"


def test_verdict_text_names_the_outcome():
    _, text = H.verdict_exit_code({"FAIL_AF_NOT_DRIVEN": 4}, 4)
    assert "no iteration reached the camlib" in text


def test_camlib_reached_but_camera_rejects_is_not_reported_as_a_gate_failure():
    """The v127 run (#399 fixed, #405 open) must not read as a gate failure.

    Measured on the rig after v127 installed: 5 of 6 iterations logged
    'Pentax autofocus drive' with zero admission refusals, and every one still failed
    because the body answered PTP_RC_StoreFull. The tally-only verdict reported that run
    as "no iteration reached the camlib", which points the reader straight back at the
    admission gate that had just been proven working -- sending the next debugging session
    to the wrong component entirely.
    """
    code, text = H.verdict_exit_code({"FAIL_AF_ONLY": 6}, 6, [4, 4, 4, 4, 0, 4])
    assert code == 1, "a run where nothing completed must still exit non-zero"
    assert "reached the camlib in 5/6" in text
    assert "no iteration reached the camlib" not in text
    assert "not a gate failure" in text


def test_zero_drive_counts_still_report_the_gate_as_the_culprit():
    """The inverse control: with no drive lines at all, the gate IS the suspect."""
    code, text = H.verdict_exit_code({"FAIL_AF_ONLY": 4}, 4, [0, 0, 0, 0])
    assert code == 1
    assert "no iteration reached the camlib" in text


def test_missing_counts_are_not_guessed_at():
    """Without drive counts the verdict must say it cannot tell, not pick a culprit."""
    _, text = H.verdict_exit_code({"FAIL_BOTH": 4}, 4)
    assert "camlib reach unknown" in text
    assert "reached the camlib" not in text
