#!/usr/bin/env python3
"""Regression coverage for the section-qualified config-name fix (#369/#389).

Why this suite exists
--------------------
v121 -- the firmware on the rig -- is pinned to libgphoto2 089ae66c7, which does
not contain 9877ed72b. Every section-qualified config read on a K-1 II therefore
costs 63 PTP transactions and ~8.27 s instead of 13 and ~2.19 s, roughly 100
times per boot. The pre-release gate checked the AF fix (#359) but not this one,
so a green gate proved nothing about config-read cost -- the same class of blind
spot that let test_verify_installed_build.py sit unrun.

The checker verifies behaviour by compiling the helpers against a truth table,
not by grepping for their names, so this suite asserts both directions: correct
code passes, and each semantic breakage fails with a named reason.
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CHECKER = REPO / "scripts" / "check-config-name-fix.py"
FIXTURE = REPO / "tests" / "testdata" / "pentax-config-name" / "helpers-fixed.c"
GATE = REPO / "tests" / "run_prerelease_gate.sh"
# Host-specific default. Every test that reads it must SKIP when the tree is absent, never FAIL:
# CI runs the gate with no --libgphoto2-src, so this path does not exist there.
# test_suite_is_ci_safe_without_a_driver_tree enforces that.
DRIVER_SRC = Path(os.environ.get("POLARIS_LIBGPHOTO2_SRC", "/home/ian/lgp-v117-src"))
HELPERS = ["_confname_is_path", "_confname_leaf",
           "_confname_section_matches", "_confname_matches"]


def load_checker():
    spec = importlib.util.spec_from_file_location("check_config_name_fix", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_checker_on(text):
    """Run the checker over an in-memory config.c; returns (returncode, output)."""
    with open(CHECKER) as f:
        script = f.read()
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".c", delete=False) as t:
        t.write(text)
        p = t.name
    try:
        r = subprocess.run([sys.executable, CHECKER, p],
                           capture_output=True, text=True)
        return r.returncode, (r.stdout + r.stderr)
    finally:
        os.unlink(p)


def driver_config():
    p = DRIVER_SRC / "camlibs" / "ptp2" / "config.c"
    if not p.is_file():
        pytest.skip(f"driver tree not available at {DRIVER_SRC}")
    return p.read_text(encoding="utf-8", errors="replace")


# --- the checker itself -------------------------------------------------------

def test_checker_exists_and_is_runnable():
    assert CHECKER.is_file(), "scripts/check-config-name-fix.py is missing"
    r = subprocess.run([sys.executable, "-c", "import ast,sys;"
                        "ast.parse(open(sys.argv[1]).read())", str(CHECKER)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"checker does not parse: {r.stderr}"


def test_checker_is_wired_into_the_gate():
    """A checker no runner invokes is the failure mode this whole effort exists to kill."""
    gate = GATE.read_text()
    assert "check-config-name-fix.py" in gate, (
        "scripts/check-config-name-fix.py is not referenced by the pre-release gate")
    assert re.search(r"^check_libgphoto2_config_name_fix$", gate, re.M), (
        "check_libgphoto2_config_name_fix is defined but never invoked")


def test_gate_function_fails_closed_when_checker_absent(tmp_path):
    """A missing checker must be a FAIL, not a silent pass.

    LIBGPHOTO2_SRC has to point at a directory that actually exists. The gate's first branch is
    `skp` when the source is absent -- correct behaviour for a missing prerequisite, but it returns
    before the checker-absent path is reached. This test originally passed this workstation's driver
    tree (/home/ian/lgp-v117-src), so it was green here and RED on CI, where that path does not
    exist: the gate printed SKIP and the assertion on FAIL: never got a chance to hold. Reproduced
    locally with POLARIS_LIBGPHOTO2_SRC=/nonexistent before fixing.

    A tmp dir keeps the assertion about fail-closed logic independent of the host.
    """
    gate = GATE.read_text()
    fn = re.search(r"^check_libgphoto2_config_name_fix\(\) \{.*?\n\}$",
                   gate, re.S | re.M).group(0)
    fake_src = tmp_path / "driver-tree"
    fake_src.mkdir()
    script = (f'ROOT="/nonexistent"\nLIBGPHOTO2_SRC="{fake_src}"\n'
              'ok(){ echo "PASS: $1"; }\nbad(){ echo "FAIL: $1"; }\n'
              'skp(){ echo "SKIP: $1"; }\n' + fn + "\ncheck_libgphoto2_config_name_fix\n")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert "FAIL:" in r.stdout, (
        "gate silently passes when the checker file is absent: " + r.stdout)


def test_suite_is_ci_safe_without_a_driver_tree():
    """This suite must pass on a runner that has no libgphoto2 checkout.

    CI runs ./tests/run_prerelease_gate.sh with no arguments, so POLARIS_LIBGPHOTO2_SRC is unset and
    the default /home/ian/lgp-v117-src does not exist there. Driver-dependent tests should SKIP, not
    FAIL. One test here did exactly that -- green locally, red on CI -- so this re-runs the whole
    file under the CI condition and requires zero failures.

    Deselects itself to avoid recursing into another subprocess run.
    """
    r = subprocess.run(
        [sys.executable, "-m", "pytest", str(Path(__file__)),
         "-k", "not test_suite_is_ci_safe_without_a_driver_tree",
         "-q", "--no-header", "-p", "no:cacheprovider"],
        capture_output=True, text=True,
        env={**os.environ, "POLARIS_LIBGPHOTO2_SRC": "/nonexistent-driver-tree"},
    )
    assert r.returncode == 0, (
        "suite is not CI-safe without a driver tree (exit "
        f"{r.returncode}):\n{r.stdout[-2500:]}")


def test_checker_fails_closed_on_missing_file():
    r = subprocess.run([sys.executable, str(CHECKER), "/nonexistent/config.c"],
                       capture_output=True, text=True)
    assert r.returncode != 0
    assert "FAIL" in r.stdout


# --- behaviour: correct code passes -------------------------------------------

def test_verbatim_helpers_from_the_fix_commit_behave_correctly():
    """The fixture is a brace-matched slice of 9877ed72b, not invented text."""
    src = FIXTURE.read_text()
    for name in HELPERS:
        assert re.search(r"\n" + re.escape(name) + r"\s*\(", src), \
            f"fixture is missing {name}"
    mod = load_checker()
    defs = {n: mod.extract_definition(src, n) for n in HELPERS}
    assert all(defs.values()), f"could not extract every helper: {defs.keys()}"
    ok, detail = mod.run_behaviour_check(defs)
    assert ok, f"shipped helpers fail the truth table: {detail}"


def test_truth_table_covers_the_shapes_pgphoto_actually_passes():
    """The rows must include real widget paths from the K-1 II traces, not toy names."""
    mod = load_checker()
    rows = {(cn, menu, entry): want for cn, menu, entry, want in mod.TRUTH_TABLE}
    # From the overnight traces: these exact section/leaf pairs are requested.
    assert rows[("/main/imgsettings/iso", "imgsettings", "iso")] == 1
    assert rows[("/main/capturesettings/shutterspeed",
                 "capturesettings", "shutterspeed")] == 1
    assert rows[("/main/capturesettings/exposurecompensation",
                 "capturesettings", "exposurecompensation")] == 1
    # Bare leaf names keep working (no regression for existing callers).
    assert rows[("iso", "imgsettings", "iso")] == 1


def test_mistyped_section_does_not_resolve():
    """The section is honoured, not stripped: several menus carry the same leaf name."""
    mod = load_checker()
    rows = {(cn, menu): want for cn, menu, entry, want in mod.TRUTH_TABLE}
    assert rows[("/main/capturesettings/iso", "imgsettings")] == 0
    assert rows[("/main/imgsettings/iso", "capturesettings")] == 0


# --- behaviour: breakage fails ------------------------------------------------

# Each mutation replaces a whole helper body, so it is whitespace-agnostic (the
# fixture is tab-indented verbatim source) and actually changes behaviour. An
# earlier version patched an inner `if` with space indentation: it silently did
# not apply, and one variant left the real comparison intact so the truth table
# still passed -- a mutation that does not mutate proves nothing.
def _replace_body(src, name, new_body):
    """Swap a helper's brace-matched body, keeping its signature intact.

    extract_definition returns the signature plus body; replacing that whole
    span with a bare `{ ... }` deletes the function name and makes the helper
    look absent rather than broken -- which reports the wrong failure and would
    hide a real regression behind a "missing helper" message.
    """
    mod = load_checker()
    old = mod.extract_definition(src, name)
    assert old is not None, f"fixture has no {name}"
    body = old[old.index("{"):]
    return src.replace(body, "{\n\t" + new_body + "\n}", 1)


MUTATIONS = {
    # The original bug: qualified names are never recognised as paths, so the
    # leaf is compared against a bare submenu name and matches nothing.
    "is_path always 0 (the original bug shape)": lambda s: _replace_body(
        s, "_confname_is_path", "return 0; /* MUTATION */"),
    # Section ignored: a mistyped path resolves to a different property, because
    # several menus carry rows with the same leaf name.
    "section check always passes": lambda s: _replace_body(
        s, "_confname_section_matches", "return 1; /* MUTATION */"),
    # Leaf ignored: any entry under a matching section resolves.
    "leaf compare dropped": lambda s: s.replace(
        "!strcmp (_confname_leaf (confname), entry_name)", "1 /* MUTATION */"),
}


@pytest.mark.parametrize("name,mutate", list(MUTATIONS.items()))
def test_checker_catches_each_semantic_breakage(tmp_path, name, mutate):
    """Helpers present but wrong must fail -- a symbol grep would pass all three."""
    src = FIXTURE.read_text()
    mutated = mutate(src)
    assert mutated != src, f"mutation {name!r} did not apply (fix the mutation)"
    mod = load_checker()
    defs = {n: mod.extract_definition(mutated, n) for n in HELPERS}
    missing = [n for n, b in defs.items() if b is None]
    if missing:
        pytest.fail(f"mutation {name!r} removed helper definitions: {missing}")
    ok, detail = mod.run_behaviour_check(defs)
    assert not ok, f"mutation {name!r} passed the truth table -- checker is vacuous"


def test_checker_requires_wiring_not_mere_definition(tmp_path):
    """Helpers that exist but are never called fix nothing."""
    src = (FIXTURE.read_text() + "\n"
           "int _get_config(void) { return 0; } /* MUTATION: helpers unused */\n")
    rc, out = run_checker_on(src)
    assert rc != 0, "checker passed although no call site uses the helpers"
    assert "wired" in out or "called" in out


def test_checker_rejects_bare_strcmp_at_single_get_set_sites(tmp_path):
    """The original defect: single get/set comparing names with bare strcmp."""
    src = driver_config()
    reintroduced = src.replace(
        'if ((mode == MODE_SINGLE_GET) && !_confname_matches (confname, menus[menuno].name, cursub->name))',
        'if ((mode == MODE_SINGLE_GET) && !strcmp (menus[menuno].name, confname)) /* MUTATION */', 1)
    assert reintroduced != src, "expected a MODE_SINGLE_GET _confname_matches site"
    rc, out = run_checker_on(reintroduced)
    assert rc != 0, "checker passed although a single-get site reverted to bare strcmp"
    assert "strcmp" in out


def test_checker_reports_verdict_line_not_silence():
    """A checker that prints nothing and exits 0 is worse than no checker."""
    r = subprocess.run([sys.executable, str(CHECKER),
                        str(DRIVER_SRC / "camlibs" / "ptp2" / "config.c")],
                       capture_output=True, text=True)
    if r.returncode == 0:
        assert r.stdout.strip(), "checker passed but printed nothing"


# --- the shipped-firmware finding ---------------------------------------------

def test_v121_pin_lacks_the_fix_and_checker_says_so():
    """v121 (089ae66c7) predates 9877ed72b; the checker must reject that source.

    This is the concrete reason a candidate must be built from a tree carrying
    both #359 and #369/#389 rather than the canonical v119-v121 tree.
    """
    if not (DRIVER_SRC / ".git").exists():
        pytest.skip(f"no git repo at {DRIVER_SRC}")
    r = subprocess.run(["git", "-C", str(DRIVER_SRC), "show",
                        "089ae66c7:camlibs/ptp2/config.c"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("v121 pin not reachable in this driver tree")
    rc, out = run_checker_on(r.stdout)
    assert rc != 0, "checker accepted v121's pin, which lacks the fix"
    assert "absent" in out


def test_reconciled_tree_carries_both_fixes():
    """The tree a candidate must be built from has #359 and #369/#389 together."""
    cfg = driver_config()
    assert "_confname_matches" in cfg, "reconciled tree lacks the #369/#389 fix"
    af = subprocess.run([sys.executable, str(REPO / "scripts" / "check-af-fix.py"),
                         str(DRIVER_SRC / "camlibs" / "ptp2" / "config.c")],
                        capture_output=True, text=True)
    assert af.returncode == 0, f"reconciled tree lacks the #359 AF fix: {af.stdout}"


def test_finding_is_recorded_in_docs():
    """The v121 gap must stay written down, not live only in this session."""
    docs = (REPO / "docs" / "CURRENT-STATE.md").read_text()
    assert re.search(r"v121[^.\n]{0,120}(does not|lacks|without|NOT contain)", docs,
                     re.I), (
        "CURRENT-STATE.md does not record that v121 lacks the #369/#389 fix")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
