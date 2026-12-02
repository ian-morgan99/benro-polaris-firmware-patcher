# Capture delivery fails with CAMERA_BUSY (-110), reported to the app as -1005

Status: **root cause found and fixed in the driver (libgphoto2 `b60d0e0a5`), and now
QUALIFIED ON HARDWARE (2026-12-02, rig `d13e86`, v123) — see
`docs/evidence/v123-capture-qualification-20261202.md`. The four suggested next steps at
the end of this document are superseded.**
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

`CHECK_INIT` returns `-110` when `pc->used` is already set. **It has no thread identity** — the
guard is a bare counter with no owner field, so it cannot distinguish another thread from the
*same* thread, and **no trace that reports only the caller's tid can name whoever set it.**

**Correction 1 (2026-12-01):** this doc originally read `-110` as "another thread is inside the
same Camera object". That is not established — the guard records no owner, so the reading was
inference, not evidence.

**Correction 2 (2026-12-01, later the same day):** a follow-up read claimed the opposite —
"self-reentrancy", because `wait_for_event` and `folder_list_files` were traced on the same tid
(1176). **That inference is also invalid and is retracted.** The tid in a trace line is the
*caller's* tid; a holder on any other thread produces the identical line. Same-tid is also the
expected result regardless, because pgphoto calls these sequentially on one thread
(`wait_and_handle_event` → `save_captured_file` → `getImageToBuffer`). And the vendor's own
control flow argues against reentrancy: both `gp_camera_wait_for_event` and `gp_camera_capture`
**return** — running `CAMERA_UNUSED` — *before* delivery runs, so there is no open outer guarded
call to re-enter. See HANDOVER §10 for the full reasoning.

What survives is narrower and better supported: **something leaves `pc->used` non-zero**, and once
it is non-zero every guarded entry point returns `-110` instantly, forever. A bounded retry and a
wait clamp cannot help that — neither decrements a counter someone else failed to decrement. That
is the real reason both mitigations delivered nothing.

Both were tried directly on the head and delivered nothing. They are recorded, with their
evidence and evidence gaps, in
`docs/evidence/k1ii-v122-full-round-plan-20261201/k1ii-v122-full-round-20261201-115753/HANDOVER.md`
(§4, §8, §10). The retry remains in the loader as a **default-off diagnostic only**; the clamp
was removed.

## Strongest persisted evidence: `-110` on unrelated operations, ~9 minutes later

`logs/90-delivery-window.txt` spans 14:23:56 → 14:35:19 and shows `-110` returned by
operations that have nothing to do with capture or download:

```text
[14:23:56:889] captureImage[1579]:          captureImage ret -110            <- delivery refused
[14:32:42:640] updateCameraViewFinder[3625]: updateViewFinder enable:0 ret:-110   <- 8m46s later
[14:35:19:446] current_shutter[1724]:        get_current_shutter 22 -110
[14:35:19:446] deal_camera_control_handler[2856]: command 29 info shutterspeed ret -110
[14:35:19:447] deal_camera_control_handler[2856]: command 29 info imageformat  ret -110
[14:35:19:447] deal_camera_control_handler[2856]: command 29 info imagequality ret -110
```

Viewfinder update, shutter speed, image format and image quality are all distinct code paths
on distinct requests, and every one is refused instantly for at least eleven minutes after the
delivery failure. That is the signature of a guard that never clears, not of a transient holder:
if `pc->used` were released between polls, a viewfinder update nine minutes later would succeed.

**Are those later `-110`s ours or the core's?** Settled statically for this path, so it does not
depend on any unpersisted run:

- `pc->used++` occurs **exactly once** in libgphoto2 — `libgphoto2/gphoto2-camera.c:199`, inside
  `CHECK_INIT`. The matching decrement occurs exactly once, at `:47`, inside `CAMERA_UNUSED`. So
  nothing outside the core's own guarded entry points can set that counter.
- our admission gate never calls into libgphoto2 at all: `container/stage2_policy.c` contains no
  `gp_*` call, and `native_wait_camera_idle` → `native_claim_from` → `stage2_camera_claim` touches
  only the shim's own atomics and the legacy busy word. A refusal there returns `-1` to pgphoto's
  native `waitCameraIdle`, never a gphoto error code. **The gate therefore cannot produce a `-110`
  in either setting of `STAGE2_NATIVE_GATE`.**

Do **not** over-generalize that: three shims *can* synthesize `-110` themselves, so attribution has
to be done per call site —

| shim | line | can return `-110`? |
|---|---|---|
| `stage2_shim_gp_camera_capture_preview` | `:771` | yes (settle window) |
| `stage2_shim_gp_camera_init` | `:1138` | yes (`:1158`) |
| `stage2_shim_gp_camera_get_single_config` | `:1702` | yes, via `stage2_reject_empty_choice_widget` (`:1646`, called at `:1742`) |
| `stage2_shim_gp_camera_set_config` | `:1358` | no — returns `-1` on its own arg checks, else passes through |

