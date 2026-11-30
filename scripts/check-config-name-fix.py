#!/usr/bin/env python3
"""Confirm the section-qualified config-name fix (#369/#389) is present and correct.

Why this exists
---------------
_get_config() / _set_config() compared the requested name against a bare submenu
name, so a caller passing the section-qualified form its own tooling reports
("/main/imgsettings/iso") matched nothing and returned GP_ERROR_BAD_PARAMETERS
without sending a single PTP request. The caller then re-reads the whole tree:
63 transactions and ~8.27 s for a property that costs 13 transactions and
~2.19 s by leaf name. On the astro build this happens ~100 times per boot
(issues #369/#389).

Measured on a K-1 II (25fb:0183). Fixed in libgphoto2 9877ed72b, which adds
_confname_is_path / _confname_leaf / _confname_section_matches /
_confname_matches and uses them at all ten name-comparison sites.

v121 -- the firmware currently on the rig -- is pinned to 089ae66c7, which does
NOT contain that commit. A build from the canonical tree today therefore ships
the slow path again, and nothing in the gate noticed. This tool closes that gap.

Why it compiles rather than greps
---------------------------------
A symbol-presence grep is vacuous: a comment or an unused static helper satisfies
it. This extracts the four helpers verbatim from config.c, compiles them against
a truth table, and requires the behaviour to be right -- including that a
mistyped section does NOT resolve (the reason the section is honoured rather than
stripped: several menus carry rows with the same leaf name).

Call-site wiring is checked separately, because helpers that exist but are never
called fix nothing.
"""
import os
import re
import subprocess
import sys
import tempfile

HELPERS = [
    "_confname_is_path",
    "_confname_leaf",
    "_confname_section_matches",
    "_confname_matches",
]

# (confname, menu_name, entry_name, expected) -- behaviour, not symbols.
TRUTH_TABLE = [
    # The exact shapes pgphoto passes: section-qualified must resolve.
    ("/main/imgsettings/iso", "imgsettings", "iso", 1),
    ("/main/capturesettings/shutterspeed", "capturesettings", "shutterspeed", 1),
    ("/main/capturesettings/exposurecompensation", "capturesettings",
     "exposurecompensation", 1),
    # Bare leaf names must keep working (no regression for existing callers).
    ("iso", "imgsettings", "iso", 1),
    ("shutterspeed", "capturesettings", "shutterspeed", 1),
    # The section is honoured, not discarded. Several menus carry rows with the
    # same leaf name, so stripping the prefix would let a mistyped path resolve
    # to a different property.
    ("/main/capturesettings/iso", "imgsettings", "iso", 0),
    ("/main/imgsettings/iso", "capturesettings", "iso", 0),
    ("/main/imgsettings/iso", "imgsettings", "shutterspeed", 0),
    # Malformed paths must not be treated as qualified names.
    ("/main//iso", "imgsettings", "iso", 0),
    ("/main/iso", "imgsettings", "iso", 0),
    ("/main/imgsettings/", "imgsettings", "iso", 0),
]

# Ten name-comparison sites were converted in 9877ed72b: five in _get_config,
# five across _set_config and _has_better_matching_property. A tree that defines
# the helpers but calls them nowhere fixes nothing.
MIN_MATCH_CALLS = 10


def extract_definition(src, name):
    """Full signature + brace-matched body of a static helper, or None.

    The parameter list is part of the return value: capturing only the body
    produces uncompilable stubs (`static int _confname_is_path{`), which makes
    the compile step fail for the wrong reason and hides real regressions.
    """
    m = re.search(r"\n" + re.escape(name) + r"\s*\(([^)]*)\)\s*\{", src)
    if not m:
        return None
    start = m.start() + 1                       # keep the signature line itself
    i = src.index("{", m.end() - 1)
    depth, j = 0, i
    while j < len(src):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start:j + 1]
        j += 1
    return None


