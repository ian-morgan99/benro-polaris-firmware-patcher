# K-1 II operator observations — bulb wheel defects (2026-12-15, v131)

> **16 December follow-up.** [Recovered SD logs 62 and 64](../k1ii-v131-launch-20261216/SUMMARY.md)
> show a 56-choice descriptor in Bulb, a 35-second request and a restart
> 10.259 seconds later. Code 268 reads the shutter choices and 261 sets one.
> The observations below are preserved as reported. The proposed timeout
> explanation and single-entry acceptance criterion remain unproven.

Operator-reported during the v131 session (primary evidence; the bulb-era
Clog was lost to block-buffering + truncation on restart — see
`logs/` in this directory for what survives: Mlog 103 lines, post-restart
Clog remnant). AF worked. Three defects:

## 1. B-mode switch does not refresh the shutter enum list

Switching the body dial to B did not update the available shutter enumbs
offered by the Polaris (261 list). Expected: on entering B, the list
collapses to the bulb slot (single-entry `R:00:00,` shape, per #208/#209
evidence); on leaving B it restores the timed list. Observed: stale list.

Layer: pgphoto (261 publish path) — the driver already handles both list
shapes coordinate-aware (#209). pgphoto must republish 261 on mode change.
Regression test: hardware canary (below) — offline coverage exists for the
driver's coordinate handling (canary-probe tests), not for pgphoto publish.

## 2. Bulb wheel → Polaris loses connection at 30s

Using the bulb wheel (long bulb exposure) caused a disconnect at ~30s.
30s matches the reconcile budget (`pentax_reconcile_extra_candidates`
30s at the orphan call site) and common capture-wait timeouts — a long
bulb hold exceeding the wait budget tears the session down instead of
holding. Layer: driver capture-wait budget vs bulb hold duration (#239
deferred-cancel class). Needs a traced long-bulb transaction to classify
which budget fires.

## 3. Bulb-wheel capture: red square, 40s countdown, no exposure

Capture via the bulb wheel showed a red square and a 40s countdown timer
but did not expose for 40s (no file). "We have had this before" — the
degenerate-bulb class (#235 follow-on): capture accepted (264 state:1)
but no exposure. Driver-side zero-clamp is covered
(`pentax_bulb_hold_to_seconds` → min 1s, tested incl. zero/backwards/
wrapped inputs, test-pentax-utils.c:155-159), so the degenerate path is
pgphoto-side (bulb:N payload handling) or the held-bulb start edge.
Needs a traced transaction (stage2 trace or unbuffered Clog).

## AF: worked

Operator-confirmed AF functional in this session (contrast with the
cold-CLI 0xa004 refusal — AF works in the established pgphoto session).

## Evidence captured

- `logs/Mlog.txt` (103 lines, 20:09–20:13 window; bulb window itself
  rotated out — Mlog retains ~90-100 lines)
- `logs/Clog-post-restart.txt` (post-restart remnant; bulb-era Clog lost:
  block-buffered stdout + truncation on pgphoto restart)
- Battery 100% → 56% across the session (long bulb exposures)

## Regression tests

Offline (existing, green):
- Driver: bulb hold clamp incl. degenerate inputs (test-pentax-utils.c)
- Driver: bulb action lifecycle incl. cancel/busy (test-pentax-bulb-action.c)
- Driver: dual-format idle-gap reconcile (test-pentax-reconcile.c, #73)
- Canary probe: B-mode coordinate handling (#208/#209 tests)

Hardware canary requirements (add to bench checklist):
1. Dial B → 261 list collapses; dial off B → list restores. Assert both.
2. Bulb wheel 40s: session survives past 30s; file lands; no disconnect.
3. Bulb wheel capture: exposure actually occurs (file + EXIF duration
   ≈ requested), no red-square/no-exposure acceptance.
4. AF drive in established session (already operator-confirmed once).

## Observability defect (cross-cutting)

pgphoto Clog is block-buffered: 0 bytes during quiet operation, and
truncated on restart — incident evidence is routinely lost. Fix
candidate: line-buffered stdout/stderr in the pgphoto wrapper
(`stdbuf -oL` equivalent or `setvbuf` in the stage2 loader), or a
flush-on-signal handler. Tracked in the sweep record defect #4.
