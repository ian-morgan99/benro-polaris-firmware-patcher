# v123 capture/delivery qualification on hardware (2026-12-02)

Rig `d13e86`, installed `FwVer:6.0.0.54.123;date:2026.12.02;`, kit
`astro-v123-pc-used-leak-fix-20261202`, driver pin `b60d0e0a5`.
Camera: Pentax K-1 II (`25fb:0183`), `state=1 storage=2`.

## Why this was run

Two documents I committed earlier today asserted that **no exposure completes** on
this rig because the camera's SD card is full, and that therefore v123's `pc->used`
fix could never be observed. **Both statements were wrong.** The operator freed space
on 2026-12-01, and `docs/issue-capture-delivery-camera-busy.md` already records the
before/after A/B proving captures succeed after that. I had read the "before" column
as current state. Corrected here and in those two documents.

## Result: the pc->used fix is qualified on hardware

Two consecutive captures, one session, **no `gp_camera_init` between them**:

```text
[pentax] capture=1 boundary=preconditions-return ptp=0x2001 size=576
[pentax] capture=1 boundary=initiate-enter focus=2 companions=1
[pentax] capture=1 boundary=initiate-return ptp=0x2001
[stage2] extra-capture count=1 primary delivered but 1 companion(s) ... were NOT requested
[stage2] extra-capture[0] folder=/ name=K1II8868.DNG
[14:20:53:126]:captureImage ret 0  p:  ./K1II8868.JPG ;

[pentax] capture=2 boundary=preconditions-return ptp=0x2001 size=576
[pentax] capture=2 boundary=initiate-return ptp=0x2001
----captureImage ret 0  p:  ./K1II8869.JPG ;
```

`grep -cE "gp_camera_init ret|camera-state|restart"` over the log span between
capture=1 and capture=2 returns **0**.

### Why that is the proof, not just a green result

`CHECK_INIT` (libgphoto2/gphoto2-camera.c:196-198) returns `GP_ERROR_CAMERA_BUSY`
whenever `pc->used` is non-zero. The counter has no owner field and no reset path
short of re-init. So a second successful capture on the *same* Camera object is only
possible if the first one released the counter.

The leaking function ran after both captures — `extra-capture count=1` appears twice,
which is `stage2_report_extra_capture_files()` calling
`gp_camera_get_extra_capture_files()`, the exact call that leaked `pc->used` before
`b60d0e0a5`. Before the fix, capture 2 would have returned `-110`.

### Delivery is real, not a zero-byte success

```text
-rwxr-xr-x 1 root root 367770 Dec  2 14:20 /app/sd/normal/SP_0005.jpg
-rwxr-xr-x 1 root root 351914 Dec  2 14:25 /app/sd/normal/SP_0006.jpg
od -An -tx1 -N3 SP_0005.jpg  ->  ff d8 ff
```

`/app/sd/normal` was empty before the test (count=0). The app received
`773@type:1;path:/app/sd/normal/SP_0006.jpg;size:351914`.

### No CAMERA_BUSY today

Every `captureImage ret -110` on this rig is in log files last written
**2026-12-01** (`Clog_000003..000014`, plus one line at 20:36 in `Clog_000016`).
Today's file `Clog_000020.log` contains no `-110`.

## Corrections to earlier claims

| claim I made | actual |
|---|---|
| "the K-1 II rejects InitiateCapture with 0x200c, no exposure completes" | `0x200c` was the **card-full** case, fixed by the operator on 2026-12-01. Today: `ptp=0x2001` accepted, files produced. |
| "v123's pc->used fix is unqualified and cannot be observed" | Qualified above: two captures, same object, no re-init, both `ret 0`. |
| "`--expected-files 2`" | Wrong expectation, not a defect. pgphoto never calls `gp_camera_get_extra_capture_files` (issue #362), so only the primary is delivered to the head. The DNG exists on the camera and is reported by the loader, but is not transferred. With `--expected-files 1` the probe reports **PASS lifecycle=[1, 4, 0]**. |

The `-115` returns at 00:49, 09:46, 10:19 and 10:22 today all pair with
`boundary=initiate-return ptp=0x200c` — those were genuine store-full moments earlier
today, before the state I measured at 14:20. The card condition is intermittent, so a
qualification run should re-check `boundary=initiate-return` rather than assume.

## Still not qualified

- **The #170 delete fallback.** There is no app-level delete opcode — code 258/259/260/
  261/262/264/268/276 are iso/wb/ev/shutter/mode/capture/shutter-list/aperture, so
  `delete_file_func` is not reachable from the 9090 protocol. A gphoto2 call while pgphoto
  runs returns `-53`; stopping pgphoto does let a CLI client in, but the A/B run against it
  was inconclusive and wedged the body — see `v124-flash-and-qualification-20261202.md` §3–4.
  **Still unverified on hardware**; evidence is unit-test/mutation only.
- **v124 itself.** Everything above is v123 (`b60d0e0a5`). v124 was flashed later the same
  day and its capture path qualified independently — see `v124-flash-and-qualification-20261202.md`.
- Five of the six new fixes are in `camlibs/pentax`, which this body does not load.

## Reproduce

```bash
# rig must be reachable at 192.168.0.1 with local bind 192.168.0.4
python3 scripts/canary-probe.py --probe                       # camera state, no capture
python3 scripts/canary-probe.py --shot --expected-files 1 \
        --result-json out/v123-capture-qualification.json     # PASS lifecycle=[1,4,0]

# driver-side verdict + proof of no re-init between captures
ssh root@192.168.0.1 'grep -hE "captureImage ret|boundary=initiate-return" \
   /app/sd/system/log/Clog_* | tail'
```
