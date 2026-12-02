#!/usr/bin/env python3
"""Is shutter -2110 an early-session transient? Fresh session, writes timed from connect.

Two prior observations have to be reconciled:
  * 21 Nov handover: shutter refused with preview ON, succeeded with preview OFF.
  * Today's interleaved sweep: preview ON 24/24 ok, preview OFF 22/24 ok -- and both failures
    fell in the first block of the whole run, before any preview toggle had taken effect.

Those two are inconsistent, so this run removes preview from the experiment entirely: one fresh
session, twelve shutter writes alternating two advertised indices, each stamped with the elapsed
time since connect. If failures cluster at t=0 it is a warm-up/session-establishment effect; if they
are spread evenly it is genuinely intermittent.
"""
import re
import socket
import time

HOST, PORT = "192.168.0.1", 9090
WRITES = 12


def main() -> int:
    t0 = time.monotonic()
    s = socket.create_connection((HOST, PORT), timeout=10)
    s.settimeout(5.0)

    def send(code, payload="-100", sub=2):
        s.sendall(f"1&{code}&{sub}&{payload}#".encode("ascii"))

    def want(code, sec=7.0):
        end = time.time() + sec
        while time.time() < end:
            try:
                raw = s.recv(8192)
            except socket.timeout:
                continue
            if not raw:
                return None
            for line in raw.decode("ascii", "replace").split("#"):
                if line.startswith(f"{code}@"):
                    return line
        return None

    def ret(line):
        m = re.search(r"ret:(-?\d+)", line or "")
        return m.group(1) if line and m else ("TIMEOUT" if not line else "no-ret")

    send(820); want(820)
    send(823, "app:openpolaris-agent;ver:1;"); time.sleep(1)
    cam = ""
    for _ in range(3):
        send(286)
        cam = want(286, 6) or ""
        if "state:1" in cam:
            break
        time.sleep(1)
    if "state:1" not in cam:
        print("ABORT camera not ready:", cam[:100])
        return 3

    send(268)
    lst = want(268, 10) or ""
    m = re.search(r"R:([^;]*)", lst)
    opts = [x for x in (m.group(1).split(",") if m else []) if x]
    cur = re.search(r"V:([^;]*)", lst)
    cur_i = int(cur.group(1)) if cur and cur.group(1).isdigit() else 0
    alts = [i for i in range(len(opts)) if i != cur_i][:2] or [cur_i]
    print(f"shutter V={cur_i} targets={alts} ({[opts[i] for i in alts]})", flush=True)

    fails, oks = [], []
    for i in range(WRITES):
        v = alts[i % len(alts)]
        send(261, f"s:{v};")
        r = ret(want(261))
        el = time.monotonic() - t0
        (oks if r == "0" else fails).append((i, v, r, round(el, 2)))
        print(f"  t={el:5.2f}s write#{i} s:{v} -> {r}", flush=True)
        time.sleep(1.0)

    send(261, f"s:{cur_i};"); want(261)
    print(f"\n=== {len(oks)} ok / {len(fails)} failed ===")
    if fails:
        print("failures at:", [(f[0], f[3]) for f in fails])
        first_ok = min((o[3] for o in oks), default=None)
        last_fail = max((f[3] for f in fails), default=None)
        print(f"last failure t={last_fail}s, first success t={first_ok}s")
    s.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
