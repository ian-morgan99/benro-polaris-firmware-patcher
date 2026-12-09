#!/usr/bin/env python3
"""Prove the background grab still DELIVERS FRAMES on real hardware.

The companion check (verify-bg-grab-on-device.py) proved the accept thread is no longer
blocked. That alone is not enough: a fix that answers 502 instantly forever would score
perfectly on latency and destroy live view. This one watches for a frame the child
actually fetched from the head's real pgphoto stream -- the file must change from the
11-byte seed to a real ~20 KB JPEG, and /api/snapshot must start answering 200 with an
age header.

Runs the cross-compiled build on :8099 with its own snapshot path; the running service
on :8090 is not touched.
"""
import subprocess
import sys
import time
import urllib.error
import urllib.request

HOST = "192.168.0.1"
PORT = 8099
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=25", f"root@{HOST}"]


def sh(cmd, t=90):
    return subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=t).stdout


def snap():
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(f"http://{HOST}:{PORT}/api/snapshot?t={t0}", timeout=25) as r:
            return r.status, len(r.read()), r.headers.get("X-Polaris-Frame-Age-Sec"), \
                (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, 0, None, (time.monotonic() - t0) * 1000.0
    except Exception as e:
        return -1, 0, None, (time.monotonic() - t0) * 1000.0


def arm_preview(on):
    """Arm preview through the RUNNING service's control path (:8090 -> :9090), which is
    what the WebUI does. The isolated instance shares the same head, so the stream it
    grabs from is the same one."""
    import urllib.parse
    d = urllib.parse.urlencode({"cmd": "291", "args": f"state:{1 if on else 0};"}).encode()
    try:
        with urllib.request.urlopen(f"http://{HOST}:8090/api/link/send", data=d, timeout=15) as r:
            return r.read()[:40].decode(errors="replace")
    except Exception as e:
        return f"({type(e).__name__})"


def main():
    print("== seed an 11-byte frame so the child has something to replace ==")
    sh("mkdir -p /tmp/bgfix-astro; rm -f /tmp/bgfix-snap.jpg*; "
       "printf '\\xff\\xd8\\xff\\xdb\\x00\\x05\\x01\\x02\\x03\\xff\\xd9' > /tmp/bgfix-snap.jpg")
    print(sh("ls -l /tmp/bgfix-snap.jpg | tr -s ' ' | cut -d' ' -f5,9").strip())

    print("\n== arm preview on the head ==")
    print("  ", arm_preview(True))
    time.sleep(4)

    # Production defaults (fresh=12, refresh-ahead=6) deliberately left unset: the 502
    # gap this check looks for only appears at the real window size, and a test that runs
    # with fresh=1 would pass while shipping a freeze.
    sh("nohup /tmp/bgfix --port 8099 --lat 55.95 --lon -3.19 --astro /tmp/bgfix-astro "
       "--mount-host 127.0.0.1 --snap-jpg /tmp/bgfix-snap.jpg > /tmp/bgfix.log 2>&1 & "
       "sleep 2; ps 2>/dev/null | grep -c '[b]gfix'")
    if sh("ps 2>/dev/null | grep -c '[b]gfix'").strip() in ("0", ""):
        print("FAILED to start:\n" + sh("head -8 /tmp/bgfix.log"))
        return 1
    print("\n== poll once a second for 45 s: frames delivered, and no refusal gap ==")
    got200 = 0
    sizes = []
    codes = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < 45:
        code, n, age, ms = snap()
        dt = round(time.monotonic() - t0, 1)
        codes.append(code)
        if code == 200 and n > 11:
            got200 += 1
            sizes.append(n)
            print(f"  {dt:5.1f}s  200  {n:6d} bytes  age={age}s  {ms:6.0f} ms  <-- real frame")
        else:
            print(f"  {dt:5.1f}s  {code}  {n:6d} bytes  {ms:6.0f} ms")
        time.sleep(1.0)

    # Longest run of consecutive refusals. One at the very start (cold cache, before the
    # first child lands) is expected and fine; a repeating gap every ~5 s is the freeze
    # this fix introduced once polls stopped blocking.
    longest = run = 0
    for c in codes:
        run = run + 1 if c != 200 else 0
        longest = max(longest, run)
    print(f"\n  served {got200}/{len(codes)} polls; longest consecutive refusal run: "
          f"{longest} s")

    print("\n== what is on disk now ==")
    print(sh("ls -l /tmp/bgfix-snap.jpg* 2>/dev/null | tr -s ' ' | cut -d' ' -f5,9").strip())
    print(sh("head -c 4 /tmp/bgfix-snap.jpg | od -An -tx1 2>/dev/null").strip() or "   (unreadable)")

    ok = got200 > 0 and sizes and max(sizes) > 1000 and longest <= 8
    print("\n== verdict ==")
    if ok:
        print(f"   PASS: {got200}/{len(codes)} polls served a real frame "
              f"({min(sizes)}-{max(sizes)} bytes), longest refusal run {longest} s. "
              f"Live view works and the accept thread stayed free.")
    else:
        print(f"   FAIL: served {got200}/{len(codes)}, longest refusal run {longest} s. "
              f"A repeating gap means polls are refused while a child grab runs -- "
              f"faster than the old stall, but still a freeze.")
        print(sh("tail -12 /tmp/bgfix.log"))
    arm_preview(False)
    sh("pkill -f '/tmp/bgfix' 2>/dev/null; rm -rf /tmp/bgfix-astro /tmp/bgfix-snap.jpg*; echo cleaned")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
