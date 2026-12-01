#!/usr/bin/env python3
"""Measure whether live-view lag is a queue backlog that grows while no one watches.

The operator reports the K-1 II preview running ~13 s behind reality on Android and
~16 s on an older iPad, and that the lag "is not absolute" -- it grows. The head-side
logs already show why that is plausible: preview frames are produced on demand and
stop entirely when no client is attached (0 frames in a 60 s idle window), while
camera_connected_to_app re-announces every ~10-20 s.

This test distinguishes two very different causes, which need different fixes:

  BACKLOG  -- frames accumulate while the consumer is away and are replayed in order.
              Signature: after attaching, the first frames arrive far faster than real
              time (a burst), then delivery settles to the camera's own rate. The lag
              equals how long nobody watched, so it grows without bound. Fix: drop
              stale frames at the consumer/queue boundary.

  PIPELINE -- every frame is delivered close to its production time and the delay is a
              fixed per-frame cost. Signature: inter-frame gaps stay near the camera's
              production interval from the first frame onward. Fix: reduce per-frame
              encode/transfer cost.

Method, using only what the head already gives us:

  * Clog lines carry no timestamps (#213), so frame production is attributed by byte
    offset growth, exactly as run-qualification-round.sh does.
  * Delivered frames are timed on the PC side against the MJPEG stream on :8080.
  * Preview is enabled with protocol code 291 state:1 and restored to its prior state
    afterwards; the prior state is read first with code 292, never assumed.

It does not shoot, does not change any camera setting, and writes nothing on the device.
"""
from __future__ import annotations

