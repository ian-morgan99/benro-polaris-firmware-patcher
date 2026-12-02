#!/usr/bin/env python3
"""Traced settings A/B on a healthy K-1 II.

Health is proven separately by a real capture, not by --probe (docs/KNOWN-FALSE-ALARMS.md #2).
Every write is followed by a read of the advertised list so `V:` is checked independently of `ret`,
because ret:0 alone has previously been reported for values the body never applied.

Shutter/EV/aperture are written with distinct values so each traced configType key is attributable.
"""
import re
import socket
import sys
import time

HOST = "192.168.0.1"
PORT = 9090


def main() -> int:
    s = socket.create_connection((HOST, PORT), timeout=10)
    s.settimeout(5.0)

    def send(code: int, payload: str = "-100", sub: int = 2) -> None:
        print(f"TX 1&{code}&{sub}&{payload}#", flush=True)
        s.sendall(f"1&{code}&{sub}&{payload}#".encode("ascii"))

    def frames(deadline: float):
        while time.time() < deadline:
            try:
                raw = s.recv(8192)
            except socket.timeout:
                continue
            if not raw:
                return
            for line in raw.decode("ascii", "replace").split("#"):
                line = line.strip()
                if line and not any(k in line[:6] for k in ("775@", "778@", "517@")):
                    yield line

    def want(code: int, sec: float = 8.0):
        for line in frames(time.time() + sec):
            if line.startswith(f"{code}@"):
                return line
        return None

    send(820); want(820)
    send(823, "app:openpolaris-agent;ver:1;"); time.sleep(1)
    cam = ""
    for _ in range(3):
        send(286)
        cam = want(286, 6) or ""
        if "state:1" in cam:
            break
        time.sleep(1)
    print("CAMERA", cam[:110], flush=True)
    if "state:1" not in cam:
        print("ABORT: camera not ready; refusing to attribute failures to settings")
        return 3

    def get_list(code: int):
        send(code)
        for line in frames(time.time() + 10):
            if line.startswith(f"{code}@"):
                v = re.search(r"V:([^;]*)", line)
                r = re.search(r"R:([^;]*)", line)
                opts = [x for x in (r.group(1).split(",") if r else []) if x]
                return (v.group(1) if v else None), opts, line
        return None, [], None

    results = []
    for label, set_code, get_code, key in (
        ("shutter", 261, 268, "s"),
        ("ev", 260, 267, "ev"),
        ("aperture", 276, 275, "f"),
    ):
        cur, opts, _ = get_list(get_code)
        print(f"\n=== {label}: current V={cur} n_options={len(opts)}", flush=True)
        if not opts:
            print(f"  SKIP {label}: advertised list empty, cannot pick a valid value")
            results.append((label, "no-list", None, None))
            continue
        try:
            cur_i = int(cur)
        except (TypeError, ValueError):
            cur_i = 0
        # Pick an advertised index that differs from the current one.
        tgt = next((i for i in range(len(opts)) if i != cur_i), None)
        if tgt is None:
            print(f"  SKIP {label}: only one advertised option")
            results.append((label, "single-option", None, None))
            continue
        payload = f"{key}:{tgt};"
        send(set_code, payload)
        ack = want(set_code, 8)
        ret = (re.search(r"ret:(-?\d+)", ack).group(1) if ack and re.search(r"ret:(-?\d+)", ack)
               else "TIMEOUT")
        time.sleep(2)
        after, _, _ = get_list(get_code)
        applied = (after == str(tgt))
        print(f"  SET {payload} -> ret={ret}; readback V={after} (wanted {tgt}) "
              f"applied={applied}", flush=True)
        results.append((label, ret, after, applied))
        # Restore so the rig is left as found.
        if ret == "0":
            send(set_code, f"{key}:{cur_i};")
            want(set_code, 8)
            time.sleep(1)

    print("\n=== SUMMARY (ret, readback V, applied) ===")
    for label, ret, after, applied in results:
        print(f"  {label:<9} ret={ret:<8} V={after} applied={applied}")
    s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
