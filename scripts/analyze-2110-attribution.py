#!/usr/bin/env python3
"""Attribute every `ret:-2110` in a Clog corpus to the layer that produced it.

Why this exists: -2110 has been reported as a camera/firmware refusal for many
rounds. It is not a gphoto or PTP code at all. In the shipped daemon it is written
at exactly one place (pr-publish/pgphoto-re/decompiled/gpManager.decompiled.c,
deal_camera_control_handler @ 0x1004e0):

    iVar1 = waitCameraIdle(500);
    if (iVar1 == -1) {
      cbParams.p.r = -0x83e;          /* -0x83e == -2110 */
    }

So -2110 means literally "waitCameraIdle(500) returned -1" -- the caller could not
acquire the camera lease within its budget. It says nothing about the body.

container/stage2_loader.c hooks waitCameraIdle itself (native_wait_camera_idle ->
native_claim_from, keyed on __builtin_return_address) and returns -1 on refusal.
Therefore our own gate is one producer of -2110. The question this script answers is
how big that share is, because the answer is not "all of it": builds predating the
gate also emit -2110, and attributing those to us would be a false positive of the
worst kind -- it would send a fix at the wrong layer.

Classification per -2110 line:
  OUR_GATE   a refusal for the same site within the preceding 3 lines
  NO_GATE    the file contains no refusals at all (gate absent from that build)
  UNEXPLAINED a refusal exists in the file but not near this line -- needs a look

Usage:
    analyze-2110-attribution.py [ROOT]      # default: docs/evidence
"""
from __future__ import annotations

import collections
import glob
import os
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
NEG = re.compile(r"ret[: ]?-2110")
REFUSE = re.compile(
    r"admission refused: site=([0-9a-f]+) kind=(\d+) owner_site=([0-9a-f]+) "
    r"last_owner_kind=(\d+).*?tid=(-?\d+) owner_tid=(-?\d+)")

SITES = {"100540": "deal_camera_control_handler",
         "102ba0": "updateLivePreView",
         "102ff0": "updateCameraAutoFocus"}
KINDS = {0: "CONTROL", 1: "PREVIEW", 2: "CONFIG", 3: "SET"}


def main() -> int:
    root = sys.argv[1] if len(sys.argv) > 1 else "docs/evidence"
    files = sorted(glob.glob(os.path.join(root, "**/*Clog*"), recursive=True))
    stats = collections.Counter()
    per_file = []
    site_pairs = collections.Counter()
    reentrant = collections.Counter()
    unexplained_samples = []

    for path in files:
        try:
            raw = open(path, errors="replace").read()
        except OSError:
            continue
        if "-2110" not in raw and "admission refused" not in raw:
            continue
        lines = ANSI.sub("", raw).splitlines()
        refusals = []
        for i, line in enumerate(lines):
            m = REFUSE.search(line)
            if m:
                refusals.append((i, m.groups()))
        negs = [i for i, line in enumerate(lines) if NEG.search(line)]
        if not negs and not refusals:
            continue

        for _, g in refusals:
            site, kind, osite, okind, tid, otid = g
            site_pairs[(SITES.get(site, site), KINDS.get(int(kind), kind),
                         SITES.get(osite, osite), KINDS.get(int(okind), okind))] += 1
            reentrant["same-thread" if tid == otid else "other-thread"] += 1

        n_gate = n_none = n_unexplained = 0
        for i in negs:
            near = [r for r, _ in refusals if r < i]
            if not refusals:
                n_none += 1
            elif near and (i - near[-1]) <= 3:
                n_gate += 1
            else:
                n_unexplained += 1
                if len(unexplained_samples) < 6:
                    ctx = lines[max(0, i - 2):i + 1]
                    unexplained_samples.append((path, i, [c[:110] for c in ctx]))
        stats["our_gate"] += n_gate
        stats["no_gate_in_build"] += n_none
        stats["unexplained"] += n_unexplained
        stats["neg_total"] += len(negs)
        stats["refusals"] += len(refusals)
        per_file.append((path, len(refusals), len(negs), n_gate, n_none, n_unexplained))

    print(f"corpus: {root}")
    print(f"files carrying -2110 or refusals: {len(per_file)}")
    print(f"admission refusals parsed: {stats['refusals']}")
    print(f"-2110 lines: {stats['neg_total']}\n")
    total = stats["neg_total"] or 1
    for key, label in (("our_gate", "attributed to our stage2 gate"),
                       ("no_gate_in_build", "build has no gate (cannot be ours)"),
                       ("unexplained", "UNEXPLAINED - needs investigation")):
        print(f"  {label:38} {stats[key]:>5}  ({100*stats[key]/total:.1f}%)")

    if reentrant:
        print("\nrefusal thread relationship:")
        for k, v in reentrant.most_common():
            print(f"  {k:16} {v}")
    print("\ntop (requester site/kind -> owner site/kind):")
    for k, v in site_pairs.most_common(8):
        print(f"  {k[0]}({k[1]}) blocked by {k[2]}({k[3]}): {v}")

    if unexplained_samples:
        print("\nUNEXPLAINED samples:")
        for path, i, ctx in unexplained_samples:
            print(f"  {os.path.basename(path)}:{i}")
            for c in ctx:
                print(f"      {c}")

    out = os.path.join(root, "2110-attribution.json")
    import json
    with open(out, "w") as fh:
        json.dump({"stats": dict(stats),
                   "site_pairs": {"|".join(k): v for k, v in site_pairs.items()},
                   "threads": dict(reentrant),
                   "per_file": [{"file": p, "refusals": r, "neg": n,
                                 "our_gate": g, "no_gate": ng, "unexplained": u}
                                for p, r, n, g, ng, u in per_file]}, fh, indent=2)
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
