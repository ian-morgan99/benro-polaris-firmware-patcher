#!/usr/bin/env python3
"""Read-only probe for the stage2 camera-admission gate (issue: v117 parameter regression).

Why this exists
---------------
On 6.0.0.54.117 with a K-1 II attached, every parameter read answers with the
sentinel ``-1`` and the head then serves a hard-coded fallback list
(``getCameraConfig from local configType N``). The cause is not recognition --
the body reports ``model:pentax k-1 mark ii;state:1`` -- it is that the stage2
admission gate leaks its claim, so every later config/set request is refused.

This probe reads the parameter codes only. It never sends a SET frame and never
fires the shutter, because the wire subtype for "set" is not documented anywhere
in this repository and guessing it risks double-firing capture (see
scripts/probe-b-list-and-held-bulb.py, which cost two real exposures doing exactly
that).

Clog 62 shows a complete ISO list served from local data after admission
failed. Check the rotating Clog over the probe window as well as the replies.
Exit 0 means well-formed lists with matching Clog traffic and no observed
local fallback. It cannot establish that the body applied a setting.
Exit 1 means a failed check, 2 means incomplete evidence or transport failure.
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cp", REPO / "scripts" / "canary-probe.py")
cp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)

# Codes observed in Clog.txt as the head's parameter reads. All are read requests
# (subtype 2, payload -100), which is what the head itself sends for a read.
CONFIG_CODES = {
    265: "iso",
    266: "white-balance",
    267: "exposure-compensation",
    268: "shutter-speed",
    275: "aperture",
}

REFUSE_RE = re.compile(
    r"admission refused: site=(?P<site>[0-9a-f]+) kind=(?P<kind>\d+) "
    r"owner_site=(?P<owner>[0-9a-f]+) last_owner_kind=(?P<lkind>\d+) "
    r"generation=(?P<gen>\d+)"
)


def ssh(ssh_host: str, cmd: str) -> str:
    try:
        out = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=25", ssh_host, cmd],
            capture_output=True, text=True, timeout=60,
        )
    except (subprocess.TimeoutExpired, OSError):
        return ""
    return out.stdout if out.returncode == 0 else ""


def clog_snapshot(ssh_host: str) -> list[str]:
    # Preserve rotation and line numbers. Counting the last 40 refusals
    # returned delta=0 once both snapshots were saturated (55 in Clog 62).
    return ssh(ssh_host, r"""
        file=$(ls -t /app/sd/system/log/Clog_*.log 2>/dev/null | head -1)
        [ -n "$file" ] || exit 1
        echo "$file"
        awk '/admission refused|getCameraConfig from local|SP_sendMsg success.*code\[(26[5-8]|275)\]/ {print NR, $0}' "$file"
    """).splitlines()


def option_count(payload: str) -> int:
    val = cp.field(payload, "V") or ""
    options = (cp.field(payload, "R") or "").removesuffix(",").split(",")
    if not (val.isascii() and val.isdecimal() and int(val) < len(options)):
        return 0
    return len(options) if all(item.strip() for item in options) else 0


def local_bind_for(host: str) -> str | None:
    """Source address the kernel would use to reach ``host``.

    The old default was a hardcoded workstation IP on the rig subnet. After a
    Wi-Fi re-join hands out a different address, binding to it fails with
    EADDRNOTAVAIL and the probe reports a transport failure that has nothing to
    do with the rig.
    """
    try:
        out = subprocess.run(["ip", "-4", "-o", "route", "get", host],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"\bsrc\s+(\S+)", out.stdout)
    return match.group(1) if match else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--bind", default=None,
                    help="local source address; derived from the route to --host if unset")
    ap.add_argument("--ssh-host", default="root@192.168.0.1")
    ap.add_argument("--rounds", type=int, default=3)
    args = ap.parse_args()

    if args.bind is None:
        args.bind = local_bind_for(args.host)

    if args.rounds < 1:
        ap.error("--rounds must be positive")
    before = clog_snapshot(args.ssh_host)
    if not before:
        print("No readable Clog baseline", file=sys.stderr)
        return 2
    print(f"Clog baseline: {before[0]}", flush=True)

    try:
        p = cp.Polaris(args.host, 9090, args.bind, timeout=10)
    except OSError as exc:
        print(f"transport failure: {exc}", file=sys.stderr)
        return 2

    failed = []
    try:
        p.send(284); p.wait_code(284, 5)
        p.send(820)
        auth = p.wait_code(820, 12)
        if cp.field(auth, "needed") == "1":
            print("device requires a password", file=sys.stderr)
            return 2
        p.send(823, payload="app:openpolaris-config-gate-probe;ver:1;")
        p.send(286)
        cam = p.wait_code(286, 10)
        print(f"CAMERA model={cp.field(cam,'model')} state={cp.field(cam,'state')} "
              f"storage={cp.field(cam,'storage')} photoFormat={cp.field(cam,'photoFormat')}",
              flush=True)

        if cp.field(cam, "state") != "1":
            print("Camera is not ready. Withholding parameter requests.")
            return 1
        for rnd in range(1, args.rounds + 1):
            print(f"\n--- round {rnd} ---", flush=True)
            for code, name in sorted(CONFIG_CODES.items()):
                p.send(code)
                try:
                    payload = p.wait_code(code, 8)
                except (TimeoutError, ConnectionError) as exc:
                    print(f"  {code} {name:<22} NO-REPLY ({exc})")
                    failed.append((code, name, "no-reply"))
                    continue
                val = cp.field(payload, "V")
                count = option_count(payload)
                if not count:
                    verdict = "sentinel" if payload.strip() == "-1" or val == "-1" else "invalid list/index"
                    failed.append((code, name, verdict))
                else:
                    verdict = f"wire V={val} options={count}"
                print(f"  {code} {name:<22} {verdict}")
            time.sleep(1.0)
    except (OSError, TimeoutError) as exc:
        print(f"transport failure: {exc}", file=sys.stderr)
        return 2
    finally:
        p.close()

    after = clog_snapshot(args.ssh_host)
    if after[:len(before)] != before:
        print("Clog unavailable, rotated or truncated during probe.")
        return 1 if failed else 2
    window = after[len(before):]
    local = [line for line in window if "getCameraConfig from local" in line]
    refusals = [m.groupdict() for line in window if (m := REFUSE_RE.search(line))]
    print(f"\nClog window: {len(refusals)} refusals, {len(local)} local reads")
    seen: dict[tuple, int] = {}
    for r in refusals:
        key = (r["site"], r["kind"], r["owner"], r["lkind"], r["gen"])
        seen[key] = seen.get(key, 0) + 1
    for (site, kind, owner, lkind, gen), n in sorted(seen.items(), key=lambda kv: -kv[1]):
        print(f"  x{n:<3} site={site} kind={kind} owner_site={owner} "
              f"last_owner_kind={lkind} generation={gen}")

    if failed or local:
        print("\nVERDICT: invalid/missing replies or local fallback in probe window")
        for code, name, why in failed:
            print(f"  {code} {name}: {why}")
        return 1
    replies = Counter(int(m[1]) for line in window
                      if (m := re.search(r"SP_sendMsg success.*code\[(\d+)\]", line)))
    if any(replies[code] < args.rounds for code in CONFIG_CODES):
        print("Clog does not yet cover all parameter replies. Freshness unknown.")
        return 2
    print("\nVERDICT: valid wire lists, no local fallback recorded in this window")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
