# K-3 III regression bisect — v92/v94 baseline vs current

**Status:** analysis complete, one candidate isolated, **no fix attempted**.
**Date:** 2026-11-28.
**Operator statement being tested:** *"K-3 III recognition and camera control was strongest between v92 and v94. Whatever we broke, revisit the differences specifically for the K-3 III between current and v92."*

## Endpoints used

| | libgphoto2 | patcher |
|---|---|---|
| v92 (`6.0.0.54.92`, `o-v18n-standard-pentax-scsi-20261102`) | `4fba11d8` | `4649ae23` |
| v94 (`astro-v94-k3iii-held-bulb-20261103`) | `43dccb81` | `ec22f3da` |
| current (v121) | `089ae66c` | `9065600f` |

All three driver commits are on one linear ancestry (`git merge-base --is-ancestor` passes for each step), so the ranges are true bisect ranges, not divergent branches.

## Finding 1 — the v92→v94 window contains no K-3 III change at all

The whole driver delta across the "strongest" window is **2 commits and 8 added lines**:

```
43dccb81b fix(pentax): gate focus peaking on active live view
560846c7c test(pentax): add persistent config latency benchmark   (tests only)
```

The production change adds the same guard to `_get_Pentax_FocusPeaking` and `_put_Pentax_FocusPeaking`:

```c
if ((params->pentax.model_no == PENTAX_MODEL_K1_MARK_II) && !params->inliveview)
        return GP_ERROR_NOT_SUPPORTED;
```

It is **K-1 II only**. For the K-3 III, `camlibs/ptp2` was byte-equivalent at v92 and v94. So the operator's memory of that window being strongest cannot be explained by a driver change inside it — whatever made v92–v94 good was already in place *at* v92, and whatever broke it came **after** v94.

That reframes the task: the window to examine is not v92→v94, it is **v94→current**, with v92/v94 as the known-good baseline.

## Finding 2 — recognition did not regress in the driver

Checked directly across `43dccb81..089ae66c` (95 commits, ~1000 production lines):

- `supported_model`, `vendor_mode_enabled`, `model_no` assignment, `GetDeviceInfo` handling: **no changed lines** in `camlibs/ptp2/library.c`.
- `_pentax_readiness_preflight`: **byte-identical** between v94 and current — same two-sample loop, same `PENTAX_ADMISSION_STRICT` predicate, same `pentax_conditions_are_idle` check. The driver's readiness gate did not tighten.
- `pentax_admission_probe_ok` / `PENTAX_ADMISSION_STRICT` already existed at v92 and v94 (verified with `git show <commit>:camlibs/ptp2/pentax-utils.h`), so the strict predicate is not a post-v94 introduction.
- Model token matching in the patcher (`stage2_model_is_k1_mark_ii`, matched on `"k-1 mark ii"`) correctly excludes the K-3 III and the original K-1, both at v92 and now.

`library.c` did change, but the additions are PTP→GP error-code mapping (`PTP_RC_DevicePropNotSupported` → `GP_ERROR_NOT_SUPPORTED`, etc.), motivated by a K-1 II observation. That changes *what error a caller sees*, not whether an operation is permitted — worth remembering when comparing failure reports across versions, because a v92-era `-1` and a current `-51` can describe the same underlying refusal.

## Finding 3 — the regression candidate is the Stage-2 camera gate, first shipped in v115

The patcher side gained a component that did not exist at v92 or v94: `stage2_camera_claim`, an admission gate around every native camera operation. At v92's `container/stage2_policy.c` there are **zero** references to `stage2_camera_gate` / `waiting_controls` / claim acquisition; the file is **75 lines**. It is now **275** with priority, preemption, nesting depth and lease takeover.

Bisect against the recorded `version_commit_binding` entries in `docs/RELEASE-VERSION-STATE.md`:

