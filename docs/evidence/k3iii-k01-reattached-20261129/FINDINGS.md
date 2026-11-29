# K-3 III and K-01 reattached at end of session — two earlier conclusions overturned

Date: 2026-11-29, ~20:35–21:00 UTC. Host: `beast`, x86-64 Ubuntu. Driver under test: our fork at
`089ae66c7` (the v121 pin), prefix `/tmp/k1ii-harness-run/v121-host-driver-prefix`. Control: stock
system stack (`env -i PATH=/usr/bin:/bin`, gphoto2 2.5.28 / libgphoto2 2.5.28).

Near the end of the autonomous window — after I had recorded both the K-3 III F1–F7 sweep and the K-01
SCSI question as blocked on hardware — two bodies appeared on USB:

```
$ lsusb | grep 25fb
Bus 001 Device 005: ID 25fb:0189 Pentax Ricoh Imaging Co., Ltd PENTAX K-3 Mark III
Bus 001 Device 006: ID 25fb:0130 Pentax Ricoh Imaging Co., Ltd K-01
```

I ran what I could immediately. Everything below is measured in this window; nothing is inferred from the
earlier v115 sweep.

## 1. The K-01 IS reachable on this PC — my "absent on all buses" record is superseded

Earlier today I proved the K-01 was absent across four buses and concluded the #379 SCSI question was
unreachable from this host. That was correct for the hardware attached then, and it is now **wrong as a
general claim**. With the K-01 plugged in:

```
$ cat /sys/class/scsi_device/*/device/model
TOSHIBA ExternalUSB3.0
PENTAX DSC_K-01

$ ls -l /dev/sg*
crw-rw----  1 root disk     21, 0  /dev/sg0      # TOSHIBA external HDD
crw-rw-r--+ 1 root plugdev  21, 1  /dev/sg1      # PENTAX DSC_K-01

$ env -i gphoto2 --auto-detect
USB PTP Class Camera   usb:001,005
Pentax K01             usbscsi:/dev/sg1
```

And the SCSI control channel genuinely works — stock returns a full live status:

```
$ env -i gphoto2 --camera "Pentax K01" --port "usbscsi:/dev/sg1" --summary
Camera summary:
Pentax K DSLR capture driver.
Using code from pktriggercord by Andras Salamon.
current iso            : 800
current shutter speed  : 1/60
camera max shutter     : 1/4000
set shutter speed      : 1/200
jpeg resolution        : 16M
zoom                   : 40.00 mm
image format           : JPEG
```

So #379's premise is testable on this PC after all. The earlier conclusion was an artifact of which body
was plugged in, and I recorded it too broadly.

**But our fork cannot drive it.** The v121 prefix ships only two io-modules:

```
$ ls /tmp/k1ii-harness-run/v121-host-driver-prefix/lib/libgphoto2_port/0.12.2/
disk.so  usb1.so

$ gphoto2 --camera "Pentax K01" --port "usbscsi:/dev/sg1" --summary   # under our prefix
The port you specified ('usbscsi:/dev/sg1') can not be found.
*** Error (-5: 'Unknown port') ***
```

`libgphoto2_port` was built without the `usbscsi` module, so K-01 support needs that enabled in our build
before any K-01 claim can be made about v121. That is a concrete, small build change — not a hardware gap.

## 2. K-3 III F1–F7 re-qualified on v121 (direct-PC, same methodology as #388)

Body: fw 2.20, serial 8093033, `25fb:0189`, "Pentax K-3 Mark III (MTP mode)". Vendor enable succeeded with
`function flags 0x00000000` — note this is **zero**, whereas the K-1 II reports `0x00000003`.

Two bugs in my first sweep attempt had to be fixed before any of this is trustworthy: exit codes were
being taken from a `grep` pipeline rather than gphoto2 (so every recorded rc was meaningless), and values
were parsed from `Value:` when gphoto2 prints `Current:` (so every value came back empty). The corrected
harness captured `rc=$?` directly and parsed `Current:`. Results:

