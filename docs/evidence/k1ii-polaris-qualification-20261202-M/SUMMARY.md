# K-1 II Polaris qualification — 2026-12-02

## Result

The K-1 II is visible and usable through Polaris over the USB hub. The direct
Polaris path passed identity, all five valid control write/readback round trips,
live-view HTTP streaming, and two normal M-mode captures. It is not a full release
qualification because autofocus was not physically observed and Bulb was correctly
skipped by the unattended safety gate.

The earlier generic qualification result is not a camera capability verdict. Its
control probes used placeholder index `0`, and its capture probe sent a read-style
`264/-100` request that entered the Bulb-stop path. The documented normal capture
protocol passed immediately afterward.

## Device identity

- Firmware: `6.0.0.54.124;date:2026.12.02;`
- Camera: `manufacturer:ricoh imaging company, ltd.;model:pentax k-1 mark ii`
- Polaris USB: `25fb:0183 PENTAX K-1 Mark II`
- USB hub: `1a40:0101 USB2.0 HUB`
- USB path: `1-1.2`, interface `1-1.2:1.0`, driver `usbfs`
- Active camlib/iolib: `/app/lib/libgphoto2/2.5.27.1/ptp2.so` and
  `/app/lib/libgphoto2_port/0.12.0/usb1.so`
- pgphoto: PID `32117`, one USB fd, no restart lock, no quarantine

Full evidence archive:

```text
/tmp/k1ii-polaris-qualification-20261202-M/k1ii-polaris-full-evidence-20261202.tar.gz
SHA-256: da09ff2034da73326f9016f0f3078d17217ca2538077549be0b299ad3d770175
```

The archive contains the qualification bundle, final Mlog/Clog salvage, current
logs, dmesg, process maps, layer report, valid-settings evidence, exposure matrix,
and three hashed MJPEG frames.

## Results

### Configuration reads

Three rounds of the read-only configuration gate returned real lists for every
control, with no new admission refusals during the probe:

```text
ISO       13 options
WB        19 options
EV        32 options
Shutter   57 options
Aperture  23 options
```

The K-1 II EV list is therefore populated and writable; this differs from the
K-3 III observation.

### Valid control writes

One alternate value was written and then restored for every control. Every target
and restoration reached native readback:

```text
shutter   00-25 -> 00-20 -> 00-25
ISO       100   -> 200   -> 100
WB        auto  -> multi-auto -> auto
EV        5     -> 4.7   -> 5
aperture  f/16  -> f/14  -> f/16
```

This is the strongest current K-1 II control evidence. The valid-settings JSON
SHA-256 is `49d044df4d717969032d4765b8c79c7d210ab042c35af2f37e333029d3b9abb2`.

### Live-view

- Preview on acknowledgement: `state:1;ret:0;`
- MJPEG HTTP response: `200`
- Three JPEG frames received through port 8080: 8,409, 24,028 and 25,351 bytes
- Preview off acknowledgement: `state:0;ret:0;`
- Frame SHA-256 values are in `native-stream.json` in the archive

The literal K-1 II stage-2 marker was present in Clog:

```text
[stage2] K-1 II preview ret=0 elapsed_ms=1956 next_interval_s=2
```

### Normal capture

The exposure matrix used `264` subtype 4 with
`state:1;bulb:0;c:-1;`, after setting a one-second shutter. Both shots completed
with states `[1,4,0]` and emitted one JPEG:

```text
SP_0013.jpg  166864 bytes
SP_0014.jpg  177709 bytes
```

The camera reported `photoFormat:1`, so a JPEG-only output obligation was expected.
Both output files were observed on `/app/sd/normal`.

## Defects exposed by the test harness

1. `camera-qualification-round.py` WBS-04.6 sends `264` as a read-style
   `-100` request. Clog records `Pentax Bulb stop has no matching active start`
   and `captureImage ret -110`. This is a harness/protocol defect, not a K-1 II
   normal-capture failure. The correct subtype-4 normal request passed twice.
2. `k1ii-liveview-check.py` searches for `[stage2]` as an unescaped regular
   expression, so it reported zero K-1 II marker lines even though the literal
   marker was present. The HTTP stream probe independently received three frames.
3. The cumulative rotated Clog contains 110 admission-refusal lines and 2,135
   historical session-unhealthy lines. The two `0x02ff` preview failures and the
   long generation-3 owner hold are timestamped in the earlier K-3 III window;
   they must not be attributed to this K-1 II pass. The K-1 II window did show
   short generation-1 owner holds of roughly 3–4 seconds during the generic
   placeholder probes.

## Remaining gates

- Autofocus: code path was not physically qualified; it needs a mounted lens and
  human observation of focus movement.
- Bulb: not run; the safety gate requires `--with-bulb --i-am-present`.
- Layer report: `PASS=6 FAIL=0 UNKNOWN=2`. The unknowns are idle client
  connectivity and published `/api/link` snapshot; the direct 9090 control and
  8080 MJPEG tests passed.
- `Mlog_000026.log` remains unreadable with an SD-card I/O error and is excluded
  from the salvage set. All other selected rotated logs and current logs were
  captured.

## Routing

- Normal capture protocol and false-failure result: issues #279 and #305.
- Preview marker/probe correctness and K-1 II stream evidence: issue #147.
- Control round-trip evidence: issues #276, #277, #232 and #233.

