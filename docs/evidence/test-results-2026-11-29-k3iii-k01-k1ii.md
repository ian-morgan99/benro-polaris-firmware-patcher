# Test results log — K-3 III / K-01 / K-1 II visibility

**Date:** 2026-11-29 (overnight session).
**Rig:** `polaris_d13e86`, BSSID `48:E7:DA:D4:B5:73`, `root@192.168.0.1`.
**PC:** `beast`, local USB.
**Operator layout:** K-3 III on the Polaris; K-1 II and K-01 on the PC.

---

## 1. Flash of v121 onto the rig — PASSED (with one installer defect)

| Step | Result |
|---|---|
| Device identity before staging | PASS — SSID `polaris_d13e86`, BSSID `48:E7:DA:D4:B5:73` matches `docs/CURRENT-STATE.md:1439`. `192.168.0.1` is the rig, not the router false positive. |
| Candidate identity gate | PASS — `verify-candidate-identity.py --require-deployable` |
| Keepalive gate (issue #339) | Installer **refused to start** with no pidfile. Correct fail-closed behaviour; my ad-hoc 9090 ping loop was not accepted and I replaced it with `scripts/polaris-bt-keepalive.sh` (pid 494143, `phase=control-up`). |
| Staging | PASS — 89,947,824 bytes on device == local |
| On-device MD5s | PASS — all six: config, uImage, rootfs, appfs, polaris403, polaris413 |
| Reboot + return | PASS — back after ~75 s, uptime 53993 s → 32 s |
| Phase 6 identity check | **FAILED** — `kit build_id: expected='...v121...' actual='astro-v119-build-20261127'` |
| Firmware actually flashed | PASS — device reports `FwVer:6.0.0.54.121;date:2026.11.28` |
| Kit re-install (`install-astro-kit.sh --no-indexes --reboot`) | PASS — `kit_status=installed-verified`, port 8090 answering after 30 s, boot hook registered |
| Re-run phase 6 | **PASS** — `build_id`, `display_fwver`, `kit_build_id` all match v121 |

**Final device state: v121 firmware + v121 kit, both verified.**

### Installer defect found (not fixed)

`release-fwpkt.sh` runs the kit-identity check in **phase 6** but installs the kit in **phase 7**, under `set -euo pipefail`. `/app/sd/polaris-astro/VERSION` lives on the SD card and **survives** a flash, so after any fresh flash it still holds the *previous* kit's `build_id`. Phase 6 therefore compares new firmware against the old kit, fails, and phase 7 never runs.

Consequence: **every fresh flash of a kit-bearing candidate needs two passes** — first pass flashes firmware and fails at phase 6, then `install-astro-kit.sh`, then re-verify. Evidence this is long-standing rather than new: v117 and v119 receipts each contain **two** `verified_at` stamps (17:26:31 + 17:27:38; 16:08:34 + 16:50:08), i.e. the same two-pass dance was performed manually. The kit check itself was added 2026-11-26 (`791ab779`), and phase 7 on 2026-11-10 (`27b4799e`).

The check is *correct* — it caught a genuinely stale kit. Only the ordering is wrong. Not filed as an issue yet; no fix attempted.

---

## 2. K-3 III on the rig — NOT VISIBLE. Root cause is below our code.

### What was checked

| Probe | Result |
|---|---|
| `lsusb` on rig | 3 devices only: `1d6b:0002` xHCI, `1d6b:0003` xHCI, `1a40:0101` USB2.0 HUB. **No `25fb` (Pentax) anywhere.** |
| `/sys/bus/usb/devices/` | 6 entries: `1-0:1.0`, `1-1`, `1-1:1.0`, `2-0:1.0`, `usb1`, `usb2`. Hub has **zero enumerated children**. |
| debugfs `/sys/kernel/debug/usb/devices` | 3 devices. Hub `1a40:0101` reports `MxCh=4` — four ports, all empty. |
| USB role | Host mode. `/sys/class/udc` absent → **not** in peripheral/gadget mode, so the port *can* enumerate devices. |
| Camera USB state per Mlog | `manufacturer:none;model:none;state:-5` |
| Supervisor | Running (`/app/lib/stage2/camera_usb_supervisor.sh`, pid 442) |

### Hypothesis I tested and it FAILED (recorded so nobody re-tests it)

I suspected runtime suspend: `usbcore.autosuspend=2` with every device on `power/control=auto`, and all three (`usb1`, `1-1`, `usb2`) showing `runtime_status=suspended`. A suspended hub has no downstream VBUS, which would hide a camera entirely.

I forced them awake: `echo on > power/control` on `usb1` and `1-1` → both reached `runtime_status=active`. **Result: zero new devices, zero new dmesg lines.** Autosuspend was not hiding the camera. I restored `power/control=auto` afterwards (verified).

### Why this cannot be our code

Enumeration happens in the kernel, before any userspace component we ship runs. A device absent from `/sys/bus/usb/devices` never announced itself on the wire — no pgphoto, stage2 gate, or libgphoto2 policy can produce that. Verified by grep across `container/`:

- **No writes** to `/remove`, `drivers/unbind`, `drivers/bind`, or `/sys/bus/usb/drivers` anywhere in `container/`.
- The supervisor's **only** sysfs write is `echo on > "$d/power/control"` (line 318) — it pins camera power **on**, never off.
- "Rebind"/"quarantine" in the supervisor means re-applying our shims against a stable identity, not a driver unbind.

So no firmware version we have ever built could make this camera appear or disappear at enumeration. **Flashing back to v92/v94 would not demonstrate anything** — the camera never reaches userspace in any version, so there is no version-dependent behaviour to observe. Rollback is not the right experiment.

### What I could NOT see (honest limits)

- **Per-port VBUS/connect status is unavailable.** The kernel exposes no `port*` directories under `1-1:1.0`, and `/sys/class/regulator/*` is empty. So I cannot read "is power on this specific port" directly — the operator's suggestion was the right instinct, but this kernel doesn't expose it. Forcing the hub active was the closest available proxy, and it produced no attach.
- **`dmesg` is useless here.** All 1310 lines are `FAT-fs (mmcblk0p1): fat_bmap_cluster: request beyond EOF`. Zero USB lines survive (`dmesg | grep -ci usb` = 0). Historical attach attempts, if any, have been flushed. My first two greps for USB events returned empty and I nearly concluded "no attach ever happened" — that was a false negative caused by the buffer being full of unrelated noise, not by absence of events.
- **`/app/Mlog.txt` is only 7 lines** with `grep -c model` = 0, yet earlier in the same session it returned `model:none;state:-5` and `state:1` lines. It is rotating or being truncated extremely fast — likely related to the SD corruption below. Camera-state history is not reliably available.

### Separate real defect found: SD card filesystem corruption

`/dev/mmcblk0p1` (59.5 GB, mounted rw at `/app/sd`) is emitting continuous `fat_bmap_cluster: request beyond EOF` errors — **1310 of them**, filling the entire kernel log. This is filesystem corruption on the card that holds the firmware staging tree and the astro kit. It does not explain USB enumeration, but it is destroying log observability and threatens kit integrity. Worth its own issue.

---

## 3. PC side — control measurements

| Check | Result |
|---|---|
| K-1 II on PC | **VISIBLE** — `Bus 001 Device 010: ID 25fb:0183 Pentax Ricoh Imaging Co., Ltd PENTAX K-1 Mark II` |
| K-01 on PC | **NOT VISIBLE** — no second `25fb` device present |

The PC's USB and the K-1 II are both healthy. This is the key control: a working camera enumerates fine when connected to a working host.

---

## 4. Decisive next test (no rollback required)

Two swaps that isolate rig-port vs camera/cable in minutes, using the K-1 II as a known-good probe:

**Test A — K-1 II → rig USB.** The K-1 II is currently enumerating on the PC. Move it to the rig.
- If it **also fails** to enumerate on the rig → the rig's port/hub/cable path is at fault, independent of camera, cable and firmware version. This proves conclusively that no firmware version could have made a camera appear, and closes out the "flash back" question permanently.
- If it **does** enumerate → the fault is specific to the K-3 III or its cable/battery, not the rig port.

**Test B — K-3 III → PC USB.** Does `25fb` appear on the PC?
- Appears → camera and cable are fine; fault is rig-side.
- Absent → camera, cable, battery, or its USB mode setting is the problem. (Note #390: HDMI failure on K-01/K-3 III/K-1 II at v115 was also physical-layer.)

Both watchers are staged so the moment a swap happens we capture attach events rather than guessing afterwards.

---

## 5. K-1 II Layer-A on the PC — control measurement, then real validation of our build

> **Superseded framing.** This section was originally written as "control measurement only, NOT a
> validation of our build", because I believed stock gphoto2 could not load our camlib. That belief was
> wrong (see "CORRECTION — stock gphoto2 2.5.28 *can* drive our patched camlib" below). The control rows
> here are still valid; the conclusion that we could not exercise our build from the CLI was not.

**Critical caveat.** The PC's `gphoto2` is **stock 2.5.28**, not our patched `089ae66c7`. Everything below is therefore a *control* measurement showing what an unpatched driver sees. It is **not** evidence about our build, and must not be quoted as Layer-A validation of v119/v121 behaviour.

### What stock 2.5.28 sees

| Probe | Result |
|---|---|
| `--auto-detect` | `USB PTP Class Camera  usb:001,010` — generic PTP, **not** identified as Pentax |
| `--summary` | Manufacturer `RICOH IMAGING COMPANY, LTD.`, Model `PENTAX K-1 Mark II`, fw `2.51`, serial `7371227`, vendor ext ID `0xd` |
| Capture formats | **empty** |
| Device capabilities | `No Image Capture, No Open Capture, No vendor specific capture` |
| Storage | `store_00010001` SD1, DCIM, Read-Write, 59,608 MB total, **62 MB free** |
| `--list-config` | **13 entries**, all generic (`/main/actions/opcode`, `/main/settings/datetime`, `/main/status/*`, `/main/other/{5001,5011,d406,d407}`) |
| Pentax-named widgets | **0** |

The vendor-extension description renders as mojibake (`瀀攀渀琀愀砀...`). Decoding it by recovering the high byte of each CJK codepoint yields **`pentax.jp: 1.0;`** — the camera *is* advertising the Pentax extension, and stock 2.5.28 ignores it (renders it as garbage rather than matching on it).

**This is the strongest evidence yet that our patched driver is load-bearing.** Stock sees 13 generic widgets and zero Pentax controls; our driver publishes ~95 (per #388's widget dump). Any "the camera works" claim made with system `gphoto2` is measuring a different driver entirely.

Also worth noting: **62 MB free on the camera's card**. Ordinary capture tests write RAW+JPEG; that is tight and may itself cause failures unrelated to firmware.

### Attempt to run our patched driver on the PC — initially blocked, then unblocked

> **Superseded.** The conclusion below ("stock 2.5.28 cannot load a 2.5.34 camlib") is **false**. It was
> kept rather than deleted so the reasoning error is visible. The actual blocker was `usb1.so` needing our
> `libgphoto2.so.6`; setting `LD_LIBRARY_PATH` fixes it. See the CORRECTION section for the working recipe.

I tried to get real Layer-A coverage without touching the system install (env-scoped `LD_LIBRARY_PATH`/`CAMLIBS`/`IOLIBS`, nothing written outside `/tmp`):

| Step | Result |
|---|---|
| Native build tree `b-native/` | Has `camlibs/ptp2/ptp2.so` and `libgphoto2.so.6.4.0` (version 2.5.34) |
| Built `ptp2.so` contains our AF marker? | Yes — `strings` finds `autofocusdrive` twice |
| Build commit | `9877ed72bcfd`, built 2026-11-27 10:10. **`089ae66c7` is NOT an ancestor** of it, so this build predates the AF fix and cannot validate it either. |
| gphoto2 CLI binary in that tree | **Absent** — only libraries were built |
| Stock CLI + our camlib via `CAMLIBS=/tmp/cl/2.5.34` | Detection returns an empty table |
| Debug output | `Could not load '/tmp/io/0': 'file not found'` — the loader truncates the version directory at the first dot, so it cannot resolve `0.12.2`/`2.5.34` layout |
| Flat dir retry (`CAMLIBS=/tmp/cl`, `IOLIBS=/tmp/io`) | Still empty; explicit `--camera "USB PTP Class Camera" --port usb:001,010 --list-config` returns **0** Pentax entries |

Conclusion: stock 2.5.28 cannot load a 2.5.34 camlib (ABI/version mismatch), and there is no locally built CLI at the right commit. **Real Layer-A testing needs a native build of `089ae66c7` including the `gphoto2` binary.** That is a build task, not a hardware blocker, and it is the cheapest path to genuine K-1 II Layer-A coverage while the rig camera situation is unresolved.

### Layer-A with OUR driver — achieved via a direct-API probe (not the CLI)

The CLI route was a dead end, so I linked a small read-only program against our built library instead. Nothing written outside `/tmp`; no repo files touched; no writes to the camera.

**Two build/launch gotchas that cost time and are worth recording:**
- `gcc ... | head` reported "BUILD OK" while gcc had actually exited 1 — the pipe masked the status. Always check `echo $?` from gcc directly.
- `CAMLIBS`/`IOLIBS` are **module directories**, not version-dir parents, in this build: with `CAMLIBS=/tmp/clv` the loader tried `/tmp/clv/2.so` (truncating `2.5.34` at the first dot). Correct form is `CAMLIBS=/tmp/clv/2.5.34`, `IOLIBS=/tmp/iov/0.12.2`. Confirmed by `strace`, not guesswork.

**Result — K-1 II, our driver, read-only:**

```text
INIT OK. model=Pentax K-1 Mark II (PTP mode)
RESULT: total_widgets=55 pentax_named=22
```

Widgets seen include `actions/{manualfocusdrivenear, manualfocusdrivefar, oldfocusdrivenear, oldfocusdrivefar, manualfocusdrive, opcode}` and `settings/{datetime, capturetarget, autofocus}`.

| Driver | Detection | Widgets | Pentax-named |
|---|---|---|---|
| stock gphoto2 2.5.28 | "USB PTP Class Camera" | **13** | **0** |
| our build (`b-native`, commit `9877ed72`) | **"Pentax K-1 Mark II (PTP mode)"** | **55** | **22** |

This is the first time in this session that our own patched driver has been executed against a physical Pentax body, and it is a clean PASS for **detection + full config read on the K-1 II at Layer-A**.

### What this does NOT prove — read before quoting

- **The build is `9877ed72`, and `089ae66c7` is not an ancestor of it.** So this run does **not** validate the v119 AF fix. It exercises the pre-fix code path.
- The AF widget exposed here is **`settings/autofocus`**; there is **no `actions/autofocusdrive`** widget in this build's tree. `strings` on the built `ptp2.so` does contain `autofocusdrive` twice, so the name exists in the binary but is not surfaced as a widget on this body at this commit. That is exactly the boundary the v119 fix concerns, and it **cannot be assessed from this build** — it needs a native build at `089ae66c7`.
- 55 widgets here vs ~95 in #388's dump is **not** a regression signal: #388 was the K-3 III on a different driver commit. Different body, different widget set.
- No write, capture, AF trigger, shutter or preview test was run. Config **read** only. Every behavioural row remains UNRUN.

### AF fix validated at Layer-A on a physical K-1 II — clean differential

Built `089ae66c7` ("ptp2: expose Pentax autofocusdrive on old-focus bodies so AF works (issue #359)") in an **isolated git worktree** at `/tmp/lgp-af`, meson options matching the existing build (`-Dcamlibs=ptp2`, prefix `/tmp/lgp-af-prefix`). `ninja exit=0`, `[234/234] Linking target camlibs/ptp2/ptp2.so`. Nothing in `/home/ian/lgp-v117-src` was modified; the worktree is additive.

Same read-only probe, run against both builds with only `LD_LIBRARY_PATH`/`CAMLIBS`/`IOLIBS` changed:

| Build | Commit | widgets | `actions/autofocusdrive` |
|---|---|---|---|
| `b-native` | `9877ed72` (pre-fix) | 55 | **ABSENT** |
| `b-af` | `089ae66c7` (AF fix) | 56 | **PRESENT — `type=TOGGLE`, label `'Drive Pentax Autofocus'`** |

```text
=== AF-FIX build (089ae66c7) ===
RESULT: autofocusdrive PRESENT type=TOGGLE label='Drive Pentax Autofocus'
=== PRE-FIX build (9877ed72) ===
RESULT: autofocusdrive ABSENT
```

That is a one-widget delta attributable exactly to the fix, observed on a physical K-1 II rather than inferred from source. It confirms the **mechanism** of #359's fix: the widget pgphoto looks up by name (`autofocusdrive`, resolved in pgphoto `.rodata` 0x29c7ec for non-Sony bodies) genuinely does not exist before `089ae66c7` and does exist after.

### AF trigger at Layer-A — ACCEPTED, and created no still

One write was issued against the connected K-1 II: set `actions/autofocusdrive` TOGGLE to 1 and push it with the **single-widget** setter.

```text
BEFORE value=0
SET local ret=0 (No error)
SET_SINGLE_CONFIG(autofocusdrive) ret=0 (No error)
VERDICT: AF trigger ACCEPTED by camera
```

**No image was created.** Newest file in the newest DCIM folder is `K1II8837.DNG`/`.JPG`, timestamp `2026-11-26 20:26:41`; wall clock at test time `2026-11-29 03:41:28`. File count in that folder is **64**, unchanged. No `104_1129` folder exists. So the AF path drove autofocus without producing a still — which is exactly what `_put_Pentax_AutofocusDrive` claims to do (it issues `PTP_OC_PENTAX_InitiateCapture` with `focus_mode=1`, then polls `GetAllConditions` up to 20×100 ms as "bounded proof that AF settles without creating a still-transfer candidate").

### Two probe bugs of mine that produced misleading results first — recorded so nobody re-reads them as driver faults

1. **Core dump.** I called `gp_widget_set_value(w, 1)`. That function takes a *pointer* to the value, so the library dereferenced address `0x1`. Correct form is `int one = 1; gp_widget_set_value(w, &one)`. The crash was my bug, not the driver's.
2. **`ret=-2 (Bad parameters)`** from `gp_camera_set_config(cam, w, c)`. Also my bug: `gp_camera_set_config` is the **whole-tree** setter (`C_PARAMS (camera && window)` then `camera->functions->set_config(...)`), so handing it a leaf widget is invalid API usage. The correct call for one widget is `gp_camera_set_single_config(cam, "autofocusdrive", w, c)`, which returns **GP_OK**. **The driver never rejected anything** — I initially wrote "AF trigger REJECTED" in scratch output and that was wrong.

### What this still does NOT prove

- **Whether the lens actually moved.** `ret=0` means the driver's put path completed: readiness preflight passed, `af_mode != 0`, `PTP_OC_PENTAX_InitiateCapture` returned `PTP_RC_OK`, and the bounded settle-poll finished. There is no software-visible confirmation of physical focus movement. Confirming that needs an operator watching the lens or a before/after focus comparison.
- **Layer-B is untouched.** pgphoto/Stage-2/Polaris has not exercised this path. The K-1 II's AF through the head remains unqualified, which is precisely the gate the review named.
- **K-3 III AF regression is still open.** This body is old-focus (`0x9016` family). The K-3 III uses new-focus `0x9017`, and the fix's comment scopes it to "old-focus bodies", so this result says nothing about whether the shared widget path regressed anything on K-3 III. That still needs the camera on hub port `1-1.2`.

### #235 shutter failure reproduced at Layer-A — and the "all Pentax writes fail" theory is disproven

The review asked for one exact advertised value, one request, live read-back and restoration. Done on
the K-1 II at `089ae66c7`. Note the widget lives at **`capturesettings/shutterspeed`**, not
`settings/shutterspeed` — my first probe looked in the wrong section and reported "ABSENT".

**Shutter, one exact advertised value:**

```text
TYPE=RADIO  CURRENT='00:30'  ADVERTISED_CHOICES=56   ([0] 00:30 [1] 00:25 [2] 00:20 ...)
TARGET (exact advertised)='00:25'
SET local ret=0 (No error)
  [cam-error] Pentax write to property 0xd00f was acknowledged but the body still reports 00:30 after 1000 ms (requested 00:25).
SET_SINGLE_CONFIG ret=-1 (Unspecified error)
READBACK='00:30' -> NOT APPLIED
```

**Three more properties, same method:**

| Property | Current | Target set | Return | Read-back | Restored |
|---|---|---|---|---|---|
| `capturesettings/shutterspeed` | `00:30` | `00:25` | **-1 Unspecified error** | `00:30` — **not applied** | not needed |
| `imgsettings/iso` | `200` | `100` | **0 OK** | `100` — **applied** | `200`, ret=0 |
| `capturesettings/aperture` | `f/1.8` | `f/1.4` | **0 OK** | `f/1.4` — **applied** | `f/1.8`, ret=0 |
| `capturesettings/exposurecompensation` | `0` | `5` | **-6 Unsupported operation** | `0` — not applied | not needed |

Final state verified unchanged: `shutterspeed=00:30 iso=200 aperture=f/1.8 expcomp=0`, 58 widget lines,
camera re-inits clean.

**What this changes.** #235's title says shutter "fails at both layers", and #59 recorded the same
signature for `capturetarget`/`shutterspeed`/`ISO`. **ISO writes work on this body today** — so a
single "Pentax vendor writes are broken" explanation is wrong. The failure is specific to property
**`0xd00f`** (shutter) plus a separate `-6` for exposure compensation.

**Mechanism, from the driver source.** `_put_Pentax_DirectShutter` → `_pentax_verify_property_value`
(`config.c:10143`). The PTP `SetProperty` itself is **acknowledged** — the code reaches the "was
acknowledged but the body still reports" branch, which is only reachable after `ret == PTP_RC_OK`. So
the camera accepts the write and then does not apply it; the driver's own read-back over 1000 ms keeps
seeing `00:30`. The `-1` is `GP_ERROR` returned deliberately at that branch (added for issue #27 so
callers get requested-vs-actual rather than a bare code). This is not a transport failure and not a
rejected-value error — it is an acknowledged-but-not-applied write.

**Two candidate explanations, neither yet tested:**
1. The body only honours `0xd00f` in certain shooting modes (e.g. M/Av/Tv), so the driver's verify
   window is fine but the mode is wrong. Needs the operator to set a dial — cannot be checked from
   software here.
2. `_pentax_propvalue_equal` / `pentax_format_shutter_speed` mis-compares the value, so a write that
   *did* land is reported as failed. Testable offline: format `00:25`, compare against the raw
   property bytes.

**Candidate explanation 2 is ruled out.** The gdb frame reported `datatype=8`, and `camlibs/ptp2/ptp.h:2038`
defines `PTP_DTC_UINT64 = 0x0008`. `_pentax_propvalue_equal` (`config.c:10001`) handles UINT64 with a plain
`a->u64 == b->u64`, so the comparison is not falling into `default: return 0` and is not mis-rendering. The
read-back really does carry a different raw value than requested.

That leaves **candidate 1 as the live hypothesis**: the body only honours `0xd00f` in certain shooting modes
or states, so the write is acknowledged and then ignored. This cannot be settled from software alone — it
needs one run with the dial in a known mode (M / Av / Tv / P), plus a raw dump of `0xd00f` before and after.
**No code change is justified yet**; per the standing rule, no driver edit was made.

### Preview PASS and config-read latency measured — plus a build-flag trap that produced a false failure

**The trap first.** My initial diagnostic build used only `-Dcamlibs=ptp2`. The real release build
(`scripts/build-host-driver-prefix.sh:47,50`) uses `-Dcamlibs=ptp2,directory` **and**
`-Dpentax_research_capture=true`, and that option defaults to **false** (`meson_options.txt:38`). Pentax
preview/capture is gated behind it (`camlibs/ptp2/library.c:3821`: `#ifndef … → return
GP_ERROR_NOT_SUPPORTED`). So my first preview attempt returned `-6 (Unsupported operation)` in 0.00 s —
indistinguishable from "this body cannot do live view" if you don't check the build flags. Rebuilt with
production flags on the same commit and the same camera:

| Build | Preview |
|---|---|
| `-Dcamlibs=ptp2` only | `ret=-6 Unsupported operation`, 0.00 s, 0 bytes — **build artifact** |
| `-Dcamlibs=ptp2,directory -Dpentax_research_capture=true` | **`ret=0`, 3.47 s, 27,972 bytes**, valid JPEG 720×480 baseline |

Preview therefore **PASSES at Layer-A on the K-1 II**. The frame streams to the host and writes nothing
to the camera card.

**Config-read latency** (three consecutive full `get_config` calls — what pgphoto does per settings
request, relevant to #369/#253):

```text
INIT: ret=0 elapsed=1.56s
GET_CONFIG #1: ret=0 elapsed=4.95s
GET_CONFIG #2: ret=0 elapsed=4.48s
GET_CONFIG #3: ret=0 elapsed=4.62s
```

~4.5–5.0 s per full config tree read, stable across repeats, on a **directly attached** K-1 II with no
Polaris/Stage-2 in the path. This is the driver+body floor before any rig-side overhead. It is consistent
with #253's "controls painfully slow" report and bounds what Stage-2 batching (#369) could recover: even a
perfect batch cannot go below one full-tree read per request unless the tree is cached.

**Re-verified on the production-flag build** (not just reasoned about): AF trigger still `ret=0`
ACCEPTED; shutter still `-1` with the same "acknowledged but body still reports 00:30" message; ISO and
aperture still apply and restore. So none of those results were flag artifacts.

**Capture deliberately not run.** The card reports **62 MB free**; a K-1 II RAW+JPEG pair is ~42 MB
(existing `K1II8837.DNG` is 41,498 KB + 334 KB JPEG). A two-shot capture test would plausibly fail on
storage and be misread as a firmware/publishing regression. Needs the card cleared first — that is an
operator action on user data, so it was not done unilaterally.

### `imageformat` / `imagequality` writes fail with a THIRD, distinct signature — and this blocks the capture test

Both widgets are present under **`status/`** (not `capturesettings/`), type RADIO:

```text
status/imageformat:  current='RAW+JPEG' choices=3   ([0] JPEG [1] RAW [2] RAW+JPEG)
status/imagequality: current='fine'     choices=3   ([0] fine [1] normal [2] basic)
```

Write attempts (one exact advertised value each, fresh read-back, restore only if applied):

```text
status/imageformat:  SET 'JPEG'   -> ret=-102 (Corrupted data)   READBACK='RAW+JPEG' NOT APPLIED
status/imagequality: SET 'normal' -> ret=-102 (Corrupted data)   READBACK='fine'     NOT APPLIED
```

**Three different write-failure signatures now exist on this one body — they are not one bug:**

| Property | Return | Mechanism (from source) |
|---|---|---|
| `capturesettings/shutterspeed` (`0xd00f`) | **-1 Unspecified error** | SetProperty acknowledged (`PTP_RC_OK`), then `_pentax_verify_property_value` sees the old value for 1000 ms → deliberate `GP_ERROR` (`config.c:10143`) |
| `capturesettings/exposurecompensation` | **-6 Unsupported operation** | not implemented / not supported for this body |
| `status/imageformat`, `status/imagequality` | **-102 Corrupted data** | `_pentax_wff_read_payload` rejects the body's 6-byte `0xd01b` value on its hard-coded size gate (`config.c:11358`) — **before any write is sent** |

The `-102` is a **driver-side payload-shape rejection**, not a camera rejection.

### CORRECTION (same session) — my first attribution was wrong

I first wrote that the `-102` came from `pentax_wff_set_raw_kind` at `config.c:11559`. That line is inside
**`_put_Pentax_RawFileFormat`** (starts 11537), not `_put_Pentax_ImageFormat` (starts 11457). Function
boundaries checked; I confused them. The real failing site for **both** `imageformat` and `imagequality`
is the size gate in `_pentax_wff_read_payload`:

```c
/* camlibs/ptp2/config.c:11358-11362 */
if (size < PENTAX_WFF_MIN_PAYLOAD_SIZE ||        /* 10 */
        size > PENTAX_WFF_MAX_PAYLOAD_SIZE ||    /* 11 */
        !pentax_wff_payload_is_valid (data, size)) {
        free (data);
        return GP_ERROR_CORRUPTED_DATA;
}
```

Both putters reach it via `CR (_pentax_wff_read_payload (...))`.

### Direct reproducer — the actual bytes from this body

Captured with `GP_DEBUG=ptp2:10` on the K-1 II (`25fb:0183`), production-flag build at `089ae66c7`. The
camera's response to `GetDevicePropValue(0xd01b)` is a **6-byte** value:

```text
[ptp_usb_sendreq] Sending PTP_OC 0x1015 (Get device property value) (0xd01b) request...
[gp_port_read] Read 22 = 0x16 out of 1024 bytes: (hexdump of 22 bytes)
0000  16 00 00 00 02 00 15 10-3f 00 00 00 06 00 00 00
0010  02 50 03 00 01 01      <- container length 6, value = 02 50 03 00 01 01

SET 'JPEG' -> ret=-102 (Corrupted data)
```

Proven offline by calling the exported `pentax_wff_payload_is_valid` with those exact bytes:

```text
K-1 II real payload, size=6  : valid=0
synthetic well-formed size=10: valid=1
same bytes truncated to 9    : valid=0
byte0=0x02, size-4 for size 6 = 2 -> framing rule would PASS at size 6
```

The **only** thing rejecting it is the hard-coded `size != 10 && size != 11` gate. The body's own length
marker is self-consistent with the driver's framing convention (`payload[0] == size-4` → `0x02 == 6-4`).

**Confirmed no write was ever issued.** Grepping the full transcript: `SetDevicePropValue(0xd01b)` count =
**0**; the only opcode after the GET is another `Get device property value`. The camera answered the read
correctly and the driver discarded the answer.

**Why GET works but PUT never can:** `_get_Pentax_ImageFormat` reads live state from `GetAllConditions`,
not the raw payload; `_get_Pentax_ImageQuality` uses conditions offset 140. Only the PUT path fetches
`0xd01b` raw and hits the gate. That is exactly the "publishes as writable but every write fails" symptom
#386 describes.

**Why not just relax the gate.** The K-1 II's 6-byte form is a *different field layout*, not a truncated
IT2 payload. The putters write `payload[PENTAX_WFF_QUALITY_OFFSET]` (offset **7**) and `payload[8]` for raw
kind — both **out of bounds** on a 6-byte buffer. The guard is doing its job (comment at 11356: "A short,
long, or malformed payload cannot be safely rewritten", #54/#55). Loosening it converts a clean `-102` into
memory corruption. A real fix needs the K-1 II's 6-byte WFF field layout — which byte is JPEG quality, RAW
kind, format — from the IT2 source or a K-1 II-specific contract, plus a model-gated writer for the short
form. That definition is not in this repo, so **no patch was made**; this is now a scoped bug with a
reproducer rather than a guess.

**Consequence for capture testing.** The plan was to switch to JPEG-only so a shot fits the card's 62 MB
free (a RAW+JPEG pair is ~42 MB, two would need ~84 MB). That is impossible while `imageformat` cannot be
written. Ordinary capture/publication stays **BLOCKED** on this body until either the card is cleared by
the operator or the WFF short-form path is fixed. No capture was attempted — a guaranteed out-of-space
failure would have been indistinguishable from a publishing regression.

This extends #386 (same writable-but-failing behaviour reported on K-3 III) to the K-1 II, with the exact
failing check and the body's actual payload bytes recorded.

### CORRECTION — stock gphoto2 2.5.28 *can* drive our patched camlib (my earlier claim was wrong)

I wrote that "stock 2.5.28 cannot load a 2.5.34 camlib (ABI/version mismatch)". That is **false**. The
system `gphoto2` binary works as a full Layer-A harness against our build:

```bash
export LD_LIBRARY_PATH=/tmp/lgp-af/b-prod/libgphoto2:/tmp/lgp-af/b-prod/libgphoto2_port/libgphoto2_port
export CAMLIBS=/tmp/cpr/2.5.34
export IOLIBS=/tmp/ipr/0.12.2
gphoto2 --list-all-config     # 51 widget lines, /main/actions/autofocusdrive present
```

The real blocker was never the camlib — it was the **io library**. Pointing `IOLIBS` at our build without
also pointing `LD_LIBRARY_PATH` at our `libgphoto2.so.6` gives:

```text
gphoto2: symbol lookup error: /tmp/ipr/0.12.2/usb1.so: undefined symbol: gp_port_usb_get_sys_device, version LIBGPHOTO2_5_0
```

Three-way control on the same camera, same command:

| Configuration | Widgets | Notes |
|---|---|---|
| System defaults (true stock) | **13** | system camlibs are `2.5.31`, not 2.5.34 |
| Our `CAMLIBS`/`IOLIBS`, system libgphoto2 | **0** | symbol lookup error in `usb1.so` |
| Our `CAMLIBS`/`IOLIBS` + our `LD_LIBRARY_PATH` | **51** | full Pentax tree, `autofocusdrive` present |

So the earlier "13 widgets" control was measuring the *system* stack (2.5.31), not an ABI rejection of our
camlib. The conclusion it supported — that our driver is load-bearing — still holds, and is now stronger:
the same CLI binary yields 13 widgets on the system stack and 51 on ours.

Note `--list-all-config` prints 51 top-level lines while my linked probe counted 56 nodes; the CLI dump
flattens nested groups differently. Use the probe for exact node counts, the CLI for operations.

## Ordinary capture at Layer-A — **PASS** via `--capture-image-and-download`; anomaly in bare `--capture-image`

Two invocations against the K-1 II (`25fb:0183`), production-flag build at `089ae66c7`. Chosen over a
two-shot test deliberately: one RAW+JPEG pair is ~42 MB and the card has 62 MB free, so a single shot fits;
two would need ~84 MB and would fail on storage.

### PASS — capture and download produced a genuine fresh image

```text
$ gphoto2 --capture-image-and-download --filename="shot_%n.jpg"
[pentax] capture=1 boundary=initiate-enter focus=2 companions=1
[pentax] capture=1 boundary=initiate-return ptp=0x2001
New file is in location /K1II8845.JPG on the camera
Saving file as shot_1.jpg
Deleting file /K1II8845.JPG on the camera
```

The retrieved object is a real, newly-captured image — verified by structure and EXIF, not by return code:

```text
321159 bytes, SOI ffd8 / EOI ffd9 (complete), baseline, precision 8, 1920x1280, components 3
EXIF manufacturer : RICOH IMAGING COMPANY, LTD.
EXIF model        : PENTAX K-1 Mark II
EXIF software     : PENTAX K-1 Mark II Ver. 2.51
EXIF datetime     : 2026:11:29 06:36:48      <- matches the wall clock at test time
```

`datetime` matching the moment of the request is what makes this conclusive: it cannot be a pre-existing
file served from cache. **Capture works end-to-end at Layer-A on the K-1 II.**

The CLI deleted its own captured object afterwards (`Deleting file /K1II8845.JPG`). Card state verified
unchanged — highest number still `K1II8837`, recursive count still 77, free space byte-identical at
`65404928`. **No user data was removed**; only the file this test created.

### Anomaly — bare `--capture-image` reports success but leaves nothing enumerable

```text
$ gphoto2 --capture-image
[pentax] capture=1 boundary=preconditions-return ptp=0x2001 size=576
[pentax] capture=1 boundary=initiate-enter focus=2 companions=1
[pentax] capture=1 boundary=initiate-return ptp=0x2001
New file is in location /K1II8843.JPG on the camera
exit=0
```

`ptp=0x2001` is `PTP_RC_OK` and the CLI printed a filename, but afterwards:

| Check | Before | After |
|---|---|---|
| Files in `103_1126` | 64 | **64** |
| Highest `K1II` number | `K1II8837` | **`K1II8837`** |
| Rows matching `8843` (recursive, all 3 storages, 77 rows) | — | **0** |
| SD1 free space | `65404928` | **`65404928`** |
| `--get-file K1II8843.JPG` | — | **nothing downloaded** |

Re-checked several minutes later; still nothing. A delay is ruled out — shutter is `00:30`, so even a
30-second exposure plus write time had long finished.

I initially recorded this as a capture **FAIL**. That was wrong: the download variant proves the body does
capture and does serve the object. The difference is entirely in what happens after `InitiateCapture`.

**Open finding, not yet explained.** With `--capture-image-and-download` the object handle resolves (both
download and delete succeed); with bare `--capture-image` the same-shaped handle yields nothing queryable
and consumes no space. Both report `/K1II8843.JPG`-style paths at root `/` rather than a full DCIM path,
and both numbers run ahead of the card's real counter (`K1II8837`). Worth examining the driver's
capture-complete path — specifically whether the object is being consumed or released when no download is
requested. This matters directly for the Polaris lane, where Stage-2 captures and then queries companions
rather than downloading inline.

### Companion delivery still unproven

`companions=1` appears in both traces, so the driver detects the RAW companion — but only the JPEG was
retrieved (`shot_1.jpg`, 321 KB; the card's own pairs are ~42 MB DNG + ~344 KB JPG). The DNG never arrived.
This is consistent with **#392** (v121 names companions but cannot deliver them) and now has a Layer-A
instance on a body where capture itself demonstrably works, which isolates the delivery gap from any
capture failure.

### Confounds noted, not ruled out

Shutter is stuck at `00:30` because `0xd00f` writes fail (#235), so these were 30-second exposures. ISO and
aperture write correctly but do not change exposure duration, so a short-shutter test was not possible. A
shooting-mode or card-state dependency remains possible for the bare-capture anomaly. Re-test at Layer-B on
the rig lane, and ideally once #235 is fixed.

## Build recipe for reproducing this (no system packages installed)

```bash
git worktree add -f /tmp/lgp-af 089ae66c74f02f8b0305ffd5847ef18f56d880c4
cd /tmp/lgp-af && meson setup b-af --prefix /tmp/lgp-af-prefix -Dcamlibs=ptp2 && ninja -C b-af -j4
mkdir -p /tmp/claf/2.5.34 /tmp/ioaf/0.12.2
cp b-af/camlibs/ptp2/ptp2.so /tmp/claf/2.5.34/ && cp b-af/libgphoto2_port/libusb1/usb1.so /tmp/ioaf/0.12.2/
LD_LIBRARY_PATH=/tmp/lgp-af/b-af/libgphoto2:/tmp/lgp-af/b-af/libgphoto2_port/libgphoto2_port \
  CAMLIBS=/tmp/claf/2.5.34 IOLIBS=/tmp/ioaf/0.12.2 <probe>
```
Note `-Dcamlibs=ptp2` is a **reduced, diagnostic-only** build per `docs/LIBGPHOTO2-UPGRADE-PROCESS.md`; it must not be shipped as production firmware.

**A self-inflicted error I caught and fixed.** After the `export LD_LIBRARY_PATH/CAMLIBS/IOLIBS` experiment, those variables stayed set in the persistent shell, so a later plain `gphoto2 --summary` returned "Could not detect any camera" and briefly looked like the camera had vanished. It hadn't — `lsusb` still showed `25fb:0183`. `unset`-ing the three variables restored detection immediately. Anyone re-running these probes in a session that previously set `CAMLIBS`/`IOLIBS` must clear them first, or they will get a false "camera gone" result.

No capture, AF, shutter or settings test was run on the K-1 II. Those rows remain **UNRUN**, not passed.

---

## 6. Deferred / not done

- **K-3 III F1–F7 re-qualification on v121** — blocked, no camera visible. This is the test that would confirm or refute the v115 gate bisect in `docs/K3III-REGRESSION-BISECT-v92-v115.md`. **Note:** that bisect's gate attribution has since been withdrawn (see Findings 6–7 there) — #388 was a direct-PC sweep where the Stage-2 gate was not loaded.
- **K-01 tests on PC** — not started; **absence now proven on four buses**, so this is BLOCKED rather
  than merely unstarted. A full sweep of this host found no K-01 anywhere:

  ```
  $ lsusb | grep -ic "25fb"          # Pentax vendor
  1                                  # the K-1 II only
  $ ls /dev/bsg                      # SCSI generic pass-through
  10:0:0:0                           # single device
  $ cat /sys/class/scsi_device/*/device/vendor /sys/class/scsi_device/*/device/model
  TOSHIBA  ExternalUSB3.0            # that sg0 is the external HDD, not a camera
  $ udevadm info --export-db | grep -iE "pentax|ricoh|25fb"
  ... PENTAX_K-1_Mark_II ...         # K-1 II only; no K-01 serial present
  ```

  There is no SCSI/bsg path to exercise, so the #379 question cannot be probed from this PC at all. Its
  SCSI/bsg root cause is recorded on #379 with the corrected attribution, and no code was written (no
  reproducer).
- **K-1 II AF / shutter / preview / capture on PC** — **superseded, largely done.** The premise of this
  bullet was wrong: a native CLI is not required. A driver prefix built at `089ae66c7` drives the live
  body through both opt-in harness gates and the stock `gphoto2` CLI, giving autodetect, widget shape,
  ISO write, MF-drive response, bulb widget presence, B/bulb-timer baseline, and all three timed-Bulb
  accuracy cases. See §6b and §8a of the ceiling record. Still UNRUN: physical lens-movement observation
  (#381) and preview-on-body, which need an operator watching the camera.
- **Installer phase 6/7 ordering fix** — diagnosed, still not fixed, **now filed as #393** with the exact
  call sites (`release-fwpkt.sh:53` `set -euo pipefail`, verifier invoked at `:536-537` inside phase 6,
  kit install unreachable at `:594-598`) and the two-pass evidence from the v117/v119 receipts.
- **SD corruption on the rig** — observed (1310 FAT-fs errors), not investigated, no issue filed.
- **Layer-B (Polaris lane) tests on all three bodies** — UNRUN, and **not reachable from the PC at all**.
  Nothing in this session exercised pgphoto/Stage-2 against a real camera. The harness cannot substitute:
  it has no USB host simulation (`docs/emulator/CAPABILITY-MATRIX.md`, `not-started`) and its ARM emulator
  explicitly excludes PTP and camera emulation. Recorded as BLOCKED rather than merely deferred.
- **Card-space recovery over PTP** — newly found to be impossible with our driver: `--delete-file` on a
  real `/store_…/DCIM/…` path is a silent exit-0 no-op (`-6`, no PTP operation sent) while the stock stack
  deletes the same object successfully. Filed as libgphoto2 **#170**.

### 6b. ARM-enhanced harness from the PC — ceiling reached (run chronologically *after* §7)

Placed here because it is additional coverage, not a deferral. It was performed after the §7 wake
attempt failed, using the K-1 II that is attached to this PC rather than the rig. Full record:
[`k1ii-arm-harness-ceiling-20261129/FINDINGS.md`](k1ii-arm-harness-ceiling-20261129/FINDINGS.md).
Headline results, all commands quoted there:

- ARM suites went **214 passed / 19 skipped → 237 passed / 0 skipped** once `POLARIS_FIRMWARE_ROOT`
  and `POLARIS_V114_STAGE2` were pointed at their hash-matched artifacts. The harness **refused** the
  installed v121 binary for the lifecycle fixtures (`fcce947f…` vs recorded `8973d948…`) — those
  regions are v90-bound, so a green lifecycle run does not describe v121.
- The release ARM gate ran against the exact installed v121 bytes: sha matches `install-manifest.json`,
  entry `0x15ed8`, **265 relocations resolved / 0 unresolved**, 100,000 instructions, **0 stub calls**
  — load and relocation only, no camera boundary reached.
- A driver prefix was built at the AF-fix commit (`pin=089ae66c7`, `ptp2=c43b8b296380e723`,
  `research-capture=verified`) and the two opt-in PC hardware gates were run against the live body:
  **4 passed, 1 strict-xfail (#386 imageformat −102), 5 k3iii skips** plus **2 bulb read-only passes**
  confirming `/main/actions/bulb` and `exposure-mode=Bulb bulb-timer=yes bulb-seconds=20/1`.
- The 3 capture-producing bulb cases were subsequently run and **PASS**: `capturetarget` is
  `Internal RAM` on this body, so they never touch the card and the ~62 MB free figure was irrelevant.
  See §8a of the ceiling record.
- Attempting to free card space anyway surfaced a **fork regression**: `--delete-file` on a real
  `/store_…/DCIM/…` path is a silent exit-0 no-op under our prefix (`-6`, no PTP operation sent), while
  the stock system stack deletes the same object successfully. Filed as libgphoto2 **#170**.
- SD delta actually performed, after downloading and hash-verifying all 51 authorised files to
  `/home/ian/sd-backup-20261129` (51 OK, no zero-byte files): **2 files removed** — `K1II8836.JPG`,
  `K1II8837.JPG` — both inside the authorised ≤3.2-day window and both recoverable from that backup.
  Nothing older than 3.2 days was touched. Card went 77 → 75 files, `free=63872 KB` → `64640 KB`.
- Layer-B remains **BLOCKED**, not merely unrun: the harness has no USB host simulation and its ARM
  emulator explicitly excludes PTP and camera emulation, so it cannot substitute for the rig.

### Result matrix (current, honest state)

| Body | Layer | Operation | Result | Evidence |
|---|---|---|---|---|
| K-3 III | USB/enumeration | Detect on rig | **FAIL** — absent from bus; known-good route is hub port `1-1.2`, not direct USB-C | this file §2 + `rig-identity-and-k3iii-port-20261127/FINDINGS.md` §2 |
| K-3 III | Layer-A / Layer-B | detection, config, AF, preview, capture, publication, reconnect | **BLOCKED** (no enumeration) | — |
| K-1 II | USB | Detect on PC | **PASS** — `25fb:0183` | this file §3 |
| K-1 II | system stack (gphoto2 2.5.28 + camlibs 2.5.31) | detection, summary, config | **PASS** but only 13 generic widgets, 0 Pentax | this file §5 control table |
| K-1 II | our driver `9877ed72` (pre-AF-fix) | detection + config **read** | **PASS** — 55 widgets, 22 Pentax-named, model resolved | this file §5 (direct-API probe) |
| K-1 II | our driver at `089ae66c7` (AF fix) | detection + config **read** | **PASS** — 56 widgets, `actions/autofocusdrive` PRESENT (TOGGLE, "Drive Pentax Autofocus") | this file §5 differential |
| K-1 II | our driver at `9877ed72` (pre-fix) | same probe | **PASS as control** — 55 widgets, `autofocusdrive` ABSENT | this file §5 differential |
| K-1 II | our driver at `089ae66c7` (AF fix) | AF **trigger** (write, ret=0, no still created, state restored) | **PASS at Layer-A** — see §5 "AF trigger" | this file §5 |
| K-1 II | any build | physical lens movement observed | **UNRUN** — needs operator watching the lens; ret=0 proves the PTP transaction, not focus movement | — |
| K-1 II | our driver at `089ae66c7` (prod flags) | preview / live view | **PASS at Layer-A** — `ret=0`, 3.47 s, 27,972 B, valid JPEG 720x480 | this file "Preview PASS and config-read latency" |
| K-1 II | our driver at `089ae66c7` (prod flags) | ordinary capture + download | **PASS at Layer-A** — 321,159 B JPEG 1920x1280, EXIF `PENTAX K-1 Mark II`, `datetime` matches test time | this file "Ordinary capture at Layer-A" |
| K-1 II | our driver at `089ae66c7` (prod flags) | bare `--capture-image` leaves nothing enumerable despite `PTP_RC_OK` + filename | **FAIL/anomaly** — open finding, handle resolves only in the download path | this file "Anomaly — bare --capture-image" |
| K-1 II | our driver at `089ae66c7` (prod flags) | RAW companion delivery | **FAIL** — trace shows `companions=1`, only JPEG retrieved; DNG never arrives | this file "Companion delivery still unproven", #392 |
| K-1 II | our driver at `089ae66c7` (prod flags) | config-read latency | **MEASURED** — INIT 1.56 s, full tree 4.95/4.48/4.62 s, directly attached, no rig in path | this file "Preview PASS and config-read latency", #369/#253 |
| K-1 II | our driver at `089ae66c7` (prod flags) | shutter write `0xd00f` | **FAIL** — `-1`, acknowledged then not applied; ISO/aperture succeed (isolates #235) | this file "#235 shutter failure reproduced", #235 |
| K-1 II | our driver at `089ae66c7` (prod flags) | `imageformat`/`imagequality` write | **FAIL** — `-102`, driver-side: 6-byte `0xd01b` rejected by hard 10/11-byte gate; no PUT ever sent | this file "Direct reproducer", #386 |
| K-1 II | Layer-B (pgphoto/Stage-2/Polaris) | AF and all ops | **UNRUN** — camera is on the PC, not the rig | — |
| K-01 | USB | Detect on PC or rig | **FAIL** — absent from both buses | this file §3 |
| K-01 | transport | sg / bsg availability | **sg impossible** (driver not in rig kernel); bsg possible but unproven | #379 comment 2026-11-29 |
| Rig | install | v121 firmware + kit | **PASS** — identity verified, port 8090 serving | this file §1 |
| Rig | wake | Bluetooth ping to `48:E7:DA:D4:B5:72` | **FAIL** — no BlueZ Device object, no LE advertisement, classic inquiry finds nothing; rig AP absent so SoC is asleep/unpowered | this file §7 |
| K-1 II | ARM emulation (harness) | loader/relocation on installed v121 bytes | **PASS** — sha matches manifest, 265 relocs / 0 unresolved, 0 stub calls; load only, not qualification | `k1ii-arm-harness-ceiling-20261129/FINDINGS.md` §3 |
| K-1 II | ARM emulation (harness) | lifecycle + v114 shutter admission suites | **PASS** — 237 passed / 0 skipped, but lifecycle fixtures are hash-bound to **v90** bytes | same §2 |
| K-1 II | harness PC gate at `089ae66c7` | autodetect, widget shape, ISO write, MF-drive response | **PASS** on the live body — 4 passed, 5 k3iii skips | same §4 gate 1 |
| K-1 II | harness PC gate at `089ae66c7` | `imageformat` write | **XFAIL(strict)** pinned — −102, #386 must flip to XPASS→error if fixed | same §4 gate 1 |
| K-1 II | harness PC gate at `089ae66c7` | bulb widget presence + B/bulb-timer baseline | **PASS** — `/main/actions/bulb` present, `bulb-seconds=20/1` stale report confirmed | same §4 gate 2 |
| K-1 II | harness PC gate at `089ae66c7` | timed-bulb duration accuracy (3 cases) | **PASS** — stale 20 s body report ignored; 1 s requested → 1 s applied cached, 6 s uncached (4.876 s walk) | same §8a |
| K-1 II | driver `089ae66c7` | `--delete-file` on a `/store_…/DCIM/…` path | **FAIL** — silent exit-0 no-op, `-6`, no PTP op sent; stock stack deletes the same object fine → libgphoto2 **#170** | same §8b |
| K-1 II | driver `089ae66c7` | RAW companion delivery with `capturetarget=Internal RAM` | **FAIL** — `companions=1`, JPEG only, no DNG; not a card-target artefact (#392) | same §8d |
| K-1 II | Layer-B via harness | any operation | **BLOCKED** — no USB host simulation in harness; ARM emulator excludes PTP/camera by design | same §5b |

No "Pentax supported" claim is made. No row above is marked PASS that was not directly observed.

---

## 7. BT ping to wake the rig — attempted, FAILED, and why it cannot work in this state

Requested at 2026-11-29 ~14:26Z so the K-3 III test on hub port `1-1.2` could resume. Ran the
documented recovery path rather than a bare `bluetoothctl connect`.

### First: `192.168.0.1` is not the rig right now

The rig was assumed reachable at `root@192.168.0.1` from §1. It is not:

| Probe | Result |
|---|---|
| `ping 192.168.0.1` | **replies**, ttl=63, ~3.8 ms |
| `ssh root@192.168.0.1:22` | **Connection refused** |
| TCP sweep `22 2222 8090 812 80 443 9090` | only **80** and **443** open; 22/8090/9090 closed |
| `curl -i http://192.168.0.1/` | `HTTP/1.0 302 Redirect`, `Server: GoAhead-Webs`, `Location: /login.html`, `Set-Cookie: preSession=` — a TP-Link admin console, not the Polaris WebUI |
| `ip neigh show 192.168.0.1` | **no ARP entry** — it is off-link, reached via the default gateway |

This is exactly the trap AGENTS.md warns about ("`192.168.0.1` is shared with the home cable
router"). The replies are the router, and every rig-specific port is closed on it. The workstation
is on the home LAN at `192.168.68.89/22` via `enp11s0`; `wlp8s0` is stuck on `tplink`
(`connecting (need authentication)`).

### Rig presence checks — all negative

| Check | Command | Result |
|---|---|---|
| AP broadcast | `nmcli -t -f BSSID,SSID,SIGNAL dev wifi list --rescan yes \| tr -d '\\' \| grep -iE "polaris\|48:E7:DA"` | **absent** — no `polaris_*`, no `48:E7:DA` |
| Rig on home LAN | `nmap -sn 192.168.68.0/22` + `ip neigh` | **not present** — MAC `48:E7:DA:D4:B5:73` appears in no ARP/neighbour entry |
| Preflight verdict | `./scripts/polaris-preflight.sh` | `VERDICT=ASLEEP no AP broadcast; the SoC is asleep or unpowered` (BLE absence deliberately not used as evidence) |

### The BT ping itself

`./scripts/restore-rig-bluez-entry.sh` (the documented recovery for the destroyed BlueZ entry):

```
[restore] no Device object for 48:E7:DA:D4:B5:72 — BlueZ will refuse to connect. Recreating.
[restore] classic discovery, 40 s (transport=public)
[restore] LE scan, 30 s
[NEW] Device 18:48:CA:5F:4C:91 PENTAX_5F4C91
[NEW] Device 60:D2:CD:16:6D:31 60-D2-CD-16-6D-31
[restore] discovery did not find it.
[restore] FAILED: still no Device object. Nothing to connect to.
```

The host radio is working — it discovered `PENTAX_5F4C91` (a Pentax body's BLE, unrelated to the
rig) and one other advertiser within 30 s. So this is **not** a deaf-radio false negative; the rig
answered nothing on either transport.

The bare wake pulse, verbatim, plus BlueZ state:

```
$ bluetoothctl connect 48:E7:DA:D4:B5:72
Device 48:E7:DA:D4:B5:72 not available

$ busctl tree org.bluez | grep -c dev_
0

$ bluetoothctl show | grep -E "Name|Powered"
        Name: beast
        Powered: yes
```

`Powered: yes` and a working radio, with **0** `dev_` objects — the exact state recorded on
2026-11-27 in `docs/CURRENT-STATE.md`. It has not self-healed in the two days since.

### Why the BT ping cannot wake it, stated plainly

Three independent blockers, all already documented in `docs/CURRENT-STATE.md` ("Active blocker —
BLE wake is impossible"), now re-confirmed live:

1. **The rig never advertises LE.** Firmware defect: `SP_BlueSetAdvertiseState: advertise on` →
   `Failed to register advertising object` on every boot. Nothing for a BLE client to find.
2. **The BlueZ Device object is gone** (deleted by `bluetoothctl remove` on 2026-10-27) and BlueZ
   refuses to connect to an address it has no object for — `Device ... not available`. Discovery is
   the only way to recreate it, and discovery is blocked by (1).
3. **Chicken-and-egg.** The recovery script's own header says it "requires the rig powered on: BLE
   cannot wake a hard-off SoC". With no AP broadcast, the SoC is asleep or unpowered, so even the
   BR/EDR fallback (`PSCAN ISCAN`) has nothing listening. Classic inquiry found nothing for the
   same reason.

`--file` (path 3, hand-writing `/var/lib/bluetooth/<adapter>/dev_48_E7_DA_D4_B5_72/info`) was **not**
run: `sudo -n true` reports *"a password is required"*, and per the script it is a last resort that
still needs the rig awake to be useful — it restores an object to connect *to*, it does not power
the device on.

### What actually unblocks the K-3 III test

The wake path is not the blocker to solve in software tonight — physical state is:

1. **Power the rig on** (press/hold its power button, or confirm its battery isn't flat). Watch for
   `nmcli ... dev wifi list | tr -d '\' | grep polaris` to return `polaris_d13e86`.
2. Once awake, SSH returns on the rig's own address and the K-3 III test on hub port `1-1.2` can run
   — that port is the known-good route (`rig-identity-and-k3iii-port-20261127/FINDINGS.md` §2: both
   bodies always enumerated on Bus 001 behind the `1a40:0101` hub; Bus 002 / direct USB-C has never
   enumerated anything in this project's entire evidence history).
3. Wake from Linux stays **blocked-on-firmware** regardless. A phone that still holds the bond can
   connect over BR/EDR and that connection is what pulls the SoC up; re-pairing from a phone also
   recreates the BlueZ object on this host only if the rig later advertises.

Nothing was flashed, pushed or written to the rig in this section. No `power/control` change was
made (none was possible — the rig is unreachable). K-3 III rows in §6 remain **BLOCKED**, not passed.
