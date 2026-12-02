# K-01 Polaris qualification — 2026-12-02 reboot retry

## Result

The K-01 was physically enumerated in SCSI mode, but the installed Polaris
runtime did not initialize it. This is not a camera-qualified pass.

The first observed divergence was after USB enumeration:

1. `lsusb` and `scanUsb` saw `25fb:0130` at `1-1.2`.
2. The camera supervisor restarted `pgphoto` for the new identity.
3. `pgphoto` still attempted `Pentax K-1 Mark II (PTP mode)` on the stale
   fixed port `usb:001,004`.
4. That port did not exist, so `sp_Gphoto_Init` returned `-5` and the runtime
   remained `manufacturer:none;model:none;state:-5`.

The K-01 SCSI camlib was therefore not reached in this round. The separate
head-side `usbscsi` enumeration limitation remains untested by this run.

## Device and package identity

- Device: Polaris, `FwVer:6.0.0.54.124;date:2026.12.02;`
- Camera at test start: `25fb:0130`, USB path `1-1.2`, SCSI/MSC mode
- Test command:

  ```text
  python3 scripts/camera-qualification-round.py --host 192.168.0.1 --ssh-host root@192.168.0.1 --outdir /tmp/k01-polaris-qualification-20261202-reboot2
  ```

- Raw evidence bundle: `/tmp/k01-polaris-qualification-20261202-reboot2/camera-qualification-20261202-182344.tar.gz`
- Raw bundle SHA-256:
  `bdefb9441362b2d1a6782888e4b91cee2a4edc2dce919f7398602e408d07bb56`
- The bundle contains the complete before/after numbered Mlog and Clog
  snapshots, command transcript, case JSON, and per-file SHA-256 values.

## Qualification cases

| Case | Result | Evidence |
|---|---|---|
| WBS-04.1 daemon/control reachability | DEVICE_VERIFIED | `pgphoto` was running and 9090 answered |
| WBS-04.2 preview stop | DEVICE_VERIFIED | `292` returned `state:0`; `291` returned `ret:0`; no new frame lines in 5 s |
| WBS-04.3 frame integrity | CODE_COMPLETE_UNVERIFIED | PC-side round cannot hash the camera-to-iOS data path |
| WBS-04.4 controls | FAIL | ISO: 45/45 `ret:-1`; EV: 45/45 `ret:-1`; shutter timed out |
| WBS-04.4b re-apply/readback | UNKNOWN | no camera readback was available |
| WBS-04.5 autofocus | CODE_COMPLETE_UNVERIFIED | requires mounted lens and physical observation |
| WBS-04.6 normal capture | UNKNOWN | `264@state:-1`; no complete `/app/sd/normal/SP_` output |
| WBS-04.7 Bulb | BLOCKED | not run; safety-gated and no unattended Bulb test was authorized |

No exposure completed and no image was deleted.

## Direct log evidence

The post-test Clog records the complete transition:

```text
scanUsb ... idVendor: 25fb  idProduct: 0130
camera-state: usb_present=1 camera_init_ok=0 identity=1-1.2|25fb:0130|1:3
Setting abilities ('Pentax K-1 Mark II (PTP mode)')...
The port you specified ('usb:001,004') can not be found.
sp_Gphoto_Init ret -5
stable identity change: none -> 1-1.2|25fb:0130|1:3; restarting pgphoto
...
camera-state: usb_present=1 camera_init_ok=0 ... restarts=1
```

The Stage-2 loader itself reported the expected paths and the live process
mapped the Stage-2 core and port libraries:

```text
CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34
IOLIBS=/app/lib/stage2/libgphoto2_port/0.12.2
LD_LIBRARY_PATH=/app/lib/stage2:/app/lib
```

The two installed core copies matched:

```text
7fe0c8eea5da4008c6c5f9a298921378  /app/lib/stage2/libgphoto2.so.6
7fe0c8eea5da4008c6c5f9a298921378  /app/lib/libgphoto2.so.6
```

## Follow-up

Keep issue [#379](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/379)
open. The next hardware candidate must make the supervisor select the K-01
SCSI path rather than replaying the stale K-1 II PTP binding. Only after that
does it make sense to test `usbscsi` enumeration/init on the head and rerun
controls and capture.

The raw bundle is intentionally not copied into public git because the
device logs contain sensitive runtime fields. Its hash above is the evidence
identifier; the full bundle remains at the recorded local path for this
session.