def strip_comments(text):
    """Drop C comments so a clause cannot be satisfied by prose."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def build_harness(defs):
    """C program that exercises the extracted helpers against TRUTH_TABLE."""
    chunks = []
    for name in HELPERS:
        body = defs[name]
        ret = "const char *" if name == "_confname_leaf" else "int"
        params = re.search(r"\(([^)]*)\)", body).group(1)
        chunks.append("static %s %s (%s) %s"
                      % (ret, name, params, body[body.index("{"):]))
    rows = ",\n        ".join(
        '{"%s", "%s", "%s", %d}' % (cn, menu, entry, want)
        for cn, menu, entry, want in TRUTH_TABLE
    )
    return """#include <stdio.h>
#include <string.h>
#include <stdlib.h>

%s

int main(void) {
    struct { const char *cn; const char *menu; const char *entry; int want; } t[] = {
        %s
    };
    int n = (int)(sizeof t / sizeof t[0]);
    int fails = 0;
    for (int i = 0; i < n; i++) {
        int got = _confname_matches(t[i].cn, t[i].menu, t[i].entry);
        if (got != t[i].want) {
            fails++;
            printf("FAIL %%s vs menu=%%s entry=%%s: got %%d want %%d\\n",
                   t[i].cn, t[i].menu, t[i].entry, got, t[i].want);
        }
    }
    printf("%%d/%%d truth-table rows pass\\n", n - fails, n);
    return fails ? 1 : 0;
}
""" % (chr(10).join(chunks), rows)


def run_behaviour_check(defs):
    """Compile and execute the helpers. Returns (ok, detail)."""
    cc = os.environ.get("CC", "cc")
    if subprocess.run([cc, "--version"], capture_output=True).returncode != 0:
        return False, "no compiler available (%s) -- cannot verify behaviour" % cc
    prog = build_harness(defs)
    tmp = tempfile.NamedTemporaryFile("w", suffix=".c", delete=False)
    binpath = tmp.name + ".bin"
    try:
        with tmp:
            tmp.write(prog)
        comp = subprocess.run([cc, "-w", "-o", binpath, tmp.name],
                              capture_output=True, text=True)
        if comp.returncode != 0:
            first = comp.stderr.strip().splitlines()[0] if comp.stderr.strip() \
                else "compile failed"
            return False, "extracted helpers do not compile: " + first
        run = subprocess.run([binpath], capture_output=True, text=True, timeout=30)
        out = (run.stdout + run.stderr).strip()
        return run.returncode == 0, out or "no output from truth table"
    finally:
        for p in (tmp.name, binpath):
            try:
                os.unlink(p)
            except OSError:
                pass


def check(path, failures):
    src = open(path, encoding="utf-8", errors="replace").read()
    code = strip_comments(src)

    defs = {}
    for name in HELPERS:
        body = extract_definition(src, name)
        if body is None:
            failures.append("helper %s is absent -- the #369/#389 fix is not in "
                            "this tree" % name)
            continue
        defs[name] = body

    if len(defs) != len(HELPERS):
        return False

    ok, detail = run_behaviour_check(defs)
    if not ok:
        failures.append("helpers present but behaviour wrong: %s" % detail)
        return False

    calls = len(re.findall(r"_confname_matches\s*\(", code))
    if calls < MIN_MATCH_CALLS:
        failures.append(
            "_confname_matches called %d time(s); expected at least %d (ten "
            "name-comparison sites across _get_config, _set_config and "
            "_has_better_matching_property). Helpers that exist but are not "
            "wired fix nothing." % (calls, MIN_MATCH_CALLS))
        return False

    stale = len(re.findall(r"mode == MODE_SINGLE_(?:GET|SET)\) && !strcmp\s*\(",
                           code))
    if stale:
        failures.append(
            "%d single get/set site(s) still compare names with bare strcmp(); a "
            "section-qualified name matches nothing there and triggers the "
            "63-transaction whole-tree re-read" % stale)
        return False

    print("config-name fix #369/#389 present and correct (%s, %d wired call sites)"
          % (detail, calls))
    return True


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "camlibs/ptp2/config.c"
    if os.path.isdir(path):
        path = os.path.join(path, "camlibs", "ptp2", "config.c")
    if not os.path.isfile(path):
        print("FAIL: no config.c at %s" % path)
        return 1
    failures = []
    ok = check(path, failures)
    for f in failures:
        print("FAIL: " + f)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
