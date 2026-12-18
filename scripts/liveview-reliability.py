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

Each trial includes connection setup and ends at a fixed deadline. A silent
stream alone cannot localise the loss. A failed preview command, a missed
open or failed restoration makes the run exit nonzero. The optional latency
limit applies to each stream open, excluding preview setup and settling.
For a sustained stream test use --max-frame-gap. It requires complete frames
on at least two reads and rejects early closure and long silence after any
frame, including at the end of the trial. This is a delivery check. Decode
the private wire recording separately to verify JPEG contents.

Usage:
  python3 scripts/liveview-reliability.py --trials 1 --per-trial 10 --settle 0 --max-first 6 --max-frame-gap 4
  python3 scripts/liveview-reliability.py --json out/liveview-reliability.json
  python3 scripts/liveview-reliability.py --trials 3 --per-trial 8 --max-first 2
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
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


def open_stream(host: str, port: int, per_trial: float, *, trace=None, frame_times=None):
    """Open the MJPEG stream and watch it. Returns (bytes, frames, first_frame_s, note)."""
    s = None
    total = 0
    response = bytearray()
    tail = b""
    inside_frame = False
    frames = 0
    first = None
    t0 = time.monotonic()
    deadline = t0 + per_trial
    note = ""
    try:
        s = socket.create_connection((host, port), timeout=min(10, per_trial))
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return 0, 0, None, "connect-timeout"
        s.settimeout(remaining)
        s.sendall(b"GET /?action=stream HTTP/1.0\r\nHost: polaris\r\n\r\n")
        while (remaining := deadline - time.monotonic()) > 0:
            s.settimeout(remaining)
            d = s.recv(65536)
            received = time.monotonic()
            if received > deadline:
                note = "deadline"
                break
            if not d:
                note = "closed-by-peer"
                break
            if trace is not None:
                trace.write(f"{received - t0:.9f} {len(d)}\n".encode())
                trace.write(d)
            total += len(d)
            if len(response) < 1024:
                response.extend(d[:1024 - len(response)])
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
                    if frame_times is not None:
                        frame_times.append(received - t0)
                    if first is None:
                        first = received - t0
                inside_frame = not inside_frame
    except socket.timeout:
        note = "timeout" if time.monotonic() >= deadline else "early-timeout"
    except OSError as exc:
        note = f"oserror:{exc.__class__.__name__}"
    finally:
        try:
            if s is not None:
                s.close()
        except OSError:
            pass
    # Preserve a bounded error classification without logging response bodies.
    status = response.partition(b"\r\n")[0].split()
    if len(status) >= 2 and status[0].startswith(b"HTTP/") and status[1].isdigit():
        if not 200 <= int(status[1]) < 300:
            note = f"http-{int(status[1])}"
            if status[1] == b"403" and b"frame already sent" in response.partition(b"\r\n\r\n")[2]:
                note += ":frame-already-sent"
            return total, 0, None, note
    return total, frames, first, note


def preview_state(cp, ctl):
    ctl.send(292)
    reply = ctl.wait_code(292, 10)
    state = cp.field(reply, "state")
    if state not in ("0", "1") or cp.field(reply, "ret") not in (None, "0"):
        raise RuntimeError(f"unknown preview state: {reply}")
    return state


