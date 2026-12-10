#!/usr/bin/env python3
"""Measure live-view :8080 stream churn for two polaris-httpd builds, A/B.

Why this script exists at all: three earlier attempts produced numbers that were wrong
for reasons I only found afterwards, and each looked completely plausible.

  1. The candidate instance had been killed by my own `pgrep -f <pattern>` -- the pattern
     matched the ssh command line carrying it -- so "phase B" polled a port with nothing
     behind it and every request failed.
  2. Both instances shared /tmp/polaris-snap.jpg, so one could serve frames the other had
     fetched, and neither was measuring its own pipeline.
  3. My liveness probe opened and closed a stream on :8080 to see whether live view was
     up. Opening and closing that stream is EXACTLY what takes the K-1 II out of live
     view, so the probe turned the thing it was measuring off, and the next phase ran
     against a body that answered headers-only (280 bytes + EOF). That phase looked like
     "the new build opens 35 connections" when it was really "the new build retries a
     stream the camera refused".

So the measurement holds live view open for the whole run with a persistent keeper
connection -- verified to work: while one connection is held, two further probe
connections each still received frames (25497 and 22824 bytes, SOI present). The keeper
is counted as a constant baseline, so every RISE above it is churn attributable to the
build under test.

Churn metric: rises in the number of :8080 connections sampled at 4 Hz on the head. Each
rise is a new stream being opened (body enters PCP); each fall is the close that returns
it to the menu. The operator-reported symptom is those two alternating every ~7-9 s under
one poll per second.

Usage: measure-liveview-churn.py [polls] [interval_s]
"""
from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HEAD = "192.168.0.1"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", f"root@{HEAD}"]
UA = "VSCode-LMStudio-Bridge"
KEEPER_SECS = 300


def ssh_run(cmd: str, timeout: float = 45.0) -> str:
    r = subprocess.run(SSH + [cmd], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=timeout)
    return (r.stdout or "") + (r.stderr or "")


def ssh_write(path: str, content: str) -> None:
    subprocess.run(SSH + [f"cat > {path}"], input=content, text=True,
                   capture_output=True, timeout=45)


def http(path: str, port: int, timeout: float = 8.0):
    """(status, body, error). Never raises: a dead instance must be reported, not crash."""
    req = urllib.request.Request(f"http://{HEAD}:{port}{path}", headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), None
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read()
        except Exception:                              # noqa: BLE001
            body = b""
        return exc.code, body, None
    except Exception as exc:                           # noqa: BLE001
        return None, b"", f"{type(exc).__name__}: {exc}"


class LiveViewKeeper:
    """Hold one :8080 stream open so the body stays in live view for the whole run.

    Without this the measurement perturbs itself: every probe that opens and closes a
    stream toggles PCP on the body, and phases end up running against different camera
    states. One long-lived connection keeps that state constant and is subtracted from
    the baseline count.
    """

    def __init__(self) -> None:
        self.frames = 0
        self.held_s = 0.0
        self.error: str | None = None
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        t0 = time.time()
        try:
            s = socket.create_connection((HEAD, 8080), timeout=5)
            s.sendall(b"GET /?action=stream HTTP/1.0\r\nHost: churn-keeper\r\n"
                      b"Connection: close\r\n\r\n")
            s.settimeout(30)
            while not self._stop.is_set() and time.time() - t0 < KEEPER_SECS:
                try:
                    d = s.recv(65536)
                except socket.timeout:
                    continue
                if not d:
                    break
                self.frames += d.count(b"\xff\xd8\xff")
            self.held_s = time.time() - t0
            try:
                s.close()
            except OSError:
                pass
        except Exception as exc:                       # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"
            self.held_s = time.time() - t0

    def start(self) -> None:
        self._t.start()

    def stop(self) -> None:
        self._stop.set()


def enable_live_view() -> None:
    ssh_run("curl -s -m 5 -X POST http://127.0.0.1:8090/api/link/send "
            "--data 'cmd=291&args=state:1;' >/dev/null 2>&1")


def frame_mtime(port: int) -> int | None:
    """Cached-frame mtime (ms) from the instance's own meta endpoint.

    Deliberately NOT a stream probe: reading our own HTTP endpoint cannot toggle the
    camera's live view, which is what invalidated the previous attempt.
    """
    code, body, _ = http("/api/snapshot/meta", port)
    if code != 200:
        return None
    try:
        mt = json.loads(body).get("mtime_ms")
    except Exception:                                  # noqa: BLE001
        return None
    return mt if isinstance(mt, int) and mt >= 0 else None


def wait_fresh_frames(port: int, window_s: float = 45.0) -> tuple[bool, str]:
    """True once the cached frame's mtime ADVANCES.

    Must POLL /api/snapshot, not just read meta. Both builds refresh on demand: a poll is
    what starts a grab, so reading meta alone leaves mtime frozen forever and this check
    reported FAILED while the keeper was demonstrably receiving frames (22 in ~30 s). That
    false negative aborted both phases and produced no measurement at all.

    An advancing mtime means frames are actually arriving from the body right now; a frame
    that merely exists could be hours old and proves nothing.
    """
    deadline = time.time() + window_s
    last = frame_mtime(port)
    tries = 0
    while time.time() < deadline:
        tries += 1
        enable_live_view()
        for _ in range(3):
            http("/api/snapshot", port, timeout=8)
            time.sleep(2)
        now = frame_mtime(port)
        if now is not None and last is not None and now > last:
            return True, f"mtime advanced {last} -> {now} ({tries} enable attempt(s))"
        if now is not None:
            last = now
    return False, f"mtime never advanced within {window_s}s ({tries} attempts)"