For the viewfinder path the attribution still holds cleanly: `updateCameraViewFinder` reaches the
core via `gp_camera_get_config` (through `_find_widget_by_name`), `gp_camera_set_single_config`,
and `gp_camera_set_config`. **None of those three is wrapped by a shim that can synthesize `-110`**
(`set_config`'s wrapper passes the core's code through unchanged), and it never calls
`capture_preview` or `init`. So its `-110` is a core `CHECK_INIT` refusal.

`updateCameraViewFinder` (`per-function/updateCameraViewFinder_102c8c.c`) makes guarded core
calls on the config path: `gp_camera_set_single_config` / `gp_camera_set_config` at `:79,82`, and
it also calls `_find_widget_by_name` at `:60`, whose definition is **not** in the decompiled set
and which plausibly calls `gp_camera_get_config`. The logged value is that function's own `ret`,
printed at `:94` (`HI_LOG_Print(..., 0xe29, ..., enable, ret)`) — so the `-110` came from one of
those guarded calls.

Which of them it was cannot be pinned from the decompilation available. That does not weaken the
conclusion: every candidate (`get_config`, `set_config`, `set_single_config`) is a `CHECK_INIT`
entry point, and **none** of them is routed through the preview shim — the only shim that
synthesizes `-110`. So the 14:32 viewfinder `-110` is a core refusal regardless of which call
produced it. The attribution does not depend on preview state either: `updateCameraViewFinder`
never calls `gp_camera_capture_preview` (occurrences in its decompiled body: **0**), so the
preview shim cannot be its source under any setting.

That is the strongest single piece of evidence in this investigation: an unrelated config
operation, nine minutes after the delivery failure, refused instantly by the same guard.

**Not yet traced:** the `command 29` reads (shutter speed / image format / image quality) at
14:35. `deal_camera_control_handler` (`per-function/deal_camera_control_handler_1004e0.c`) makes
no direct `gp_camera_*` call in its own body — it dispatches to helpers, and those helpers are not
in the decompiled set. So those three lines are suggestive but unattributed; do not treat them as
proven core refusals.

**One alternative the log still cannot exclude:** pgphoto may cache a busy status internally and
short-circuit later calls without reaching the core. The viewfinder case argues against this (it
makes real guarded calls and logs their return), but it does not exclude it for the command-29
path. A registered build with enter/exit tracing on the guarded symbols settles both questions at
once: whether those later calls reach libgphoto2, and which increment left `pc->used` non-zero.

**A note on evidence hygiene for whoever picks this up:** `logs/86-third-shot-window.txt` is
empty (111 bytes, header only), and `logs/87-files-on-camera.txt` / `logs/90-delivery-window.txt`
were captured through grep filters. So the *absence* of `[pentax] boundary=` lines in those files
is a capture artifact and proves nothing about whether the camlib was entered. An earlier draft of
this section claimed otherwise; that claim is withdrawn. To settle it, re-capture an unfiltered
window around a failing attempt.

**The loader is not the source.** On published v122 the loader redirects neither capture nor
file download: `strings` on the shipped `libpolaris_stage2.so` contains no `delivery-retry`
marker, and the recovered slot table is identical to earlier builds. Its `STAGE2_GP_ERROR_CAMERA_BUSY`
returns are confined to `stage2_shim_gp_camera_capture_preview`. The `-110` at delivery is
produced entirely by the core's `CHECK_INIT`.

## Ruled out

- **Preview contention.** Preview was already off (`292 -> state:0`, explicitly stopped) when
  `-110` occurred.
- **Our preview throttle.** `next_interval_s=8` was never emitted; one gate refusal in the
  whole probe window.
- **Camera storage.** Cleared, and the camera accepted the exposure.

## Not proven

**What leaves `pc->used` non-zero.** Two earlier framings of this question are both retracted:

- "another thread holds it and releases between polls" — the premise of the retry and the clamp,
  refuted by the vendor's control flow (both obvious outer guarded calls return before delivery);
- "self-reentrancy on one thread" — inferred from two traces sharing a tid, which proves nothing
  (§10 of the handover): trace tid is the caller's, `pc->used` records no owner, and pgphoto calls
  those functions sequentially on one thread anyway.

What remains genuinely open is where the unbalanced increment happens. Locating it needs enter/exit
pairing on the guarded symbols — increment/decrement counts per tid, not just the caller's tid —
shipped default-off in a registered build.

Ruled out, with the kind of evidence stated for each:

- **Our admission gate.** Ruled out *statically*, not by experiment: `container/stage2_policy.c`
  makes no `gp_*` call, and a refusal there returns `-1` to pgphoto's native `waitCameraIdle`,
  never a gphoto code. The gate cannot produce a `-110` in either setting of
  `STAGE2_NATIVE_GATE`. (An earlier version of this doc cited an unpersisted
  `STAGE2_NATIVE_GATE=0` run instead; that is no longer needed.)
- **Vendor `waitCameraIdle`.** Static reading of the decompilation: it makes no gphoto call at all
  — it polls a pgphoto-internal flag at offset `+0xab0` every 2 ms
  (`per-function/waitCameraIdle_fd32c.c`), so it cannot hold `pc->used`.
- **Preview contention.** Preview was already off when `-110` occurred, and the viewfinder path
  never calls `capture_preview` at all.

