#!/usr/bin/env python3
"""Regression tests for the --build shape check in tests/run_prerelease_gate.sh.

Why this exists
---------------
The gate's documented --build argument is <candidate>/FwPkt (its own header, line 13).
Passing the candidate DIRECTORY instead satisfied the only validation that existed
(`[ ! -e "$BUILD" ]`), so the package block ran anyway and failed five checks at once:

  * validate_fw_package.py reads a different member list for a dir than for a packet
  * verify_firmwareinfo.py wants a FwPkt dir and got the candidate dir
  * CAND_DIR="$(dirname "$BUILD")" resolved to `out`, so install-manifest.json looked missing
  * the shipped-artifact differential read the wrong tree
  * appfs extraction was handed <candidate>/camera/appfs.ubifs, which does not exist

On 2026-12-04 this produced two RED runs against v128, a candidate that is actually
GREEN (34 passed / 0 failed). I read those failures first as a defect in v128 and then
as an argument-type defect in the gate; both readings were wrong. A healthy release
candidate read as unshippable, which is the worst failure mode a release gate has: it
sends you to fix something that is not broken.

These tests exercise check_build_shape() directly rather than running the whole gate,
because a full gate run takes ~6 minutes and this logic is pure path inspection. The
function is extracted from the real script at test time, so the tests cannot drift from
it -- if the block is renamed or removed, extraction fails loudly.

Two traps this suite guards against specifically:
  * A ZIP path must still be accepted. validate_fw_package.py branches on os.path.isdir
    and handles both forms, so rejecting a zip would break a working invocation. An
    earlier draft of the guard keyed on "not a FwPkt dir" and would have done exactly
    that.
  * The embedded `python3 -c` block inside the package section contains try/except with
    indented bodies. A refactor that dedents that region silently turns a SyntaxError into
    a non-zero exit, which the gate reports as "no stock firmware/FwPkt.zip in repo" --
    a mandatory gate becoming a SKIP. test_embedded_python_still_compiles catches that;
    it was written after exactly such a dedent broke this file.

Offline-safe: no camera, no rig, no network, ~0.2 s.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "tests" / "run_prerelease_gate.sh"


def extract_function(name: str) -> str:
    """Pull a shell function verbatim out of the gate script."""
    src = GATE.read_text(encoding="utf-8", errors="replace")
    m = re.search(rf"^{re.escape(name)}\(\)\s*\{{.*?^\}}", src, re.S | re.M)
    if not m:
        raise AssertionError(
            f"{name}() not found in {GATE}. The shape check has been renamed or "
            "removed; these tests must be updated with it rather than deleted.")
    return m.group(0)


def run_shape(build_path: str, extra_setup: str = "") -> dict:
    """Run check_build_shape against a path; return exit status and output."""
    body = extract_function("check_build_shape")
    script = f"""