def start_sampler(out_path: str, samples: int, interval: float) -> None:
    """Sample :8080 connection count on the head, detached.

    Written to a file and launched with setsid + redirected stdio. Nesting the loop in
    single quotes inside the ssh command line produced a script that ran but wrote
    nothing -- the sampler silently returned zero samples and every metric read 0.
    """
    script = (
        "#!/bin/sh\n"
        "i=0\n"
        f"while [ $i -lt {samples} ]; do\n"
        "  n=$(netstat -an 2>/dev/null | grep -c '127.0.0.1:8080')\n"
        "  printf '%s:%s ' $i $n\n"
        "  i=$((i+1))\n"
        f"  sleep {interval}\n"
        "done\n"
        "echo\n"
    )
    ssh_write("/tmp/polaris-churn-sampler.sh", script)
    ssh_run(f"rm -f {out_path}; setsid sh /tmp/polaris-churn-sampler.sh "
            f"> {out_path} 2>&1 < /dev/null & sleep 1; echo launched")


def read_counts(out_path: str) -> list[int]:
    raw = ssh_run(f"cat {out_path}")
    return [int(m.group(1)) for m in re.finditer(r"\d+:(\d+)", raw)]


def analyse(vals: list[int], baseline: int) -> dict:
    rises = sum(1 for i in range(1, len(vals)) if vals[i] > vals[i - 1])
    falls = sum(1 for i in range(1, len(vals)) if vals[i] < vals[i - 1])
    return {"samples": len(vals), "max": max(vals) if vals else 0,
            "baseline_seen": min(vals) if vals else 0, "keeper_baseline": baseline,
            "rises_above_baseline": sum(
                1 for i in range(1, len(vals))
                if vals[i] > vals[i - 1] and vals[i] > baseline),
            "rises": rises, "falls": falls}


def phase(label: str, port: int, polls: int, interval: float, keeper_baseline: int) -> dict | None:
    print(f"\n===== {label} on :{port} =====")
    code, _body, err = http("/api/version", port, timeout=5)
    if code != 200:
        print(f"  ABORT: nothing answering /api/version on :{port} (code={code} err={err})")
        return None

    ok, why = wait_fresh_frames(port)
    print(f"  precondition frames arriving: {'OK' if ok else 'FAILED'} -- {why}")
    if not ok:
        print("  ABORT: without frames streaming this window measures the no-frame retry "
              "path, not live view")
        return None

    out = f"/tmp/polaris-churn-{port}.txt"
    start_sampler(out, polls * 4 + 80, 0.25)
    time.sleep(2)

    t0 = time.time()
    codes: dict[str, int] = {}
    for i in range(polls):
        code, _b, err = http("/api/snapshot", port)
        key = str(code) if code is not None else f"ERR({(err or '')[:30]})"
        codes[key] = codes.get(key, 0) + 1
        time.sleep(interval)
    elapsed = time.time() - t0

    ok_end, why_end = wait_fresh_frames(port, window_s=20)
    print(f"  precondition at end: {'OK' if ok_end else 'FAILED'} -- {why_end}")

    time.sleep(14)                                     # let the sampler finish its tail
    a = analyse(read_counts(out), keeper_baseline)
    a.update({"label": label, "port": port, "polls": polls, "elapsed_s": round(elapsed, 1),
              "codes": codes, "frames_at_start": ok, "frames_at_end": ok_end})
    print(f"  polls={polls} over {elapsed:.0f}s  statuses={codes}")
    print(f"  :8080 samples={a['samples']} min={a['baseline_seen']} max={a['max']} "
          f"(keeper baseline={keeper_baseline})")
    print(f"  churn: rises_above_baseline={a['rises_above_baseline']} "
          f"rises={a['rises']} falls={a['falls']}")
    st = None
    c2, body2, _ = http("/api/snapshot/meta", port)
    if c2 == 200:
        try:
            st = json.loads(body2).get("stream")
        except Exception:                              # noqa: BLE001
            st = None
    print(f"  meta stream: {json.dumps(st) if st is not None else 'n/a (baseline build)'}")
    return a


def main() -> int:
    polls = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    interval = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0

    print("=== instances on the head ===")
    print(ssh_run("ps w | grep [p]olaris-httpd | head -5; "
                  "ps w | grep '/tmp/ph' | grep -v grep | head -3").strip())

    enable_live_view()
    time.sleep(3)
    keeper = LiveViewKeeper()
    keeper.start()
    time.sleep(4)
    base = int(ssh_run("netstat -an 2>/dev/null | grep -c '127.0.0.1:8080'").strip() or "0")
    print(f"=== keeper started; :8080 connections now = {base} ===")

    try:
        a = phase("BASELINE (installed build)", 8090, polls, interval, base)
        time.sleep(10)
        b = phase("CANDIDATE (persistent reader)", 8092, polls, interval, base)
    finally:
        keeper.stop()
        time.sleep(1)
        print(f"\n=== keeper held {keeper.held_s:.0f}s, received {keeper.frames} frames"
              f"{', error=' + keeper.error if keeper.error else ''} ===")

    print("\n===== SUMMARY =====")
    if a is None or b is None:
        print("  one phase aborted -- no comparison is possible")
        return 1
    print(f"  baseline : {a['rises_above_baseline']} stream opens / {a['polls']} polls "
          f"over {a['elapsed_s']}s")
    print(f"  candidate: {b['rises_above_baseline']} stream opens / {b['polls']} polls "
          f"over {b['elapsed_s']}s")
    if a["rises_above_baseline"]:
        r = b["rises_above_baseline"] / a["rises_above_baseline"]
        print(f"  ratio    : {r:.2f}x (lower is better)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
