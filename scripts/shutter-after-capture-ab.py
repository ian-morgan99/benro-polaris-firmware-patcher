#!/usr/bin/env python3
"""Is a shutter write after a capture actually refused, or was I just racing the exposure?

The stress run showed shutter writes timing out immediately after `264` subtype 4. That is not
evidence of a defect: issue #306 measured a ~39 s gap between `will captureImage` and
`captureImageEvent` on a K-1 II, so a shutter write issued 0.3 s after the capture request lands while
the body is mid-exposure. A timeout there is expected busy behaviour, not a refusal -- recording it as
a finding would be exactly the kind of false alarm this file exists to prevent.

This run waits for the capture lifecycle to reach a terminal state before writing shutter, and times
each phase separately:
  * during exposure  -> expect busy/timeout (correct behaviour, not a bug)
  * after completion -> expect ret:0
Trace correlation counts occurrences of `setCameraConfig key=3` in Clog before and after each write,
because the lines repeat verbatim and set-difference silently misses real calls.
"""
import re
import socket
import subprocess
import time

HOST, PORT = "192.168.0.1", 9090
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "root@192.168.0.1"]
CAPTURE_TIMEOUT_S = 90.0


def trace_count() -> int:
    """Total traced shutter SET calls across every Clog file.

    /app/Clog.txt rotates to 0 bytes and new lines land in /app/sd/system/log/Clog_NNNNNN.log, so
    counting only Clog.txt silently returns 0 -- which reads as "the write never reached the driver"
    when in fact the trace is present in a rotated file. That is the same false-alarm class as
    grepping the wrong log for the [stage2] marker.
    """
    out = subprocess.run(
        SSH + ["grep -rah -- 'setCameraConfig key=3' /app/Clog.txt "
               "/app/sd/system/log/Clog_*.log 2>/dev/null | wc -l"],
        capture_output=True, text=True, timeout=45).stdout
    m = re.search(r"(\d+)", out)
    return int(m.group(1)) if m else 0


def main() -> int:
    s = socket.create_connection((HOST, PORT), timeout=10)
    s.settimeout(5.0)

    def send(code, payload="-100", sub=2):
        s.sendall(f"1&{code}&{sub}&{payload}#".encode("ascii"))

    def want(code, sec=8.0):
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
    if "state:1" not in cam:
        print("ABORT camera not ready:", cam[:100])
        return 3

    send(268)
    lst = want(268, 8) or ""
    m = re.search(r"R:([^;]*)", lst)
    opts = [x for x in (m.group(1).split(",") if m else []) if x]
    cur = re.search(r"V:([^;]*)", lst)
    cur_i = int(cur.group(1)) if cur and cur.group(1).isdigit() else 0
    alts = [i for i in range(len(opts)) if i != cur_i][:2] or [cur_i]
    print(f"shutter V={cur_i} targets={alts}", flush=True)

    for trial in range(2):
        v = alts[trial % len(alts)]

        # --- Phase A: write shutter while an exposure is in flight (expect busy) ---
        send(264, "state:1;bulb:0;c:-1;", sub=4)
        first = want(264, 10)
        pre = trace_count()
        send(261, f"s:{v};")
        during = ret(want(261, 8))
        during_calls = trace_count() - pre
        print(f"trial{trial} capture started ({(first or '')[:24]}) "
              f"shutter-during-exposure -> {during} (driver_calls={during_calls})", flush=True)

        # --- Wait for the capture lifecycle to actually finish (#306: up to ~39 s) ---
        t0 = time.monotonic()
        states = []
        terminal = None
        while time.monotonic() - t0 < CAPTURE_TIMEOUT_S:
            line = want(264, 10)
            if not line:
                continue
            st = re.search(r"state:(-?\d+)", line)
            val = st.group(1) if st else "?"
            states.append(val)
            if val == "0" or (val.startswith("-") and val != "-1"):
                terminal = val
                break
        waited = round(time.monotonic() - t0, 1)
        print(f"trial{trial} capture lifecycle={states} terminal={terminal} after {waited}s",
              flush=True)

        # --- Phase B: write shutter now that the body is idle (expect ret:0) ---
        time.sleep(2)
        pre = trace_count()
        send(261, f"s:{v};")
        after = ret(want(261, 8))
        after_calls = trace_count() - pre
        print(f"trial{trial} shutter-after-completion -> {after} (driver_calls={after_calls})",
              flush=True)
        time.sleep(3)

    send(291, "state:0;"); want(291)
    send(261, f"s:{cur_i};"); want(261)
    print("\nIf during-exposure times out but after-completion returns ret:0, the stress result was\n"
          "a race with the exposure (#306), not a shutter defect.")
    s.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
