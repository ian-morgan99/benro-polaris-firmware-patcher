#!/usr/bin/env python3
"""Soak the Polaris HTTP API the way the web UI actually drives it, and report
latency percentiles plus error classes.

Why this exists: the shipped UI polls on fixed intervals -- peakTick -> /api/snapshot
every 1000 ms, afTick -> /api/astro/autofocus every 1200 ms, a progress tick ->
/api/prog/focus every 300 ms (app.js:668, :2290, :1746). Those are camera-touching
calls on a serialised single-owner session, so a slow or wedged response shows up to
the user as the repeating "camera connecting" toast (#422) rather than as an obvious
failure. Issue reports so far have been qualitative ("it says connecting again"); this
turns that into numbers: p50/p95/max per endpoint, HTTP status mix, timeouts, and
connection resets.

Safety: read-only by default. The default endpoint set is version/state/exposure-mode,
which do not claim the camera or change state. Anything that touches the camera
(/api/snapshot, /api/astro/*, /api/prog/focus) must be named explicitly on the command
line, because those start a preview or an autofocus run on a body that may be mid-capture.

Failures are timestamped relative to the start of each endpoint's run. /api/snapshot
answers 502 "no live-view frame" while live view is still warming up, so a bare count
would call a normal cold start a defect; --cold-window separates warm-up failures from
steady-state ones, and --ignore-cold-start makes only the latter fail the run.

Exit code: 0 if every request succeeded (or every failure fell inside the cold-start
window under --ignore-cold-start) and p95 is within --max-p95; 1 otherwise. That makes
it usable as a gate step, not just a human report.
"""

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request

USER_AGENT = "VSCode-LMStudio-Bridge"

# Read-only, no camera claim. Safe to hammer.
SAFE_ENDPOINTS = ["/api/version", "/api/state", "/api/exposure-mode"]

# Camera-touching: kept out of the default set on purpose.
CAMERA_ENDPOINTS = ["/api/snapshot", "/api/prog/focus", "/api/astro/autofocus"]


def one(base: str, path: str, timeout: float):
    """Return (ok, status_or_class, elapsed_ms). Never raises."""
    url = base.rstrip("/") + path
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read()
            code = resp.status
        return (code == 200, str(code), (time.monotonic() - t0) * 1000.0)
    except urllib.error.HTTPError as exc:
        # The body is the useful half. /api/snapshot answers 502 both while live view
        # is still warming up and when the only frame available is stale, and those are
        # different defects -- "no live-view frame" vs a refusal to serve an old one.
        # Without the text, both collapse into one indistinguishable class.
        try:
            snippet = exc.read(120).decode("utf-8", "replace").strip()
        except Exception:  # noqa: BLE001 - a soak must classify, not crash
            snippet = ""
        cls = f"http-{exc.code}" + (f" {snippet}" if snippet else "")
        return (False, cls, (time.monotonic() - t0) * 1000.0)
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        cls = type(reason).__name__ if not isinstance(reason, str) else reason.split(":")[0]
        return (False, f"urlerror-{cls}", (time.monotonic() - t0) * 1000.0)
    except Exception as exc:  # noqa: BLE001 - a soak must classify, not crash
        return (False, type(exc).__name__, (time.monotonic() - t0) * 1000.0)


def pct(values, q):
    if not values:
        return float("nan")
    s = sorted(values)
    k = min(len(s) - 1, max(0, int(round((q / 100.0) * (len(s) - 1)))))
    return s[k]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--duration", type=float, default=60.0, help="seconds per endpoint")
    ap.add_argument("--interval", type=float, default=1.0,
                    help="seconds between requests (UI uses 0.3/1.0/1.2)")
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--endpoints", default="",
                    help="comma-separated paths; default is the read-only set")
    ap.add_argument("--include-camera", action="store_true",
                    help="also soak camera-touching endpoints (starts preview/AF)")
    ap.add_argument("--max-p95", type=float, default=3000.0,
                    help="fail if any endpoint's p95 exceeds this many ms")
    ap.add_argument("--cold-window", type=float, default=10.0,
                    help="seconds after start treated as live-view warm-up")
    ap.add_argument("--ignore-cold-start", action="store_true",
                    help="do not fail the run on failures inside --cold-window")
    args = ap.parse_args()

    base = f"http://{args.host}:{args.port}"
    eps = [e.strip() for e in args.endpoints.split(",") if e.strip()]
    if not eps:
        eps = list(SAFE_ENDPOINTS)
        if args.include_camera:
            eps += CAMERA_ENDPOINTS

    print(f"soak {base} duration={args.duration}s interval={args.interval}s "
          f"endpoints={len(eps)}")
    overall_fail = 0
    worst_p95 = 0.0
    for path in eps:
        lat, fails, classes = [], {}, {}
        t_start = time.monotonic()
        t_end = t_start + args.duration
        n = 0
        failures_at = []
        while time.monotonic() < t_end:
            ok, cls, ms = one(base, path, args.timeout)
            lat.append(ms)
            n += 1
            if not ok:
                fails[path] = fails.get(path, 0) + 1
                classes[cls] = classes.get(cls, 0) + 1
                failures_at.append((time.monotonic() - t_start, cls))
            time.sleep(max(0.0, args.interval))
        if not lat:
            print(f"  {path}: no samples")
            overall_fail += 1
            continue
        p50, p95, pmax = pct(lat, 50), pct(lat, 95), max(lat)
        worst_p95 = max(worst_p95, p95)
        mean = statistics.fmean(lat)
        bad = sum(fails.values())
        line = (f"  {path:26s} n={n:4d} ok={n - bad:4d} fail={bad:3d} "
                f"p50={p50:7.1f}ms p95={p95:8.1f}ms max={pmax:9.1f}ms mean={mean:7.1f}ms")
        print(line)
        if classes:
            print(f"      error classes: {classes}")
        cold_n = steady_n = 0
        if failures_at:
            first_t, first_cls = failures_at[0]
            cold_n = sum(1 for t, _ in failures_at if t < args.cold_window)
            steady_n = len(failures_at) - cold_n
            print(f"      first failure at t={first_t:.1f}s: {first_cls}")
            print(f"      warm-up (first {args.cold_window:.0f}s): {cold_n}  "
                  f"steady-state: {steady_n}")
            if steady_n:
                times = [round(t, 1) for t, _ in failures_at if t >= args.cold_window]
                print(f"      steady-state failure times (s): {times[:8]}")
        # A cold-start 502 is a known warm-up artefact, not a live defect, so it is
        # reported but does not fail the run when --ignore-cold-start is set.
        effective_fail = steady_n if args.ignore_cold_start else bad
        if effective_fail or p95 > args.max_p95:
            overall_fail += 1

    print(f"worst p95 = {worst_p95:.1f} ms (threshold {args.max_p95:.0f} ms)")
    if overall_fail:
        print("SOAK: FAIL")
        return 1
    print("SOAK: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
