# Real-world testing on v126 — why my harness said PASS and the rig said broken

Date: 2026-12-03. Device `astro-v126-af-attribution-20261203`, FwVer 6.0.0.54.126,
K-1 Mark II (`25fb:0183`) attached to the Polaris.

Operator report:

> AF did not seem to work. MF does work but very sluggish. Liveview takes 11s to come
> through then we get 'camera connected' a few seconds later, screen black then pause.
> Shutter speed change stuck after 2-3 attempts. Aperture does not stick. ISO did stick
> after 2-3 attempts. Shutter release did take place, but camera failed.

My harness reported **8/8 PASS** minutes before this. Both are true. The harness was
measuring the wrong thing.

## Why the log analysis needed care first

Two traps had to be cleared before any of the numbers below mean anything:

1. **The device clock jumped mid-file.** `error_000034.log` records
   `warning: clock jumped 49500115 secs` at device time `17:31:51`, which becomes
   `2026-12-03 15:33:46`. So one log file contains two epochs. Anything timestamped
   `14:xx`–`17:xx` is *before* the jump (my harness runs); anything `15:33:46` onward is
   *after* (the operator's session). Sorting by mtime or reading "newest first" silently
   mixes them. The boundary is line 19600 of Mlog_000034 and line 3641 of Clog_000034,
   found by detecting where timestamps go backwards.
2. **The logs are ANSI-coloured.** `grep "^\[15:3"` matched nothing because every line
   starts with `\x1b[m`. My first pass concluded the operator window was empty. It is not;
   4398 lines were there all along. Both files were stripped with
   `sed -r 's/\x1b\[[0-9;]*[a-zA-Z]//g'` before analysis.

`pull-mlog-clog.sh` also failed here (`tar: read error: Input/output error`) because of
corrupt directory entries — see the SD finding below. Logs were pulled per-file with `cat`.

## The single root cause: our own camera gate starves everything

`container/stage2_loader.c` `native_claim_from()` gates every native camera call through
`stage2_camera_claim()`. In the operator's window there are **46 refusals**; in my harness
window, 3.

```
[stage2] camera admission refused: site=102ff0 kind=0 owner_site=100540
         last_owner_kind=2 generation=1 camera_present=1 budget=500
         tid=1391 owner_tid=2673 depth=1 held_ms=2838 stolen=0 t=15:38:02
```

Decoded against `container/stage2_policy.h:32`:

| Field | Value | Meaning |
|---|---|---|
| `kind=0` | `STAGE2_CAMERA_CONTROL` | the AF request being refused |
| `last_owner_kind=2` | `STAGE2_CAMERA_CONFIG` | held by a config **read** |
| `owner_site=100540` | `STAGE2_CONFIG_WAIT_RETURN` | `getCameraConfig`'s waitCameraIdle return |
| `budget=500` | caller's wait budget | AF waits 500 ms then gives up |
| `held_ms` median 2838, max 4693 | actual hold | 5.7x longer than the budget |
| `stolen=0` | lease never breached | steal threshold is `lease_ms`=120000 |

The mismatch is structural: a config read holds the camera for **~3–4.7 s**, AF is allowed
to wait **500 ms**, and the only escape (steal) fires at **120 s**. So a legitimate,
non-wedged config read reliably starves AF. `held_ms` never reaches the steal threshold, so
the gate cannot rescue itself.

Refusal breakdown by site in the operator's window:

```
28  site=100540 kind=2   (CONFIG refused by CONFIG)
11  site=100540 kind=3   (SET refused by CONFIG)   <- shutter/ISO/aperture/EV/WB
 6  site=102ff0 kind=0   (AF refused by CONFIG)    <- AF dead
 1  site=102cd4 kind=0   (AF refused by CONFIG)
```

## Symptom by symptom

### AF did not work — confirmed, and it never reached the camera
In the operator's window there are 4 `camera_autoFocus_enable 1` calls (and 56 `enable 0`
disables, 60 lines in total). **Zero** `Pentax autofocus drive:` lines — my v126 instrumentation
proves the camlib was never entered. For comparison, in my own harness window (before the clock
jump) there were 40 enable calls and 40 drive lines — a clean 1:1, AF drove every time.