**Not ruled out — a cross-thread holder.** The same-tid observation does not exclude it; that
inference was invalid. A holder on any thread is still possible, which is exactly why enter/exit
pairing is the next step rather than a fix.

Admission-gate refusals still correlate in time (2 at `t=14:23`, 2 at `t=14:35`) with colliding
thread pairs (`tid=30717 owner_tid=31055`), but that correlation is not the delivery failure and
must not be conflated with it.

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

1. Register `6.0.0.54.122` in `docs/component-identity.json` — `device-identity.py` currently
   exits 4 for it, so no candidate can be certified yet.
2. Ship a **default-off tracing probe** (enter/exit per guarded symbol, keyed by tid) as a
   complete, registered, gated FwPkt to name the enclosing guarded call. No further direct
   edits of `/app`: today's hot-swaps produced no fix and left two unregistered binaries on the
   head.
3. Only then choose the fix location: move delivery out of the guarded call stack in pgphoto,
   or make the core guard reentrant per thread. The latter is a core semantic change and must be
   argued on its own merits — it is not automatically safe.
4. Separately, extend the #181 mapping so `-110` and other real codes reach the app instead of
   collapsing to `-1005`. That is an error-reporting fix and does **not** fix delivery; do not
   ship it as one.

## Root cause (closed statically, 2026-12-01)

`gp_camera_get_extra_capture_files()` in `libgphoto2/gphoto2-camera.c` ran
`CHECK_INIT` — which does `pc->used++` — and then returned on **both** of its
paths without running `CAMERA_UNUSED`. The counter was therefore never released,
and once it is non-zero every guarded entry point returns `-110` instantly and
permanently. This matches the surviving conclusion above exactly: *something
leaves `pc->used` non-zero*, and no retry or clamp can decrement a counter
someone else failed to decrement.

Why it fired on the ordinary path rather than an error path: our loader calls
that function after every successful capture, to report dual-format companions
(issue #362). `stage2_extra_capture_report_enabled()`
(`container/stage2_loader.c:2206`) defaults to **on** — it returns true unless
`STAGE2_EXTRA_CAPTURE_REPORT=0` — so v122 called it on every capture, and the
call sits inside the capture wrapper immediately before `return ret`. The
sequence in `logs/90-delivery-window.txt` follows directly:

| step | observation | explanation |
|---|---|---|
| `captureImageEvent:0 Path:K1II8859.JPG` | exposure succeeded | camera wrote the file |
| `ARG_CAPTURE_IMAGE 0` | camlib accepted it | `gp_camera_capture` returned, ran `CAMERA_UNUSED` |
| loader reports `extra-capture[0] ... K1II8859.DNG` | companion query ran | **this call leaked `pc->used++`** |
| `captureImage ret -110` | delivery refused | `getImageToBuffer` hit a non-zero counter |
| `updateViewFinder ... ret:-110`, 8m46s later | unrelated call refused | counter never released |
| `command 29 info shutterspeed/imageformat/imagequality -110` | all refused | same, 11 minutes on |

The two paths that leak are the `!camera->functions->get_extra_capture_files`
early return and the tail call to the camlib. ptp2 **does** implement the
callback (`camlibs/ptp2/library.c:6678`), so the second path is the one taken for
both the K-1 II and the K-3 III in vendor mode; either way the counter leaked.

The fix releases the counter on both paths, matching `gp_camera_trigger_capture`,
which already runs `CAMERA_UNUSED` on both of its exits. The `NULL` context is
unchanged from the existing `CHECK_INIT (camera, NULL)`; `gp_context_error()` and
`ptp_context_set()` both tolerate `NULL`, so no new dereference is introduced.

Driver commit: libgphoto2 `b60d0e0a5` — *core: release pc->used in
gp_camera_get_extra_capture_files*.

### Guard added

`tests/test-camera-used-contract.py` (registered in `tests/meson.build`) checks
the invariant structurally across every guarded function in
`gphoto2-camera.c`, rather than pinning just this one, so a future guarded
function with the same omission fails. It is verified as a real guard: it fails
against the pre-fix source and passes after. 51 guarded return paths pass.

### What this does not close

- **Device qualification.** The fix is static and host-tested only. It has not
  been run against a K-1 II or K-3 III on a head. Delivery of `K1II8859.JPG`/
  `.DNG`, and recovery of the viewfinder/shutter/format/quality paths after a
  capture, must be confirmed on hardware before this is called fixed in the field.
- **The `-1005` collapse.** pgphoto still turns the real `-110` into `-1005` at
  `SP_SendMsgToApp`. That is a separate error-reporting defect (same class as
  issue #181) and is unaffected by this fix.
- **The two files left on the camera.** Still undelivered; nothing was deleted
  from either card.

## Superseded next steps

Step 2 (a default-off enter/exit tracing probe to name the enclosing guarded
call) is no longer needed: the holder was identified statically, and the
identification does not depend on any unpersisted run. Step 3 is resolved by the
fix — neither moving delivery out of the guarded stack nor making the core guard
thread-reentrant is required, because the counter was leaking rather than being
legitimately held. Steps 1 and 4 remain open and unrelated to this fix.
