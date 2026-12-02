# K-3 III on Polaris v122 — byte-level reconstruction, 2026-11-30

Layer **B** (exact packaged stack, K-3 Mark III on the head, OpenPolaris absent).
Source: `Mlog_000062.log` + `Clog_000062.log` (ANSI-stripped), raw bytes in
PrivateResearch (see [README.md](README.md)).

Verdict: **FAIL**. The camera path was dead before my first command ran.

> **This supersedes the first version of this file.** Two claims in it were
> wrong and are corrected below: the camera did **not** die at 20:08:29 (that
> line is in `Mlog_000054.log`, an earlier generation), and `SP_SET_SHUTTER
> FAIL` at 22:15:16 was **not** from `canary-probe.py`.

## Identity

| | |
|---|---|
| `/app/FwVer` | `6.0.0.54.122` (`astro-v122-config-name-fix-refusal-log-20261130`) |
| driver commit | `276ef74378e812237d3cbbaae86088c7387781bc` (= driver `main`) |
| patcher commit | `e572f7f6fc0db32090c103a0cf9bcde4a57e7c60` |
| route | `192.168.0.1 dev wlp8s0 src 192.168.0.4` (the gimbal) |
| uptime | 7814 s at 22:20 — **no reboot during the session** |
| boot | 20:10:41; `Mlog_000062.log` starts 20:10:25 |

`device-identity.py` exits 1 (components match `installed-with-astro-v117`
/`OBSERVED-NOT-PUBLISHED`; `.122` has no registry row).

## Timeline, from the bytes

| Time | Event | Evidence |
|---|---|---|
| 20:10:25 | `state:-5` — no camera | `Mlog_000062.log` first 286 |
| 20:49:51 | `sp_Gphoto_Init ret -105` ×5 | Clog |
| 20:52:36 | `checkGphotoTask[3315]: pgphoto is exit,reboot it` | Mlog |
| 20:53:02 | **K-1 Mark II** `state:1` | 286 |
| 21:34:53 | K-1 II gone, `state:0` | 286 |
| **21:36:28** | **K-3 III `state:1`, `sp_Gphoto_Init ret 0`** | 286 + Clog |
| 21:36:28:297 | **LAST good parameter reply** `code[265],val[RD:0;V:2;R:100,200,…]` | Mlog |
| 21:36→22:19 | 47 × `265` sent, **41 → `SP_sendMsg Fail; key[1003]`** | Mlog |
| 22:08:16:103 | my first probe: `265` → `SP_sendMsg Fail; key[1003]` | Mlog |
| 22:15:15:290 | `checkGphotoTask: pgphoto is exit,reboot it` | Mlog |
| 22:15:16:716 | `code[261] val[s:4;ret:-1;]` + `SP_SET_SHUTTER FAIL` | Mlog |
| 22:15:17:756 | `sp_Gphoto_Init ret -53`, `state:-53` | Clog + 286 |
| 22:15:36:445 | `ret -2` (`No iolibs found in '../lib/libgphoto2_port/0.12.0'`) | Clog |
| 22:17:25:947 | `checkGphotoTask: pgphoto is exit,reboot it` | Mlog |
| 22:17:43 | `ret -2` again; `restart_gphoto` OK | Clog + Mlog |

## Root cause: the camera→daemon reply channel is dead

`SP_sendMsg` is the daemon's **outbound** send to the app. `key[1003]` is the
camera→app message queue, created once at daemon start:

```
[22:15:35:441 INFO-]:ipc_msg_queue_create[50]:--- create msg queue success, key[1003], id[65538]
[22:15:35:441 INFO-]:ipc_msg_queue_create[50]:--- create msg queue success, key[1002], id[98307]
```

`SP_sendMsg[77]` = success (4317 ×), `SP_sendMsg[81]` = Fail (201 ×), and every
one of those 201 failures is `key[1003]`. The app-side queue `key[1004]` has
**231 successes and zero failures**. So the app→camera direction works and the
camera→app direction does not.

The request itself is received and dispatched, then nothing comes back:

```
[22:18:15:384 INFO-]:recv_ipc_msg[129]:------ recv_ipc_msg success; msg_id [65538] type[1],code[265],val[-100]
[spc_ipc_message_handler]     --- spc_ipc_message_handler --- type: 1 command: 265  data: -100   --_isInit 1
```

`--_isInit 1` means the daemon had a camera and still failed to produce a reply.

**This is why it is slow rather than merely broken.** The daemon never answers,
so every client blocks until its own timeout — 12 s and 45 s in my runs. A
settings screen therefore hangs instead of showing an error.

