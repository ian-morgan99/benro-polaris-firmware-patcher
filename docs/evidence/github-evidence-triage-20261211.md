# GitHub evidence triage — #374 #407 #408 #409 #410 #411 (2026-12-11)

Review of the test evidence posted on `ian-morgan99/benro-polaris-firmware-patcher`,
checked against `polaris-evidence-discipline` and `polaris-debugging`, with each item
re-verified on the head (K-1 II, sw:6.0.0.54.129) after the operator cleared the Pentax card.

**Headline: four of the six were symptoms of one wedged/full-card camera session, not code
defects.** They all cleared together once the card had space and the session was healthy.
The remaining two are real and are addressed below.

## Per-issue verdicts

| issue | verdict | layer | evidence |
| --- | --- | --- | --- |
| #411 EV empty / `ret:-2110` | **session-state symptom, cleared** | pgphoto/Stage-2 session, not driver | With a healthy session: `267@RD:0;V:15;R:5,4.7,…,-5;` and `260 ev:18 → ret:0`, readback `V:18`, restored. ISO was never broken, which is why it looked EV-specific |
| #408 282 format flips 0↔3 | **session-state symptom, cleared** | pgphoto state read | 6 back-to-back reads all `format:3`; 4 more after a capture all `format:3`. No flip observed with a healthy session |
| #409 StoreFull with 249 GB free | **misdiagnosed in the issue, then corrected in its own comments** | camera card, not code | `PTP_RC_StoreFull = 0x200C` (`ptp.h:1241`), `PTP_RC_DeviceBusy = 0x2019` — the stage2 remap naming is correct. The 249 GB figure is the *Polaris* SD (code 775), a different card from the Pentax card in the body. After the operator deleted files from the Pentax card, capture completed: `264@state:4` at 10.0 s, `773` file event at 16.1 s (`SP_0029.jpg`, 336046 bytes), `264@state:0` |
| #410 restart leaves `state:-2` | **real, partially mitigated** | patcher (`restart_gphoto.sh`) | A Polaris reboot clears it (issue's own update); `restart_gphoto` alone does not. The helper waits for port 8080 readiness but does not check camera init (`286 state:1`), so it reports success into a wedged session. See below |
| #407 AF reply overwritten | **fixed and now verified end-to-end** | patcher (already fixed) | `recent[]` ring with `seq` is live: two 262 replies retained with distinct seq (1620, 1621) while the single-slot view shows only the newest. AF `262@mod:0;f:0;ret:0` and MF `mod:1;f:1;ret:0` both arrive at a listening client. The 2026-12-10 comment ("no 262 frame at all") was the wedged session, not a routing defect |
| #374 liveview ~0.08 FPS | **real, and it is the body's cadence** | camera/MJPG-Streamer, not transport | Re-measured with a healthy camera: frames at 2.44, 7.87, 13.3, 18.08, 23.34, 28.37 s — gaps of ~5.3 s (0.19 FPS). Better than the reported 0.08 FPS, still not usable live view. The camera produces a frame in 5 ms (`get-frame returned 0x2001`); the ~5.3 s spacing is the delivered cadence |

## The operator's observation that unlocked #374 and the reader

> "the first image appeared almost instantly, when live view was turned on, then it clogged again"

Byte-arrival timing on the stream confirms the mechanism exactly:

```
t= 0.00s +335b   total=335    SOI=0     <- headers + first boundary, instantly
t=10.00s +74b    total=409    SOI=0     <- silence
t=10.00s +4344b  total=4753   SOI=1     <- a whole frame bursts in
t=15.48s +74b    total=28844  SOI=1     <- silence again
t=15.48s +1448b  total=30292  SOI=2
```

And on a second connection made immediately after the first closed, the first frame arrived
at **1.83 s** rather than 14.68 s. So the delay is not a per-connection MJPG-Streamer cost —
it is the phase of the body's ~5.3 s frame cadence. A new connection waits for the next frame
the body produces. The "instant first image" in the WebUI is the **cached** frame being served
while the stream is still waiting for its first real frame.

