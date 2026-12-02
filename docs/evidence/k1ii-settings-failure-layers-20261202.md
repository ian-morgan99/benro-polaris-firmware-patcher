# Shutter/EV vs aperture on the K-1 II: three different failure layers

Date: 2026-12-02, rig `d13e86`, K-1 II, firmware `6.0.0.54.124`.
Supersedes my verbal claim earlier today that `-2110` came from a configType gate.

## Correction first: the `-2110` explanation I gave was wrong

I quoted `container/stage2_loader.c:379` — "`getLocalCameraParamInfo` accepts only configType ≤ 3,
7 and 8" — as the reason shutter and EV fail. That is refuted by measurement. The traced keys are:

| setting | wire code | configType key(s) | in accepted set {≤3,7,8}? |
|---|---|---|---|
| EV | 260 | **2** | yes |
| shutter | 261 | **3** | yes |
| aperture | 276 | **7 and 8** (two calls) | yes |

Every key is inside the accepted set, so that gate rejects none of them. I asserted a cause from a
source comment without checking the observed values against it.

## How to drive settings without the phone

The port map, verified with `netstat -tlnp`:

| port | process | role |
|---|---|---|
| **9090** | `polestar_app` | **the app's control channel** — settings live here |
| 8090 | `polaris-httpd` | WebUI |
| 8080 | `pgphoto.stage2` | preview/tether stream, single client |

Settings are driven over **9090**, so no phone and no disconnecting anything is required. My earlier
"disconnect the phone to free the 8080 slot" advice was wrong twice: the app does not use 8080, and
the phone is the only way to run the app anyway.

```python
s.connect(("192.168.0.1", 9090))
s.sendall(b"1&820&2&-100#")                      # handshake
s.sendall(b"1&823&2&app:openpolaris-agent;ver:1;#")
s.sendall(b"1&261&2&s:12;#")                     # set shutter
```

With `STAGE2_SET_TRACE=1` on pgphoto, each write logs at the loader boundary:

```text
[stage2] setCameraConfig key=3 value="12" ret=-1 tid=18632   # shutter s:12
[stage2] setCameraConfig key=7 value="9"  ret=-1 tid=18632   # aperture f:9
[stage2] setCameraConfig key=8 value="9"  ret=-1 tid=18632   # aperture f:9 (second call)
[stage2] setCameraConfig key=2 value="30" ret=-1 tid=18632   # EV ev:30
```

**Aperture issues two `setCameraConfig` calls per request; shutter and EV issue one.** Only
`camera_set_aperture[790]` logs its configType explicitly. That is a real structural difference, but
I cannot yet say it explains why aperture succeeds — see the caveat below.

## Per-setting outcomes across all rotated Mlogs

Counted from `code[N],val[...ret:X]` in `/app/sd/system/log/Mlog_*.log`:

| setting | code | `ret:0` | total | distribution |
|---|---|---|---|---|
| EV | 260 | **0** | 480 | `-1`×196, `-2`×128, `-6`×126, `-2110`×30 |
| shutter | 261 | **0** | 92 | `-1`×80, `-2110`×8, `-6`×4 |
| aperture | 276 | **18** | 44 | `0`×18, `-1`×18, `-2110`×8 |

Aperture is the only setting that ever succeeds. EV and shutter never do.

Codes 265/266 (ISO/WB) show `total=0` because they are GET-list responses carrying no `ret`; their
SET codes were not identified here, so this table says nothing about ISO/WB. The 21 Nov handover
recorded ISO and WB succeeding, so do not read "never succeeds" into them.

## Three distinct failure layers, not one

`-2110`, `-6` and `-1` are different layers, and conflating them is why this has stayed unresolved:

1. **`-2110`** — pgphoto rejects before any gphoto callback. Present for all three settings
   (EV 30, shutter 8, aperture 8). The `stage2_loader.c` comment says the branch after the idle
   check can return this with no PTP transaction issued; the observed ~1.0 s dwell matches.
