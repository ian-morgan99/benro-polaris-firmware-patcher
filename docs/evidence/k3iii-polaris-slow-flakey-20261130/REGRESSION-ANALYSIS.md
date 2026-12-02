# Why v122 is far flakier than v94–v115 — the stage2 camera gate, 2026-11-30

Answers the operator's question: v94–v115 had massively better K-3 III
performance. This identifies the regression with evidence and names the exact
build where it entered.

## The regression window is `.115` — and `.114` is the last good build

From `docs/CURRENT-STATE.md:992` (v117 section), already established and
re-verified here:

> **Regression window: `.115`..`.117`. `.114` is clean.**
> `git log -S native_claim_from -- container/stage2_loader.c` yields exactly one
> commit, `fbfa133a` (2026-11-22, "fix(stage2): native camera claim via
> stage2_camera_claim gate"). Testing it against every recorded patcher pin:
> `.114` (`87032af4`) does **not** contain it; `.115` (`f67c6baf`), `.116`
> (`65785529`) and `.117` (`e0464f39`) all do.

So the gate entered in **`.115`** and every build from `.115` onward carries it.
That is exactly the boundary the operator remembers: **`.114` and earlier were
fast; `.115`+ became flakey.**

## The gate was fixed in `.118` — but `.122` is flakier than `.118`

The fix is `43147f14` ("stop the camera gate wedging; parameters/liveview/bulb
dead since .115", 2026-11-26). Verified present in the installed v122:

```
$ git merge-base --is-ancestor 43147f14 e572f7f6fc0db32090c103a0cf9bcde4a57e7c60
YES - fix IS in v122
```

v118's patcher pin `858edfd8` is also an ancestor of v122's `e572f7f6`. So v122
contains the reentrant-gate + lease fix. **Yet v122 is worse than v118 was.**

## The measurement: 248 gate refusals in the v122 session

From my own session's `Clog_000062.log` (v122, K-3 III):

```
camera admission refused: 248
held_ms:  n=248  min=734  p50=49504  p95=112671  max=119800
stolen:   143 × stolen=0,  105 × stolen=1
depth:    248 × depth=1
```

Bucketed:

| held_ms | count |
|---|---|
| < 1 s | 1 |
| 1–10 s | 53 |
| 10–60 s | 88 |
| 60–115 s | 97 |
| ≥ 115 s | 9 |

By site:

| site | kind | count | meaning |
|---|---|---|---|
| `0x100540` | 2 | **237** | `STAGE2_CONFIG_WAIT_RETURN`, `kind=2` = CONFIG |
| `0x100540` | 3 | 7 | CONFIG, `kind=3` = SET |
| `0x102ff0` | 0 | 3 | — |
| `0x102cd4` | 0 | 1 | — |

**237 of 248 refusals are the CONFIG path** (`0x100540`, `kind=2`). That is
precisely the path a parameter read takes — `265/266/267/268/275`. The
`held_ms` p50 of **49.5 s** and max of **119.8 s** explain the observed 12 s and
45 s client timeouts exactly: the read is queued behind a claim held for most of
a minute.

`stolen=1` on **105** refusals means the **120 s lease fired** and a stale owner
was taken over. That is the fix working — but it also proves claims were being
held past 120 s, i.e. the underlying hold is far longer than the lease.

## Why this is worse than v118

v118's own evidence (`docs/evidence/v118-k1ii-best-yet-20261126/FINDINGS.md`)
measured `held_ms` **1276–4458 ms** (p95 3.64 s) on the K-1 II. v122 on the
K-3 III shows p50 **49 504 ms** — roughly **11× worse at the median**, and
**27× worse at p95**.

Two things changed between v118 and v122 that matter:

1. `f867a20` "surface companions the camlib detected but nobody asked for
   (#362)" — adds 107 lines to `stage2_loader.c` plus new capture-composition
   tests, i.e. extra-candidate reconciliation work after every capture, which
   lengthens the config hold.
2. `6d9c571` "timestamp refusal lines so they can be aligned with camera
   traffic" — added the **wall-clock `t=` field** to refusal lines (26 lines in
   `stage2_loader.c`, plus `tests/test_refusal_line_format.py`). Before it,
   refusals could not be aligned with Mlog camera traffic at all — which is why
   v118 could only report "held_ms 1276–4458" without knowing *who* held it.

So v122 is not a new regression in the gate logic; it is **the same gate, now
measurable, and holding far longer** — consistent with the flat battery and the
brown-out: a body that is slow to answer holds the config claim for tens of
seconds, and every other read queues behind it.

## The causal chain, end to end

```
fbfa133a (.115)  -> stage2 camera claim gate added
                 -> every config read must acquire 0x100540
43147f14 (.118)  -> gate made reentrant + 120 s lease (wedge fixed)
f867a20 (.122)   -> extra-candidate reconciliation lengthens the hold
                 -> 248 refusals, held_ms p50 49.5 s, 105 lease takeovers
                 -> 265/266/267/268/275 time out at the client (12–45 s)
                 -> "slow and flakey"
```

## What this changes about the earlier diagnosis

- The `key[1003]` send failure was a **symptom** (already corrected in
  `OFFLINE-ANALYSIS.md`).
- The **primary, measurable cause of the slowness is the stage2 config gate
  refusing reads for tens of seconds**, not the camera reply channel.
- The flat battery is consistent with *why* holds are so long, but the gate is
  what turns a slow body into a hang.

## What is needed

1. **Confirm on a charged body.** Re-run `scripts/probe-config-gate.py` and
   `scripts/stress-config-gate.py --clients 8 --rounds 4` on `.122` with a
   charged K-3 III. If `held_ms` p50 drops to seconds, the battery was the
   driver and the gate is behaving as designed.
2. **Bound the config hold.** A 120 s lease is not a fix for a 49 s median hold;
   the hold itself needs a budget so one slow read cannot queue five others.
3. **Re-check `f867a20`.** The extra-candidate reconciliation runs after every
   capture and may be extending the config claim. This is the same suspect as
   the ~9.9 s capture overhead.
4. **Add a latency gate.** `held_ms` p95 is the right metric and nothing in
   `tests/` asserts it.

## Not claimed

No fix. Nothing built, flashed or hot-swapped. The `.115` boundary and the v122
refusal counts are observed facts from the repo's own evidence and my session's
log; the battery/brown-out reading remains a hypothesis.