| release | patcher commit | gate present | wedge fix present |
|---|---|---|---|
| .113 | `57dc1c63` | no | no |
| **.114** | `87032af4` | **no** ← last good | no |
| **.115** | `f67c6baf` | **YES** ← first bad | no |
| .116 | `65785529` | YES | no |
| .117 | `e0464f39` | YES | no |
| .118 | `858edfd8` | YES | YES |
| .119 (installed on rig) | `d6b4bd49` | YES | YES |
| .121 | `9065600f` | YES | YES |

**Last known good = v114. First bad = v115.** Introducing commit `fbfa133a` (2026-11-22, *"native camera claim via stage2_camera_claim gate"*).

This lines up with two independent records:
- Issue **#388** is titled *"[v115] K-3 III direct-PC sweep"*. Its ledger, read directly from the issue rather than inferred from sub-issue titles:

  | # | defect | severity |
  |---|---|---|
  | F1 | MF drive all controls fail (`0x9017` → `0xa00c`) | High — **explicitly marked "regression vs #320"** |
  | F2 | MF speed not gradable (no magnitude arg) | High |
  | F3 | focus peaking silent no-op | High (BenroConnect false-positive) |
  | F4 | liveview zoom all writes fail | Med |
  | F5 | pclvmode write silent no-op | Med |
  | F6 | imageformat/imagequality writable but `-102` | High (JPG+RAW unusable) |
  | F7 | 5 empty MENU arrays (`5010`, `d024-26`, `d02c`) | Med |
  | F8 | NR / pixel-shift / bulb widgets absent entirely | Low / feature |
  | F9 | direct-PC capture/preview `-6` (no `0x4006`) | **Not a bug** — body limit, see #316/#317 |
  | F10 | harness has zero coverage of F1–F6 | Process |

  **F1 is the only item the tracker itself labels a regression**, and it names #320 as the prior working reference. That is the highest-priority re-qualification target for this bisect.

## Finding 5 — F1's driver path is untouched, which points at the gate rather than the driver

#320 is **OPEN** and records MF focus-speed changes *working* on both K-1 II and K-3 III at **v104** (`[v104] K-1 II/K-3 III: Focus speed changes work but only f:0-f:4 observed, higher values missing`). v104 predates the gate entirely — confirmed above, `.110` has `gate=no`. So F1's regression window is **v104 (working) → v115 (broken)**, and the gate is inside it.

Checking the driver side of that window directly: the Pentax MF drive code changed between `43dccb81` and `089ae66c`, but **only on the old-focus path**:

```
camlibs/ptp2/config.c:7   lines mentioning 0x9016 / old-focus / pentax_old_focus_drive_amount
camlibs/ptp2/library.c:0
camlibs/ptp2/pentax-utils.c:3
```

The change adds a magnitude argument to the **old-focus family (K-1/K-1 II, opcode `0x9016`)** — `pentax_old_focus_drive_amount()` replacing a hard-coded `amount=5`. That is the F2 fix for the K-1 II.

**`0x9017` — the opcode #388/F1 reports failing on the K-3 III — appears zero times in the whole `config.c` diff.** The K-3 III's new-focus drive path was not modified between v94 and current.

So for F1 specifically there is no driver-side change to blame. Combined with Finding 3, the remaining candidate is the gate refusing the operation before it reaches the wire — which is consistent with #388 reporting `0x9017 -> 0xa00c` at v115, the first release carrying the gate.

**A caution about how this was found.** My first two attempts to grep this out of the diff returned empty and I nearly recorded "MF drive path untouched" as a conclusion drawn from them. Both were false negatives: the comment is capitalised `Old-focus family`, so a case-sensitive pattern missed it, and I had also guessed symbol names (`FocusDisplacement`, `ptp_pentax_focus_displacement`) that do not exist in this tree. The conclusion only holds because I sanity-checked by counting changed lines per file and writing the diff to disk — `0x9017` genuinely appears zero times, verified against a 1458-line diff that does contain `0x9016` changes. An empty grep is not evidence of absence until you have shown the pattern can match anything at all.
- The follow-up fix `43147f1` is titled *"stop the camera gate wedging; **parameters/liveview/bulb dead since .115**"*.

