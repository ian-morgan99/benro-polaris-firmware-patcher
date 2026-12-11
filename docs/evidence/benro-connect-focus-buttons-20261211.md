# Benro Connect's three focus buttons vs our wiring (2026-12-11)

## Terminology first (operator correction)

The app icons labelled **MF** are **not true manual focus**. True manual focus is physically
turning the focus ring with the body's AF/MF switch in MF. What the app buttons do is
**electronic focus drive**: the body must be in an **AF mode** (`conditions.af_mode > 0`,
offset 196) and the motor is driven by command. That is a variation of autofocus, not manual
focus. This file uses **electronic focus drive** for the motor commands and reserves
**manual focus** for hand-turning the ring.

This is not pedantry — it is the precondition. Our camlib refuses old-focus drive when
`af_mode == 0` precisely because the body must be in AF for `0x9016` to be accepted
(`config.c:12633`), and IT2's `CamAutoFocus` has the same `_AFMode != 0` gate.

## What Benro Connect's three buttons send

From `ParameterItemLayout$MyHandler.smali` (decompiled APK) and
`PolarisOrderCommunication.SP_SET_FOCUS`:

* Six buttons: `left_add_fast/middle/slow`, `right_add_fast/middle/slow`
  (message constants `msg_left_add_fast=1 … msg_right_add_slow=6`, repeat interval
  `sendInterval = 0x12c = 300 ms`).
* Each sends opcode **262** (`0x106`) subtype 1 with `mod:1;f:<n>;` where `mod` is always
  `"1"` and `f` is:

| button | `f:` | direction |
| --- | --- | --- |
| right_add_slow | 0 | far (stop) |
| right_add_middle | 1 | far |
| right_add_fast | 2 | far |
| left_add_slow | 4 | near |
| left_add_middle | 5 | near |
| left_add_fast | 6 | near |

So the three speeds are **not** 1/10/100. They are consecutive small integers, and the
encoding is asymmetric: far uses 0/1/2, near uses 4/5/6, with **3 unused**. That pattern
looks like a signed value offset by 3 (`f - 3` gives −3…+3, with 0 = stop), i.e. the
magnitude is `|f-3|` steps: slow=1, middle=2, fast=3. That reading is an inference from the
values, not something the smali states — but it fits exactly, including the otherwise odd
gap at 3.

pgphoto's `updateCameraManualFocus(int vFocus)` converts that integer with
`VectorSignedToFloat` and sets it as a RANGE widget value, then resets the widget to 0.
(The IPC dispatch that parses `f:` into `vFocus` is not in the gpManager decompilation we
have, so the exact signed mapping pgphoto applies is inferred from the values above plus
the historical Clog evidence below.)

## What our stack does with magnitude

Our camlib (`_put_Pentax_GenericManualFocusDrive`, `pentax-utils.c:868`):

* RANGE widget `manualfocusdrive`, −7..7 step 1.
* Old-focus (K-1 II): `amount = |value| × 5`, clamped to the widget span (5..35), direction
  from the sign. This matches IT2's `FocusFineTune`: `num2 = value * 5`, direction 0 for
  positive, 1 for negative (`MtpDevice.cs:1951`).
* New-focus (K-3 III): magnitude is **ignored** — displacement is computed from aperture
  (`-(openAvNum × 2.5/3.0) × value` in IT2; our fork uses a single minimum displacement and
  no retries, deliberately).

Historical Clog evidence that magnitude reaches the body and moves it:
`Pentax manual focus drive (old): value=-6 amount=30 … returned response 0x2001`
(`k1ii-overnight-20261126/Clog_000034.log`, repeated). So on the K-1 II, larger magnitude
does move the lens further — the scaling is real, not cosmetic.

## Are we wired correctly?

**Mostly, with two mismatches:**

1. **Different opcode.** Benro Connect uses `262 mod:1;f:<0..6>`. Our WebUI's jog buttons
   use **`311 mode:1;adj:<n>`** with `adj` ∈ {−4,−1,+1,+4} (`index.html` `.mf` buttons,
   `app.js wireFocusRack`). Both end up driving focus, but they are not the same command,
   and `311` measured **6989 ms** for `adj:0` vs **13 ms** for `adj:1` — i.e. `311` goes
   through the ~7 s AF path, while `262 mod:1` jogs measured 11–17 ms. So our jog is
   wired to the slow path.
2. **Different magnitude scale.** Benro Connect's fast/middle/slow are steps 3/2/1 (inferred
   `|f-3|`). Ours are `adj` 4/1 — only two speeds per direction, and `adj:4` maps to
   amount 20 vs Benro Connect fast ≈ step 3 → amount 15 (if pgphoto passes the signed
   value through). Close in effect, but not the same values, and we have no middle speed.

Also note IT2's own buttons: Far sends `FocusFineTune = 1`, Near sends `-1`, mouse wheel
±2 — and IT2's Far/Near naming is inverted relative to the sign convention our camlib
documents (positive = near). Worth double-checking direction on hardware before trusting
either label; protocol acceptance (`0x2001`) does not prove which way the lens moved, and
the hardware log explicitly records direction as NOT TESTED.

## The blocker found while measuring: `0xa00c` today

Driving `manualfocusdrive` directly on the K-1 II (PC) at +1/+3/+7 and −7, with AF On, with
`pentaxpclvkeep=1`, with a preview frame taken in the same session, and via the historical
`pentax-safe-focus` harness (`near-lv`) — **all returned `0xa00c` (`FocusControlFailed`)**.

That harness succeeded on 2026-09-11 (`0x2001`, both directions, followed by valid JPEGs).
Conditions now read healthy (`af-mode=2`, idle, Manual, ISO 100), so the AF-mode precondition
passes. The remaining difference in my sessions: every fresh session logs
`reconciliation: could not read d035; GetAllConditions unreadable; marking session
recovery-required`, whereas the successful run began with
`Pentax session already open from a previous connection`. So the drive may require a
reconciled/reused session rather than a cold one — unproven, and the next thing to test.

Autofocus was restored to Off (its original state) after the experiment.

## Answer in one paragraph

Benro Connect's three buttons are electronic focus drive speeds, not manual focus: they
send `262 mod:1;f:0/1/2` (far slow/mid/fast) and `f:4/5/6` (near slow/mid/fast) — steps of
1, 2, 3 in magnitude (inferred `|f−3|`), **not** a 1/10/100 factor. Our WebUI instead sends
`311 adj:±1/±4`, which lands on a ~7 s path rather than the ~15 ms `262` jog path, and
offers only two speeds. Our camlib's magnitude scaling (`amount = |value| × 5` on the
K-1 II) is correct and IT2-faithful, and historical logs prove larger values move the lens
further. But electronic focus drive currently returns `0xa00c` in a cold session on this
body, so neither wiring can be called verified until the session-reconciliation precondition
is understood.
