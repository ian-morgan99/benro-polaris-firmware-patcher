# K-1 II on v122 — findings, 2026-12-01

Layer **B** (packaged stack, K-1 II on the head, OpenPolaris absent).
Build: `astro-v122-config-name-fix-refusal-log-20261130`, `FwVer:6.0.0.54.122;date:2026.11.30;`
Driver pin `276ef74378e812237d3cbbaae86088c7387781bc`, patcher `e572f7f6fc0db32090c103a0cf9bcde4a57e7c60`.
Camera: `pentax k-1 mark ii`, USB `25fb:0183` at hub port `1-1.2`, serial 7371227, `state:1`.
Round bundle: `round/camera-qualification-20261201-125109.tar.gz`
Summary: `DEVICE_VERIFIED 2, FAIL 1, UNKNOWN 2, CODE_COMPLETE_UNVERIFIED 2, BLOCKED 1`

Runtime provenance verified before any camera command: pgphoto pid 248 maps
`/app/lib/stage2/{libgphoto2.so.6,libgphoto2_port.so.12,libpolaris_stage2.so,pgphoto.stage2ondisk}`;
both core copies identical (`e3f295b3…`), both port copies identical (`230b6fbc…`);
shipped `ptp2.so` md5 `19dc0f34062d95e2956dc3df337c4cf9`. One camera owner only.

---

## 1. #369 / #389 config-read fix — **hardware-qualified, and better than predicted**

The headline change in v122 (`9877ed72b`) is confirmed working on a physical body.

| measurement | pre-fix (v118/v121 evidence) | v122 now |
|---|---|---|
| `getCameraConfig` outcomes | mixed, section-qualified escalated to full tree walk | **484 calls, all `ret 0`, zero failures** |
| spacing between consecutive config reads | ~8.27 s for a section-qualified read (63 ops) | **p50 = 1 ms, p90 = 4 ms, max = 4 ms** (n=381) |
| parameter list probe | — | `VERDICT: every parameter code answered with a real value list` |

All five parameter codes returned real lists on three consecutive passes:
`265 iso V=0/13`, `266 white-balance V=0/19`, `267 exposure-compensation V=15/32`,
`268 shutter-speed V=0/57`, `275 aperture V=21/23`.

This is the first time #369/#389 has been **hardware-qualified**. It was previously
`logic-tested` (`check-config-name-fix.py`) and `device-installed` (digest match) only.

**Correction to my own earlier reading.** The Phase 0 config-gate run reported
"15 parameter read(s) served the -1 sentinel". That was taken with **no camera on the
bus** (`canary state:-5`). It is a no-camera artifact, not a v122 defect. Re-run after
attach, it passes cleanly. Recorded so nobody re-reads it as a regression.

The ~2.0 s per-process vendor-mode floor from the 2026-11-27 measurement is a separate
matter and is not what these 1–4 ms gaps measure — those are consecutive reads inside
one already-open session, which is exactly the session-reuse lever that finding named.

## 2. Shutter cannot be changed (#235) — reproduced, with a new attribution

User symptom confirmed at the protocol level. From `Mlog_000003.log`, code 261:

| request | responses |
|---|---|
| `s:1` | **`ret:-1` × 26** (plus 13 bare) |
| `s:21` | `ret:-2110` × 2 |
| `s:11` | `ret:-6` × 2 |

Three distinct failure codes for one control. `s:1` → `-1` is the dominant path and it
is what Benro Connect hits when the user drags the shutter dial.

**The v122 refusal-attribution line never fired.** `pentax-write: refusing write; body
reports %s=no …` is present in the shipped bytes — confirmed by `strings` on
`/app/lib/stage2/libgphoto2/2.5.34/ptp2.so` (md5 `19dc0f34…`) — and emitted **zero** times.
Also zero: `SP_SET_SHUTTER FAIL`, and `[stage2] config: refusing`.

