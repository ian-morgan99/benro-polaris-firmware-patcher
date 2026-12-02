# K-1 II hardware qualification — 2026-12-02

Status: partial hardware evidence on installed v122; no fix qualification.

## Installed identity

- `FwVer:6.0.0.54.122;date:2026.11.30;`
- `build_id=astro-v122-config-name-fix-refusal-log-20261130`
- libgphoto2 commit `276ef74378e812237d3cbbaae86088c7387781bc`
- patcher commit `e572f7f6fc0db32090c103a0cf9bcde4a57e7c60`
- `device-identity.py --expect-release 6.0.0.54.122`: refused because v122 is absent from the registry
- K-1 II USB: `25fb:0183`

## Commands

```text
python3 scripts/camera-qualification-round.py --host 192.168.0.1 --ssh-host root@192.168.0.1 --outdir /tmp/k1ii-hardware-qualification-20261202
python3 scripts/canary-probe.py --host 192.168.0.1 --bind 192.168.0.4 --shot --expected-files 1 --expected-sw 6.0.0.54.122 --ssh-host root@192.168.0.1 --output-dir /app/sd/normal --shot-timeout 180 --file-check-wait 90 --result-json /tmp/k1ii-single-shot-20261202.json
```

The qualification bundle is `camera-qualification-20261202-004757.tar.gz`.

## Results

- Readiness/process: `DEVICE_VERIFIED`; camera state `1`, one active Stage-2 pgphoto owner, 9090/8080 present.
- Preview off: `DEVICE_VERIFIED`; state became `0`, no new preview frames in five seconds.
- Control writes: `FAIL`; ISO acknowledged but had no readback, EV returned `-6`/`-2110`, shutter returned `-1`.
- Whole-window reapply: `UNKNOWN`; readback was unavailable.
- Autofocus: `CODE_COMPLETE_UNVERIFIED`; no physical lens observation was performed.
- Single capture: `FAIL` on the installed v122 path; camera returned PTP `0x200c` Store Full, mapped to lifecycle `state:-115`; no exposure or output file was accepted.
- Bulb/cancel: `BLOCKED`; not run after the safe capture failure.

## Existing persisted v122 evidence

Earlier successful K-1 II captures on the same installed stack show:

```text
[pentax] initiate-return ptp=0x2001
[stage2] extra-capture count=1 ... name=K1II8862.DNG
captureImageEvent ... Path:K1II8862.JPG
captureImage ret -110
```

This hardware evidence reproduces the companion/delivery failure impact, but it does not qualify the driver fixes because they were not installed in v122.

## Qualification boundary

- `hardware-qualified`: none of the new fixes.
- `device-installed` evidence: v122 only.
- The current source fixes remain unqualified until a registered candidate containing them is installed and the same K-1 II matrix is repeated.