## The daemon is also crash-looping (aggravator, not the cause)

Four watchdog restarts in one log generation, each `pgphoto is exit,reboot it`.
One `restart_gphoto` **failed**:

```
[restart_gphoto] stopping pgphoto (PID 13076)
[restart_gphoto] pgphoto running (PID 13329)
[restart_gphoto] FAIL: expected pgphoto process exited or changed during readiness
```

PIDs churn 13076→13329→13554→9784→10454→11752→14216→15588→16221. Each restart
re-runs init, which fails again — the loop cannot recover because the camera
reply channel is the thing that is broken.

## Two corrections to my earlier report

1. **"Camera died at 20:08:29."** Wrong file. That line is in
   `Mlog_000054.log`, a *previous* log generation. In this session the K-3 III
   was healthy from **21:36:28** until **22:15:17**.
2. **"`SP_SET_SHUTTER FAIL` was my capture."** Wrong. My invocation was
   `canary-probe.py --shot --expected-files 1 --shot-timeout 45
   --no-file-check`, which never sends `261` (only `--shutter-index` /
   `--timed-seconds` do, `canary-probe.py:1165-1166`). The `261` at 22:15:16
   came from another client. My first capture attempt was at **22:14:36**, and
   it failed at preview-off (`291`, no reply) — before any shutter write.

## What I did change on the rig

I stopped pgphoto twice (`kill -TERM`, per the documented direct-CLI procedure)
and restarted it via `/app/restart_gphoto`. The `ret -2` / `No iolibs` lines at
22:15:36, 22:17:02 and 22:17:43 are from **my own `/app/bin/gphoto2`
invocations** (16 CLI banners in this Clog), not from the daemon's normal path.
The daemon's own failures are `-105` (20:49–20:50), `-53` (22:15:17 onward) and
the `key[1003]` send failures.

## Ownership

Direct CLI with the daemon stopped fails at the same lower-layer operation:

```
Pentax init stage OpenSession attempt 1, session 1, returned 0x02fa.
Pentax state is busy or unknown; refusing session close and USB reset.
ERROR: Could not capture image.  (-110: 'I/O in progress')
```

`0x02fa` is documented in our own camlib as the K-3 III response when a killed
appliance process leaves its PTP session resident
(`camlibs/ptp2/pentax-utils.c:25`); `pentax_recover_stale_session()`
(`camlibs/ptp2/library.c:11883`) refuses to close/reset because
`pentax_reconcile_reused_session()` cannot establish idle state. Direct FAIL +
packaged FAIL at the same operation = **candidate driver/session defect**, not a
Polaris-only symptom. Not claimed fixed.

## Aggravators (device-side, neither is the cause)

- **SD FAT corruption:** 975 × `fat_bmap_cluster: request beyond EOF` on
  `/app/sd` (62 GB, 11 % used — not capacity). The log directory is on that
  card, so an empty grep proves nothing.
- **Wi-Fi buffer exhaustion:** 479 × `Out of tdata_disc_grp` /
  `No more free tdata_psh_info`. Link still answers in 5–11 ms.

## Not proven

- Why the `key[1003]` queue stopped delivering after 21:36:28. The last good
  reply and the first failure are adjacent in time; the producer is vendor
  `spc_ipc_message_handler`, and no source for it is in our repos.
- Whether the crash-loop and the dead reply channel share a cause.
- Any fix. Nothing was built, flashed or hot-swapped.

## Reproduction

```bash
cd /home/ian/Documents/VSCodeProjects/BenroPolarisPatcher
scripts/polaris-bt-keepalive.sh &
python3 scripts/canary-probe.py --probe
python3 scripts/control-liveness.py           # healthy, ~0.01 s
python3 scripts/k1ii-latency.py --samples 5   # camera reads time out
scripts/pull-mlog-clog.sh root@192.168.0.1 out/evidence-<ts>
# strip ANSI before parsing (the logs carry ESC[..m prefixes):
sed -e 's/\x1b\[[0-9;]*m//g' out/evidence-<ts>/system-log/Mlog_000062.log > /tmp/m.log
grep -a "SP_sendMsg Fail; key\[1003\]" /tmp/m.log | wc -l
```

Raw evidence: **PrivateResearch only** —
`polaris-evidence/patcher-repo-raw-evidence/docs/evidence/k3iii-polaris-slow-flakey-20261130/`
(87 files, 60 MB, `SHA256SUMS` verified, credential-redacted).