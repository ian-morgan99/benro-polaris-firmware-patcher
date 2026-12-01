# Capture delivery fails with CAMERA_BUSY (-110), reported to the app as -1005

Status: **open, reproducible, root cause narrowed but not closed**
Found: 2026-12-01 on rig `d13e86`, build `astro-v122-config-name-fix-refusal-log-20261130`
(`FwVer:6.0.0.54.122;date:2026.11.30;`), Pentax K-1 II, driver pin `276ef7437`, patcher `e572f7f6f`.
Evidence: `docs/evidence/k1ii-v122-full-round-plan-20261201/k1ii-v122-full-round-20261201-115753/`
(§14, §15; raw logs in PrivateResearch).

## What works now

After the operator freed space on the body's SD card, **the camera captures successfully
through this stack**. Same command before and after:

| step | before (card full) | after (space freed) |
|---|---|---|
| `boundary=preconditions-return` | `ptp=0x2001 size=576` | `ptp=0x2001 size=576` |
| `boundary=initiate-return` | **`ptp=0x200c` Store Full** | **`ptp=0x2001` accepted** |
| file produced | none | **`captureImageEvent:0 Path:K1II8859.JPG`** |
| RAW companion | none | **`extra-capture[0] folder=/ name=K1II8859.DNG`** |
| pgphoto's verdict | `-115` | **`ARG_CAPTURE_IMAGE 0`** |
| delivery to head | n/a | **`captureImage ret -110`** |

## The defect

The exposure happens, the file exists on the camera, and it never reaches the head.

```text
[14:23:56:787] captureImageEvent[1339]: captureImageEvent:0  Path:K1II8859.JPG
[14:23:56:787] capture_image[3096]:     ARG_CAPTURE_IMAGE  0
[14:23:56:887] capture_image[3164]:     capture end   -39162 ms
[14:23:56:887] capture_image[3171]:     get file to buffer   0 ms
[14:23:56:889] captureImage[1579]:      captureImage ret -110  p:   ;
```

`/app/sd/normal` is empty before and after. Nothing lands on the head.

## `-1005` is pgphoto discarding a real error code

Resolved by direct observation, previously recorded as "producer unknown":

```text
[14:23:56:889] SP_MsgFromCameraProc[1154]: MsgFromCamera-->type[1],code[264],val[state:-110;/app/sd/normal/SP_0002.jpg]
[14:23:56:889] SP_SendMsgToApp[181]:       SP_SendMsgToApp success;type[1],code[264],val[state:-1005]
```

pgphoto receives `-110` and sends `-1005` to the app. Every `-1005` seen so far is a real
gphoto error that lost its identity at this boundary — the same class of defect as issue #181,
which our loader already fixes for `-8` only (`container/stage2_loader.c:2304`).

## `-110` is ours, and what it means

```c
gphoto2/gphoto2-result.h:90   #define GP_ERROR_CAMERA_BUSY  -110
camlibs/ptp2/library.c:95     case PTP_RC_DeviceBusy: return GP_ERROR_CAMERA_BUSY;
libgphoto2/gphoto2-camera.c:196-198  CHECK_INIT:
        if ((c)->pc->used)
                return (GP_ERROR_CAMERA_BUSY);
```

`CHECK_INIT` returns `-110` when `pc->used` is already set — another thread is inside the same
Camera object. A third attempt supports this reading: it produced `ARG_CAPTURE_IMAGE -110` with
**no `boundary=` lines at all**, so `gp_camera_capture` never entered our camlib.

**The loader is not the source.** All three of its `STAGE2_GP_ERROR_CAMERA_BUSY` returns are
inside `stage2_shim_gp_camera_capture_preview` (lines 812/840/872), and the loader shims only
init, abilities, get/set_single_config, storageinfo and preview — not capture or file download.

## Ruled out

- **Preview contention.** Preview was already off (`292 -> state:0`, explicitly stopped) when
  `-110` occurred.
- **Our preview throttle.** `next_interval_s=8` was never emitted; one gate refusal in the
  whole probe window.
- **Camera storage.** Cleared, and the camera accepted the exposure.

## Not proven

What holds the camera at delivery time. Admission-gate refusals correlate in time (2 at
`t=14:23`, 2 at `t=14:35`) with distinct colliding thread pairs (`tid=30717 owner_tid=31055`),
but current logging cannot name the holder at the moment of the download.

`get file to buffer 0 ms` looks like an instant refusal rather than a transfer, but **there is
no baseline** — every Clog on this head contains exactly one such line, because delivery has
never completed here. Do not treat 0 ms as anomalous.

## Side observations

- `capture end -39162 ms` for a capture that ran **+39 s**. pgphoto negates its own elapsed time.
- That 39 s is nowhere near the "invariant ~6.1 s" wait documented in `k1ii-capture-trace.py`;
  that figure does not describe this path.
- `numOfCaptureImage 2` with `companions=1`, and our loader reports the DNG companion was never
  requested by any consumer (issue #362 shape).

## State left on the device

`K1II8859.JPG` and `K1II8859.DNG` are on the **camera's** card and were never delivered. Nothing
landed on the head; nothing was deleted from either card. A third attempt produced no `state:4`
and no `captureImageEvent`, so whether it exposed at all is unknown — only one confirmed exposure.

## Suggested next step

Instrument the delivery path to name the holder of `pc->used` at the instant of the download,
then decide whether the fix belongs in pgphoto (await readiness before downloading), in core
(the re-entrancy guard), or in our camlib (`PTP_RC_DeviceBusy` handling). Separately, extend the
#181 mapping so `-110` and other real codes reach the app instead of collapsing to `-1005`.
