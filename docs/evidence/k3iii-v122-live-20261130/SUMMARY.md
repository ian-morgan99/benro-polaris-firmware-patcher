# K-3 III on v122 — live test session, 2026-11-30 (camera detached mid-session)

Head `root@192.168.0.1` running `FwVer:6.0.0.54.122;date:2026.11.30;`, kit
`astro-v122-config-name-fix-refusal-log-20261130`. Host joined to AP `polaris_d13e86` on `wlp8s0`
(`192.168.0.4`). Keepalive `scripts/polaris-bt-keepalive.sh` running throughout.

## Camera visibility timeline (this is the answer to "is it still visible?")

| time | state | evidence |
|---|---|---|
| 21:43 | **present** | `/sys/bus/usb/devices/1-1.2/product` → `PENTAX K-3 Mark III`; code 286 answered `model:pentax k-3 mark iii;state:1;storage:2;photoFormat:2` |
| 22:06, 22:14 | present | same 286 reply on both probes |
| 22:23 | **gone** | no Pentax entry under `/sys/bus/usb/devices/*/product`; `PREVIEW before=state:0` |

No kernel disconnect line for `1-1.2` in the captured `dmesg.txt`, and no
`camera_usb_supervisor.log` was present to read a transition from, so the exact detach moment and
cause are not established. The camera is not currently claimable by anything.

## The one machine-evidenced failure: command 268 never answers

`scripts/run-qualification-round.sh` aborted at STEP 0:
`ABORT: could not read the live shutter list. Applicability cannot be evaluated.` (exit 1). That is
the runner behaving as designed — it refuses to guess applicability rather than silently skipping
cases (#203).

Running the documented probe directly (`scripts/canary-probe.py --list-shutters`) shows why:

```
TX 1&268&2&-100#          <- shutter list request
RX 778@capacity:82;charge:1;#
RX 775@status:1;totalspace:60889;freespace:54203;usespace:6686;#
RX 517@yaw:...;pitch:...;roll:...;#
RX 286@manufacturer:ricoh imaging company, ltd.;model:pentax k-3 mark iii;state:1;...#
RX 292@state:1;#
RX 284@mode:1;state:0;#
RX 820@ret:-1;#
... then FAIL TimeoutError: timed out
```

Every command sent was answered **except 268**. The socket is healthy, the camera is identified,
storage and battery report, and the session then times out waiting on the shutter list alone.

Known-good for the same body, `docs/evidence/15b-candidate/validation-20261001/canary-shot-success.log`:

```
RX 268@RD:0;V:9;R:1/8000,1/6400,...,25s,30s;#      (51 slots, answered immediately)
```

So on v104-era firmware the K-3 III's shutter list came back instantly with 51 slots. On v122 it
never comes back. That single fault is sufficient to explain the reported symptoms: no shutter list
means nothing to populate, nothing to select, and nothing to write — which reads to the user as
"shutter speed doesn't stick", "EV not populated", "ISO values are not the full set".

**Not established:** that 268 is the cause of the aperture, AF/MF and liveview symptoms. Those may
share it or be separate. No capture was attempted, so nothing here qualifies or refutes capture.

## What the v122 refusal-attribution log did and did not show

The new line `pentax-write: refusing write; body reports %s=no` appears **zero** times across three
captured bundles (all rotated `Clog_*`, `Mlog_*`, `dmesg.txt`). That is consistent with the user's
"it is currently connected, so not refusing", but it is **not** proof of absence:

- `grep -c ptp2|GP_LOG` over `Clog-current.txt` = **0**, and 0 over `dmesg.txt`. No libgphoto2 driver
  output reaches either sink at all on this build.
- The boot hook logs `console loglevel -> 1 (driver log flood no longer blocks on the serial port)`,
  which is a plausible reason driver output is suppressed.

So "no refusal line" cannot distinguish *did not refuse* from *refused but did not log*. The
attribution added in v122 is currently unverifiable on this device until driver logging is routed
somewhere readable. That is worth fixing before the next camera session, because the whole point of
that change was to name which capability bit a write was refused on.

## Battery

Head battery `capacity:87` at 22:14 → `capacity:82` at 22:23 — about 5% in 9 minutes with liveview
running. Liveview was confirmed ON during the probes (`RX 292@state:1`) and is now OFF
(`PREVIEW before=state:0`, stop ack `state:0;ret:0`). Persistent live view, not captures, is what
drains it.

## Corrections to my own errors this session, recorded rather than dropped

1. I ran `--probe --list-shutters` together and concluded the shutter list was unreadable from that
   output. `--probe` returns at line 1087 **before** the `list_shutters` block, so no
   `SHUTTERS_JSON` could ever be printed. Re-running `--list-shutters` alone reproduced the real
   timeout. The conclusion happened to be right; the evidence for it was not.
2. I read `RX 820@ret:-1` as a shutter-list failure. Code 820 is **authenticate**; `ret:-1` with no
   `needed:1` is not an error. The shutter list is code 268.
3. I called `/api/astro/limits` "the camera settings source" and claimed it confirmed the empty-list
   symptom. It is **gimbal travel limits** (`released:false`). Retracted; no symptom was confirmed
   there.
4. `scripts/liveview-off.py` initially sent 292 and waited for a reply. 292 is not answered on
   request — it only arrives in the periodic push stream — so it timed out before sending the stop.
   Fixed to drain frames until a 292 appears.

## Artifacts

- `offload/`  — 21:43 bundle (camera present, liveview on)
- `offload2/` — 22:10 bundle (after probe runs)
- `offload3/` — 22:27 bundle (camera gone, liveview off)
Each contains `meta.txt`, `dmesg.txt`, `system-log/` (all rotated Clog/Mlog/error/access),
`sd-root-listing`, `stage2-crash.log`, `pgphoto-maps.txt`. Captured with the documented
`scripts/pull-mlog-clog.sh`, which verifies it is talking to the gimbal and not the home router.

## Not claimed

No capture was attempted and no shutter was fired. No config write was made. Nothing here is a
capture pass, an exposure pass, or a qualification result. The qualification round produced **no
result at all** — it aborted before any case ran.
