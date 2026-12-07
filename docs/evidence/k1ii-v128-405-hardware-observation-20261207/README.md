# #405 observed executing on K-1 II hardware (astro-v128)

**Date:** 2026-12-07 · **Body:** Pentax K-1 Mark II (`25fb:0183`) · **Head build:** `astro-v128-reply-correlation-20261203`
**Driver on device:** `/app/lib/stage2/libgphoto2/2.5.34/ptp2.so`, sha256 `2d7537141c1cfbbe3371af38d6c3bfb062affa2a1d3d5346091982db94b6d0bc`
(verified by `scripts/verify-device-install.py`, exit 0, all 13 mandatory digests match)

## Why this is the first such observation

Every earlier capture attempt left `/app/Clog.txt` at **0 bytes** with zero markers. The reason is not
that #405 was absent — it is that the head's own capture path does not reach libgphoto2: `polestar_app`
(port 9090, which `scripts/k1ii-latency.py` drives) maps only `ld-2.24`, `libc-2.24`, `libm-2.24` and
holds no `/dev/bus/usb` fd. pgphoto is the process that owns `/dev/bus/usb/001/003` and maps the patched
camlib.

To exercise the driver directly, pgphoto was stopped for a short window so the interface could be claimed,
gphoto2 was run with all three env vars, and pgphoto was restored immediately after:

```sh
export LD_LIBRARY_PATH=/app/lib/stage2:/app/lib
export CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34
export IOLIBS=/app/lib/stage2/libgphoto2_port/0.12.2   # without this: "Devices found: -2"
pkill -f pgphoto.stage2ondisk; sleep 2
/app/bin/gphoto2 --debug --debug-logfile=/tmp/c.log --port usb:001,003 \
  --camera "Pentax K-1 Mark II (PTP mode)" --capture-image
/app/restart_gphoto    # pgphoto respawned, confirmed by pid
```

## What the driver printed

`gphoto2-stdout.txt` — gphoto2's combined output (`>cap.txt 2>&1`, so the driver's `fprintf(stderr, …)`
markers and gphoto2's own messages are interleaved). Reproduced in the file's own order (lines 4–8):

```
[pentax] capture=1 boundary=camlib-enter transfer=0 recovery=1 output_pending=0
[pentax] capture=1 boundary=preconditions-enter
[pentax] capture=1 boundary=preconditions-return ptp=0x2001 size=576
[pentax] capture=1 boundary=initiate-enter focus=2 companions=1
[pentax] capture=1 boundary=initiate-return ptp=0x200c
```

So preconditions succeeded (`0x2001` = `PTP_OK`) and the refusal came specifically at InitiateCapture
(`0x200c` = `PTP_RC_StoreFull`).

`gphoto2-debug-capture.log` (632 lines, `--debug-logfile`) — the #405 diagnostic firing at the StoreFull
site:

```
pentax-storage[capture-storefull]: id=0x00010001 type=0x0004 total=59608 MB free=49 MB free_images=0 used=59559 MB
pentax-storage[capture-storefull]: id=0x00030001 type=0x0004 total=67108863 MB free=67108863 MB free_images=0 used=0 MB
pentax-storage[capture-storefull]: id=0x00040001 type=0x0004 total=67108863 MB free=67108863 MB free_images=0 used=0 MB
```

## What it proves

- `initiate-return ptp=0x200c` is `PTP_RC_StoreFull`. The very next action was
  `pentax_report_storage_info()` with context `capture-storefull`, so the wiring #405 added at
  `camera_pentax_capture_internal` fires on real hardware, not merely in the gate's source-level check.
- The emitted line is the operator-actionable fact that was previously invisible from the head:
  **storage `0x00010001` has 49 MB free of 59608 MB and `free_images=0`** — the body's card cannot accept
  another frame. That is the direct cause of `state:-115` (`GP_ERROR_NO_SPACE`) on every capture.
- Independently corroborated: `gphoto2 --storage-info` on the same body reported
  `totalcapacity=61038592 KB free=50176 KB freeimages=0` for Storage 0, reached through a different path.

## Caveats, stated plainly

- Storages `0x00030001` / `0x00040001` report `total=67108863 MB`, which is `0xFFFFFFFF/1024` — a sentinel,
  not real capacity. Only `0x00010001` is the actual card. Do not read "67 TB free" as headroom.
- This required stopping pgphoto. Under normal operation the head's capture flow never enters libgphoto2,
  so **#405 does not fire for head-initiated captures** — an operator still sees `state:-115` with no
  explanation. Making it visible there is separate, unfinished work.
- `af-drive-storefull` (the other #405 call site) has not been exercised on hardware.
- `/tmp` on the device is volatile; these files are the preserved copies.
