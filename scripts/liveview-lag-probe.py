#!/usr/bin/env python3
"""Measure snapshot delivery time and changing bytes on the Polaris preview endpoint.

Clog is buffered. Its visible get-frame lines are observations, not a frame
counter for a specific wall-clock interval. Reconcile the saved session with
Mlog before attributing a delay to the camera. For continuous MJPEG, use
liveview-reliability.py. This probe sends no focus or shutter commands.
"""
from __future__ import annotations

import argparse
import http.client
import hashlib
import math
from contextlib import closing
import os
import re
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
    if not re.fullmatch(r"/app/sd/system/log/Clog_\d+\.log", path):
        raise RuntimeError("no Clog_* found; refusing to report a zero as 'no frames'")
    size = ssh(host, f"stat -c %s '{path}'").strip()
    if not size.isdigit():
        raise RuntimeError(f"cannot size {path}: {size!r}")
    return path, int(size)


def frames_since(host: str, path: str, offset: int) -> tuple[int, int]:
    """Count visible markers only. Freeze the end before reading a growing log."""
    current, new_size = newest_clog(host)
    if current != path or new_size < offset:
        raise RuntimeError("Clog rotated or truncated during snapshot measurement")
    if new_size == offset:
        return 0, offset
    out = ssh(host, f"dd if='{path}' bs=1 skip={offset} count={new_size - offset} 2>/dev/null "
                    f"| grep -ac 'get-frame returned'")
    n = out.strip().splitlines()[-1] if out.strip() else ""
    if not n.isdigit():
        raise RuntimeError(f"frame count unreadable: {out!r}")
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
    if not math.isfinite(args.idle_seconds) or args.idle_seconds < 0:
        ap.error("--idle-seconds must be finite and nonnegative")
    if not math.isfinite(args.watch_seconds) or args.watch_seconds <= 0:
        ap.error("--watch-seconds must be finite and positive")

    print(f"# liveview-lag-probe {stamp()} host={args.host} idle={args.idle_seconds}s "
          f"watch={args.watch_seconds}s")

    # Always read the current state first. --no-enable means "change nothing", not
    # "don't look": aborting on our own unread value is how a probe reports a failure
    # that never happened.
    before = preview_state(args.host, args.port, args.bind)
    print(f"{stamp()} preview_state_before={before}")
    change = not args.no_enable and before != 1
    if change and before != 0:
        print("ABORT: unreadable or unknown preview state")
        return 2
    try:
        if change and not set_preview(args.host, args.port, args.bind, 1):
            print("ABORT: enabling preview was not acknowledged")
            return 2
        return measure(args)
    finally:
        if change:
            ok = set_preview(args.host, args.port, args.bind, before)
            after = preview_state(args.host, args.port, args.bind)
            print(f"{stamp()} preview_restored requested={before} acked={ok} now={after}")
            if after != before:
                raise RuntimeError("preview restoration unverified")


def measure(args) -> int:
    clog, offset = newest_clog(args.ssh_host)
    print(f"{stamp()} clog={clog} offset={offset}")
    if args.idle_seconds:
        time.sleep(args.idle_seconds)
        visible, offset = frames_since(args.ssh_host, clog, offset)
        print(f"{stamp()} idle_clog_get_frame_lines_visible={visible}")

    fetch_ms: list[float] = []
    changed = same = errors = 0
    prev_digest = None
    deadline = time.monotonic() + args.watch_seconds
    while (remaining := deadline - time.monotonic()) > 0:
        t0 = time.monotonic()
        try:
            with closing(http.client.HTTPConnection(
                    args.host, args.stream_port, timeout=min(25, remaining))) as conn:
                conn.request("GET", "/?action=snapshot")
                resp = conn.getresponse()
                body = resp.read()
        except (http.client.HTTPException, OSError) as exc:
            print(f"{stamp()} fetch error={exc!r} elapsed_ms={(time.monotonic() - t0)*1000:.0f}")
            errors += 1
            time.sleep(0.5)
            continue
        ms = (time.monotonic() - t0) * 1000
        framed = body.startswith(b"\xff\xd8") and body.endswith(b"\xff\xd9")
        print(f"{stamp()} fetch status={resp.status} bytes={len(body)} "
              f"jpeg_markers={framed} elapsed_ms={ms:.0f}")
        if resp.status != 200 or not framed:
            errors += 1
            time.sleep(0.5)
            continue
        fetch_ms.append(ms)
        digest = hashlib.sha256(body).digest()
        if prev_digest is not None:
            if digest == prev_digest:
                same += 1
            else:
                changed += 1
        prev_digest = digest

    visible, _ = frames_since(args.ssh_host, clog, offset)
    print(f"{stamp()} watch window: fetches={len(fetch_ms)} bytes_changed={changed} "
          f"bytes_identical={same} errors={errors} clog_get_frame_lines_visible={visible}")
    if not visible:
        print("Clog coverage unknown. Recheck the saved session after the log flush.")
    if fetch_ms:
        print(f"mean_fetch_ms={sum(fetch_ms)/len(fetch_ms):.0f} max_fetch_ms={max(fetch_ms):.0f}")
    if errors:
        print("VERDICT: snapshot delivery errors")
        return 1
    if len(fetch_ms) < 5:
        print("VERDICT: too few successful snapshots for a timing comparison")
        return 2
    print(f"identical_fraction={same / (changed + same):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
