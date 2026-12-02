#!/usr/bin/env python3
"""Which layer refuses shutter -2110? Fresh sessions, occurrence-counted trace correlation.

Findings that narrowed the problem (all on a healthy K-1 II, health proven by a real capture):
  * shutter DOES work -- the earlier "never returns ret:0" claim was wrong;
  * not value-specific: index 25 failed 5/5 in one session and succeeded 5/5 in another;
  * not preview-state dependent in the direction the 21 Nov handover claimed (interleaved sweep:
    preview ON 24/24 ok, preview OFF 22/24 ok);
  * the only reliable pattern is that failures cluster at the START of a fresh session.

So each attempt opens a NEW socket and writes immediately. The stage2 trace logs every call reaching
the pgphoto<->libgphoto2 boundary as `[stage2] setCameraConfig key=3 value="N" ret=R`. Those lines
repeat verbatim, so correlation must count occurrences: diffing sets of identical strings silently
reports "no new line" for a write that did reach the driver, which is exactly what an earlier version
of this script got wrong.

  * refusal with no corresponding trace occurrence -> pgphoto refused before entering the driver;
  * refusal with a corresponding trace occurrence  -> the refusal came from below pgphoto.
"""
import re
import socket
import subprocess
import time

HOST, PORT = "192.168.0.1", 9090
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "root@192.168.0.1"]
SESSIONS = 3
WRITES_PER_SESSION = 4


def trace_count() -> int:
    """Total traced SET calls across every Clog file.

    /app/Clog.txt rotates to 0 bytes and new lines land in /app/sd/system/log/Clog_NNNNNN.log, so
    counting only Clog.txt returns 0 and makes a write that DID reach the driver look like it never
    left pgphoto. Count occurrences across all files; a negative delta means rotation dropped files
    mid-measurement, which is unknown rather than zero.
    """
    out = subprocess.run(
        SSH + ["grep -rah -- 'setCameraConfig key=' /app/Clog.txt "
               "/app/sd/system/log/Clog_*.log 2>/dev/null | wc -l"],
        capture_output=True, text=True, timeout=45).stdout
    m = re.search(r"(\d+)", out)
    return int(m.group(1)) if m else 0


def trace_recent(n=3):
    out = subprocess.run(
        SSH + [f"grep -ah -- 'setCameraConfig key=' /app/Clog.txt 2>/dev/null | tail -{n}"],
        capture_output=True, text=True, timeout=30).stdout
    return [ln.strip()[-70:] for ln in out.splitlines() if "setCameraConfig key=" in ln]


def main() -> int:
    refusals = []
    ok = 0
    for sess in range(SESSIONS):
        s = socket.create_connection((HOST, PORT), timeout=10)
        s.settimeout(5.0)

        def send(code, payload="-100", sub=2):
            s.sendall(f"1&{code}&{sub}&{payload}#".encode("ascii"))

        def want(code, sec=7.0):
            # Wait out the whole deadline; the daemon idles between pushes.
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

        t0 = time.monotonic()
        send(820); want(820)
        send(823, "app:openpolaris-agent;ver:1;"); time.sleep(0.4)
        cam = ""
        for _ in range(3):
            send(286)
            cam = want(286, 5) or ""
            if "state:1" in cam:
                break
        if "state:1" not in cam:
            print(f"session {sess}: camera not ready ({cam[:60]}); stopping")
            s.close()
            break

        send(268)
        lst = want(268, 8) or ""
        m = re.search(r"R:([^;]*)", lst)
        opts = [x for x in (m.group(1).split(",") if m else []) if x]
        cur = re.search(r"V:([^;]*)", lst)
        cur_i = int(cur.group(1)) if cur and cur.group(1).isdigit() else 0
        alts = [i for i in range(len(opts)) if i != cur_i][:2] or [cur_i]
        print(f"\n--- session {sess}: V={cur_i} targets={alts} ---", flush=True)

        for k in range(WRITES_PER_SESSION):
            v = alts[k % len(alts)]
            before = trace_count()
            send(261, f"s:{v};")
            r = ret(want(261))
            el = round(time.monotonic() - t0, 2)
            time.sleep(0.5)
            delta = trace_count() - before
            if delta < 0:
                # Rotation dropped files between the two counts: unknown, not "no driver call".
                delta = max(delta, 0)
                print("  note: Clog rotated during measurement; driver_calls is unreliable here",
                      flush=True)
            print(f"  t={el:5.2f}s s:{v} -> ret={r:<7} driver_calls={delta}", flush=True)
            if r == "0":
                ok += 1
            else:
                refusals.append((sess, k, v, r, el, delta))
            time.sleep(0.6)

        send(261, f"s:{cur_i};"); want(261)
        s.close()
        time.sleep(2)

    print(f"\n=== {ok} ok / {len(refusals)} refused ===")
    if not refusals:
        print("  no refusal reproduced across these sessions; layer still unattributed")
    for sess, k, v, r, el, delta in refusals:
        layer = ("BEFORE the driver (no setCameraConfig call)" if delta == 0
                 else "reached the driver; refusal came from below pgphoto")
        print(f"  session{sess} write#{k} s:{v} ret={r} t={el}s driver_calls={delta} -> {layer}")
    print("recent traced calls:", trace_recent(3))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
