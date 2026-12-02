#!/usr/bin/env python3
"""Two questions in one run, on a healthy body.

Q1: is -2110 value-specific or first-write-only? Earlier today alternating indices 25/20 produced
6 failures out of 10 (index 25 failed 5/5), while a later run using indices 0/1 failed only the very
first write. Those cannot both be "first write only", so this writes one index repeatedly, then the
other.

Q2: does a -2110 refusal reach setCameraConfig at all? The stage2 trace logs every call that reaches
the pgphoto<->libgphoto2 boundary with key/value/ret. If a -2110 has no matching trace line, pgphoto
refused it before the driver was ever entered; if it does, the refusal came from below.

Clog is captured around each write so the two can be correlated by timestamp.
"""
import re
import socket
import subprocess
import time

HOST, PORT = "192.168.0.1", 9090
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "root@192.168.0.1"]


def clog_lines():
    """Traced SET calls across every Clog file, newest last.

    /app/Clog.txt rotates to 0 bytes while new lines land in /app/sd/system/log/Clog_NNNNNN.log, so
    grepping only Clog.txt returns nothing -- which makes writes that DID reach the driver look like
    they never left pgphoto (docs/KNOWN-FALSE-ALARMS.md #12). Files are walked oldest-to-newest with
    `tac` (BusyBox has no `tail -r`) so the trailing lines really are the newest.
    """
    cmd = ("strip() { tr -d '\\033' | sed 's/\\[[0-9;]*m//g'; }; "
           'for f in $(ls -t /app/Clog.txt /app/sd/system/log/Clog_*.log 2>/dev/null | tac); do '
           '  grep -ahE "setCameraConfig key=" "$f" 2>/dev/null | strip; '
           'done | tail -40')
    out = subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=45).stdout
    return [ln.strip() for ln in out.splitlines() if "setCameraConfig key=" in ln]


def main() -> int:
    s = socket.create_connection((HOST, PORT), timeout=10)
    s.settimeout(5.0)

    def send(code, payload="-100", sub=2):
        s.sendall(f"1&{code}&{sub}&{payload}#".encode("ascii"))

    def want(code, sec=7.0):
        # A single recv timeout must not end the search: the device idles between
        # pushes, so returning here would report "camera not ready" on a healthy
        # body simply because 286 arrived after one quiet interval.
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
    # Ask for camera state rather than waiting for an unsolicited push: the daemon
    # does not always emit 286 after registration, and treating a missing push as
    # "not ready" aborts a perfectly healthy rig.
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
    print(f"shutter V={cur_i} ({opts[cur_i] if opts else '?'}) n={len(opts)}", flush=True)

    before = len(clog_lines())
    rows = []
    for idx in (25, 0):
        if idx >= len(opts):
            continue
        print(f"\n--- index {idx} ({opts[idx]}), 5 consecutive writes ---", flush=True)
        for k in range(5):
            send(261, f"s:{idx};")
            r = ret(want(261))
            time.sleep(0.8)
            lines = clog_lines()
            new = lines[before:]
            before = len(lines)
            traced = [ln for ln in new if f'value="{idx}"' in ln]
            rows.append((idx, k, r, len(new), bool(traced)))
            print(f"  write#{k} s:{idx} -> ret={r:<7} trace_lines={len(new)} "
                  f"traced_for_this_value={'YES' if traced else 'NO'}", flush=True)
            time.sleep(0.6)

    send(261, f"s:{cur_i};"); want(261)
    print("\n=== SUMMARY ===")
    for idx in sorted({r[0] for r in rows}):
        sub = [r for r in rows if r[0] == idx]
        ok = sum(1 for r in sub if r[2] == "0")
        traced = sum(1 for r in sub if r[4])
        print(f"  index {idx:<3} {ok}/{len(sub)} ok; reached driver in {traced}/{len(sub)}")
        print(f"    rets={[r[2] for r in sub]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
