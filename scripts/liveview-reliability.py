#!/usr/bin/env python3
"""liveview-reliability.py -- how often does opening live view actually deliver a frame?

Why this exists (measured, not assumed)
---------------------------------------
On the K-1 II at astro-v128 two identical stream opens gave wildly different results:

    open #1: 335 bytes in 30 s, 0 frames          (header only, then silence)
    open #2: 108686 bytes in 28 s, frames flowing

Both opens were answered with `HTTP/1.0 200 OK` by pgphoto's MJPG-Streamer on :8080, so
the client cannot tell a working stream from a dead one until it has waited the whole
timeout. polaris-httpd's liveview_grab() waits 6000 ms and then answers 502, and while it
waits it blocks the single-threaded select() loop -- which is #370's starvation shape
(/api/state measured 13 ms idle vs multi-second while a grab is in flight). So one dead
stream open does not just fail live view, it degrades every other endpoint for its duration.

A single "does live view work" answer is therefore meaningless: the thing to measure is the
*success rate and first-frame latency across repeated opens*, because that is what decides
whether a 6 s grab budget expires. This script reports exactly that.

It also separates the two failure modes, which need different fixes:
  * header-then-silence  -> the camera/loader never produced a frame (source side)
  * frames but slow      -> source cadence is longer than the consumer's budget (policy side)

Read-only against the device: opens the MJPEG stream and the control socket, requests
preview on and off, writes nothing.

Usage:
  python3 scripts/liveview-reliability.py --trials 6 --per-trial 20
  python3 scripts/liveview-reliability.py --json out/liveview-reliability.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import socket
import statistics
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def load_client():
    spec = importlib.util.spec_from_file_location(
        "canary_probe", str(REPO / "scripts" / "canary-probe.py"))
    cp = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(cp)  # type: ignore[union-attr]
    return cp


def open_stream(host: str, port: int, per_trial: float):
    """Open the MJPEG stream and watch it. Returns (bytes, frames, first_frame_s, note)."""
    s = socket.create_connection((host, port), timeout=10)
    s.settimeout(per_trial)
    s.sendall(b"GET /?action=stream HTTP/1.0\r\nHost: polaris\r\n\r\n")
    total = 0
    tail = b""
    inside_frame = False
    frames = 0
    first = None
    t0 = time.monotonic()
    note = ""
    try:
        while time.monotonic() - t0 < per_trial:
            try:
                d = s.recv(65536)
            except socket.timeout:
                note = "recv-timeout"
                break
            if not d:
                note = "closed-by-peer"
                break
            total += len(d)
            buf = tail + d
            pos = 0
            while True:
                # Count marker-delimited frames. Carry only a possible split
                # marker across recv calls, including while waiting for EOI.
                marker = b"\xff\xd9" if inside_frame else b"\xff\xd8\xff"
                index = buf.find(marker, pos)
                if index < 0:
                    tail = buf[max(pos, len(buf) - len(marker) + 1):]
                    break
                pos = index + len(marker)
                if inside_frame:
                    frames += 1
                    if first is None:
                        first = time.monotonic() - t0
                inside_frame = not inside_frame
    except OSError as exc:
        note = f"oserror:{exc.__class__.__name__}"
    finally:
        try:
            s.close()
        except OSError:
            pass
    return total, frames, first, note


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--stream-port", type=int, default=8080)
    ap.add_argument("--control-port", type=int, default=9090)
    ap.add_argument("--trials", type=int, default=6)
    ap.add_argument("--per-trial", type=float, default=20.0)
    ap.add_argument("--settle", type=float, default=3.0,
                    help="seconds preview must be live before the first open")
    ap.add_argument("--rearm", action="store_true",
                    help="re-send 291 state:1 immediately before every open")
    ap.add_argument("--gap", type=float, default=0.0,
                    help="seconds to wait between opens, with no re-arm. --rearm "
                         "implicitly sleeps 0.5 s, so without this flag the two "
                         "candidate causes -- the extra 291 and simply giving the "
                         "server time to release the previous client -- cannot be "
                         "told apart. Run --gap 0.5 against --rearm to find out "
                         "which one actually matters.")
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    cp = load_client()
    print(f"== live-view reliability: {args.host}:{args.stream_port}, "
          f"{args.trials} opens x {args.per_trial}s ==", flush=True)

    # Preview has to be requested on the control socket, and the stream belongs to whoever
    # asked. Hold that socket for the whole run; closing it mid-run stops production and
    # every later trial would then "fail" for our own reason.
    try:
        ctl = cp.Polaris(args.host, args.control_port, None, timeout=10)
        ctl.send(291, payload="state:1;")
        ack = ctl.wait_code(291, 15)
        print(f"  preview start ack={ack}", flush=True)
    except Exception as exc:  # noqa: BLE001 - a failed start must be reported, not hidden
        print(f"  preview start FAILED: {exc} -- results describe an idle stream", flush=True)
        ctl = None

    time.sleep(args.settle)

    rows = []
    for n in range(1, args.trials + 1):
        if n > 1 and args.gap:
            time.sleep(args.gap)
        if args.rearm and ctl is not None:
            try:
                ctl.send(291, payload="state:1;")
                ctl.wait_code(291, 8)
            except Exception as exc:  # noqa: BLE001 - record it, keep measuring
                print(f"  open {n}: re-arm failed: {exc}", flush=True)
            if not args.gap:
                time.sleep(0.5)
        nbytes, frames, first, note = open_stream(args.host, args.stream_port, args.per_trial)
        ok = frames > 0
        print(f"  open {n}/{args.trials}: bytes={nbytes:7d} frames={frames:3d} "
              f"first={'-' if first is None else f'{first:.2f}s'} "
              f"{'OK' if ok else 'NO FRAME'} ({note})", flush=True)
        rows.append({"trial": n, "bytes": nbytes, "frames": frames,
                     "first_frame_s": None if first is None else round(first, 2),
                     "ok": ok, "note": note})

    try:
        if ctl is not None:
            ctl.send(291, payload="state:0;")
            ctl.close()
    except Exception:  # noqa: BLE001 - best-effort teardown
        pass

    ok_rows = [r for r in rows if r["ok"]]
    firsts = [r["first_frame_s"] for r in ok_rows if r["first_frame_s"] is not None]
    print(f"\n  delivered a frame: {len(ok_rows)}/{args.trials} opens "
          f"({100.0 * len(ok_rows) / max(1, args.trials):.0f}%)", flush=True)
    if firsts:
        print(f"  time to first frame: min={min(firsts):.2f}s "
              f"p50={statistics.median(firsts):.2f}s max={max(firsts):.2f}s", flush=True)
    frames_per_ok = [r["frames"] for r in ok_rows]
    if frames_per_ok:
        print(f"  frames per working open: p50={statistics.median(frames_per_ok)} "
              f"min={min(frames_per_ok)} max={max(frames_per_ok)}", flush=True)

    # The decision this feeds: liveview_grab() waits 6000 ms. If first-frame latency exceeds
    # that, the grab expires and every consumer sees 502 even though the source is fine.
    budget = 6000
    if firsts:
        over = [f for f in firsts if f * 1000 > budget]
        print(f"  first frame exceeded liveview_grab's {budget} ms budget in "
              f"{len(over)}/{len(firsts)} working opens", flush=True)

    out = {
        "host": args.host,
        "rearm_per_open": bool(args.rearm),
        "gap_s": args.gap,
        "trials": args.trials,
        "per_trial_s": args.per_trial,
        "opens_with_frames": len(ok_rows),
        "first_frame_s": firsts,
        "frames_per_working_open": frames_per_ok,
        "rows": rows,
    }
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        with open(args.json, "w") as fh:
            json.dump(out, fh, indent=1)
        print(f"\nwrote {args.json}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