set -u
BUILD_SHAPE_OK=1
bad() {{ echo "FAIL: $1"; }}
{body}
{extra_setup}
check_build_shape "{build_path}"
echo "RC=$?"
echo "SHAPE_OK=$BUILD_SHAPE_OK"
"""
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30)
    out = r.stdout + r.stderr
    rc = re.search(r"RC=(\d+)", out)
    ok = re.search(r"SHAPE_OK=(\d+)", out)
    return {
        "rc": int(rc.group(1)) if rc else None,
        "shape_ok": int(ok.group(1)) if ok else None,
        "out": out,
    }


def test_candidate_directory_is_rejected_with_the_fix(tmp_path):
    """The exact mistake: candidate dir instead of <candidate>/FwPkt."""
    cand = tmp_path / "astro-v999"
    (cand / "FwPkt" / "camera").mkdir(parents=True)
    (cand / "FwPkt" / "camera" / "appfs.ubifs").write_bytes(b"x")

    r = run_shape(str(cand))
    assert r["rc"] == 1, (
        "checker accepted a candidate DIRECTORY; the gate will then fail five package "
        "checks downstream and a healthy candidate reads as unshippable")
    assert r["shape_ok"] == 0
    assert "DIRECTORY" in r["out"], "rejection should name what was wrong"
    assert str(cand / "FwPkt") in r["out"], (
        "rejection must name the correct path, not just complain -- the operator needs "
        "the exact argument to retype")


def test_correct_fwpkt_dir_is_accepted(tmp_path):
    cand = tmp_path / "astro-v999" / "FwPkt"
    (cand / "camera").mkdir(parents=True)
    (cand / "camera" / "appfs.ubifs").write_bytes(b"x")

    r = run_shape(str(cand))
    assert r["rc"] == 0, "the documented --build form must pass the shape check"
    assert r["shape_ok"] == 1


def test_zip_path_is_still_accepted(tmp_path):
    """A zip must not be rejected.

    validate_fw_package.py branches on os.path.isdir and reads either a directory or a
    zip, so `--build <candidate>/FwPkt.zip` is a legitimate invocation for the checks that
    take it. An earlier draft of this guard tested "is it a FwPkt dir" and would have
    rejected every zip -- turning a working invocation into a failure.
    """
    z = tmp_path / "FwPkt.zip"
    z.write_bytes(b"PK\x03\x04 fake")
    r = run_shape(str(z))
    assert r["rc"] == 0, (
        "shape check rejected a zip path; validate_fw_package.py accepts both forms and "
        "this would break working invocations")
    assert r["shape_ok"] == 1


def test_directory_without_fwpkt_inside(tmp_path):
    """A directory that is not a candidate at all gets the generic message."""
    other = tmp_path / "random-dir"
    other.mkdir()
    r = run_shape(str(other))
    assert r["rc"] == 1
    assert "camera/appfs.ubifs" in r["out"], (
        "should say what is missing so the operator can tell a wrong path from a bad build")


def test_nonexistent_path_is_not_reported_as_wrong_shape(tmp_path):
    """A missing path must stay 'not found', not be relabelled as a shape problem.

    These need opposite responses: one is a typo or an un-built candidate, the other is a
    correctly built candidate passed in the wrong form. Existence is checked by the gate's
    own `[ ! -e "$BUILD" ]` branch before check_build_shape is reached, so this test asserts
    the ordering contract rather than expecting the function to re-implement it.
    """
    src = GATE.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'if \[ ! -e "\$BUILD" \]; then', src)
    assert m, "the gate's existence check is gone; a typo'd path would now reach the " \
              "shape check and be reported as a malformed build rather than missing"
    n = re.search(r"elif check_build_shape \"\$BUILD\"; then", src)
    assert n, "check_build_shape is not reached via elif after the existence check"
    assert m.start() < n.start(), (
        "existence must be tested BEFORE shape: reporting 'no camera/appfs.ubifs' for a "
        "path that does not exist sends the operator to rebuild rather than fix a typo")

    # check_build_shape deliberately does NOT re-test existence: `[ -d "$b" ]` is false for
    # a missing path, so it returns 0 and the gate's earlier `-e` branch owns that error.
    # Asserting rc==0 here pins the division of responsibility -- if someone adds an
    # existence test inside the shape function, a typo'd path starts being reported as a
    # malformed build instead of a missing one.
    r = run_shape(str(tmp_path / "nope" / "FwPkt"))
    assert r["rc"] == 0 and r["shape_ok"] == 1, (
        "check_build_shape should defer existence to the gate's `[ ! -e \"$BUILD\" ]` "
        "branch; reporting 'no camera/appfs.ubifs' for a path that does not exist sends "
        "the operator to rebuild rather than fix a typo")


def test_shape_check_is_wired_into_the_gate():
    """The function must actually guard the package block, not merely exist.

    Defining a check nobody calls is how check-af-fix.py first 'passed' while checking
    nothing -- the same class of hole this repo has recorded repeatedly.
    """
    src = GATE.read_text(encoding="utf-8", errors="replace")
    assert re.search(r"elif check_build_shape \"\$BUILD\"; then", src), (
        "check_build_shape is defined but never invoked from the package-gate branch; "
        "a wrong --build value would again fail five checks downstream")
    assert 'BUILD_SHAPE_OK" = 1' in src, (
        "the shipped-artifact / stage2 block is not gated on BUILD_SHAPE_OK, so it still "
        "runs against a rejected path")


def test_rejected_build_does_not_claim_no_build_given(tmp_path):
    """When --build was supplied but rejected, the INFO line must not say 'no --build given'.

    Contradicting the FAIL that was just printed sends the operator looking for a missing
    flag instead of the wrong path. This holds because the shape check is an `elif` inside
    `if [ -n "$BUILD" ]`, so the INFO branch is only reachable when BUILD is empty -- it is
    the else of that test, not of the shape check. Asserting the structure rather than a
    special-cased message: an earlier draft restructured this as a separate
    `if SHAPE_OK && -n BUILD` block, which DID make the INFO misleading and needed a
    second guard. The elif form avoids the problem entirely.
    """
    src = GATE.read_text(encoding="utf-8", errors="replace")
    info = re.search(r'else\n\s*echo "INFO: no --build given', src)
    assert info, "expected an INFO branch for the no-build case"

    # Find the `if` this else belongs to: the nearest preceding top-level `if [ -n "$BUILD" ]`.
    outer = [m for m in re.finditer(r'^if \[ -n "\$BUILD" \]; then', src, re.M)
             if m.start() < info.start()]
    assert outer, (
        "the 'no --build given' else is not attached to `if [ -n \"$BUILD\" ]`; a rejected "
        "--build may now be reported as if the flag were never supplied")

    # Between that if and the INFO there must be the elif guard, so a rejected shape takes
    # the if-branch (bad already printed) and never reaches the else.
    between = src[outer[-1].start():info.start()]
    assert "elif check_build_shape" in between, (
        "shape rejection is not handled inside the -n BUILD branch, so control can fall "
        "through to 'no --build given'")


def test_embedded_python_still_compiles():
    """The package section's inline python must remain syntactically valid.

    A refactor that dedents this region silently breaks it: `try:` with an unindented body
    is a SyntaxError, python3 exits non-zero, and the gate reports "no stock
    firmware/FwPkt.zip in repo" -- turning a mandatory gate into a SKIP. This happened
    during development of the shape check; the guard was reverted rather than shipped.
    """
    src = GATE.read_text(encoding="utf-8", errors="replace")
    blocks = re.findall(r'python3 -c "\\\n(.*?)\\\n" ', src, re.S)
    if not blocks:
        blocks = re.findall(r'python3 -c "(.*?)" 2>', src, re.S)
    assert blocks, "no inline python3 -c block found; this test has gone stale"
    for i, b in enumerate(blocks):
        # $VAR shell expansions are not valid python; neutralise them for a syntax check.
        py = re.sub(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?", "PLACEHOLDER", b)
        try:
            compile(py, f"<gate-inline-{i}>", "exec")
        except SyntaxError as e:
            raise AssertionError(
                f"inline python block #{i} in the gate no longer compiles: {e}. "
                "Its failure is reported as a SKIP ('no stock firmware/FwPkt.zip in repo'), "
                "so this silently disables a mandatory gate.")


def test_gate_still_parses():
    """bash -n on the whole script: catches structural damage from any edit."""
    r = subprocess.run(["bash", "-n", str(GATE)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"gate script no longer parses:\n{r.stderr}"


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