That is the significant result: **the shutter write never reaches our camlib.** The
refusal happens upstream of `gp_camera_set_config`, so #235 is not a camlib capability-gate
problem. v122's attribution cannot help with it, and no amount of camlib logging will.

Where it does fail — `pgphoto.stage2ondisk` produces its own error before calling gphoto:

```text
*** Error ***
Choice  not found within list of choices.
[..]:deal_camera_control_handler[2856]:----camera_control_handler command 31  info iso= ret -2
[..]:setCameraConfigWithCommand[754]:----setCameraConfig configType 0  value:  ret -2
[..]:send_ipc_msg_retry[80]:------SP_sendMsg success; id[98307] type[1],code[258],val[-100ret:-2;]
```

Counts: `configType 0 value:<EMPTY> ret -2` × 60, `configType 2 … ret -2` × 33,
`configType 2 … ret -2110` × 2.

The empty field is **real, not a log artifact**: the format string in
`pgphoto.stage2ondisk` is `----setCameraConfig configType %d  value: %s ret %d `, so `%s`
received an empty string. `info iso=` confirms the value was already empty on arrival at
the handler.

Ownership, stated carefully: the string `not found within list of choices` exists in
`pgphoto.stage2ondisk` (1 hit) and **not** in `/app/lib/stage2/libgphoto2.so.6`, not in our
driver tree at `276ef7437`, and not in any source `find-authoritative-source.py` covers.
So the *error* is vendor-produced, but the empty value arriving at the handler is the thing
to chase — pgphoto resolves a widget value by name and gets nothing back, which is the same
shape as the #359 AF bug (`_find_widget_by_name` → not found → generic error). **Do not**
record this as "vendor limitation" on the strength of that string alone.

## 3. Live view: production stops entirely when no client consumes it

`Pentax preview stage get-frame returned 0x2001 (~30 KB, 1 attempt, 2–10 ms)` — 316 frames
total, but **zero in a 60-second window** with no consumer attached. Verified not log
rotation: `Clog_000003.log` is still the newest file and grew 0 bytes in that window.

`Pentax preview stage start-PC-LV returned 0x2001` appears **exactly once** in the whole
log (`grep -an` → line 16446). After the last `connected:0` event, frames produced = **0**.

So live view is started once and never restarted; frame production is demand-driven and
stops when the consumer goes away. This is consistent with #376 (WebUI never sends code 291)
and #374 (~0.08 FPS).

**The 13 s / 16 s lag the operator sees is not explained by frame production**, because
production is 2–10 ms per frame when it runs. A growing, non-fixed lag points to a queue
that is never drained on reconnect — frames accumulate while the client is gone and are
delivered in order. That is a hypothesis, **not proven here**: measuring it needs a client
actually attached while I timestamp delivered frames against camera time.

## 4. The "flapping" is not USB — and my first reading of it was wrong

**Correction.** I initially read `camera_connected_to_app connected:1` at 12:27:30 followed
by `usb_disconnect` at 12:27:35 as a 4.5 s camera drop. That was wrong on two counts:

- those lines came from **`Mlog_000002.log`, an earlier generation**, not the current file;
- the kernel shows **no USB disconnect this boot at all**. `dmesg | grep -iE "usb 1-1.2|
  disconnect|new high-speed"` returns exactly one attach:
  ```text
  usb 1-1.2: new high-speed USB device number 3 using xhci-hcd
  usb 1-1.2: New USB device found, idVendor=25fb, idProduct=0183
  usb 1-1.2: Product: PENTAX K-1 Mark II   SerialNumber: 7371227
  ```
  One attach, zero disconnects. The camera has been continuously present on the bus.

What actually churns: `camera_connected_to_app` fires **255 times** in `Clog_000003.log` —
242 × `connected:1`, 12 × `connected:0`. It arrives in near-simultaneous pairs ~0.5 s apart
(e.g. 12:33:19.683 and 12:33:20.226), roughly every 10–20 s, and the 12 `connected:0`
events are usually immediately followed by `connected:1` within 200–600 ms — including one
triple at 12:31:41.639 / .827 / .828 where `0` and `1` interleave in the same millisecond.