The Mlog reply frame is written twice per event, so 4 attempts appear as 8 lines of
`code[262],val[mod:0;f:0;ret:-1]`. There are 7 CONTROL refusals in total (`site=102ff0` x6,
`site=102cd4` x1); the surplus over the 4 AF attempts is other CONTROL operations, so the
mapping is "every AF attempt was refused", not "every CONTROL refusal was an AF attempt".

Every one of the 4 AF attempts correlates with a gate refusal, to the second (timestamps shown
once, not per duplicate line):

| AF `ret:-1` (Mlog) | gate refusal `kind=0` (Clog) |
|---|---|
| 15:34:04 | 15:34:02 |
| 15:37:59 | 15:37:55 |
| 15:38:05 | 15:38:05 |
| 15:38:11 | 15:38:11 |

`stage2_loader.c` documents that a refusal returns `-1` to pgphoto's `waitCameraIdle`, never
a gphoto code. So `ret:-1` is our gate, not the body. AF was **accepted by pgphoto and then
starved by us** — which is exactly what "AF did not seem to work" looks like from the UI: no
error, no focus.

### Settings not sticking — same gate, different site
Every `-2110` is immediately preceded by a gate refusal at `site=100540 kind=3`:

```
[stage2] camera admission refused: site=100540 kind=3 ... budget=500
setCameraConfig configType 3 value: 19 ret -2110     <- shutter
[stage2] camera admission refused: site=100540 kind=3 ... budget=500
setCameraConfig configType 7 value: 19 ret -2110     <- ISO
[stage2] camera admission refused: site=100540 kind=3 ... budget=500
camera_set_aperture configType 8 value: 19 ret -2110 <- aperture
```

Tally in the operator's window — matches "stuck after 2-3 attempts" precisely:

| Setting | OK | FAIL |
|---|---|---|
| SHUTTER | 1 | 1 |
| ISO | 1 | 1 |
| FNUM (aperture) | 0 | 3 |
| EV | 0 | 2 |
| WB | 0 | 1 |

Aperture never succeeded once. "Did stick after 2-3 attempts" is the retry loop eventually
winning a race against the config read, not the setting being applied on the first try.

### MF sluggish — confirmed, and it is a stampede
`code[262],val[mod:1;f:6]` appears **162 times in 18 seconds** (15:34:13→15:34:31), median
gap 0 s. That is not the operator turning a dial; it is the app polling MF at ~9 Hz. 6 of
those sends failed outright (`SP_sendMsg Fail; code[262],val[mod:1;f:6]`). Each one contends
for the same gate, so MF both feels sluggish and adds to the congestion that starves AF.

### Liveview 11 s + black screen — two separate causes
- **Black screen**: lighttpd (port 80, the vendor UI) hard-restarted at `15:33:46` —
  `server.c.256 warning: clock jumped 49500115 secs` → `attempting graceful restart`. The
  operator's session began seconds later. A web UI restarting underneath a connected client
  is the direct explanation for black screen followed by 'camera connected' re-appearing.
- **11 s delay**: preview itself is fast — `get-frame returned 0x2001 (24094 bytes, 1
  attempts, 2 ms)`, `K-1 II preview ret=0 elapsed_ms=3`. The latency is not frame capture; it
  is session setup plus one `preview: unknown error class (ret=-102)` and the app's own
  `next_interval_s=2` polling. Note `code[292]` telemetry is a **30 s heartbeat**, so
  "camera connected" appearing seconds after the image is expected, not a fault.

