"""#359 -- K-1 II autofocus regression suite.

Offline-safe: no camera, no network, no rig. Runs in ~0.2 s.

Why this exists
---------------
On 2026-11-29 the K-1 II drove autofocus successfully on the Polaris for the
first time (v121, Manual/B mode). That was the first AF pass ever recorded on
that body, and until today nothing in the gate protected it. ``scripts/
check-af-fix.py`` existed but was referenced by exactly one line of prose in
docs/K1II-ISSUE-PLAN-20261126.md and executed by no runner at all -- a guard
that never runs protects nothing, which is the same blindness that let
test_verify_installed_build.py sit unrun while the gate reported GREEN.

What is actually pinned here
----------------------------
1. The checker itself. It once "passed" while checking nothing, because it
   looked for ``_set_Pentax_AutofocusDrive`` -- a function that does not exist;
   the set path is ``_put_Pentax_AutofocusDrive`` (CONFIG_PUT_ARGS). These tests
   run it against two real, verbatim excerpts of config.c taken from our fork at
   the fix commit and its parent, so a checker that silently stops matching
   functions fails loudly instead of green.

2. The differential itself. Before ``089ae66c7`` the getter returned
   GP_ERROR_NOT_SUPPORTED unless the model was in the PC-live-view table, which
   removed the widget from the tree entirely; pgphoto's
   updateCameraAutoFocus() then failed _find_widget_by_name and reported -1 with
   no diagnostic. After it, the widget exists on old-focus bodies and rejection
   moved to set time, gated on af_mode. Both states are asserted, not just the
   good one -- asserting only the fixed state is what lets a checker that
   matches nothing pass.

3. The two safety properties that matter more than AF working: the set path must
   still refuse when AF is off, and it must never delete a transfer candidate
   (that would destroy user photos).

4. The hardware result is recorded as a claim with its evidence file, so a future
   edit cannot quietly drop the only record that this ever worked on real
   hardware -- and so the claim states what ret=0 does NOT prove.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CHECKER = REPO / "scripts" / "check-af-fix.py"
FIXTURES = REPO / "tests" / "testdata" / "pentax-af"
FIXED = FIXTURES / "config-fixed.c"
PREFIX = FIXTURES / "config-prefix.c"

# The AF fix, and its parent, in our libgphoto2 fork.
AF_FIX_COMMIT = "089ae66c74f02f8b0305ffd5847ef18f56d880c4"
AF_PREFIX_COMMIT = "f48a05e08b54d6d433a556c2df512987a51ce742"


def _load_checker():
    """Import scripts/check-af-fix.py as a module (its name has dashes)."""
    spec = importlib.util.spec_from_file_location("check_af_fix", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    # The script calls sys.exit() at import time, so only its helpers are usable;
    # load it under a guard that swallows the final exit.
    saved_argv = sys.argv
    sys.argv = [str(CHECKER), str(FIXED)]
    try:
        spec.loader.exec_module(mod)
    except SystemExit:
        pass
    finally:
        sys.argv = saved_argv
    return mod


def _run_checker(path: Path):
    proc = subprocess.run(
        [sys.executable, str(CHECKER), str(path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    return proc.returncode, proc.stdout + proc.stderr


# --------------------------------------------------------------------------
# 1. The checker cannot silently stop checking.
# --------------------------------------------------------------------------

def test_checker_exists_and_is_runnable():
    assert CHECKER.is_file(), "scripts/check-af-fix.py is missing"
    rc, out = _run_checker(FIXED)
    assert rc == 0, out


# --------------------------------------------------------------------------
# 1b. Mutation tests: every clause must actually reject a broken tree.
#
# Added after mutation testing on 2026-11-30 found the checker was vacuous for
# one clause: `"af_mode" not in put` is a substring test, and "af_mode" also
# occurs in the explanatory comment above the guard, so deleting the entire
# `if (conditions.af_mode == 0) { ... }` block still reported OK. That is the
# exact class of bug this tool exists to prevent -- a check a comment can
# satisfy checks nothing. The checker now strips comments and requires a
# reachable gate; these tests pin that behaviour so the vacuity cannot return
# unnoticed. Each mutation is applied to a copy, never to the fixture.
# --------------------------------------------------------------------------

_PUT_HEADER = "_put_Pentax_AutofocusDrive (CONFIG_PUT_ARGS)"


def _mutate(tmp_path: Path, fn) -> Path:
    text = FIXED.read_text(encoding="utf-8")
    mutated = fn(text)
    assert mutated != text, "mutation was a no-op -- the test would prove nothing"
    out = tmp_path / "config.c"
    out.write_text(mutated, encoding="utf-8")
    return out


def _restore_live_view_gate(text: str) -> str:
    anchor = ("if (!params->pentax.supported_model || "
              "!params->pentax.vendor_mode_enabled)")
    assert anchor in text
    return text.replace(
        anchor,
        anchor + " ||\n     !pentax_model_supports_pc_live_view (params->pentax.model_no)",
        1,
    )


def _delete_af_mode_guard(text: str) -> str:
    import re
    m = re.search(r"\n\s*if \(conditions\.af_mode == 0\) \{.*?\n\s*\}\n", text, re.S)
    assert m, "af_mode guard block not found in fixture"
    return text[: m.start()] + "\n" + text[m.end():]


def _neutralise_af_mode_guard(text: str) -> str:
    # Keeps the substring, defeats the behaviour.
    assert "if (conditions.af_mode == 0) {" in text
    return text.replace(
        "if (conditions.af_mode == 0) {",
        "if (0 && conditions.af_mode == 0) {",
        1,
    )


def _af_mode_only_in_comment(text: str) -> str:
    import re
    m = re.search(r"\n\s*if \(conditions\.af_mode == 0\) \{.*?\n\s*\}\n", text, re.S)
    assert m, "af_mode guard block not found in fixture"
    return text[: m.start()] + "\n    /* af_mode must be checked before driving */\n" + text[m.end():]


def _add_delete_object(text: str) -> str:
    import re
    m = re.search(r"\n_put_Pentax_AutofocusDrive\s*\(CONFIG_PUT_ARGS\)\s*\{", text)
    assert m, "set-path function not found in fixture"
    return (text[: m.end()]
            + "\n\tpointer_t handle = 0; ptp_delete_object (params, handle, 1);\n"
            + text[m.end():])


def _drop_readiness_preflight(text: str) -> str:
    import re
    m = re.search(r"[^\n]*_pentax_readiness_preflight[^\n]*\n", text)
    assert m, "readiness preflight not found in fixture"
    return text[: m.start()] + "\n" + text[m.end():]


def _drop_supported_model(text: str) -> str:
    assert "params->pentax.supported_model" in text
    return text.replace("params->pentax.supported_model", "1", 1)


@pytest.mark.parametrize(
    "mutate,expected_clause",
    [
        (_restore_live_view_gate, "getter still gates on PC live view"),
        (_delete_af_mode_guard, "set path does not gate on af_mode"),
        (_neutralise_af_mode_guard, "set path does not gate on af_mode"),
        (_af_mode_only_in_comment, "set path does not gate on af_mode"),
        (_add_delete_object, "deletes candidates"),
        (_drop_readiness_preflight, "dropped the readiness preflight"),
        (_drop_supported_model, "dropped the supported_model/vendor_mode preflight"),
    ],
    ids=[
        "live-view-gate-restored",
        "af-mode-guard-deleted",
        "af-mode-guard-neutralised",
        "af-mode-mentioned-in-comment-only",
        "delete-object-added",
        "readiness-preflight-dropped",
        "supported-model-dropped",
    ],
)
def test_checker_rejects_each_broken_variant(tmp_path, mutate, expected_clause):
    """A checker that only ever prints OK is worse than no checker at all."""
    rc, out = _run_checker(_mutate(tmp_path, mutate))
    assert rc != 0, f"mutation {expected_clause!r} was accepted:\n{out}"
    assert expected_clause in out, out
    assert "FIX NOT VERIFIED" in out, out


def test_checker_is_not_fooled_by_prose_mention_of_the_removed_symbol(tmp_path):
    """The other direction: a comment must not cause a false failure.

    The fix's own explanatory comment names pentax_model_supports_pc_live_view.
    If clause checks ran on raw text, that mention would report correct code as
    broken -- which is just as damaging as a missed regression, because it makes
    people disable the check.
    """
    def add_prose(text: str) -> str:
        assert "int val = 0;" in text
        return text.replace(
            "int val = 0;",
            "int val = 0;\n /* we removed pentax_model_supports_pc_live_view here */",
            1,
        )

    rc, out = _run_checker(_mutate(tmp_path, add_prose))
    assert rc == 0, f"prose mention caused a false failure:\n{out}"


def test_checker_rejects_trivially_true_af_mode_condition(tmp_path):
    """`if (conditions.af_mode || 1)` mentions af_mode but gates on nothing."""
    def widen(text: str) -> str:
        assert "if (conditions.af_mode == 0) {" in text
        return text.replace(
            "if (conditions.af_mode == 0) {",
            "if (conditions.af_mode || 1) {",
            1,
        )

    rc, out = _run_checker(_mutate(tmp_path, widen))
    assert rc != 0, f"always-true af_mode condition accepted:\n{out}"
    assert "set path does not gate on af_mode" in out, out


def test_checker_reports_verdict_line_not_silence():
    """A checker that prints nothing and exits 0 is worse than no checker."""
    rc, out = _run_checker(FIXED)
    assert "VERDICT:" in out, out
    assert "fix present and correctly scoped" in out, out


def test_checker_fails_closed_when_functions_are_absent():
    """The original bug: a missing function must be a failure, not a skip.

    The first version of this tool looked for _set_Pentax_AutofocusDrive, which
    does not exist, found nothing, and reported success while asserting nothing.
    """
    empty = Path("/tmp/af-regression-empty.c")
    empty.write_text("/* no ptp2 functions here at all */\n", encoding="utf-8")
    try:
        rc, out = _run_checker(empty)
    finally:
        empty.unlink(missing_ok=True)
    assert rc == 1, f"missing functions must fail the checker, got rc={rc}: {out}"
    assert "not found" in out, out


def test_checker_distinguishes_put_from_set():
    """_put_Pentax_AutofocusDrive (CONFIG_PUT_ARGS) is the set path.

    Uses the checker's own func_body() helper against the fixture text, so this
    asserts on the shipped implementation rather than a copy of its logic.
    """
    mod = _load_checker()
    assert mod.func_body("_get_Pentax_AutofocusDrive") is not None
    assert mod.func_body("_put_Pentax_AutofocusDrive") is not None
    assert mod.func_body("_set_Pentax_AutofocusDrive") is None, (
        "_set_Pentax_AutofocusDrive must not resolve: the set path is _put_"
    )

    import re

    src = FIXED.read_text(encoding="utf-8")

    def find(name):
        for suffix in ("CONFIG_GET_ARGS", "CONFIG_PUT_ARGS", "CONFIG_SET_ARGS"):
            m = re.search(rf"\n{name}\s*\({suffix}\)\s*\{{", src)
            if m:
                return suffix
        return None

    assert find("_get_Pentax_AutofocusDrive") == "CONFIG_GET_ARGS"
    assert find("_put_Pentax_AutofocusDrive") == "CONFIG_PUT_ARGS"
    assert find("_set_Pentax_AutofocusDrive") is None, (
        "_set_Pentax_AutofocusDrive must not appear: the set path is _put_"
    )


# --------------------------------------------------------------------------
# 2. The differential: fixed passes, pre-fix fails, for the right reasons.
# --------------------------------------------------------------------------

def test_prefix_fixture_fails_the_checker():
    rc, out = _run_checker(PREFIX)
    assert rc == 1, f"pre-fix source must NOT pass the AF checker: {out}"
    assert "getter still gates on PC live view" in out, out
    assert "set path does not gate on af_mode" in out, out


def test_fixed_fixture_passes_every_clause():
    rc, out = _run_checker(FIXED)
    assert rc == 0, out
    for expected in (
        "getter no longer gates on PC live view",
        "getter keeps supported_model + vendor_mode preflight",
        "set path gates on af_mode",
        "set path keeps the readiness preflight",
        "set path never deletes a transfer candidate",
    ):
        assert expected in out, f"missing clause '{expected}' in:\n{out}"


def test_fixtures_are_genuine_extracts_not_invented_text():
    """The fixtures must carry the exact code the commits contain.

    A fixture that drifts from real source turns these tests into a fiction.
    Both files record the commit they were extracted from; assert the marker and
    the load-bearing tokens are present in each.
    """
    fixed = FIXED.read_text(encoding="utf-8")
    prefix = PREFIX.read_text(encoding="utf-8")

    assert AF_FIX_COMMIT in fixed, "fixed fixture must name its source commit"
    assert AF_PREFIX_COMMIT in prefix, "prefix fixture must name its source commit"

    # The one-line difference that IS the fix.
    assert "pentax_model_supports_pc_live_view" not in fixed.split(
        "_put_Pentax_AutofocusDrive")[0].split("_get_Pentax_AutofocusDrive")[1]
    assert "pentax_model_supports_pc_live_view" in prefix

    # Both keep the widget row pgphoto looks up by name.
    for text in (fixed, prefix):
        assert '"autofocusdrive"' in text
        assert 'N_("Drive Pentax Autofocus")' in text


def test_widget_row_is_unchanged_by_the_fix():
    """The fix exposes the widget; it must not rename or retype it.

    pgphoto resolves the literal name "autofocusdrive" for every non-Sony body
    (pgphoto.stock .rodata 0x29c7ec) and requires GP_WIDGET_TOGGLE. Renaming the
    row would break AF for a reason unrelated to the getter gate.
    """
    def row(path):
        for line in path.read_text(encoding="utf-8").splitlines():
            if '"autofocusdrive"' in line and "_get_Pentax_AutofocusDrive" in line:
                return line.strip()
        raise AssertionError(f"no autofocusdrive widget row in {path}")

    assert row(FIXED) == row(PREFIX), "widget row must be identical before and after"
    assert "PTP_OC_PENTAX_InitiateCapture" in row(FIXED)


# --------------------------------------------------------------------------
# 3. Safety properties that outrank "AF works".
# --------------------------------------------------------------------------

def _put_body(path: Path) -> str:
    import re

    src = path.read_text(encoding="utf-8")
    m = re.search(r"\n_put_Pentax_AutofocusDrive\s*\(CONFIG_PUT_ARGS\)\s*\{", src)
    assert m, f"_put_Pentax_AutofocusDrive not found in {path}"
    i = src.index("{", m.start())
    depth, j = 0, i
    while j < len(src):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[i : j + 1]
        j += 1
    raise AssertionError(f"unbalanced body for _put_Pentax_AutofocusDrive in {path}")


def test_set_path_refuses_when_af_is_off():
    """af_mode gating is IT2's own CamAutoFocus condition; dropping it would let
    an AF drive be issued with AF switched off on the body."""
    body = _put_body(FIXED)
    assert "af_mode" in body
    assert "GP_ERROR_NOT_SUPPORTED" in body or "return GP_ERROR" in body


def test_set_path_never_deletes_a_transfer_candidate():
    """The settle loop polls GetAllConditions. Deleting whatever it finds would
    destroy user photos, so ptp_delete_object must never appear here."""
    body = _put_body(FIXED)
    assert "ptp_delete_object" not in body


def test_set_path_keeps_readiness_preflight():
    body = _put_body(FIXED)
    assert "_pentax_readiness_preflight" in body


def test_getter_keeps_supported_model_and_vendor_mode_preflight():
    """Removing the live-view gate must not remove the gates that stop the widget
    appearing on non-Pentax or non-vendor-mode bodies."""
    import re

    src = FIXED.read_text(encoding="utf-8")
    m = re.search(r"\n_get_Pentax_AutofocusDrive\s*\(CONFIG_GET_ARGS\)\s*\{", src)
    assert m
    i = src.index("{", m.start())
    depth, j = 0, i
    while j < len(src):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                body = src[i : j + 1]
                break
        j += 1
    assert "supported_model" in body
    assert "vendor_mode_enabled" in body
    assert "GP_WIDGET_TOGGLE" in body, "pgphoto requires TOGGLE or returns -1"


# --------------------------------------------------------------------------
# 4. The hardware result is recorded, and its limits are stated.
# --------------------------------------------------------------------------

EVIDENCE = REPO / "docs/evidence/test-results-2026-11-29-k3iii-k01-k1ii.md"


def test_first_k1ii_af_pass_is_recorded_with_its_evidence():
    """The v121 rig run is the only AF-on-hardware record we have. Losing it
    silently would let a later agent re-litigate #359 from source alone."""
    assert EVIDENCE.is_file(), f"evidence file missing: {EVIDENCE}"
    text = EVIDENCE.read_text(encoding="utf-8", errors="replace")
    assert "autofocusdrive" in text
    assert "SET_SINGLE_CONFIG(autofocusdrive) ret=0" in text


def test_evidence_states_that_ret0_does_not_prove_lens_movement():
    """ret=0 proves the PTP transaction completed, not that focus moved. If that
    caveat is ever edited out, the record overstates what was measured."""
    text = EVIDENCE.read_text(encoding="utf-8", errors="replace")
    lowered = text.lower()
    assert "physical lens movement" in lowered or "lens actually moved" in lowered, (
        "the evidence must keep stating that ret=0 is not proof of focus movement"
    )


def test_shutter_failure_is_recorded_as_distinct_from_af():
    """AF passes and shutter fails on the same body at the same commit. Recording
    only one of them invites the wrong generalisation ('all Pentax writes fail'),
    which was explicitly disproven: ISO and aperture write correctly."""
    text = EVIDENCE.read_text(encoding="utf-8", errors="replace")
    assert "0xd00f" in text, "shutter property code must stay recorded"
    assert "capturesettings/shutterspeed" in text, (
        "the widget lives under capturesettings, not settings -- the first probe "
        "looked in the wrong section and reported ABSENT"
    )
