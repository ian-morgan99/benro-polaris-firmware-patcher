#!/usr/bin/env python3
"""Score an af-iteration-harness bundle: classify every AF attempt by failure mode.

The decompiled updateCameraAutoFocus (pr-publish/pgphoto-re/decompiled/
per-function/updateCameraAutoFocus_102fa0.c) prints its result line from inside the
else branch of `if (waitCameraIdle(500) == -1)`:

    iVar2 = waitCameraIdle(500);
    if (iVar2 == -1) { ret = -1; }        <-- NO print on this path
    else { ...; gp_log(...); HI_LOG_Print(..., enable, ret); }   <-- prints here

That asymmetry is the whole point of this analyzer. A refusal from our stage2 gate
takes the first branch, so Clog carries the entry line and the refusal but never an
"enable:1 ret:-1" line. A driver-level rejection takes the second branch and does
print. Counting result lines alone therefore reports zero failures for the gate case
-- which is exactly what af-iteration-harness.py's first attribution pass did, and
why this separate scorer exists rather than trusting the per-record field.

Two modes are therefore distinguishable from Clog bytes alone:

  MODE_A_GATE_REFUSAL   entry line, then "[stage2] camera admission refused:
                        site=102ff0", and no result line for that attempt.
  MODE_B_DRIVER_REJECT  entry line, then "enable:1 ret:-1" with no refusal between.
  MODE_C_UNATTRIBUTED   entry line, result -1, neither of the above.

Usage:
    analyze-af-iterations.py docs/evidence/af-iterations-20261203
"""
from __future__ import annotations

import json
import os
import re
import sys

AF_ENTRY = "updateCameraAutoFocus[3633]:----updateCameraAutoFocus 1"
AF_RESULT_FAIL = "updateCameraAutoFocus enable:1  ret:-1"
AF_RESULT_OK_PREFIX = "updateCameraAutoFocus enable:1"
REFUSAL = "camera admission refused"
AF_SITE = "site=102ff0"          # updateCameraAutoFocus, kind=0 CONTROL
IDLE_BUSY = "--- waitCameraIdle busy"
DRIVER_LINE = re.compile(r"^(Pentax |\[cam-)")

# Clog is colourised. A raw line reads
#   ESC[m[03:02:50:410 ESC[1;32mINFOESC[m-]:updateCameraAutoFocus[3633]:ESC[0;32;31m----...
# so every literal match string and the timestamp regex miss unless the escapes are
# removed first. This is why the first pass over a 40-iteration bundle reported zero
# attempts: the bytes were present, the patterns were not.
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def strip_ansi(text: str) -> str:
    return ANSI.sub("", text)


def secs(line: str) -> float | None:
    m = re.search(r"(\d\d):(\d\d):(\d\d):(\d{3})", line)
    if not m:
        return None
    h, mi, s, ms = m.groups()
    return int(h) * 3600 + int(mi) * 60 + int(s) + int(ms) / 1000


def owner_of(line: str) -> str:
    m = re.search(r"owner_site=([0-9a-f]+) last_owner_kind=(\d+)", line)
    if not m:
        return "unknown"
    sites = {"100540": "deal_camera_control_handler(CONFIG)",
             "102ba0": "updateLivePreView(PREVIEW)",
             "102ff0": "updateCameraAutoFocus(CONTROL)"}
    kinds = {0: "CONTROL", 1: "PREVIEW", 2: "CONFIG", 3: "SET"}
    site, kind = m.group(1), int(m.group(2))
    return f"{sites.get(site, site)} last_kind={kinds.get(kind, kind)}"


