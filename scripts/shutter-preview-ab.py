#!/usr/bin/env python3
"""Does live-view state cause shutter -2110? Interleaved, to control for warm-up order.

The 21 Nov handover claimed the shutter write failed with preview ON and succeeded with preview OFF.
A first pass today appeared to show the opposite (OFF 2/8 failures, ON 0/8), but that ran OFF first,
so a warm-up effect explains it just as well. This alternates the two states round-robin.

Writes only shutter indices taken from the advertised list, and restores preview state at the end.
"""
import collections
import re
import socket
import sys
import time

HOST, PORT = "192.168.0.1", 9090
ROUNDS = 4
WRITES_PER_STATE = 6


def main() -> int:
    s = socket.create_connection((HOST, PORT), timeout=10)
    s.settimeout(5.0)

    def send(code, payload="-100", sub=2):
        s.sendall(f"1&{code}&{sub}&{payload}#".encode("ascii"))

    def want(code, sec=7.0):
        # Wait out the whole deadline: the daemon idles between pushes, so one
        # quiet recv interval must not be reported as a missing reply.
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
        print("ABORT: camera not ready:", cam[:100])
        return 3

    # Use two advertised shutter indices, never display names.
    send(268)
    lst = want(268, 10) or ""
    opts = [x for x in (re.search(r"R:([^;]*)", lst).group(1).split(",")
                        if re.search(r"R:([^;]*)", lst) else []) if x]
    cur = re.search(r"V:([^;]*)", lst)
    cur_i = int(cur.group(1)) if cur and cur.group(1).isdigit() else 0
    alts = [i for i in range(len(opts)) if i != cur_i][:2] or [cur_i]
    print(f"shutter V={cur_i} options={len(opts)} targets={alts}", flush=True)

    tally = {name: collections.Counter() for name in ("OFF", "ON")}
    detail = []
    try:
        for rnd in range(ROUNDS):
            for pv, name in ((0, "OFF"), (1, "ON")):
                send(291, f"state:{pv};")
                want(291)
                time.sleep(2)
                reported = re.search(r"state:(-?\d+)", want(292, 5) or "")
                for i in range(WRITES_PER_STATE):
                    v = alts[i % len(alts)]
                    send(261, f"s:{v};")
                    r = ret(want(261))
                    tally[name][r] += 1
                    detail.append((rnd, name, v, r))
                    time.sleep(1.2)
                print(f"round{rnd} set={pv} reported={reported.group(1) if reported else '?'} "
                      f"OFF={dict(tally['OFF'])} ON={dict(tally['ON'])}", flush=True)
    finally:
        send(291, "state:0;")
        want(291)
        time.sleep(2)
        print("restored preview:", want(292, 6))
        # Leave shutter where we found it.
        send(261, f"s:{cur_i};"); want(261)

    def rate(c):
        total = sum(c.values())
        ok = c.get("0", 0)
        return f"{ok}/{total} ok" if total else "no writes"

    print("\n=== SUMMARY ===")
    for name in ("OFF", "ON"):
        print(f"  preview {name}: {dict(tally[name])}  -> {rate(tally[name])}")
    s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