So the app's "camera connected" toast is driven by a **software re-announce**, not a
physical disconnect. Producer: `pgphoto.stage2ondisk` (4 string hits; absent from
`polestar_app`, `/app/bin/pgphoto` and `libpolaris_stage2.so`).

`find-authoritative-source.py camera_connected_to_app` returns **NO SOURCE MATCHED** across
all eight roots, with no root reported MISSING. Per evidence discipline, the producer is
therefore *identified as a binary but not as source* — I am not attributing this to a
vendor component on that basis.

Camera state values seen in Mlog: `state:1` × 315, `state:0` × 275, **`state:-5` × 157**.
`code:286` replies: 210 empty-valued, 4 × `-1`, 5 × `-100`. The 157 `state:-5` readings are
the most likely trigger for the app deciding the camera went away and re-announcing it.

## 5. Stage-2 admission gate — bounded and recovering, but still hot

102 refusals in this log, all naming the holder with `owner_held_ms`:

```text
site=100540 kind=2 owner_site=100540 last_owner_kind=2 camera_present=1 owner_held_ms=4750
site=100540 kind=3 owner_site=100540 last_owner_kind=2 camera_present=1 owner_held_ms=4446
site=102cd4 kind=0 owner_site=100540 last_owner_kind=2 camera_present=1 owner_held_ms=3699
```

`owner_held_ms` ranges 931–4750 ms, overwhelmingly `site=100540` holding for itself
(`owner_site == site`). This is the same `STAGE2_CONFIG_WAIT_RETURN` site as the v118
evidence. It recovers rather than wedges — no permanent stall observed — so #389's fix has
not regressed it, but a self-reentrant holder at ~4.7 s is still worth its own look.

## 6. Capture refused — `state:-1005`

WBS-04.6: `states=['-1005'] files=[]`, verdict **UNKNOWN** (correctly not a pass).
`find-authoritative-source.py --opcode 1005` → NO SOURCE MATCHED. The literal `1005` hits in
pgphoto are all `0x1005xx` GOT offsets, unrelated. **Producer unknown — do not invent one.**
No file was produced and none was deleted; nothing on the card is in an unknown state.

## 7. Per-case verdicts (do not collapse these)