import argparse
import http.client
import os
import re
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Reuse the proven 9090 framing rather than duplicating it (#203: transport has
# one owner). Import failure is fatal on purpose -- a probe that silently falls
# back to its own framing is how bad frames get blamed on the device.
# The file is canary-probe.py; the hyphen makes it unimportable by name, so it is
# loaded from its path explicitly, exactly as camera-qualification-round.py does.
try:
    import importlib.util

    _HERE = os.path.dirname(os.path.abspath(__file__))
    _spec = importlib.util.spec_from_file_location(
        "polaris_canary_probe", os.path.join(_HERE, "canary-probe.py"))
    if _spec is None or _spec.loader is None:
        raise ImportError("no loader for canary-probe.py")
    _cp = importlib.util.module_from_spec(_spec)
    sys.modules["polaris_canary_probe"] = _cp
    _spec.loader.exec_module(_cp)
    Polaris = _cp.Polaris
except Exception as exc:  # pragma: no cover - import-time environment problem
    print(f"FATAL: cannot load canary-probe.py: {exc}", file=sys.stderr)
    raise SystemExit(2)

OP_SET_PREVIEW = 291
OP_QUERY_PREVIEW = 292
ACK_TIMEOUT_S = 15.0


def stamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def ssh(host: str, cmd: str, timeout: float = 30.0) -> str:
    import subprocess
    argv = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
            "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, cmd]
    out = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    return out.stdout


def newest_clog(host: str) -> tuple[str, int]:
    txt = ssh(host, "ls -1t /app/sd/system/log/Clog_* | head -1")
    path = txt.strip().splitlines()[-1] if txt.strip() else ""
    if not path:
        raise RuntimeError("no Clog_* found; refusing to report a zero as 'no frames'")
    size = ssh(host, f"stat -c %s '{path}'").strip()
    if not size.isdigit():
        raise RuntimeError(f"cannot size {path}: {size!r}")
    return path, int(size)


def frames_since(host: str, path: str, offset: int) -> tuple[int, int]:
    """Count get-frame lines appended after a byte offset (#213 method)."""
    out = ssh(host, f"dd if='{path}' bs=1 skip={offset} 2>/dev/null "
                    f"| grep -ac 'get-frame returned'")
    n = out.strip().splitlines()[-1] if out.strip() else ""
    if not n.isdigit():
        raise RuntimeError(f"frame count unreadable: {out!r}")
    new_size = int(ssh(host, f"stat -c %s '{path}'").strip())
    return int(n), new_size


def preview_state(host: str, port: int, bind: str | None) -> int | None:
    p = Polaris(host, port, bind or None, timeout=10)
    try:
        p.send(OP_QUERY_PREVIEW)
        ack = p.wait_code(OP_QUERY_PREVIEW, ACK_TIMEOUT_S)
        m = re.search(r"state:(-?\d+)", ack or "")
        return int(m.group(1)) if m else None
    finally:
        p.close()


def set_preview(host: str, port: int, bind: str | None, state: int) -> bool:
    p = Polaris(host, port, bind or None, timeout=10)
    try:
        p.send(OP_SET_PREVIEW, payload=f"state:{state};")
        ack = p.wait_code(OP_SET_PREVIEW, ACK_TIMEOUT_S)
        return bool(ack)
    finally:
        p.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--ssh-host", default="root@192.168.0.1")
    ap.add_argument("--port", type=int, default=9090)
    ap.add_argument("--bind", default=None)
    ap.add_argument("--stream-port", type=int, default=8080)
    ap.add_argument("--idle-seconds", type=float, default=45.0,
                    help="time to leave preview running with NO consumer, so a backlog "
                         "can build if one is going to")
    ap.add_argument("--watch-seconds", type=float, default=30.0)
    ap.add_argument("--no-enable", action="store_true",
                    help="measure whatever preview state already exists; change nothing")
    args = ap.parse_args()

    print(f"# liveview-lag-probe {stamp()} host={args.host} idle={args.idle_seconds}s "
          f"watch={args.watch_seconds}s")

    # Always read the current state first. --no-enable means "change nothing", not
    # "don't look": aborting on our own unread value is how a probe reports a failure
    # that never happened.
    before = preview_state(args.host, args.port, args.bind)
    print(f"{stamp()} preview_state_before={before}")
    if before is None and not args.no_enable:
        print("ABORT: could not read the current preview state; refusing to change it blind")
        return 2

    if not args.no_enable and before != 1:
        if not set_preview(args.host, args.port, args.bind, 1):
            print("ABORT: enabling preview (291 state:1) was not acknowledged")
            return 2
        print(f"{stamp()} enabled preview for measurement")

    clog, offset = newest_clog(args.ssh_host)
    print(f"{stamp()} clog={clog} offset={offset}")

    # Phase 1: preview running, nobody watching. If frames are produced anyway they
    # are the backlog candidates.
    print(f"{stamp()} idle window start (no consumer)")
    time.sleep(args.idle_seconds)
    idle_frames, offset = frames_since(args.ssh_host, clog, offset)
    print(f"{stamp()} idle window end: frames_produced={idle_frames} "
          f"fps_produced={idle_frames / args.idle_seconds:.2f}")

    # Phase 2: poll the snapshot endpoint and time every fetch, recording whether the
    # bytes actually change. Two signatures separate here:
    #   slow fetch, changing bytes  -> per-frame pipeline cost
    #   fast fetch, identical bytes -> the consumer is being handed a stale frame, i.e.
    #                                  a queue that is not advancing
    # GET / on :8080 answers 501 Not Implemented; /?action=snapshot is the path that
    # returns 200 on this build (verified by probing five candidate paths).
    import hashlib

    fetch_ms: list[float] = []
    changed = same = errors = 0
    prev_digest: bytes | None = None
    try:
        deadline = time.monotonic() + args.watch_seconds
        while time.monotonic() < deadline:
            t0 = time.monotonic()
            try:
                conn = http.client.HTTPConnection(args.host, args.stream_port, timeout=25)
                conn.request("GET", "/?action=snapshot")
                resp = conn.getresponse()
                body = resp.read()
                conn.close()
            except Exception as exc:
                errors += 1
                print(f"  fetch error: {type(exc).__name__}: {exc}")
                time.sleep(0.5)
                continue
            dt = time.monotonic() - t0
            if resp.status != 200 or not body:
                errors += 1
                print(f"  fetch status={resp.status} bytes={len(body)}")
                time.sleep(0.5)
                continue
            fetch_ms.append(dt * 1000.0)
            digest = hashlib.sha256(body).digest()
            if prev_digest is None:
                pass
            elif digest == prev_digest:
                same += 1
            else:
                changed += 1
            prev_digest = digest
        print(f"{stamp()} watch window: fetches={len(fetch_ms)} bytes_changed={changed} "
              f"bytes_identical={same} errors={errors}")
    except Exception as exc:
        print(f"CONSUMER ERROR: {type(exc).__name__}: {exc}")

    produced, _ = frames_since(args.ssh_host, clog, offset)
    print(f"{stamp()} frames_produced_by_camera_during_watch={produced}")

    if len(fetch_ms) >= 5:
        head = fetch_ms[:5]
        tail = fetch_ms[-10:]
        mean_all = sum(fetch_ms) / len(fetch_ms)
        print(f"first_fetches_ms={[round(x) for x in head]}")
        print(f"last_fetches_ms={[round(x) for x in tail]}")
        print(f"mean_fetch_ms={mean_all:.0f} max_fetch_ms={max(fetch_ms):.0f}")
        stale_frac = same / max(1, changed + same)
        print(f"stale_fraction={stale_frac:.2f}")
        if mean_all > 5000:
            print("VERDICT: PIPELINE -- every fetch is slow on its own; the delay is a "
                  "per-frame cost, not a queue")
        elif stale_frac > 0.5 and mean_all < 1000:
            print("VERDICT: STALE-FRAME -- fetches are fast but return identical bytes more "
                  "than half the time; the consumer is handed frames that are not advancing")
        elif produced == 0:
            print("VERDICT: NO-PRODUCTION -- the camera produced no frames at all while a "
                  "consumer was attached; preview is not running despite state:1")
        else:
            print("VERDICT: INCONCLUSIVE -- fetch timing and freshness do not match either "
                  "model cleanly")
    else:
        print(f"VERDICT: OUTCOME UNKNOWN -- only {len(fetch_ms)} successful fetches; "
              "cannot distinguish stale from slow")

    if not args.no_enable and before != 1:
        ok = set_preview(args.host, args.port, args.bind, before)
        after = preview_state(args.host, args.port, args.bind)
        print(f"{stamp()} preview_restored requested={before} acked={ok} now={after}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
