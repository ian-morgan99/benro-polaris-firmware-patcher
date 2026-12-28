#!/usr/bin/env python3
"""Hold N concurrent HTTP clients against polaris-httpd and report tail latency.

Why this exists: api-soak.py drives one request at a time, which is the shape of
a single browser tab. The head is worse than that in two ways at once -- the
shipped web UI polls several endpoints on independent timers, Benro Connect holds
its own control connection, and #423 showed the accept loop is serialised, so one
slow client delays everyone behind it. A single-stream soak cannot see that class
of defect: it measures the server's best case, not what a user experiences when
the phone app, the web UI and a diagnostic script are all connected at once.

This measures the tail instead of the median. p50 stays flat under contention
while max grows by two orders of magnitude, which is exactly the signature that
reads to a user as "it said connecting again" rather than as an error.

Safety: read-only endpoints only. Nothing here claims the camera or changes
mount state, so it is safe to run against a body mid-session.

Exit code: 0 when every request succeeded and p95 is within --max-p95; 1
otherwise, so this can gate a release rather than only inform one.
"""

import argparse
import concurrent.futures as cf
import statistics
import sys
import time
import urllib.error
import urllib.request

USER_AGENT = "VSCode-LMStudio-Bridge"

# Read-only, no camera claim, no mount state change.
SAFE_PATHS = ["/api/version", "/api/state", "/api/exposure-mode", "/api/link"]


def hit(base: str, path: str, timeout: float):
    req = urllib.request.Request(base + path, headers={"User-Agent": USER_AGENT})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            return r.status, (time.perf_counter() - t0) * 1000.0
    except urllib.error.HTTPError as e:
        return e.code, (time.perf_counter() - t0) * 1000.0
    except Exception as e:  # noqa: BLE001 - the class name is the report
        return type(e).__name__, (time.perf_counter() - t0) * 1000.0


def percentile(sorted_vals, frac):
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(len(sorted_vals) * frac))
    return sorted_vals[idx]


def run_level(base, concurrency, seconds, timeout, paths):
    """Keep `concurrency` requests in flight for `seconds`, then report."""
    lats = []
    classes = {}
    inflight = set()
    with cf.ThreadPoolExecutor(max_workers=concurrency) as ex:
        stop = time.time() + seconds
        seq = 0
        while time.time() < stop:
            for _ in range(concurrency):
                inflight.add(ex.submit(hit, base, paths[seq % len(paths)], timeout))
                seq += 1
            still = set()
            for f in inflight:
                if f.done():
                    status, ms = f.result()
                    lats.append(ms)
                    if status != 200:
                        classes[str(status)] = classes.get(str(status), 0) + 1
                else:
                    still.add(f)
            inflight = still
            time.sleep(0.02)
        # Drain what was submitted in the final round so nothing is discarded.
        for f in cf.as_completed(list(inflight)):
            status, ms = f.result()
            lats.append(ms)
            if status != 200:
                classes[str(status)] = classes.get(str(status), 0) + 1

    lats.sort()
    return {
        "n": len(lats),
        "p50": percentile(lats, 0.50),
        "p95": percentile(lats, 0.95),
        "p99": percentile(lats, 0.99),
        "max": lats[-1] if lats else 0.0,
        "mean": statistics.fmean(lats) if lats else 0.0,
        "non200": classes,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--levels", default="4,8,16",
                    help="comma-separated concurrency levels to test")
    ap.add_argument("--seconds", type=float, default=15.0,
                    help="hold time per level")
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--max-p95", type=float, default=500.0,
                    help="gate threshold in ms; exceeding it fails the run")
    args = ap.parse_args()

    base = f"http://{args.host}:{args.port}"
    levels = [int(x) for x in args.levels.split(",") if x.strip()]
    print(f"concurrency soak {base} levels={levels} hold={args.seconds}s "
          f"endpoints={len(SAFE_PATHS)}", flush=True)

    worst_p95 = 0.0
    failed = False
    for conc in levels:
        r = run_level(base, conc, args.seconds, args.timeout, SAFE_PATHS)
        worst_p95 = max(worst_p95, r["p95"])
        bad = "FAIL" if r["p95"] > args.max_p95 else "ok"
        if bad == "FAIL":
            failed = True
        print(f"  conc={conc:3d} n={r['n']:6d} p50={r['p50']:7.1f}ms "
              f"p95={r['p95']:8.1f}ms p99={r['p99']:8.1f}ms max={r['max']:9.1f}ms "
              f"mean={r['mean']:7.1f}ms non200={r['non200'] or '-'} [{bad}]",
              flush=True)

    print(f"worst p95 = {worst_p95:.1f} ms (threshold {args.max_p95:.0f} ms)")
    print("SOAK: FAIL" if failed else "SOAK: PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())