| item | v115 (#388) | v121, measured now |
|---|---|---|
| config tree size | 95 widgets | **94** widgets |
| `focuspeaking` | MISSING | **still MISSING** |
| `liveviewzoom` | MISSING | **still MISSING** |
| `autofocusdrive` | present but unusable on old-focus bodies | TOGGLE, readonly=0 → **#359 fix in effect** |
| `manualfocusdrive` | RANGE | RANGE, readonly=0, current=0 |
| `capturetarget` | — | RADIO, **current=`Internal RAM`**, choices `Internal RAM|Memory card` |
| `imageformat` | — | RADIO, current=`RAW`, choices `JPEG|RAW|RAW+JPEG` |
| `imagequality` | — | RADIO, current=`fine`, choices `fine|normal|basic` |
| `autofocus` | — | RADIO, current=`On` |
| `bulb` | — | TOGGLE, current=`2` |

`manualfocusdrive` range probes (restored to 0 afterwards):

```
set=0      rc=0 clean
set=1      rc=0 clean
set=-1     rc=0 clean          <-- negative accepted by the driver
set=65535  rc=1 *** Error ***  <-- upper bound rejected
```

`-1` being accepted on a RANGE widget is a validation gap worth a look; I did not chase it, and I have not
established whether the body or the driver should reject it.

## 3. F9 is refuted for v121 — and the replacement finding is worse than the original

#388 recorded F9 as "capture unavailable in MTP mode (body limit): `--capture-image` returns -6, the body
advertises no capture ops". On v121 that is **no longer true**: vendor mode engages (`0x9001` is sent) and
captures succeed. The body's advertised operations still omit `0x100e` (InitiateCapture):

```
K-3 III advertised ops (16): 1001 1002 1003 1004 1005 1006 1007 1008 1009 100a
                             100b 100f 1014 1015 1016 101b
```

so the capture is going through a Pentax vendor path, not standard PTP. Two problems appeared instead:

**`capturetarget=Internal RAM` is not honoured.** Two successful captures wrote ~58 MB to the SD card even
though `capturetarget` read back as `Internal RAM`:

```
before probes:  free=4290944 KB
after 2 captures: free=4231808 KB     (-59136 KB)
/store_00010001/DCIM/553_1129/IMGP4117.DNG  30203 KB
/store_00010001/DCIM/553_1129/IMGP4118.DNG  28735 KB
```

**`--capture-image` can return 0 while capturing nothing.** A later attempt printed
`CAPTURE_RC=0`, wrote no file, and left `free=` unchanged. Its log shows why it never got a clean session:

```
PTP_OC 0x1002 receiving resp failed: PTP Session Already Opened (0x201e)
pentax_reconcile_reused_session: could not read d035
PTP_OC 0x900f receiving resp failed: PTP Unknown Vendor Code (0x2017)
pentax_reconcile_reused_session: GetAllConditions unreadable; marking session recovery-required
gp_context_error: Pentax state is busy or unknown; refusing session close and USB reset.
```

A capture that reports success and produces no file is the exact failure shape I refused to ship a fix for
on #170 — it is worth treating as the higher-priority finding here, because a harness that trusts rc=0 will
record phantom captures.

I did not root-cause either problem in this window; both are recorded as measured.

## 4. Card state fully restored

The two DNGs above were created by my own probes minutes earlier, not user content. I downloaded both,
hash-verified them, then removed them:

```
$ cd /home/ian/k3iii-capture-artifacts-20261129 && sha256sum -c SHA256SUMS
IMGP4117.DNG: OK
IMGP4118.DNG: OK          # 30927147 and 29424136 bytes

$ env -i gphoto2 ... --delete-file=2 ; --delete-file=1     # stock stack, both removed
$ env -i gphoto2 ... --storage-info | grep free=
free=4290944 KB           # identical to the pre-probe baseline
```

Folder `553_1129` is gone from the listing (the body removes a folder when its last object is deleted), so
the card is byte-for-byte back where it was before my probes. Note that deletion here worked under the
**stock** stack — our prefix still cannot delete (#170).

## 5. What this changes about the plan

- **K-3 III F1–F7: re-qualified.** `focuspeaking` and `liveviewzoom` are still absent on v121; the
  autofocusdrive fix is present. These were direct-PC results, so per #388 item 8 they still need
  re-checking on the Polaris lane (wire codes 264/291/292) before being called regressions.
- **K-01: unblocked in principle, blocked in our build.** Reachable via `/dev/sg1`; needs `usbscsi` built
  into our `libgphoto2_port`.
- **New highest-priority K-3 III items:** capture ignoring `capturetarget`, and rc=0-with-no-file.

## 6. Follow-up: our fork DOES drive the K-01 — the gap was only in the installed prefix

Section 1 concluded our build could not reach the K-01 because the v121 prefix ships only `disk.so` and
`usb1.so`. That is true of the **installed prefix**, but misleading: the fork's own build tree already
contains everything needed. Re-testing against `_build_bulb` directly:

```
$ ls _build_bulb/camlibs/pentax/            -> pentax.so
$ ls _build_bulb/libgphoto2_port/usbscsi/   -> usbscsi.so
$ meson introspect --buildoptions | grep camlibs  -> 'pentax' is in the camlibs list

$ LD_LIBRARY_PATH=_build_bulb/libgphoto2:... IOLIBS=/tmp/k01test/iolibs CAMLIBS=/tmp/k01test/camlibs \
  gphoto2 --summary
Camera summary:
Pentax K DSLR capture driver.
Using code from pktriggercord by Andras Salamon.
current iso            : 800
current shutter speed  : 1/60
camera max shutter     : 1/4000
zoom                   : 40.00 mm
image format           : JPEG
```

So **#379 is testable with our own driver**, not just stock. The blocker is packaging: `build-astro.sh`'s
prefix omits `usbscsi.so` and the `pentax` camlib, so a deployed kit cannot reach a K-01 even though the
build can. That is a small install-list change, not a driver port.

### Control surface our fork exposes on the K-01 (13 widgets)

```
/main/settings/model                        imageformat    imgsize      imagequality
/main/settings/iso                          shutterspeed   aperture     zoom
/main/settings/exposurecompensation         shootingmode   bulb
/main/settings/apertureatminfocallength     apertureatmaxfocallength
```

Measured values (all read-only queries; nothing was written):

| control | readonly | current | choices |
|---|---|---|---|
| `iso` | 0 | 800 | 100…25600 (indexed) |
| `shutterspeed` | 0 | 1/60 | — |
| `aperture` | 0 | 5.6 | — |
| `imageformat` | 0 | JPEG | `JPEG \| RAW \| RAW+JPEG` |
| `imgsize` | 0 | 16 | `16 \| 12 \| 8 \| 5` |
| `shootingmode` | 0 | **`Unknown mode 7`** | `GREEN\|P\|SV\|TV\|AV\|TAV\|M\|B\|X` (choice indices 0-8) |
| `bulb` | 0 | 2 | — (no choices published) |
| `zoom` | **1** | 4000/100 | — |
| `exposurecompensation` | 0 | 0 | — |

### Two defects visible in that table

**`shootingmode` reports `Unknown mode 7`, and choice indices do not correspond to enum values.**

My first reading of this was wrong and I am recording the correction rather than leaving it in place. I wrote
that the body was in Bulb because choice index 7 is labelled `B`. That inference is invalid: the choices are
printed in `gp_widget_add_choice` order, which has nothing to do with the underlying enum values.

The actual source (`camlibs/pentax/library.c`, choices added GREEN, P, SV, TV, AV, TAV, M, B, X) versus the
vendored enum (`camlibs/pentax/pslr.h`):

```
PSLR_EXPOSURE_MODE_P         = 0
PSLR_EXPOSURE_MODE_GREEN     = 1
//  (2 commented out: HYP)
//  (3 commented out: "maybe 1 is AUTO_PICT")
PSLR_EXPOSURE_MODE_TV        = 4
PSLR_EXPOSURE_MODE_AV        = 5
//  (6 commented out: TV_SHIFT ?)
//  (7 commented out: AV_SHIFT ?)     <-- the value the body actually reports
PSLR_EXPOSURE_MODE_M         = 8
PSLR_EXPOSURE_MODE_B         = 9      <-- Bulb is 9, not 7
PSLR_EXPOSURE_MODE_AV_OFFAUTO= 10
PSLR_EXPOSURE_MODE_M_OFFAUTO = 11
PSLR_EXPOSURE_MODE_B_OFFAUTO = 12
PSLR_EXPOSURE_MODE_TAV       = 13
//  (14 absent)
PSLR_EXPOSURE_MODE_SV        = 15
PSLR_EXPOSURE_MODE_X         = 16
```

So `Unknown mode 7` is the driver's `default:` branch firing correctly — enum value 7 is a commented-out gap
(`AV_SHIFT ?`), and Bulb is 9. The body is **not** necessarily in Bulb; I have no evidence of its actual
mode from this reading.

The real defects are therefore:
1. The K-01 reports `exposure_mode = 7`, a value the vendored pslr enum does not define. Either the enum is
   incomplete for this body, or the camlib is misparsing the status struct. Worth pinning before any K-01
   shooting-mode work.
2. Choice indices (0-8) and enum values (0,1,4,5,8,9,13,15,16) are unrelated numbering schemes. Anything that
   treats a printed `Choice: N` as an enum value will silently pick the wrong mode — e.g. index 7 reads as
   "B" but enum 7 is undefined, and enum 9 (the real B) never appears as an index at all.

**`bulb` publishes `current=2` with no choices and no type semantics.** This is the same shape as the K-1 II
bulb widget, so it looks like a shared convention rather than a K-01-specific bug — but nothing in the
published metadata says what 2 means, so a harness cannot interpret it without out-of-band knowledge.

Neither was chased; both are recorded as measured. Note also that `zoom` is the only read-only control, and
it reports a raw fraction (`4000/100`) rather than the `40.00 mm` the summary path prints — the two code
paths format the same value differently.
