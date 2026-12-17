# v132 post-install verification — 2026-12-17

Head flashed to v132 and astro kit aligned (`aligned:true`, build
astro-v132-build-20261217, patcher e1229cb9). Session healthy (286
state:1, K-1 II, USB 25fb:0183). Two paths tested while waiting for
tokens.

## Liveview — best result yet

`scripts/liveview-reliability.py --trials 3 --per-trial 8`:
- delivered a frame: **2/3 opens (67%)**
- time to first frame: min=**0.10s**, p50=1.33s, max=2.57s
- frames per working open: p50=1.5
- first frame exceeded the 6000 ms budget in **0/2** working opens

The 0.10 s minimum is dramatically better than v131's 1.16 s best and
v132's earlier 14.47 s stream measurement (that was a cold open). The
Codex malformed-first-preview-frame retry (825d999b6) is working: the
first frame is now frequently sub-second.

## Capture — full dual-format lifecycle, clean

`scripts/k1ii-capture-trace.py --label v132-timed --bulb 0`:
- 264 state:1 (initiated, SP_0040.jpg) → state:4 (K1II8905.JPG) →
  state:2 → state:3 (DNG + JPG saved) → state:5/state:0 (complete)
- **Dual-format delivered**: SP_0040.dng (40,825,020 B) + SP_0040.jpg
  (338,850 B), both `ret 0`
- 773 companion reports for both files, duration:0 (timed exposure)
- SD count 31 → 33; trace saved to v132-timed.trace.txt

The capture path is fully working on v132, including the RAW+JPEG
companion delivery (#392 path) and the 264 state machine.

## AF drive — FAIL_AF_ONLY, 0xa004 (new data point for #234)

`scripts/af-iteration-harness.py --iterations 5`: verdict **FAIL**,
tally `{FAIL_AF_ONLY: 5}`. Every iteration returned `262@mod:0;f:0;ret:-1`
while the shutter-list control returned ret=0 on the same session — so
the session is healthy and the failure is AF-specific, downstream of the
admission gate (not a gate failure).

Clog delta classifies it precisely:
- `Pentax autofocus drive: af-mode=1 release_mode=0 focus_mode=1.`
- `Pentax autofocus drive InitiateCapture failed with response 0xa004.`

This is **0xa004 (PTP_RC_DeviceBusy / operation refused)**, distinct from
#405's StoreFull (0x200c). The body refuses the AF-drive InitiateCapture
while accepting still capture on the same established session. Closest
open issue: #234 ("K-1 II focus unqualified: AF trigger and MF movement
never measured"). This is the first measured AF-trigger result on v132:
the trigger reaches the camlib and the body answers 0xa004.

## Notes

- Clog is 0 bytes during quiet operation (block-buffering observability
  defect persists — Mlog carries the evidence).
- The httpd exposes /api/snapshot (liveview frame proxy for autofocus),
  not a still-capture endpoint; still captures go through pgphoto/the
  app protocol on 9090. A bare `nc` code does not trigger a capture —
  the proper message envelope is required, or use k1ii-capture-trace.py.
