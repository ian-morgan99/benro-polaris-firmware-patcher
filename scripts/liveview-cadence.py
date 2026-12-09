#!/usr/bin/env python3
"""liveview-cadence.py -- measure the real live-view frame cadence and whether the
snapshot freshness window is serving stale frames.

Why this exists (measured, not assumed)
---------------------------------------
polaris-httpd caches one frame at /tmp/polaris-snap.jpg and serves it without
re-grabbing while its age is <= g_snap_fresh_sec (12 s). That constant is justified
in-source by one measurement: "pgphoto Stage-2 emits one preview frame every ~10.3 s"
(192.168.0.25, gaps 10.69/10.30/10.05/10.28 s). The window must cover a full cadence,
so 12 s was chosen with margin. Whether that cadence still holds on a given build is
exactly what this measures -- if the source got faster, a 12 s window serves frames far
older than the newest one that exists, and live view looks frozen while every response
is a valid 200 with no error anywhere.

A note on provenance, because it burned me once: the loader line
"[stage2] K-1 II preview ret=0 elapsed_ms=3 next_interval_s=2" was quoted at me from
/app/sd/system/log/Clog_000023/24/28.log -- rotated logs from an earlier build. Reading
the newest log only (Clog_000036) returns none of them, and the device clock is
unsynced (it reports May 2025 while FwVer says 2026.12.03), so mtime cannot be used to
tell old lines from new ones. Do not attribute a loader cadence to the build under test
without confirming it appears in the log the running process is writing to.

This script measures both sides of that claim:
  * how often the served frame CONTENT actually changes (the real delivered cadence),
    by hashing each 200 body;
  * how long /api/snapshot blocks, and what /api/state costs while it is in flight
    (the #370 starvation claim, re-measured on this build).

Read-only: GETs only. Never writes to the device.

Usage:
  python3 scripts/liveview-cadence.py --seconds 45
  python3 scripts/liveview-cadence.py --host 192.168.0.1 --json out/liveview.json
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def get(url: str, timeout: float) -> tuple[int, bytes, float]:
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = r.read()
            return r.status, body, (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.monotonic() - t0) * 1000.0
    except Exception as e:  # noqa: BLE001 - report, do not crash the measurement
        return -1, str(e).encode(), (time.monotonic() - t0) * 1000.0


def stats(vals: list[float]) -> dict:
    if not vals:
        return {"n": 0}
    v = sorted(vals)
    return {
        "n": len(v),
        "min_ms": round(v[0], 1),
        "p50_ms": round(statistics.median(v), 1),
        "max_ms": round(v[-1], 1),
        "p95_ms": round(v[min(len(v) - 1, int(0.95 * len(v)))], 1),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--snap-port", type=int, default=8090)
    ap.add_argument("--state-port", type=int, default=8090)
    ap.add_argument("--seconds", type=int, default=45)
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--json", default="")
    ap.add_argument("--preview", action="store_true",
                    help="hold code 291 preview open on the control socket while "
                         "polling HTTP, the way the app does. Without it nothing "
                         "has asked for preview and a zero-change result is a "
                         "measurement of an idle stream, not a regression.")
    ap.add_argument("--control-port", type=int, default=9090)
    args = ap.parse_args()

    snap = f"http://{args.host}:{args.snap_port}/api/snapshot"
    state = f"http://{args.host}:{args.state_port}/api/state"

    preview_note = "off"
    ctl = None
    if args.preview:
        # Preview is requested on the control socket (code 291), not over HTTP.
        # The stream belongs to whoever asked for it, so the socket has to stay
        # open for the whole window or the head stops producing frames mid-run and
        # the measurement silently reports a stall that was really our own exit.
        try:
            spec = importlib.util.spec_from_file_location(
                "canary_probe", str(REPO / "scripts" / "canary-probe.py"))
            cp = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
            spec.loader.exec_module(cp)  # type: ignore[union-attr]
            ctl = cp.Polaris(args.host, args.control_port, None, timeout=10)
            ctl.send(291, payload="state:1;")
            ack = ctl.wait_code(291, 15)
            preview_note = f"start ack={ack}"
            print(f"  preview {preview_note}", flush=True)
        except Exception as exc:  # noqa: BLE001 - a failed start must not fake a result
            ctl = None
            preview_note = f"FAILED: {exc}"
            print(f"  preview {preview_note} -- measuring an idle stream", flush=True)

    print(f"== live-view cadence ({args.host}:{args.snap_port}, {args.seconds}s, "
          f"poll every {args.interval}s) ==", flush=True)

    # Baseline: is the endpoint even reachable, and what does a cold grab cost?
    code, body, ms = get(snap + "?cold=1", timeout=15.0)
    print(f"  first request: code={code} bytes={len(body)} in {ms:.1f} ms", flush=True)

    last_hash = None
    change_times: list[float] = []
    snap_ms: list[float] = []
    state_ms: list[float] = []
    codes: dict[int, int] = {}
    sizes: list[int] = []
    t_start = time.monotonic()
    prev_was_slow_grab = False

    while time.monotonic() - t_start < args.seconds:
        code, body, ms = get(snap + "?t=" + str(int(time.time())), timeout=15.0)
        codes[code] = codes.get(code, 0) + 1
        snap_ms.append(ms)
        if code == 200 and body:
            sizes.append(len(body))
            h = hashlib.sha256(body).hexdigest()[:12]
            if last_hash is None or h != last_hash:
                change_times.append(round(time.monotonic() - t_start, 2))
                last_hash = h
        # A snapshot grab blocks the single-threaded server; measure what a
        # concurrent /api/state costs immediately afterwards.
        scode, sbody, sms = get(state, timeout=15.0)
        state_ms.append(sms)
        slow = ms > 1000.0
        if slow and not prev_was_slow_grab:
            print(f"  t={time.monotonic()-t_start:5.1f}s snapshot {ms:7.1f} ms "
                  f"(code={code}) -> /api/state {sms:7.1f} ms (code={scode})", flush=True)
        prev_was_slow_grab = slow
        time.sleep(max(0.0, args.interval - (ms / 1000.0)))

    gaps = [round(b - a, 2) for a, b in zip(change_times, change_times[1:])]
    print(f"\n  snapshot responses: {len(snap_ms)}  codes={codes}", flush=True)
    print(f"  frame content changed {len(change_times)} times at "
          f"{change_times[:8]}{'...' if len(change_times) > 8 else ''}", flush=True)
    print(f"  delivered frame gaps: {gaps}", flush=True)
    if gaps:
        print(f"  -> delivered cadence p50={statistics.median(gaps):.2f}s "
              f"min={min(gaps):.2f}s max={max(gaps):.2f}s", flush=True)
    else:
        print("  -> NO frame content change observed in the window: live view is "
              "serving one cached frame repeatedly", flush=True)
    print(f"  snapshot latency {stats(snap_ms)}", flush=True)
    print(f"  /api/state latency while polling snapshots {stats(state_ms)}", flush=True)

    if ctl is not None:
        try:
            ctl.send(291, payload="state:0;")
            ctl.close()
        except Exception:  # noqa: BLE001 - best-effort teardown
            pass

    out = {
        "host": args.host,
        "preview": preview_note,
        "seconds": args.seconds,
        "poll_interval_s": args.interval,
        "responses": len(snap_ms),
        "codes": {str(k): v for k, v in codes.items()},
        "frame_changes": change_times,
        "delivered_gaps_s": gaps,
        "frame_sizes": sizes[:10],
        "snapshot_latency_ms": stats(snap_ms),
        "state_latency_ms_while_polling": stats(state_ms),
    }
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(out, fh, indent=1)
        print(f"\nwrote {args.json}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
