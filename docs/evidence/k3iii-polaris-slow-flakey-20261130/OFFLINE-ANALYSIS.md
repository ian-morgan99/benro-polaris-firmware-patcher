# What the evidence still tells us with the body flat, 2026-11-30

The K-3 III battery is flat, so the body cannot be re-tested. This records what
the already-captured bytes still prove, what a flat battery changes about the
interpretation, and what can be done without hardware.

## The flat battery is consistent with the evidence — and explains the disappearance

- The camera went `state:1` → `state:-53` → `state:-2` → **gone from USB** with
  **zero** `usb_disconnect` / `remove@` events in `dmesg`.
- A cable fault or a hub problem would normally log a kernel USB removal. A body
  losing power does not: it simply stops answering, then stops enumerating.
- So the earlier "camera died at 22:15:17" is best explained as **power loss**,
  not a driver or packaging defect.

This does **not** invalidate the `key[1003]` finding, but it does reframe it — see
below.

## Correction: the `key[1003]` send failure is a *symptom*, not the root cause

New evidence, gathered after the reboot with **no camera attached**:

```
[22:56:04:340 INFO-sp_msgComm]:SP_sendMsg[77]:SP_sendMsg success; key[1003],type[2],code[265],val[-100]
```

`SP_sendMsg[77]` = **success**, on `key[1003]`, with no camera present. And the
live queue agrees:

```
0x000003eb 65538  root  666  used-bytes=0  messages=0  lspid=247  lrpid=248
send_time=Mon Nov 30 22:56:28 2026   qnum=0
```

So `key[1003]` **does** accept sends when the daemon is healthy. The 201 ×
`SP_sendMsg Fail; key[1003]` in the earlier session were **not** a broken queue.

### The actual transition, to the second

| Time | Event |
|---|---|
| 21:36:28:295 | `SP_sendMsg success; key[1003], code[265]` |
| 21:36:28:297 | **last real reply** `code[265],val[RD:0;V:2;R:100,200,…]` |
| 21:36:42–47 | 4 more `success` (no reply) |
| **21:36:47:833** | `code[266]` → **first `Fail`** |
| 21:36:49:111 | `code[261] val[s:0;]` → `Fail` |
| 21:36:50:278 | `code[265]` → `Fail` |
| 21:36:57:115 | `286` still `state:1` — **camera reports healthy** |
| 22:15:17 | `state:-53` — power finally gone |

The sends start failing **22 seconds after** the last good reply, while the body
still reports `state:1`. That ordering is the important part: the daemon stopped
being able to enqueue **before** the camera was gone.

Read together with the flat battery, the most economical explanation is that the
body was already browning out at 21:36 — enough power to answer `286`, not enough
to service the camera command queue — and the daemon's sends began failing
because the consumer side stopped draining. **This is a hypothesis, not a
finding**: it cannot be confirmed without a charged body.

## What is now *not* supported

- "The camera→app queue is permanently broken." Refuted: sends succeed when the
  daemon is healthy.
- "A driver/session defect caused the hang." Not supported by this evidence. The
  direct-CLI `0x02fa` is still real, but with a flat battery it is equally
  explained by the body being unresponsive.
- The crash-loop and Wi-Fi exhaustion were **transient**: both cleared on reboot
  (4 → 0 `pgphoto is exit`, 479 → 0 `tdata_disc_grp`). They were aggravators.

## What the evidence still establishes

1. **The ~9.9 s capture overhead is real and constant** (`CURRENT-STATE.md:712`,
   measured on this body in M mode: 1 s/5 s/10 s → 9.6/9.8/10.0 s overhead).
   Exposure is honoured exactly; the transfer is not the cost.
2. **The prime suspect is in our own code and is statically bounded.**
   `pentax_reconcile_extra_candidates()` is called **unconditionally after every
   primary capture** (`camlibs/ptp2/library.c:7631`) with `max_count=8`,
   `max_ms=120000`, and a **200 ms `usleep` on transient failure**
   (`pentax-utils.c:2142`). The `+524` dual-format hint is explicitly *not*
   allowed to gate it (`library.c:7628`). On the success path it exits as soon as
   `count >= required_count && !cycle_active`, so an empty queue should be cheap
   — **but this has never been timed on-device**, so it remains a candidate.
3. **Cold-read penalty is per-parameter**: first read 150–1200 ms, subsequent
   7–240 ms. Five parameters on a settings screen ≈ up to ~6 s.
4. **Client timeout is 2000 ms per step** (`MountSession.kt:435`) against a path
   that can take 12–45 s — that mismatch is why the UI hangs rather than errors.
5. **No gate covers latency.** `k1ii-latency.py` is not referenced by `tests/`
   or any workflow. A 10 s regression would ship silently.

## What can be done without the body

Ordered by value, none of it needs hardware:

1. **Add a latency gate.** Wire a timing assertion into
   `tests/run_prerelease_gate.sh` so capture overhead and parameter-read budgets
   are fail-closed. This is the prerequisite for every other item — without it,
   any fix here regresses invisibly.
2. **Make the reconciliation cost measurable.** `STAGE2_CAPTURE_TRACE` is
   already wired (`stage2_loader.c:2149`) but declared-off in the launcher.
   Enabling it must go through a **flashed** build (a runtime `export` is
   forbidden by `AGENTS.md`), so it queues behind the next candidate.
3. **Client-side fixes, which need no driver and no body:**
   - per-code timeouts (camera ops 30–60 s, gimbal reads stay 2 s);
   - batched prefetch or cache-with-TTL for the five settings parameters.
4. **Bounded restart backoff** so a dead body cannot produce a restart storm.
5. **Replace the SD card.** FAT errors went **975 → 1345** across a remount, so
   the card is damaged, not stale. Until it is replaced, every log-based
   measurement — including any future latency work — is unreliable.

## What still requires the body

- Timing the reconciliation with the trace on (item 2).
- Confirming or refuting the brown-out hypothesis: charge the battery, then
  re-run `canary-probe.py --probe` and check whether `265` answers.
- Any capture-latency re-measurement.

## Not claimed

No fix. Nothing was built, flashed or hot-swapped. The brown-out reading is a
hypothesis consistent with the byte ordering; the `key[1003]` refutation and the
reboot deltas are observed facts.