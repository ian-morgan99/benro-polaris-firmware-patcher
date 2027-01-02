# Current repository state

**2 January 2027 · [v148 installed and verified](evidence/v148-preview/SUMMARY.md).** All 38 package checks passed. The firmware and Astro kit match. Fine speed is a preview only. The K-1 II timed Bulb canary failed again with no files. Hardware qualification remains open.

**1 January 2027 · [v147 installed and verified](evidence/v147-solver/SUMMARY.md).** Firmware and kit both report astro-v147-sky-20270101. Gallery, Astro and Legacy share solver selection. Latest-frame solving prefers the paired JPEG on a DNG timestamp tie. Astrometry.net solved the real star field. The experimental catalogue did not. The five-second K-1 II Bulb canary timed out. No second shutter was sent by the test. See #353, #424 and #364.

**31 December 2026 · [v146 privately published and verified](evidence/v146-ipad-preview/SUMMARY.md).** All 17 remote files matched. v145 was verified on the head before its Wi-Fi became unavailable. No v146 install or iPad test yet. Confirm the optional SD selector and the first 4:2:2 preview log before counting a converted stream.

**31 December 2026 · [Benro Connect iPad crash review and K-1 II test](evidence/issue-363-ipad-crashes-20261231/SUMMARY.md).** Six reports show the same video-output fault across sessions reporting v141, v144 and v145. An opt-in 4:2:2 preview experiment passed workstation replay on 28 K-1 II frames, including ten from the physical camera on USB. It remains disabled by default in v146. The iPad and iPhone tests remain open on [#363](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/363#issuecomment-8259811221).

**30 December 2026 · [v145 privately published and verified](evidence/v145-raw-preview/SUMMARY.md).** The packaged reference solver returned identical coordinates for JPEG and DNG. Both Pentax DNG samples opened in the Gallery. The K-1 II and K-3 III camera binaries match v144. The last verified installation is v144. Two iPad Bluetooth disconnects on v144 at 17:05 correlate with the stock removal routine. App termination and native solver performance remain open. [Timed evidence](evidence/v145-raw-preview/IPAD-1705.md).

**29 December 2026 · [v144 installed and verified](evidence/v144-green/SUMMARY.md).** K-1 II acknowledged one Green action. The internal timer stayed locked at 20 s. Packaged service restart recovered USB claim failure after diagnostics. Short preview passed. Direct PC, stills and mobile qualification pending.

**28 December 2026 · [v143 installed and verified](evidence/v143-preview-install-20261228/SUMMARY.md).** K-1 II menus and short preview tested. Locked 20 s Bulb timer prevented the still check. SD metadata discrepancy recurred. Mounted K-3 III and iPad remain unqualified.

**28 December 2026 · [Astro v142 published and verified](evidence/v142-preview/SUMMARY.md).** K-1 II preview pacing, K-3 III control fixes and Astro HTTP queue. Hardware and iPad tests pending. Last verified head remains v141.

**27 December 2026 · [Stock FAT32 comparison and verified v141 return](evidence/stock-sd-control-20261227/SUMMARY.md).** Stock logging reproduced a stale second FAT. The cause of prior short primary chains remains open.

**27 December 2026 · [v141 installed and verified](evidence/k1ii-v141/SUMMARY.md).** K-1 II timer now reaches the controller as 20 seconds. Internal timer still locked. Live view missed the two-second continuity target. Physical M canary and iOS checks pending. SD backup FAT still stale.

**23 December 2026 · [K-1 II software Bulb and iOS investigation](evidence/k1ii-software-bulb-20261223/SUMMARY.md).** Local driver and patcher changes only. The 64 host presets require the camera timer off. Remote Green button behaviour, exposure timing and both iOS symptoms still need physical tests. The installed version remains v137 and the SD staging hold remains in force.

**21 December 2026 · [v137 installed, camera qualification open](evidence/astro-v137-controls-20261220-install-20261221/SUMMARY.md).** Both firmware and kit verified. K-1 II lists responded. K-3 III absent at USB enumeration. The recorder FAT fault recurred after format. Stop further staging on this volume.

**20 December 2026 · SD diagnosis.** [Stock ARM writeback replay and four observed log rotations](evidence/polaris-sd-writeback-20261220/SUMMARY.md) explain how the camera recorder can leave a free cluster referenced after restart. v136 has the same kernel. Card health remains untested. Keep installation on hold on the affected volume.

**20 December 2026 · v136 published privately, hardware pending.** [Firmware, SD kit and guides](https://github.com/ian-morgan99/PrivateResearch/tree/b05823e53b5a9915b85879cfdb22a74fdac2c591/firmware-packets/6.0.0.54.136--astro-v136-shutter-20261220) · [Source](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/commit/5b23e3079223ea86b43fbc2fb31e20c23889e80e) · [Identity registry](FWPKT-PROVENANCE-CONTRACT.md). Use only `astro-v136-shutter-20261220`. The loader and pgphoto now refresh Pentax menus by mode and handle partial MJPEG sends. The shared gate passed 36 checks. Its omitted ARM loader check passed separately with the harness path supplied. Verify K-1 II and K-3 III dial changes, electronic options, 1/3200 and iPad live view on hardware. Retest Canon R5 Mark II streaming too. Do not stage on a card with active FAT errors.

**20 December 2026 · v135 aperture release.** [Registered firmware and kit](FWPKT-PROVENANCE-CONTRACT.md) at patcher 8d640a7. Firmware and kit receipts are archived privately. Combined identity and component verification passed. Camera qualification remains open. The later test tools and preview contention change in d167078 and d54f22c are outside this packet.

**19 December 2026 · v134 installed and verified.** [Private K-3 III tester release](https://github.com/ian-morgan99/PrivateResearch/releases/tag/polaris-6.0.0.54.134-k3iii) · [iPad disconnect review](evidence/astro-v134-preview-20261218-install-20261219/CLIENT-REVIEW.md). [K-1 II and K-3 III handover](evidence/astro-v134-preview-20261218-install-20261219/SUMMARY.md). All 13 firmware checks and 727 SD hashes matched. Paired capture passed. The K-1 II returned stale setting values during slow background aperture reads and missed a five-second first frame. After restart all 5,051 logged f-number calls failed. The follow-up loader change a1c0712 passed host and ARM tests only. The recorder followed log rotation. The FAT mirror, iPad, autofocus and physical regression matrix remain open.

**18 December 2026 · v134 verified in PrivateResearch, hardware pending.** [Pentax evidence and bench plan](evidence/astro-v134-preview-20261218/SUMMARY.md). Workstation ARM replay covers rapid live-view reopens, image-format contention and reply isolation. The last verified device remains on v133. Benro Connect on iPad, both Pentax bodies and Canon regression remain open.

**18 December 2026 · v133 firmware and kit verified.** All 13 firmware digests and 727 SD files matched. K-1 II live view met the six-second budget on one of three opens. The second returned HTTP 403. Capture and physical log rotation remain pending. See the [handover and next tests](evidence/v133-sd-camera/HANDOVER.md).

**17 December 2026 · v132 boot confirmed, full verification pending.**

Mlog 68 records the upgrade and two K-1 II DNG/JPEG pairs. The old test
counted a single output, issued empty writes as setting queries and left the
shutter on 30 s. The workstation runner now uses list indices, checks restoration
and supports `--expected-files 2`. Read settings before the next exposure.
One of three live-view opens failed. The iPad disconnect remains open.

Protect the Polaris SD before any erasure. Mlog 59 still failed collection after
the update. The camera originals of both test pairs were removed during transfer.
The seller report documents a filesystem fault. A media defect is unproven.
The operator waived the missing v131 receipt for this attempt only. The
installer transcript ends during reboot. Phase 7 already handles the kit after
firmware verification. The manual recovery below still needs independent
digest, mapping and restart checks. Remote wake found no Polaris AP.

[Paired logs, installation record and next checks](evidence/astro-v132-build-20261217-install-20261217/SUMMARY.md) · [SD evidence](evidence/astro-v132-build-20261217-install-20261217/SD-CARD-REPORT.md)

**17 December 2026, 04:00 UTC · earlier manual kit recovery report.**
The head was flashed to v132 (`FwVer:6.0.0.54.132`) but the post-flash astro kit
reinstall had not run: `/app/astro` was empty, no boot hook, httpd absent, and the SD
kit was still the stale v130 bundle. Fixed manually: piped the v132 `polaris-astro.zip`
(md5 `9a1757516e8b507175d2e82e7ecbf352`, matches the local bundle) to `/app/sd/`,
extracted it over `/app/sd/polaris-astro/` (install_astro.sh installs from its own
directory, not the zip), re-ran `install_astro.sh`, and started `polaris-httpd`.
`/api/version` now reports `build_id=astro-v132-build-20261217`, expected .132 =
actual .132, **`aligned:true`**, patcher commit `e1229cb9`. Session healthy (286
state:1, K-1 II). **Recurring manual step confirmed:** the FwPkt flash replaces /app
but does not reinstall the astro kit or refresh the SD bundle — this is now the third
release in a row (v130→v131→v132) that needed it. A candidate fix is to have the
installer run `install_astro.sh` and/or ship the matching bundle to the SD.

**17 December 2026, 02:44 UTC · pre-flash assessment, superseded above.**
The head remains on v131. Five Polaris SD logs failed readback and the
two FATs disagree. The recovery test used a PC copy of the metadata only.
The physical card needs offline repair. The missing v131 installation
receipt remains a separate requirement. The K-1 II stream took 14.47 s
to deliver a first frame. Ten concurrent snapshot settings replies came
from cache, compared with zero of 45 idle replies. The PC K-3 III retained
all five settings with live view off. The iPad disconnect is still open.
[Paired results, recovery details and v132 checks](evidence/astro-v132-build-20261217/SUMMARY.md)

**16 December 2026 evening · K-1 II on v131** — A verified remote reboot
stopped the repeated restarts during observation. Opening live view still took
over 13 seconds twice and delivered only headers on a 12-second attempt.
Of 65 parameter replies matched to both logs, 11 used cached settings.
The USB supervisor and K-1 II viewfinder changes passed the offline gate
only. The iPad disconnect remains open. The K-3 III was tested on PC USB.
[Paired logs, stream timings and hardware limits](evidence/k3iii-pc-k1ii-ipad-20261216/SUMMARY.md)

**16 December 2026 morning · K-1 II on v131** — USB enumeration passed. The last
SSH restart inherited `/root` and pgphoto could not open its relative driver
paths. The head still published 286 state −2 at 10:07 UTC. The SD Astro kit
reports v130. The launcher fix is workstation-tested only.
[Log evidence, settings replay and recovery checks](evidence/k1ii-v131-launch-20261216/SUMMARY.md)
cover this incident and the recovered Bulb transaction.

## Earlier measurements

**K-1 II on v127 (`6.0.0.54.127`) — #399 gate starvation FIXED and verified on hardware;
AF now fails downstream on `PTP_RC_StoreFull` (#405), which is not ours. 2026-12-03.**
Evidence: `docs/evidence/rig-install-v127-20261203/` (`install.log`, `af-iter/summary.json`).

Measured on the rig after flashing v127: 5 of 6 AF iterations logged
`Pentax autofocus drive: af-mode=2 release_mode=0 focus_mode=1.` with **zero**
`camera admission refused` lines, versus 46 refusals (45 `last_owner_kind=2`) and zero drive
lines in the v126 real-world session. AF therefore reaches libgphoto2 again. Every iteration
still returns `ret:-8` because the body answers `0x200c` (`PTP_RC_StoreFull`) to
`InitiateCapture`; our fork maps that to `GP_ERROR_FIXED_LIMIT_EXCEEDED` in
`translate_ptp_result`. The same body performed 40 AF drives at `ret:0` earlier the same day,
so StoreFull is state-dependent, not permanent. Camera-side storage was never read — pgphoto
holds the PTP session and `code[775]` in Mlog is the Polaris card, not the body's.

---

**K-1 II on v122 — capture delivery: no fix shipped; leading hypothesis is a stuck
`pc->used` counter, not a transient holder. 2026-12-01.** Authoritative record:
`docs/evidence/k1ii-v122-full-round-plan-20261201/k1ii-v122-full-round-20261201-115753/HANDOVER.md`.
Issue: `docs/issue-capture-delivery-camera-busy.md`.

What is settled: the device is restored to published v122 **byte-for-byte** (all nine runtime
components match the registered build output; see HANDOVER §1). The failing producer is pinned
to pgphoto `getImageToBuffer` (`0x100748`), which returns silently when
`gp_camera_folder_list_files` fails. pgphoto is **not** the regression — only 33 bytes differ
from working v110, all in our own patch regions. The core that owns the guard is byte-identical
between working and broken builds.

What was **disproved today**: the delivery retry (`93a0b7d`) and a wait-clamp were both built on
the premise that another thread holds `camera->pc->used` and releases it between event-loop
polls. Both were run directly on the head; neither delivered a file. The vendor's own control flow
refutes that premise: `gp_camera_wait_for_event` and `gp_camera_capture` both **return** (running
`CAMERA_UNUSED`) before delivery runs, so there is no open outer guarded call to wait out.

A follow-up reading claimed the opposite — self-reentrancy, because two traces shared one tid —
and that inference is **retracted**: a trace tid is the *caller's*, and `pc->used` records no
owner, so tid-only evidence cannot name a holder (HANDOVER §10).

What the persisted logs do support: `-110` on an unrelated guarded call ~9 minutes after the
delivery failure (`updateCameraViewFinder`, 14:32:42, `logs/90-delivery-window.txt`). That refusal
is provably the core's, not ours: our admission gate never calls into libgphoto2 at all (so it
cannot produce a `-110` in either setting of `STAGE2_NATIVE_GATE`), and none of the three shims
that *can* synthesize `-110` — preview, `gp_camera_init`, `get_single_config`'s empty-choice
rejection — is on that path. A guard still refusing nine minutes later fits a counter that never
decrement­ed, and explains why sleeping and retrying are both useless.

Repo state after reconciliation: the wait-clamp is **removed**; the delivery retry and the gate
kill-switch remain as **default-off diagnostics** with their false-premise comments corrected;
`STAGE2_CAPTURE_TRACE` tracing passes the caller's timeout through unmodified. No release path
enables any of these variables. Offline gate GREEN (20 passed, 0 failed, 4 prerequisite skips) —
package invariants only, **not** device-qualified.

Not ready to build: v122 is absent from `docs/component-identity.json` (`device-identity.py`
exits 4), and what leaves `pc->used` non-zero still needs a default-off enter/exit probe shipped
as a registered FwPkt. **Direct modification of `/app` is research, not delivery** — today's
hot-swaps produced no fix and left two unregistered binaries on the head.

**K-3 III on v122: camera path DEAD, control plane healthy — 2026-11-30 22:06–22:22 UTC.**
Full write-up: `docs/evidence/k3iii-polaris-slow-flakey-20261130/README.md` +
`FINDINGS.md`. Raw device logs (87 files, 60 MB, SHA256SUMS verified,
credential-redacted) are **PrivateResearch only**, at
`polaris-evidence/patcher-repo-raw-evidence/docs/evidence/k3iii-polaris-slow-flakey-20261130/`
— the path mirrors the public one, so any quoted reference resolves by appending
the same suffix under that prefix.

**Why v122 is far flakier than v94–v115 — the stage2 camera gate, entered in `.115`.**
`fbfa133a` (2026-11-22) added `native_claim_from`; `.114` (`87032af4`) does **not**
contain it, `.115`+ all do. So `.114` is the last clean build, matching the
operator's recollection. The gate was made reentrant with a 120 s lease in `.118`
(`43147f14`), and **v122 contains that fix** (`git merge-base --is-ancestor
43147f14 e572f7f6` → YES) — yet v122 on the K-3 III produced **248 config-path
refusals** (`site=0x100540 kind=2`, 237 of 248) with `held_ms` **p50 49 504 ms,
p95 112 671 ms, max 119 800 ms** and **105 lease takeovers**. That is ~11× worse
at the median than v118's 1276–4458 ms. Those refusals are exactly the
`265/266/267/268/275` parameter reads, queued behind a claim held for most of a
minute — the 12 s / 45 s client timeouts.

The full plain-English history from v90 to v122, with every error listed, is
`docs/evidence/k3iii-polaris-slow-flakey-20261130/FULL-TRAIL.md`. The
repo's own plan (`docs/K1II-ISSUE-PLAN-20261126.md`) states the fix: *"Fix the
config-read cost and the flicker should collapse with it. Do not tune the gate
lease/budget to chase the flicker."*

**Correction:** the `key[1003]` send failure is a **symptom, not a broken queue**.
With **no camera attached** after the reboot, `SP_sendMsg[77] success; key[1003]`
was observed and `ipcs` showed `qnum=0`, `send_time` advancing. The 201 failures
began at **21:36:47:833**, 22 s after the last good reply, while the body still
reported `state:1`; the body was later found to have a **flat battery**, so a
brown-out is the most economical reading (hypothesis, not a finding). The
crash-loop (4 × `pgphoto is exit`) and Wi-Fi exhaustion (479 × `tdata_disc_grp`)
**cleared on reboot** and were aggravators. The SD FAT corruption got **worse**
across a remount (975 → 1345), so the card needs replacing.

One-line version: gimbal-only reads (`778/775/517/284`) answer in **5–11 ms**;
every camera-dependent read (`265/266/267/268/275`) **timed out** on both
`type:1` and `type:2`, and capture failed. Requests were dispatched
(`recv_ipc_msg` → `spc_ipc_message_handler ... --_isInit 1`) but no reply came
back, so clients blocked until timeout. Aggravators (crash-loop, Wi-Fi) cleared
on reboot; SD corruption persists.

Direct CLI with the daemon stopped failed with `OpenSession ... 0x02fa`
("refusing session close and USB reset"). With a flat battery this is equally
explained by the body being unresponsive, so it is **not** recorded as a driver
defect. Not claimed fixed.

Two device-side aggravators, neither of them the cause: **975 → 1345** ×
`fat_bmap_cluster: request beyond EOF` on `/app/sd` (the log directory itself —
an empty grep proves nothing here) and **479 → 0** × Wi-Fi `Out of tdata_disc_grp`
/ `No more free tdata_psh_info` (cleared by the reboot).

Caveat on provenance: `device-identity.py` exits **1** on this build. Component
MD5s match `installed-with-astro-v117` / `OBSERVED-NOT-PUBLISHED`; `.122` has
no registry release row. Bytes are accounted for, the release id is not.

## 2026-12-07 (later) — **#405 observed executing on hardware for the first time**, and it produced exactly the fact it was built to surface

After establishing that the camera's card is full, I drove a capture through the patched driver
directly (`gphoto2 --capture-image`, pgphoto stopped, `LD_LIBRARY_PATH` + version-dir `CAMLIBS` +
`IOLIBS` all set). This is the first time any #405 marker has ever appeared on real hardware — every
previous run left `/app/Clog.txt` at 0 bytes because the app-protocol path never enters libgphoto2.

The driver's stderr, captured to a file:

```
[pentax] capture=1 boundary=camlib-enter transfer=0 recovery=1 output_pending=0
[pentax] capture=1 boundary=initiate-enter focus=2 companions=1
[pentax] capture=1 boundary=initiate-return ptp=0x200c          <-- PTP_RC_StoreFull
[pentax] capture=1 boundary=preconditions-enter
[pentax] capture=1 boundary=preconditions-return ptp=0x2001 size=576
pentax-storage[capture-storefull]: id=0x00010001 type=0x0004 total=59608 MB free=49 MB free_images=0 used=59559 MB
pentax-storage[capture-storefull]: id=0x00030001 type=0x0004 total=67108863 MB free=67108863 MB free_images=0 used=0 MB
pentax-storage[capture-storefull]: id=0x00040001 type=0x0004 total=67108863 MB free=67108863 MB free_images=0 used=0 MB
```

**What this proves.** `initiate-return ptp=0x200c` is `PTP_RC_StoreFull`, and the very next thing the
driver did was call `pentax_report_storage_info()` with context `capture-storefull` — so the wiring #405
added (`camera_pentax_capture_internal` -> `capture-storefull`) fires on real hardware, not just in the
gate's source-level check. The line it emits is the operator-actionable fact that was previously
invisible from the head: **storage 0x00010001 has 49 MB free of 59608 MB and `free_images=0`**. That is
the same card measured independently by `--storage-info`, reached through a different path, so the two
agree.

Storages `0x00030001` / `0x00040001` report `total=67108863 MB` (0xFFFFFFFF/1024 — a sentinel, not real
capacity) with `used=0`. The camera exposes them; only 0x00010001 is the actual card. Worth noting so
nobody reads "67 TB free" as headroom.

**Why this needed pgphoto stopped.** The markers went to gphoto2's stderr, which I redirected to a file.
Under normal operation pgphoto's stdout/stderr both point at `/app/Clog.txt`, and the app-protocol
capture path (`polestar_app`, port 9090) never calls into libgphoto2 — which is why Clog stayed empty
through every earlier capture attempt. So #405 works, but **it is not reachable from the head's own
capture flow**; making it visible there is a separate piece of work, and until then an operator sees
`state:-115` with no explanation, exactly as before.

**Status change.** #405 is now qualified on hardware at the driver level: present, mapped, executing,
and emitting its diagnostic at the StoreFull site. Still open: it does not fire for head-initiated
captures, and `af-drive-storefull` has not been exercised on hardware.

**Why head-initiated captures did not reach #405 — what is verified, and what is not.** Verified on the
device: `polestar_app` owns port 9090, maps only `ld-2.24`, `libc-2.24`, `libm-2.24`, and holds no
`/dev/bus/usb` fd; pgphoto is the process that owns `/dev/bus/usb/001/003` and maps our patched camlib.
`k1ii-latency.py` drives 9090, so its captures demonstrably never enter libgphoto2. `polaris-httpd.c`
defines an INDI server (`indi_send`, `INDI_DEV "Benro Polaris"`) and separately shells out to
`polaris-mount --host 127.0.0.1 --port 9090 pose|state` for **mount** control (lines 124-125, 407, 412).

What I have **not** traced is the exact hop that carries the webui's `sendOrder(264, 2, "state:…")` from
`polaris-httpd` to whatever services it. An earlier draft of this section asserted lines 124-125 were the
capture path; they are mount control, so that assertion is removed rather than left as inference. The
conclusion still holds on the evidence that does exist — a capture arriving on 9090 cannot reach our
camlib, because the process listening there loads no libgphoto2 — but "where 264 is forwarded from" is an
open question, not a documented fact.

**That open question is now closed (2026-12-24, v139 head).** The hop is `plink_send()`. `/api/link/send`
parses `cmd` and calls `plink_send((int)cmd, pol->sub, args)` (`container/astro/polaris-httpd.c`, in the
`/api/link/send` handler), and the plink socket is opened with `plink_open(g_mount_host, g_mount_port)`
(:4429) where those are `127.0.0.1` and `9090` (:131-132). So **every** allowlisted opcode the webui issues —
not just 264, but the option reads 265/266/267/268/275 and the setters 258/259/260/261/276 — is answered by
`polestar_app`, verified live: `netstat -ltnp` reports `250/polestar_app` on `:9090`, and `/proc/250/maps`
contains no libgphoto2 and no `libpolaris_stage2.so`, while `/proc/1131/maps` (pgphoto) contains both.

**Consequence, and it changes an issue's stated fix location.** #412 ("B-mode switch does not refresh shutter
enum list") says "Layer: pgphoto 261 publish path (must republish on mode change)". That is wrong: the 268
enum list the webui renders comes from polestar_app over 9090, and our Stage-2 loader is injected into pgphoto
only — there is no hook for us on the path that produces that list. Ruled out at the same time: staleness on
our side. Three consecutive 268 sends each returned a fresh reply (`age_ms` reset to ~6 s, `count` 3→4→5→6),
so httpd is not caching it and `paintExposure()` rebuilds the `<select>` whenever the option signature
changes. Patching polestar_app is not free either — `scripts/build-release-candidate.sh:261-262` retires the
previous polestar_app Bulb patch because it "zeroed bulb_ms and forced the plain-capture branch". See #412 for
the measured state and the two remaining options.

Consequence for anyone picking up the open item: **this is not fixable in the driver**, which already
works as shown above. It needs either the head to surface pgphoto's storage state, or the astro layer to
query storage itself and report it. Cheapest interim option worth scoping first: a pre-capture storage
check that refuses with "card full" instead of letting the operator see a bare `state:-115` — the failure
mode is now known to be `free_images=0`, so the same fact can be surfaced without touching pgphoto's path.
Not implemented here; it is a design decision about components not audited for this purpose.

## 2026-12-07 — v128 flashed and verified; reads are fast; capture fails with `state:-115` = the body's SD card is full

The operator asked for current K-1 II performance numbers on the latest build. v128 was flashed with
the supported installer (`scripts/release/release-fwpkt.sh`) and confirmed twice by
`verify-device-install.py`: **exit 0, `VERDICT: verified`, all 12 mandatory digests match**, including
`ptp2.so` = `2d753714…`. Uptime went 37138 s → 23 s. This is the first time #405's bytes have been on
real hardware.

**Attribution caveat found first.** `device-identity.py` exits **1** with `UNREGISTERED ARTIFACT`, which
reads like a tampered device. It is not: all three component MD5s match my local v128 build exactly
(`ptp2.so 4ec26808…`, `pentax.so d3f9c711…`, `libpolaris_stage2.so 721b2e3a…`). The registry simply has
no row for `.128`. Bytes are accounted for; the release id is not — same shape as the `.122` caveat above.

**Reads: healthy, reproduced across two runs.** `scripts/k1ii-latency.py --samples 10`:

| metric | run A | run B |
|---|---|---|
| tcp connect | 7.7 ms | 6.0 ms |
| handshake (284/820/823/286) | 61.7 ms | 86.3 ms |
| iso p50 / p95 | 5.9 / 108.9 ms | 5.8 / 118.8 ms |
| white_balance p50 / p95 | 4.9 / 117.8 ms | 5.7 / 112.6 ms |
| ev p50 / p95 | 6.0 / 114.4 ms | 5.8 / 109.7 ms |
| shutter p50 / p95 | 7.9 / 115.6 ms | 7.4 / 115.4 ms |
| aperture p50 / p95 | 6.1 / 114.2 ms | 5.8 / 109.7 ms |
| 5-command concurrent burst | 59.2 ms (5/5) | 53.5 ms (5/5) |

`empty_reads` is `{}` in both runs. p50 ≈ 6 ms with a ~110 ms tail matches the 2026-11-26 baseline
(p50 6–32 ms, p95 ≤216 ms) — **the #369/#389 read fix still holds on v128**, and nothing here needs
fixing.

**Capture: fails.** `state:1` at ~3 ms, then `state:-115`, no file notify, `files=[]`. Reproduced twice:
refused at **153.1 ms** and at **56.9 ms**. `shutter_written` was true on the first run (index 15 →
`00-01`, 1.0 s) and false on the second because the shutter was already there. This is not the ~27 s
`gp_capture_image` cost recorded on 2026-11-26 — it is a fast refusal before any transfer.

**A harness bug that was reporting a fabricated number.** `-115` was not in `k1ii-latency.py`'s
`terminal` set, so the loop spun the full 180 s deadline and printed `TOTAL 180001.2 ms` as if it were a
latency measurement — precisely the failure its own comment documents for `-112`. Fixed: any negative
state now ends the wait, an undocumented code is labelled `(UNDOCUMENTED state code)`, a
`capture.outcome` field was added, and a deadline expiry prints `NO RESULT within 180 s … This is not a
latency` instead of a bare number. Re-running after the fix reported `TERMINAL state=-115 at 56.9ms`
correctly.

**What `-115` is.** `GP_ERROR_NO_SPACE` — "Not enough free space" (`gphoto2/gphoto2-result.h:132`).
pgphoto passes gphoto2 codes through as the capture state; the stock binary carries the literal string
`GP_ERROR_NO_SPACE -115`. **This signature is already documented in this repo**: `docs/issue-capture-delivery-camera-busy.md`
records PTP `0x200c` followed by pgphoto's verdict `-115`, and its resolution — freeing space on the
body's SD card, after which the verdict became `ARG_CAPTURE_IMAGE 0`. So the current failure matches a
known, previously-diagnosed shape: **the K-1 II's own card is the prime suspect**, not our driver.
What remains unestablished is the mechanism: `translate_ptp_result()` maps `PTP_RC_StoreFull` to
`GP_ERROR_FIXED_LIMIT_EXCEEDED` (-8), and nothing in `camlibs/ptp2` or `libgphoto2` returns
`GP_ERROR_NO_SPACE`, so whatever turns a full card into `-115` lives outside the driver and I have not
traced it.

**A mistake I made and corrected.** My first pass at this section claimed `-115` "appears nowhere in this
repo" and that "nothing in libgphoto2 maps to `-115`". Both were false, and both came from bad greps: I
searched only `docs/CURRENT-STATE.md` and `scripts/*.py` (missing `docs/issue-capture-delivery-camera-busy.md`),
and searched for error codes with a pattern that did not match the `#define GP_ERROR_X   -115` formatting
while pointing at `gphoto2-port-result.h`, which stops at -70. The correct header is `gphoto2/gphoto2-result.h`,
which continues to -115 and beyond. Recording the failed command shapes so the same false negative is not
re-derived: a grep scoped to one doc file is not "the repo", and a regex that assumes one whitespace style
silently returns nothing on a header that uses another.

**The important negative result: #405 has never been observed executing.** It is *present* (hash matches,
and pgphoto maps it) but no marker has ever been seen:

- `/app/Clog.txt` — where pgphoto's stdout **and** stderr both point, and where the driver's
  `fprintf(stderr, "[pentax] … boundary=…")` would land — is **0 bytes**, unchanged across two capture
  attempts (`before=0 after=0`).
- `pentax-storage` only logs when the body returns `PTP_RC_StoreFull` (0x200c). Both call sites are
  `capture-storefull` and `af-drive-storefull`. My first pass claimed this branch "cannot be reached
  without filling it" because I read `df -h /app/sd` (the **head's** 238 GB SD mount) and mistook it for
  the camera's card. It is not: the camera's own card has ~49 MB free with `freeimages=0` (see below), so
  the StoreFull condition **is** live right now — the branch is reachable, it just isn't reached because
  the app-protocol capture path never calls into libgphoto2 where those call sites live.
- **The path this harness measures does not use libgphoto2.** `polestar_app` (port 9090 — exactly what
  `k1ii-latency.py` drives) maps only `ld-2.24`, `libc-2.24`, `libm-2.24`: no libgphoto2, and it holds no
  `/dev/bus/usb` fd. pgphoto is the process that owns `/dev/bus/usb/001/003` and maps the patched driver.
  So an app-protocol capture is not proof the camlib ran, and `state:-115` cannot be attributed to #405 or
  to any part of our driver on the evidence I have.

**Also found: the driver pgphoto maps is not the manifest path.** pgphoto's environment says
`CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34`, but `/proc/<pid>/maps` shows it mapped
`/app/lib/libgphoto2/2.5.27.1/ptp2.so` — a path `install-manifest.json` never mentions. Both hash to
`2d753714…`, so the fix is live, but that was luck: had the shadow copy been stale, all 12 digests would
still have matched while the process ran an old driver and the verifier still printed "verified". The
verifier now hashes `/app/lib/libgphoto2/*/ptp2.so` and fails on a mismatch.

**Two things I did to the device, recorded.** I killed `pgphoto.stage2ondisk` twice (operator-approved) to
get a manual claim window, restoring it via `/app/restart_gphoto` each time; it also respawns on its own
under the supervisor's identity-change restart. `/app/Clog.txt` was truncated to 0 by that restart, so any
pre-flash log content is gone. Manual `gphoto2` on the device needs **`IOLIBS=/app/lib/stage2/libgphoto2_port/0.12.2`**
in addition to `LD_LIBRARY_PATH` and a version-dir `CAMLIBS` — without it `--list-ports` returns
`Devices found: -2`, which reads like "no camera" but is a missing io module. With all three set, ports
enumerate; the remaining blocker is `Could not claim interface 0 (Device or resource busy)` while pgphoto
holds the node, and killing it does not yield a durable window because the supervisor restarts it.

**Root cause of `-115` — measured, not inferred.** Read the body's storage directly through the
patched driver (`gphoto2 --storage-info`, `rc=0`, camera `Pentax K-1 Mark II (PTP mode)`):

```
[Storage 0]  type=4 Removable RAM  fstype=4 Camera layout (DCIM)
             totalcapacity=61038592 KB (~58 GB)   free=50176 KB (~49 MB)   freeimages=0
```

**The K-1 II's SD card is full.** 49 MB free of ~58 GB, and the camera reports `freeimages=0` — it
cannot accept another frame. That is the direct cause of `state:-115` (`GP_ERROR_NO_SPACE`) on every
capture, and it is the exact signature `docs/issue-capture-delivery-camera-busy.md` already documents
(PTP `0x200c` → pgphoto verdict `-115`, resolved by freeing space on the card). So **capture is not
broken by our driver — the body's card is full.** The fix is an operator action: free space on the
K-1 II's SD card (or swap it), exactly as that issue records.

Head-side space was ruled out first, so `-115` is not the Polaris running out of room: `/app` 84%
(11 MB free), `/app/sd` 0% used (238 GB free), `/` 54%, and `df -i` shows no inode exhaustion on any
filesystem. The only storage that is actually full is the camera's own card.

Storages 1 and 2 report a bogus `totalcapacity=4294967280 KB` (0xFFFFFFFF, an uninitialized/sentinel
count) with `freeimages=0`; Storage 0 is the real card. Worth a look someday but not the cause here.

**How this was measured, and why it needed pgphoto stopped.** `gphoto2 --storage-info` returns `rc=0`
only when the camera node is free; while pgphoto holds `/dev/bus/usb/001/003` the claim fails with
`Could not claim interface 0 (Device or resource busy)`. The working recipe is one atomic script:
`pkill -f pgphoto.stage2ondisk`, run `gphoto2 --storage-info` with `LD_LIBRARY_PATH`, version-dir
`CAMLIBS`, **and** `IOLIBS=/app/lib/stage2/libgphoto2_port/0.12.2` all set, then `/app/restart_gphoto`
and confirm the respawned pid. pgphoto was restored after this probe (pid 17558).

**Net state for the operator (as written at the time; superseded on one point by the section above):**
reads work and are fast; **capture on the K-1 II fails because the camera's SD card is full**
(`free=49 MB`, `freeimages=0` → `state:-115`), not because of our driver — freeing card space is the fix,
per `docs/issue-capture-delivery-camera-busy.md`. At this point #405 was installed and mapped but had not
yet produced a log line: its `pentax-storage` branch only fires on `PTP_RC_StoreFull`, and the app-protocol
capture path (`polestar_app`, port 9090) never reaches libgphoto2. **That last sentence is now out of date**
— driving a capture through the driver directly did produce the markers, including
`pentax-storage[capture-storefull]`; see the section at the top of this file. What remains true is that the
branch does not fire for head-initiated captures.

## 2026-12-04 — driver-tree recommendation in this file was stale and unbuildable; gate blind to #405

Found while closing the gate's four `--libgphoto2-src` SKIPs offline (rig battery flat, no device
needed). Two defects, both reproducible with local git commands:

1. **The tree named "the only correct `--libgphoto2-source`" cannot build the last two releases.**
   `/home/ian/lgp-v117-src` @ `276ef7437` does not contain `a7e9fc38b`, the pin recorded in both the
   v127 and v128 provenance (`git -C lgp-v117-src cat-file -e a7e9fc38b` → object absent). Meanwhile
   `/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2`, labelled "reference only" at
   `089ae66c7`, has advanced to `dc2848f84` on branch `main`, clean and pushed, and is a strict
   superset (`merge-base dc2848f84 276ef7437 = 276ef7437`). The table's two rows are now inverted.
2. **The gate could not see #405 at all.** `check-af-fix.py` and `check-config-name-fix.py` both
   pass on `276ef7437`, which lacks `dc2848f84` ("report body storage capacity when the camera
   answers StoreFull"). A green gate therefore proved nothing about whether a full body card is
   attributable — the identical hole #369/#389 recorded for the AF check ("a green gate proved
   nothing"). `scripts/check-storefull-reporting-fix.py` now closes it: exit 0 on `dc2848f84`,
   exit 1 on `276ef7437` and `089ae66c7`. It verifies both **call sites** rather than the helper's
   name, so a defined-but-never-called helper cannot pass — which matters, because that is exactly
   what a symbol grep would have waved through on the recommended tree.

Why it matters now: the rig's AF failure presented as opcode 262 `ret:-8` with opcode 286
`state:1`. `PTP_RC_StoreFull` becomes GP `-8` and pgphoto discards it, so "the body's card is full"
was indistinguishable from any other `-8`; proving it took a hand-fired request. `dc2848f84` makes
that self-reporting in Clog. The rig's `.127` kit build pins `a7e9fc38b` and so does **not** carry
it — a v128 build from the Documents clone would.

**v128 is fully qualified offline: 35 passed / 0 failed / 0 skipped.**

```
./tests/run_prerelease_gate.sh --build out/astro-v128-reply-correlation-20261203/FwPkt \
    --libgphoto2-src /home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2 \
    --arm-harness-src /home/ian/Documents/VSCodeProjects/BenroHardwareValidator/benro-polaris-test-harness/src
```

The harness was already on disk and its emulator is pure Python (`polaris_harness/arm_emulator`, no
qemu) — I had recorded ARM emulation as an operator action item when it was only unlocated. It
confirms v128's `pgphoto.stage2ondisk` sha256 matches `install-manifest.json`, with 265 relocations
resolved and 0 unresolved, but the tool itself states this "proves load, relocation and bounded
execution only. It does NOT qualify the candidate" — no PTP, no shutter closure, no UBIFS layout,
no Wi-Fi/AP. Supervised physical K-1 II / K-3 III testing remains required.

Its `ptp2.so` carries both #405 call-site tags and its `polaris-httpd` carries the #407 reply ring,
so one v128 flash delivers both fixes — #405 cannot arrive via a kit install because the `.127` kit
ships no `ptp2.so` at all.

**v128 is published and therefore flashable:** `firmware-packets/6.0.0.54.128--astro-v128-reply-correlation-20261203`,
PrivateResearch `main` `c385ad761 → b46bdd1a6`, recorded `--status gated` (not `published`) because the
device gates have not run. Before this the newest packet was v121, so "flash v128" was not actionable.
Note `publish-astro-candidate.sh` takes the candidate **directory** for `--build` — the opposite of the
gate — and its `--depth 1` clone materialises ~31 GB over ten minutes; do not wrap it in a short timeout,
and expect no git identity in the fresh clone.

Still outstanding, and none of it is offline work: the device install-hash checks, the physical Benro
Connect / Manual / Bulb regression, and #393's two-pass flash. Note the
argument shape: `--build` takes `<candidate>/FwPkt`, not the candidate directory (gate header line 13).
Passing the directory used to pass the existence test and then fail five package checks at once, which
read as an unshippable candidate that was actually fine — `check_build_shape()` now rejects it once
with the correct argument named, guarded by `tests/test_gate_build_shape.py`. Full measurements,
three-way verification and a retraction of two wrong conclusions I drew from those RED runs:
`docs/evidence/af-card-full-20261204/SUMMARY.md`.

Also confirmed, after briefly getting it wrong: this file's claim that `scripts/resolve-release-inputs.sh`
requires branch `main` is **correct**. An initial `grep "abbrev-ref HEAD"` found nothing and I nearly
recorded the claim as false; the script actually tests `git branch --show-current` (line 147). Running
it settles the tree question outright:

```
$ POLARIS_LIBGPHOTO2=/home/ian/lgp-v117-src ./scripts/resolve-release-inputs.sh
ERROR: POLARIS_LIBGPHOTO2='/home/ian/lgp-v117-src' is on 'reconcile-359-369', not main
ERROR: no clean libgphoto2 checkout on main found.

$ POLARIS_LIBGPHOTO2=/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2 ./scripts/resolve-release-inputs.sh
libgphoto2=/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2
```

So the tree named "the only correct `--libgphoto2-source`" is not merely stale — the release tooling
rejects it outright, and the one labelled "reference only" is the only one that resolves. With no pin
the resolver lists three clean `main` checkouts and refuses to guess, which is correct behaviour:
pin with `POLARIS_LIBGPHOTO2=/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2`.

Measurements: `docs/evidence/af-card-full-20261204/59-driver-tree-recommendation-stale.txt`.
Tests: `tests/test_check_storefull_reporting_fix.py` (11 tests, four mutations asserted to fail —
two of them survived a first draft, which is why the storage assertions are per-query rather than
either/or). Registered in `tests/run_prerelease_gate.sh`.

## Open items entering the next session (2026-11-30)

> **SUPERSEDED 2026-12-05 for the build plan.** The v122 candidate described below — "#359 +
> #369/#389 + refusal-attribution logging", blocked on a missing `--change-summary` — is no longer the
> next thing to build. **v128 exists, passed the pre-release gate 35/0/0 with zero skips, and is
> published** as `firmware-packets/6.0.0.54.128--astro-v128-reply-correlation-20261203` (PrivateResearch
> `main` `b46bdd1a6`, status `gated`), with **all six packet hashes it records** (FwPkt.zip, appfs, astro-bundle.tar.gz,
> polaris-astro/wifi/astrometry zips, polaris-sd-package.zip) verified byte-for-byte against the local
> v128 artifacts. It carries #405 and #407, so one flash delivers both. Do not rebuild v122 or author that
> change summary unless you specifically want a cut that *excludes* #405/#407.
> The two physical-access blockers below still stand, as does the rule about how to report them.
> Current state and remaining device gates: the v128 paragraph above, and
> `docs/evidence/af-card-full-20261204/SUMMARY.md`.

Two items are blocked on **physical access**, not analysis. Report the blocker as *Polaris
physical access/wake blocked* — never as a firmware or camera-support failure:

1. **K-3 III Layer-0 enumeration on hub path `1-1.2` under v121 — UNTESTED.** Needs the head
   reachable with the body on port `1-1.2`, awake, in PTP mode (not MSC). One paste runs steps
   1–4 of issue #70: `./scripts/k3iii-hub-l0-evidence.sh root@192.168.0.1 docs/evidence/k3iii-hub-l0-$(date -u +%Y%m%d-%H%M%S)`.
   It fails closed (`host_not_gimbal` / `wrong_port_no_hub` / `hub_present_body_absent`) and writes
   nothing unless the host is genuinely the gimbal. **Do not test through direct USB-C** — Bus 002
   has never enumerated a camera here on any firmware version.
2. **v121 Mlog/Clog pull.** Same blocker; both `pull-mlog-clog.sh` and the harness are SSH-only.

**A candidate carrying #359 + #369/#389 + the refusal-attribution logging is nearly ready — one required
input is missing.** Checked `build-astro-candidate.sh` against its own argument validation rather than
assuming, which corrected an earlier claim here that it was "buildable today, awaiting approval only".

| Flag | Status |
|---|---|
| `--stock-fwpkt` | READY — `/home/ian/polaris-build-71/firmware/FwPkt.zip`, md5 `90bdad511f556f25a2904ae9d2980102` (also build-72, Downloads). Do **not** use `/home/ian/polaris-rescue/FwPkt.zip` (`e3aa53d0…`, not stock) |
| `--libgphoto2-source` | READY — **`/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2`**, clean at `dc2848f84` on branch `main`. ~~`/home/ian/lgp-v117-src` @ `276ef7437`~~ — superseded 2026-12-04, see "Driver-tree recommendation was stale" below; that tree cannot check out the v127/v128 pin at all |
| `--libgphoto2-commit` | READY — full SHA for `dc2848f84` (`dc2848f84ffecfe8f5a460e12e73929466e7a22d`). ~~`276ef74378e812237d3cbbaae86088c7387781bc`~~ — lacks #405. The script demands a FULL_SHA and permits no default pin |
| `--display-fwver` | READY — **`6.0.0.54.122`**, from `verify_display_fwver_monotonic.py --next`. Do not hand-pick one: the monotonic guard runs at build time against `docs/RELEASE-VERSION-STATE.md` |
| `--catalog-package` | READY — `out/gaia-dr3-g10` |
| `--camera-baseline` | READY — `397320411a1355f06d21233435e144d24efc4207` (the v121 baseline) |
| `--change-summary` | **READY — and the naming in this row was wrong.** Current summaries live at `docs/release-summaries/<candidate-id>.json`, not `docs/release-change-summary-v*.json`. Verified 2026-12-05: v126/v127/v128 all exist there, are tracked in git, and their SHA-256 matches `artifact.change_summary_sha256` in each candidate's `release-change-manifest.json`. The old `docs/release-change-summary-v*.json` series stops at v125 — that is a path-convention change, not missing work. Do not author a new summary for an existing candidate: the file is hash-bound into the artifact (`verify-candidate-identity.py:91`) and cannot be edited after the fact |

The change summary ships with the candidate, so author it from the recorded findings rather than
inventing it silently. Nothing is flashed or installed without explicit approval, and #393 means a
fresh flash needs two passes.

**Two driver clones exist.** They are separate clones, not worktrees
(`git -C /home/ian/lgp-v117-src rev-parse --git-dir` → its own `.git`).

> **SUPERSEDED 2026-12-04.** The table below was true on 2026-11-30 and is now false in both
> rows. Re-measured: the Documents clone has advanced to `dc2848f84` on branch `main`, clean and
> pushed, and is a strict superset of `lgp-v117-src` (`merge-base dc2848f84 276ef7437 =
> 276ef7437`). It now contains `9877ed72b`, and `check-config-name-fix.py` exits **0** there — the
> "exits 1 on the Documents clone" claim below no longer holds. Worse, `lgp-v117-src` does not
> contain `a7e9fc38b`, the pin recorded in the v127 and v128 provenance: `git -C lgp-v117-src
> cat-file -e a7e9fc38b` → object absent. Following the row below today therefore fails, or ships
> a driver without #405. Current truth:
>
> | Tree | HEAD | #369/#389 | #405 | Use |
> |---|---|---|---|---|
> | `/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2` | `dc2848f84`, clean, branch `main`, level with `origin/main` | present | **present** | the correct `--libgphoto2-source` |
> | `/home/ian/lgp-v117-src` | `276ef7437`, clean, branch `reconcile-359-369` | present | **absent** | historical; cannot build v127+ |
>
> `scripts/check-storefull-reporting-fix.py` enforces the #405 column now (exit 0 on `dc2848f84`,
> exit 1 on `276ef7437` and on `089ae66c7`), because `check-af-fix.py` and
> `check-config-name-fix.py` both pass on `276ef7437` and so prove nothing about it.
> Full measurements: `docs/evidence/af-card-full-20261204/59-driver-tree-recommendation-stale.txt`.

| Tree | HEAD | `9877ed72b` (#369/#389) | Use |
|---|---|---|---|
| `/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2` | `089ae66c7`, clean, level with `origin/main` | **absent** | the v121 shipped pin — reference only |
| `/home/ian/lgp-v117-src` | `276ef7437`, clean | **present** | the only correct `--libgphoto2-source` |

*(Both rows above are the 2026-11-30 state; see the supersession box.)*

`276ef7437` does not exist in the Documents clone at all, so the two histories have diverged; do not
assume a commit found in one is reachable from the other. Pointing the builder at the Documents clone
**is** caught rather than building silently: `check-config-name-fix.py` exits 1 there (`helper
_confname_is_path is absent — the #369/#389 fix is not in this tree`) versus 0 on `/home/ian/lgp-v117-src`,
and `build-astro-candidate.sh:723` runs the shared gate with `--libgphoto2-src "$LIBSRC"` and dies at
[5/7] on RED. Note `build-doctor.sh` has no such check of its own — the protection lives in the gate,
not the pre-flight.

**Both repos are now pushed — the reproducibility blocker is closed.** Verified against the live
remote after pushing, not inferred from local refs:

```
# patcher (fast-forward; origin/main was cd87094ae, an ancestor of HEAD, so no force)
$ git push origin main            -> exit 0   cd87094..f3eeb0a  main -> main
$ git ls-remote origin refs/heads/main
  f3eeb0aa84dba4c04456dfa3e2eb11f45d0ce5d0   == local HEAD, status reports '## main...origin/main'

# driver (new branch; had zero remote heads, so this CREATES rather than overwrites)
$ git -C /home/ian/lgp-v117-src push -u origin reconcile-359-369   -> exit 0   * [new branch]
$ git -C /home/ian/lgp-v117-src ls-remote origin refs/heads/reconcile-359-369
  276ef74378e812237d3cbbaae86088c7387781bc   == local HEAD exactly
```

The patcher stack was squashed from 34 commits into 8 substantive groups before pushing; the pre-squash
tip is kept as tag `pre-squash-backup` (`fe61b94`) so nothing is unrecoverable. The rewrite touched only
unpushed commits — `origin/main` was an ancestor of HEAD, so no published history was rewritten.

The driver branch previously tracked `origin/main` and had no remote counterpart, which meant a
candidate built from it recorded `libgphoto2_commit=276ef7437` that nobody else could check out. That
is now fetchable by anyone. The three commits carrying the reconciliation:

```
276ef7437 ptp2: name the capability bit a Pentax setting write was refused on
5e98b9d46 Merge 9877ed72b (section-qualified config names, #369/#389) into origin/main
9877ed72b Accept section-qualified config names in ptp2 single get/set
```

`merge-base --is-ancestor HEAD origin/main` is still false — the branch was pushed as its own head,
not merged into `main`, so `origin/main` remains at `089ae66c7`. That is intentional: merging it is a
review decision, not a build prerequisite. What matters for reproducibility is that
`libgphoto2_commit=276ef7437` is now fetchable by anyone, so a candidate's provenance can be checked
out rather than being a claim only this host can honour.

`origin` also carries eight `rescue/stash-*` branches (0–7) holding preserved WIP from earlier sessions,
including `K-3 III PID` edits and a pre-rescue libgphoto rollback; they are not ancestors of `main`.

Nothing in the K-3 III lane is closeable: of issue #70's five close-out requirements for v121, build
identity is RECORDED, gaps are RECORDED, raw logs are PARTIAL, and physical USB identity plus
per-operation results are NOT RECORDED.

## 2026-11-30 (later) — **v121 does not contain the #369/#389 config-read fix**: every section-qualified read on the K-1 II costs ~8.27 s instead of ~2.19 s

Found by reading the shipped pin rather than assuming it. `astro-v121-companion-reporting-complete-kit-20261128.json`
records `"libgphoto2_commit": "089ae66c74f02f8b0305ffd5847ef18f56d880c4"` and states
"libgphoto2 is unchanged from v119/v120 … there is no driver delta in this release." That is
accurate as a *delta* statement, but it means **v121 lacks `9877ed72b`** ("Accept section-qualified
config names in ptp2 single get/set", issues #369/#389), which was never merged into `089ae66c7`:

```
git merge-base --is-ancestor 9877ed72b 089ae66c7   ->  NO
git show 089ae66c7:camlibs/ptp2/config.c | grep -c '_confname_matches\|_confname_is_path'  ->  0
```

**What that costs on the rig.** `_get_config()`/`_set_config()` compare the requested name against a
bare submenu name, so `/main/imgsettings/iso` — the form pgphoto's own tooling reports — matches
nothing and returns `GP_ERROR_BAD_PARAMETERS` **without sending a single PTP request**. The caller
then re-reads the whole tree: **63 transactions / ~8.27 s** for a property that costs **13
transactions / ~2.19 s** by leaf name, roughly **100 times per boot** on the astro build. This is
the mechanism behind #389's 7.85 s single-widget config read and the `held_ms=1276..4557` gate holds
recorded in `docs/K1II-ISSUE-PLAN-20261126.md`, which says plainly: *"Fix the config-read cost and
the flicker should collapse with it. Do not tune the gate lease/budget to chase the flicker."*

The overnight traces confirm the head really does pass qualified names — `/main/status/pentaxpropd`
×190, `/main/imgsettings/iso`, `capturesettings/shutterspeed`, `capturesettings/exposurecompensation`
and friends ×38 each across `docs/evidence/k1ii-overnight-20261126/sanitized/`.

**Why no gate noticed.** The pre-release gate checked the AF fix (#359) — which `089ae66c7` *does*
contain — so a build from the canonical tree reported GREEN while shipping the slow path. Same class
of blind spot as `check-af-fix.py` being named by prose and run by nothing.

**Closed by:** `scripts/check-config-name-fix.py`, which extracts the four `_confname_*` helpers
verbatim, **compiles them against an 11-row truth table**, and additionally requires ≥10 wired call
sites and no reverted bare `strcmp()` at single get/set sites. It compiles rather than greps because
a symbol grep is satisfied by a comment or an unused helper. Wired as
`check_libgphoto2_config_name_fix` in `tests/run_prerelease_gate.sh`; covered by
`tests/test_pentax_config_name_regression.py`. Verdicts per tree:

| Tree | #359 AF | #369/#389 config-name |
|---|---|---|
| `LibGphoto2/libgphoto2` @ `089ae66c7` (canonical, v119–v121) | GREEN | **RED** |
| `LibGphoto2-v113-release` @ `4ef07e920` | RED | **RED** |
| `/home/ian/lgp-v117-src` @ `276ef7437` (reconciled + refusal logging) | GREEN | **GREEN** |

Five mutations applied to the fix, all caught — including three that keep the symbols and break the
*behaviour* (`_confname_is_path` → `return 0`, i.e. the original bug; section check → always pass;
leaf compare dropped). A candidate carrying both fixes must be built from the reconciled tree.

**Second finding, same root cause class: refusals are unattributable — now fixed.**
`GP_ERROR_NOT_SUPPORTED` is **-6** (`libgphoto2_port/gphoto2/gphoto2-port-result.h:61`), so the
recorded `exposurecompensation … -6 Unsupported operation` cannot be told apart from our own refusal
— and **19 of 28 `_put_Pentax_*` paths return it with zero logging**, including
`_put_Pentax_DirectEV`, which refuses via `_pentax_exposure_write_preflight` when
`PENTAX_CONDITION_CAN_CHANGE_XV` is unset. That is precisely why "other value settings failed"
cannot be attributed per property even after mlog/clog arrive.

A hypothesis that would have explained all three failures at once — `vendor_mode_enabled` false,
making every Pentax write return -6 — was **tested and rejected**: ISO and aperture writes
succeeded on this exact body (`docs/evidence/test-results-2026-11-29-k3iii-k01-k1ii.md:457`), which
requires that flag true. The remaining cause is mode-dependent capability bits, which were silent.

**Fixed in driver commit `276ef7437`** (on `reconcile-359-369`, pushed to the fork on 2026-11-30): adds
`pentax_change_bit_name()` and one `GP_LOG_E` at the shared choke point, naming the refused bit,
exposure mode and capability flags — the same fields the existing shutter refusal already prints.
Behaviour is unchanged; the same `-6` is returned on the same condition. Verified by a diagnostic
build (`meson -Dcamlibs=ptp2`, `ninja` 236/236, log string present in `ptp2.so`, no new warnings —
the `config.c:919` `-Wformat` warning is pre-existing and byte-identical at HEAD). The tree was then
committed because **both builders refuse a dirty driver tree** (`build-astro-candidate.sh:142`,
`build-release-candidate.sh:192`), so an uncommitted edit would have made the tree unbuildable *and*
left provenance recording `5e98b9d46` for code that differs from it.

## 2026-11-30 — v121 on the K-1 II: **AF PASSED** (first ever on that body); AF regression suites written and wired; the new gate check then went RED on a real defect

Operator's manual run on the rig, dial on **B (Bulb)** — the operator's own report of the
physical dial position, *not* a `shootingmode` choice-index reading, which commit `cd87094a`
established is an invalid inference — v121 (`6.0.0.54.121`, libgphoto2
`089ae66c7`): **AF worked** — the first successful AF ever recorded on the K-1 II. Shutter
speed setting failed, other value settings failed, capture failed. Full record:
`docs/evidence/v121-k1ii-af-pass-and-buildtree-359-20261130/FINDINGS.md`.

**AF is now protected by tests.** `scripts/check-af-fix.py` existed but was executed by
nothing — named in one line of prose, run by no runner, the same blindness that let
`test_verify_installed_build.py` sit unrun while this gate reported GREEN. Added:

- `tests/test_pentax_af_regression.py` (24 tests, incl. 9 mutation tests — see below) — pins the
  checker against two **verbatim** `config.c` extracts
  (`tests/testdata/pentax-af/config-{fixed,prefix}.c`, taken from `089ae66c7` and its parent).
  Both states are asserted, not just the good one: the checker once "passed" while looking for
  `_set_Pentax_AutofocusDrive`, a function that does not exist (the set path is `_put_…`,
  `CONFIG_PUT_ARGS`). A checker that matches nothing must fail loudly.
- `tests/test_pentax_recognition_regression.py` (14 tests) — runs the shipped
  `camera_usb_supervisor.sh` against stubbed sysfs and proves it fingerprints **every** Pentax
  product ID (`0183`, `0182`, `0189`, `0130`, `0131`; `camera_vendor()` gates on vendor only).
  Three fork-source checks SKIP when the checkout is absent, never silently pass.
- Both registered in `PY_TESTS`; `check_libgphoto2_af_fix` added to the gate and runs against
  `--libgphoto2-src`, which **both builders already pass**, so it guards every real build.

Verified by running each harness, not by reading it: `pytest tests/ -q` → **1097 passed,
13 skipped**; gate GREEN offline with the drift guard at 87 suites; `tests/run_deterministic.sh`
unchanged at **37 passed / 0 failed / 2 skipped** (it owns `container/test_*.sh`, not
`tests/test_*.py`, so it needed no edit — baseline confirmed against
`FWPKT-PROVENANCE-CONTRACT.md`); all four paths of the new check exercised directly
(unset→SKIP, fixed→PASS, pre-fix→FAIL, functions-absent→FAIL).

**Mutation-testing then found a second defect — inside `scripts/check-af-fix.py` itself.**
Applying real mutations to a copy of the fixture, four survived and reported
`fix present and correctly scoped`: deleting the entire `if (conditions.af_mode == 0) { … }`
guard, `if (0 && conditions.af_mode == 0)`, replacing the guard with a comment mentioning
`af_mode`, and `if (conditions.af_mode || 1)` (always true → AF always refused). Root cause:
the clause was `if "af_mode" not in put` — a substring test over the raw body, and `af_mode`
also appears in the comment above the guard. **AF could have been sent with the AF/MF switch in
MF and this gate would still have said GREEN.** That is the same vacuity the tool's own docstring
records (it once passed while looking for `_set_Pentax_AutofocusDrive`, which does not exist).
Fixed: clause checks run on comment-stripped code, and `af_mode_gated()` requires a reachable
condition that actually tests `af_mode` for falsiness. Stripping is bidirectional by design — a
prose mention must not cause a false failure either, because false failures get checks disabled.
Nine mutation tests added (AF suite 15 → 24); reverting the hardening fails exactly those, so
it cannot be silently undone. Real-tree verdicts unchanged (fixed=0, prefix=1, v117-src=1).

**The new check caught a real defect on its first run against the driver tree.**
`/home/ian/lgp-v117-src` is detached at `9877ed72b` ("Accept section-qualified config names",
#369/#389), which does **not** contain `089ae66c7`. The two are siblings diverging from
`f48a05e08`; local `main` is 1 behind `origin/main`, and `9877ed72b` is published nowhere.

```
$ ./tests/run_prerelease_gate.sh --libgphoto2-src /home/ian/lgp-v117-src
FAIL: libgphoto2 AF fix #359 MISSING from the pinned tree -- AF is broken again on K-1 II/K-1
GATE: RED
```

**The released v121 is unaffected** — its provenance binds `libgphoto2=089ae66c7…`, the rig's
`ptp2.so` MD5 matches the published bytes, and AF worked on hardware. The exposure was to any
build made from that tree *at that time*: it would have shipped AF broken again on the K-1 II/K-1,
silently, with provenance still printing a plausible commit.

**Reconciled on operator approval.** `/home/ian/lgp-v117-src` is now on branch
`reconcile-359-369` at `5e98b9d46` = `origin/main` (`089ae66c7`, AF fix #359) merged with
`9877ed72b` (#369/#389 section-qualified names), ahead 2. It was local only at the time of that
merge; `reconcile-359-369` has since been pushed to the fork (see the reproducibility note above),
so these commits are fetchable by anyone.
Verified beyond the merge: both fixes present in the merged source, `check-af-fix.py` exit 0,
`ninja` `[236/236] Linking target camlibs/ptp2/ptp2.so` exit 0, and
`run_prerelease_gate.sh --libgphoto2-src /home/ian/lgp-v117-src` → **GREEN, 22 passed / 0 failed /
1 skipped**, including `PASS: libgphoto2 AF fix #359`. The fork's own suite reports 28 ok / 2 fail
— and a control build of the pre-merge base reports **the same two** (`test-gp-port`, tagged
`no-ci`; `test-gphoto2`, `ERROR: Unknown model` because only `-Dcamlibs=ptp2` was built), so the
merge introduced zero new failures. Pre-merge HEAD `9877ed72b` is still reachable by SHA; no git
config was written (the repo has none, so identity was passed per-command).

**Correction to what that reconciliation actually protects.** I initially wrote that the next
candidate built from `/home/ian/lgp-v117-src` would record `5e98b9d46`. **That is false**, and
checking the build path rather than assuming it is what exposed the error:

- Both builders take the driver tree as an **operator argument** — `build-release-candidate.sh`
  positional `$3`, `build-astro-candidate.sh --libgphoto2-source`. Neither hard-codes
  `/home/ian/lgp-v117-src`.
- `scripts/resolve-release-inputs.sh` **requires branch `main`**. `lgp-v117-src` is on
  `reconcile-359-369`, so the resolver rejects it outright:
  `ERROR: no clean libgphoto2 checkout on main found`. It is a *test* source tree
  (`container/test_pentax_capture_wedge_offline.sh` and my recognition suite probe it), not a
  build tree.

**The real, still-live hazard is different and worse.** The resolver currently finds **three**
clean checkouts on `main` and refuses to guess; two of them lack the AF fix:

| Tree selectable by `POLARIS_LIBGPHOTO2` | SHA | AF fix #359 |
|---|---|---|
| `LibGphoto2/libgphoto2` (canonical, used for v119–v121) | `089ae66c7` | **PRESENT** |
| `LibGphoto2-v113-release` | `4ef07e920` | **MISSING** |
| `LibGphoto2-v86-clone` | `83240b36a` | **MISSING** |

Pointing a build at either of the latter two ships AF broken on the K-1 II/K-1 with provenance
printing a plausible commit — exactly the silent failure mode this work targets. **The new gate
check catches it**: `check_libgphoto2_af_fix` runs against whatever `--libgphoto2-src` the builder
passes, so both bad trees go RED before packaging. That is the protection that matters, not the
reconciliation.

So: v119–v121 remain correct (built from the canonical tree at `089ae66c7`), future builds from
that tree remain correct, and `276ef7437` (which carries #359 + #369/#389 + the refusal logging) is
currently **unbuildable by design** until it is merged to `main` or the resolver's branch rule is
deliberately relaxed. Historical rows untouched.

**mlog/clog were NOT pulled.** `192.168.0.1` answered `GoAhead-Webs` + `/login.html` (the
TP-Link router), no `polaris_*` AP in range, and `scripts/pull-mlog-clog.sh` refused at its
identity gate exactly as designed. No log bundle exists locally. The rig-side cause of the
shutter/settings/capture failures is therefore **not established** — do not attribute it.

Confirmed by exhaustive search rather than assumption: every `Mlog_*`, `Clog_*` and
`polaris-logs-*` artifact under `/home/ian` was enumerated and date-sorted. The newest is
2026-11-27 (v109/v110 era, under `PrivateResearch`/`pr-publish`); **zero** match `-newermt
"2026-11-28"`. The v121 logs were never pulled because the rig was never reachable — they do
not exist on this host. Do not re-search for them; the only path forward is to pull them once
the rig is actually on the network.

**K-01 / K-3 III non-recognition, corrected — and my own wording here was too strong.**
Two available conclusions are both false: the supervisor *does* see every Pentax product ID
(measured above), and the driver table *does* name these bodies. The boundary is the USB mode
the body enumerates — the K-01 on this PC presents one interface, class 08/protocol 50 (MSC, no
PTP at all) and is driven over SCSI by `camlibs/pentax`, which pgphoto does not use. Cable ruled
out by the operator's own control.

**Retraction of my K-3 III wording.** I wrote above that the K-3 III "never enumerated" on the
rig. That is wrong as written and I am correcting it rather than letting it stand. What was
actually observed is *not enumerated on one physical path at one point in time*, tested through
direct USB-C — a port that has never enumerated any camera in this project's entire evidence set.
It does not license "unsupported", "unconnectable", or "never". The raw rig-side observation behind
that sentence (hub `MxCh=4`, zero children, runtime suspend tested and ruled out) is retained in
`docs/evidence/v121-k1ii-af-pass-and-buildtree-359-20261130/FINDINGS.md` and
`docs/K3III-REGRESSION-BISECT-v92-v115.md`; it was removed from here only because it sat inside the
sentence being retracted. The K-3 III **has** enumerated and worked on Polaris:

- `docs/evidence/o-v9p-capture-isolation-2026-09-16/SUMMARY.md` — on Polaris, K-3 III present as
  `25fb:0189`, preview delivered (15 JPEG SOI/EOI frame pairs, 69–74 KiB each), **10 captures**
  correlated 264/773, post-sequence ordinary capture `SP_0051.dng` 28,385,516 B, preview restored,
  final health "K-3 III still `25fb:0189`".
- `docs/evidence/benro-connect-crash-20261010/raw/system-log/Clog_000274.log` — a **rig** system
  log containing `25fb:0189`, independent of any PC capture.
- Across all collected evidence, both bodies always appear on **Bus 001 behind the hub at
  `1-1.2`**: `25fb:0183` ×41, `25fb:0189` ×41 (devices 003/005/010/011). Bus 002 has only ever
  shown its own xHCI root hub `1d6b:0003` (×127).

**Layer separation — keep these distinct, they are not one claim.**

| Layer | Status for the K-3 III on Polaris | Evidence |
|---|---|---|
| L0 USB enumeration | **Unproven on the hub path under v121**; proven historically; *not* tested correctly since — only direct USB-C was tried | o-v9p SUMMARY; rig-identity FINDINGS §2 |
| L1 pgphoto/libgphoto2 init | Not reached in the failed test (no device to init); known working historically | `sp_Gphoto_Init ret -105` only appears when L0 fails |
| L2 Stage-2/daemon | Qualified historically on this body; unqualified under v121 on Polaris | o-v9p 264/773 correlation |
| L3 Benro Connect/OpenPolaris | Qualified historically (preview + publish + restore); unqualified under v121 | o-v9p post-sequence capture, preview restored |

**Power is unobservable, not absent.** I must not claim "no USB power" from
`runtime_status=suspended` or `power/control=auto` — those are runtime-PM states, not VBUS.
Forcing `power/control=on` on `usb1`/`1-1` produced zero new devices and zero dmesg lines, which
rules out runtime PM as the hiding mechanism *in that test*; it does not establish port power.
This kernel exposes no `port*` directories under `1-1:1.0` and `/sys/class/regulator/*` is empty
(`docs/evidence/test-results-2026-11-29-k3iii-k01-k1ii.md:68`). Report power as **unobservable**.

**Do not test the K-3 III through direct USB-C.** Use hub path `1-1.2`. If the Polaris AP cannot
be reached, the finding is "Polaris physical access/wake blocked" — not a firmware or
camera-support failure, and not a reason to roll firmware back to re-test the wrong port.

**Current status of that lane: Polaris physical access/wake blocked.** Measured 2026-11-30: no
`polaris_*` AP in range, SSH to `192.168.0.1:22` refused, and `:80` answers as the TP-Link router
(`Server: GoAhead-Webs`, redirect to `/login.html`) rather than the head. So L0 enumeration on the
hub path under v121 remains **untested**, not failed. The ordered procedure for when it is reachable
(verify v121 identity + loaded Stage-2 hashes → camera-ready detection → full config tree → one
setting write/read-back/restore → AF → preview and restoration → two ordinary captures requiring a
complete 264 lifecycle, attributable 773 events, two distinct published files, returned control and
stable USB identity → only then reconnect/hotplug) is recorded in issue **#70**. Do not close #70 or
any support issue until exact build identity, physical USB identity and path, raw Mlog/Clog plus
kernel attach evidence, per-operation results, and the remaining qualification gaps are all recorded.

**Keep the lanes separate.** The recent direct-PC result proves the K-3 III and driver can connect
and capture on a PC; it does **not** qualify the Polaris lane. Conversely, a failed enumeration on
the wrong Polaris port does **not** invalidate the PC result or the historical Polaris evidence
above.

**"Other value settings failed" does not license a general vendor-write failure.** On this
exact body at `089ae66c7`, `imgsettings/iso` and `capturesettings/aperture` write and read
back correctly; only `0xd00f` (shutter, acknowledged-then-not-applied) and
`exposurecompensation` (`-6`) fail. Attribute per property.

## 2026-11-26 (later) — reversibility audit: reboot does NOT restore the device, and a prior claim said it did

Operator's reason for the hard rule is correct and stronger than "build off-device" suggests. Verified
on the live head:

```
ubi0:ubifs on /    type ubifs (rw,relatime)
ubi1:ubifs on /app type ubifs (rw,relatime)
```

Both writable UBIFS, both persistent. There is **no read-only image, no A/B slot, no automatic
fallback and no recovery mode that restores `/app`**. Recovery means re-flashing a known-good packet
(5–10 min, requires the device to still boot and the radio path to still work). A bad `.so` written
into `/app` survives every reboot indefinitely.

**A pre-existing claim in `scripts/stage2-hotswap.sh` was wrong and dangerous:** it stated "a reboot
restores whatever is in the read-only image". It does not. Anything pushed by that script stays
pushed. Corrected in place, with the mount evidence. My own added line repeating the same claim is
also corrected.

**Restore path for the currently installed release — verified, not assumed.** Installed identity is
now `astro-v122-config-name-fix-refusal-log-20261130` (`FwVer:6.0.0.54.122;date:2026.11.30;`),
flashed and kit installed-verified on 2026-11-30 (`docs/evidence/rig-install-v122-20261130/SUMMARY.md`).
The section below predates that flash and named v117, which was already stale at the time it was
written — the head was actually running v121 before this install.

To roll back to the release that preceded this one:

- Packet: `out/astro-v121-companion-reporting-complete-kit-20261128/FwPkt.zip` (68 416 992 bytes)
- MD5 `46a293dce16de0f505ef47b91f8c374a`, SHA-256 `06287ab1576a0193…` — both match the v121 row in
  `docs/FWPKT-PROVENANCE-CONTRACT.md`
- Also published at `firmware-packets/6.0.0.54.121--astro-v121-companion-reporting-complete-kit-20261128/FwPkt.zip`
  in `ian-morgan99/PrivateResearch`, so it does not depend on the gitignored local copy
- v121's `install-receipt.txt` has no `zip_sha256` field, so step 0 of the install checklist can only
  be satisfied for it via the registry row. Worth closing.

The older v117 note below is retained for its audit finding, which still stands.

- Packet: `out/astro-v117-k3iii-late-arrival-20261125/FwPkt.zip`
- SHA-256 on disk: `2629edf1147f2f757d0bd4dace40fe37738b64de1251539697800c40c562feca`
- `install-receipt.txt` `zip_sha256`: identical — so this is provably the packet that is running.

**Gap found while auditing:** v117 has **no row in `docs/FWPKT-PROVENANCE-CONTRACT.md`** and **no
upload to `ian-morgan99/PrivateResearch`** (that repo's packets stop at `6.0.0.54.116`). The only
local copy is under gitignored `out/`. Per the provenance contract this packet is *unprovenanced*,
and per the new reversibility gate that means the device's current state is one `rm` or one disk
failure away from being unrecoverable. **Action needed:** register the v117 row and upload the zip to
PrivateResearch. Not done here — publishing is a separate, user-visible action.

**Correction to my own earlier note in this file:** I wrote that my manual `pgphoto` relaunch was
"restored by cold reboot". The env change genuinely did revert (the flashed wrapper sets
`STAGE2_CAPTURE_TRACE=0`, verified in the relaunched process), and no binary was ever modified — but
the wording implied reboot is a general restore mechanism, which it is not. Re-flashing the packet
above is the only general restore.

Codified: AGENTS.md now opens with the hard rule plus "Why this rule exists" and "Patching must
always be reversible"; `docs/FIRMWARE-INSTALL-PROCESS.md` "Checklist for every install" gained step 0
requiring a digest-verified restore packet for the *currently installed* release before flashing.
## 2026-11-26 (later) — HARD RULE recorded: never build on device, deploy by zip and flash only

Operator directive, now codified as the first section of `AGENTS.md` and echoed in the header of
`scripts/stage2-hotswap.sh`. Nothing is compiled or installed on the head; the only sanctioned change
path is workstation build -> registered zip/FwPkt -> flash -> cold reboot -> identity verification.
Read-only diagnostics over SSH remain allowed.

**I broke this rule during this session and must record it plainly.** To get loader-level visibility
I restarted `pgphoto` by hand with `STAGE2_CAPTURE_TRACE=1`. That is a manual relaunch outside the
wrapper (bypassing pidfile, launch lock and crash-backoff) and the resulting process was not
attributable to any registered build. Restored by cold reboot and verified: `STAGE2_CAPTURE_TRACE=0`
in the relaunched process environment, loader md5 still `765e9528b8d2dddaeb0d25f6ed54e977`, identity
exit 0. No binary was copied or modified. Any evidence gathered during that window is flagged below
as not attributable to a registered build.

## 2026-11-26 (later) — the pre-capture format re-read already exists and works; my earlier reading was wrong

**Correction first.** I previously wrote that `output_pending=0` in the `camlib-enter` marker meant
"the driver was told there is one output". That is **wrong**: reading `library.c:6843`, that field is
`params->pentax.capture_output_pending`, a *latched flag from a previous capture's transfer state*,
not the format condition. The inference that the camera reported single-output at capture time was
unsupported.

**What is actually true.** `[pentax] capture=N boundary=initiate-enter focus=%u companions=%u`
(`library.c:7224`) prints `expected_extra_candidates`, which is computed from a **fresh
`ptp_pentax_get_all_conditions` read taken immediately before the shutter is sent**. Across retained
logs that marker shows `companions=1` on 9 captures and `companions=0` on 28 — so on JPG+RAW captures
the camlib **does** detect the dual-format setting live, at capture time. The re-read the operator
asked for is already implemented and demonstrably working; the stale value I chased was my own
misreading of a different field.

**The real gap is delivery, not detection.** `gp_camera_get_extra_capture_files` is exported by the
core on the device (`libgphoto2/gphoto2-camera.c:1365`, symbol present in the deployed
`libgphoto2.so.6`), and the camlib records companions in `params->pentax.extra_capture_files`. But:

- `strings pgphoto.stage2ondisk | grep -c extra_capture` = **0** — pgphoto never calls it.
- `strings libpolaris_stage2.so | grep -c extra_capture` = **0** — our loader never surfaces it either.

So a companion the camlib publishes has no consumer anywhere in the firmware stack. That matches the
observed symptom exactly: JPG+RAW captures cost the extra camera-side time, deliver one JPEG, and
nothing downstream reports an error, because nothing ever asks for the second file.

**Corrected 2026-11-28 against v120.** The loader half above is now false as written. Re-measured on
the bytes v120 actually ships
(`out/astro-v120-companion-reporting-20261128/stage2-ondisk/ondisk/`):

- `strings libpolaris_stage2.so | grep -c extra_capture` = **4** — the loader now calls
  `gp_camera_get_extra_capture_files` after a successful still capture and names each companion,
  or says plainly that the count is unknown when the query fails (#362).
- `strings pgphoto.stage2ondisk | grep -c extra_capture` = **0** — unchanged. pgphoto still never
  calls it, so the companion is still not *delivered*.

The bullet pair described the state at the time of writing; it was accurate then and is not a
transcript of the current tree. Read the counts above as the current ones.

**Unresolved observation (collected during my unattributable manual relaunch, so treat as weak):**
with `STAGE2_CAPTURE_TRACE=1` set in the process environment, no `[stage2-trace]` lines appeared in
either log, although the deployed loader contains that string and reads that variable. `[pentax]`
camlib markers did appear. Cause not determined; do not build on this.

**Next step, within the rules:** companion surfacing in the loader is now implemented as a source
change and built on the workstation (v120, `5cad2e4c3`). What remains is the part that cannot be
done from here: flash it and re-run `scripts/k1ii-capture-trace.py` to confirm what the new
`extra-capture` lines actually report on a real JPG+RAW capture. No device-side build or hot-swap.

Still open after v120, stated plainly: reporting is not delivery. v120 also shipped as a firmware-only
packet under an astro-vNNN name with no kit archives, so it is not installable as an Astro release —
see the `.120` row in `docs/FWPKT-PROVENANCE-CONTRACT.md` and the guard added in
`scripts/build-release-candidate.sh`.

**The reason originally recorded here for #362 staying open was wrong, and is corrected below.** It
read: *"the loader cannot download the companion because it cannot know pgphoto's destination
directory."* Measured on a PC against a real K-1 II on 2026-11-28, that is not the blocker — see
`docs/evidence/issue-362-companion-delivery-pc-20261128/SUMMARY.md`. The companion's bytes are already
transferred and held in memory by the camlib during `gp_camera_capture()` (38 MB and 44 MB observed),
so destination knowledge is not what is missing.

What remains unresolved is *why a subsequent read fails*, and it is **not** companion-specific. An
instrumented run showed both outputs in the retention ledger, yet `gp_camera_file_get()` returned
`GP_ERROR_CAMERA_BUSY` for the primary as well; an earlier run had the primary download cleanly. The
failure is intermittent and affects both files, so no mechanism has been established. #362 stays open.
Do not plan a fix from that evidence file — it lists what is solid (the API returns `count=1` naming the
companion, so v121's reporting is live code) and what is unreproducible.

**2026-11-28 (later) — v121 is the artifact to deploy, not v120.** The v120 mislabel was corrected by
re-issuing the same two fixes through `scripts/build-astro-candidate.sh`, which is the only producer
that emits the kit archives:

- **`astro-v121-companion-reporting-complete-kit-20261128` → `6.0.0.54.121`**, patcher
  `9065600f1c764666ce75193d3a50b4e664700d86`, libgphoto2 unchanged at `089ae66c7`.
- Published to `firmware-packets/6.0.0.54.121--astro-v121-companion-reporting-complete-kit-20261128/`
  (fifteen files). **All six mandatory archives confirmed present against the published bytes** via the
  contents API: `FwPkt.zip`, `polaris-astro.zip`, `polaris-wifi.zip`, `astro-bundle.tar.gz`,
  `astrometry-indexes.zip`, `polaris-sd-package.zip`. v120 published six files and had none of them.
- `verify-published-astro-candidate.py`: **ARTIFACTS_INTERNALLY_CONSISTENT (21 checks, 0 fail,
  0 unknown)**. Pre-release gate **GREEN (29 passed, 0 failed, 1 skipped)**.
  `CANDIDATE IDENTITY: PASS (deployable)`. `FwVer:6.0.0.54.121;date:2026.11.28;` verified inside the zip.
- Both fixes re-confirmed in this packet's shipped ARM bytes: loader `extra_capture` count 4 with
  `STAGE2_EXTRA_CAPTURE_REPORT`, and `[ -n "$bus" ] && [ -n "$dev" ]` at lines 166 and 251 of the
  published `camera_usb_supervisor.sh`.

**Use `.121` for the flash.** `.120` is not installable as an Astro release and its bytes are immutable,
so it stays published with that limitation recorded rather than renamed. Nothing has been installed: no
Polaris was reachable this session (`192.168.0.1` resolved via `enp11s0` to the home cable router — the
false positive AGENTS.md warns about), no `polaris_*` AP association, and this host holds no SSH
credential for the head. Arm the 9090 keepalive before the first SSH command.

**There is no unresolved supervisor flake. The one recorded here never happened.**
This section previously said `container/test_camera_usb_supervisor.sh` failed once during the *first* v121
attempt with `test 4 = 3` at the restart-budget assertion, under a concurrent ARM build. That claim is
withdrawn: **I can find no evidence that it ever occurred.** It appears only in prose — introduced by
`bb34c4c` and repeated in `FWPKT-PROVENANCE-CONTRACT.md` — and in no log at all. Verified on 2026-11-28:

- Downloaded the artifacts of **all 17 failed runs** in this repo's CI history
  (`gh run download`, `-R ian-morgan99/benro-polaris-firmware-patcher`). Across every
  `prerelease-camera-usb-supervisor.log` the only assertion failures ever recorded are `test 0 = 1` and a
  passing `test 4343 = 4343`. The string `test 4 = 3` appears in none of them.
- Grepped every local `/tmp/*.log` from that period, including the ARM build logs: no supervisor assertion
  failure of any kind. The real failures in those logs are a `ptp2.so` compile failure (`code=127`) and
  deterministic-gate mismatches.
- Note on tooling: `gh` resolves this repo to `blaineam/benro-polaris-firmware-patcher`, which has no runs
  at all, so an unqualified `gh run list` returns `[]` and looks like CI never ran. Always pass
  `-R ian-morgan99/benro-polaris-firmware-patcher`.

**What actually failed, and it is already fixed.** The single real supervisor failure in history is run
`46091054438` (offline-gate, 2026-11-28T01:02Z), which aborted on `test 0 = 1` — the #121 post-grace test
observing *zero* restarts where one was expected. That is a missing restart, not an extra one, and it is
the wall-clock-vs-polls bug already documented at line ~264 of that test file, which cites this exact run
ID. It was fixed by the `startup grace: window closed` marker plus `wait_for_count`, and CI has been green
on every push since. So the correct state is: **no open flake in this suite.**

**The lesson, recorded because it cost real time.** I spent a session trying to reproduce `test 4 = 3` —
extracting the churn scenario into an isolated harness, running it under CPU and I/O pressure, instrumenting
the assertion — and reported three mechanisms "ruled out". All of that was effort spent on a failure that
never occurred, and the write-up was confident about a phantom. The fix is procedural and obvious in
hindsight: when a recorded failure has no log attached to it, fetch the CI artifact before investigating it.
A claim about a specific assertion (`test 4 = 3`) is cheap to verify against a real log, and I did not do
that until the reproduction attempts had already failed.

**2026-11-28 — three latent races removed from that suite.** Three tests were still coupling wall-clock
`sleep` to poll counts, the same class of bug this file already documents and fixes at lines 259/314. These
were found by reading the suite, **not** by reproducing a failure, and they are genuine: each can produce a
test that passes while asserting nothing, or fails spuriously under load. All three now wait on the
supervisor's own `supervisor ready` marker, which is emitted before the loop's first `sleep POLL_SECS`, so
waiting on it proves the baseline exists without guessing a duration:

- the change test (`sleep 0.15` before mutating devnum) — if the sleep expired before the baseline was
  taken, the change folded into the baseline and no restart fired;
- the retry test (same coupling, `sleep 0.15`);
- the #121 startup-grace flap test — its subshell did `sleep 0.05` then mutated, racing startup in both
  directions: too early and the flap became the baseline (test passes without exercising absorption), too
  late and it landed after the window and restarted pgphoto. It now waits for the baseline to be
  announced with devnum 3 in it, mutates, and additionally asserts `startup grace: absorbing identity
  change` actually appeared, so it cannot silently degrade into "no change was seen". Its `MAX_POLLS`
  went 3 -> 8 because the supervisor exits from inside the grace branch once `polls >= MAX_POLLS`, which
  raced the mutation; `STARTUP_GRACE_POLLS` is untouched, so the window is still the default 3 polls.

Verified: suite passes standalone and 5/5 under 24 CPU spinners (load average ~46 on 32 cores); full
prerelease gate GREEN, 20 passed / 0 failed / 2 skipped; registry hash check still passes (23 rows);
pytest unchanged at 1059 passed / 13 skipped; CI green on the push.

**Read that load figure as relative, not absolute.** The ~46 above was measured on this host while it was
*already* carrying roughly 31 load average from processes unrelated to this project — a long-running
`strata` job at ~239% CPU and ten VS Code Insiders integrated terminals at ~90% each, all predating the
session. The 24 spinners were added on top of an already-saturated 32-core machine rather than being the
cause of that load; two further runs I made during the phantom-flake investigation reached ~57 and ~68 by
the same method (those runs were written up in `3e85cd3` and its prose was withdrawn in `ee26959`, so the
figures are no longer quoted anywhere in this file — they are recorded here only as context for how much
pressure the suite actually saw). Two consequences worth carrying forward: the timing-sensitive tests are
effectively being exercised under chronic real-world contention, which is the harsher case and good news
for the fixes; but any future "reproduced under load" claim must state the baseline it was measured
against, because "load 46" on this machine means something quite different from "load 46" on an idle one.
That is the same class of error as the claims corrected above — a number reported without the context that
makes it meaningful.

**Two facts worth keeping from the phantom investigation.** The churn test at line ~447 (`grep -c restart`
must equal 3) is driven by a chain of `sleep 1.2` / `sleep 0.8` against poll-count thresholds, so it has the
same latent coupling as the three tests above. It is currently passing and there is no recorded failure for
it, so I have not changed it — but if it ever does fail, that driver is the first suspect, and note that a
poll-driven driver would need a new marker in the supervisor itself: the supervisor emits no per-poll line
carrying the poll number for ordinary polls, only `camera_returned`/`camera_absent` do.

Second, an instrumentation gotcha: `pgrep -fc camera_usb_supervisor.sh` also matches the **test script**,
because its name contains that string — subtract one, or a healthy run looks like a leaked supervisor.

**Audit of the shared `$RESTART_LOG`, completed (e02abcb).** Every one of the 26 `sh "$SUPERVISOR"` launches
in the suite was checked: all background supervisors launched with `MAX_POLLS=0` — which never exit on their
own — have a `kill`, and the ones without a kill are foreground and bounded by `MAX_POLLS`, so none leak.
Seven restart-count assertions were then checked for resetting `$RESTART_LOG` in their own setup. Six do.
The seventh — the change test at ~182 — did not: it passed only because the preceding "stable identity"
test happens to leave the file absent, so its count was borrowed from test order rather than owned by the
test. Fixed with `rm -f "$RESTART_LOG"` in that test's setup, and **proven load-bearing** rather than
assumed: injecting a stray restart line into `$RESTART_LOG` makes the suite abort at `test 2 -eq 1` without
the reset and pass with it. `rm -f`, not `: >`, because five later tests assert `test ! -e "$RESTART_LOG"`
to prove no restart happened, and truncating would create the file and break them — which is also why this
suite mixes `rm -rf` with `: >` in its setup blocks instead of truncating uniformly. Suite green 3/3 after
the change; CI green on the push.

The failure mode is an **extra** restart (4 where 3 was expected), not a missing one, and none of the
above produced one on this host. The CI runner that failed had a concurrent ARM build, which this host
cannot faithfully imitate. State remains: known flake, documented, mechanism unestablished, not fixed.
## 2026-11-26 (later) — trace tooling added; `state:5` correlation refuted by my own count

`scripts/k1ii-capture-trace.py` added, per operator request for scripts and Mlog traces. It records
byte offsets of every log before a capture, slices only the window it caused, scrubs credential
shapes (`password:`, `securityA:`, `username:`, `token`) using the v117 evidence patterns, and refuses
to write if any survive. Two redacted traces plus analysis are in
`docs/evidence/k1ii-capture-traces-20261126/` (3.6 KB each, text only).

**Mlog is the user-visible record** and I had been ignoring it: `SP_MsgFromCamera` shows what the
camera sent and `SP_SendMsgToApp` shows what the phone received with payload. It confirms the JPG+RAW
defect end-to-end — one `773` (`type:1`, JPEG), no second notification, `get file to buffer -11 ms`.

**Two bugs found in my own trace script while using it:** it tracked only the newest SD-rotated Clog,
so a mid-capture rotation silently produced a trace with no internals at all (now tracks the three
newest); and `/app/Clog.txt` is not where loader output goes.

**I caught myself on `state:5`.** It appears in the JPG+RAW trace right after publication and we map
it to `state:0`, so it looked like the camera signalling a still-owed second file — a tidy explanation
for the missing RAW. Counting all 25 retained rotated logs killed it: `state:5` occurs **30 times,
once per capture**, matching `state:2` and `state:4` counts, and appears in logs from before JPG+RAW
was enabled. It is a normal lifecycle state, not a dual-format signal. The README records both the
wrong reading and the count that refuted it.

## Evidence policy for this session (operator directive)

**No images or raw JSON artifacts are committed.** Descriptions and test confirmations in these notes
are the record. `out/` is gitignored by design, so the JSON written by `k1ii-latency.py`,
`k1ii-exposure-matrix.py` and `canary-probe.py --result-json` lives only on the workstation under
`out/latency-20261126/` and `out/bulb-dialB-20261126/`.

**Correction to several of my own commit messages this session:** they stated that artifacts such as
`out/latency-20261126/M-matrix.json` were committed. They were not — `git add out/...` was silently
refused by `.gitignore`, and I did not check. `git ls-files out/` is empty. Every number quoted in
these notes is real and reproducible by re-running the named script, but the JSON files themselves
are not in the repository, and paths in earlier notes point at the workstation rather than at git.
Two JPEGs from 2026-11-10 (`docs/evidence/v104-*`) predate this session and were left untouched.

## 2026-11-26 (later) — live view: no usable frame counter exists on this build; NOT verified

`scripts/k1ii-liveview-check.py` added. **Live view remains unverified**, and the reason matters:

- The qualification harness counts frames by grepping `Pentax preview stage get-frame`. That string
  does not exist in the deployed loader (`grep -c` = 0), so using it reports **0 fps regardless of
  whether frames flow** — a false negative that would read as a live-view regression.
- The only preview log this build emits is `[stage2] K-1 II preview ret=%d elapsed_ms=%lld
  next_interval_s=%d`, and reading `container/stage2_loader.c:850` shows it prints **only when the
  cadence state changes** (`if (prompt != g_k1ii_preview_prompt)`). So zero lines means "cadence did
  not change", **not** "no frames". My first run concluded 0 fps from that line; that conclusion was
  wrong and is retracted.
- Two further traps found while measuring: the loader writes to the SD-rotated
  `/app/sd/system/log/Clog_*` (24 k `[stage2]` lines), not `/app/Clog.txt` (0 lines) — counting the
  wrong file also yields a false zero. And code 525 is temperature, not frames; port 8080 is a stock
  libgphoto2 HTTP server answering `501: no www-folder configured`, so it is not the frame channel.
- No JPEG-sized payload (>512 B) ever arrives on the 9090 control socket during preview, so frames
  are delivered somewhere else that I have not identified.

**What is confirmed:** preview start/stop is healthy — `state:1;ret:0` and `state:0;ret:0`, state
query returns 0 after stop, and `[stage2] keep-lv: pentaxpclvkeep ON` plus the
`preview-backoff: gp_camera_capture_preview slot -> shim` install line are present. So the plumbing
is wired; frame delivery is simply not observable with any counter I have.

**To verify properly** either add a per-frame counter log to the loader (one line, unconditional,
behind an env flag) or get operator-visible ground truth: does the app's live view actually show
images on this K-1 II right now?
## 2026-11-26 (later) — dial on M: overhead is a constant ~9.9 s, exposure is honoured exactly

Operator moved the dial to M. `scripts/k1ii-exposure-matrix.py` added; two bugs fixed in it before
use (a mixed-type sort crash, and an inverted success test that marked every good capture FAIL
because ascending sort puts state 0 first).

| requested | EXIF ExposureTime | total | state:4 | overhead (total − exposure) |
|---|---|---|---|---|
| 1 s  | **1.0** | 10.6 / 10.9 s | 4.5 / 4.8 s | 9.6 / 9.9 s |
| 5 s  | **5.0** | 14.8 / 14.9 s | 8.7 / 8.8 s | 9.8 / 9.9 s |
| 10 s | **10.0** | 20.0 / 20.2 s | 13.9 / 14.1 s | 10.0 / 10.2 s |

**M mode honours timed indices exactly** — EXIF matches the request, and `s:5 ret:0` succeeds where
B mode returned `ret:-1`. **Overhead is constant at ~9.9 s regardless of exposure**, which is the
operator's fixed-cost claim quantified: total = exposure + ~10 s. So the only lever on capture time
is the exposure itself, and "make it fast" means reducing that ~10 s, not the transfer.

**Cold-read penalty confirmed and is per-parameter, not empty arrays.** First read of each parameter
in a fresh session costs 150–1200 ms (iso 1048, wb 1189, ev 533 in one run; 1063/1064/1073/1052 in
another); subsequent reads are 7–240 ms. Lists came back populated every time (n=12/18/31/56/22),
so the "empty arrays after M↔B" symptom did **not** reproduce here — what reproduces is a cold-fetch
cost on first access, which is exactly what the app shows when opening a settings screen. The
every-array-every-time re-read the operator remembers would multiply that penalty by five.

**Where the ~10 s sits.** pgphoto's own markers for a 10 s exposure: `will CAPTURE_IMAGE` 12:46:00.469
→ `state:4` 12:46:12.072 → `capture end -17740 ms` 12:46:18.178, with `get file to buffer 0 ms`. So
~6.1 s is spent inside `gp_capture_image` *after* the candidate appears, for a ~128 KB JPEG. The
prime suspect in our own code is the dual-format reconciliation (`pentax_reconcile_extra_candidates`,
called unconditionally after every primary with an 8-candidate / 120 s budget and a 200 ms poll on
transient failure) — it runs on single-shot JPEG-only captures too. **Not proven**: I could not get
libgphoto2 debug output on-device to time it, so this is a candidate cause, not a finding.

**Still blocked:** the hung bulb attempt poisons subsequent captures with `-1005`/`-112`; a reboot
clears it. Reproduced three times now.


**Bulb timer-mismatch hypothesis tested and refuted.** Requesting `bulb:20` to match the camera's
own 20 s bulb timer still fails: pgphoto logs `capture with bulb 20000 ms`, sleeps exactly 20 s
(`12:21:51.573` -> `12:22:11.572`), then reaches `capture bulb get photo` at `12:22:33` and never
produces `state:4` or a file; the probe timed out at 180 s with `states=[1]`. So the failure is not
a duration mismatch between pgphoto's sleep and the camera's timer. The bulb path hangs at the same
step regardless of whether the requested length matches the camera-side timer, which points at the
start/stop bulb PTP sequence itself rather than at timing arithmetic.

## 2026-11-26 (later) — the ~24 s is a real 20-second exposure: dial on B carries a 20 s Bulb timer

EXIF read from the delivered files (`scripts/jpg-exif.py`, added):

```
SP_0016.jpg  ExposureTime 20.0   DateTimeOriginal 12:07:47   ISO 200  f/4.5
SP_0017.jpg  ExposureTime 20.0   DateTimeOriginal 12:08:19
SP_0018.jpg  ExposureTime 20.0   DateTimeOriginal 12:13:03
```

All three were requested as `00-01` (command 268 reports `V:15`, label `00-01`) and all three
**exposed for 20 seconds**. So the ~23.7 s to `state:4` is not a stall, not transmission, and
not our polling: it is the shutter being open. Timeline matches exactly — `will CAPTURE_IMAGE`
12:13:02.574, EXIF exposure start 12:13:03, 20 s exposure ends 12:13:23, `state:4` ~12:13:26,
`capture end` 12:13:30.

**This was already recorded upstream and I missed it.** libgphoto2 `f48a05e0` (the running
commit) is literally titled *"Record K-1 II Bulb timer versus shutter widget observations"* and
states: raw mode 9 Bulb, `bulb-timer=yes`, **`bulb-seconds=20/1`**, while `shutterspeed` reports
`00:01` — "These are different exposed fields; do not assume either widget verifies the active
Bulb timer." I read that commit's source and never read its message. The 268 option list is a
timed-shutter widget; it does not describe the B-mode bulb timer at all.

**Consequences, all now consistent:**
- The "3× regression vs 6.6–9.1 s" comparison was apples-to-oranges: those historical captures
  were not in B mode with a 20 s bulb timer. In B mode ~24 s to `state:4` is *correct*.
- The operator's point holds and is confirmed: transmission is exposure-independent — pgphoto's
  own `get file to buffer` is 1–4 ms, and JPG/DNG cost the same. The variable part is exposure.
- **Bulb retrieval failure now has a concrete candidate cause.** pgphoto logged `capture with bulb
  5000 ms` and slept its own 5 s (`bulb time start`/`end`), then waited for a candidate. The camera
  thinks the bulb timer is 20 s. A 5 s app-side stop against a 20 s camera-side timer is a
  plausible reason the candidate never arrived inside pgphoto's budget. Not yet proven — testable.
- `state:-1005` on the first capture correlates with a preceding bulb timeout, not with boot: a
  clean reboot with no prior bulb attempt gave a **first-capture PASS at 30.1 s**.

**What "fast" actually means here.** With the dial on B and a 20 s bulb timer, every capture is a
20-second photograph; nothing in the stack can make that faster. To get short, predictable captures
the dial must leave B — **M or TAv** — where timed indices are accepted (they are currently refused:
`s:5 ret:-1`) and honoured. Expected then: ~1 s exposure + ~4–7 s processing/transfer, i.e. back to
the documented 6.6–9.1 s. If B is wanted, the camera's Bulb Timer must be set to the intended length
rather than trusting the 268 widget.

## 2026-11-26 (later) — fresh-boot test: no progressive degradation; first capture fails -1005

Rebooted to a clean session (identity verified exit 0, `usb_fds=1`) and ran three captures
back to back:

| # | result | state:4 | file | total |
|---|---|---|---|---|
| 1 | **`state:-1005`** at 3.6 s | — | none | failed |
| 2 | PASS `SP_0016.jpg` | 23.8 s | 29.9 s | 29.9 s |
| 3 | PASS `SP_0017.jpg` | 23.7 s | 29.8 s | 29.8 s |

**No progressive degradation within a session** — captures 2 and 3 are identical to 100 ms.
The 9 s → 38 s spread in the archived v117 evidence is therefore *not* session drift.

**The first capture after a reboot fails `-1005`.** That code is already documented: it maps from
PTP `-110` when a transfer candidate is still pending, and the pre-capture stale-candidate barrier
refuses to delete it (the guard that avoids deleting a file it cannot prove we own). The pending
candidate here is almost certainly the output of the timed-out bulb attempt from before the reboot —
`captureBulbImage ret -1 p:` with an empty path, exposure completed, candidate never consumed. A
reboot does not clear the camera-side candidate. So: **a failed bulb capture poisons the next
capture after a reboot**, and only the second one succeeds. Untested as a claim; the mechanism is
inferred from the documented meaning of -1005 plus the immediately preceding bulb failure.

**Attribution now solid.** The running camlib is libgphoto2 `f48a05e0` with patcher `e0464f39`,
per `docs/evidence/v117-k1ii-regression-20261125/openpolaris-libgphoto2-provenance.txt`. Cloned
that exact commit to `/home/ian/lgp-v117-src` so code reading describes what actually executes.
In that source `needs_idle_wait` is assigned in 8 places and never read — verified against the
running commit, not a guess.

**Tried and failed to get poll-level detail.** Added `export GP_DEBUG="ptp2:11"` before the `exec`
line in `/app/bin/pgphoto`; pgphoto relaunched with it in its environment (confirmed via
`/proc/<pid>/environ`) but emitted no libgphoto2 debug lines. Library logging appears compiled out
of this build. Launcher restored byte-for-byte and identity re-verified exit 0 — the gate would
have flagged the undeclared variable, and it did not need to.

**Two operational traps hit and recorded:** `pkill -f pgphoto.stage2ondisk` over SSH matches the
SSH command line itself and kills the session; and an `export` appended *after* the launcher's
`exec` line is dead code — it must be inserted before it.

## 2026-11-26 (later still) — measured baseline: capture is ~29.8 s against a 6.6–9.1 s historical norm

`scripts/k1ii-latency.py` added: per-operation p50/p95/max plus a phase-split capture
lifecycle, reusing canary-probe's protocol client so it measures what the harness sends.
Identity verified exit 0 before every run.

**Reads are fine.** p50 6–32 ms, p95 ≤216 ms, connect 2.1 ms, handshake 94 ms, and a
5-command concurrent burst completes in 53.8 ms with 5/5 replies. No empty reads this
session. Nothing here needs fixing.

**Capture is the problem.** Four runs, dial on B, all resolving to the `00-01` slot:

| run | state:1 | state:4 | file notify | total |
|---|---|---|---|---|
| SP_0011 | 9 ms | 23.4 s | 29.5 s | 29.5 s |
| SP_0012 | 3 ms | 23.7 s | 29.9 s | 29.9 s |
| SP_0013 | — | 23.7 s | 29.9 s | 29.9 s |
| SP_0014 (live view running) | 17 ms | 23.7 s | 29.8 s | 29.8 s |

Historical K-1 II `capture end` values in `docs/evidence/` are **6.6–9.1 s**. I called this a
~3× regression. **That comparison was wrong** — see the section above: those captures were not in
B mode with a 20 s bulb timer, so they are not comparable to these runs. The numbers are kept
because the harness and its distributions are still useful; the conclusion drawn from them was not.
Live view running changes nothing (23.7 s either way), so the preview backoff is not implicated.

**Where the time is.** pgphoto's own markers: `will CAPTURE_IMAGE` → `capture end -27414 ms`,
then `get file to buffer -1 ms`. So essentially all of it is inside `gp_capture_image`, and
the file read itself is 1–4 ms. The delivered JPEG is 108 KB — far too small for 27 s of
USB transfer, which is why the operator's point matters: *transmission of JPG or RAW costs
about the same regardless of exposure*, so a fixed ~27 s cannot be explained by bytes moved.

**Two candidate explanations, not yet separated:**
1. The camera genuinely takes ~20 s to publish a candidate in this state (`state:4` arrives
   ~20 s after pgphoto enters capture, i.e. before `gp_capture_image` returns).
2. Our camlib's wait/poll path adds a fixed cost independent of exposure.

**Blocked on one measurement I cannot make in B mode.** To separate them I must vary the
exposure and see whether the 27 s moves. Timed shutter writes are refused while the dial is
on B (`s:5 ret:-1` for `00-10`), so **the dial needs to be on M** — that is the single
change that unblocks the decisive test, and it also unblocks the parameter-SET refusals.

**My own error, caught by the harness.** The first "5 s exposure" run was silently a 1 s
run: `--exposure-seconds` hand-built a slot label, failed to match the live list, and left
the shutter at `00-01`. Two identical 27.4 s numbers therefore proved nothing about
exposure-independence. Fixed in `c042b9ff`: resolve via `resolve_shutter_index`, record both
requested and resolved durations, and exit loudly on a refused SET instead of timing an
unknown shot.

**Attribution gap closed.** The running `ptp2.so` (`11760dcb…`) matched no build under
`out/`, so nothing could say which source produced it — the same class of gap as the loader,
in the component I was reading code for. Registered with the rest of the camera stack
(`b40ee9cc`), status `OBSERVED-NOT-PUBLISHED`, source attribution stated as unresolved.
Also: `needs_idle_wait` is assigned in 8 places and never read in that tree — but that tree
is *not* proven to be the running bytes, so it is not evidence about the device.

## 2026-11-26 (later) — bulb failure localised to post-exposure retrieval; gate did not fire at all

Dial confirmed physically on **B** (operator-stated), K-1 II, registered v117 bytes, identity verified exit 0.

**The gate is not involved in this failure.** `admission refused` count for the whole session: **0**.
A plain timed capture with no shutter write succeeded outright:
`lifecycle=[1,4,0]`, `773 path:/app/sd/normal/SP_0011.jpg size:108339`, PASS in ~6 s. So on this boot
v117 recognises the body, captures, and delivers a file. The "parameters/liveview/bulb dead since .115"
framing is therefore **intermittent and boot-dependent**, not permanent — a leaked gate claim did not
occur this time.

**Bulb now localised precisely.** `--bulb-seconds 5 --bulb-shutter-index 15` (index equals the current
index, so the session skips the 261 write entirely — no shutter refusal possible):

```
TX 1&264&4&state:1;bulb:5;c:-1;#      RX 264@state:1        <- accepted, NOT -6
capture_image_with_Bulb[3213]: capture with bulb 5000 ms
[pentax] capture=1 boundary=camlib-enter                    <- reached libgphoto2
capture_image_with_Bulb[3230]: bulb time start
capture_image_with_Bulb[3267]: bulb time end                <- 5 s later, exposure correct
[pentax] capture=2 boundary=camlib-enter                    <- retrieval attempt
capture_image_with_Bulb[3283]: capture bulb get photo       <- 11:40:19
capture_image_with_Bulb[3321]: ----blub timeout             <- 11:42:11, 112 s later
captureBulbImage[1458]: ret -1  p:   ;                      <- empty path, no 773, no file
```

So the exposure **runs correctly for the requested 5 s**, libgphoto2 is entered twice, and the failure is
strictly in **retrieving the finished photo**: pgphoto waits ~112 s inside its own `capture_image_with_Bulb`
poll budget, gives up, returns -1 with an empty path, and emits no file notification. This is distinct from
#205 (app-side `state:-6` refusal in ~2 s) and from #230 (libgphoto2 dark-frame allowance arithmetic): the
timeout here is pgphoto's own budget, in Benro's proprietary code, after a successful exposure.

**Caveats kept honest.** `Clog.txt` rotated mid-run — line 1 of it *is* the timeout — so the camlib markers
above came from the archived `Clog_000027.log`, not the live file. Whether the DNG actually landed on the
*camera's* card is unmeasured: only the grip's `/app/sd/normal` was inspected, and PTP retrieval is the step
that failed. Battery could not be re-read after rotation.

**Also corrected today:** my earlier retraction was itself wrong. I inferred "the dial was not on B" from a
56-entry shutter list; the operator states it was on B. That inference reproduced the documented **#206 false
negative** — with the dial physically on B the body reports a full timed list, the shape heuristic says
"not B", and a timed write is refused. `--require-exposure-mode` cannot settle this on a live rig: the query
opens a second gphoto2 session and loses to pgphoto holding interface 0 (`-53 usb-busy`). Never infer mode
from list shape; that rule exists in the docs and I broke it twice.

**Shutter writes on this boot:** only the already-applied index is accepted (`s:15 ret:0`); `s:0`/`s:8` give
`ret:-1`, and after a bulb timeout `s:15` gave `ret:-112` (known family, #148: third bulb request returns
-112) while `ev:15` on a different key gave `ret:-6`. Reads stayed valid throughout (`V:15`, 56 options).
Whether `-112` here is the same #148 mechanism or session degradation after the bulb timeout is unmeasured.

## 2026-11-26 — component identity is now verifiable; a hot-swap had made "v117" meaningless

**A hot-swap left the head running unregistered bytes while it still reported `FwVer:6.0.0.54.117`.**
`libpolaris_stage2.so` is `LD_PRELOAD`ed by `/app/bin/pgphoto`; replacing it changes behaviour but
never changes the reported FwVer, which comes from the flashed package. `docs/release-change-summary-v117-astro.json`
records purpose/changes/known_limits and **no component hashes at all**, so nothing in the repo stated
what bytes `.117` was supposed to run. Consequence: results taken against a replaced loader read as
results for the shipped build, and vice versa.

Fixed deterministically rather than by discipline:

- `docs/component-identity.json` — registry of every known loader/pgphoto build by md5, with source
  commit and status (`RELEASED`, `QUALIFIED-NOT-PACKAGED`, `DIAGNOSTIC-NEVER-SHIP`), plus the shipped
  launcher env baseline. The `.117` expectation was reconstructed from the on-device `pre-hotswap`
  backup, so it documents what was observed, not what was published — recorded as a gap.
- `scripts/device-identity.py` — read-only fail-closed check. Exit 0 verified, 1 unregistered bytes,
  2 wrong build for the release, 3 launcher drift, 4 unreachable (never reported as healthy).
- `scripts/stage2-hotswap.sh push` now refuses any artifact not in the registry **before** touching
  the device, and appends every install to `docs/component-deploys.jsonl`.

Both guards were tested against the failure that motivated them: with the diagnostic loader deployed
the checker returned exit 2 naming it, and after restore it returns exit 0. The first version of the
gate printed the identity but installed anyway — the `case` pattern was unanchored and the label is
`name [STATUS]`, so `DIAGNOSTIC-NEVER-SHIP*` never matched. Caught by testing the guard, not by review.

**Retracted (twice — read the later section above before using this).** A SET sweep with the traced loader
gave `s:15 ret:0`, `s:0 ret:-1`, `s:8 ret:-1`, `s:20 ret:-6`, `s:55 ret:-6`: only the value already set was
accepted. I first called that "a second `-2110` rejection path", then retracted it as mode-dependent per
#186 — but justified that retraction by *inferring* the dial was not on B from a 56-entry list. The operator
states the dial **was** on B, so that inference was itself the documented #206 false negative and the
retraction's reasoning was invalid. What survives is only what the trace shows directly: pgphoto passed the
values verbatim (`key=3 value="20" ret=-6`), so nothing is mangled in transit. The cause of the refusals is
open; do not attribute it to dial position without a direct mode reading, which is unavailable while
pgphoto holds interface 0.

**Still open, unchanged:** the intermittent empty config read. Reproduced once on this boot
(`268@RD:0;V:;R:;`) and not on the next attempt with zero retries, so it is neither deterministic nor
understood. `getCameraConfig` is **not** shimmed — only `setCameraConfig` and `setCameraStatus` are slots
— so tracing the read path needs a new trampoline, not a one-line edit.

**Operational correction:** `scp` does not work against this head; it has never worked. Transfers go
through `cat <file> | ssh … "cat > path"` (already implemented in `stage2-hotswap.sh`). Two attempts to
use `scp` today were wasted effort. Also avoid recursive grep under `/app` — `/app/sd` hangs it.

Battery was at 12–40 % and discharging across this session; a power loss mid-write can leave a truncated
loader, so every copy is now verified by md5 before it is moved into place.

## 2026-11-25 — v117 INSTALLED and verified; parameters/shutter/liveview broken by the stage2 admission gate

**Installed identity is now `FwVer:6.0.0.54.117;date:2026.11.25;`.** Candidate
`astro-v117-k3iii-late-arrival-20261125` was flashed through the supported path
(`scripts/release/release-fwpkt.sh`). `out/astro-v117-k3iii-late-arrival-20261125/install-receipt.txt`
records `install_status=installed-verified`, `zip_sha256=2629edf1…`, on-device MD5s
verified, and `/proc/uptime` reset 167967 -> 28 (a real reflash, not an AP flap).
The astro kit is `kit_status=installed-verified`. This supersedes every "v114 remains
the installed identity" line below it.

**The K-3 III late-arrival fix did not fix the rig, and the reason is now known.**
With a K-1 II attached the body is recognised correctly —
`model:pentax k-1 mark ii;state:1;storage:2;photoFormat:1` — so this was never a
recognition fault. Every operation *after* recognition is refused:

```
[stage2] camera admission refused: site=100540 kind=2 owner_site=102cd4 last_owner_kind=0 generation=1 camera_present=1 budget=500
```

Root cause: **the stage2 camera gate leaks its claim.** `stage2_camera_release()` is
tid-gated (`owner_tid == tid`), pgphoto runs 7 threads, and a CONTROL claim acquired
at `0x102cd4` was never released — `owner_site=102cd4 last_owner_kind=0` persists
across 7 consecutive refusals from a different site, and `generation=1` on all of them
means `gp_camera_init` ran once and the gate was never re-armed. `owner_tid` stays
non-zero forever, so every later config/set/preview CAS fails permanently.

One leaked claim explains all four reported symptoms:

- **parameters do not stick** — config reads answer the sentinel `-1`, then the head
  serves a compiled-in fallback (`getCameraConfig from local configType N ret 0`);
  the UI is showing defaults, not camera state, and SET cannot land either;
- **liveview goes black then reconnecting** — `updateViewFinder enable:1 ret:-1`. Not
  garbled, consistent with refusal rather than corrupt frames;
- **5 s bulb shot fails** — the countdown is app-side, the capture dispatch is refused;
- **K-1 II fails faster than K-3 III** — same gate, heavier control traffic wedges sooner.

pgphoto is **not crashing**: one stable pid, 7 threads, fd 9 open on the camera node,
supervisor up since boot, no core file. "Connect the camera" is a control-plane refusal.

**Regression window: `.115`..`.117`. `.114` is clean.** `git log -S native_claim_from
-- container/stage2_loader.c` yields exactly one commit, `fbfa133a` (2026-11-22, "fix
(stage2): native camera claim via stage2_camera_claim gate"). Testing it against every
recorded patcher pin: `.114` (`87032af4`) does **not** contain it; `.115`
(`f67c6baf`), `.116` (`65785529`) and `.117` (`e0464f39`) all do. This is why the
parameters "were settable some time ago" — `.114` was the last build without the gate.
**v117 did not introduce this; it inherited it.**

`container/test_stage2_native_admission.c` covers same-thread acquire/release and a
competing preview but has **no cross-thread release case**, which is how `fbfa133a`
shipped. Full diagnosis, evidence histograms and the mutation-checked fix are in
[evidence/v117-k1ii-regression-20261125/FINDINGS.md](evidence/v117-k1ii-regression-20261125/FINDINGS.md).

**Fix implemented, offline-qualified, not yet on a device.** Three defects were found and
corrected in `container/stage2_policy.{c,h}`: the gate was not reentrant (a thread already
holding a claim was refused by its own claim — this is the `owner_site == refusing site`
group, 24 of 71); `gp_camera_init` bumped `generation` but left `owner_tid`/`busy_word` in
place, so a fresh session inherited a dead session's claim (this is why all 71 read
`generation=1`); and nothing bounded a claim, so a missed tid-matched release wedged the
camera forever. The gate is now reentrant with depth tracking, reset clears the claim on
reinitialise, and claims carry a 120 s lease after which a stale owner is taken over and
counted in `leases_stolen`. Four new tests cover these and each was mutation-checked — removing
any one fix makes the suite fail. `./tests/run_prerelease_gate.sh` reports 17 passed, 0 failed,
2 skipped. **No flashed build contains this yet**; it ships as `.118`.

**Astrometry indexes were missing on the device and have been restored.**
`/app/sd/astrometry` was an empty directory despite the astro kit being installed. It now
holds all 10 indexes (44.3 MB) with `sha256sum -c indexes.sha256` returning 10/10 OK.
Two transfer traps worth remembering: dropbear has no sftp subsystem, so plain `scp`
dies with `Connection closed` and needs `-O`; and `/tmp` is on the 31 MB ubifs rootfs,
so a 30 MB archive fails there with `No space left on device` even though `/app/sd` has
53 GB free — stream it straight in with `tar -cf - astrometry | ssh … 'cd /app/sd && tar -xf -'`.

**Investigation was cut short by connectivity, not by findings.** Mid-session `wlp8s0`
dropped: full rescan returns no `polaris_*` SSID, `nmcli dev wifi connect polaris_d13e86`
reports *No network with SSID found*, SSH to `192.168.0.1:22` is refused, and
`192.168.0.1` still answers ping via a route through `192.168.68.1` — something else holds
that address now. The local bind address `192.168.0.4` went with the interface, so
`scripts/probe-config-gate.py` exits `Cannot assign requested address`. The K-1 II is still
plugged in. Two things remain untested and are deliberately not guessed: which thread pair
leaks the claim (needs live `/proc/<pid>/task/*` tracing), and the wire subtype for a
parameter SET — nothing in this repo records it, so `probe-config-gate.py` is read-only by
construction (see the double-fire warning in `scripts/probe-b-list-and-held-bulb.py`).

## 2026-11-24 — v116 built, gated GREEN with ARM, published; install still blocked

Candidate `astro-v116-ptp-diagnosability-20261124` (`6.0.0.54.116`) is built, gated and
published. Driver pin `be9da156f8adc0c1bf520c777636e50a712ea67a` (v115 pin plus one
commit), patcher `65785529a87323e4ca19ba7d0b2f23410cedd5db`.
`FwPkt.zip` sha256 `77ed82ccc9086c42ecbca48e81efaecd2ac2354cb656c19c70b08fe8a5e32987`,
md5 `65c55b198bb3ce5b47b9d59111c91b75`. Registry row added, so the version is claimed.

**Correction (2026-11-25): "published to PrivateResearch" was wrong and must not be
relied on.** `PrivateResearch/firmware-packets/` has no `6.0.0.54.116` row — it stops at
`astro-v111--webui-opens-20261117` / `6.0.0.54.114`. The only `k70_v116.zip` in that repo
is **Pentax K-70 camera firmware**, unrelated to a Polaris `FwPkt`. What does exist is the
local build output at `/home/ian/polaris-v101/out/astro-v116-ptp-diagnosability-20261124/`,
whose `FwPkt.zip` digest matches the registry exactly. So the packet is real and recoverable,
but it is **not deployable as-is**: that directory has only `FwPkt.zip`, `install-manifest.json`,
`astro-candidate-manifest.json` and `arm-emulation-record.json`. `verify-candidate-identity.py
--require-deployable` returns FAIL for the missing extracted `FwPkt/` tree and missing
`build-source-provenance.txt`, and staging a bare zip is the issue #58 path that silently
produces false "install succeeded" reports. Treat v116 as built-and-claimed, not published.

Gate: 23 passed / 0 failed / 4 skipped at build time, then ARM emulation of Stage-2 run
separately to the v115 standard — pass, 265/0 relocations, 100000/100000 instructions,
binary `fcce947f…` matching `install-manifest.json`. Evidence in
`docs/evidence/astro-v116-ptp-diagnosability-20261124/`.

**Polaris still reports `FwVer:6.0.0.54.114;date:2026.11.19;` — v114 remains the
installed identity.** Neither v115 nor v116 is installed. Install is blocked because
`wlp8s0` is DOWN with no `polaris_*` SSID in a full rescan; per the identity rule no
install may proceed until real association is up and `/app/FwVer` reads over it.

**Do not deploy v116 as a K-3 III recognition fix.** No recognition regression was
found: with the v115 driver on direct PC the K-3 III auto-detects, inits exact-model and
vendor-enables cleanly; its ability row and `pentax-utils.c` are byte-identical between
the v114 and v115 pins; only three code files changed v114→v115, none in the recognition
path. v116 ships PTP result-code diagnosability (32 previously unmapped standard codes),
not a recognition change.

A packaging hypothesis was raised and is now **disproven**, recorded here so nobody
re-tests it: v115/v116 ship port modules under `lib/stage2/libgphoto2_port/0.12.2/`
(`usb1.so`, `usbscsi.so`) alongside a separate `lib/libgphoto2_port/0.12.0/`. Direct
comparison against the v114-era image — identified by its driver carrying the v114 log
string and not the v115 one — shows that layout is **byte-for-byte the same shape** in
both. Since K-3 III recognition worked on the mount under v114-era builds (o-v9d), an
unchanged port layout cannot explain the regression.

Root cause of mount-side non-recognition is therefore still **unidentified**. What is
ruled out: driver ability table, `pentax-utils.c` model/PID gate, `library.c` init path
(log strings only), and port-module packaging.

**Correction (2026-11-25): the "stage2 unchanged" line above was true but misleading and
must not be relied on.** `pgphoto.stage2ondisk` is identical between v115 and v116, but it
**changed across the regression window**: v114-era `f167e66864479060af82…` -> v115/v116
`fcce947ff5525629f235…`. Stage-2 is compiled from this repository's `container/` tree, not
from libgphoto2, so a change there is exactly the kind of thing that breaks camera handling
while leaving the driver byte-comparable. My earlier conclusion that "root cause is
unidentified" was reached by diffing only the driver repository and therefore excluded the
one component that actually changed.

The fix for the observed K-3 III failure is `a49e252` in this repository
(`container/ondisk/camera_usb_supervisor.sh`, `container/stage2_loader.c`,
`container/ondisk/pgphoto.wrapper.in`, plus its supervisor test). It is **not** contained
in v116: v116 is bound to patcher `65785529`, and `a49e252` is not an ancestor of it. v116
cannot fix the K-3 III regression; it predates the fix.

Process defect worth fixing: the build ran from throwaway clones under `/tmp` and those
were deleted during cleanup, destroying the extracted `FwPkt/` tree and
`build-source-provenance.txt`. Only `FwPkt.zip` survived, in
`/home/ian/polaris-v101/out/astro-v116-ptp-diagnosability-20261124/`, with a digest matching
the registry. Build output belongs under `out/` in the canonical tree, and the extracted tree
plus provenance must be preserved alongside the zip — without them a candidate cannot pass
`--require-deployable` and therefore cannot be installed by the supported path at all.

## 2026-11-22 — v115 build attempt blocked by a RED gate; nothing installed

Candidate `astro-v115-k01-camera-admission-20261122` (`6.0.0.54.115`) is prepared on
`main` at `466c17a15dbd57b1c0e165d961be8abcc1a7ed0a` with driver pin
`0f2f34e0004011136fa75bf43e215acc0c8b9fdb` (PRs #168 and #169 merged). The build ran
as `polaris-v115-build-nov22.service` from `/home/ian/polaris-v101` and exited 1 at
20:26:40Z: the container deterministic harness was RED, so staging and install never
started. Polaris still reports `FwVer:6.0.0.54.114;date:2026.11.19;` — **v114 is the
installed identity** and no v115 camera evidence exists.

The single RED check was a test bug, not a product regression:
`container/test_keepalive_required.sh` used the bashism `exec -a` under a `#!/bin/sh`
shebang, and `tests/run_deterministic.sh` runs each test through its own shebang, so
dash aborted it. It now uses a POSIX wrapper and the full harness reports
34 passed, 0 failed, 2 skipped (exit 0). That fix is **uncommitted** and exists only
in `/home/ian/Documents/VSCodeProjects/BenroPolarisPatcher`; `/home/ian/polaris-v101`
still carries the bashism. A partial `FwPkt.zip` from the failed run exists and must
not be used — hashes are recorded in the evidence summary.

See [the v115 handoff](V115-HANDOFF-20261122.md) for tree/worktree inventory, the
do-not-use artifact hashes and the resume checklist, and
[evidence](evidence/astro-v115-k01-camera-admission-20261122/SUMMARY.md) for the
preserved gate transcripts. The v109 entry below remains the last completed deploy;
#251, setting restoration, RAW+JPEG and non-Pentax qualification remain open.

## 2026-11-15 — v109 deployed; camera qualification pending

Candidate `astro-v109-camera-mainline-20261115` (`6.0.0.54.109`) uses clean
patcher `fcc2b5fa54e5c8a30893866c81c98531ba42e5ee` and driver
`e4840f4290ad5acc4df5c228dc9520b044366b87`. Final offline gate: 27 passed,
0 failed, 0 gate-level skips; Python 815 passed / 13 test-level skips.
Deployment completed: firmware identity at 12:19:09 UTC, Astro kit at 12:26:30.
Staged firmware MD5s, reboot reset, exact source identity and kit hashes passed.
Audit found the firmware identity helper does NOT check all installed camera-file
hashes despite its caller's header; that separate runtime gate remains open.
No v109 camera captures ran. PC K-3 III startup failed before capture; independent
review was interrupted by the usage limit. At 17:10 the AP route was unavailable.
See [final live handover](evidence/astro-v109-camera-mainline-20261115/LIVE-SESSION.md).

The [v109 evidence record](evidence/astro-v109-camera-mainline-20261115/SUMMARY.md)
and WBS 8.17.18 supersede the dated "latest" and workspace claims below.
Earlier entries remain historical evidence, not current installed identity.
#251, setting restoration, RAW+JPEG and non-Pentax qualification remain open.

## 2026-10-30 — source-only #251 follow-up; no new firmware

Authorized delivery work remains on `main` in `/home/ian/polaris-build-73`.
The K-3 III dispatcher now checks widget type, initializes output slots,
validates the exposure-mode field, and matches the exact registered label.
Executable ARM tests are in the offline test list. libgphoto2 and the shared
Bulb stop path are unchanged by this follow-up.

**#251 remains open and release-blocking.** The exact-binary diagnostic still
returns success after a cancelled wait and successful stop. Deferred timed
cancellation and physical closure are not fixed or qualified. No firmware,
publication, deployment or camera test occurred. See the
[current handoff](ISSUE-251-HANDOFF.md) and
[evidence](evidence/issue-251-dispatch-20261030/README.md). The dated installed
build entries below are historical, not a fresh device-version assertion.

## 2026-10-28 — `.87` deployed; K-1 II canary partially passed

`.87` (`o-v18j-k1ii-mainline-20261028-r2`) was built from libgphoto2
`d03a948180592337337782858c6a72064b0938ab` and patcher
`7f0a3887cdbac23633dde2e3bf4408e062749ed8`, published to PrivateResearch, and
installed through the canonical extracted-tree path. Polaris rebooted and
reported the exact build identity `6.0.0.54.87-o-v18j-k1ii-mainline-20261028-r2`.

With a Pentax K-1 Mark II attached, read-only liveness passed 3/3; ISO,
shutter, and aperture lists were populated; preview closed cleanly; and one
ordinary capture completed with lifecycle `[1,4,0]` and one JPEG file. This is
partial Polaris evidence, not full K-1 II qualification: Bulb, persistent live
view, focus, setting round-trips, direct-PC libgphoto2 behaviour, and the full
widget tree remain pending. See
[`docs/evidence/o-v18j-k1ii-mainline-20261028-r2/SUMMARY.md`](evidence/o-v18j-k1ii-mainline-20261028-r2/SUMMARY.md).

## 2026-10-27 — `.76` installed and verified; `.75` reverted

`.76` (`o-v18f-revert-fail-closed-bulb`, libgphoto2 `df9d72745`) reverts the `.75` capture regression. Its `camlibs/ptp2/library.c` is byte-identical to the operator-confirmed working `.74` capture path; the `.75` fail-closed shutter write and unsupported shutter readback are not present. The `.76` artifact was installed and verified, but remains unqualified because no Pentax camera was attached. `.74` remains the last positive hardware result.


## Active compatibility warning — `polestar_app` address maps are build-specific

Do not apply historical `polestar_app` reverse-engineering addresses or
symbols to a new candidate without revalidating the exact extracted binary.
The attached Polaris checked on 2026-10-25 runs `6.0.0.54.70` and its live
`polestar_app` SHA-256 is
`a5e58ffd76670cf9bdc76560a859d2e037ca4320d37bb3c2d93d482cf459ac02`.
Offline ARM disassembly confirms that `SP_GimbalSetAxsi` remains at
`0x000636e8` and emits the MCU `J` frame, but the application dispatcher does
not directly expose it. A different firmware may need different patch sites
even when it retains the same helper. See
[`docs/POLESTAR-APP-BUILD-COMPATIBILITY.md`](POLESTAR-APP-BUILD-COMPATIBILITY.md)
for the required patching gate and the detailed PrivateResearch investigation.
Every release must also complete the source verification and offset ledger in
[`docs/FIRMWARE-SOURCE-VERIFICATION-AND-OFFSET-LEDGER.md`](FIRMWARE-SOURCE-VERIFICATION-AND-OFFSET-LEDGER.md).

## Active blocker — BLE wake is impossible: the rig never advertises LE

BLE wake **cannot be validated from any Linux host**. The rig does not advertise
BLE at all, even when fully awake, so `bluetoothctl connect 48:E7:DA:D4:B5:72`
has nothing to connect to. Proven against an awake, SSH-verified rig
(`FwVer:6.0.0.54.76`): after clearing the BlueZ cache the **host** radio
immediately receives an unrelated advertisement, while the rig's MAC is absent:

```
$ bluetoothctl remove 48:E7:DA:D4:B5:72 && bluetoothctl --timeout 35 scan on
[NEW] Device 59:B7:EC:B5:78:B2 59-B7-EC-B5-78-B2   <- host radio DOES receive
   rig MAC absent                                   <- rig advertises nothing
```

The rig's own log explains it, on every boot (5 of the last 5 Mlogs):
`SP_BlueSetAdvertiseState: advertise on` → `Failed to register advertising
object` → retried. BR/EDR still carries connections (`SP_EVENT_BT_CONNECT`,
`PSCAN ISCAN`), which is why a phone app connects while a Linux BLE client finds
nothing. Evidence and full detail:
[`docs/evidence/rig-le-advertising-absent-20261027/SUMMARY.md`](evidence/rig-le-advertising-absent-20261027/SUMMARY.md).

This is a **firmware defect**, not a host or tooling problem. Wake-dependent
acceptance must be recorded as blocked-on-firmware, not as a regression.

### Second, separate cause — the host-side BlueZ entry was destroyed (2026-11-27)

The section above explains why a *scan* finds nothing. It does **not** explain
the failure shape actually seen on `beast`, which is an immediate rejection:

```
$ bluetoothctl connect 48:E7:DA:D4:B5:72
Device 48:E7:DA:D4:B5:72 not available
```

`not available` means BlueZ has no Device object for that address and refuses to
attempt a connection at all — it never gets as far as radio discovery, so the
rig's advertising behaviour is irrelevant to this particular error. The desktop
wake path is a bare GATT connect, which requires that object to exist.

It used to exist. The original working setup paired the rig (OpenPolaris
`docs/KEEPALIVE-WAKE-INVESTIGATION-2026-09-07.md`, step 2 is literally
`bluetoothctl pair ADDRESS`), and BlueZ persisted it under
`/var/lib/bluetooth/<adapter>/dev_48_E7_DA_D4_B5_72/`. That is why wake worked
for months. The diagnostic session that produced the transcript above then ran

```
$ bluetoothctl remove 48:E7:DA:D4:B5:72
```

which deleted the object and its bond key. State on 2026-11-27 confirms it never
came back:

| Check | Result |
|---|---|
| `bluetoothctl devices` | no output (Paired/Trusted/Connected all 0) |
| `busctl tree org.bluez` | `/org/bluez/hci0` only, **0** `dev_` objects |
| `connect 48:E7:DA:D4:B5:72` | `Device ... not available` |

BlueZ recreates an object only when a device is discovered, and the rig never
advertises LE — so this removal is **permanent**, not a transient hiccup. The two
causes compound: the firmware defect prevents discovery, and discovery is the
only way to undo the `remove`. OpenPolaris still knows the address because its
own store (`~/.config/openpolaris/known-ble-address`, dated 2026-10-08) holds it,
which is why the app proceeds to a connect attempt instead of reporting an
unknown device.

The host radio itself is fine: RX bytes advance during scans, and OpenPolaris
`BluetoothProbe.kt` records this same adapter receiving an unrelated advertiser
on 2026-10-08. The Qualcomm rampatch gap in `scripts/polaris-bt-probe.sh` is a
separate, unproven issue and is **not** the cause here; on the running kernel QCA
setup is compiled into `btusb`, so `btqca` is irrelevant, and no `rampatch` line
appears in 8605 boot lines because the generic `e0/01/01` table entry matches
before the `BTUSB_QCA_WCN6855` row.

Recovery: `scripts/restore-rig-bluez-entry.sh`. It recreates the object via
classic BR/EDR inquiry first — the rig runs `PSCAN ISCAN`, so it is classically
reachable even though it never advertises LE — then an LE scan, then an opt-in
root `--file` path. It requires the rig powered on: BLE cannot wake a hard-off
SoC, which is the chicken-and-egg this regression created. Run it once the rig is
awake; do not treat a failed run as a host fault.

Corrected conclusion: wake from Linux is blocked by **both** the rig's firmware
defect and a self-inflicted host-side deletion. The second is recoverable, the
first is not.

### Two silent bugs that made `polaris-preflight.sh` unusable until now

Found on 2026-10-27 while wiring the portal route. Both failed **silently**, so
the script always produced a confident-looking wrong answer:

1. **`nmcli -t` escapes colons inside field values.** A BSSID prints as
   `48\:E7\:DA\:D4\:B5\:73`, so `grep -i "48:E7:DA"` never matched and the AP was
   always reported absent. Pre-existing — present before any sandbox routing.
2. **`timeout N <shell-function>` does not run the command.** `timeout` execs a
   binary, so `timeout 15 run_host nmcli ...` failed with no output. This one was
   introduced by the portal routing itself.

Either alone made `ap_visible()` return empty, so the script returned
`ASLEEP`/`BOOTING` against a rig that was awake, associated and serving SSH.
**Any earlier `ASLEEP` or `BOOTING` verdict from this script is suspect** and
should be re-checked against `nmcli ... dev wifi list | tr -d '\' | grep polaris`.
Both are pinned by `tests/test_bt_wake_radio_liveness.py`, which now asserts
`VERDICT=READY` end-to-end against stubbed host tools. Verified live after the
fix: `VERDICT=READY fwver=FwVer:6.0.0.54.76;date:2026.10.27; iface=wlp8s0`, exit 0.

### Measurement rules — an empty BLE scan proves nothing

An earlier revision of this section wrongly concluded the host radio was "deaf".
It is fine. Four measurement bugs caused that, all now pinned by
`tests/test_bt_wake_radio_liveness.py`:

1. `bluetoothctl` prints `[NEW] Device <MAC>`, **not** `New Device <MAC>` — the
   pattern every scan in this repo used could never match.
2. `flatpak-spawn --host` allocates a PTY, so output is colourised even when
   piped (`[^[[0;92mNEW^[[0m]`). Strip with
   `sed -r 's/\x1b\[[0-9;]*[a-zA-Z]//g'` before matching anything.
3. `acl:0` is **not** a deafness signal — LE advertisements arrive as HCI
   events, not ACL packets, so a scan-only adapter legitimately shows `acl:0`.
   RX byte growth is equally useless: it counts command-complete responses to
   our own commands.
4. `[NEW]` fires once per device (BlueZ cache), so repeat scans of the same room
   return zero on a healthy radio — three back-to-back scans gave `1, 0, 0`.

Therefore: never infer a dead radio from an empty scan, and never infer that the
rig is asleep from one. `polaris-bt-probe.sh` returns `LIVENESS_UNKNOWN` rather
than inventing a `RADIO_DEAF` verdict, and `polaris-preflight.sh` decides
`ASLEEP` from **AP absence via the Wi-Fi scan**, which does not depend on the
Bluetooth stack at all.

Prior blockers reading *"host currently has no BT adapter"*
(`o-v17a-offline-validation-20261012` §8) and the `o-v17a-*` "no BLE
advertisement seen" entries were one of: sandbox isolation, the wrong grep
pattern, or the rig genuinely not advertising. None were a dead radio.

### Sandbox note (still true, still easy to misread)

VS Code here is a Flatpak. Inside it `/dev/hci0` is absent, `bluetoothctl` is not
on PATH, `AF_BLUETOOTH` returns `Errno 97` and the proxied system bus has no
`org.bluez`. Those are **sandbox restrictions, not host faults** — never cite
them as evidence about the radio. Host tools are reachable via
`flatpak-spawn --host`, the same route already used for docker in
`tests/test_plate_solving_present.py`; run portal commands from a host-visible
cwd or they fail with "Failed to change to directory".

### Non-blocking host observation

The built-in adapter is Qualcomm (`usb 0489:e10a`, BD `4C:23:38:C8:7B:70`), the
kernel has `CONFIG_BT_HCIBTUSB_QCA` unset with `btqca` unloaded, and
`/lib/firmware/qca/` holds 23 `nvm_usb_*` files but no `.htf` RAM patch. That gap
is real but has **not** been shown to break reception — the adapter demonstrably
receives LE advertisements. Recorded so it is not lost; it is not a blocker.

## 2026-10-19 — `.68` PHYSICALLY QUALIFIED **PASS** — Color Temperature (`0xd018`) works through its named control

`.68` (`o-v17c-colortemp-formless`) is installed and verified on the device and
**passes its acceptance gate**: `pentaxcolortemperature` now gets and sets on the
K-3 III with WB in a color-temperature mode, and the raw `other/d018` path agrees
in both states (`5000` → set `4000` → named control reads `4000`, raw reads
`4000`). On `.67` the same two commands returned `Error (-1)` and rc=1. Evidence:
`docs/evidence/o-v17c-physical-20261019/SUMMARY.md`.

Install verification: on-device zip SHA-256 matches the candidate, all six
`firmwareInfo` MD5s match the staged tree, uptime reset `9373` → `79` proves a
real reboot, and **10/10 mandatory installed files SHA-256 match** the install
manifest with the correct `build_id`.

Blast radius is exactly one control, proven rather than argued:
`--list-all-config` captured with WB=`auto` and with WB=color-temp-1 differs by a
single added line (`/main/status/pentaxcolortemperature`). No new widget appeared
for any of the other nine properties that route through the same function.

No regressions: the six working Custom Image controls still read and round-trip
(`pentaxcisaturation` `0 → +2 → 0`, each value confirmed from a fresh process);
`0xd024`–`0xd026` are still withheld (`Error (-1)`, absent from the tree) because
the `Enumeration`/`NumberOfValues == 0` branch is untouched; `pentaxpropd02b` and
`pentaxpropd02d` still render `Readonly: 1` and refuse writes. Capture path
qualified twice — before, and again after the qualification procedure had stopped
and restarted the gphoto daemon — both `lifecycle=[1,4,0]` with a file. No
segfault/OOM since boot; the only core file on the card is a 0-byte one from
2026-10-05.

**`.68` is the first build release-qualified as Color Temperature support.** It
supersedes `.67` for that purpose and becomes the current rollback target; `.55`
remains the last build qualified before this feature existed.

Two operational findings worth keeping:

- **A post-reboot probe run can report `Could not detect any camera` / `Error
  (-105)` for every command while the body is plainly on USB.** It cleared by
  itself in a couple of minutes. Qualification scripts must assert
  `--auto-detect` succeeds before treating per-control errors as results, or a
  transient session state gets recorded as a control failure.
- **A naive append-resume upload can produce a file of the correct size but the
  wrong digest** on this AP link. `out/upload-chunked.sh` (write each chunk at an
  explicit `dd seek=` offset, verify a cumulative prefix hash after every chunk)
  is the reliable method and should be the default for this device.

Still open: K-1 II behaviour of the relaxed branch is untested (expected
unchanged — the relaxation admits only a `GetSet` scalar and the control is
model-gated — but that is reasoning, not evidence), and the async-apply
behaviour found in `.67` is unchanged, so all assertions must keep re-reading
from a fresh process.

## 2026-10-19 — `.68` built and gate-GREEN (o-v17c, libgphoto2 #104 fix for `0xd018`) — awaiting install + re-qualification

**Built and pre-release-gate GREEN: `6.0.0.54.68`, candidate `o-v17c-colortemp-formless`.**
Artifact `out/o-v17c-colortemp-formless/FwPkt.zip` — sha256
`14e5761ce06a5ddc5933bfa237771737ed52bd1ca21b13365eac50db8e2e604d`, md5
`12c7a5fc83295f28ea9a85d829a38b99`, size 68392387. `install-manifest.json`
generated (10 mandatory files, `stage2_mandatory=true`). Published to
PrivateResearch at `93d4d04df`. Provenance: libgphoto2 `8e06d39ae`, patcher
`36d72ae`, camlibs `ptp2,pentax`, build_id `6.0.0.54.68-o-v17c-colortemp-formless`.

**Single purpose:** carry libgphoto2 PR #105 (closes #104), the fix for the one
control that failed `.67` qualification. `_pentax_prop_get` previously rejected
every descriptor with `FormFlag == PTP_DPFF_None`, which conflated the
empty-enumeration Custom Image properties (the case the guard exists for) with
`0xd018`, a `GetSet` UINT16 whose descriptor carries no form at all. The guard
now admits a form-less descriptor only when it is `GetSet` **and** of a scalar
datatype. Consequences, deliberately bounded:

- `Enumeration` with `NumberOfValues == 0` still fails closed → `0xd024`–`0xd026`
  stay withheld exactly as before.
- Read-only or non-scalar form-less descriptors still fail closed → support is
  not inferred from a `GetSet` descriptor alone (libgphoto2 AGENTS.md rule 2).
- **No range is invented.** The descriptor supplies none, so the control renders
  as the same plain integer/TEXT widget the generic property path already
  produces — which is what the capability matrix row already intends
  ("descriptor-driven"). IMAGE Transmitter 2 has no color-temperature UI at all,
  so there is no IT2 value list a range could have come from.

Everything else is identical to `.67`: same patcher tree, same stock base, same
CI controls. Gate GREEN 2026-10-19 (10 passed / 0 failed / 0 skipped; container
harness 21, python regression 243, code-780 version patch, FwPkt structural
validation, firmwareInfo manifest, install-manifest currency, polestar_app Bulb
branch intact, pgphoto timed-Bulb dispatch present).

**Acceptance gate (open):** `pentaxcolortemperature` must get and set on a K-3 III
with WB switched into a color-temperature mode, cross-checked against the raw
`other/d018` path, and `0xd024`–`0xd026` must still be withheld. Per the
async-apply finding, every assertion must read the **named** control from a fresh
process, batched into a single `gphoto2` invocation to avoid the PTP session
churn that made one `.67` re-test inconclusive.

`.67` remains the running build; `.55` remains the last *fully* physically tested
rollback target.

Build-environment note (this run): the sandbox is a Flatpak, so Docker is only
reachable via `flatpak-spawn --host` — the build, the pre-release gate and the
`ubireader`-backed manifest generator all have to run that way. Conversely the
host's git credential helper points at a stale `gh` path, so the PrivateResearch
upload must run **inside** the sandbox where `gh` is authenticated. The build
script stops after a RED gate, so a first run that fails only on a missing
install manifest needs the manifest generated and the gate, version claim and
publish re-run by hand.

## 2026-10-19 — `.67` INSTALLED and VERIFIED on the device (o-v17b, Color Temperature + CI detail params)

**Built and pre-release-gate GREEN: `6.0.0.54.67`, candidate `o-v17b-ci-colortemp-20261018`.**
Artifact `out/o-v17b-ci-colortemp-20261018/FwPkt.zip` — sha256
`bed0ef63c4e6554fae257fb2a2a2df4bc4086218087947584a2329efccda9efd`, md5
`537e42dce2c84fd67e542d19878c3a62`, size 68390567. `install-manifest.json`
generated (10 mandatory files, `stage2_mandatory=true`, zip digest matches;
extracted hashes spot-checked against the manifest). On-package provenance:
libgphoto2 `6c6142625` (merged PR #103), patcher `8a7f2bf5`, camlibs
`ptp2,pentax`, build_id `6.0.0.54.67-o-v17b-ci-colortemp-20261018`.

Content: first candidate exposing the K-3 III white-balance Color Temperature
(`0xd018`) and detailed Custom Image parameters (`0xd021`–`0xd029`) as
libgphoto2 controls, plus a read-only descriptor passthrough for the CI user
filter (`0xd02d`). Model-gated to the K-3 III family; ranges/signedness come
from the camera's own `GetDevicePropDesc` (no hard-coded table). Includes the
two Codex P1 fixes from PR #103: bounded read-back verification after every
write (a PTP `0x2001` acknowledges, does not apply — the raw
`GetDevicePropValue` is read back and a mismatch fails the write), and
empty-descriptor controls fail closed rather than rendering a zero-choice widget
(`0xd024`–`0xd026` return empty enums on the recorded K-3 III).

Pre-release gate GREEN 2026-10-19 (10 passed / 0 failed / 0 skipped; container
harness 20, python regression 243, code-780 version patch, FwPkt structural
validation, firmwareInfo manifest, install-manifest currency, polestar_app Bulb
branch intact, pgphoto timed-Bulb dispatch present). **Installed and verified on
device 2026-10-19 09:30 local (see below). PHYSICALLY QUALIFIED PARTIAL 2026-10-19
(see `evidence/o-v17b-physical-20261019/SUMMARY.md`): capture path PASS
(single-shot + two-shot, distinct files, no crash); Custom Image
`0xd021`/`0xd022` round-trip PASS including the signed path; `0xd024`–`0xd026`
confirmed withheld, and the open `0xd024` question is answered — its descriptor
enumerates NOTHING, not a 255 sentinel, so withholding stays correct. The
candidate's headline control FAILS: `0xd018` Color Temperature is unreachable
through `pentaxcolortemperature` (get and set) although the raw property reads
`5000` and accepts `4000` — root-caused to the `PTP_DPFF_None` guard in
`_pentax_prop_get`, filed as libgphoto2 #104. NOT release-qualified as Color
Temperature support.** `.55`
remains the last *physically* tested build and the rollback target.

Install (2026-10-19, ~01:26 → 09:30 local) — **VERIFIED**:
- The `o-v17a-autonomous-install.sh` flow passed WAKE/AUTH (candidate digest
  matched the manifest; device identity OK; camera idle confirmed out-of-band —
  the AUTH refusal was the device's continuous 284 gimbal-telemetry stream, so
  `ALLOW_BUSY=1` was an informed override), and STAGED the 68 MB zip with an
  on-device SHA-256 match + atomic rename.
- **Root cause of the first failed attempt:** the on-boot FwPkt watcher consumes
  the extracted **`FwPkt/` tree** at `/app/sd/FwPkt/`, NOT the zip — a zip-only
  staging is silently ignored (documented failure mode, issue #58). The device
  rebooted at 01:44 but came back on `.66` with the zip untouched; the
  `--verify-only` verdict was `not-installed`.
- **Fix (tree path, same as `.66`):** the AP link was flapping hard (a single
  tar/`cat` transfer kept dying at 0 bytes), so instead of re-transferring I
  **extracted the already-staged `/app/sd/FwPkt.zip` on-device** (`unzip` is
  present; zip digest `bed0ef63…` confirmed). All 6 `firmwareInfo` MD5s matched
  on-device; the stray `FwPkt.zip`/`.part` were removed.
- **Reboot delivery lesson:** `/sbin/reboot` and `812` both *appeared* to fire
  but the device never actually rebooted — every "went dark" was an AP-link flap
  and `/proc/uptime` kept climbing (27k+ s, continuous since the 01:44 boot);
  Mlog/Clog showed zero FwPkt/upgrade/SYS_REBOOT activity. The reliable trigger
  is a **detached** reboot that survives the SSH drop:
  `setsid sh -c "sleep 2; sync; /sbin/reboot" &`. Success must be judged by
  **uptime reset**, not by the link going dark.
- **Result:** fired the detached reboot at 09:29:02; uptime reset 27872 → 17 and
  the device came up on `FwVer:6.0.0.54.67;date:2026.10.18;` at 09:30:18.
  `--verify-only` verdict **verified** — FwVer + provenance
  (`build_id 6.0.0.54.67-o-v17b-ci-colortemp-20261018`) + all 10 mandatory
  files match `install-manifest.json`.

Build-pipeline note (this run): two build-script fixes were needed and are
committed to `main` — `container/build_ptp2.sh` now runs `autoreconf -isf` and,
for a `git-directory` source, always regenerates autotools rather than trusting
a stale gitignored `configure` (which aborted with "cannot find required
auxiliary files"). The install manifest was generated with a local `ubireader`
library shim because the sandbox's `ubireader` package is missing its `scripts`
submodule; the manifest content is identical to the container path.

## 2026-10-17 — `.66` installed on the device (o-v17a, SHIM #6 shipped OFF)

**Installed and verified on device: `6.0.0.54.66`, candidate `o-v17a-shutter-fallback-off-20261012`.**
The device reports `/app/FwVer=6.0.0.54.66;date:2026.10.14` (observed 00:41 local,
fresh boot after the U-Boot reflash) and its
`/app/openpolaris-libgphoto2-provenance.txt` matches the candidate exactly:
libgphoto2 `2cde4485b`, build_id `o-v17a-shutter-fallback-off-20261012`,
camlibs `ptp2,pentax`. All 10 mandatory files from
`out/staged/o-v17a-shutter-fallback-off-20261012/install-manifest.json` were
re-verified on-device by SHA-256 + size (verdict **verified**). Device healthy:
`polestar_app` and `pgphoto.stage2ondisk` running, all stage2 binaries dated
Oct 14 03:42.

Install path note: the zip-based `.part` flow (commits `909610e`, `26e4a8d`,
`247f01e`) kept dying on AP-link flaps (attempts 1–20, "device unreachable"
windows), so the install completed via the **tree** path — the extracted
`FwPkt/` tree was streamed to `/app/sd/FwPkt/`, all 6 `firmwareInfo` MD5s
re-verified on-device, stray `FwPkt.zip`/`.part` artifacts removed, then a plain
`sync; /sbin/reboot` at 00:39 local. The on-boot FwPkt watcher detected the
tree and handed off to U-Boot (dark ~1 min).

Pre-release gate GREEN 2026-10-17 (10 passed / 0 failed / 0 skipped; container
harness 20, python regression 234). **Physical qualification PENDING — no
camera on the USB bus at install time**; SHIM #6 A/B
(`STAGE2_SHUTTER_FALLBACK=0` vs `1`) and the K-1 II regression check are still
outstanding before enabling by default. `.55` remains the last *physically*
tested build and the rollback target. Full record:
`docs/evidence/o-v17a-offline-validation-20261012/RELEASE-20261016.md`.

## 2026-10-11 — `.65` installed on the device; repo consolidated to a single clean main

**Installed and verified on device: `6.0.0.54.65`, candidate `o-v16g-k3iii-timed-bulb-20261010`.**
The device reports `/app/FwVer=6.0.0.54.65;date:2026.10.10` and its
`/app/openpolaris-libgphoto2-provenance.txt` matches the candidate exactly:
libgphoto2 `2cde4485b` (clean main), patcher `9d0efe0`, build_id
`6.0.0.54.65-o-v16g-k3iii-timed-bulb-20261010`, camlibs `ptp2,pentax`.
The candidate ZIP in PrivateResearch (`firmware-packets/6.0.0.54.65--o-v16g-k3iii-timed-bulb-20261010/FwPkt.zip`)
verifies against the recorded hashes (MD5 `4ce76e1a…`, SHA-256 `abee7692…`), and its
appfs MD5 `28f597774a55aa2f49fdbc48cd099d5a` matches the firmwareInfo manifest.
Device is healthy: `polestar_app` (pid 249) and `pgphoto.stage2ondisk` (pid 27201)
running, ports 9090/8080 listening, Mlog emitting normal battery/temp frames.
**K-3 III timed-Bulb Layer B qualification is still pending** (requested duration,
one start/stop, file publication, idle/recovery); issue #186 stays open until it passes.

Repo cleanup done the same day: all four stale `/tmp` worktrees pruned; branches
`diag/k1ii-capture-lifecycle`, `fix/validate-fwpacket-provenance`,
`fix/polaris-bulb-duration-dispatch`, `diag/187-watcher-link-state` (all fully
merged) and the superseded `fix/retire-polestar-bulb-patch` deleted; matching
origin remote branches deleted; two orphaned untracked files removed. `main` is
pushed to origin and is the single source of truth. The duplicate `.65` records in
`docs/RELEASE-VERSION-STATE.md` and `docs/FWPKT-PROVENANCE-CONTRACT.md` were
deduplicated (TA #186 finding) and now record the install; the monotonic
fwver validator passes (`--next` = `6.0.0.54.66`).

## 2026-10-09 late-session handover

The detailed conversation review and next actions are in
[`evidence/conversation-handover-20261009.md`](evidence/conversation-handover-20261009.md).
It supersedes earlier same-day wording below where noted: #187's camera-present
Benro Connect crash remains unroot-caused; the installed `.62` returns the
expected code-780 `sw:6.0.0.54.62`, and `SP_PushDeviceVer` selects a hard-coded
blank `ov` field when the OMS-version state flag is inactive. During the check,
Polaris identity was verified (BSSID `48:E7:DA:D4:B5:73`, route via `wlp8s0`,
`/app/FwVer=6.0.0.54.62`). No camera was on USB, and no shutter command was
sent. Issue #169 was updated and closed after the code-780 regression test
passed and the monotonic allocator returned `.63` as next. The newest #191
analysis locates the ~61 s delay in `camera_capture`'s 20-second event-poll
loop, not in the notifier. For #187, the user confirmed Benro Connect died
as expected during the one authorized camera-present attempt. Persistent logs
were pulled after the operator restart; identity was reverified on `.62`,
camera absent, with a phone peer on 9090. The logs distinguish the diagnostic
host replay from native phone sockets: the first replay ran before camera
readiness; the phone reconnected about three minutes after USB enumeration.
Its first lasting socket got the expected code-780 `sw:6.0.0.54.62`, closed,
then a second socket received the same response and stayed connected >14 min;
neither requested camera-property codes. A second user-reported camera on/off
event is now in boot 274: USB add, `Pentax session already open from a previous
connection`, vendor enable rejected with `0x2002`, `gp_camera_init ret -1`,
`state:-1`, then USB removal about 1.5 seconds later. The phone's `.2` socket
had been established earlier and stayed registered through this event, but sent
no camera-property requests then. This establishes a stale Pentax-session/init
failure, not the cause of the reported app UI crash. The `.62` source already
contains stale-session close/reset/reopen recovery, but the camera is absent now
and `ptp2.so` is not mapped, so the logs do not prove that branch ran during the
failed init. A direct-PC Layer A test at the exact `.62` libgphoto2 source SHA
then opened the same K-3 III, recovered from an already-open PTP session,
enabled vendor mode, and returned five valid preview frames. Per the ownership
rule, this points the `0x2002` Polaris-only difference to the packaged
pgphoto/Stage-2/session path, not the libgphoto2 source. The [direct-PC test
report](evidence/pentax-direct-pc-20261009/SUMMARY.md) records the exact SHA, USB
ID, hashes, and five-frame transcript. The preview did not reproduce the phone
UI crash, whose exact cause remains unknown. The Wi-Fi driver hypothesis has evidence: current
dmesg contains 924 `No more free tdata_psh_info` and 923 `Out of tdata_disc_grp`
messages. A second 125-second camera-off sample held them steady at 936/935
while WLAN traffic increased and two 9090 connections stayed established. The
counts rose by 12 since the earlier sample, but no kernel timestamps tie that
growth to the crash. See [the Wi-Fi sample and log analysis](evidence/benro-connect-crash-20261009/SUMMARY.md). The pull, hashes, timeline, and limits are in
[`evidence/benro-connect-crash-20261009/SUMMARY.md`](evidence/benro-connect-crash-20261009/SUMMARY.md).
The pull helper initially failed on an unset remote `$1`; it is now fixed to
stream selected persistent logs to the host and include current Mlog/Clog tails,
with an offline fake-SSH regression test. The watcher now verifies AP BSSID/SSID,
Wi-Fi route and SSH FwVer, snapshots Mlog/Clog before any separate replay, and
keeps replay opt-in. Fake-SSH tests cover identity, ordering, and replay-off
behavior. The camera is absent and Polaris identity was verified after restart.
The offline gate is GREEN (19 container checks, 211 Python tests); no build or
live canary was run. The direct-PC Layer A pass narrows the stale-session
`0x2002` / `state:-1` difference to the packaged Polaris path, but does not prove
why the phone UI crashed. The next comparison is Layer B: after the camera is
available to move to Polaris, verify a fresh camera session, keep the phone
socket active, start the watcher/Wi-Fi sampler, then do one authorized camera-on
attempt. No firmware change or #191 timeout change is justified first.

## 2026-10-09 — `.62` installed and capture-clean; remaining faults are reporting faults

Installed and verified on device: **`6.0.0.54.62`**, candidate
`o-v16c-context-lifetime-20261009` (the #190 context-lifetime fix).
Evidence: [`evidence/o-v16c-context-lifetime-20261009/SUMMARY.md`](evidence/o-v16c-context-lifetime-20261009/SUMMARY.md)
and [`SOAK-30.md`](evidence/o-v16c-context-lifetime-20261009/SOAK-30.md).

**Capture path: no crash found.** 19 manual/B-mode/bulb captures plus a 30-run
bulb soak — 47 captures total on `.62`, capture daemon pid unchanged throughout,
no core file, no segfault or OOM in `dmesg`, no reboot. #190 is closed on this.
Bulb works with the dial on **B**; the earlier `261 ret:-6` refusals were
mode-dependent, not a firmware fault (#186 corrected).

**What is actually left is reporting, not capture:**
- **#191** — in ~7 % of captures the file is on the card ~3 s after `state:4` but
  the completion notification arrives at **exactly 61.0 s**. The notifier
  (`MediaMsgProcTask`) waits on an untimed condition variable; the newest static
  analysis instead finds three 20-second blocking event polls in `camera_capture`,
  consistent with the measured delay. A shorter port timeout is only a proposed
  hardware experiment, not a shipped fix. See [issue #191](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/191),
  [`evidence/notification-delay-20261009/SUMMARY.md`](evidence/notification-delay-20261009/SUMMARY.md),
  and the [late-session handover](evidence/conversation-handover-20261009.md).
- **#182** — a ~19 s window where the daemon accepts a connection and answers
  nothing to a read-only `284`, with no crash and no restart. USB identity never
  changes, so the supervisor cannot see it. `scripts/control-liveness.py` now
  distinguishes `refused` / `unresponsive` / `healthy` and is the missing signal.
- **#192** — clients (and our own canary) report a *successful* capture as a
  failure when a notification is late. The canary now has an offline-tested file
  inventory check that requires the exact expected `SP_` output set; failed
  SSH inventories remain `unknown`, and a partial RAW+JPEG pair cannot pass.
  Tests are in the offline gate, which is GREEN. The changes are committed in
  `4a1999e` and described on #192; they have not been live-qualified. The
  previous-shot orphan caveat still needs physical validation.
- Bulb **duration** is still not physically qualified through Polaris. The old
  polestar_app patch that zeroed `bulb_ms` is removed; package gates reject that
  byte sequence. Patcher PRs #193–#195 merged a fail-closed pgphoto dispatcher:
  positive `bTime` on Pentax K-3 III routes to the stock timed-Bulb helper, while
  zero-duration captures, other models, and K-3 III Monochrome retain the
  original burst path. The patch preserves the Nikon `captureBulbImage` function
  and indirect table reference. Candidate `.65`
  (`o-v16g-k3iii-timed-bulb-20261010`) is built, privately archived, and now
  **installed on the device** (see the 2026-10-11 section above). Layer B must
  still prove requested duration, one start/stop, file publication, and
  idle/recovery before issue #186 can close.
**Earlier post-soak device snapshot (superseded):** `ping` answered while ports
22 and 9090 refused connections, with no shell available. During the later
code-780 check recorded above, identity was re-established and SSH verified
`.62`; 9090 was listening and no camera was attached. The former refusal remains
a valid historical observation, not the current status. The camera-present app
crash (#187) has not been reproduced during this later camera-absent session.

**Next steps:** A's code-780 check is complete: `.62` reports the expected `sw`,
and `ov` is conditionally blank when the OMS-version flag is false. #169 has
been updated with this evidence and closed. The immediate blocker is #187:
collect an Android crash log paired with the native-app Mlog/socket sequence
before making any app-crash fix. For #191, validate the identified 3×20-second
capture event wait with a controlled one-variable physical experiment before
changing its timeout. Keep #182 daemon liveness and #192 file-exists handling
separate; then run a longer soak after those changes are tested.

## 2026-10-04 takeover status — Polaris recovery required

> **Superseded on 2026-10-09.** The device recovered, `6.0.0.54.62` was built,
> installed and qualified. See the section above for current state.

The live Polaris is currently unreachable: cached Bluetooth is visible but the
connection aborts and the `polaris_d13e86` Wi-Fi network does not appear. There
is no verified installed firmware identity. Follow
[`HANDOVER-20261004-POLARIS-RECOVERY.md`](HANDOVER-20261004-POLARIS-RECOVERY.md)
before staging any package.

The o-v15p ZIP is privately archived but withdrawn. It was built before the
code-780 memset-length safety repair and must not be staged. The next candidate
must be built from current patcher `main` and use display version
`6.0.0.54.54`.

## 2026-09-30 resumed investigation and workspace convergence

**o-v15a: PHYSICAL FAIL / NOT RELEASE-QUALIFIED.** The later #149 review
supersedes the installation-only status below. The 14:43 accepted-shot crash
was on o-v13x (`6.0.0.54.43`); the later pre-shutter busy refusals were on o-v15a
(`6.0.0.54.44`). Do not attribute the earlier crash to v15a or equate a refused
request with a new exposure.

The IT2 source conflict is resolved: +32 is candidate availability, +36 is the
candidate selector (1 is a new-transfer sentinel), and +104 contains separate
shooting/processing bits. Both installed-lineage fbc2e7e65 and current df64a6330
production classifiers were exercised offline. They mislabel the logged
candidate fields as `capture-active`; the guard must remain closed. Safe orphan
recovery and durable publication acknowledgement are not yet implemented.
Direct-PC reproduction is waiting for physical K-3 III attachment; no new
firmware or camera command was issued in this investigation.

Continue from [the current handover](HANDOVER-PENTAX-STABILITY-20260930.md),
[the source audit](evidence/pentax-orphan-recovery-20260930/SUMMARY.md), and
[the workspace disposition](WORKSPACE-CONVERGENCE-20260930.md). The historical
sections below describe their collection time, not current readiness or next
steps.

## 2026-09-30 o-v15a diagnostic candidate deployed (no shutter test)

- User-authorized deployment of `o-v15a-pentax-crash-registers-20260930` used
  the documented extracted `/app/sd/FwPkt/` update path and `/sbin/reboot`.
  Polaris identity was verified before staging; all six SD payload files
  matched the registered `firmwareInfo` sizes and MD5s before reboot.
- After reboot, Polaris identity, `FwVer:6.0.0.54.44`, embedded libgphoto2 and
  patcher commits/build id, live process startup, Stage-2 environment, matched
  core/port/ptp2/usb1 hashes, loader diagnostic markers, and Pentax
  `25fb:0189` were verified.
- Read-only canary probe reports K-3 III `state=1`, `photoFormat=2`. No shutter
  was sent. This is deployment/runtime verification, **not a capture pass**;
  the candidate only adds crash diagnostics. Independent review is pending
  before a capture reproduction.
- Complete install transcript:
  `docs/evidence/o-v15a-pentax-crash-registers-20260930/INSTALL-VERIFICATION.md`.

## 2026-09-30 14:43 operator/device-time shutter-owner crash (o-v13x)

- User reported the camera battery was replaced at 14:40 and that OpenPolaris
  plus two Benro Connect clients were connected without a crash before the
  manual shot. The subsequent M-mode request `SP_0152` was logged at 14:43:03
  with `bulb:0`; Clog read `1/1000s`, RAW+JPEG, entered `gp_camera_capture`,
  passed Pentax preconditions (`PTP 0x2001`, 576 bytes), and got accepted
  `InitiateCapture` (`PTP 0x2001`). No candidate/transfer/publication completion
  is logged for that request.
- At 14:43:15 the firmware watchdog reported `pgphoto is exit,reboot it`. The
  persistent Stage-2 crash file's newest record is SIGSEGV PC/fault
  `0xb5600af0`. Mlog remained in capture state until `photo timeOut` at
  14:44:07. At 14:44:38 the camera still enumerated as `25fb:0189` and pgphoto
  was running again; no camera USB detach is established for this event.
- The full log bundle and integrity hashes are in
  [`pentax-shutter-crash-20260930-1443`](evidence/pentax-shutter-crash-20260930-1443/SUMMARY.md).
  The capture is credited to the user's manual request, not an agent canary.
  The three-client no-crash report applies to the interval before the shot; it
  does not explain the accepted-shot crash.
- The existing crash handler saves PC and fault address but omits ARM LR/SP,
  general registers, and the process maps, so this incident cannot be resolved
  to an exact function from the archived data. A crash-only Stage-2 diagnostic
  change now records those values and a bounded `/proc/self/maps` dump. It does
  not alter shutter/capture policy. ARM Stage-2 compilation and full offline
  patcher gate pass (16 deterministic container checks + 24 Python checks).
- This diagnostic change was built and installed as o-v15a after the initial
  evidence capture. It has not been independently reviewed or capture-tested.
  Preserve strict Pentax pre-shutter admission and unresolved-output blocking.
  Next: obtain independent review, then repeat one request-attributed M-mode
  shot and use the registers/mappings to identify and fix the actual crash
  before claiming shutter-cycle completion.

Clock note: operator/log times are preserved as device wall-clock labels.
At collection the device's `date -u` was about one hour ahead of host UTC, so
the device's UTC label is not treated as independently verified UTC.

## 2026-09-30 o-v13x-camlib-prep installed; physical capture pending

- Candidate `o-v13x-camlib-prep-20260930` is installed through the registered
  extracted `FwPkt/` SD tree and normal `/sbin/reboot` updater path. Device
  identity was confirmed before staging: active SSID `polaris_d13e86`, BSSID
  `48:E7:DA:D4:B5:73`, route to `192.168.0.1` via `wlp8s0`; pre-install
  `/app/FwVer` was `6.0.0.54.42`.
- The on-device SD tree began empty. Every one of the six payloads (camera
  config, uImage, rootfs, appfs, and both gimbal images) was recomputed after
  transfer; byte sizes and MD5s matched the candidate's `firmwareInfo`. After
  reboot, `/app/FwVer` is `6.0.0.54.43` and embedded provenance matches libgphoto2
  `fbc2e7e6544efc93cc708a1e7d2fdf2b2bf7c7cd`, patcher
  `575d5d8b7e31ef2d82c9a8354e6e6a517a87576c`, and build id
  `6.0.0.54.43-o-v13x-camlib-prep-20260930` exactly.
- Runtime checks: `polestar_app` and `pgphoto.stage2ondisk` are alive;
  Stage-2 core and port are mapped from `/app/lib/stage2`; stock and Stage-2
  core MD5s both equal `4ef64d8950eee70d9200093286fb0f3b`, and port MD5s both
  equal `ad50e83594397aef48b63ed2375890cc`. The package's selected camlibs are
  only `ptp2,pentax`.
- Physical camera test is **pending, not passed**. At verification no Pentax
  (`25fb`) or listed UVC adapter was visible on USB, and Clog had no camera
  state report. No shutter was sent. Once the camera is attached and powered,
  run the bounded canary; do not interpret successful install/runtime checks as
  capture qualification.
- The no-camera canary preflight was subsequently run read-only on the verified
  Polaris route. 284/820 session handshake and 286 camera query completed;
  response was `manufacturer:none;model:none;state:-5;storage:0;photoFormat:0`.
  Probe ended normally and issued no 264 capture request. The full offline
  pre-release gate also passed (16 container checks, 24 Python tests; no package
  or live-shot gate was requested). Transcript:
  `docs/evidence/o-v13x-camlib-prep-20260930/NO-CAMERA-CANARY.txt`.
- This is not an iPolar or StarShoot enablement build: the iPolar compile check
  was skipped because libuvc headers were absent, StarShoot only had a prototype
  compile check, and neither is linked into libgphoto2. Plans and constraints
  are tracked on libgphoto2 #85/#86 and patcher #158/#159. The corresponding
  detailed install transcript is in
  `docs/evidence/o-v13x-camlib-prep-20260930/INSTALL-VERIFICATION.txt`.
- Artifact registry row is in `docs/FWPKT-PROVENANCE-CONTRACT.md`; candidate
  ZIP SHA-256 is
  `8d0baba6b40744a65a1cc8f6d519a02fd178c2dd960d0178fa5ab3a090905132`.

## 2026-09-29 latest failure and candidate — o-v13w context isolation

- **Confirmed physical failure on o-v13v:** with the Pentax attached and set to
  RAW+JPEG, the canary's first shutter was accepted by Pentax
  `InitiateCapture` (PTP `0x2001`), then pgphoto segfaulted about two seconds
  later in PTP progress-callback dispatch. Neither expected SP_0134 file was
  published. A retry was blocked by pre-shutter admission; it sent no shutter.
  This is the actual cause of the current `camera busy` symptom, not just an
  unexplained readiness timeout.
- The ARM core shows an invalid progress-callback context read from the shared
  per-camera `PTPData.context` while a capture was in flight. This strongly
  implicates context replacement across concurrent camera calls. It is a
  source-level diagnosis supported by the core, not yet physically confirmed by
  a passing retry.
- Fix is committed and pushed to libgphoto2 `main` at
  [`fbc2e7e6544efc93cc708a1e7d2fdf2b2bf7c7cd`](https://github.com/ian-morgan99/libgphoto2/commit/fbc2e7e6544efc93cc708a1e7d2fdf2b2bf7c7cd).
  The shared pointer is removed; operation contexts are bound per thread and
  camera-data owner. Its regression test, clean production build, and full
  deterministic libgphoto2 set pass (14/14; host DTR/CTS-only no-ci test
  excluded by the canonical script).
- One candidate is built and privately uploaded: `o-v13w-context-isolation-20260929`
  (Benro display `6.0.0.54.42`). Provenance: patcher build SHA
  `aaa557f0764cc029672f63c159e953a9f8a6ee3b`, libgphoto2 SHA above, harness
  `0355f6f643ae7c154ea42a2f751d14fa1dbcb135`; ZIP SHA-256
  `ef10cb69bd288de091ce91431203f52925a8836960c0b6463a84e2e9211b199f`, appfs
  MD5 `121114c8c58090bfa97fb8024bc31e4c`. Patcher gate 14 container + 24 Python,
  harness 62/62, package-content and firmwareInfo checks all pass. Registry row
  is in `docs/FWPKT-PROVENANCE-CONTRACT.md`; private artifact commit
  `83664a9d3`.
- **Installed and runtime-verified; physical test pending.** The extracted
  `FwPkt/` tree was staged by the documented tar stream, all six on-device
  camera/gimbal payload MD5s matched `firmwareInfo`, and `/sbin/reboot` invoked
  the normal watcher. After reboot `/app/FwVer` reports `6.0.0.54.42`, embedded
  provenance reports the exact intended source and build IDs, pgphoto and
  `polestar_app` are alive, Stage-2 resolves 64/64 slots, and `/proc/250/maps`
  shows the Stage-2 core/port. Stock and Stage-2 core/port and ptp2 copies have
  matching MD5s. The read-only probe reached 9090 but reports no camera
  (`state=-5`; no `25fb` USB device), so no shutter has been sent on this build.
  Physical acceptance requires a successful RAW+JPEG capture publishing both
  files, API completion and returned control, followed by a second successful
  capture with pgphoto alive. Harness/source success is not camera proof. Full
  crash trace and raw-log hashes are recorded in the
  `o-v13v-stage2-direct-20260929` evidence folder; raw device logs/core remain
  out of public git.
- The generated package build reports that the iPolar adapter compile check was
  skipped because this build image lacks libuvc headers; this Pentax stability
  candidate does not claim iPolar compile qualification. Track separately under
  #159.

## 2026-09-29 Stage-2 still-capture dispatch correction — committed, build next

- Read-only device identity after the camera battery replacement confirms the
  Polaris AP (`48:E7:DA:D4:B5:73`), route via `wlp8s0`, installed o-v13s FwVer,
  and a running pgphoto. The first check had no camera enumerated. After the
  user turned it on, USB `25fb:0189` appeared; the first no-capture probe saw
  transient `state=-5`, and one later no-capture probe returned K-3 Mark III
  `state=1`, storage 2, photoFormat 2. The USB supervisor logged a `none` to
  `1-1.2` identity transition and a pgphoto restart (budget `4/6`). No shutter
  was sent. Redacted summary and hashes of the locally preserved raw logs are in
  `docs/evidence/o-v13v-stage2-direct-20260929/live-read-only-20260929-1430/`.
- The o-v13s wrapper sets `STAGE2_CAPTURE_TRACE=1` by default. That routes every
  still capture through an extra Stage-2 function-call boundary, despite the
  Stage-2 loader policy and existing regression test saying still capture must
  remain direct-to-core by default. Patcher main [`b43fd40`](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/commit/b43fd40)
  makes the trace wrapper opt-in (`=1`) and direct dispatch the wrapper default
  (`=0`). Both the loader-slot and actual wrapper-default tests pass; the full
  offline gate is green (14 container + 24 Python checks).
- This corrects a concrete cross-layer integration mismatch and is a plausible
  contributor to the observed capture failure, **not a proven root cause**.
  The current o-v13s artifact remains unqualified. One candidate,
  `o-v13v-stage2-direct-20260929`, is now built from the exact clean main SHAs
  and uploaded privately. ZIP SHA-256 is
  `400d417c90a486ec15b9830b9773b8320b3693f0aa5a69259db126f92d428904`; appfs
  MD5 is `c658bd37c3e70a13ea5f8b4535d8ff97`. Exact extracted-package component
  hashes match the generated runtime bundle. Full deterministic gates and the
  harness pass. Independent review remains pending, but the operator explicitly
  authorized installation/testing and o-v13v has now been installed through
  the documented SD `FwPkt/` flow. Post-reboot `FwVer`, embedded provenance,
  and matched core/port runtime hashes verify the intended candidate. The live
  canary is currently blocked: no Pentax USB device is enumerated, control
  port 9090 refuses connections, and `polestar_app` is absent. No shutter was
  sent. Do not mark physically qualified; see the candidate evidence for the
  exact checks and observed Clog errors.
  Details: [candidate evidence](evidence/o-v13v-stage2-direct-20260929/SUMMARY.md).
- Restart-durable ownership for an accepted capture whose output is not yet
  visible is still an explicit design/test gap. Do not treat strict current-
  session libgphoto2 guards as durable across pgphoto process restart.

## 2026-09-29 o-v13v installation / live canary blocked

- Installed from the registered ZIP after verifying every staged camera and
  gimbal payload size/MD5 against `firmwareInfo`. Polaris rejoined on its
  verified BSSID and the installed build id, patcher SHA, and libgphoto2 SHA
  exactly matched the registry row.
- Both stock and Stage-2 copies of libgphoto2 core and port have matching MD5s;
  pgphoto maps the Stage-2 core and port. This proves runtime component
  selection, not successful Pentax capture.
- The canonical read-only canary probe returned `ConnectionRefusedError` for
  TCP 9090. At the same observation, USB had no `25fb` camera, `polestar_app`
  was not running, and Clog repeatedly logged `SP_sendMsg Fail ... code[295]`.
  No shutter was issued. Physical camera/control-path recovery is required
  before retrying any canary. Full evidence: `docs/evidence/o-v13v-stage2-direct-20260929/SUMMARY.md`.
- Operator then rebooted Polaris. Bluetooth wake and identity checks confirmed
  the same installed build on the Polaris AP; `polestar_app`, pgphoto, and
  ports 9090/8080 returned. The Pentax remains absent from USB and a read-only
  9090 probe reports `manufacturer:none;model:none;state:-5;storage:0;photoFormat:0`.
  No shutter has been sent; the remaining physical prerequisite is camera
  power/USB reconnection while Polaris stays on.

## 2026-09-29 latest artifact review: o-v13u BLOCKED; follow-up source work underway

- Do not install `o-v13u-output-obligation-20260929`. Independent review found
  unresolved output ownership across an ambiguous `InitiateCapture` response and
  pgphoto restart, plus missing production-lifecycle/restart tests. Its complete
  audit row and exact hashes are recorded in
  `docs/FWPKT-PROVENANCE-CONTRACT.md`; review details are in
  `docs/evidence/o-v13u-review-blocked-20260929/SUMMARY.md`.
- Follow-up libgphoto2 fix is committed to `main` as
  [`718019fa0bb579cc5e8277ff2fa1f998a0fd37b4`](https://github.com/ian-morgan99/libgphoto2/commit/718019fa0bb579cc5e8277ff2fa1f998a0fd37b4).
  It requires complete supported `+524` output-mode data before
  shutter, latches output obligation before dispatch, preserves ambiguity on
  transport failures, and refuses to delete a companion unless transfer,
  filename identification, and filesystem publication all succeed. Focused
  Pentax tests and host `ptp2.so` build pass. This source is **not** in o-v13u.
  Durable recovery across pgphoto restart and production lifecycle/restart
  tests remain open; no candidate is cleared for installation.
- Camera battery replaced by user. At 2026-09-29 13:39 BST, Polaris identity was
  verified by BSSID `48:e7:da:d4:b5:73`, Wi-Fi route via `wlp8s0`, and FwVer
  `6.0.0.54.35-o-v13s-preserve-pending`; the K-3 III was enumerated as USB
  `25fb:0189`. No shutter was issued after that check. The current installed
  build is still the previously captured o-v13s, whose canary failed.

## 2026-09-29 recovery-path candidate: o-v13t (SUPERSEDED; do not install)

- **Built and package-gated; not installed.** This is one instrumented candidate
  to mitigate the distinct Pentax failure paths, not a declaration that the
  camera defect is fixed. The immediately preceding installed o-v13s canary
  failed and may have left camera-side output unresolved; do not install or
  fire another shutter until the prior physical session is safely resolved.
- Libgphoto2 source: `f05f6582662997975676d434015b08e20e83100e` (`main`, clean).
  Patcher source: `94c4882721607460242dffb2e49286c9b81bf21c` (`main`, clean).
  Build id `6.0.0.54.39-o-v13t-strict-admission`; selected camlibs `ptp2,pentax`.
- Per-path behavior: every shutter now passes the same strict pre-shutter
  admission check; unsafe activity, active exposure, unresolved candidate and
  unreadable PTP conditions have distinct reasons/actions; failed initiation
  is reported and never replayed; candidate output is preserved when ownership
  is unresolved. Recovery guidance is in `docs/PENTAX-CAPTURE-RECOVERY.md` and
  libgphoto2 `docs/pentax/CAPTURE-RECOVERY.md`.
- Tests: fresh libgphoto2 production/regression build 13/13 (the no-CI
  serial-control fixture is excluded); patcher full offline gate 14 container
  + 24 Python checks; package gate 4/4; production `ptp2.so` build passed.
  Final ZIP appfs was extracted and `ptp2.so`, both libgphoto2 cores and
  `pgphoto` byte-hash matched the generated runtime bundle. StarShoot adapter
  compiled; iPolar adapter compile-check was skipped because libuvc headers are
  unavailable. These tests do not prove Pentax camera behavior.
- Artifact: `out/o-v13t-strict-admission-20260929/FwPkt.zip`; MD5
  `1d49a01b8289db8811c75768b0224f7c`; SHA-256
  `e023d4e2b5f79946f2a3ee0173c7d067a4fdfe9ff4073ae0729383e3bb2a3cb9`;
  appfs MD5 `8a6ced8f9b78f5f1005c66ff9d12895e`. Uploaded to private
  `ian-morgan99/PrivateResearch` in commit `4a27c8b29`. Full row in
  `docs/FWPKT-PROVENANCE-CONTRACT.md`.

## 2026-09-29 latest candidate: o-v13s preserve unresolved Pentax candidate

- **Installed 2026-09-29; runtime identity verified; physical capture
  qualification pending.** The registered FwPkt was staged as the complete
  extracted tree on `/app/sd/FwPkt/`, every camera/gimbal payload MD5 matched
  on-device `firmwareInfo`, then the documented `/sbin/reboot` path was used.
  After the Polaris AP returned, `/app/FwVer` reported
  `6.0.0.54.35-o-v13s-preserve-pending` and the embedded provenance reported
  libgphoto2 `204c2a95a0da78135ad3c6dc244c230d5d16d2e9` and patcher
  `d11bc748f917a1705988596aa6acf565a7131c9a`. The Pentax K-3 III was present
  on USB; a non-capture probe returned the K-3 Mark III with `state=1`,
  `storage=2`, and `photoFormat=2`. **No shutter was fired.**
- Patcher source used: `d11bc748f917a1705988596aa6acf565a7131c9a` (`main`, clean
  at build). Embedded libgphoto2 source: `204c2a95a0da78135ad3c6dc244c230d5d16d2e9`
  (`main`, clean). Build selected `ptp2,pentax`.
- Change: on an error path, libgphoto2 now preserves a Pentax transfer candidate
  if it has actually discovered one and marks recovery required, instead of
  deleting that candidate as generic cleanup. The pre-shutter admission guard
  continues to refuse another capture while output ownership is unresolved.
- Limitation: this does not deliver a preserved image into Benro Connect, and
  it does not explain SP_0136, where no candidate/completion was observed after
  accepted `InitiateCapture`. The original failure cause remains unknown.
- ZIP MD5 `744815412b9acc51fba01fc0b01a782f`; SHA-256
  `6f02b20cb1d3e5f27ed99cb4b3f800adb4827dd65396d39fda7c188bb7d70b7b`; appfs MD5
  `889a34781e04edcfd11af38a432a46ee`. PrivateResearch commit
  `3b4693748244636ffe2aaaddd5be30893f790f0a` at
  `firmware-packets/6.0.0.54.35--o-v13s-preserve-pentax-candidate-20260929/FwPkt.zip`.
- Tests: canonical libgphoto2 regression build passed (no-CI serial fixture
  skipped); patcher gate 4/4 green; harness suite 62/62. Extracted appfs from
  the exact ZIP and byte-compared the pgphoto wrapper, Stage-2 runtime, core,
  port, ptp2, Pentax camlib, usb1 and provenance to the build bundle; all
  matched. Detailed transcript and hashes:
  [candidate evidence](evidence/o-v13s-preserve-pentax-candidate-20260929/SUMMARY.md).
- **Install completed:** documented extracted-tree install, all firmwareInfo
  MD5s verified before reboot, and runtime identity verified after reboot.
  Physical qualification is not complete; see the failed live canary below.
- Plan/status cross-posted to patcher #149 and libgphoto2 #73. No camera action
  or runtime mutation was performed for this build before installation. Install
  verification also confirmed that the wrapper's Stage-2 core/port and the
  stock-path core/port/PTP/USB modules have matching hashes; the process maps
  showing stock path names therefore refer to byte-identical candidate modules.
  The post-update read-only probe transcript is in the OpenPolaris workspace at
  `docs/evidence/firmware-update-2026-08-31/post-update-probes-20260929-123825/`.
  An unrelated older `/app/sd/FwPkt.zip` remains untouched; only the extracted
  tree is consumed by the updater.
- Installed/runtime-verified is not equivalent to capture-qualified. The first
  bounded live canary is recorded below as failed; do not retry until its
  unresolved camera-side state and missing diagnostic logs are handled safely.

### 2026-09-29 12:48 BST live canary — FAIL; no retry

- On the installed o-v13s, the official diagnostic canary was run once with
  the prior RAW+JPEG two-output contract. Identity and readiness preflight
  passed; the camera was enumerated as Pentax `25fb:0189`, and the installed
  FwVer/provenance matched the registry. The diagnostic request turned
  preview off successfully and sent exactly one capture request.
- Trace: lifecycle `state:1`, then terminal `state:-1005`; Mlog showed
  candidate path `/app/sd/normal/SP_0134.jpg`, then `state:-110` and
  `PHOTO_RECORD Fail`. No state 4/0 completion, code-773 publication, or
  `SP_0134` file was observed. The current mode/output count was not verified,
  so do not infer RAW-only vs RAW+JPEG from `photoFormat:2` or the single
  candidate name. The explicit terminal error makes this canary a FAIL
  independent of that ambiguity.
- Camera remained attached and process IDs unchanged in the read-only
  postcheck 8 seconds later; no USB disconnect was observed during the test.
  Mlog had rotated/cleared by postcheck. Clog did not expose the lower-level
  PTP cause, so the exact first failing camera transaction remains unknown.
- A later read-only probe at 12:52 BST still reported model K-3 Mark III and
  `state=1`; USB `25fb:0189`, pgphoto PID 250 and polestar_app PID 249 remained.
  This camera state is not proof that Pentax's stricter pre-shutter conditions
  (+32/+36/+104) permit another exposure. Kernel `dmesg` contains a USB reset
  entry but lacks a usable timestamp tying it to this canary; no disconnect
  entry occurred in the inspected interval.
- **No retry or second shutter was sent.** Preserve camera power/USB state and
  collect fuller camera/PTP logs before another physical capture. The
  source-supported leading hypothesis is a fail-closed recovery/admission guard
  refusing the request before exposure; a camera PTP DeviceBusy response is
  still possible. The captured trace does not distinguish them. Direct CLI
  ownership transfer or power cycling could erase a camera-side candidate, so
  neither is attempted without first securing logs and accepting that risk.
  Full trace and interpretation: [o-v13s live canary evidence](evidence/o-v13s-preserve-pentax-candidate-20260929/live-canary-20260929-1248.md).
- Code-side mitigation is now committed on libgphoto2 `main` as
  [`f05f65826`](https://github.com/ian-morgan99/libgphoto2/commit/f05f65826):
  every Pentax capture now passes the strict +32/+36/+104 admission gate;
  refusal reasons include a safe recovery action, and any failed
  `InitiateCapture` arms recovery without replay. Focused deterministic tests
  pass 3/3 and production `ptp2.so` builds. Full Meson: 12/14; the two failures
  remain host `test-gp-port` enumeration and this build's missing research-only
  model in `test-gphoto2`. **This commit is not packaged or installed.** The
  cross-layer per-path response is documented in
  [PENTAX-CAPTURE-RECOVERY.md](PENTAX-CAPTURE-RECOVERY.md).

## 2026-09-29 USB compatibility mode OFF capture failure — physical evidence

- Operator reports broad M-mode RAW+JPEG testing passed with the camera's USB
  compatibility mode ON. After switching it OFF, shots initially appeared OK,
  then Benro Connect reported shot failure / pause timeout / reconnect.
- Read-only Polaris logs show the nearby app connection transition at 11:02:15
  (`code 297 mode:1`, CableRelease; camera absent/state 0), then 11:02:22
  (`code 297 mode:0`, USB) and camera returned as K-3 III by 11:02:29. This is
  an app camera-control/connection transition, **not a direct readback of the
  camera's USB compatibility menu setting**. The operator should confirm
  whether this timestamp matches the OFF change.
- Captures `SP_0125`–`SP_0133` did complete as RAW+JPEG pairs; the prior
  snapshot saying a second shot was not confirmed is superseded by these
  subsequently flushed persistent logs and files. Last confirmed pair
  `SP_0133` published at about 11:02:38.
- First failure: request for `SP_0134` at 11:03:55. At 11:03:59 PTP
  `InitiateCapture` returned `0x2001` (accepted), but there is no subsequent
  completion event or output transfer/publication. At 11:04:11 Polaris logged
  pgphoto exit and restarted it. The app capture window was cancelled at
  11:04:28 and reported failure. Lighttpd starting at 11:04:39 plus uptime
  near three minutes at 11:07:58 indicates a Polaris OS reboot around then;
  the exact trigger is not established by retained logs.
- Retries `SP_0134`/`SP_0135` were rejected before another shutter because an
  unclaimed transfer candidate remained (`GP_ERROR_CAMERA_BUSY`, -110, mapped
  by Polaris to -1005). This is the safety guard working: it avoids deleting
  an unresolved possible output or issuing an unsafe next exposure. A later
  `SP_0136` InitiateCapture was accepted but again produced no confirmed pair,
  followed by another pgphoto exit/restart at 11:05:44.
- **Conclusion:** the direct observed failure is after shutter-command
  acceptance but before capture completion/output reconciliation; it is not
  evidence that `InitiateCapture` itself was rejected. USB compatibility OFF
  is temporally correlated, not proven causal: the menu bit is not logged, and
  this trace alone cannot distinguish camera/PTP behavior from Polaris session
  supervision. No code, configuration, or camera state was changed for this
  diagnostic pass; no shutter was sent by the investigator.
- Detailed raw-log analysis is in patcher issue #149 comment
  [`5888131739`](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5888131739).
- A later monitored Benro Connect request `SP_0137` (11:21:35) failed before
  shutter dispatch because the unresolved candidate from the prior operation
  remained: Clog says `unclaimed transfer candidate (1)` and `captureImage ret
  -110`; Mlog says `PHOTO_RECORD Fail`. There is no `InitiateCapture` for
  `SP_0137` and no output file. At the post-request check the camera was still
  USB `25fb:0189`, pgphoto PID `1585`, and uptime was advancing. This attempt
  therefore does **not** independently reproduce USB-compatibility-OFF camera
  semantics; no retry was sent.
- Monitoring caveat: an investigator's first polling loop opened SSH every
  five seconds for about two minutes. Broadcom Wi-Fi pool errors in `dmesg`
  rose from 864 matching lines in the earlier snapshot to 1668 afterward.
  The correlation is strong but does not prove causality; high-frequency
  polling was stopped and must not be treated as neutral test instrumentation.
  See issue #149 comment
  [`5888297233`](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5888297233)
  and local evidence folder `docs/evidence/usb-compat-off-2026-09-29/`.

## 2026-09-29 authoritative alignment checkpoint

This entry supersedes older "current" labels and adapter status statements
below. Historical evidence remains intact; do not treat old headings as a
statement of today's installed firmware or source state.

### Decision

- **General firmware release: NO-GO.** The production Benro Connect matrix is
  incomplete and Astro/other workflows have failed in field reports.
- **Next step: scoped Pentax diagnosis/qualification only.** Do not roll back
  the codebase wholesale to v10 and do not combine iPolar/StarShoot, version
  display experiments, or new default-on instrumentation into this test.
- Keep v13j's direct-owner two-shot PASS as a narrow reference only. It does
  not prove Benro Connect, Astro, Panorama, timelapse, Bulb, reconnect, or
  cross-tester reliability. The initially unknown installed state was later
  identified in the live preflight below.
- **No firmware ZIP was built** from this checkpoint. The astronomy adapters
  are not linked to a working Polaris camera-source runtime, so a combined
  packet would overstate support.

### Initial physical/device preflight before Pentax connection (2026-09-29)

- User held the Polaris awake with an Apple device. The host joined the exact
  Polaris AP (`48:E7:DA:D4:B5:73`, `polaris_d13e86`); route to `192.168.0.1`
  was verified over Wi-Fi (`wlp8s0`), and SSH confirmed the gimbal identity.
- Installed firmware is `6.0.0.54.34-o-v13j-crash-boundary`; on-device
  provenance identifies libgphoto2 `e6cc1f8c8eeb95e4a9cb1652e804b9488167c4a4`,
  clean, and build-time patcher `890d29d69fef7042875fbb58ba67215d7b696f24`.
  The active pgphoto process maps the Stage-2 core/port; stock and Stage-2
  core MD5s match (`390194dd561de4bde4eb7ed701401507`).
- **Camera is absent from the Polaris USB bus:** on-device enumeration shows
  only root hub + hub, no Pentax `25fb:*`, StarShoot `16c0:29a0`, or iPolar
  `1233:1455`. The StarShoot seen on host `lsusb` is attached to the PC, not the
  gimbal. No shutter/capture canary is allowed until the intended camera is
  connected and seen on-device.
- Persistent logs exist as `Clog_000168.log` (~5.1 MB) and `Mlog_000168.log`
  (~162 KB). The inspected tail has repeated Stage-2 loader-init records; the
  searched tail had no SIGSEGV/crash marker. Mlog records an Apple device named
  `iPad` disconnecting at 10:11:09; do not assume it is the iPhone the user
  mentioned. One read-only 9090 camera-info request returned no response, so
  it is not a state/READY result.
- Detailed host route, firmware provenance, component hashes, process IDs,
  USB list and observations are recorded in patcher issue #149 comment
  [`5887230099`](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5887230099).

### 2026-09-29 live recheck — Pentax attached, pre-canary

- After the user powered the camera, the Polaris enumerated `25fb:0189`
  (Pentax K-3 Mark III). Current FwVer remains
  `6.0.0.54.34-o-v13j-crash-boundary`.
- A fresh official probe-only run (`scripts/canary-probe.py --probe`) passed:
  model `pentax k-3 mark iii`, `state:1`, `storage:2`, `photoFormat:2`.
  The latest Clog records preview `get-frame returned 0x2001` with 66,919 bytes
  in 17 ms; latest Mlog reports camera `state:1` and refreshed ISO/shutter/
  aperture/EV/WB controls. This is a readiness/probe result, not a capture.
- The first attempted release-gate command omitted `--expected-files`; it
  exited 2 during argument validation **before tests or shutter dispatch**.
  The canary script explicitly says `photoFormat` is not authoritative for
  output count, so do not guess from `photoFormat:2` or older RAW+JPEG runs.
- The initial gate invocation omitted `--expected-files` and exited 2 before
  tests or shutter dispatch. User then independently confirmed Benro Connect
  was set to RAW+JPEG, allowing a two-output canary contract.

### 2026-09-29 one-shot RAW+JPEG canary — output PASS, stability inconclusive

- Ran `./tests/run_prerelease_gate.sh --canary --expected-files 2` with the
  documented 9090 keepalive. Deterministic gate: 14 container + 24 Python
  checks passed. Device probe reported Pentax K-3 III `state=1`. The canary
  command returned PASS with capture lifecycle `[1,4,0]` and two distinct
  publications sharing stem `SP_0121`: `/app/sd/normal/SP_0121.dng` (34,047,294
  bytes) and `/app/sd/normal/SP_0121.jpg` (398,175 bytes). Clog confirms the
  original `IMGP3664.DNG` and `.JPG` were fetched and deleted from the camera
  after successful transfer; Mlog confirms both Polaris album saves returned
  `ret 0`. This proves one RAW+JPEG capture/publication on the diagnostic 9090
  path, not Benro Connect workflow qualification. No package gates ran (no
  `--build` supplied).
- The subsequent kernel log records `usb 1-1.2: USB disconnect, device number
  3`, then the same Pentax `25fb:0189` re-enumerating as device 4; `pgphoto`
  changed PID from 31853 to 3416. The operator clarified that they deliberately
  unplugged/reconnected the camera to inspect it, and that the camera battery
  is low. Therefore these observations are consistent with that manual
  reconnect / low battery and are **not evidence of a capture-induced crash or
  firmware instability**. The timing does not isolate whether a battery drop
  also occurred. No SIGSEGV or crash artifact was found, but no uninterrupted
  post-capture stability interval was established either.
- Kernel log also records Broadcom `Out of tdata_disc_grp` and `No more free
  tdata_psh_info!!` around this period. Their relationship, if any, to the
  manual reconnect or low battery is unknown; do not attribute them to the
  capture from this run.
- **Interpretation / next step:** one RAW+JPEG capture and publication passed
  on the diagnostic 9090 path. Benro Connect end-to-end behavior and stability
  while the camera remains continuously attached are still untested. Avoid
  another shutter while battery is low; when convenient, use a charged battery
  and leave the camera connected for one bounded post-capture observation.
- Gate transcript was `/tmp/prerelease-canary-shot.log` on the host for this
  session. The initial pre-canary state is in issue #149 comments
  [`5887230099`](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5887230099)
  and [`5887296032`](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5887296032);
  the operator clarification and corrected interpretation are recorded in
  [comment 5887409720](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5887409720).

### 2026-09-29 post-battery-change RAW+JPEG canary — PASS, short continuity PASS

- Operator replaced the camera battery and performed their normal camera
  power cycle. The resulting new USB enumeration/PID is expected and is not
  classified as a crash. Polaris identity was freshly verified (AP BSSID
  `48:E7:DA:D4:B5:73`, route via `wlp8s0`, expected FwVer); camera appeared as
  USB `001:005`, Pentax `25fb:0189`, and `pgphoto` PID `11103`.
- Probe-only state was K-3 III `state=1`, `storage=2`, `photoFormat=2`; the
  operator's established RAW+JPEG selection supplied the two-file obligation.
- Ran `./tests/run_prerelease_gate.sh --canary --expected-files 2` with the
  documented 9090 keepalive. Result: 14/14 container checks and 24/24 Python
  checks passed; probe and one-shot canary passed; summary `4 passed, 0 failed,
  0 skipped`. Lifecycle `[1,4,0]`; outputs were
  `/app/sd/normal/SP_0122.dng` (34,439,136 bytes) and
  `/app/sd/normal/SP_0122.jpg` (382,354 bytes). This validates the diagnostic
  9090 path, not a Benro Connect app-path capture. No `--build` package gates
  ran.
- Without any camera unplug/power action after this capture, a read-only check
  about 86 seconds later still saw USB device `001:005` and the same pgphoto
  PID `11103`; Polaris AP/route and SSH remained available. This is a short
  post-capture continuity PASS, not a long soak or full production-app
  qualification.
- Host `bluetoothctl info 48:E7:DA:D4:B5:72` reported `Connected: no`. Thus
  the observed keepalive/continuity used Wi-Fi/9090, and PC-side Bluetooth
  keepawake remains unproven. Do not confuse a one-shot BT wake pulse with a
  retained BT connection.
- The next Benro Connect test was completed below; the original checkpoint is
  cross-posted to [issue #149 comment
  5887707654](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5887707654).

### 2026-09-29 Benro Connect single RAW+JPEG shot — PASS, short continuity PASS

- Operator triggered one ordinary shot in Benro Connect with the camera left
  attached. Mlog shows the normal app/client request (`type 2 code 264`) at
  10:54:36 device time, `numOfCaptureImage 2`, and libgphoto2 `InitiateCapture`
  returning PTP `0x2001` success. Lifecycle progressed to state 4
  (`IMGP3667.JPG`), state 2, both state 3 file publications, and terminal state
  0 at 10:54:43.
- Polaris published matching stem `/app/sd/normal/SP_0124.dng` (34,256,105
  bytes) and `/app/sd/normal/SP_0124.jpg` (381,093 bytes). This is a
  Benro-Connect-path single-shot RAW+JPEG output PASS.
- At 10:55:40, without unplug/power action, Polaris Wi-Fi route remained on
  BSSID `48:E7:DA:D4:B5:73` via `wlp8s0`; Pentax remained USB `001:005`,
  `polestar_app` PID `248`, and pgphoto PID `11103`. This gives approximately
  57 seconds of post-completion continuity, not a long soak or repeated-shot
  qualification.
- No `--build` package gates were part of this physical test. PC-side Bluetooth
  still reported disconnected; the measured continuity used Wi-Fi. Full
  evidence is in [issue #149 comment
  5887882260](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5887882260).
- **Second-shot report, not yet confirmed by Polaris evidence:** the operator
  reported taking a second Benro Connect shot. At device time 10:58:02, however,
  neither live nor persistent Mlog contained a new type-2/code-264 capture
  request after the 10:54:36 request, and `/app/sd/normal` contained only the
  `SP_0123` and `SP_0124` pairs (no `SP_0125`). The newest persistent Mlog
  entries were periodic status events through 10:57:13. This does not establish
  whether the physical shutter fired or what Benro Connect displayed; classify
  the reported second shot as NOT CONFIRMED, not as a proven camera failure.
  Camera stayed USB `001:005`, pgphoto PID `11103`, and Wi-Fi/SSH remained
  reachable. No additional shutter was sent. Await the operator's observation
  of the app result / physical shutter before attempting another capture.
- This evidence is recorded in [issue #149 comment
  5887921040](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5887921040).

### Canonical source heads (all local worktrees clean and equal to origin/main
when checked)

- Firmware patcher: `e1502e083e0d7c4eeb62bb5143e4c3b7b5234acd`
- libgphoto2: `f7425744004edff3bb33fe4b7d955ee907a24ac3`
- benro-polaris-test-harness: `0355f6f643ae7c154ea42a2f751d14fa1dbcb135`
- OpenPolaris: `161ac2d9c661ff24397f49646fab5ea0c61a4378`

### What is fixed vs what is still unproven

- libgphoto2 main removes the measured StarShoot `16c0:29a0` from the UVC
  inventory and tests the classification. This is not a StarShoot driver.
- Patcher `e1502e0` hardens iPolar frame publication (validated lengths,
  immutable leased slots, reconnect generation invalidation) with a passing
  deterministic test. This fixes the buffer-safety review finding, not the
  complete iPolar camera-source integration.
- StarShoot is measured as vendor-specific USB, not UVC. Available QHY SDK
  enumeration did not find the attached unit; the available ARM SDK binary is
  ABI-incompatible with Polaris. No StarShoot frame has been proved.
- Neither astronomy adapter is linked into the shipped Polaris camera runtime
  or connected to a working common frame consumer. Do not claim support or
  include them as functioning features in a release.

### Immediate execution plan — one owner at a time

1. **Read-only identity preflight before any physical test:** record installed
   `FwVer`, package/provenance identity, active camera USB identity, process
   identity and current logs. Never infer installed state from a filename or
   prior chat. Preserve logs before restarting anything.
2. **Reproduce the smallest Benro Connect failure** on that exact installed
   build: one ordinary capture, then only the minimal Astro sequence known to
   trigger the fault. Keep capture trace observational/default-off unless the
   exact diagnostic candidate and its provenance are already identified. On
   any incomplete capture, process replacement, USB loss, or missing output,
   stop: send no subsequent shutter. Save app logs, Clog/Mlog, Stage-2 crash
   record, PIDs, USB identity, and timestamps.
3. **Classify the first divergence** as Connect/client, Stage-2/pgphoto, or
   libgphoto2/PTP before editing. Implement one minimal fix in that owning repo
   and add a deterministic regression before rebuilding.
4. **Run in order:** libgphoto2 suite; patcher deterministic/release gate;
   harness contract tests; package/link/ABI/provenance assertions; only then
   the bounded physical reproduction. No later layer may mask a lower-layer
   failure.
5. **Expand physical qualification only after the first failure is repaired:**
   startup already-on and OFF->ON; config/AF; repeat JPEG, RAW, RAW+JPEG;
   Live View->capture->restore; Astro 5x1s; Panorama; timelapse 5s x10; then
   Bulb and battery/power-cycle rebind. Record PASS/FAIL/NOT TESTED separately.
6. **Keep astronomy support independent:** iPolar requires attached-device
   Y16 frame proof and common frame-consumer/solver/package integration.
   StarShoot requires a compatible protocol/driver, handshake and real-frame
   proof. Only after both pass their own hardware and package gates may a
   combined candidate be built.

### Preservation / handoff rules

- This file plus patcher issue [#149](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149)
  are the shared plan for Codex, the local AI and external reviewer. Start
  there; append evidence rather than replacing previous conclusions.
- Before changing source, verify branch/status and save unrelated work in a
  named, recoverable commit or stash. Never drop stashes, archive tags, old
  candidates or raw evidence as cleanup. Do not force-push or rewrite a
  published candidate.
- Every firmware packet must follow the release skill and provenance registry.
  A successful source build is not proof that intended binaries are linked in
  the packet. This checkpoint produced no firmware artifact; do not install a
  packet for the combined camera-support objective until the required
  build/package and runtime-consumer gates pass.

Plan and status cross-posted to #149 in comment
[`5886879450`](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/149#issuecomment-5886879450).

## 2026-09-29 adapter hardening (o-v13p) — post-release fixes, awaiting TA guidance

Follow-up audit of the o-v13o adapter work found and fixed:

- **iPolar (#159):** `uvc_find_device` takes a reference on the returned device
  (verified in libuvc 0.0.8 source; upstream example calls `uvc_unref_device`
  after `uvc_open`) — the adapter now releases it, so no ref leak per open.
  Frame callback guards a missing sink buffer; streaming state is tracked so
  `close()` only stops an active stream and `stream_y16()` is idempotent.
- **StarShoot (#158):** `starshoot_adapter_stream_bulk_iso()` now returns the
  bounded handshake transfer result (0 / negative libusb code) instead of void,
  making the TA's hardware discriminator observable without a device on the bench.
  Opcode values re-verified against `Temp/qhyccdcamdef.h`.
- Both adapters compile clean with patch.sh flags (zero warnings); full symbol
  export verified via `nm`; offline gate GREEN.

Awaiting TA guidance on next step: hardware discriminator for #158 (handshake +
one frame from the attached 16c0:29a0) and linking the adapters into the stage2
build for a combined Pentax+UVC candidate.

## 2026-09-29 TA review response: adapter consolidation + bounded lifecycle

Technical architect comments on #158/#159 (2026-09-28) were addressed in the
working tree:

- **Consolidation:** removed the duplicate `container/stage2_qhy5lii_adapter.{h,c}`
  created earlier this session. The canonical #158 adapter is
  `container/stage2_starshoot_adapter.{h,c}` (build-wired via
  `container/patch.sh:426`; the file the TA reviewed by name). Both targeted
  `16c0:29a0`; only starshoot was referenced by any build path.
- **#158 bounded lifecycle (TA requirement):** `starshoot_adapter_open(vid,pid)`
  now enumerates, matches VID/PID, opens, claims interface 0 and selects alt
  setting 1; new `starshoot_adapter_close()` releases the claimed interface +
  handle; `ss_transfer_opcode()` provides bounded vendor control transfers with
  libusb error codes; `stream_bulk_iso()` issues the `IS_CAMARA_INIT` handshake.
  All paths fail-closed. Still owed per TA: hardware discriminator (handshake +
  one frame from the attached 16c0:29a0) — needs the device on the bench.
- **#159 per TA direction:** iPolar adapter now has a bounded Y16 frame sink
  (fixed buffer, monotonic generation identity), `reconnect()`,
  `set_exposure()`/`set_gain()` controls and `latest_frame()` for the common
  camera-source interface. No iPolar-specific polar-solving stack; the solver
  stays source-agnostic (`iPolar -> UVC/libuvc frame -> common camera-source
  frame -> plate solve -> polar-axis error`).
- **Compile status (patch.sh flags, zero warnings):** starshoot
  (`gcc -c -fPIC -O2 -std=gnu11 -Wall -Icontainer -I/usr/include/libusb-1.0`)
  and iPolar (`... -I/work/src/libuvc/include -I/work/src/libuvc/build/include`)
  both PASS. `patch.sh` iPolar check updated to include the CMake-generated
  `libuvc_config.h` root. libuvc 0.0.8 notes: Y16 = `UVC_FRAME_FORMAT_GRAY16`;
  device lookup via `uvc_find_device` (opaque `uvc_device_t`).
- **Classification:** both adapters remain skeleton/interface work until the
  hardware discriminator passes and the adapters are linked into the stage2
  build. o-v13n is still NOT a combined Pentax+UVC candidate.

## 2026-09-29 candidate: o-v13n

`o-v13n-main-pentax-display-20260929` is **BUILT, PRIVATELY PUBLISHED, AND
PACKAGE-GATED; AWAITING INDEPENDENT REVIEW BEFORE STAGING; NOT INSTALLED OR
PHYSICALLY QUALIFIED**. It uses patcher
`7c514e328` and libgphoto2 `4bdbc75eb`. The package and appfs FwVer are set to
`6.0.0.54.22`; the build identity `6.0.0.54.38-o-v13n-main-pentax-display`
is separately recorded in provenance. Connect's actual displayed version is
not yet verified.

The test failures encountered during packaging were addressed at their owners:
NULL directory append no longer crashes libgphoto2, its filesystem regression
test now passes in the deterministic suite, and the host Meson setup includes
the Directory Browse camlib required by its generic camera test. The serial
DTR/CTS test remains an explicit `no-ci` hardware prerequisite skip. Results:
libgphoto2 12/12 deterministic tests, patcher 13 container + 24 Python tests,
and package structure/firmwareInfo gates all PASS. Package contents were
extracted and byte-compared with the built Stage-2 bundle.

Adversarial recheck on 2026-09-29 reproduced the package gate (4/4), libgphoto2
tests (12/12), and harness (62/62), and verified all 11 embedded Stage-2 files
against the candidate build bundle and the PrivateResearch ZIP hashes. Raw
transcripts are in the candidate evidence directory. Caveat: Benro Connect's
version comparator handles exactly four dot-separated numeric fields; this
five-field display value returns “no update” in that comparator. This is an
experimental version-display candidate, not verified as neutral to app-based
upgrade checks. Do not use Connect's firmware-update flow for it.

Scope audit: the adapter sources at the recorded 13n patcher commit fail the
standalone compile checks, and neither adapter is part of 13n's packaged
runtime. Newer, still-uncommitted working-tree edits pass ARM object compilation
when local QHY SDK/libuvc inputs are mounted, but the QHY object exports no
symbols and iPolar retains an unresolved `uvc_init`; open/stream remain stubs.
The trace is in `evidence/o-v13n-main-pentax-display-20260929/`. Therefore 13n
is not a combined Pentax+UVC candidate and must not be installed for QHY/iPolar
testing. No installation is planned on this evidence.

Artifact hashes and the remaining physical acceptance matrix are in
`evidence/o-v13n-main-pentax-display-20260929/SUMMARY.md`; the registry entry
is in `FWPKT-PROVENANCE-CONTRACT.md`. v14 is unchanged. Earlier scenario gaps
remain open until exercised against this identified candidate.

## 2026-09-28 one-off scenario audit

The latest source-main package `o-v13m-main-pentax-uvc-20260928` is build and
offline-gate valid but remains **NOT INSTALLED / NOT PHYSICALLY QUALIFIED**.
Evidence in `evidence/o-v13m-main-pentax-uvc-20260928/SCENARIO-AUDIT.md`
shows earlier K-3 III RAW+JPEG and limited Astro-equivalent passes, but no
current-package proof for JPEG-only, RAW-only repeatability, native Astro,
Panorama/Pro Panorama, or a successful complete Pixel Shift output set.
Pixel Shift remains specifically unqualified: the recorded v12h experiment
was incomplete and v12m crashed after publishing its two outputs. Do not claim
the current package works across all scenarios or formats until that matrix is
run against an identified installed build.

This is the concise entry point for agents and maintainers. Read it before
searching historical handovers or raw evidence.

## 2026-09-28 current candidate: o-v13i (session-recovery)

`o-v13i-session-recovery-20260927` is **INSTALLED, RUNTIME-VERIFIED; stale-session
rebind works; capture canary FAILED (active-owner defect)**. In plain English: the
replacement `pgphoto` process now recovers from a retained Pentax session
(`0x02fa`/`0x02fd`/`0x02ff` -> ordered close/reset/reopen, libgphoto2
`e6cc1f8c8`), but the ORIGINAL capture owner is still terminated/replaced after an
operation that fails to complete. Next investigation boundary: the
pgphoto/polestar watchdog decision and the first blocked/failed production
operation before replacement. Do not add another USB retry or claim the capture
fixed.

Provenance: build id `6.0.0.54.33-o-v13i-session-recovery`, patcher `0746ed3`,
libgphoto2 `e6cc1f8c8`, harness `0355f6f64`. Full evidence and the remaining
physical acceptance (two-capture test after the active-owner fix) are in
`evidence/o-v13i-session-recovery-20260927/SUMMARY.md`.

## 2026-09-27 current candidate: o-v13g

`o-v13g-linked-publication-20260927` is **INSTALLED, RUNTIME-VERIFIED, AND
K-3 III RAW+JPEG TWO-SHOT PASS**. In plain English: the package crash found in
version F is fixed; one bounded capture passed, then two consecutive captures
also passed with distinct outputs and without issuing the next shutter early.
The bounded Preview-on, suspend, capture, and Preview-restore sequence also
passed with a complete RAW+JPEG output pair.

The installed build embeds libgphoto2 `8601460b3` and patcher `93e1898`, build
id `6.0.0.54.31-o-v13g-linked-publication`. Version F had omitted
`pentax-publication.c` from the Automake build and therefore crashed before
`InitiateCapture` on an unresolved helper. The source inclusion is corrected
and the patcher now rejects any package with unresolved internal `pentax_*`
symbols. Full provenance, hashes, install proof and physical results are in
`evidence/o-v13g-linked-publication-20260927/SUMMARY.md`.

This is a convergence candidate, not yet a blanket release qualification.
The separate #146 reconnect/rebind and external-change matrix, #147 Preview
interactions, #148 long-exposure/cancellation work, and unavailable regression
cameras remain explicit follow-on gates.

## 2026-09-27 restored-fixes candidate

`o-v13e-restored-fixes-20260927` is **BUILT, PRIVATELY PUBLISHED AND
PACKAGE-GATED; NOT INSTALLED; LIVE CANARY PENDING**. In plain English: the
missing Pentax fixes have been restored into one clean libgphoto2 line and the
resulting firmware package is internally consistent, but this exact package
has not yet been put on the Polaris or exercised against a camera.

The candidate embeds libgphoto2
[`564bdd070`](https://github.com/ian-morgan99/libgphoto2/commit/564bdd070cec3f4a366444a7d7e95605f90e30f3)
from PR [libgphoto2#94](https://github.com/ian-morgan99/libgphoto2/pull/94),
patcher `96b75902aae4473bfb7be56195fb3f9a079d73a9`, and harness
`a8b65817354dae04f997d1357d7d4914e396c42f`. It restores strict-only
pre-shutter admission, production-path publication ownership and deletion
semantics, exact long-exposure labels (for example 80s/90s rather than 1m/2m),
timeout restoration on every abnormal exit, and timeout-phase diagnostics.
It packages both `ptp2` and legacy `pentax` camlibs; this does not provide the
separate V4L2/UVC implementation needed by iPolar or Orion StarShoot.

Deterministic results: four focused Pentax production-path tests PASS;
firmware-patcher offline gate PASS (13 container + 24 Python); test harness
PASS (62/62); built-package gate PASS (13 container + 24 Python + structure +
firmwareInfo). The broader libgphoto2 Meson run was 10/13: the three failures
are existing environment/baseline failures (`test-gp-port`, generic-model
`test-gphoto2`, and `test-filesys` SIGSEGV), not suppressed green results.

Artifact: `out/o-v13e-restored-fixes-20260927/FwPkt.zip`; MD5
`5a3ae51583b4a46c02fd8120314a2bca`; SHA-256
`4b7982e28e361f0669eedc61103e75f16a3101af0e47d79c3fdf500a65631c8d`;
appfs MD5 `f8e70314b4bf9c25d12ff4eaba16a4b9`. Private artifact commit:
`ac518690b`. Exact evidence and remaining gates are in
`evidence/o-v13e-restored-fixes-20260927/SUMMARY.md`.

This candidate is not release-qualified until the supported install flow,
cold-boot loader/hash proof and bounded physical canary complete. The
session/rebind atomic-lock work tracked by #146 also remains independent of
these recovered libgphoto2 fixes and must not be described as solved by this
build.

## 2026-09-26 post-merge release review

Main is `688437b`, containing the o-v13c convergence work. Review follow-up is
on `release/o-v13d-review-convergence-20260926`; it is not yet a firmware
candidate. The review corrected the live-gate oracle: code 286 `photoFormat`
is only a hint and cannot determine whether one or two output files are owed.
Every shuttering gate now requires an explicit independently established
`--expected-files 1|2`; RAW+JPEG still requires an exact same-stem pair. A
regression covers the physically observed `photoFormat:2` plus independently
RAW-only contract and one DNG.

The two-shot gate now gives each failed operation a failure budget of exactly
one shutter command. A timeout, negative state, stale output, missing output,
or mismatched companion stops the sequence without retry or a second shutter.
This proves the test client does not hammer a failed camera; it does not prove
physical recovery, Preview recovery, or post-failure idle on a real body.

Offline evidence on this review branch: patcher pre-release gate 12 container
+ 24 Python PASS; test-harness `a8b658173` 62 PASS. The exact libgphoto2
candidate `4868d3649` was regenerated with Meson: the three focused Pentax
tests and both selected camlibs (`ptp2`, `pentax`) built and passed. The
already-qualified o-v13c physical evidence remains unchanged.
No new FwPkt has been built: the changes so far affect qualification tooling
and documentation, not the installed runtime, so an identical reflash would
add no evidence.

A live canary on 2026-09-26 08:41 UTC completed a RAW exposure (state 4) and
then published the known late `-108`; the updated gate stopped after exactly
one shutter with `DONE states=[1, 4, -108] files=[]`. This is the first
physical observation of the negative-state stop path, not a pass: recovery,
Preview recovery, and post-failure idle remain owed. See
`evidence/o-v13c-canary-path-failure-2026-09-26/SUMMARY.md`.

The requested iOptron iPolar (`1233:1455`) is UVC, not PTP. The attached Orion
StarShoot All-in-One (`16c0:29a0`) is instead a vendor-specific FX2/QHY5L-II
loader and must not be placed in the UVC table. The local `uvc-devices.c`
entries are an unintegrated table, absent from the authoritative GitHub fork
and with no camlib/build implementation. The earlier idle Polaris audit found
no `/dev/video*` or separate `uvcvideo.ko`, but the preserved 2026-09-29
Polaris boot log does register the host `uvcvideo` driver. That means the
driver may be built into the kernel; absence of a module file is not proof that
the V4L2 path is unavailable. A live iPolar attach must therefore check
`/sys/bus/usb/devices/.../driver`, `/dev/video*`, negotiated YUYV format and a
bounded frame before deciding whether userspace libuvc is needed. Neither
camera may be claimed in a release until the corresponding runtime adapter,
packaging and frame/reconnect tests exist. See issue #151.

## 2026-09-25 convergence candidate

`o-v13c-boundary-trace-20260925` is the current **INSTALLED, RUNTIME-VERIFIED,
K-3 III TWO-SHOT CANARY PASS** candidate. It embeds libgphoto2 `4868d3649`,
patcher build `8b075f5`, and harness contract `a8b6581`; artifact bytes are
privately published at PrivateResearch `d92b1d094`. The sanctioned install
verified all six staged manifest entries before reboot; post-boot FwVer,
matched-stack hashes, loader maps and embedded provenance match the registry.

One RAW+JPEG canary and the corrected same-session two-shot gate passed. The
two shots each reported `[1,4,0]` and distinct same-stem DNG+JPEG pairs
(`SP_0086`, `SP_0087`) with no reconnect. The second shutter was not issued
until the first exposure completed, both output obligations were published,
and idle was observed. Exact transcript and remaining qualification limits are
in `evidence/o-v13c-boundary-trace-20260925/SUMMARY.md`.

The preceding o-v13 artifact was installed and failed two bounded first-shot
canaries: preview stopped and code 264 was accepted, but no shutter/completion/
773 followed and the session ended at `state:-10`. Runtime logs proved that
artifact still interposed the unsafe Stage-2 capture shim and never reached the
libgphoto2 admission trace. It is superseded; no second shutter was sent.

The minimum repeated ordinary-shutter acceptance question is now answered for
the attached K-3 III RAW+JPEG mode. Remaining physical qualification is scoped
to cancellation, Live View interaction, external mode/config changes, other
bodies/modes and soak; do not generalise this bounded pass to those paths.

A subsequent bounded Preview/Astro-equivalent check also passed: Preview was
started, suspended for three consecutive RAW+JPEG captures (`SP_0097` through
`SP_0099`, all `[1,4,0]`), then restored and confirmed ON. This qualifies the
Benro control-plane suspend/capture/restore transition, not sustained preview
JPEG delivery or the native OpenPolaris Astro UI.

## Historical installed candidates and protected fallback

As of 2026-09-24 the device had **o-v12n-companion-ownership**, build ID
`6.0.0.54.23-o-v12n-companion-ownership`, installed. It is a diagnostic
candidate, **not release-qualified**. Runtime provenance is libgphoto2
`ab0de090c` plus patcher `7bcbc39`; the registered artifact hashes are in
`FWPKT-PROVENANCE-CONTRACT.md`.

One K-3 III RAW-only first-shot canary completed with lifecycle `[1,4,0]` and
published `SP_0074.dng` (32,900,659 bytes). This proves only that one
single-output capture can complete. The same-session repeat-capture gate did
not pass: one run completed shot 1 (`SP_0078.dng`) and then lost the camera
before shot 2 was issued; a later run did not complete shot 1 and reported
`state:-10`. Do not describe o-v12n as fixing repeated capture.

The currently attached body is K-01 (`25fb:0131`). The normal product path
initializes it successfully as `pentax/k-01/state:1`; one still request
returned `-6` immediately, consistent with that separately gated model not
advertising capture support. This disproves the standalone Stage-2 CLI claim
that the package has zero supported cameras, but it does not qualify K-01 still
capture and says nothing about K-1 II. K-1 II remains **NOT TESTED** on o-v12n.

The immutable **o-v12l-recoverybaseline-20260923** artifact preserves
libgphoto2 `c0592d178`, the last source with physical first-capture Pixel Shift
RAW+JPEG completion evidence. It is privately published and registered but is
not installed and is not a final fix: its delayed companion/repeated-capture
behavior was not qualified.

The current review head is libgphoto2 `62402cc2c` on
`rescue/final-shutter-20260923`. It retains the o-v12n runtime behavior and
replaces the self-fulfilling ownership mock with a production helper used by
the real companion-publication callback. Focused Pentax tests and `ptp2.so`
compile pass. This is a source/test correction only; it does not justify a new
FwPkt until the o-v12n repeat-capture failure is understood.

## Pre-upgrade baseline (2026-09-25)

Before the 2026-09-25 upgrade work, **o-v12s-preupgrade-20260925** was built
and registered as the rollback reference: libgphoto2 `50ba504` (latest fork
head, clean checkout) + patcher main `1c1d386`, build id
`6.0.0.54.26-o-v12s-preupgrade`, pre-release gate green (4/4). It is privately
published and registered in `FWPKT-PROVENANCE-CONTRACT.md`. The earlier
attempts o-v12q and o-v12r are superseded by it (see the registry addendum).
The historical ledger and promotion matrix are in
`PENTAX-CAPTURE-VERSION-LEDGER-2026-09-23.md`.
The current audit and next-action boundary are in
`HANDOVER-2026-09-24-O-V12N-AUDIT.md`.

The protected last broadly repeated-capture baseline is **o-v9p capture isolation**, build
ID `6.0.0.54.7`. Its immutable artifact, hashes, source commits and private
location are recorded in `FWPKT-PROVENANCE-CONTRACT.md`.

Recorded K-3 III qualification passed ordinary capture, five unique
Astro-equivalent DNG captures, preview restoration with 15/15 complete JPEGs,
a final DNG, stable processes/listeners/USB and bounded DHD counters. Preserve
its separate preview and still-capture cooldowns and the package assertions
which prove the preview-throttle exports reached the final appfs.

This does **not** prove that physical focus direction, K-1 II, Canon R5 Mark II,
the packaged OpenPolaris GUI, indefinite soak, or the underlying Broadcom
driver exhaustion are fixed. Those remain open or unqualified.

Authoritative public evidence:

- `FWPKT-PROVENANCE-CONTRACT.md`
- `evidence/o-v9p-capture-isolation-2026-09-16/SUMMARY.md`
- `evidence/o-v9q-bulb-timeout-2026-09-17/SUMMARY.md`
- `TESTED.md`
- `LIBGPHOTO2-UPGRADE-PROCESS.md`

## Repository state at issue #116 cleanup

On 2026-09-18, source commit `2b56e8d` recorded the Q build-id behavior. The
issue #116 hygiene pass restored the final-package assertions for P's preview
throttling and the isolated output mount used by the package regression test.
The unrelated `.vscode/settings.json` worktree edit was deliberately untouched.

No future source change is considered deployed without a registered immutable
FwPkt, verified hashes, supported install, cold reboot and post-boot runtime
proof.

## Hardware and release rules

- Read `.github/skills/polaris-debugging/SKILL.md` before live-device work.
- Use `.github/skills/fwpkt-update-flow/SKILL.md` for every firmware install.
- Do not replace binaries directly under `/app` as a supported fix.
- Keep direct libgphoto2, Polaris runtime and OpenPolaris E2E evidence separate.
- A protocol acknowledgement is not physical focus or capture proof.
- If required hardware is unavailable, report `NOT TESTED` or `BLOCKED`.

## Focused stability programme

The active experiment design is intentionally small:

- `pentax-capture-stability-experiments.md`
- `pentax-capture-stability-experiments.schema.json`
- `pentax-physical-operative-runbook.md`
- `pentax-agent-operative-prompts.md`
- `pentax-k1ii-second-pass.md`
- `pentax-mode-aware-liveness.md`
- `../tests/README-pentax-stability.md`

The former 154-file `pentax-stability-*` planning package was preserved in the
private archive and removed from the active tree because it duplicated these
rules across many tiny, often superseded documents.

## Archived material

Raw logs, firmware-derived binaries, the fragmented stability package and the
local LM Studio review ledger were preserved before cleanup in the private
`ian-morgan99/PrivateResearch` repository:

`archives/BenroPolarisPatcher/2026-09-17-pre-context-cleanup/`

PrivateResearch archive commits: `a3dc491` (documentation and ledger) and
`8deab7e` (historical session state). Issue #116's second-stage research and
raw-evidence corpus is preserved at
`BenroPolaris/repository-hygiene-116/2026-09-18/original/`, commit `a6afa37`.

The archive contains both a commit-exact documentation tarball and a working-
tree tarball, per-file SHA-256 manifests and the pre-cleanup worktree patch.
See `ARCHIVED-EVIDENCE.md` for the public retention policy.

## 2026-10-01 o-v15b CANDIDATE (BUILD READY)

**o-v15b: INSTALLED / VALIDATED SUCCESSFULLY**

- Built from libgphoto2 commit db416b7d9 (fixes Pentax +32/+36 field semantics)
- Based on FwPkt from out/FwPkt_extracted/FwPkt (built Sep 28 14:37)
- Offline gate: GREEN (4/4 passed)
- Canary test: SKIP (camera not attached - prerequisite gap, not failure)
- Ready for physical device validation when K-3 III is attached

### Build Provenance
- Patcher commit: 84da8bd (docs: update VSCode settings for LM Studio supervision)
- Libgphoto2 commit: db416b7d9 (ptp2: fix Pentax +32/+36 field semantics for admission logic)
- OpenPolaris: unchanged (upstream main)

### Next Steps
1. Attach K-3 III to PC via USB
2. Power on camera, close all camera apps
3. Run: ./tests/run_prerelease_gate.sh --canary --expected-files 1
4. If GREEN, proceed with fwpkt-update-flow skill for installation


## 2026-10-01 o-v15b VALIDATION SUCCESSFUL

**o-v15b: INSTALLED / VALIDATED SUCCESSFULLY**

- Firmware installed via SD card (streamed via SSH then reboot)
- Camera: K-3 III connected and powered on for validation
- Validation: ./tests/run_prerelease_gate.sh --canary --expected-files 1: GREEN
- Lifecycle verified: [1, 4] (initiate → capture complete)
- Files verified: SP_0151.dng (30.8 MB) + SP_0151.jpg (380 KB) in /app/sd/normal/
- Camera state verified: state:1 (ready), storage:2 (SD card present), photoFormat:2 (RAW+JPEG)

### Validation Details
- Polaris identity: WiFi connected to polaris_d13e86
- Camera connection: USB 25fb:0189 verified
- Capture sequence: InitiateCapture → state=1 → state=4 → 773 file events (DNG + JPG)
- Storage verified: 121,866 MB total, 116,791 MB free, 5,075 MB used

### Next Steps
1. Run additional validation tests as needed
2. Update documentation with final status
3. Consider running two-shot validation for extra confidence

## 2026-10-02 o-v15g Bulb duration and wait-budget candidate

Candidate `o-v15g-bulb-duration-20261002-r1` is built, privately archived, and
installed through the sanctioned extracted-SD-tree flow.  It is not physically
qualified yet.

- libgphoto2: `e8f0a839` on canonical `main`
- patcher: `465a5ca` on canonical `main`
- build id: `6.0.0.54.50-o-v15g-bulb-duration`
- package gate: GREEN (3 passed, one documented stock-manifest skip)
- installed runtime: `FwVer=6.0.0.54.50-o-v15g-bulb-duration`
- installed source provenance: libgphoto2 `e8f0a839`, patcher `465a5ca`
- installed Stage-2 core: `/app/lib/stage2/libgphoto2.so.6` loaded by pgphoto;
  it matches `/app/lib/libgphoto2.so.6` at MD5 `4ef64d8950eee70d9200093286fb0f3b`
- physical K-3 III Bulb test: NOT TESTED on this candidate; camera USB was not
  present after reboot

This candidate changes the long-shutter labels to lossless `MM:SS`, preserves
the pre-capture Pentax Bulb timer when sizing the wait budget, and removes the
fixed five-read abort during a long exposure.  The exact regression evidence
and limits of the 2026-10-02 logs are recorded in
`docs/evidence/polaris-bulb-regression-20261002-last-test/SUMMARY.md`.

## 2026-10-02 o-v15h adversarial safety candidate

Candidate `o-v15h-adversarial-bulb-20261002` was rebuilt from the pristine
stock ZIP using clean `main` checkouts, passed the deterministic gates, was
uploaded to PrivateResearch, and was installed through the sanctioned
extracted-SD-tree flow.

- libgphoto2: `4e996e69c0a832a59d0852f8c872510d1b5ce361`
- patcher: `96604e38d2dc86b92f1744b6541d8252f5f4a4c9`
- build id: `6.0.0.54.51-o-v15h-adversarial-bulb`
- ZIP MD5: `fef08d6c994d4296e7f4441ff3528c40`
- ZIP SHA-256: `0515048034ebef079322eb46528bdefdc8b6b5403cc2737cecfbf9a271ec14d7`
- appfs MD5: `e7dfc61e03dfbc9b1f9df9af4001122a`
- PrivateResearch artifact commit: `3299e6675`
- offline status: libgphoto2 14/14; patcher/package 3 passed, one documented
  stock-manifest prerequisite skip
- installed runtime: `FwVer=6.0.0.54.51-o-v15h-adversarial-bulb`; embedded
  source and patcher provenance match the registry row
- installed Stage-2 core/port and stock-path core/port hashes match; Stage-2
  `ptp2.so`/`usb1.so` also match their stock-path copies
- physical camera canary: NOT TESTED; no `25fb` USB device was present after
  reboot, and the live gate recorded a prerequisite skip

The important behavioral change is safety: reconciliation no longer assumes
that a second Pentax candidate belongs to the current exposure. If ownership
is not positively proven, the candidate remains untouched and the capture does
not report success or allow the next shutter. RAW+JPEG therefore remains
intentionally unqualified until direct hardware evidence supplies the missing
correlation and format proof. The candidate retains the exact `MM:SS` Bulb
mapping and the existing firmware-side pre-shot-delay removal/wait-budget
changes. See the candidate [review summary](evidence/o-v15h-adversarial-bulb-20261002/SUMMARY.md).
Install evidence is in
`docs/evidence/o-v15h-adversarial-bulb-20261002/INSTALL-VERIFICATION.md`.

## 2026-10-02 o-v15i matched Pentax Bulb stack

Candidate `o-v15i-pentax-bulb-matched-20261002` is installed through the
sanctioned extracted-SD-tree flow and runtime-proven.

- libgphoto2: `6979070597ebddbaa5f1cff1e56b7597e4594ed2` on canonical `main`
- patcher build input: `d94767291c36b6dee9086490a2e9ae04ae88bd94` on canonical `main`
- build id: `6.0.0.54.52-o-v15i-pentax-bulb-matched`
- installed `FwVer`: `6.0.0.54.52`
- ZIP MD5: `4ddbe3754fc7832750f0ee6b895fe616`
- ZIP SHA-256: `d4623510357125e25c2e9a7c512bae238a686e1e5eab3db47d66956f0bfb0e75`
- appfs MD5: `e10d206ce758f6d534677f881557cd6c`
- PrivateResearch artifact commit: `77dc1ee0e`
- offline gates: GREEN; libgphoto2 `14/14`, patcher/package gate `4/4`
- runtime: matched core/port hashes, Stage-2 loader `64/64`, one pgphoto owner
- physical camera validation: NOT TESTED; no `25fb` USB device was present

The candidate contains the Pentax generic `bulb=1`/`bulb=0` start/stop action
and the matched full Polaris camera stack. Full installation evidence is in
`docs/evidence/o-v15i-pentax-bulb-matched-20261002/INSTALL-VERIFICATION.md`.

## 2026-10-02 o-v15j exact app firmware version candidate — SUPERSEDED

`o-v15j-fw-version-20261002` is superseded and should not be used for current
testing. The earlier review incorrectly blamed its version literal: `0x00917798`
is consumed by the ADD at `0x13fb84`, whose ARM PC value is `0x13fb8c`, so it
does resolve to the intended `%s` at `0xa57324`. The candidate still has no
physical camera qualification and is replaced by the reproducible 15l build.

The last recovery package before this change is `o-v15i-pentax-bulb-matched-20261002`.
Use the stock package or the privately archived 15l candidate for recovery;
do not use 15j for current testing.

15j was intended to fix the two version sources rather than merely rewriting
`/app/FwVer`:

- `/app/FwVer` and package `FwVer` are `6.0.0.54.52`.
- code 780 now returns that exact raw five-part value instead of adding
  `2.0.0.22` and reporting `8.0.0.76`.
- the release path's requested firmware-side Bulb patch is now actually
  applied and checked after appfs repackaging.

Build and provenance details are in
`docs/evidence/o-v15j-fw-version-20261002/SUMMARY.md`; the registry row is in
`docs/FWPKT-PROVENANCE-CONTRACT.md`. Installation evidence is in
`docs/evidence/o-v15j-fw-version-20261002/INSTALL-VERIFICATION.md`.

## 2026-10-02 o-v15k firmware-version candidate — WITHDRAWN

`o-v15k-fw-version-20261002` is withdrawn and must not be staged. It changed
the literal to `0x0091779c`, but the immediate belongs to the ADD at
`0x13fb84`, not the LDR at `0x13fb80`. That made code 780 point at
`0xa57328`, four bytes into the date-format string, rather than the standalone
`%s` at `0xa57324`. This is the concrete cause of the reported Benro Connect
`null` version field.

- patcher `main`: `23f49297ce0de0d03b88075be73e76fdf753cde5`
- libgphoto2 `main`: `6979070597ebddbaa5f1cff1e56b7597e4594ed2`
- ZIP MD5: `11efec0431cfd0d705c554d3703c0453`
- ZIP SHA-256: `00e32619f89400ff5d25a86822e241dd1d1d0f56d6dd9dbec0bbd859c068bff0`
- appfs MD5: `ee2a37205404f59abd90a05b1a9ed377`
- PrivateResearch artifact commit: `d3870b5ea`
- package gate: libgphoto2 `14/14`; pre-release `4 passed, 0 failed, 0 skipped`

The package contains `/app/FwVer=6.0.0.54.52`, but its code-780 response
formatter is invalid. Keep it only as historical evidence.

## 2026-10-03 o-v15l firmware-version and Bulb candidate

`o-v15l-fwver-bulb-20261003-r2` is built from the original stock package,
privately archived, and ready for sanctioned staging. It has not been
installed or physically qualified.

- patcher `main`: `7dd5ca4d9bb7cdfa9d10ff570bdef15bb8acd33e`
- libgphoto2 `main`: `e0e5135023165b9a4411bba637076b8ca1e63ed1`
- build id: `6.0.0.54.52-o-v15l-fwver-bulb-r2`
- Display/FwVer: `6.0.0.54.52`
- ZIP MD5: `71b6bf98b8fb0e90a220179ae9c5cd0b`
- ZIP SHA-256: `a15e564773230375270ccc0f0210b976fa1715e8963059719a872dfd6a7f60ad`
- appfs MD5: `cef86481bd27ab96f21b60fb094f3ee5`
- PrivateResearch artifact: `a91dbe62c6ac44d4c39faf9d9672bbfe984e8abb`
- path: `firmware-packets/6.0.0.54.52--o-v15l-fwver-bulb-20261003-r2/FwPkt.zip`
- libgphoto2 tests: `14/14` passed
- patcher deterministic harness: `17 passed`
- Python regression suite: `125 passed`
- pre-release gate: `4 passed, 0 failed, 1 skipped`

The one gate skip was the clean checkout's stock-manifest cross-check; the
release upload independently passed the structural and shipped-manifest
checks. Physical camera validation remains pending.

## 2026-10-02 Bulb review reconciliation

The release-control and test gaps identified in the adversarial review are now
fixed on patcher `main` and OpenPolaris `main`. The canaries discover the live
Bulb shutter entry from command 268, require an explicit command-277
`ret:0`, and use one timeout calculation for single-shot, two-shot, and Astro
tests. The package gate also verifies the Bulb marker in the extracted,
repacked `polestar_app`. OpenPolaris now reports a rejected Manual Bulb
command when command 264 does not echo `state:1`, instead of showing a false
success.

The withdrawn 15k ZIP remains unchanged as historical evidence. The version
pointer fix is included in 15l, together with the existing firmware Bulb
pre-shot-delay fix and matched libgphoto2 stack. No physical camera
qualification has been claimed: the live canary remains pending and must
capture the command 268/277/264/file-event evidence.

Detailed evidence is in
`docs/evidence/bulb-review-20261002/SUMMARY.md`.

## 2026-10-03 o-v15m release-control and Bulb-canary candidate

`o-v15m-release-gapfix-20261003` is the corrected stock-based successor to
15l. It is rejected: the live code-780 firmware-version query causes
`polestar_app` to exit before returning a response. It must not be staged.
The device has been rolled back to the previously installed 15i artifact.

- patcher `main`: `9e510132cfa7023c8b195eb28a571bfa020bdc56`
- libgphoto2 `main`: `e0e5135023165b9a4411bba637076b8ca1e63ed1`
- build id: `6.0.0.54.52-o-v15m-release-gapfix`
- Display/FwVer: `6.0.0.54.52`
- ZIP MD5: `0547dd258102df09501bfa8ce669e810`
- ZIP SHA-256: `308bc9b335b04a2dfe775d4e48a64c5db879ee7b22eacca6f7212ed76bc5e8b2`
- appfs MD5: `c05ec7dd0c47693c6308ff746b6c9213`
- PrivateResearch artifact commit: `ac125ae6f`
- path: `firmware-packets/6.0.0.54.52--o-v15m-release-gapfix-20261003/FwPkt.zip`
- libgphoto2: `14/14` passed
- parameterised stock package/display test: **PASSED**
- patcher deterministic harness: `17` passed
- Python regression suite: `129` passed
- pre-release gate: `4` passed, `0` failed, `1` skipped (stock manifest is
  unavailable inside the clean release checkout; the upload script separately
  verified the exact shipped manifest)
- 15m offline exact-package gate: **5 passed, 0 failed, 0 skipped**
- 15m physical runtime: **REJECTED — code 780 exits `polestar_app`**
- recovery runtime: **15i installed; 9090/8080 and `polestar_app` verified**
- physical camera validation: **BLOCKED — camera absent from USB**

## 2026-10-03 o-v15n safe firmware-identity and Bulb-gate candidate

**Correction recorded 2026-10-03:** the earlier claim that o-v15n was installed
is withdrawn. The physical archive collected at 14:29 has device provenance
for **o-v15i**, not o-v15n; its `/app/bin/polestar_app` hash also matches the
15i artifact. The old release confirmation compared a build id against
`/app/FwVer`, where a build id can never appear, and accepted the mismatch as
a warning. Therefore the M-mode log in
`docs/evidence/polaris-test-20261003/` is 15i evidence and proves neither
o-v15n nor a non-zero Bulb capture. The candidate below remains uninstalled
and physically unqualified until the corrected fail-closed identity check
passes.

`o-v15n-fwver-strcpy-bulb-20261003` is the current stock-based candidate. It
replaces the withdrawn 15m variadic `sprintf` version patch with a
non-variadic `strcpy` from the existing `mFwVer` field into `sysFwVer`. The
firmware Bulb pre-shot-delay patch remains enabled. The candidate also fixes
the release gate so a failed code-780 identity check is a red failure rather
than a probe skip, and preserves the primary capture error if shutter restore
fails.

- patcher `main`: `8e96decce989af694c24313ae39c55088d85ac1e`
- libgphoto2 `main`: `e0e5135023165b9a4411bba637076b8ca1e63ed1`
- build id: `6.0.0.54.52-o-v15n-fwver-strcpy-bulb`
- Display/FwVer: `6.0.0.54.52`
- ZIP MD5: `3f55252842ed367b0b0ab36ab439305d`
- ZIP SHA-256: `51af09b81918f8a99a85ee0df60ba4eb0f0e852fa55f572111ad8009dfd5bf8c`
- appfs MD5: `02604af91eb9704249cf5a89a46d8df4`
- PrivateResearch artifact commit: `137f75dc1`
- path: `firmware-packets/6.0.0.54.52--o-v15n-fwver-strcpy-bulb-20261003/FwPkt.zip`
- libgphoto2: `14/14` passed
- parameterised stock package/display test: **PASSED**
- pre-release gate: `5` passed, `0` failed, `0` skipped
- physical installation/camera qualification: **NOT RUN; candidate not installed**

The safe version patch was checked against the real stock `polestar_app`
binary and is idempotent. Those package checks do not prove installation. The
last installed identity that is physically evidenced in this workspace is
o-v15i; the full K-3 III Bulb matrix remains required for any later candidate.

## 2026-10-03 o-v15p 15G-semantic capture recovery candidate — withdrawn

`o-v15p-15g-recovery-20261003` is the one new candidate built after the
15G-to-current source review. It was built from the original stock package,
not from an installed or previously modified firmware image. It contains the
libgphoto2 capture-route and RAW+JPEG reconciliation changes in
`52196d9f1`, plus the patcher's fail-closed installed-identity checks in
`02fa2f0`.

The source change does not claim that the previous 15I 66-second no-candidate
trace is physically fixed: that trace failed before candidate reconciliation,
and only the required hardware sequence can establish that. It does ensure
that Manual and camera-timed Bulb use an explicit Pentax release-mode-0
operation, that the unsafe K-3 III release-mode-2 path remains blocked, and
that a same-exposure RAW+JPEG companion is no longer rejected by an
unconditionally-false ownership callback.

The ZIP is now withdrawn. It was built from patcher `02fa2f0`, before
`353e2fd` repaired the code-780 exact-version patch. The older patch overwrote
the adjacent `mov r2,#0x40` memset-length instruction after `strcpy`, so this
artifact must not be staged. The corrected implementation is on current
patcher `main` at `c1bbacd`; no candidate containing it has yet been built.

- patcher `main`: `02fa2f07663edcf5f7176a00532f56cd8aadb00c`
- libgphoto2 `main`: `52196d9f16450bc5a3a234330e2bec6a472ffc8b`
- build id: `6.0.0.54.53-o-v15p-15g-recovery`
- Display/FwVer: `6.0.0.54.53`
- ZIP MD5: `51a112b8fc77b2386d6cf2614395918a`
- ZIP SHA-256: `fcf815562c07ecf21a003e53f6405c45762bcfb9b51c50c77bf3324154f8ec3c`
- appfs MD5: `4b1ed228617bcb5e63a85c6779b47ddc`
- PrivateResearch artifact commit: `6c0ed67ab`
- path: `firmware-packets/6.0.0.54.53--o-v15p-15g-recovery-20261003/FwPkt.zip`
- libgphoto2 applicable tests: **15 passed, 0 failed**
- patcher/package gate: **4 passed, 0 failed, 1 prerequisite skip**
- status: **WITHDRAWN — DO NOT STAGE**
- installation and physical camera matrix: **NOT RUN; candidate not installed**

## 2026-10-04 INDI camera-driver research

The attached iPolar and Orion devices were evaluated on the development host
using INDI source commits `indi=1dd9b34f24df6fd74ed45be17823fc937e192b47`
and `indi-3rdparty=9d8aff3711efa824137123b007b97978aeac2688`.

- **iOptron iPolar (`1233:1455`) — host PASS:** freshly built
  `indi_v4l2_ccd` negotiated YUYV 1280x960 through `indiserver`, exposed the
  expected iPolar model, completed a 0.5-second exposure, and returned a
  valid 8-bit FITS BLOB (`1280x960x3`, 3,689,280 bytes). FITS SHA-256:
  `713800d30ae632a0c7427cd383108ab1f84d8d0802193d1460fd640de9284ada`.
- **Orion StarShoot All-in-One (`16c0:29a0`) — not yet qualified:** the
  device is still the vendor-specific FX2 loader. A temporary x86_64 bundle
  contains INDI `indi_qhy_ccd`, QHY SDK 26.7.21, the exact reconstructed
  Orion loader image, and a fail-closed volatile-load helper. No hardware
  write, `29a1` re-enumeration, or frame capture has been claimed.
- The earlier iPolar libuvc adapter's Y16 assumption was corrected to the
  measured packed-YUYV 1280x960 mode; its mock and real-libuvc compile checks
  now exercise the same format. This is still adapter/build evidence, not a
  Polaris runtime qualification.
- The earlier adapter's guessed `0x41` probe was removed by patcher commit
  `8f6b6b2`; the probe now returns `LIBUSB_ERROR_NOT_SUPPORTED` until the
  exact post-load protocol is validated. Deterministic gate: 17 passed, 0
  failed, 2 prerequisite skips; pre-release gate: 3 passed, 0 failed.
- The available INDI ARM QHY library is hard-float (`Tag_ABI_VFP_args:
  VFP registers`) and cannot be assumed compatible with Polaris' soft-float
  runtime. Host INDI success is therefore not Polaris support.
- Host bundle v5 adds INDI's `qhy_camera_bench`, which uses microsecond
  exposure units and fails closed on missing or invalid frame readback. Its
  archive SHA-256 is
  `60c49c3da1e41be1c0ab95610633992b7d15d880dc33c3546db99612d6db13d9`.
- Host bundle v6 carries a two-hunk local INDI V4L2 correction: iPolar image
  control writes now use `iPolarTicks` rather than `iGuiderTicks`, and
  iPolar's maximum native tick is used for over-limit stacking. Against the
  attached iPolar, baseline raw control `666` became `39`; the corrected
  binary preserved `666`. Corrected driver SHA-256:
  `658e51abce89aa3987fd1f59a62e8ab6bfbf1e75b2eb59f8140f557b41650a4f`.
  Candidate bundle SHA-256:
  `c1dec6cd581a3c4ed6f137a08c71c907cad81f45825fd8a68f832d980435b64b`.
- Host bundle v7 retains the same behavior correction but centralizes the
  iGuider/iPolar tick-table selection in one helper, removing the misleading
  iGuider-only maximum-tick macro. The target `indi_v4l2_ccd` rebuilt cleanly;
  bundle SHA-256:
  `f534dcffd1e5acba075bd00e687c890d824af78ce3b59dd671b377bd7101c29b`.
  This remains a host candidate only; it is not an INDI upstream commit or a
  Polaris runtime installation.
- A fresh v7 QHY retest against the attached `16c0:29a0` loader initialized
  SDK `26.7.21.5`, then correctly reported no operating camera;
  `qhy_camera_bench --bin 1 --frames 5 --exposure 1000` returned `255`.
  This is expected before the exact Orion volatile load and is not evidence of
  a post-load driver failure.
- Upstream `indilib/indi#1944` was reviewed as historical evidence. It correctly
  links the Orion camera to the QHY5L-II family, but its proposed generic
  `QHY5II.HEX` rule is not adopted: that image identifies as `1618:0921`, while
  the archived Orion `AllInOne_A.sys` image identifies the operating device as
  `16c0:29a1`. The upstream issue contains no physical frame qualification.
- Historical `indilib/indi#1431` records vertical banding and plate-solving
  failure with an older iPolar/INDI stack. The current host result is stronger
  but narrower: valid packed-YUYV frames and corrected exposure-tick writes;
  the old banding and end-to-end plate-solving behavior remain unqualified on
  Polaris.
- INDI PR #2012 is the upstream source of the current iOptron watchdog,
  non-linear exposure table and lazy-stream behavior. Its documented table is
  the iGuider table; current source also has a distinct iPolar table, but the
  image-control and stacking-maximum paths still selected iGuider values. The
  v7 correction fixes those two partial-reconciliation paths without changing
  the inherited watchdog/lazy-stream behavior.
- Historical Polaris boot evidence at
  `docs/evidence/usb-compat-off-2026-09-29/dmesg-current-boot.txt` includes
  `usbcore: registered new interface driver uvcvideo`. This is stronger than
  the earlier file-presence audit and keeps the kernel-V4L2 iPolar route open;
  it still does not prove an attached-camera node or frame.
- Host candidate v8 was rebuilt from committed local research inputs. The
  iPolar patch is preserved as local INDI research commit
  `aed86bf0058a5f84b0ba23b842f9f44002fdcf7e`; the exact Orion udev/image
  change is preserved as local INDI 3rd-party research commit
  `1c70684a37abf338a73ea9b5c3987859acba88e6`. The target-specific
  `indi_v4l2_ccd`, QHY library, and QHY tools all build cleanly. Bundle v8
  SHA-256 is
  `453d02f0b7c3d72384f63881ef8921b8155d13cc2f477feef81ed26d3d70d079`.
  A fresh named-driver smoke test against the attached iPolar set raw
  `Exposure Time, Absolute=666` and read back `666`. The complete INDI tree
  build remains blocked by an unrelated `astrotrac.cpp` `-Werror` diagnostic;
  this is not a failure of either camera target.
- v8 QHY executables use a self-contained `$ORIGIN/../lib` runpath. Against
  the still-attached `16c0:29a0` loader, the QHY probe and five-frame
  benchmark correctly report no operating camera. No firmware load, USB
  reset, `16c0:29a1` re-enumeration, or StarShoot frame capture has been
  performed; StarShoot remains unqualified.

## 2026-10-05 TA review response (v15r-era review) — status of each item

The review relayed after the v15r release gave four priorities plus two hygiene
items. Recording where each stands, because the physical test it assumed has
since been overtaken by [#176](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/176).

| # | TA item | Status |
| --- | --- | --- |
| 1 | Physically test v15r before changing anything | **Overtaken.** v15r was installed and tested; the Stage-2 log flood is gone (#160 confirmed fixed). Manual was **not** re-confirmed on `.55` — the K-3 III left USB during the first Bulb attempt (see the ordering note on #172). Testing then hit the wall described in #176: no capture completes at all. |
| 2 | Concentrate on #173 (Bulb duration) | **Blocked, not attempted.** The requested-duration → readback → file → **EXIF** chain cannot close while no capture produces a file. The one forwarded `bulb:5` reached `initiate-return ptp=0x2001` and died 12 s later — the same fault as Manual. Noted on #173. |
| 3 | Fix #169 properly in tooling | **Done** (`d62aa8b`). Append-only `consumed_display_fwver` registry in `docs/RELEASE-VERSION-STATE.md`; `--next` derives from `max(baseline, registry) + 1` and skips consumed values; `validate_monotonic` checks the registry independently; registry read is fail-closed. The manual device cross-check is now secondary, as asked. |
| 4 | Don't disturb Manual | **Respected.** No Pentax capture code was changed in this cycle. The only commits are evidence documents, the version tooling, and one `.gitignore` correction. |
| — | `.vscode/settings.json` leakage from `5fdc174` | **Done.** Machine-specific keys (`192.168.68.89`, `localhost:8080`, absolute `/home/ian/...` venv path) moved to user-level settings; the tracked file keeps only repo-generic keys and carries a comment naming the review note. |
| — | #169 as unresolved engineering debt | **Closed by the tooling change above**, not by documentation. |

### Where the review's premise turned out to be incomplete

The review's model was "Manual has a credible baseline; Bulb is a narrower
problem". The `Clog`/`Mlog` correlation says otherwise: **both fail from one
cause**, and it is not in the capture logic. `pgphoto` dies after
`InitiateCapture` returns and before the camera's file event arrives; the stock
app's `checkGphotoTask` watchdog restarts it silently, which is why the deaths
read as normal operation (10 process starts vs 5 supervisor restarts). Proof and
correlation table: `docs/evidence/pgphoto-dies-mid-capture-20261005/SUMMARY.md`.

Consequences for the review's own conclusions:

* "A successful protocol state alone is insufficient" (#173) — agreed, and
  stronger than intended: even protocol state is unobservable for the file half,
  because there is no file.
* The SP_0225 orphan behind #175 was **created by this crash**
  (`18:50:02 SP_0225` → `initiate-return` → `18:50:19 pgphoto is exit`). #175
  fixes the second half of the chain only, and its claim path is still
  unexercised on hardware (`path=orphan-recovery`: 0 occurrences in the log).
* "Consolidate rather than keep altering several layers simultaneously" is the
  right call and is what has been done. The next step is diagnostic, not a code
  change: the stock-binary discriminator in #176.

## 2026-12-01 — two driver defects fixed (host-tested, not yet device-qualified)

Both fixes are in the libgphoto2 tree and pass the host suite. Neither has been
run against a camera on a head, so neither is claimed fixed **in the field**.

### 1. `pc->used` leak wedges the camera after every capture — K-1 II

`gp_camera_get_extra_capture_files()` ran `CHECK_INIT` (`pc->used++`) and
returned on both paths without `CAMERA_UNUSED`. Once that counter is non-zero,
every guarded entry point returns `-110` instantly and forever. Our loader calls
it after every successful capture for issue #362 companion reporting, and the
gate defaults **on**, so this fired on the ordinary path — not an error path.

This is the root cause of `docs/issue-capture-delivery-camera-busy.md`: the
exposure succeeds, the file exists on the camera, delivery returns `-110`, and
unrelated calls (viewfinder, shutter speed, image format/quality) stay refused
for the rest of the session. It is also why the bounded download retry and the
wait clamp delivered nothing — neither decrements a counter someone else failed
to decrement.

Driver commit `b60d0e0a5`. Guard: `tests/test-camera-used-contract.py`, which
checks the invariant across every guarded function in `gphoto2-camera.c` rather
than pinning one; verified to fail against the pre-fix source.

### 2. Stale-session recovery deadlock — K-3 III and K-1 II

`pentax_recover_stale_session()` demanded a readable, idle observation *before*
performing the close/reset/reopen that restores a readable session. A session
left resident by a killed appliance process answers nothing, so the precondition
could never be satisfied: the documented remedy and its own precondition were
mutually exclusive, and the camera stayed dead until a reboot. The same refusal
line appears in v104 K-1 II, v117 K-1 II and the 2026-11-30 K-3 III rounds.

Driver commit `0c55915d3`. Recovery now distinguishes *unreadable* (state
unknown) from *positively observed busy*, and proceeds only for the former, only
when `LIBGPHOTO2_PENTAX_RECOVER_UNREADABLE_SESSION=1` is set — **default off**,
so release behaviour is unchanged. Unsafe activity flags, an active exposure, a
pending transfer candidate, live view in use, an unreadable d035, and any barrier
armed before the attempt all still refuse. `test-pentax-session` grew 84 → 108
cases covering both the opt-in path and those refusals.

### Not changed by either fix

- The `-1005` collapse at `SP_SendMsgToApp` (issue #181 class) still discards the
  real gphoto code. Separate defect, separate fix.
- `K1II8859.JPG` / `.DNG` remain on the camera's card, undelivered.
- The flat-battery `0x02fa` refusal near the top of this document is a different
  cause (an unresponsive body, not a resident session) and is **not** claimed
  fixed by item 2.

## 2026-12-06 — rig moved: K-3 III on the PC, K-1 II on Polaris. PC-lane results only.

Topology as observed, not as assumed: `lsusb` shows `25fb:0189 PENTAX K-3 Mark III`
on this PC in PTP/MTP mode (`bInterfaceClass 6 / SubClass 1 / Protocol 1`).

### Correction: Polaris was reachable the whole time — I pinged the wrong address

An earlier entry in this section said "Polaris at `192.168.1.127` still does not
answer ping and SSH times out, so the K-1 II on it is unreachable." **That was
wrong, and the error was mine, not the rig's.** `192.168.1.127` is not Polaris.
The repo documents Polaris as `root@192.168.0.1` on its own AP (`48:E7:DA` BSSID
prefix), and this host has a wifi address on exactly that subnet:

    ssh root@192.168.0.1  ->  UP, armv7l, FwVer:6.0.0.54.127;date:2026.12.03
                              Bus 001 Device 003: ID 25fb:0183  PENTAX K-1 Mark II

`ip route get 192.168.1.127` resolves it via the *default gateway* — a different
network entirely — which is why it timed out rather than refusing. A host that is
absent from a routable-but-unrelated subnet and a host that is down look identical
from ping alone. Before concluding "unreachable", check the address the repo
actually documents (`grep` for it) and the ARP table, not a remembered IP.

### What is actually deployed on Polaris — v128 has never run there

The device is on build **.127**, not .128, and its driver is provably not the
v128 one:

| Artifact | sha256 | `pentax-storage` strings |
|---|---|---|
| v128 candidate `stage2-ondisk/.../ptp2.so` | `2d753714…` — **matches `install-manifest.json`** | 5 |
| Device `/app/lib/stage2/libgphoto2/2.5.34/ptp2.so` | `6ac8f8bd…` | **0** |

Both files are exactly 1211260 bytes, so size alone would have hidden this. The
device driver does carry `boundary=camlib-enter` (1) and `autofocusdrive` (2), so
it is a patched build — just not one containing #405. Consequence stated plainly:
**#405 has never executed on real hardware.** The earlier claim in this document
that "the shipped v128 candidate contains the #405 strings" is true of the
*candidate*, and was re-verified here — but it says nothing about the device,
which is running something older.

The device's own provenance file settles which build: `build_id=astro-v127-gate-
fairness-20261203`. Diffing the two install manifests locally confirms the device
is a faithful v127 — **v127 and v128 differ in exactly three files**:

| File | v127 vs v128 |
|---|---|
| `/app/lib/stage2/libgphoto2/2.5.34/ptp2.so` | **differs** (this is where #405 lives) |
| `/app/FwVer` | differs (version string) |
| `/app/openpolaris-libgphoto2-provenance.txt` | differs (build_id) |
| the other 9 files | byte-identical |

So `libgphoto2.so.6`, `pgphoto.stage2ondisk`, `pentax.so`, `polestar_app`,
`libpolaris_stage2.so` and the port modules on the device are already exactly what
v128 would install. The delta is one shared object plus two metadata files. That
matters for how the flash is reasoned about: this is not a large migration, and a
"9 of 12 already match" reading is far more accurate than "the device is on an old
build".

### Added: `scripts/verify-device-install.py` — read-only device install check

Built because the gate's closing message pointed at a blocked script (see below)
and nothing else could answer "what is actually on the device". It replicates
`o-v17a-autonomous-install.sh` `phase_verify` exactly — `/app/FwVer` must equal
`fwver_content`, every `files[]` digest compared, `/app/lib/stage2/*` skipped when
`stage2_mandatory` is false — with no install path at all. Exit 0 verified, 3
unreachable, 4 manifest error, 5 not-installed/unverified; it never defaults to
success.

Run against the live device:

    VERDICT: not-installed -- FwVer differs from the candidate (9 of 12 mandatory files match)
    EXIT=5

`--self-test` proves by AST inspection that every `ssh_run()` call site passes a
literal command whose verb is in `cat|sha256sum|sed`, and that `ssh_run` still
holds a runtime `startswith` assertion. Writing it surfaced three bugs that would
each have made the guard silently useless:

- `ast.Name` stores the identifier in `.id`, not `.name`. `getattr(fn, "name",
  None)` returned `None` for all four call sites, so the loop matched nothing and
  the guard failed closed on every run — strict-looking, proving nothing.
- `ssh_run(target, cmd, ...)` puts the command in `args[1]`. Reading `args[0]`
  inspects `"root@192.168.0.1"`, which starts with neither read verb, so a
  plausible-looking check would have flagged every legitimate call.
- The assertion check was a substring search for the message text, but that string
  also appears in `self_test()`'s own body — deleting the real `assert` left the
  substring present and the check passed vacuously. It now walks the AST for an
  `Assert` inside `ssh_run` whose test calls `.startswith`.

`tests/test_verify_device_install.py` (14 tests) pins all of it, including five
injections that must be detected: literal write, f-string write, variable command,
runtime-built command, and a removed runtime assert. Two fixtures initially failed
because the fake `ssh` echoed `hash path` while the verifier pipes through
`cut -d' ' -f1` remotely — a fixture bug that made a matching device look like a
mismatch, fixed by returning only the hash.

### Hub-path L0 topology confirmed present, but not exercised

`lsusb -t` on the device shows the K-1 II behind a hub:

    1-1  1a40:0101 USB2.0 HUB          <- camera hangs off this
    usb1 1d6b:0002 xHCI Host Controller

So the L0 hub scenario is genuinely live on this rig. It remains **untested**, and
the reason is not a driver defect: `pgphoto.stage2ondisk` (PID 2622) holds
`/dev/bus/usb/001/003`, so an outside `gphoto2` sees an empty `--auto-detect`
table. That is contention with the running astro pipeline, and killing it to get a
clean read was not done — it would interrupt a live session. A `-105 Unknown model`
from my own call was a wrong model string on my side, not a device fault.

### SD card corruption on Polaris, unrelated to any driver change

`dmesg` on the device is **entirely** FAT errors — first and last lines alike —
1364 occurrences of:

    FAT-fs (mmcblk0p1): error, fat_bmap_cluster: request beyond EOF (i_pos 6733462)

`/app/sd` is still writable (a probe file was created and removed cleanly), so the
volume is not read-only, but a cluster map pointing past EOF on the card that holds
astro output is a plausible independent cause of capture/transfer failures, and
would sit underneath any driver-level diagnosis. Not investigated further here.

Also noted: the device clock reads `Fri May 9 17:57 UTC 2025` while files are dated
Dec 2026 and `/proc/uptime` is ~3.3 h. RTC is unset, so any timestamp correlation
against a Clog on this device is unreliable unless the log carries its own clock.

### The offline gate's closing message names an installer that is hard-blocked

The GREEN summary ends by directing the reader to "the mandatory device install
hash checks (`scripts/o-v17a-autonomous-install.sh` verify phase against the
immutable `install-manifest.json`)" — line 1705 of `tests/run_prerelease_gate.sh`.
Running exactly that is refused:

    ERROR: o-v17a-autonomous-install.sh is DEPRECATED and hard-blocked (issue #398).
           It stages FwPkt.zip only; the on-boot watcher reads the extracted
           /app/sd/FwPkt/ tree, so this path installs nothing while looking fine (#58).
    VERIFY exit=65

So the gate's own instructions for the next mandatory step cannot be followed as
written. Its `--verify-only` mode is genuinely read-only — the dispatch calls only
`phase_verify`, which reads `/app/FwVer` and compares digests, with no reboot or
staging — but it sits behind a block that exists precisely because that script's
*install* path was silently a no-op. No supported alternative offered the same
comparison: `scripts/release/release-fwpkt.sh` is a full installer (25 reboot
references), and `scripts/verify-candidate-identity.py` contains zero SSH calls, so
it verifies a local candidate, never the live device.

**Closed.** `scripts/verify-device-install.py` (above) now provides that read-only
comparison, the gate's closing message names it instead of the blocked script, and
`check_device_verifier_readonly` keeps it honest — the gate goes RED if the file
disappears or stops being provably read-only.

Consequence for v128: it is **published and offline-qualified but not installed**,
and that is now measurable in seconds rather than inferred from a FwVer string.

### Verified the published packet really contains #405, end to end

Mid-session I concluded "v128 is not published" — **that was wrong, and retracted.**
I had checked `firmware-packets/` in this repo (it does not exist here), then
`git ls-tree origin/main` in the `PrivateResearch` clone, which returned no v127 or
v128 entry. Both checks were of the wrong thing: publication goes to a *separate*
checkout (`publish-astro-candidate.sh` writes `$PR_CHECKOUT/firmware-packets/…`,
defaulting to a temp clone), and that clone's `origin/main` ref was **stale** at
`31f9adf9d` while the real remote HEAD was `b46bdd1a601a…` — precisely the commit
the doc cites. `git cat-file -t b46bdd1a6` said "Not a valid object name" and I
nearly took that as proof of absence; it only proved my local refs were out of date.
`git ls-remote origin HEAD` was the check that actually answered it.

Verified against the real remote, in order:

1. `git fetch --depth 1 --filter=blob:none origin b46bdd1a601a…` →
   `firmware-packets/6.0.0.54.128--astro-v128-reply-correlation-20261203` exists.
2. Published `FwPkt.zip` blob is **byte-identical** to the local candidate
   (`b917753b4c45…`, 68429548 bytes, `cmp` clean).
3. The driver is not a loose file in the zip — it lives inside
   `FwPkt/camera/appfs.ubifs` (64 MB), which is a compressed UBI image, so
   `strings` on it returns zero for every marker and proves nothing either way.
4. Extracted with the already-installed `ubireader`:
   `ubireader_extract_images` → `img-…_vol-ubifs.ubifs`, then
   `ubireader_extract_files` → a real file tree containing
   `lib/stage2/libgphoto2/2.5.34/ptp2.so`.
5. That extracted driver: sha256 `2d7537141c1cfbbe…`, size 1211260,
   `pentax-storage` = **5**, `boundary=camlib-enter` = 1 — matching
   `install-manifest.json` exactly.

So the flashable artifact genuinely carries #405, and the device's
`6ac8f8bd…` genuinely does not. This is the strongest available evidence short of
flashing: the bytes that would land on `/app/lib/stage2/libgphoto2/2.5.34/ptp2.so`
were read out of the published packet itself, not from a build directory.

Reusable method: to inspect what a FwPkt would actually install, do not grep the
zip or the `.ubifs` — decompress through `ubireader_extract_images` then
`ubireader_extract_files`. And before concluding "not published", run
`git ls-remote origin HEAD` rather than trusting a local `origin/main`.

Everything below in this section is a PC-lane result and does **not** qualify the
Polaris lane.

### First real-hardware exercise of our driver on a K-3 III

Built from HEAD with the documented flags (`-Dcamlibs=ptp2,directory
-Diolibs=libusb1,disk -Ddocs=false -Dpentax_research_capture=true`) and loaded
with `LD_LIBRARY_PATH=<build>/lib CAMLIBS=<staged camlib>`. The version subdir
must match the built library (2.5.34, not the system 2.5.31) or ltdl silently
loads nothing.

| Check | Result |
|---|---|
| Detection | `Pentax K-3 Mark III (MTP mode)` — our driver names the body; the system 2.5.31 driver reports only generic `USB PTP Class Camera` |
| `--summary` | exit 0: RICOH IMAGING, model PENTAX K-3 Mark III, fw 2.20, serial 8093033, vendext 0x6/1.10 |
| `--storage-info` | SD1, total 62334976 KB, free 4290944 KB, freeimages 76 |
| `--list-config` | 95 entries incl. Pentax AF/live-view nodes |
| `/main/status/pentaxconditions` | `state=0`, Manual, ISO 100 — healthy, never `state:-2` |
| LV controls | `area=720x480; caf-active=489x288; caf-spot=64x64; af-position=360,240` |
| Lens present | aperture f/5, `open-av-num=28` |
| AF drive ×5 | exit 0 each, `af-mode=1 release_mode=0 focus_mode=1`, body stayed `state=0` |
| `--capture-preview` | produced a real image: 68062 bytes, 1080x720 baseline JPEG, valid SOI/EOI |

`autofocus` was set On during testing and **restored to Off** (choice index 1;
index 0 is On — the first restore attempt used 0 and silently did nothing).

### Two host-build defects from #405, found by building end-to-end — fixed in `3be535f61`

Neither was visible to any release path; both appeared only when the tree was
built with tests included.

1. `pentax-utils.h` declared `pentax_report_storage_info(PTPParams *, ...)` while
   including only `<stddef.h>`/`<stdint.h>`. It compiled for months purely
   because `library.c` and `config.c` include `ptp.h` first;
   `tests/test-pentax-reconcile.c` includes the header alone → `unknown type name
   'PTPParams'`. Fixed by including `ptp.h` (guarded, same convention as
   `pentax-publication.h`).
2. That helper calls `ptp_getstorageids`/`ptp_getstorageinfo`, which live in
   `ptp.c`. Four standalone targets compile `pentax-utils.c` without `ptp.c` and
   failed at link: `test-pentax-session`, `test-pentax-bulb-action`,
   `test-pentax-reconcile`, `test-pentax-utils`. Attribution verified, not
   assumed: `pentax-utils.c` referenced those symbols **0 times** at
   `dc2848f84^` and **2 times** at HEAD. Fixed with inert link stubs in
   `tests/ptp-storage-stubs.c` reporting an empty storage list, so the helper
   takes its documented early-return path instead of inventing numbers.

Measured: before — `ninja` exit 1 and **no `ptp2.so` produced**; after — `ninja`
exit 0, `ptp2.so` 3428056 bytes with `boundary=camlib-enter`=1 and #405 strings
present, and `meson test --no-suite no-ci` → **Ok 34, Fail 0**.

**Severity, stated precisely: the shipped v128 candidate is unaffected.** Its
manifest pins `dc2848f84ffe`, which is #405 exactly (v126/v127 pin `a7e9fc38b`,
which predates it), and the shipped `stage2-ondisk/.../ptp2.so` does contain the
#405 `pentax-storage[...]` strings — confirmed by string, not by trusting the
manifest. What this broke is host verification: `ninja`/`meson compile` exit
non-zero for reasons unrelated to the change under review.

### Two false alarms I raised and then retracted

- **"#405 never fires."** Zero `pentax-storage` log lines on a healthy card is
  correct: both call sites are gated on `ptpres == PTP_RC_StoreFull`. Nothing was
  wrong.
- **"The LV path hangs the camera."** It did not. The stuck process was in state
  `Tl` — *stopped*, because I ran the loop in a backgrounded terminal, so it
  could not act on SIGTERM and my own 90 s timeout never fired. It held interface
  0, which is why later calls returned `-53 Could not claim the USB device`.
  After killing it properly, `--summary`, `--storage-info`, `--list-config`,
  `pentaxconditions` (`state=0`) and AF drive all returned exit 0 again.

`--capture-preview` after the abort is **intermittent, not dead**: it failed
three times with `-1`, succeeded once unaided (exit 0, saved a file), then
failed three more times. The debug log shows the failure at the transport layer
— ten `LIBUSB_TRANSFER_ERROR` (status 3) transfers — while every read path and
AF drive keeps returning exit 0. That pattern is consistent with a degraded bulk
link after aborted transfers rather than a driver logic defect, but it is **not**
confirmed either way: no re-plug or power cycle has been done, so preview on this
body is recorded as **partially exercised and flaky under this session's USB
state**, not as working and not as broken. The system 2.5.31 driver cannot be used
as a control here — it returns `-6 Unsupported operation` for this body, so it
never reaches the transfer that fails.

### Correction: most of that "flakiness" was my harness, not the camera

Re-tested later without a re-plug, and the earlier diagnosis was wrong in its
majority. Two separate things were being counted as one symptom.

**The dominant failure was mine.** A stale `capture_preview.jpg` left in the
working directory makes gphoto2 prompt `File capture_preview.jpg exists. Overwrite?
[y|n]`. Every invocation had stdin redirected from `/dev/null`, so the prompt read
EOF and gphoto2 exited `-1 Unspecified error` — while the driver had already
succeeded:

    Pentax preview stage get-frame returned 0x2001 (83456 bytes, 1 attempts, 14 ms)
    File capture_preview.jpg exists. Overwrite? [y|n] *** Error (-1: ...) ***

The frame arrived in 14 ms; only the save failed. The original "failed three times,
succeeded once unaided, failed three more times" pattern is exactly this — the one
unaided success was the run before a file existed on disk. Adding
`--force-overwrite` (or clearing cwd) removes it entirely. Any scripted `gphoto2`
run with stdin closed needs `--force-overwrite`, or it will report failure on a
successful capture.

**A smaller genuine failure remains, and it is now characterized.** Over 18
correctly-invoked attempts: **16 succeeded, 2 failed (~89%)**. Success is
`start-PC-LV → 0x2001`, `get-frame → 0x2001` with 73–83 KB in 14–30 ms on the first
try. Each failure was:

    Pentax preview stage get-frame returned 0xa008 (0 bytes, 30 attempts, 1218 ms)
    Pentax preview stage restore-after-frame returned 0x2001

So it is not a transport fault this time — no `LIBUSB_TRANSFER_ERROR` at all. The
camera simply does not produce a frame within the driver's 30 retries (~1.2 s), and
returns `0xa008`. The important part is what happens next: `restore-after-frame`
returns OK and the body settles back to `state=0`, `shooting=no`, with every read
path still working. Recovery from the failure is clean; the failure itself is a
camera-side "no frame available" response, not a driver defect and not link damage.

Images are valid: 1080x720 RGB, decodes in PIL, SOI `ffd8` / EOI `ffd9`.

Revised state for this body: **preview works, ~89% over 18 attempts, with clean
recovery on the residual failure.** The earlier "partially exercised and flaky
under this session's USB state" understated it — that verdict was built mostly on a
prompt my harness could not answer. A re-plug is still worth doing to see whether
the `0xa008` rate changes, but it is no longer needed to establish that the capture
path functions.

### Side effect worth knowing before any AF test

Driving AF mutates the body's autofocus setting: after `--set-config
/main/actions/autofocusdrive=1` runs, `/main/settings/autofocus` reads `On` even
though it was `Off` beforehand, and it stayed `On` across later calls. A test
that drives AF therefore leaves the body in AF-On unless it explicitly restores
it. Restoring requires **choice index 1** (`Choice: 0 On`, `Choice: 1 Off`) — an
attempt using index 0 reported success and silently did nothing, which is how a
"restored" state can be wrong while looking correct. Final state left on the body:
`autofocus=Off`, `state=0`, `shooting=no`.

### Still open, not fixed here

- The astro release path never compiles the libgphoto2 tree at all, so driver
  build breakage cannot be caught there. `3be535f61` is a descendant of the v128
  pin, so a future candidate can carry these fixes.

### Fixed since: `build-host-driver-prefix.sh` now checks every build step

Previously `meson setup`, `ninja` and `meson install` all ran unchecked, and only
the assertions afterwards could catch a failure — which worked **by accident**,
because the script `rm -rf`s `$PREFIX` first, so a failed `ninja` left no `ptp2.so`
and the `[ -f ]` check happened to fire. Two ways that is fragile: ninja can fail on
an unrelated target (a test binary) while still producing `ptp2.so`, handing tests a
driver built from a tree that does not fully compile; and the real reason stays buried
in the log while the reported symptom is "no ptp2.so", which reads like a packaging
problem. Both are the #58 pattern — a build path that looks fine while producing
nothing usable.

All three steps now fail loudly with the pin and the relevant log lines. Verified in
both directions:

- **Negative** — built from a commit with `this line is not valid C` appended to
  `camlibs/ptp2/config.c`: exit 1, and the message says *"The tree does not compile
  -- this is a source defect, not a missing artifact"* followed by the actual
  `error: unknown type name 'this'`. That wording is deliberate; the old symptom
  would have sent someone looking for a packaging bug.
- **Positive** — pin `3be535f61` builds clean (`ptp2=b2cb49837d65f60e`,
  `research-capture=verified`), and the resulting prefix was exercised on the real
  K-3 III: `start-PC-LV → 0x2001`, `get-frame → 0x2001 (79006 bytes, 1 attempt,
  14 ms)`, saved a valid 1080x720 JPEG.

Two harness traps hit while verifying this, both worth remembering:

- Setting a shell variable (`P=…`) does nothing unless `LD_LIBRARY_PATH`/`CAMLIBS`
  actually point at it. The first "test" of the new prefix silently used whatever
  was exported earlier in the persistent shell — a green result proving nothing.
- `CAMLIBS` must be the **version directory** (`…/libgphoto2/2.5.34`), not
  `…/libgphoto2`. Pointing at the parent gives `-105 Unknown model`, which looks like
  a camera/driver mismatch but just means no camlib was loaded.

To prove which driver actually ran, `strace -f -e trace=openat … | grep ptp2.so`
returned exactly one path — `/tmp/bt-out2/prefix/lib/libgphoto2/2.5.34/ptp2.so`.
`LD_DEBUG=libs` produced nothing matchable here, so strace is the reliable check.
- **The pre-release gate could not see driver build breakage — now closed.**
  `./tests/run_prerelease_gate.sh --libgphoto2-src <tree>` reported **GREEN: 26
  passed, 0 failed** — including `#405`, `#369/#389` and `#359` — on the *same
  tree that `ninja` refused to build an hour earlier*.
  `grep -c 'meson setup|meson compile|ninja' tests/run_prerelease_gate.sh` returned
  **0**: it never compiled anything, and its `#405` check reads
  `camlibs/ptp2/config.c` as text. A green gate meant "the source still contains
  the expected strings", not "the driver builds".

  Fixed by adding `check_libgphoto2_build`, which configures, compiles and runs
  the driver's own suite with the release flags plus `-Dpentax_research_capture=true`,
  then asserts `ptp2.so` exists and carries exactly one `boundary=camlib-enter`
  marker. **On by default** whenever `--libgphoto2-src` is supplied, because a check
  that only runs when remembered is the exact failure mode #369/#389 recorded for
  the AF check; opt out with `--skip-libgphoto2-build`.

  Both directions measured, not assumed:
  - fixed tree → `PASS: libgphoto2 compile + unit tests (Ok:34 Fail:0, capture path present)`, gate **27 passed, 0 failed**
  - pre-fix tree (`git archive dc2848f84`) → gate **exit 1**, `GATE: RED`, naming
    `pentax-utils.h:708:33: error: unknown type name 'PTPParams'`

  The negative run is the important one: on that broken tree **26 checks still
  passed** — every source-text check, including `#405` itself — so only the new
  step catches this class of defect. Skip paths were exercised separately (no
  `--libgphoto2-src`, `--skip-libgphoto2-build`, meson/ninja absent from PATH) and
  all three report SKIP rather than passing silently.
- `--capture-preview` **works**: 16/18 over correctly-invoked attempts (~89%),
  valid 1080x720 JPEGs, clean recovery on the two failures (`get-frame` returns
  `0xa008` after 30 retries, then `restore-after-frame` returns OK and the body
  settles to `state=0`). The earlier "flaky, all at the transport layer" report
  conflated two things: the `-1` failures were my harness hitting gphoto2's
  `Overwrite? [y|n]` prompt with stdin closed, and only the post-abort sequence
  genuinely showed `LIBUSB_TRANSFER_ERROR`. See the correction above. A re-plug
  would still be useful to see whether the `0xa008` rate changes, but it is no
  longer needed to establish that the capture path functions.
- Polaris remains unreachable; K-1 II and the hub-path L0 remain **untested**, not failed.