So the version boundary in the operator's memory (v92–v94 good) and the version boundary in the issue tracker (v115 bad) are consistent with each other: nothing K-3 III-specific changed in the driver during v92→v94, and a new gate that refuses camera operations appeared at v115.

## Finding 4 — a hypothesis I tested and it failed

I expected to find a concrete control regression in `pentax_shutter_write_permitted`: v92/v94 admitted any Bulb request via an OR on `CAN_CHANGE_TV | BULB_TIMER`, current requires exact membership of the advertised enumeration, and the fallback list is `{1,2,3,4,5,6,8,10,13,15,20,25,30}` — which excludes 300 and 600, the values documented as hardware-proven writable on the K-3 III. That looked like a clean "v92 accepted, current refuses" pair.

**It is not a regression.** `tests/test-pentax-utils.c:291` asserts exactly that behaviour as intended:

```c
CHECK (!pentax_shutter_write_permitted (bulb,
                pentax_whole_second_shutter_value (300), NULL, 0));
```

with the rationale recorded beside it: 300 and 600 are admitted when the body *advertises* them (`k3iii` list, asserted permitted at lines 268–271); the 13-entry list is only the fallback for an empty enumeration, where refusing is deliberate. The narrowing is a fix for doomed writes burning ten verification cycles, not a lost capability. I am recording the refutation rather than the hypothesis, because the hypothesis was plausible and would have sent a bisect in the wrong direction.

## Finding 6 — CORRECTION: my gate attribution for F1–F7 was invalid

**What I got wrong.** Above I wrote that #388's F1–F7 "lines up with" the gate appearing in v115, implying the gate caused them. It cannot have. #388's own first line says the sweep was a **direct-PC** sweep (`body fw 2.20, MTP mode, exact pin 0f2f34e00040`), and its item 8 says these must be *"re-qualified on the Polaris lane (wire codes 264/291/292) once v115 is installed, since direct-PC MTP lacks capture"*. A direct-PC sweep runs stock host-side libgphoto2 — **the Stage-2 gate was not in the process at all**. The gate is a patcher-side `LD_PRELOAD` shim on the rig. So F1–F7 cannot be symptoms of it, and "first bad = v115 because the gate shipped in v115" explains none of them.

The version-boundary facts in Finding 3 still stand on their own — the gate genuinely first shipped in v115, and `43147f1` genuinely says "parameters/liveview/bulb dead since .115". But that attribution applies to the **Polaris lane** reports (the K-1 II field report quoted in `43147f1`, which shows `model:pentax k-1 mark ii;state:1;storage:2` and 71 refusals), not to #388's direct-PC findings. I conflated the two lanes.

**What is still true about F1.** The driver-side check survives, re-run against both ranges with a file-based grep after two earlier false negatives:

| range | diff lines | `0x9017` hits | focus-drive symbol hits |
|---|---|---|---|
| v94 → v115 (`0f2f34e0`) | 1610 | **0** | 6 |
| v94 → current (`089ae66c`) | 1707 | **0** | 6 |

The K-3 III's new-focus opcode `0x9017` is untouched across the whole window; the 6 focus-drive changes are all on the old-focus `0x9016` path (the K-1 II F2 fix). So F1 has no driver-side change to blame either.

**Consequence: F1 currently has no identified cause in either lane.** The tracker labels it "regression vs #320", #320 records it working at v104, and neither the driver nor (for a direct-PC sweep) the gate explains the change. The `0x9017 -> 0xa00c` transition needs its own reproducer before any cause is claimed. Do not carry my v115-gate attribution forward.

## Finding 7 — the K-3 III "regression" premise was already closed by prior evidence

`docs/evidence/rig-identity-and-k3iii-port-20261127/FINDINGS.md` §2 settles this, and I had not read it before writing Findings 3 and 6. Across every evidence file ever collected, both bodies are always on **Bus 001 behind the hub**:

```text
41 Bus 001 Device 003: ID 25fb:0183   <- K-1 II
35 Bus 001 Device 003: ID 25fb:0189   <- K-3 III
```

