#!/usr/bin/env python3
"""Confirm the AF fix (#359) is present in a given config.c, and that its scope
is limited to the autofocusdrive getter.

The fix removes `pentax_model_supports_pc_live_view(...)` from
_get_Pentax_AutofocusDrive so the widget exists on old-focus bodies (K-1 II, K-1),
and moves rejection to set time gated on af_mode instead.

Other functions legitimately still gate on PC live view (live-view get/set), so a
repo-wide grep for the symbol is not a valid check -- it must be scoped per function.
"""
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "camlibs/ptp2/config.c"
src = open(path, encoding="utf-8", errors="replace").read()


def func_body(name):
    """Brace-matched body of a ptp2 config function, or None if absent.

    Callers MUST treat None as a failure. Silently skipping a missing function's
    assertions is how this tool first "passed" while checking nothing: it looked
    for _set_Pentax_AutofocusDrive, which does not exist -- the set path is
    _put_Pentax_AutofocusDrive (CONFIG_PUT_ARGS).
    """
    m = None
    for suffix in ("CONFIG_GET_ARGS", "CONFIG_PUT_ARGS", "CONFIG_SET_ARGS"):
        m = re.search(rf"\n{name}\s*\({suffix}\)\s*\{{", src)
        if m:
            break
    if not m:
        return None
    i = src.index("{", m.start())
    depth, j = 0, i
    while j < len(src):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[i:j + 1]
        j += 1
    return None


def strip_comments(body):
    """Drop C comments so a clause check cannot be satisfied by prose.

    Added after mutation testing on 2026-11-30: with the raw body, deleting the
    entire `if (conditions.af_mode == 0) { ... }` guard still reported OK, because
    "af_mode" also occurs in the explanatory comment above it. A check that a
    comment can satisfy is not a check -- it is the same vacuity this tool was
    written to remove. Comment text is stripped for every clause, in both
    directions: it also stops a prose mention of pentax_model_supports_pc_live_view
    from reporting correct code as broken.
    """
    body = re.sub(r"/\*.*?\*/", " ", body, flags=re.S)
    return re.sub(r"//[^\n]*", " ", body)


def af_mode_gated(body):
    """True only for a *reachable* gate that tests af_mode for falsiness.

    A substring test is not enough, and neither is "af_mode appears inside some
    if (...)". Two defeats were demonstrated by mutation testing:

      if (0 && conditions.af_mode == 0)   -- text retained, guard unreachable
      if (conditions.af_mode || 1)        -- always true, so AF is *always* refused

    So the condition must both compare af_mode against zero (or negate it) and
    not be trivially false. This asserts behaviour, not vocabulary.
    """
    for m in re.finditer(r"if\s*\(([^)]*)\)", strip_comments(body)):
        cond = m.group(1)
        if "af_mode" not in cond:
            continue
        if re.search(r"\b0\s*&&|&&\s*0\b|\bfalse\s*&&|&&\s*false\b", cond):
            continue
        # Must actually test af_mode for falsiness, not merely mention it.
        if not re.search(r"af_mode\s*(==|<=|<)\s*0|!\s*[A-Za-z_.]*af_mode", cond):
            continue
        return True
    return False


get = func_body("_get_Pentax_AutofocusDrive")
put = func_body("_put_Pentax_AutofocusDrive")
if get is None:
    print("FAIL: _get_Pentax_AutofocusDrive not found")
    sys.exit(1)
if put is None:
    print("FAIL: _put_Pentax_AutofocusDrive not found -- cannot verify the set path")
    sys.exit(1)

get_code = strip_comments(get)
put_code = strip_comments(put)

ok = True
if "pentax_model_supports_pc_live_view" in get_code:
    print("FAIL: getter still gates on PC live view (widget hidden on K-1 II)")
    ok = False
else:
    print("OK: getter no longer gates on PC live view -> widget exists on old-focus bodies")

if "supported_model" not in get_code or "vendor_mode_enabled" not in get_code:
    print("FAIL: getter dropped the supported_model/vendor_mode preflight")
    ok = False
else:
    print("OK: getter keeps supported_model + vendor_mode preflight")

if not af_mode_gated(put):
    print("FAIL: set path does not gate on af_mode -- AF could be sent with AF off")
    ok = False
else:
    print("OK: set path gates on af_mode (IT2's own CamAutoFocus condition)")

if "_pentax_readiness_preflight" not in put_code:
    print("FAIL: set path dropped the readiness preflight")
    ok = False
else:
    print("OK: set path keeps the readiness preflight")

# Deleting a still-transfer candidate would destroy user photos, so the settle
# loop must never remove one.
if "ptp_delete_object" in put_code:
    print("FAIL: set path deletes candidates -- risks user data")
    ok = False
else:
    print("OK: set path never deletes a transfer candidate")

print("VERDICT:", "fix present and correctly scoped" if ok else "FIX NOT VERIFIED")
sys.exit(0 if ok else 1)