def classify(text: str) -> list[dict]:
    """Walk Clog text and classify each AF enable:1 attempt."""
    lines = text.splitlines()
    attempts = []
    for i, line in enumerate(lines):
        if AF_ENTRY not in line:
            continue
        t_start = secs(line)
        refusal = None
        result = None
        driver_lines = []
        idle_busy = False
        # Scan forward until the next AF entry or end of file.
        for j in range(i + 1, len(lines)):
            if AF_ENTRY in lines[j]:
                break
            ln = lines[j]
            if REFUSAL in ln and AF_SITE in ln:
                refusal = owner_of(ln)
            if IDLE_BUSY in ln:
                idle_busy = True
            if DRIVER_LINE.match(ln):
                driver_lines.append(ln[:90])
            if AF_RESULT_OK_PREFIX in ln:
                result = ln
                break
        t_end = secs(result) if result else None
        rec = {
            "line": i,
            "t_start": t_start,
            "elapsed_s": round(t_end - t_start, 3) if (t_start and t_end) else None,
            "result_line_present": result is not None,
            "ret": None,
            "gate_refusal": refusal,
            "idle_busy_print": idle_busy,
            "driver_lines": driver_lines,
        }
        if result:
            m = re.search(r"ret:(-?\d+)", result)
            rec["ret"] = int(m.group(1)) if m else None
        if refusal and not rec["result_line_present"]:
            rec["mode"] = "MODE_A_GATE_REFUSAL"
        elif refusal and rec["result_line_present"] and rec["ret"] == -1:
            # Refusal seen AND a result line printed: the refusal belongs to a
            # different waitCameraIdle in the same window. Do not conflate them.
            rec["mode"] = "MODE_B_DRIVER_REJECT_with_unrelated_refusal"
        elif rec["result_line_present"] and rec["ret"] == -1:
            rec["mode"] = ("MODE_C_UNATTRIBUTED" if not driver_lines
                           else "MODE_B_DRIVER_REJECT")
        elif rec["result_line_present"] and rec["ret"] == 0:
            rec["mode"] = "PASS"
        else:
            rec["mode"] = "NO_RESULT_NO_REFUSAL"
        attempts.append(rec)
    return attempts


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: analyze-af-iterations.py BUNDLE", file=sys.stderr)
        return 2
    bundle = sys.argv[1]
    summary_path = os.path.join(bundle, "summary.json")
    summary = json.load(open(summary_path)) if os.path.exists(summary_path) else []

    all_attempts: list[dict] = []
    per_iter = {}
    for name in sorted(os.listdir(bundle)):
        if not name.endswith("-Clog.delta.txt"):
            continue
        it = name.split("-")[0]
        raw = open(os.path.join(bundle, name), errors="replace").read()
        atts = classify(strip_ansi(raw))
        for a in atts:
            a["iteration"] = it
        per_iter[it] = atts
        all_attempts.extend(atts)

    modes: dict[str, int] = {}
    owners: dict[str, int] = {}
    elapsed = []
    for a in all_attempts:
        modes[a["mode"]] = modes.get(a["mode"], 0) + 1
        if a["gate_refusal"]:
            owners[a["gate_refusal"]] = owners.get(a["gate_refusal"], 0) + 1
        if a["elapsed_s"] is not None:
            elapsed.append(a["elapsed_s"])

    statuses = {}
    for r in summary:
        statuses[r.get("status")] = statuses.get(r.get("status"), 0) + 1

    print(f"bundle: {bundle}")
    print(f"iterations: {len(summary)}  socket verdicts: {statuses}")
    print(f"AF enable:1 attempts found in Clog: {len(all_attempts)}")
    print("\nfailure modes:")
    for k, v in sorted(modes.items(), key=lambda kv: -kv[1]):
        print(f"  {k:52s} {v}")
    if owners:
        print("\nwho held the lease when AF was refused:")
        for k, v in sorted(owners.items(), key=lambda kv: -kv[1]):
            print(f"  {k:52s} {v}")
    idle = sum(1 for a in all_attempts if a["idle_busy_print"])
    print(f"\n'--- waitCameraIdle busy' prints anywhere: {idle}")
    drv = [a for a in all_attempts if a["driver_lines"]]
    print(f"attempts with any camlib driver line in window: {len(drv)}")
    if elapsed:
        print(f"AF attempt duration: min={min(elapsed)}s max={max(elapsed)}s "
              f"n={len(elapsed)}")
    out = {"modes": modes, "owners": owners, "attempts": all_attempts}
    with open(os.path.join(bundle, "analysis.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    print(f"\nwrote {os.path.join(bundle, 'analysis.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
