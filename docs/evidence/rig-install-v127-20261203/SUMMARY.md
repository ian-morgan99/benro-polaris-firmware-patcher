# v127 installed on the rig — 2026-12-03

Candidate: `astro-v127-gate-fairness-20261203` (`6.0.0.54.127`)
Target: Polaris head, `root@192.168.0.1`, K-1 II attached (`25fb:0183`)
Purpose: fix #399 — CONFIG starves AF and settings SET at the stage2 admission gate.

`.log` files under `docs/evidence/**` are gitignored (`.gitignore:118`), so this file is the
durable record. Raw logs remain on disk here: `install.log`, `af-iter.log`,
`config-gate-probe.log`, `settings-ab-traced.log`.

## Install

| | value |
|---|---|
| before | `FwVer:6.0.0.54.126;date:2026.12.03;` |
| after | `FwVer:6.0.0.54.127;date:2026.12.03;` |
| uptime before → after | 23643 s → **32 s** (reboot proven, not an AP flap) |
| zip SHA-256 | `4abcd5f06ed88cd360ff6c96b2368683ad373a68b65fc7b7a24c96a2999c20ea` |
| MD5s on device | appfs, polaris403, polaris413 all OK |
| kit | `installed-verified`, `kit_build_id` matches candidate |
| identity re-check after kit | **PASS** |
| receipt | `out/astro-v127-gate-fairness-20261203/install-receipt.txt` |

Pre-flight refused twice with `camera present/busy (286 state:1)`. `state:1` is present-and-ready,
not mid-exposure — `docs/CURRENT-STATE.md:2923` records it as "state:1 (ready)", and
`scripts/settings-ab-traced.py:56` aborts when `state:1` is *absent*, treating it as the ready
precondition for writing settings. The installer refuses a flash on that same value. Filed as #406;
whether the check also fails to catch a live exposure is untested — there is no retained 286 frame
from during an exposure to compare against. Before overriding I confirmed no exposure was in flight
by hand: direct 286 probes returned no frame at all, and the live log tail held only gimbal
telemetry and `SP_LogPathInit` lines.

## The fix is in the shipped binary, not just the source tree

Verified on device after reboot:

```
/app/lib/stage2/libpolaris_stage2.so   STAGE2_GATE_WAIT_FLOOR_POLLS present  -> 1
existing markers (STAGE2_NATIVE_GATE, "camera admission refused")            -> 2
ptp2.so "InitiateCapture failed with response"                               -> 1
```

libgphoto2 pinned at `a7e9fc38b`, identical to v126, so the gate policy is the only behavioural
delta between the two builds.

## #399 — fixed, measured

| | v126 real-world session | v127 after install |
|---|---|---|
| `camera admission refused` lines | **46** (45 `last_owner_kind=2`) | **0** |
| AF iterations reaching the camlib | 0 of 4 enables | **5 of 6** |
| `Pentax autofocus drive` lines in Clog | 0 | 10 |

`Clog_000036` since this boot contains **zero** `camera admission refused` lines across the AF
harness, both config probes and the settings run.

Two defects, both required:

1. `has_priority()` gave CONFIG no awareness of queued AF — it yielded only to setters, so a UI
   polling settings began the next read the instant the previous released, and a queued AF request
   never won however long it waited. CONFIG now refuses to *begin* while CONTROL is queued.
   Fairness, not preemption: nothing is stolen mid-read.
2. `budget` is a poll count, not milliseconds (2 ms/poll). pgphoto's 500 for AF is ~1 s against
   config reads measured at 2838 ms median / 4693 ms max. CONTROL and SET get a 2500-poll floor.

Bounded by `stage2_config_fairness_cap_polls` (1500 ≈ 3 s) so MF polling at ~9 Hz (#403) cannot
invert the starvation onto config reads.

## Regression check — config reads still work

`scripts/probe-config-gate.py --rounds 4`, exit 0:

```
265 iso                    real V=3   options=13
266 white-balance          real V=0   options=19
267 exposure-compensation  real V=15  options=32
268 shutter-speed          real V=19  options=57
275 aperture               real V=21  options=23
refusals in Clog after probe: 0 (delta 0)
VERDICT: every parameter code answered with a real value list
```

This is the check that matters for the fairness change: had CONFIG's yield inverted starvation,
config reads would refuse here. They do not.

## Settings delivery — verified by read-back, not just ret

`scripts/settings-ab-traced.py`, exit 0:

| setting | SET | ret | readback V | applied |
|---|---|---|---|---|
| shutter | `s:<idx>` | 0 | 0 | **True** |
| ev | `ev:0` | 0 | 0 | **True** |
| aperture | `f:0` | 0 | 0 | **True** |

`applied` compares the read-back `V:` against the value written, which is stronger than `ret:0` —
`ret:0` has previously been reported for values the body never applied. Values were restored to
as-found and re-confirmed by a follow-up probe (EV 15, shutter 19, aperture 21).

Code 261 is a *setting write* (shutter index), not capture; capture is code 264. No exposure was
fired.

## AF still fails — that is #405, not this

Every AF iteration returns `ret:-8` because the body answers `PTP_RC_StoreFull` (0x200c) to
`InitiateCapture`; our fork maps it to `GP_ERROR_FIXED_LIMIT_EXCEEDED`. Downstream of the gate.
The same body performed 40 drives at `ret:0` earlier the same day, so it is state-dependent.
Camera reports `storage:2`, which this repo documents as "SD card present"; free space is unknown.

## Not verified

- Whether the installer's busy-check would catch a live exposure. There is no retained 286 frame
  from during a capture, so `state:4/2/3/5` as camera states is unconfirmed — my original counts
  for those came from code 284 (gimbal) and were wrong. Settling it needs one 286 frame polled
  during a deliberate exposure.
- MF polling rate reduction (#403) — still ~9 Hz, still the reason the fairness cap is needed.
