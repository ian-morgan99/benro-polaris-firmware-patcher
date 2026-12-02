# #170 on hardware: premise CONFIRMED, fix works at the gate, delete still fails (0x200f)

Date: 2026-12-02, rig `d13e86`, K-1 II (`25fb:0183`), firmware `6.0.0.54.124`.
This **supersedes** §3 of `v124-flash-and-qualification-20261202.md`, whose conclusion was wrong.

## What I got wrong before, and why

My first A/B used a bare filename: `gphoto2 --delete-file ZZZ_NO_SUCH_FILE.jpg`. Both drivers
returned `-108 File not found`, and I concluded the premise did not reproduce. That was wrong.
`-108` is `GP_ERROR_FILE_NOT_FOUND` (`gphoto2-result.h:75`) and gphoto2's filesystem layer answers
it while resolving the path — **before** `delete_file_func` is ever called. Neither run reached the
gate, so the comparison proved nothing. I recorded a negative from a test that never exercised the
code under test.

The tell, in hindsight: in that run `DeleteObject` was sent 0 times by *both* drivers. A test where
the operation of interest never happens cannot distinguish a fix from its absence.

## The decisive test

Delete **real objects** I captured myself minutes earlier (`--capture-image`, exit 0), so the path
resolves and `delete_file_func` is definitely entered:

```text
CONTROL_v123   CAMLIBS=/tmp/camlibs-v123 (ptp2.so 62ce7140cd2b0cfc, no fix)
               target /store_00010001/DCIM/101_1202/K1II8874.JPG
               exit=1   *** Error (-6: 'Unsupported operation') ***
               vendor_mode_enabled_logged=1
               DeleteObject_0x100b_sent_after_vendor=0

CANDIDATE_v124 CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34 (ptp2.so 9ea52fc9072d0a3a, has fix)
               target /store_00010001/DCIM/101_1202/K1II8874.DNG
               exit=1   *** Error (-7: 'I/O problem') ***
               vendor_mode_enabled_logged=1
               DeleteObject_0x100b_sent_after_vendor=3
```

`GP_ERROR_NOT_SUPPORTED = -6` (`gphoto2-port-result.h:61`). Vendor mode was enabled in both runs.

## Three conclusions, separated deliberately

**1. The premise is CONFIRMED.** v123 returns `-6 Not supported` and sends **zero** `0x100b`. With
vendor mode active, the live `ptp_operation_issupported(PTP_OC_DeleteObject)` really does report
unsupported on this body, and the driver refuses to delete. Exactly what `a4d4ce0e4` describes.

**2. The fix works at the gate — first hardware demonstration.** v124 did not refuse. It sent
`PTP_OC 0x100b (Delete object) (0x101962aa,0x0)` three times. The pre-vendor capability fallback is
load-bearing on a live K-1 II, not just in the unit test.

**3. The delete still does not succeed.** From the debug log:

```text
6.735351 ptp_usb_sendreq  : Sending PTP_OC 0x100b (Delete object) (0x101962aa,0x0) request...
6.735659 ptp_usb_getresp  : Reading PTP_OC 0x100b (Delete object) response...
6.753354 ptp_usb_getresp [usb.c:506] : PTP_OC 0x100b receiving resp failed: PTP Access Denied (0x200f)
```

The camera rejects it with `PTP_ACCESS_DENIED (0x200f)`, and the driver retries three times before
surfacing `-7 GP_ERROR_IO`. So `a4d4ce0e4`'s claim that "the operation still works" is **not
supported by this observation**. The fix removes the driver-side refusal; it does not make deletion
succeed on this body in this state.

**Nothing was deleted from the camera** — `--list-files` still shows both `K1II8874` objects, and
the head's delivery files (`SP_0008/0009/0011.jpg`) are untouched.

## What 0x200f might mean — not established

I did not determine why the body denies the delete, and I am not going to guess in the release
record. Plausible candidates, all untested:

- The objects were captured by pgphoto's session; deleting them from a *different* PTP session may
  be denied by firmware.
- The handle was obtained via `--list-files` in the same process, so it is not obviously stale — but
  I did not verify the handle matched a live object at delete time.
- Firmware may deny deletes while vendor mode is active, or for DCIM files generally.

Distinguishing these needs a test that does not wedge the body, which the current rig cannot do
(see below). Until then: **the fix is verified to unblock the driver path, and the end-to-end delete
remains unverified.**

## The camera wedged again — same cause, second occurrence

Immediately after this A/B, `--probe` returned `model=none state=-2`, capture `-1002`, and
`/app/restart_gphoto` did not recover it. This is the second time a direct gphoto2 session has done
this; the first was the inconclusive bare-filename A/B.

The earlier power cycle did fix it: after the user powered the camera off and on, `--probe` returned
`state=1 storage=2` **and** a real capture passed (`PASS lifecycle=[1,4,0]`, `SP_0011.jpg`). So
power cycling is the confirmed recovery, and no remote method works.

**Guardrail, now twice-observed:** do not run gphoto2 directly against the head to test delete. It
wedges the K-1 II's PTP session every time, and only a physical power cycle recovers it. A
conclusive end-to-end delete test needs either a second camera or a way to drive
`gp_camera_delete_file` from inside pgphoto's own session.

## Impact on shipped artifacts

`docs/release-change-summary-v125-hardware-qualified-astro.json` — and therefore the built kit
`out/astro-v125-hardware-qualified` (summary SHA-256 `4c377c0d…`) — currently states the premise
"did NOT reproduce" and that the test was inconclusive. **That is now known to be false.** It needs
a further cut to correct, because the summary is hash-bound into the artifact and cannot be edited
in place. The same text also appears in `v124-flash-and-qualification-20261202.md` §3 and in the
commit message of `4ce985d3`; those are corrected here, but a pushed commit message stays as it was.

The binaries are unaffected either way — v124/v125 `ptp2.so` is `9ea52fc9`, which is the driver
that correctly sent `0x100b`.

## Reproduce

```bash
# camera must be healthy first: probe AND a real capture, not just the probe
python3 scripts/canary-probe.py --shot --expected-files 1

# stage v123's driver as the control (order matters: copy *.so first, then overwrite ptp2.so)
ssh root@192.168.0.1 'mkdir -p /tmp/camlibs-v123; cp /app/lib/stage2/libgphoto2/2.5.34/*.so /tmp/camlibs-v123/'
ssh root@192.168.0.1 'cat > /tmp/camlibs-v123/ptp2.so' < out/astro-v123-*/stage2-ondisk/libgphoto2/2.5.34/ptp2.so

# capture a disposable object, note its folder-qualified path, then delete it under each CAMLIBS
# and count 0x100b in the debug log -- that count is the discriminator, not the exit code
```
