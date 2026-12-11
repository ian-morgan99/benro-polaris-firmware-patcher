# Performance: where the time actually goes (2026-12-11)

Measured on the head (K-1 II, sw:6.0.0.54.129, healthy session). Question asked: *"that
doesn't sound like performance will be noticeably different with AF, LV? How about value
setting?"* — answered with numbers rather than assertion.

## Value setting: reads are fast, writes cost a fixed ~530 ms

Time from sending a 9090 frame to the first matching reply frame:

| operation | median | range | n |
| --- | --- | --- | --- |
| `286` state read | 3 ms | 3–4 | 10 |
| `267` EV read | 7–9 ms | 5–118 | 20 |
| `265` ISO read | 57 ms | 5–261 | 8 |
| `262` MF jog | 11–17 ms | 9–29 | 16 |
| `260` EV set | **530 ms** | 524–550 | 20 |
| `258` ISO set | **530 ms** | 524–539 | 10 |
| `261` shutter set | 634 ms | 628–637 | 8 |
| `259` WB set | 635 ms | 629–648 | 8 |

A burst of 20 EV writes with no gap took 10.86 s — **543 ms per write, serialised**. So the
~530 ms is a per-write cost, not a rate limit that amortises.

Attribution, from source:

* pgphoto's SET path is a direct `gp_camera_set_config` (`gpManager.decompiled.c:5399` and
  siblings) with **no sleep** around it.
* Our camlib's Pentax write path (`_put_Pentax_*` → `ptp_pentax_set_device_prop_raw`) has no
  500 ms settle either.
* The tight 524–550 ms spread across different widgets (EV, ISO) and the slightly higher
  628–648 ms for shutter/WB points at a fixed cost in the write transaction itself — most
  likely the body applying the setting, or a poll-for-completion loop in the PTP layer.

**Not yet isolated.** The discriminating test is a direct `gphoto2 --set-config` against a
body on the PC with `--debug` timestamps: if the same ~530 ms appears there, it is
camlib/camera and not pgphoto; if it is ~10 ms, it is pgphoto's dispatch. No Pentax body was
attached to the PC during this session, so that test is outstanding. Do not optimise against
this number until it is attributed — if it is the body applying a setting, there is nothing
to optimise.

Practical consequence regardless of attribution: **batch setting changes**. Setting EV + ISO +
shutter + WB sequentially costs ~2.3 s; there is no way to make that parallel through one
9090 link, and no benefit to retrying writes.

## AF: the sweep's wall clock is the camera cadence, and that is now measured

Component costs:

| component | median |
| --- | --- |
| Focus nudge `311 adj:1` (a real move) | **13 ms** |
| Focus nudge `311 adj:0` (no move) | **6989 ms** |
| AF drive `262 mod:0` | **6982 ms** |

That last pair is the interesting one: a nudge that moves nothing costs the same ~7 s as a
full AF drive. So `311` is not a cheap relative jog — it goes through the same ~7 s path as
autofocus. (Earlier MF jogs via `262 mod:1` were 11–17 ms, so `311` and `262 mod:1` are
very different paths.)

Sweep wall clock, 6 steps: **78.6 s**, of which the fresh-frame waits dominate. Per step the
sweep pays: nudge (~7 s if it goes through `311` with no movement, ~13 ms if it moves) +
settle 0.8 s + wait for a post-nudge frame (up to `AF_FRESH_WAIT=12` s, cadence 5.25 s).

So the honest answer to "will performance be noticeably different": **no, not for AF or
liveview, and here is why, with numbers.**

* Liveview frame rate is the body's delivered cadence: **median gap 5.25 s, range
  4.83–5.47 s** over 11 frames in 60 s. Nothing in the patcher can make the K-1 II produce
  preview frames faster. What changed is only the *churn on top of it*: 0 stream opens per
  60 polls instead of 5, and no PCP flashing.
* AF sweep duration is bounded below by that same cadence. A 12-step sweep cannot complete
  in under ~63 s if every sample must be fresh, however fast the software is.
* What *did* change performance-wise: the sweep previously **never ran at all** on the head
  (no HTTP client), and when it did run in simulation it could burn 144 s+ waiting. Now it
  runs, and gives up promptly when no frame can arrive. That is a correctness fix with a
  wall-clock benefit in the failure case, not a speed-up of the success case.

### One real optimisation available

Step rate vs cadence: at the default settle of 0.8 s, most steps score a stale frame (4 of 6
in the measured run). Waiting ≥5.3 s per step would make every sample fresh but stretches a
12-step sweep past a minute. That is a quality/latency trade-off for the operator to choose,
not something to decide in code. `AF_SETTLE` already exposes it.

## Liveview: what the reader actually bought

| | before (v129) | now |
| --- | --- | --- |
| Stream opens per 60 polls | 5 | **0** |
| Frames delivered | via reconnect per grab | 19 through one held connection |
| Camera screen | flashes PCP ↔ menu every ~7–9 s | stays in live view while watched |
| Frame rate | 0.19 FPS | 0.19 FPS (unchanged — body cadence) |

So: noticeably different **behaviour** (no flashing, no reconnect churn, no risk of the
session being torn down mid-sweep), not noticeably different **frame rate**. Those are
different claims and only the first is made here.

## Outstanding

1. Attribute the ~530 ms write cost (direct-PC `gphoto2 --set-config --debug` timing).
2. `311` vs `262 mod:1` cost asymmetry (6989 ms vs 11 ms) — worth understanding before
   relying on `311` for fine focus work, since the sweep uses it.
