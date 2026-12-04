#!/usr/bin/env python3
"""Confirm the StoreFull storage-reporting fix (#405) is present AND wired up.

PTP_RC_StoreFull (0x200c) becomes GP_ERROR_FIXED_LIMIT_EXCEEDED (-8), which pgphoto
discards. An AF drive or a capture then comes back as -8/-115 with nothing in Clog
saying why, and the one candidate cause an operator can actually act on -- the body's
SD card being full -- is invisible from the head. That is exactly what made the
2026-12-04 AF failure unattributable from the rig: opcode 262 carried ret:-8 while
opcode 286 reported state:1, and nothing distinguished "card full" from any other -8.

The fix adds pentax_report_storage_info() (GetStorageIDs/GetStorageInfo, one Clog line
per storage) and calls it at BOTH StoreFull rejection sites:
  * _put_Pentax_AutofocusDrive in config.c   -> "af-drive-storefull"
  * camera_pentax_capture_internal in library.c -> "capture-storefull"

Why this check exists separately from check-af-fix.py and check-config-name-fix.py:
both of those pass on /home/ian/lgp-v117-src (276ef7437), which does NOT contain the
#405 commit dc2848f84. A gate that is green on that tree therefore proves nothing about
whether StoreFull is attributable -- and docs/CURRENT-STATE.md names that very tree as
"the only correct --libgphoto2-source", so following the documentation today silently
drops the diagnostic. This is the same class of hole #369/#389 recorded: "The AF check
above passes on exactly that tree, which is how this went unnoticed."

Like check-config-name-fix.py, this verifies the CALL SITES and not merely the helper's
existence: a defined-but-never-called helper, or a prose mention in a comment, would
leave StoreFull just as invisible while satisfying a symbol grep.
"""
import os
import re
import sys


def read(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def func_body(src, name):
    """Brace-matched body of a function, or None if absent.

    Callers MUST treat None as a failure. Skipping a missing function silently is how
    check-af-fix.py first "passed" while asserting nothing.
    """
    m = re.search(rf"\n{name}\s*\((?:[A-Z_]+|[^)]*)\)\s*\{{", src)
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


def strip_comments(text):
    """Drop /* */ and // spans so a mention in prose cannot satisfy a check."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def main():
    cfg_path = sys.argv[1] if len(sys.argv) > 1 else "camlibs/ptp2/config.c"
    d = os.path.dirname(cfg_path) or "."
    lib_path = os.path.join(d, "library.c")
    utils_c = os.path.join(d, "pentax-utils.c")
    utils_h = os.path.join(d, "pentax-utils.h")

    failures = []

    def need(cond, msg):
        if not cond:
            failures.append(msg)

    cfg = read(cfg_path)
    need(cfg is not None, f"cannot read {cfg_path}")
    lib = read(lib_path)
    need(lib is not None, f"cannot read {lib_path} (sibling of config.c)")
    uc = read(utils_c)
    need(uc is not None, f"cannot read {utils_c}")
    uh = read(utils_h)
    need(uh is not None, f"cannot read {utils_h}")
    if failures:
        for f in failures:
            print(f)
        return 1

    # --- the helper must exist and actually query storage ---------------------
    body = func_body(strip_comments(uc), "pentax_report_storage_info")
    need(body is not None,
         "helper pentax_report_storage_info is absent from pentax-utils.c -- the "
         "#405 fix is not in this tree")
    if body:
        need("ptp_getstorageids" in body.lower(),
             "pentax_report_storage_info does not call GetStorageIDs")
        need("ptp_getstorageinfo" in body.lower(),
             "pentax_report_storage_info does not call GetStorageInfo")
        # Declared in the header, or neither caller can compile against it.
        need("pentax_report_storage_info" in uh,
             "pentax_report_storage_info is not declared in pentax-utils.h")

    # --- AF path: called on StoreFull inside _put_Pentax_AutofocusDrive -------
    af = func_body(cfg, "_put_Pentax_AutofocusDrive")
    need(af is not None,
         "_put_Pentax_AutofocusDrive not found in config.c -- cannot verify #405 "
         "wiring on the AF path")
    if af:
        code = strip_comments(af)
        need("PTP_RC_StoreFull" in code,
             "AF path (_put_Pentax_AutofocusDrive) does not test PTP_RC_StoreFull")
        need("pentax_report_storage_info" in code,
             "AF path does not call pentax_report_storage_info -- StoreFull AF "
             "failures stay invisible as GP -8")

    # --- capture path: called on StoreFull inside camera_pentax_capture_internal
    cap = func_body(lib, "camera_pentax_capture_internal")
    need(cap is not None,
         "camera_pentax_capture_internal not found in library.c -- cannot verify "
         "#405 wiring on the capture path")
    if cap:
        code = strip_comments(cap)
        need("PTP_RC_StoreFull" in code,
             "capture path (camera_pentax_capture_internal) does not test "
             "PTP_RC_StoreFull")
        need("pentax_report_storage_info" in code,
             "capture path does not call pentax_report_storage_info -- StoreFull "
             "capture failures stay invisible as GP -8")

    if failures:
        for f in failures:
            print(f)
        return 1
    print("pentax_report_storage_info present and wired on both AF and capture paths")
    return 0


if __name__ == "__main__":
    sys.exit(main())
