# Electronic focus drive: operator-observed result (2026-12-11)

Operator watching the K-1 II lens (distance scale reading **~2.5 feet** at start) while
electronic focus drive was commanded directly on the PC. Terminology: **electronic focus
drive** = motor commands with the body in an AF mode. **True manual focus** = hand-turning
the ring with the body switch in MF.

## Observations

| step | command | result | lens movement (operator) |
| --- | --- | --- | --- |
| 1 | `manualfocusdrive=1` (near, amount 5), LV keep + preview in-session | `0xa00c` | **none** — still ~2.5 ft |
| 2 | `manualfocusdrive=-7` (far, amount 35), same style | `0xa00c` | **none** |
| 3 | `manualfocusdrivenear=1` (toggle, amount 5), LV + preview before and after | `0xa00c`; session then hung until timeout | **none** |
| 4 | `autofocusdrive=1` (control) | `0xa004` | — |

Conditions before/after: `af-mode=2`, idle, Manual, ISO 100 — the AF-mode precondition our
camlib checks passes. Preview itself works in-session (`start-PC-LV 0x2001`, frames
received), so live view is not the missing piece in this sequence.

## What this establishes

* **No movement on `0xa00c`** — operator-confirmed, not inferred from the error code.
  Direction and magnitude scaling therefore remain **NOT TESTED** on this body in a cold
  session. (Historical Clog from 2026-11-26 shows `value=-6 amount=30 → 0x2001` through
  pgphoto's resident session, so the drive *can* be accepted — in a warm/reused session.)
* The AF-drive control also failed (`0xa004`, undocumented in our Pentax docs), which
  suggests the cold-session state affects focus operations generally, not only `0x9016`.
  Conditions returned to clean idle afterwards (`state=0`), so the body was not left wedged.
* Step 3's session hung after the failed drive and had to be terminated by timeout. That
  is a second, separate concern: a failed electronic drive should not leave the session
  unresponsive. Not yet characterised — it may be the preview stream holding the session.

## Relation to libgphoto2 #171

Consistent with the reconciliation finding there: cold sessions log
`could not read d035; GetAllConditions unreadable; recovery-required` because reconciliation
runs before vendor enable and reads `0xd035` (wrong property for this family; IT2 uses it
for exposure bracketing step, PC-LV mode is `0xd02d`). Whether that barrier is what the
body is refusing is still unproven — neither MF path checks `recovery_required` in our
code, so the refusal is the body's. The discriminating test remains: fix the reconcile
ordering/property in the driver, then re-run this exact sequence and watch the scale.

## Direction

Still **NOT TESTED**. IT2's Far button sends `FocusFineTune = 1` and Near sends `-1`
(`MainWindow.cs:6588/6596`), while our camlib documents positive = near. One of those
conventions is inverted relative to the other; only an observed drive in a working session
can settle it. Do not trust either label until then.
