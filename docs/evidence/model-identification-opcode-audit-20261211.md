# Model identification → opcode selection audit (2026-12-11)

Question: does the firmware/gphoto code identify the camera model and use the right
focus opcodes accordingly — `0x9016` for the K-1 II (old-focus) and `0x9017` for the
K-3 III (new-focus)?

**Answer: yes, and it fails closed.** The chain is:

```
USB VID:PID + DeviceInfo.Model string
  → pentax_lookup_model()          (pentax-utils.c)
  → model_no + vendor_ext_version  (78400 / 78420 / 78550 …)
  → pentax_model_capabilities()    → focus_family OLD/NEW
  → pentax_model_uses_new_focus()
  → _put_Pentax_ModelAwareFocusDrive / _put_Pentax_GenericManualFocusDrive
  → 0x9016 (old) or 0x9017 (new)
```

## Identification requires both keys

`pentax_lookup_model(usb_vendor, usb_product, device_model, …)` (`pentax-utils.c:888`)
matches on **product ID and exact model string together**:

| body | PID | model string | model_no | ext ver |
| --- | --- | --- | --- | --- |
| K-1 Mark II | `0x0183` (PTP) or `0x0182` (MSC) | `PENTAX K-1 Mark II` | **78400** | 1 |
| K-3 Mark III | `0x0189` | `PENTAX K-3 Mark III` | **78420** | 1 |
| K-3 III Mono | `0x018f` | `PENTAX K-3 Mark III Monochrome…` | **78550** | 1 |

Model numbers match IT2 2.6.2.5 exactly (`MtpDevice.cs:526/550/604`). The K-1 II accepts
either PID because its firmware declares both (PTP `0183`, mass-storage `0182`); the
comment records that `0182` previously matched nothing and the host fell back to hardcoded
K-3 III abilities (issue #179) — i.e. the failure mode was a *wrong-family* fallback, and
accepting both PIDs with the model string as the discriminator is the fix.

Called from `pentax_identify_supported_model` (`library.c:3186`) with
`params->deviceinfo.Model` from the body's own DeviceInfo, during `camera_init`.

## Dispatch is fail-closed

Both focus entry points check `supported_model` first and return
`GP_ERROR_NOT_SUPPORTED` if identification failed — they never guess a family:

```c
if (!params->pentax.supported_model || !params->pentax.vendor_mode_enabled)
        return GP_ERROR_NOT_SUPPORTED;
...
if (pentax_model_uses_new_focus (params->pentax.model_no))
        return _put_Pentax_MinimumFocusDrive(...);   /* 0x9017 */
return _put_Pentax_OldFocusDrive(...);               /* 0x9016 */
```

`pentax_model_uses_new_focus` reads `focus_family` from the capabilities table
(`pentax-utils.c:1001`): K-1 II = `PENTAX_FOCUS_FAMILY_OLD`, K-3 III/Mono =
`PENTAX_FOCUS_FAMILY_NEW`. An unknown `model_no` yields no capabilities row → false →
old path — but that branch is unreachable in practice because `supported_model` gates
first. (Worth noting: if that gate were ever bypassed, the default would be old-focus,
which is the safer of the two wrong answers — `0x9016` on a new body is rejected, whereas
`0x9017` with a displacement on an old body is the riskier error.)

## Empirical confirmation (both bodies)

* K-1 II, this session: `Pentax model-aware focus dispatch: model=78400, family=old`
  → `0x9016` (amount 5/15/35 by magnitude). Correct branch; the drive was refused by the
  body (`0xa00c`), not misrouted.
* K-3 III, 2026-09-11 dual-camera run: `model=78420, family=new` → `0x9017`, near and far
  accepted (`0x2001`). Same run: K-1 II `78400/old` → `0x9016` accepted in a live-view
  session. Both bodies attached simultaneously, each taking its own branch.

## pgphoto's side

pgphoto does not select the focus opcode itself. `updateCameraManualFocus` finds a widget
by name (`_find_widget_by_name`), sets its RANGE value, and calls
`gp_camera_set_config`/`gp_camera_set_single_config` (`gpManager.decompiled.c:5548`).
Model/family selection therefore happens entirely in our camlib, which is the right layer:
pgphoto's `checkCameraVerdor` gates vendor-level behaviour (Sony/Nikon/Fuji widget names),
not Pentax focus families.

## Residual risks worth a gate

1. **Model string exactness.** K-1 II and K-3 III use `strcmp` (exact), Mono/KP/K-70 use
   `strncmp` prefixes. A firmware update that changes the reported string (e.g. adds a
   suffix) would make identification fail → `supported_model=0` → focus (and most vendor
   controls) return NOT_SUPPORTED. Fail-closed, so safe, but silent. A startup log line
   naming the resolved model/family already exists via the dispatch status message.
2. **PID-only confusion.** The K-1 II's dual PID is handled, but any future body reusing a
   PID with a different model string would need the string check to save it — which is why
   both keys are required. Good as-is.
3. **The `0x0182` MSC case.** If a K-1 II is in mass-storage mode it has no PTP interface
   and never reaches lookup; the dual-PID acceptance is a safety net, not a fix. The fix
   remains the camera's USB mode setting, as the comment says.

## Bottom line

Model identification and per-family opcode selection are correct, IT2-faithful, fail-closed,
and empirically confirmed on both bodies. The open K-1 II focus problem is session-state
acceptance (`0xa00c` in cold sessions, libgphoto2 #171), not opcode routing.