def set_preview(cp, ctl, state):
    ctl.send(291, payload=f"state:{state};")
    reply = ctl.wait_code(291, 15)
    if cp.field(reply, "state") != state or cp.field(reply, "ret") != "0":
        raise RuntimeError(f"preview {state} not accepted: {reply}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--stream-port", type=int, default=8080)
    ap.add_argument("--control-port", type=int, default=9090)
    ap.add_argument("--trials", type=int, default=6)
    ap.add_argument("--per-trial", type=float, default=20.0)
    ap.add_argument("--max-first", type=float, help="maximum seconds to a complete frame per open")
    ap.add_argument("--max-frame-gap", type=float,
                    help="require sustained delivery, limiting seconds between frames "
                         "and from last frame until the trial deadline")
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
    ap.add_argument("--wire-dir", type=Path,
                    help="new private directory for raw MJPEG reads including image data, "
                         "each prefixed by elapsed seconds and byte count plus LF")
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    if args.max_frame_gap is not None and not 0 < args.max_frame_gap <= args.per_trial:
        ap.error("require 0 < max-frame-gap <= per-trial")
    if (args.trials < 1 or not math.isfinite(args.per_trial) or args.per_trial <= 0
            or any(not math.isfinite(t) or t < 0 for t in (args.settle, args.gap))
            or (args.max_first is not None and not 0 < args.max_first <= args.per_trial)):
        ap.error("require positive trials and duration, nonnegative waits and 0 < max-first <= per-trial")

    if args.wire_dir:
        args.wire_dir.mkdir(mode=0o700)
    cp = load_client()
    print(f"== live-view reliability: {args.host}:{args.stream_port}, "
          f"{args.trials} opens x {args.per_trial}s ==", flush=True)

    # Preview has to be requested on the control socket, and the stream belongs to whoever
    # asked. Hold that socket for the whole run; closing it mid-run stops production and
    # every later trial would then "fail" for our own reason.
    ctl = initial = restored = None
    errors = []
    rows = []
    try:
        ctl = cp.Polaris(args.host, args.control_port, None, timeout=10)
        initial = preview_state(cp, ctl)
        if initial == "0":
            set_preview(cp, ctl, "1")
        time.sleep(args.settle)
        for n in range(1, args.trials + 1):
            if n > 1 and args.gap:
                time.sleep(args.gap)
            if args.rearm:
                set_preview(cp, ctl, "1")
                if not args.gap:
                    time.sleep(0.5)
            stream_args = (args.host, args.stream_port, args.per_trial)
            times = []
            options = {} if args.max_frame_gap is None else {"frame_times": times}
            if args.wire_dir:
                with (args.wire_dir / f"open-{n}.bin").open("xb") as trace:
                    nbytes, frames, first, note = open_stream(*stream_args, trace=trace, **options)
            else:
                nbytes, frames, first, note = open_stream(*stream_args, **options)
            delivered = frames > 0
            ok = delivered and (args.max_first is None or first <= args.max_first)
            outcome = "OK" if ok else "SLOW" if delivered else "NO FRAME"
            detail = {}
            if args.max_frame_gap is not None and delivered:
                silence = max([b - a for a, b in zip(times, times[1:])]
                              + [args.per_trial - times[-1]])
                # Socket reads time out at the trial deadline. An earlier
                # transport timeout is a failure, even if a frame arrived.
                if note not in ("", "deadline", "timeout"):
                    reason = "INTERRUPTED"
                elif times[-1] == times[0]:
                    reason = "ONLY ONE DELIVERY"
                elif silence > args.max_frame_gap:
                    reason = "FRAME GAP"
                else:
                    reason = ""
                detail = {"frame_times_s": times, "max_silence_s": silence,
                          "continuous": not reason}
                if reason:
                    ok, outcome = False, reason
            print(f"  open {n}/{args.trials}: bytes={nbytes:7d} frames={frames:3d} "
                  f"first={'-' if first is None else f'{first:.2f}s'} "
                  f"{outcome} ({note})", flush=True)
            rows.append({"trial": n, "bytes": nbytes, "frames": frames,
                         "first_frame_s": first, "ok": ok, "note": note, **detail})
    except (OSError, RuntimeError) as exc:
        errors.append(f"preview control: {exc}")
    finally:
        if ctl is not None:
            try:
                if initial is not None:
                    restored = preview_state(cp, ctl)
                    if initial == "0" and restored == "1":
                        set_preview(cp, ctl, "0")
                        restored = preview_state(cp, ctl)
                    if restored != initial:
                        errors.append(f"preview changed from {initial} to {restored}")
            except (OSError, RuntimeError) as exc:
                errors.append(f"preview restoration: {exc}")
            finally:
                ctl.close()

    for error in errors:
        print(f"  FAILED: {error}", flush=True)
    ok_rows = [r for r in rows if r["frames"] > 0]
    firsts = [r["first_frame_s"] for r in ok_rows if r["first_frame_s"] is not None]
    print(f"\n  delivered a frame: {len(ok_rows)}/{args.trials} opens "
          f"({100.0 * len(ok_rows) / max(1, args.trials):.0f}%)", flush=True)
    if firsts:
        print(f"  time to first frame: min={min(firsts):.2f}s "
              f"p50={statistics.median(firsts):.2f}s max={max(firsts):.2f}s", flush=True)
    frames_per_ok = [r["frames"] for r in ok_rows]
    if frames_per_ok:
        print(f"  frames per open with a frame: p50={statistics.median(frames_per_ok)} "
              f"min={min(frames_per_ok)} max={max(frames_per_ok)}", flush=True)

    # The decision this feeds: liveview_grab() waits 6000 ms. If first-frame latency exceeds
    # that, the grab expires and every consumer sees 502 even though the source is fine.
    budget = 6000
    if firsts:
        over = [f for f in firsts if f * 1000 > budget]
        print(f"  first frame exceeded liveview_grab's {budget} ms budget in "
              f"{len(over)}/{len(firsts)} opens with a frame", flush=True)

    passed = not errors and len(rows) == args.trials and all(r["ok"] for r in rows)
    out = {
        "passed": passed,
        "errors": errors,
        "preview_initial": initial,
        "preview_final": restored,
        "max_first_s": args.max_first,
        "max_frame_gap_s": args.max_frame_gap,
        "settle_s": args.settle,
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
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
