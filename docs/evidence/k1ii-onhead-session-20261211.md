# K-1 II on-head session: AF sweep works for the first time (2026-12-11)

While the K-1 II was attached to the Polaris head with a healthy session (after the operator
cleared the Pentax card), the full camera path was exercised end to end. This records what
was measured, what was fixed, and what remains unproven.

## Results

| test | result |
| --- | --- |
| Capture soak, 6 shots | **6/6** completed with a `773` file event; ~14–17 s each, no drift |
| AF drive (`262 mod:0`) | `ret:0` in 7.0 s, repeatable |
| MF jog (`262 mod:1;f:1` / `f:0`) | `ret:0`, ~0.1 s |
| EV round-trip (`260`/`267`) | 0 → 18 → 0, readback verified at each step |
| ISO round-trip (`258`/`265`, by index) | idx 0 (100) → 2 (400) → 0 |
| Shutter round-trip (`261`/`268`, by index) | idx 21 (1/4) → 23 (1/6) → 21 |
| WB round-trip (`259`/`266`, by index) | idx 0 (auto) → 2 (daylight) → 0 |
| Preview on/off cycling (`291`) | 3× on/off, all `ret:0`, session intact afterwards |
| Liveview cadence, 60 s | 11 frames; gaps 4.83–5.47 s, **median 5.25 s (0.19 FPS)** |
| Persistent reader churn | **0 opens / 60 polls, 19 frames** through one connection (baseline: 5 opens) |

All settings were restored to their original values after each round-trip.

## The AF sweep ran on the head for the first time

`autofocus.sh` had never worked on a real head: it shelled out to `${AF_CURL:-curl}` and the
head has no curl. Every call returned 127, the focuser never moved, and the sweep reported
`handshake:0`. Fixed by extending `polaris-mount fetch` with `--method`/`--data`/`--status-out`
(the house pattern `polaris-autoalign.sh` already used for GETs) and rewiring the sweep to it,
with a fail-fast that names the cause when no client exists at all.

Real sweep on the head (6 steps, live view on):

```json
{"state":"done","step":6,"steps":6,
 "best":{"step":1,"score":412765.6304,"hfr":0.7158},
 "handshake":1,"gave_up":0,"fresh_frames":2,"stale_frames":4,"wait_ms":78600,
 "samples":[
   {"step":0,"score":0,"hfr":null,"fresh":0},
   {"step":1,"score":412765.6304,"hfr":0.7158,"fresh":1},
   {"step":2,"score":412765.6304,"hfr":0.7158,"fresh":0},
   {"step":3,"score":356526.6133,"hfr":0.7475,"fresh":0},
   {"step":4,"score":400569.5733,"hfr":0.8554,"fresh":1},
   {"step":5,"score":400569.5733,"hfr":0.8554,"fresh":0}]}
```

Honest reading of that: the sweep **moves the lens, fetches frames, scores them and settles** —
which it has never done before. But 4 of 6 samples are stale (the same frame scored twice:
steps 1/2 and 4/5 are identical), because the body's ~5.3 s cadence is slower than the sweep's
step rate. So the V-curve is coarse: it found a best step, but with only 2 genuinely fresh
samples the precision is limited. That is a cadence property, not a bug — but it means AF
quality from this sweep should not be over-claimed.

### Giveup now fires

With live view off, the sweep reported `gave_up:1` and finished in 19.3 s of waiting instead
of paying `AF_FRESH_WAIT` on every step. Previously `gave_up` stayed 0 forever because the
miss counter was gated on `prev` being non-empty, and `prev` is empty exactly when no frame
arrives. Measured on the head before the fix: `wait_ms` climbed
12390/24790/37180/49590/61990/74380 with `gave_up=0`.

Two gates were added, each with a verified negative control:

* `test_sweep_fails_fast_when_no_http_client_exists` — no client at all must fail naming the
  cause, not report `handshake:0`.
* `test_sweep_gives_up_when_no_frame_exists_at_all` — drives the sweep with a stub client whose
  meta replies are empty (the actual on-head condition). My first version of this gate used a
  stall source instead, where `prev` is `-1` rather than empty, so the old code still counted
  and the negative control **passed** — a vacuous gate, deleted and rewritten. With the correct
  condition the negative control fails as required (`gave_up=0`).

## #374 cadence, precisely

Over 60 s: 11 frames, gaps 4.83 / 5.43 / 5.43 / 4.78 / 5.26 / 5.03 … — median **5.25 s**,
range 4.83–5.47 s. Very regular. That regularity is the body's delivered preview cadence;
nothing in the patcher can make the K-1 II produce frames faster. What the persistent reader
removes is the additional open/close churn on top of it.

## Verification states

| item | state |
| --- | --- |
| Capture, AF, MF, EV/ISO/shutter/WB, preview cycling | `hardware-qualified` on K-1 II (this session) |
| AF sweep end-to-end on head | `hardware-qualified` for "moves, fetches, scores, settles"; precision limited by cadence (4/6 stale) |
| Persistent reader | `hardware-qualified` on K-1 II (0 opens, 19 frames) |
| K-3 III / K-01 on head | still untested there |
| #410 restart readiness | still open — needs a supervised wedge reproduction |
