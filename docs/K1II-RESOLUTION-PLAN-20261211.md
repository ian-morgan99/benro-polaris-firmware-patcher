# K-1 II resolution plan + next firmware (2026-12-11)

Recommendation and sequenced to-do list for closing the open K-1 II items and issuing an
updated firmware. Written from this session's evidence; each item names its layer, its gate,
and what "done" means. Nothing here is started until its prerequisites are met.

## Recommendation in one paragraph

Do the work in this order: **(1)** fix the electronic-focus-drive wiring and the `0xa00c`
session precondition while the K-1 II is on the PC bench, **(2)** take the write-tail
optimisation as a separate gated driver change, **(3)** fix `#410` restart readiness with a
supervised wedge test, **(4)** then cut **astro-v130** containing the reader default-on, the
AF sweep client fix, the focus-jog rewiring and the record-button honesty fix, and qualify it
on the K-1 II on the head. The K-3 III stays out of this release's qualification claim until
its hub L0 enumeration (#70) is resolved — it must not block a K-1 II release, and must not be
silently claimed by one.

## Why this order

* The focus items are the only ones where our wiring is demonstrably wrong (slow `311` path,
  two speeds instead of three) **and** the drive currently fails (`0xa00c`). Both need the
  body on a bench, which is where it is now.
* The write-tail optimisation is independent, driver-owned, and measurable on the PC. It
  should not be bundled with behaviour changes, because if it regresses we need to know which
  change did it.
* `#410` needs a deliberate wedge — operator-supervised by definition.
* The firmware cut comes last so it contains only verified changes. Everything already
  committed since v129 (reader default-on, AF sweep via `polaris-mount`, record button
  disabled, fallback-starvation fix) is currently **unreleased** — the head still runs v129.

## Phase 0 — bench state (now)

- [ ] K-1 II on PC, battery 100%, card has space. **Done.**
- [ ] Record exact driver SHA in use for PC tests (`out/v129-host-driver-prefix`) and confirm
      `ldd` loads it. **Done this session.**
- [ ] Restore any settings changed during experiments (autofocus restored to Off). **Done.**

## Phase 1 — electronic focus drive (K-1 II on PC)

Terminology: **electronic focus drive** = motor commands with the body in an AF mode.
**True manual focus** = hand-turning the ring with the body switch in MF. The app's
"MF" buttons are the former.

- [x] **1.1 Understand the `0xa00c` precondition.** Cold sessions log
      `reconciliation: could not read d035; GetAllConditions unreadable; recovery-required`
      and the drive fails; the 2026-09-11 success began from an already-open session.
      Test: drive twice in one session (first drive reconciles, second should succeed), and
      drive after a preview in the same session via the harness. Gate: `0x2001` returned.
      Owner: libgphoto2 investigation, patcher records evidence.
      **Finding (2026-12-11):** two compounding defects — reconciliation runs *before* vendor
      enable (`library.c:12390` vs `:12407`), so both vendor reads fail on a cold body
      (`0x200a`/`0x2017`); and `0xd035` is the wrong property for this family (IT2: exposure
      bracketing step; PC-LV mode is `0xd02d`, K-1 II has `supports_pc_live_view=0`, and d035
      is a null-placeholder with no value on this body). Causality for the `0xa00c` is not yet
      proven (neither MF path checks `recovery_required`). Filed as **libgphoto2 #171**.
      Evidence: `docs/evidence/phase11-focus-drive-precondition-20261211.md`.
- [ ] **1.2 Measure movement vs magnitude.** With the precondition satisfied, drive
      `manualfocusdrive` at 1/2/3/7 near and far; confirm amount scaling (5/10/15/35) and
      **observe direction physically** (protocol acceptance does not prove direction; IT2's
      Far/Near sign convention is inverted vs ours). Gate: operator-confirmed direction +
      monotonic movement. Owner: bench test.
- [ ] **1.3 Rewire the WebUI jog to `262`.** Replace `311 adj:±1/±4` with
      `262 mod:1;f:<0..6>` matching Benro Connect (far 0/1/2, near 4/5/6), three speeds.
      Keep `311` for the AF sweep (it is the sweep's relative-adjust path). Gate: new test
      asserting the emitted frames; negative control (reverting to `311`) must fail.
      Owner: patcher (`container/astro/webui/`).
- [ ] **1.4 Fix the labels.** WebUI copy must say "electronic focus drive" (or "focus
      drive"), not imply true manual focus. Gate: grep-based test or review checklist item.
      Owner: patcher.
- [ ] **1.5 Close #320** ("focus speed changes work but only f:0-f:4 observed") with the
      1.1–1.3 evidence, or update it with what is now known.

## Phase 2 — write-tail optimisation (driver, separate change)

- [ ] **2.1 File the driver issue** in `ian-morgan99/libgphoto2` with the measured breakdown:
      SET ~0 ms, set→verify 206–325 ms, verify→close 659–708 ms (3 runs, `--debug`).
- [ ] **2.2 Instrument the verify→close wait.** Identify what it waits for and whether it is
      load-bearing. Gate: a test that writes a value, reads it back after the shortened wait,
      and proves it landed — on hardware.
- [ ] **2.3 Reduce only what is proven safe.** Expected saving: most of ~680 ms/write.
      Do not touch the set→verify gap until its purpose is understood.
- [ ] **2.4 Re-pin and re-verify.** New driver SHA → host prefix rebuild → direct-PC
      round-trips → patcher gate run. Only then does it enter a firmware candidate.

## Phase 3 — restart readiness (#410, patcher)

- [ ] **3.1 Supervised wedge reproduction.** With the operator present: stop pgphoto, run a
      direct-CLI session, restart via `restart_gphoto`, confirm `286 state:-2` while the
      helper reports success. This is the reproduction the fix must gate against.
- [ ] **3.2 Add a bounded `286 state:1` readiness check** to `restart_gphoto.sh`, failing
      closed with a named cause. Gate: extend `container/test_restart_gphoto_readiness.sh`
      with a wedged-camera case; negative control required.
- [ ] **3.3 Confirm recovery path** (Polaris reboot clears it — already evidenced) and record
      it in the helper's output so an operator is not left guessing.

## Phase 4 — cut astro-v130

Contents (all already committed except Phases 1–3):

* persistent live-view reader, default-on (hardware-qualified on K-1 II)
* reader fallback-starvation fix
* AF sweep via `polaris-mount fetch` (POST + status), giveup fix
* record button disabled / opcode 263 marked unsupported
* focus jog rewired to `262` (Phase 1.3)
* restart readiness check (Phase 3.2)
* write-tail optimisation **only if** Phase 2 completes and re-pins cleanly

Steps, per `polaris-release-orchestrator`:

- [ ] **4.1** `scripts/build-doctor.sh` — prove prerequisites actually work.
- [ ] **4.2** `scripts/build-astro.sh --version 130 --summary <file>` → **BUILT**.
- [ ] **4.3** `./tests/run_prerelease_gate.sh --build out/astro-v130.../FwPkt` → green, skips
      recorded. **ARCHIVES_VERIFIED** via the artifact auditor (local + remote readback).
- [ ] **4.4** Docs: install/changelog/compatibility/recovery against the exact build records.
      **DOCS_GENERATED**.
- [ ] **4.5** Publish to PrivateResearch, verify remote bytes. **PRIVATE_PUBLISHED** →
      **REMOTE_VERIFIED**.
- [ ] **4.6** Install via `scripts/release/release-fwpkt.sh` (the only sanctioned path):
      verify restore packet for v129 exists first, stage, MD5-verify on device, reboot,
      prove boot by uptime reset. **DEVICE_INSTALLED**.
- [ ] **4.7** Hardware qualification on the K-1 II on the head:
      `run_prerelease_gate.sh --canary --two-shot`, plus the session checklist below.
      **HARDWARE_QUALIFIED** (K-1 II only — say so).

## Phase 5 — K-1 II qualification checklist (on head, v130)

- [ ] Enumeration + `286 state:1`, `282` stable across 6 reads
- [ ] EV/ISO/shutter/WB/aperture round-trips with restoration
- [ ] Electronic focus drive: `262` at f=1/2/6 both directions, direction observed
- [ ] AF sweep end-to-end (handshake:1, scores, settles) + giveup with preview off
- [ ] Capture soak ×6 with `773` events; bulb ×1
- [ ] Liveview: reader churn 0 opens/60 polls; cadence recorded
- [ ] Preview on/off cycling ×3, session intact
- [ ] `#410` check: `restart_gphoto` into a healthy session reports camera-ready

## Explicitly out of scope for v130

| item | why |
| --- | --- |
| K-3 III qualification | blocked at hub L0 enumeration (#70); must not block or be claimed by this release |
| Video (`263`) | no implementation in any layer; needs a driver feature with IT2 trace |
| Write-tail optimisation | only if Phase 2 finishes cleanly; otherwise v131 |
| Long soak (100+ captures) | bench time; 6/6 is a smoke test |
| Harness scenarios for 282/267/260 | recorded physical behaviour now exists; authoring is follow-up work in the harness repo |

## Issue disposition on completion

* Close with evidence: #408, #409, #411 (already commented; close when v130 is qualified),
  #407 (fix verified; close on v130), #320 (Phase 1.5), #410 (Phase 3).
* Update with re-measure: #374 (cadence is body-bound; reader churn is the patcher part).
* Leave open, correctly scoped: #70 (K-3 III hub L0), #351 (WBS), #253, #363, #390.