and Bus 002 — the USB-C SuperSpeed port — has **never** enumerated anything but its own root hub:

```text
127 Bus 002 Device 001: ID 1d6b:0003   <- xHCI virtual device, nothing else
```

That matches what I measured tonight on v121: `1d6b:0003` reports `MxCh=0`, and hub `1a40:0101` reports `MxCh=4` with zero children. **The known-good route is the hub, port `1-1.2`.**

Wording correction: "it will never enumerate on any firmware version" is stronger than the data.
What the evidence supports is that **Bus 002 has never enumerated a camera in any session ever
recorded** (127 observations of `1d6b:0003`, nothing else) and that the K-3 III did not enumerate
there during this test. That is a topology observation about a port, not a statement that the body
cannot connect — it has enumerated on Polaris behind `1-1.2` and delivered preview and captures
(`docs/evidence/o-v9p-capture-isolation-2026-09-16/SUMMARY.md`). The actionable conclusion is
unchanged: **test through the hub at `1-1.2`, not direct USB-C**, and do not roll firmware back to
re-test the wrong port.

My autosuspend test tonight neither confirms nor refutes this. Forcing the hub active with nothing plugged into it correctly produces no children; it only rules out power management as a contributing factor.

## What this does and does not establish

**Established by evidence:**
- No K-3 III driver change occurred between v92 and v94.
- Driver-side recognition and readiness logic is unchanged from v94 to current.
- The K-3 III new-focus MF drive path (`0x9017`) is unchanged from v94 to current; only the K-1 II old-focus path (`0x9016`) was modified.
- A camera admission gate that did not exist at v92/v94 shipped in v115; v114 is the last release without it.
- The project's own fix commit attributes "parameters/liveview/bulb dead since .115" to that gate, and #388 documents K-3 III control deaths from a v115 sweep.

**Not established — and this is the important gap:**
- Whether #388's F1–F7 are caused by anything at all. They were measured on a **direct-PC** sweep where the Stage-2 gate was not loaded, so the wedge cannot explain them and my earlier attribution is withdrawn (Finding 6). Every item still needs re-qualification on the Polaris lane on a build with the wedge fix before any of them can be called a regression. F9 is already recorded as not a bug, and F8 is a missing feature rather than a lost one — neither belongs in a regression bisect at all.
- Whether the gate is *net negative* for the K-3 III. It was added to stop a permanent wedge; v114 had no gate and, per `43147f1`, could wedge permanently. "v92–v94 felt strongest" is consistent with "the gate's refusals are visible as failures, whereas the pre-gate wedge was invisible until it was total."

## Decisive next experiment

Re-run the #388 sweep on **v121** (which has both the gate and the wedge fix) against a K-3 III, starting with **F1** because the tracker already labels it a regression against #320, then F2–F7. Compare per-item against the v115 results:

- Item still fails on v121 → genuine regression; bisect that item between `43dccb81` (v94 driver) and `089ae66c`, and between v114 and v115 patcher commits.
- Item passes on v121 → it was the wedge, already fixed; close with a permanent test per #361's requirement.

The rig is reachable now (`root@192.168.0.1`, `FwVer:6.0.0.54.119`, gate and wedge fix both present) but currently reports no camera attached, so this needs a K-3 III physically connected. Per the operator's standing instruction, a flat camera battery is not a reason to hold off.

## Related records

- **#361** — REGRESSION GATE: requires last-good/first-bad and a permanent test for every verified fix. This document supplies last-good/first-bad for the gate; no test is added here because no fix is attempted.
- **#388 / #381–#387** — the v115 K-3 III sweep items to re-qualify on v121. #381 is F1 (MF drive), the item marked "regression vs #320"; #320 is therefore the prior working reference for that capability and should be read before any fix is attempted.
- `43147f1` — wedge fix; its own message states recognition was never at fault (`model:pentax k-1 mark ii;state:1;storage:2`, 71 refusals all `generation=1`).
