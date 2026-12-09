#!/usr/bin/env python3
"""Verify the background-grab build on real armv7l hardware, in isolation.

Starts /tmp/bgfix (the cross-compiled polaris-httpd carrying the fix) on the device at
:8099 with its own --astro dir and its own --snap-jpg, so the running polaris-httpd on
:8090 is never touched or restarted. Then measures the property the fix is supposed to
establish, against the head's REAL pgphoto stream rather than a fixture:

    while one /api/snapshot grab is in flight, /api/state, /api/version and
    POST /api/link/send must answer in milliseconds.

Those three are the ones that matter for this issue: /api/link/send is how shutter
release (264) and AF/MF drive (262) leave the process, and the pre-fix measurement was
6140 ms on exactly that path. Every probe runs in its own thread -- an earlier version
that issued them sequentially produced a wrong conclusion, because the probes queued
behind each other instead of behind the grab.

Nothing is installed, nothing is restarted, and the process is killed at the end.
"""
import importlib.util
import json
import pathlib
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

HOST = "192.168.0.1"
DEV_PORT = 8099
CONTROL_PORT = 9090
REPO = pathlib.Path(__file__).resolve().parent.parent
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=25", f"root@{HOST}"]


def hold_preview():
    """Open control code 291 and keep it open. Returns the socket or None.

    Preview is requested on the control socket, not over HTTP, and the stream belongs
    to whoever asked for it. If this process exits mid-run the head stops producing
    frames, so the holder must outlive every probe. Without preview there is no grab
    in flight to be slow behind, and the latency numbers prove nothing.
    """
    try:
        spec = importlib.util.spec_from_file_location(
            "canary_probe", str(REPO / "scripts" / "canary-probe.py"))
        cp = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        sys.modules.setdefault("canary_probe", cp)
        spec.loader.exec_module(cp)  # type: ignore[union-attr]
        ctl = cp.Polaris(HOST, CONTROL_PORT, None, timeout=10)
        ctl.send(291, payload="state:1;")
        ack = ctl.wait_code(291, 15)
        print(f"   preview start ack={ack}")
        if "ret:0" not in (ack or ""):
            print("   WARNING: preview did not start; a grab may never be exercised")
        return ctl
    except Exception as exc:  # noqa: BLE001 - a failed hold must not fake a result
        print(f"   WARNING: could not hold preview open ({exc})")
        return None


def sh(cmd, t=60):
    return subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=t).stdout


def get(path, timeout=25):
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(f"http://{HOST}:{DEV_PORT}{path}", timeout=timeout) as r:
            return r.status, r.read(), (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.monotonic() - t0) * 1000.0
    except Exception as e:
        return -1, str(e).encode(), (time.monotonic() - t0) * 1000.0


def post_link(cmd, args="", timeout=25):
    t0 = time.monotonic()
    d = urllib.parse.urlencode({"cmd": str(cmd), "args": args}).encode()
    try:
        with urllib.request.urlopen(f"http://{HOST}:{DEV_PORT}/api/link/send",
                                    data=d, timeout=timeout) as r:
            return r.status, r.read(), (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.monotonic() - t0) * 1000.0
    except Exception as e:
        return -1, str(e).encode(), (time.monotonic() - t0) * 1000.0