### Shutter release happened but camera failed — cause is the image format, not the file
```
15:37:22 code[282],val[format:0]  -> ERROR camera format no include jpg
15:37:24 state:1 focus:-1000 path:/app/sd/normal/SP_0028.jpg
15:37:26 state:1 /app/sd/normal/SP_0028.jpg
15:37:34 state:4 K1II8890.JPG
15:37:40 state:2 -> state:3 -> state:5 (empty path) -> state:0
```
`SP_0028.jpg` is on the card: 369,096 bytes, `ffd8`…`ffd9` (valid JPEG SOI/EOI), reads back
at 36.9 MB/s. So the shutter did fire and a valid file did land.

The failure is upstream of the write. Two seconds before the capture, the body reported its
image format as `format:0` and pgphoto logged `ERROR camera format no include jpg`
(`SP_MsgFromCameraProc[1464]`). pgphoto derives an `SP_%04d.jpg` output path and expects the
camera to produce JPEG; a format that does not advertise JPEG makes the request inconsistent
with what pgphoto will accept, which is what surfaces as "camera failed" even though the
exposure happened. Note `focus:-1000` on the request — AF was not applied to this frame either.

**Correction to an earlier reading of this sequence.** I first reported `state:5` with an
empty path as a failed handoff. It is not: the identical `state:2 -> state:3 -> state:5("") ->
state:0` tail also occurs for `SP_0027.jpg`, which passed `canary-two-shot.py` and is a valid
JPEG. `state:5` with an empty path is normal lifecycle, not an error marker. The format:0
error is the actual cause.

## Independent finding: the SD card's FAT is corrupt
```
FAT-fs (mmcblk0p1): error, fat_bmap_cluster: request beyond EOF (i_pos 6733462)   x1364
/dev/mmcblk0p1 on /app/sd type vfat (... errors=continue)
```
1364 identical errors at one cluster, **zero** hardware I/O or sector errors — filesystem
corruption, not a dying card. `errors=continue` means writes fail silently and keep going.
This is what broke `pull-mlog-clog.sh`, forcing per-file `cat` instead of a tar stream.

It also cost evidence: `Clog_000035..38` do not exist — `Clog_000034.log` is the live log and
never rotated. The first pull captured only ~6 minutes of the operator's session, so the
AF finding was re-verified against a full re-pull (702,746 bytes): still 40 `autofocus drive`
lines total, all before line 3641, i.e. zero in the operator's window. The conclusion holds on
the complete log.

## Why my harness passed — and why it would pass again
`af-iteration-harness.py:362`:
```python
rec["status"] = "PASS"
rec["reason"] = f"AF accepted this iteration (control ret={ctl_ret})"
```
It passes on the **control** leg's `ret`, not on AF having driven anything. It never checks
`af_attempt_count_in_clog`, which is the field that would have caught this — and it already
collects it. In my window that count was 40; in the operator's, 0.
The harness also runs AF in isolation with no liveview and no concurrent config polling, so
it never creates the contention that starves AF. It tests AF on an idle camera; the operator
uses AF while the UI polls config continuously. That difference is the entire bug.

**This is the same class of error as #359** — a guard that reports GREEN while asserting the
wrong thing. Fixing the harness is not optional; without it every future AF build will
"pass" while AF is dead.

## Correct PASS criteria
1. `af_attempt_count_in_clog > 0` — the camlib was actually entered. Non-negotiable.
2. `ret:0` on the AF leg, not the control leg.
3. `stage2_af_refusals_in_delta == 0`.
4. Run under realistic contention: liveview active and config polling concurrent.
5. Distinguish "AF accepted" from "AF focused" — acceptance without a drive is a FAIL.

## Candidate fixes (not yet implemented)
- Raise the AF wait budget above the observed config hold (500 ms → ≥5 s), or make AF
  priority-preempt a CONFIG lease rather than only a wedged one.
- Reduce the CONFIG read hold: ~3–4.7 s for a config read looks like the real anomaly. If
  `getCameraConfig` at `site=100540` is holding across an operation that does not need the
  camera, that is the defect to fix at source.
- MF polling at ~9 Hz should be rate-limited or coalesced.
- fsck/reformat the SD card before further capture qualification.
