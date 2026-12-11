# K-3 III (PC) + K-01 (head) session results (2026-12-11)

## K-3 III on PC — new-focus path works

Body: `PENTAX K-3 Mark III`, fw **2.20**, serial 8093033, battery 66%, `af-mode=1`, idle
Manual. Detected as `(MTP mode)`; `--camera "Pentax:K-3 Mark III (PTP mode)"` fails with
`Unknown model` — use auto-detect or the space-form name.

| test | result |
| --- | --- |
| Electronic focus drive near +1 (LV in-session) | **accepted** — `displacement=-23`, `0x2001`; preview frame 67675 bytes in 16 ms |
| Far −1 | accepted, `displacement=+23` |
| Near +7 / far −7 | accepted, displacement **±23 regardless of magnitude** — confirms our deliberate divergence (new-focus magnitude ignored, single minimum displacement) |
| EV round-trip | 0 → 1 → 0, conditions confirm (`exposure-comp=10/10`); write wall **1117 ms** (vs K-1 II 2841 ms direct) |
| Capture | `IMGP4120.DNG` written, `0x2001`, **32.9 s wall** (slow, as previously recorded for this body) |
| AF drive | initiated (`af-mode=1 release_mode=0 focus_mode=1`), no error in the window observed |

Notes:
* EV widget is RADIO — value must be a choice string (`1`), not `1.0` (`Bad parameters` -2).
* Function flags differ by body: K-3 III `0x00000000`, K-1 II `0x00000003`.
* Direction/magnitude on new-focus: displacement sign follows our mapping (near → negative),
  magnitude does not grade. Both consistent with the IT2 audit.

## K-01 on head — enumerates, but the SCSI path has no sg driver

The K-01 (`25fb:0130`, product "K-01") is on hub path `1-1.2` and enumerates cleanly.
pgphoto sees it, tries init, and reports `286 state:-5` (`sp_Gphoto_Init ret -5`).

What the USB/SCSI work actually consists of, and where it stops on this head:

* **Kernel**: sees `PENTAX DSC_K-01` as SCSI direct-access (`/proc/scsi/scsi`,
  `/sys/class/scsi_device/0:0:0:0`), and creates `/dev/sda` — but with **size 0 and no
  partitions**, so the card is not readable as a block device here.
* **pentax camlib** (`camlibs/pentax`): present in the shipped build
  (`/app/lib/stage2/libgphoto2/2.5.34/pentax.so`, 133192 bytes) and advertises
  `Pentax:K01` (TESTING) among 17 models. Also `Pentax K-01 (PTP Mode)` exists in ptp2.
* **usbscsi iolib**: present (`/app/lib/stage2/libgphoto2_port/0.12.2/usbscsi.so`).
  usb1 deliberately *skips* `25fb:0130` mass-storage (`libusb1.c:1287`:
  "mass storage interface belongs to usbscsi").
* **The gap**: usbscsi enumerates ports from `/sys/class/scsi_generic/` and opens
  `/dev/sgN`. On this head that directory **does not exist**, there is no `/dev/sg*`, no
  `sg.ko` anywhere on the filesystem, and no `/lib/modules`. Kernel is 4.9.37. So usbscsi
  offers zero ports, auto-detect finds no model, and pgphoto's enumeration returns
  `list count = 0` → forced K-1 II abilities → port not found → `ret -5`.

So the SCSI work is complete in userspace (camlib + iolib + routing) but cannot function
on this kernel without the sg driver. That is a kernel/firmware limitation, not a missing
feature in our code. Options if K-01 support is ever wanted on the head:

1. Ship/build an `sg` module for kernel 4.9.37 armv7l and load it — needs a kernel build
   environment matching the stock kernel; not trivially available.
2. Read the card via the block layer instead — but `/dev/sda` reports 0 blocks, so the
   kernel is not exposing the media either (likely needs the same driver stack).
3. Accept K-01 as unsupported on the head (current state) and use it only via PC, where
   sg exists. The PC host prefix currently builds only `directory`+`ptp2` camlibs, so a
   PC-side K-01 test needs a fuller build (`POLARIS_ENABLE_USB_SCSI=1`).

**Not attempted**: building an sg module. Recorded as a kernel limitation with the exact
missing piece named, rather than as "K-01 unsupported" in general.

## Return to K-1 II

K-1 II has mains power. Remaining plan items that need it: Phase 1.2 (observed drive in a
working session — still blocked by cold-session `0xa00c`, libgphoto2 #171), Phase 1.3
(WebUI jog rewiring to `262`, patcher-side, does not need the drive to work yet).