| case | verdict | reason |
|---|---|---|
| WBS-04.1 | DEVICE_VERIFIED | device answered; #293 still needs independent review |
| WBS-04.2 | **FAIL** | preview OFF and idle (#275/#274) |
| WBS-04.3 | DEVICE_VERIFIED | live-view integrity — answered, not qualified |
| WBS-04.4 | **UNKNOWN** | control stickiness — readback unavailable |
| WBS-04.4b | **UNKNOWN** | `REAPPLY after={'iso': None, 'ev': None, 'shutter': '0'}` — cannot distinguish re-apply from unreadable camera |
| WBS-04.5 | CODE_COMPLETE_UNVERIFIED | AF needs a mounted lens + physical observation of movement |
| WBS-04.6 | **UNKNOWN** | capture `state:-1005`, no attributable output set |
| WBS-04.7 | BLOCKED | Bulb not run; #293 forbids unattended Bulb |

`DEVICE_VERIFIED` means the device answered. It is **not** a support claim.

## 8. iPad crash — no device-side evidence at all

Nothing in Mlog or Clog corresponds to a client crash. The only client churn visible is
`on client close..........N` × 239 and `SP_ClientCtxDel:not find this is id[N]`, which is
vendor socket bookkeeping. Consistent with prior findings: this is the Benro Connect iOS
app, not Stage-2. It cannot be diagnosed from head logs.

The mechanism the operator described — reconnect re-enabling live view, which then kills
the app — is **plausible and consistent** with §3 and §4 (a `connected:1` re-announce every
~10–20 s, and preview that is demand-driven), but I have **not proven** that a re-announce
re-sends a preview start. `start-PC-LV` fired once in the entire log, which if anything
argues *against* automatic restart on reconnect. Needs the app's own behaviour captured
(Benro Connect decompiled APK) before any claim.

## 9. Live-view lag mechanism — measured: per-frame pipeline cost, not a queue

`scripts/liveview-lag-probe.py` (new) separates the two candidate causes and ran twice on
the head. Result of the working run (`layer-b/61-liveview-lag.txt`):

```text
preview_state_before=0
idle window (20 s, no consumer): frames_produced=0  fps_produced=0.00
watch window (40 s, polling /?action=snapshot):
  fetches=7  bytes_changed=6  bytes_identical=0  errors=6
  frames_produced_by_camera_during_watch=4
  first_fetches_ms=[832, 6159, 6112, 6236, 6041]
  last_fetches_ms =[832, 6159, 6112, 6236, 6041, 6141, 6123]
  mean_fetch_ms=5378  max_fetch_ms=6236
  stale_fraction=0.00
VERDICT: PIPELINE -- every fetch is slow on its own; the delay is a per-frame cost, not a queue
preview_restored requested=0 acked=True now=0
```

Two things follow, and they contradict my earlier hypothesis:

1. **The lag is not a backlog.** Every delivered frame is fresh — `bytes_identical=0`,
   `stale_fraction=0.00`. Nothing is being replayed from a queue. My §3 guess that frames
   accumulate while the client is away is **not supported**; recorded so nobody builds a
   drop-stale-frames fix on it.
2. **Each frame costs ~6.1 s end to end.** Steady at 6041–6236 ms across every fetch after
   the first (832 ms, which is the one that hit an already-ready frame). Four frames in a
   40 s window is ~0.1 FPS, which matches #374's reported ~0.08 FPS almost exactly.

**The number is not new.** `scripts/k1ii-capture-trace.py` documents "the invariant ~6.1 s
post-candidate wait" in Clog. Preview fetches cost the same magnitude. I have **not** proven
these are the same wait — the code producing it was not located, and grepping the pgphoto
decompilation for a 6-second sleep found nothing. Stated as: preview frame latency and the
documented capture wait share a ~6.1 s magnitude, cause unknown, one investigation each.

**Preview state is `0` on the head while live view works on the phone.** Read with code 292
before and after every run: `state:0`. The app is getting frames without the head recording
preview as enabled. That is direct support for **#376** (WebUI never sends code 291) and means
the head's preview bookkeeping does not reflect what the camera is actually doing — relevant
to #377 (stopping live view when nobody watches) because there is no reliable state to stop.

**403 on 6 of 13 fetches.** The snapshot endpoint returns `403` with a 35-byte body
intermittently under repeated polling. Not chased; recorded as a separate observation, since
a client seeing periodic 403s would show gaps.

## 10. Probe bugs of mine — recorded so they are not re-read as device faults

1. Grepped for `SETPROP` / `0x1016` / `[pentax] boundary=` / `will CAPTURE_IMAGE`. All
   returned zero. Those literals do not exist in this build's Clog. Fixed by sampling line
   shapes first (`sed -E 's/0x[0-9a-f]+/HEX/g; s/[0-9]+/N/g' | sort | uniq -c`), which is
   what surfaced the real `setCameraConfigWithCommand` and `[stage2] camera admission
   refused` lines. An empty grep was a broken probe, not a healthy device.
2. Read churn lines from a rotated log generation and reported a 4.5 s USB drop that never
   happened (§4). Kernel `dmesg` is the authority on attach/detach; app logs are not.
3. Ran `canary-probe.py --shutter-index 35` alone — it requires an accompanying action
   (`--shot`/`--probe`/`--list-shutters`). No write was attempted by that call.

## Not verified — do not record as fixed

Shutter change end-to-end; capture producing a file; AF lens movement; RAW+JPEG delivery;
live-view lag mechanism; the iPad crash; whether a reconnect re-sends preview start.