This also explains the persistent reader's earlier on-device failure: against a body that was
not producing frames (wedged session / full card), the source sends headers + first boundary
and then nothing, which is indistinguishable from a broken reader. **The reader was never
broken; the camera session was.**

## What changed in code

### 1. Reader fallback no longer starved by a silent reader (real defect)

`snap_refresh_now()` suppressed the one-shot grab whenever a reader *process existed*. Measured
on the head, a reader can be alive and connected while delivering nothing, so that turned a
useless reader into a total `/api/snapshot` outage. It now suppresses the fallback only while
the reader is demonstrably delivering (a frame landed within the freshness window), tracked via
`g_snap_stream_last_frame_t`.

Two bugs were found by the new gate while fixing this:

* **Seeding bug:** `snap_stream_supervise()` stamped "now" into the delivery timestamp when no
  reader was running, making a freshly started silent reader look recently-delivering for a
  whole freshness window. The watchdog now references reader start time instead.
* **Test bug (mine):** the first version of the gate asserted on a *second* connection within
  3.6 s, but a grab against a silent source blocks in `recv()` for 6 s, so no second attempt
  can appear in that window even when the fallback works. It also initially seeded a fresh
  cached frame, so `serve_snapshot()` never requested a refresh at all.

Gate: `test_silent_reader_does_not_starve_the_fallback`. Negative control verified — reverting
to process-existence suppression gives `assert 1 >= 2` (only the reader's own connection).

### 2. Persistent reader default flipped ON, on hardware evidence

With a healthy session, 60 polls over 61 s:

| build | stream opens | frames written |
| --- | --- | --- |
| installed v129 (`:8090`) | **5** | — |
| persistent reader (`:8099`) | **0** | **19** through one held connection |

`POLARIS_SNAP_STREAM=0` remains the escape hatch and restores v129 behaviour exactly.
`test_reader_is_on_by_default` pins the default; its negative control fails as required.

### 3. #370 latency re-verified on the default-on build

Median 13.7 ms, p95 36.4 ms over 15 samples — against 6140 ms before #370. No regression.

## What was NOT changed, and why

* **#409 remap** — correct as-is. `0x200C` is StoreFull in this codebase's `ptp.h:1241`; the
  issue's own correction comment establishes this. Changing it would break the #181 fix.
* **#408 / #411** — no code change. Both cleared with a healthy session and are recorded here
  as session-state symptoms so they are not re-filed as regressions. If either recurs with
  `286 state:1` and a non-full card, that is new evidence and should reopen them.
* **#410** — `restart_gphoto.sh` waits for port 8080 but not for camera init. Adding a
  `286 state:1` readiness check is the right fix, but it needs a wedged-session reproduction
  to gate against, which requires deliberately wedging the camera. Not done blind; recorded
  here as the next step rather than shipped untested.
* **#374** — the ~5.3 s cadence is the body's delivered rate. Nothing in the patcher can make
  the K-1 II produce frames faster; the persistent reader removes the *additional* open/close
  churn on top of it, which is the part that was ours.

## Harness

`benro-polaris-test-harness` @ `ef4fc69` (2026-11-29), clean tree. It has no scenario for
282/267/260 semantics — those opcodes exist only in our `polaris-httpd.c` opcode table, and
pgphoto's handlers are in the vendor binary, not in any source the authoritative-source lookup
searches. Per the harness's own rule (*recorded physical behaviour → harness contract →
consumer regression test*), the observations above are now recorded physical behaviour; turning
them into scenarios is the next step, and they should be recorded as **session-state-dependent**
rather than as fixed values, since that is what the evidence shows.

## Verification states (per evidence-discipline §5)

| change | state |
| --- | --- |
| Reader fallback fix | `logic-tested` (named gate, negative control) **and** `hardware-qualified` for delivery (19 frames, 0 opens on the K-1 II) |
| Reader default ON | `hardware-qualified` on K-1 II only. K-3 III and K-01 remain untested on the head |
| #407 correlation | `hardware-qualified` (replies arrive, `recent[]` retains both) |
| #408 / #411 / #409 | cleared by operator action (card space + healthy session); no code change |
