# v124 flashed to rig d13e86; capture path qualified, #170 did NOT reproduce

Date: 2026-12-02. Rig `d13e86`, Pentax K-1 II (`25fb:0183`).
Before: `FwVer:6.0.0.54.123`, kit `astro-v123-pc-used-leak-fix-20261202`.
After: `FwVer:6.0.0.54.124;date:2026.12.02;`, kit `astro-v124-all-driver-fixes-20261202`.

## 1. Flash succeeded and is identity-verified

`scripts/release/release-fwpkt.sh out/astro-v124-all-driver-fixes-20261202 --allow-busy`

The script **failed closed first**, correctly: no keepalive was armed (issue #339). I armed
`scripts/polaris-bt-keepalive.sh` rather than overriding with `OPENPOLARIS_ALLOW_NO_KEEPALIVE=1`.
Note the gate only requires the keepalive *process* to exist; its GATT hold failed repeatedly
(`phase=gatt-hold-failed; continuing on Wi-Fi keepalive alone`) and it held on Wi-Fi only. The
gate does not check that. Worth knowing that the gate is weaker than its log line implies.

Then: staged, all six firmwareInfo MD5s verified on-device, reboot confirmed by **uptime reset**
(not just an SSH return), and `[7/7]` re-verified after kit install:

```text
INSTALLED BUILD IDENTITY: PASS
  build_id=astro-v124-all-driver-fixes-20261202
  display_fwver=6.0.0.54.124
  kit_build_id=astro-v124-all-driver-fixes-20261202
```

Kit install also needed a second reboot to bring up port 8090 (`port8090=0` → reboot → `1`).
Zero ERROR lines in the full log.

## 2. v124 capture/delivery path: QUALIFIED

`scripts/canary-two-shot.py --expected-files 1 --shot-count 3 --expected-sw 6.0.0.54.124`

```text
MULTI-SHOT PASS shots=3 files=['/app/sd/normal/SP_0007.jpg', 'SP_0008.jpg', 'SP_0009.jpg']
```

Per shot `states=[1, 4, 0]`, `idle=True`, `stale=None`, `term=None`. Sizes 362350 / 358443 B.
Driver side agrees:

```text
[pentax] capture=1 boundary=initiate-return ptp=0x2001 -> captureImage ret 0  ./K1II8870.JPG
[pentax] capture=2 boundary=initiate-return ptp=0x2001 -> captureImage ret 0  ./K1II8871.JPG
[pentax] capture=3 boundary=initiate-return ptp=0x2001 -> captureImage ret 0  ./K1II8872.JPG
```

`grep -cE "ret -110|CAMERA_BUSY"` over the newest Clog: **0**. Three captures on one Camera
object with no re-init between them — `pc->used` is released. This is the same proof structure
as v123 (`docs/evidence/v123-capture-qualification-20261202.md`), now on v124's binaries.

## 3. The #170 delete fix: DID NOT REPRODUCE — and my test was inconclusive

I staged v123's `ptp2.so` (`62ce7140cd2b0cfc`) beside v124's (`9ea52fc9072d0a3a`) in
`/tmp/camlibs-v123`, stopped pgphoto via the PID file, and ran `gphoto2 --delete-file` against a
nonexistent name under each CAMLIBS. Full script at `/tmp/ab170c.sh` on the rig; it restored
pgphoto via `trap ... EXIT` on every path, and did so successfully.

```text
########## CAMLIBS=/tmp/camlibs-v123            (no #170 fix)
exit=1
Pentax init stage vendor enable succeeded; function flags 0x00000003.
*** Error (-108: 'File not found') ***

########## CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34   (has #170 fix)
exit=1
Pentax init stage vendor enable succeeded; function flags 0x00000003.
*** Error (-108: 'File not found') ***
```

**Identical output.** Neither returned `GP_ERROR_NOT_SUPPORTED` (`-2`, "Not supported"), which is
what v123's gate emits when it rejects. So on this body, with vendor mode enabled
(`function flags 0x00000003`), the live `ptp_operation_issupported(PTP_OC_DeleteObject)` check
**passed** — the opcode was not dropped from the in-memory DeviceInfo.

### Why I am calling this inconclusive rather than a clean negative

Two independent reasons, both of which I can't currently rule out:

1. **`-108` may not originate in the driver.** `GP_ERROR_FILE_NOT_FOUND` can be produced by
   gphoto2's own filesystem layer while resolving a bare filename with no folder, before
   `delete_file_func` is ever entered. If so, neither run reached the gate and the comparison
   proves nothing. I did not verify which layer produced it.
2. **No DeviceInfo dump appears after vendor enable.** `print_debug_deviceinfo` emitted 92 dumps,
   all at t ≤ 0.089781 s; vendor mode enabled at t = 1.628630 s and nothing was dumped after. The
   refresh at `library.c:12409` is unconditional in source, so either the dump isn't on that path
   (likely) or the refresh didn't happen. I cannot distinguish these from the log alone, so I
   cannot say what the post-vendor operation list actually contained.

### What this does and does not change

- It does **not** show the fix is wrong or harmful. The fallback only applies when the live check
  reports unsupported, is scoped to `PENTAX_MODEL_K1_MARK_II`, and is a no-op otherwise — which is
  what I observed.
- It does **not** qualify the fix. There is still **no hardware evidence** that the K-1 II drops
  `DeleteObject` after vendor mode. The commit message for `a4d4ce0e4` asserts it as fact ("then
  drops it from the operation list once vendor mode is enabled"); I could not reproduce that on
  this body/firmware, and my test design was too weak to settle it either way.
- Evidence for `a4d4ce0e4` remains **unit-test only**: four assertions in `test-pentax-utils.c`,
  mutation-controlled (removing the fallback fails line 2193 exactly; suite 34/34).

### A conclusive test needs

A delete of a **real, disposable** object on the camera, so the driver is definitely entered:
capture one frame, `--delete-file` that exact path, and compare `-2` (v123) against success (v124).
That requires pgphoto stopped and the camera healthy — see §5.

## 4. New guardrail discovered: a second gphoto2 client wedges the body

While pgphoto held the camera, `gphoto2 --auto-detect` succeeded but every real operation returned
`-53 Could not claim the USB device`. Stopping pgphoto let a CLI client in — and after two direct
CLI sessions the body became unusable:

```text
CAMERA manufacturer:none;model:none;state:-2;storage:0;photoFormat:0;
CAPTURE state=-1002 lifecycle=[-1002]
```

`camera_init_ok=0` in `[camera-usb] camera-state`, while `lsusb` still lists `25fb:0183` and
`/sys/bus/usb/devices/1-1.2/authorized` is `1`. Enumeration is fine; the PTP session is wedged.

Recovery attempts, in order:

| attempt | result |
|---|---|
| `/app/restart_gphoto` ×3 | pgphoto restarts and owns 8080, camera still `-2` |
| `echo 1 > .../1-1.2/../authorized` | **failed** — that path does not exist; `authorized` lives on the device node itself |
| hub remove + bind (`1-1`) | **made it worse**: removed the parent hub, camera and hub both left the bus |
| host controller unbind/rebind (`usb1`, `usb2`) | **restored enumeration** — `25fb:0183` returned |
| device-level unbind/rebind (`1-1.2`) | enumerates, but PTP still `-2` |
| full rig reboot (uptime reset confirmed) | camera enumerates, `camera_init_ok=1` briefly at 15:32:37, then capture fails `-1005` → `-1002` |

**None recovered the body.** It needs a physical power cycle. The hub-remove step was a mistake —
it took the parent off the bus and only the host-controller reset brought anything back. Do not
`echo 1 > .../remove` on a hub to recover a camera.

## 5. Current rig state — ACTION REQUIRED

- Firmware `6.0.0.54.124`, kit installed, pgphoto running and owning port 8080, port 8090 serving.
- **Camera wedged.** Needs the K-1 II powered off and on again (or unplugged/replugged from the
  head's USB). No remote path recovered it.
- `/tmp/camlibs-v123` removed from the rig; no staged driver remains.
- The capture qualification in §2 was obtained **before** the A/B and is unaffected by the wedge.

## 6. Reproduce

```bash
# flash (keepalive must be armed first, or the script fails closed)
nohup scripts/polaris-bt-keepalive.sh > /tmp/polaris-bt-keepalive.out 2>&1 &
scripts/release/release-fwpkt.sh out/astro-v124-all-driver-fixes-20261202 --allow-busy

# capture qualification (the safe test)
python3 scripts/canary-two-shot.py --expected-files 1 \
        --expected-sp-prefix /app/sd/normal/SP_ --shot-count 3 --expected-sw 6.0.0.54.124

# driver-side verdicts
ssh root@192.168.0.1 'grep -hE "captureImage ret|boundary=initiate-return" \
   /app/sd/system/log/Clog_* | tail'
```

Do **not** run `gphoto2` directly against the head while pgphoto is running, and do not stop
pgphoto to do so without a power cycle available. See §4.