def main():
    print("== 1. does the ARM binary execute on the device? ==")
    # busybox timeout wants -t; plain `timeout 3` fails with "can't execute '3'"
    # and rc=0, which reads like a pass while testing nothing.
    out = sh("timeout -t 3 /tmp/bgfix --nope 2>&1 | head -3; echo rc=$?")
    print(out.strip() or "   (no output)")

    print("\n== 2. start it isolated on :8099 (running :8090 untouched) ==")
    ctl = hold_preview()
    sh("mkdir -p /tmp/bgfix-astro; rm -f /tmp/bgfix-snap.jpg; "
       "printf '\\xff\\xd8\\xff\\xdb\\x00\\x05\\x01\\x02\\x03\\xff\\xd9' > /tmp/bgfix-snap.jpg")
    # Freshness 1 s so every poll wants a refresh and a child grab is actually issued;
    # retry backoff 0 so a failure does not mask the behaviour under test.
    sh("POLARIS_SNAP_FRESH_SEC=1 POLARIS_SNAP_RETRY_SEC=0 "
       "nohup /tmp/bgfix --port 8099 --lat 55.95 --lon -3.19 --astro /tmp/bgfix-astro "
       "--mount-host 127.0.0.1 --snap-jpg /tmp/bgfix-snap.jpg > /tmp/bgfix.log 2>&1 & "
       "sleep 2; ps 2>/dev/null | grep -c '[b]gfix'")
    alive = sh("ps 2>/dev/null | grep -c '[b]gfix'").strip()
    if alive in ("0", ""):
        print("   FAILED to start. log:")
        print(sh("head -8 /tmp/bgfix.log"))
        return 1
    print(f"   running (match count {alive})")
    print(sh("head -2 /tmp/bgfix.log").strip())

    try:
        print("\n== 3. baseline with no grab in flight ==")
        base = {}
        for name, fn in (("state", lambda: get("/api/state")),
                         ("version", lambda: get("/api/version")),
                         ("linksend292", lambda: post_link(292))):
            code, _b, ms = fn()
            base[name] = ms
            print(f"   {name:12s} code={code} {ms:7.1f} ms")

        print("\n== 4. concurrent probes while a real grab is in flight ==")
        rows = []
        for trial in range(1, 6):
            res = {}

            def grab():
                res["g"] = get("/api/snapshot", timeout=30)

            th = threading.Thread(target=grab)
            th.start()
            time.sleep(0.4)
            probes = {}

            def run(name, fn):
                probes[name] = fn()

            ts = []
            for name, fn in (("state", lambda: get("/api/state")),
                             ("version", lambda: get("/api/version")),
                             ("linksend264", lambda: post_link(264, "mode:single;")),
                             ("media", lambda: get("/api/media/list"))):
                t = threading.Thread(target=run, args=(name, fn))
                ts.append(t)
                t.start()
            for t in ts:
                t.join(timeout=35)
            th.join(timeout=35)
            g = res.get("g", (-1, b"", float("nan")))
            row = {"trial": trial, "grab_code": g[0], "grab_ms": round(g[2])}
            for k, (c, _b, ms) in probes.items():
                row[k] = f"{c}/{round(ms)}"
            rows.append(row)
            print(f"   trial {trial}: grab={g[0]} {round(g[2]):5d} ms | " +
                  "  ".join(f"{k}={v}" for k, v in row.items() if "/" in str(v)))
            time.sleep(1.0)

        print("\n== 5. child / zombie hygiene ==")
        print(sh("ps 2>/dev/null | awk '$2 ~ /Z/ {print \"  zombie:\", $0}' | head -5")
              .strip() or "   no zombies")
        print(sh("ls -l /tmp/bgfix-snap.jpg* 2>/dev/null | tr -s ' ' | cut -d' ' -f5,9")
              .strip() or "   (no snapshot file)")

        worst = 0.0
        worst_name = ""
        for r in rows:
            for k in ("state", "version", "linksend264", "media"):
                if "/" in str(r.get(k, "")):
                    ms = float(str(r[k]).split("/")[1])
                    if ms > worst:
                        worst, worst_name = ms, k
        print("\n== verdict ==")
        print(f"   slowest concurrent probe: {worst_name} at {worst:.0f} ms")

        # Did a grab actually happen? The seed file is 11 bytes; a real frame is tens
        # of KB. If it never grew, no child ever delivered one during this run, so
        # "while a grab is in flight" was never exercised and the latency numbers only
        # prove that answering from an empty cache is fast. That is a different claim,
        # and reporting it as a PASS would be exactly the kind of hollow green this
        # project keeps having to walk back.
        snap_size = sh("wc -c < /tmp/bgfix-snap.jpg 2>/dev/null").strip()
        try:
            snap_bytes = int(snap_size)
        except ValueError:
            snap_bytes = 0
        grabbed = snap_bytes > 1024
        print(f"   snapshot file after the run: {snap_bytes} bytes "
              f"-> {'a real grab completed' if grabbed else 'NO grab ever delivered a frame'}")

        ok = worst < 1500.0 and grabbed
        if worst >= 1500.0:
            print("   FAIL: something is still blocking the accept thread")
        elif not grabbed:
            print("   INCONCLUSIVE: probes stayed fast, but no grab was ever in flight to"
                  " block them.")
            print("               Preview is likely off -- hold code 291 open (see"
                  " liveview-cadence.py --preview) and re-run.")
        else:
            print("   PASS: orders and reads are no longer held behind a live-view grab")

        with open("out/bg-grab-on-device.json", "w") as f:
            json.dump({"host": HOST, "port": DEV_PORT, "baseline_ms": {k: round(v) for k, v in base.items()},
                       "trials": rows, "worst_ms": round(worst), "pass": ok,
                       "snapshot_bytes": snap_bytes, "grab_observed": grabbed}, f, indent=2)
        print("   wrote out/bg-grab-on-device.json")
        return 0 if ok else 1
    finally:
        if ctl is not None:
            try:
                ctl.send(291, payload="state:0;")
                ctl.close()
            except Exception:
                pass
        sh("pkill -f '/tmp/bgfix' 2>/dev/null; rm -rf /tmp/bgfix-astro /tmp/bgfix-snap.jpg; echo cleaned")


if __name__ == "__main__":
    sys.exit(main())
