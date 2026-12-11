# Electronic focus drive: IT2 opcode audit (2026-12-11)

Correction to `benro-connect-focus-buttons-20261211.md` and
`electronic-focus-drive-observation-20261211.md`, which treated direction as an open
question. It is not. The K-3 III new-focus path was coded, tested and working; the
direction mapping was hardware-verified on 2026-09-14. This file audits our opcode
selection against IT2 2.6.2.5 (the normative source) and records the one deliberate
divergence.

Terminology: **electronic focus drive** = motor commands (`0x9016`/`0x9017`) with the body
in an AF mode. **True manual focus** = hand-turning the ring with the body switch in MF.

## Audit: ours vs IT2

| aspect | IT2 2.6.2.5 | ours | verdict |
| --- | --- | --- | --- |
| Old-focus opcode | `36886` = `0x9016`, params `{amount, direction}` (`MtpDevice.cs:5307`) | `PTP_OC_PENTAX_FocusControl 0x9016` (`ptp.h:290`) | **match** |
| New-focus opcode | `36887` = `0x9017`, params `{displacement}` (`:5312`) | `PTP_OC_PENTAX_FocusControlNew 0x9017` (`ptp.h:291`) | **match** |
| Model gate | `_isNewFocusFineControl`: K-3 III / K-3 III Mono = true; K-3, K-1 II, K-1 = false (`:530,554,577…`) | `focus_family == NEW` from capabilities table; K-1 II = OLD, K-3 III = NEW | **match** |
| Old amount | `value * 5` (`:1951`) | `pentax_old_focus_drive_amount`: `|value| × 5`, clamped 5..35 (`pentax-utils.c:868`) | **match** (plus clamp) |
| Old direction | `value > 0` → protocol 0; else protocol 1 (`:1954-1961`) | `direction > 0 ? 0 : 1` (`pentax-utils.c:842`) | **match** |
| New displacement | `(int)(-(openAvNum × 2.5/3.0) × value)` (`:1963`) | `magnitude = openAvNum×5/6`; near → −mag, far → +mag (`pentax-utils.c`) | **match** |
| New-focus magnitude | scales with `value` | **ignored** — single minimum displacement | **deliberate divergence** (see below) |
| `0xa00c` handling (new) | retry ×√2, up to 10 (`:1965-1974`) | `retries=0`, no escalation | **deliberate divergence** (see below) |

Direction was re-verified on real hardware 2026-09-14 in both families (comments at
`pentax-utils.c:847` and in `pentax_minimum_focus_displacement`): the original mapping had
Near/Far swapped and was corrected. So direction is **settled**, not NOT TESTED. What
remains NOT TESTED is only whether a *cold* K-1 II session accepts the drive at all
(`0xa00c` today) — a session-state precondition question, not a direction question.

The earlier "IT2 Far/Near is inverted vs ours" observation was a labelling artefact: IT2's
*button handlers* assign `FocusFineTune = 1` to the Far button and `-1` to Near
(`MainWindow.cs:6588/6596`), but the wire mapping above is what both implementations
share, and ours was verified against hardware. Button labels are not wire semantics.

## The two deliberate divergences (both documented in-tree)

1. **New-focus magnitude ignored.** IT2 scales displacement by the UI value; we send one
   minimum displacement. Rationale recorded in
   `docs/pentax/IMAGE_TRANSMITTER_ERROR_RECOVERY.md`: no approved hardware-bounded policy
   for larger displacements yet.
2. **No `0xa00c` retry escalation.** IT2 multiplies by √2 up to 10 times on `0xa00c`
   (`40972`). We do zero retries. Rationale: `0xa00c` from an off-live-view session
   identifies a missing precondition, and escalating displacement against a body that is
   refusing for state reasons is not safe. Recorded in `REAL_HARDWARE_TEST_LOG.md`
   (2026-09-11 entries) and `IMAGE_TRANSMITTER_ERROR_RECOVERY.md:19`.

Neither divergence needs revisiting for the K-1 II work. If new-focus magnitude grading is
ever wanted, it is a separate, hardware-bounded driver change — the same shape as the
write-tail optimisation.

## What actually remains open

* Cold-session acceptance on the K-1 II (`0xa00c`) — libgphoto2 #171 (reconcile ordering /
  `0xd035` property). This is a precondition defect, not an opcode-selection defect.
* WebUI jog wiring: ours sends `311 adj:±1/±4` (slow path, two speeds); Benro Connect
  sends `262 mod:1;f:0..6` (steps 1/2/3). Rewiring to `262` is patcher work (Phase 1.3)
  and does not depend on the direction question, which is settled.
* Session hang after a failed drive (observed 2026-12-11 step 3) — uncharacterised.