2. **`-6` (`GP_ERROR_NOT_SUPPORTED`)** — returned by libgphoto2 itself. Shutter reaches the driver
   and gets `-6`; EV shows 126 `-6`s. This is the Pentax preflight gate in
   `camlibs/ptp2/config.c`: `_pentax_exposure_write_preflight` refuses when the body's live
   conditions lack the relevant capability bit (`Tv-changeable` for shutter, `AV-changeable` for
   aperture, `Sv`/`Xv` for ISO/flash).
3. **`-1`** — generic failure from deeper in the write or verification path.

So "aperture works, shutter doesn't" is not one bug. Aperture's writes pass the `AV-changeable`
preflight; shutter's are refused on `Tv-changeable`. That is consistent with the body being in a
mode where Tv is not user-changeable — which is exactly what the gate is designed to detect.

## Why I cannot prove it: the marker never reaches a log

v122 added `pentax_change_bit_name` precisely so a refusal names its bit:

```text
pentax-write: refusing write; body reports %s=no (exposure mode %u/%s, capability flags 0x%08x)
```

The string **is** in the shipped `ptp2.so`, but it appears **zero times** in any log. pgphoto has no
`GP_*`/debug env set (`tr '\0' '\n' < /proc/$PID/environ | grep -iE "DEBUG|GP_"` → nothing), so
`GP_LOG_E` output is discarded. The refusal is happening and being thrown away.

**This is the single cheapest unblock:** enable libgphoto2 logging in pgphoto's environment and one
shutter write will name the bit and print `capability flags 0x...` plus the exposure mode. That
converts the leading hypothesis into a measurement. I did not do it — changing pgphoto's env means
restarting it, which is what wedges the body (below), so it needs to be done on a healthy rig in one
pass.

## Rig state: wedged again, and my guardrail was misattributed

Sequence today: capture PASS at 17:44:17 (`SP_0012.jpg`) → I restarted pgphoto to arm the trace →
`state:-2` by 17:46:16. **No gphoto2 was involved.** So the wedge is not specific to running gphoto2
directly; a pgphoto restart against this body can also cause it. My earlier "don't run gphoto2
directly" guardrail was based on correlation, not causation.

Then my recovery attempt made it worse: unbinding/rebinding the USB host controllers brought the
camera back as **`25fb:0130` bound to `usb-storage`** instead of `25fb:0183` (PTP). The app now
reports `state:-5`. The camera is in mass-storage mode and pgphoto cannot use it.

Do not attempt further USB rebinds on this rig. A physical power cycle is the only confirmed
recovery, and it must be followed by a real capture — not just `--probe`, which returns healthy while
writes still fail.

## Next step, in order

1. Power-cycle the camera; confirm with a capture, not a probe.
2. Restart pgphoto once with libgphoto2 debug enabled **and** `STAGE2_SET_TRACE=1` together, so one
   restart covers both.
3. Drive EV/shutter/aperture over 9090 with distinct values (`ev:30`, `s:12`, `f:9`) and read the
   named refusal plus `capability flags`.
4. Only then decide whether this is a mode-dependent preflight (expected behaviour, needs a UI
   message) or a genuine gate bug.

## Reproduce

```bash
# settings without the phone
python3 -c 'import socket;s=socket.create_connection(("192.168.0.1",9090),timeout=10);s.sendall(b"1&820&2&-100#");import time;time.sleep(1);s.sendall(b"1&261&2&s:12;#");print(s.recv(4096))'

# per-setting outcomes
for c in 260 261 276; do
  echo -n "code $c ret:0="; grep -hoE "code\[$c\],val\[[^]]*ret:0;" /app/sd/system/log/Mlog_*.log | wc -l
done

# is the refusal marker capturable?
grep -c "pentax-write: refusing write" /app/sd/system/log/Clog_*.log   # 0 today
```
