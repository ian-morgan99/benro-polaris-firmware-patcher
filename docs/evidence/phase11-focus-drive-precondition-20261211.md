# Phase 1.1 finding: why electronic focus drive returns 0xa00c (2026-12-11)

## Symptom

Electronic focus drive (`0x9016` on the K-1 II) returns `0xa00c` (`FocusControlFailed`) in
every cold session tried today: RANGE widget at +1/+3/+7/−7, toggle actions via the
historical `pentax-safe-focus near-lv` harness, with AF On, with `pentaxpclvkeep=1`, and
with a preview frame taken in the same session. The same harness succeeded on 2026-09-11
(`0x2001`, both directions). Conditions read healthy throughout (`af-mode=2`, idle, Manual).

## Root cause candidate: reconciliation reads the wrong property, before vendor enable

Two defects compound in `pentax_reconcile_reused_session` (`library.c:11801`), called from
`camera_init` at `library.c:12390` — **before** `ptp_pentax_set_vendor_mode` at `:12407`:

1. **Ordering.** Reconciliation runs before vendor enable (`0x9001`). On a cold body the
   vendor properties are not yet exposed, so both reads fail:
   * `0xd035` → `0x200a` (Device Prop Not Supported)
   * `0x900f` (GetAllConditions) → `0x2017` (Unknown Vendor Code)

   The intent (comment at `:12386`) is to observe leftover state from a previous process
   before enabling vendor mode. But on a body where vendor mode was *not* left enabled —
   the normal cold case — the observation is impossible, so every cold session logs
   `reconciliation: could not read d035; GetAllConditions unreadable; marking session
   recovery-required`.

2. **Wrong property for this model family.** `0xd035` is defined in our driver as
   `PTP_DPC_PENTAX_UsbLiveViewMode`, but:
   * In IT2 2.6.2.5, `53269` (`0xd035`) is **Exposure Bracketing Step**
     (`MtpDevPropCode.ExposureBrackettingStep`, `MtpDevice.cs:2390` reads its *descriptor*
     to build the bracket-step list; `:1683` *sets* it). IT2 never reads its value.
   * IT2's PC-LV mode property is **`53301` = `0xd02d`** (`MtpDevice.cs:1014/1036`:
     `MtpSetDevicePropValue(53301, {1})` to start, `{0}` to stop), gated on
     `_camVendorMode` and only used for PC-LV-capable bodies.
   * Our own `_get_Pentax_UsbLiveViewMode` comment (`config.c:10514`) already records that
     the K-1 family does not support PC-LV via this property and answers with an empty
     data phase — and the capabilities table agrees: K-1 II has
     `supports_pc_live_view = 0` (unset) and `uses_it2_direct_live_view_start = 1`, while
     only the K-3 III family sets `supports_pc_live_view = 1`.
   * Empirically on the K-1 II, `pentaxpropd035` reports a null-placeholder descriptor
     (`getset=0; verdict=null-placeholder; not-a-scalar`) with **no value bytes**, even
     after vendor enable. So the reconcile read can never succeed on this body via
     `GetDevicePropValue`, regardless of ordering.

Net effect: on every cold K-1 II session, reconciliation treats an unreadable `d035` as
*positive evidence of another owner* (`positive_evidence = 1`, `library.c:11836`) and arms
`recovery_required`. That barrier does not itself block the focus drive (neither MF path
checks it), but it means the session starts in a recovery-required state — and the drive
then fails at the body with `0xa00c`.

**Causality is not yet proven.** `0xa00c` is returned by the body, and the missing link —
whether the recovery-required state, the unreadable conditions at init, or something else
about a cold session is what the body is refusing — needs a discriminating test: reconcile
*after* vendor enable (or skip the d035 read for models without PC-LV support) and see
whether the drive is then accepted. That is a driver change with a hardware gate, so it
belongs in `ian-morgan99/libgphoto2` as its own issue, not as a patcher workaround.

## What IT2 does instead

* Never reads `0xd035` value; reads its descriptor for the bracket-step list.
* PC-LV mode via `0xd02d`, only after `_camVendorMode`, only on PC-LV-capable bodies.
* K-1 family uses the direct-start preview path (`uses_it2_direct_live_view_start`), which
  is what our preview path already does successfully.

## Proposed driver fix (for the libgphoto2 issue, not taken here)

1. In `pentax_reconcile_reused_session`, only read the LV-mode property when
   `pentax_model_supports_pc_live_view(model_no)` — and use `0xd02d` there, matching IT2.
2. For models without PC-LV support, treat LV state as not-applicable rather than as
   positive evidence of another owner.
3. Consider moving the vendor-property reads to after vendor enable, while keeping the
   pre-enable observation for the leftover-state case it was written for — but note (2)
   makes the d035 read moot on the K-1 II either way; `GetAllConditions` still needs the
   ordering question answered.
4. Gate: cold-session electronic focus drive returns `0x2001` on a K-1 II, plus the
   existing reconciliation tests still pass (the barrier must still arm on genuinely
   unsafe observed state).

## Terminology

**Electronic focus drive** = motor-driven focus commands (`0x9016`/`0x9017`) with the body
in an AF mode. **True manual focus** = hand-turning the ring with the body AF/MF switch in
MF. Benro Connect's "MF" buttons are the former. See
`benro-connect-focus-buttons-20261211.md`.
