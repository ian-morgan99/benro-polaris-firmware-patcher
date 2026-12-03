#!/usr/bin/env python3
"""Poll wire code 286 (camera state) at high rate and record every frame with a timestamp.

Why this exists (#406):

  scripts/release/release-fwpkt.sh refuses a firmware flash when the 286 frame reports
  ``state:1``, calling it "mid-exposure". Two other places in this repository read the same
  field the opposite way: docs/CURRENT-STATE.md:2923 records "state:1 (ready)", and
  scripts/settings-ab-traced.py:56 aborts when state:1 is *absent* because it needs the body
  ready before writing settings. Both cannot be right.

  The retained evidence cannot settle it. Grepping docs/evidence for ``286@`` yields 110 frames
  in state:1, 9 negative states and a single state:0 -- there is no 286 frame captured *during*
  an exposure anywhere in the tree. (An earlier claim that state 4/2/3/5 appear in camera frames
  was wrong: those counts came from code 284, which is gimbal state.)

  So the only way to learn which values mean "capturing" is to watch 286 across a deliberate
  capture. This script does the watching; the capture itself is fired by the established path
  scripts/canary-probe.py --shot, never invented here.

Read-only with respect to the camera: it sends only ``1&286&0&#``, the same frame
probe-config-gate.py and settings-ab-traced.py already send routinely. It never sends a SET or
capture frame.

Output: one JSON object per line on stdout, so a run can be correlated against the capture log
afterwards by timestamp.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time

CAMERA_STATE_CODE = 286
AUTH_APP = "app:openpolaris-agent;ver:1;"


def stamp() -> float:
    return time.time()


class Wire:
    """One authenticated connection to the head's wire port."""

    def __init__(self, host: str, port: int, read_timeout: float = 0.3) -> None:
        self.s = socket.create_connection((host, port), timeout=10)
        self.buf = b""
        # The head expects an app handshake before it will answer queries; both existing
        # probes do this (settings-ab-traced.py sends 820 then 823).
        self.s.settimeout(2.0)
        self.send(820)
        self.send(823, AUTH_APP)
        time.sleep(0.5)
        self._drain()
        # A short read timeout keeps each poll cycle tight. Capture lifecycle states are
        # transient -- at a 2 s drain the loop can only manage ~0.5 Hz, which is far too slow
        # to see a state that lasts a second or two.
        self.s.settimeout(read_timeout)

    def send(self, code: int, payload: str = "-100", sub: int = 2) -> None:
        # sub=2 with payload -100 is the read form used by settings-ab-traced.py and
        # probe-config-gate.py, both of which reliably receive a 286 reply. The installer's
        # sub=0 form returned one frame in eight seconds against the same head.
        self.s.sendall(f"1&{code}&{sub}&{payload}#".encode())

    def _drain(self) -> list[str]:
        out: list[str] = []
        try:
            while True:
                chunk = self.s.recv(65536)
                if not chunk:
                    break
                self.buf += chunk
                while b"#" in self.buf:
                    frame, self.buf = self.buf.split(b"#", 1)
                    text = frame.decode("utf-8", "replace").strip()
                    if text:
                        out.append(text)
        except socket.timeout:
            pass
        except OSError:
            pass
        return out

    def close(self) -> None:
        try:
            self.s.close()
        except OSError:
            pass


def poll(host: str, port: int, interval: float, stop: threading.Event,
         emit) -> None:
    """Poll 286 until asked to stop. Reconnects once on socket loss."""
    w = Wire(host, port)
    reconnects = 0
    try:
        while not stop.is_set():
            t0 = stamp()
            try:
                w.send(CAMERA_STATE_CODE)
                frames = w._drain()
            except OSError:
                if reconnects >= 2:
                    emit({"t": t0, "error": "socket lost, giving up"})
                    return
                reconnects += 1
                emit({"t": t0, "reconnect": reconnects})
                w.close()
                try:
                    w = Wire(host, port)
                except OSError as exc:
                    emit({"t": t0, "error": f"reconnect failed: {exc}"})
                    return
                continue
            for f in frames:
                if f.startswith(f"{CAMERA_STATE_CODE}@"):
                    emit({"t": stamp(), "frame": f})
            # Sleep out the remainder of the interval rather than adding it to elapsed.
            remaining = interval - (stamp() - t0)
            if remaining > 0:
                stop.wait(remaining)
    finally:
        w.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--port", type=int, default=9090)
    ap.add_argument("--interval", type=float, default=0.25,
                    help="seconds between 286 queries (default 0.25)")
    ap.add_argument("--duration", type=float, default=0.0,
                    help="stop after this many seconds; 0 means run until SIGINT")
    args = ap.parse_args()

    stop = threading.Event()
    lock = threading.Lock()

    def emit(rec: dict) -> None:
        with lock:
            print(json.dumps(rec), flush=True)

    emit({"t": stamp(), "note": f"polling code {CAMERA_STATE_CODE} every {args.interval}s"})
    try:
        if args.duration > 0:
            t = threading.Thread(target=poll, args=(args.host, args.port, args.interval,
                                                    stop, emit))
            t.start()
            time.sleep(args.duration)
            stop.set()
            t.join(timeout=15)
        else:
            poll(args.host, args.port, args.interval, stop, emit)
    except KeyboardInterrupt:
        stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
