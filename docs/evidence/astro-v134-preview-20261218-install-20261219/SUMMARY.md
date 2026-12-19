# Polaris v134 handover · 19 December 2026 UTC

**DEVICE_INSTALLED · physical qualification open.** The Polaris is running v134 with the K-1 II. The K-3 III was on workstation USB. Resume from this file. Do not replay the format or reflash v134 for the next test.

**First priority for the local agent** · Review [a1c0712](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/commit/a1c07120e874adf9231143052a376b3f60b8c301) for the next release. Every one of the 5,051 background `f-number` calls counted after restart failed. Median time was 4.544 seconds. This patch has passed logic tests only. The running v134 has the previous lookup. Five captures produced ten file notifications. The operator saw good results in Astro WebUI. Benro Connect on iPad is still unverified.

## K-3 III field test · 19 December

[Private prerelease](https://github.com/ian-morgan99/PrivateResearch/releases/tag/polaris-6.0.0.54.134-k3iii) · [installation guide](https://github.com/ian-morgan99/PrivateResearch/blob/27d2e94749af84767a594437dd5962d7c169832b/firmware-packets/6.0.0.54.134--astro-v134-preview-20261218/INSTALL.md) · [two USB trials](https://github.com/ian-morgan99/libgphoto2/blob/a326b967630e814d0d5997477720cd38803af0d8/docs/pentax/evidence/2026-12-19/k3iii-usb/SUMMARY.md) · [Benro Connect disconnect review](CLIENT-REVIEW.md).

* No rebuild. PrivateResearch tag polaris-6.0.0.54.134-k3iii resolves to 27d2e94749af84767a594437dd5962d7c169832b. The firmware and kit match the registered v134. [Full package gate](tester-gate.txt) repeated at patcher checkout 3aa73b7 using the exact v134 payload, driver pin and required ARM emulation. All 37 passed. Nested Python had 1,344 passes and 12 skips. The later K-1 II source change remains outside this packet.
* [Twenty release assets](tester-downloads.sha256) matched GitHub digests and the independent private Git fetch. Downloaded all twenty again from the published prerelease. The offline preparation script reproduced both installer directories, the four card roots and 727 kit files including ten FITS indexes. The extracted packet passed all six firmwareInfo entries. The complete archive audit passed 21 checks with zero unknown. The claimed release checks R1/R3/R4/R5 passed in the unpacked layout. R5 needs the unpacked bundle, R4 the standalone Astro ZIP. Keep the exact candidate directory name in both paths.
* The SSH guide separates firmware and kit so a blank provisioned card gets indexes. The normal combined path uses --no-indexes. Pause and resume markers and error propagation were tested on a mock process. The team's earlier live installation used the combined path with indexes already provisioned. Neither new guide was executed against another tester's head. Local raw checks are under out/v134-tester. Duplicate scratch layouts were removed after comparison.
* K-3 III USB FW 2.20 returned ten decodable images across two five-frame trials. The latest at 09:23 UTC took 4.497 s. Matching driver libraries loaded and readbacks were byte-identical within each trial. No additional still or focus drill. The K-3 III on Polaris and Benro Connect on iPad remain open.

## What to do next

1. Preserve the workstation backups. New and old photos can share the name SP_0001. Keep release, session number and hash with each pair. Never use a log sequence number alone after a format.
2. Verify the running release with the keepalive, AP, route, FwVer and both identity checks below. Check for fresh FAT chain errors, failed file reads, changed media or missing hashes before further writes. If a fault recurs, preserve the new evidence first. No additional erase or format is part of this handover.
3. Close the Firefox Astro tab and check power first. Use one **Benro Connect** iPad session with no workstation stream. Record app and iPadOS versions, UTC start and exit, peer and any iOS crash report. Compare 282, 286, 291/292, the 8080 response and JPEG completion times with both device logs. A closed socket alone cannot distinguish user exit, app crash or transport failure.
4. For the next separately registered candidate, retest the first cold open, immediate reopen and a sustained stream. Measure time to the first complete frame, maximum silence, status, declared versus actual lengths and decoded dimensions. Confirm five list sizes, a real change and restoration on each, 282 during startup, and a paired capture only when the body advertises RAW+JPEG. Preserve the existing limits of 5–10 seconds per live-view session and at most 2–3 stills. No focus or lens drive. Compare the same body and exposure before judging the change.
5. The K-3 III needs the same tests **on Polaris** after the physical swap. Check the shutter before capture. Its USB baseline was 25 seconds. Retest the Canon R5 Mark II separately. Neither body is qualified here.

## Where the code lives

Use the existing main checkouts under `/home/ian/Documents/VSCodeProjects`. All evidence paths below are relative to `BenroPolarisPatcher` unless stated.

| Source | Responsibility |
| --- | --- |
| [Patcher e8a8b23](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/commit/e8a8b238a5d61822c9ca90e7d399113c75f21bf2) | **Installed source.** `container/stage2_patch.py` verifies ARM call sites. `container/stage2_loader.c` handles native read ownership, thread-local replies, periodic refresh and stream reopen. `container/stage2_policy.c` and its header implement owner, generation and reset rules. `container/ondisk/camera_usb_supervisor.sh` handles USB arrivals. |
| [Driver 825d999](https://github.com/ian-morgan99/libgphoto2/commit/825d999b67aeb27c33284421a630a9eaacfbf046) | `LibGphoto2/libgphoto2/camlibs/ptp2/{config.c,library.c,ptp.c}`. Driver pin in this packet. Workstation main was `eec9bb08c`. Direct USB used `_baselines/825d999b67aeb27c33284421a630a9eaacfbf046/build`. Gate source was patcher `out/.libgphoto2-v131` at the same pin despite its name. |
| [Patcher e7b797b](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/commit/e7b797ba8a3211af2a6298eeefb583949d7bedd5) | Workstation `scripts/liveview-reliability.py` supports the silence limit. `scripts/canary-probe.py`, `scripts/camera-qualification-round.py` and `scripts/pull-mlog-clog.sh` cover control, checks and collection. Run selected cases only. The full round includes focus. |
| `BenroHardwareValidator/benro-polaris-test-harness` at `9be451bd52ceacf3c62cc55f747320213ec0d123` | ARM ABI, Linux guest, bootstrap and observer. [Version-specific test](arm-guest.py) runs in the patcher without changing the harness. |
| `PrivateResearch` | Restore bytes and verified receipts. The original Benro Android command source is under `openpolaris-research/Benro-Connect/benro-connect-java/sources/com/snoppa/polaris/singleton/PolarisOrderCommunication.java`. `OpenPolaris` was unchanged. Workstation wire tests have no iOS client. |

## Recovery and storage evidence

[Preflight and digest record](preflight.txt) · [installation and paths](installation.txt) · [component registry check](device-identity.txt) · [offline FAT check](fsck.txt).

* Recovery before installation was [v133](https://github.com/ian-morgan99/PrivateResearch/tree/0a7a6ad3526e4c447c8643f9dbee9d03c52c4b96/firmware-packets/6.0.0.54.133--astro-v133-sd-20261218), local `out/astro-v133-sd-20261218/FwPkt.zip`. The receipt SHA-256 matched the packet, starting identity and mandatory hashes passed.
* **Restore for the next flash** is [v134 including both receipt sections](https://github.com/ian-morgan99/PrivateResearch/tree/1ff84e10de012937613e8204c0156b15de487bcb/firmware-packets/6.0.0.54.134--astro-v134-preview-20261218), local `out/astro-v134-preview-20261218`. ZIP SHA-256 `3f960fe65ae9da517a4b38b8224518b2e9cc530944ae5271e4abf80f7ab3b58b`. Independent fetch matched the receipt. Only the receipt, README and status changed from private commit `dcb2c6a81`.
* **Private workstation evidence** is in `out/v134-install-20261219/`. The original DNG (42,841,446 bytes) and JPEG (362,209 bytes) are in `backup/normal/`. Site and keep-awake settings are in `backup/polaris-astro/`. The media, settings and Wi-Fi files passed 19 hash checks. All 26 readable logs passed in `beforelogs/`. See `media.sha256`, `logs133.sha256`, `final-logs.tgz` and `backup-digests.txt`. Keep this private. Raw data, settings and photos are excluded from public Git.
* Two logs were already damaged. The verified Mlog 5 prefix is 5,718,016 of 5,730,404 bytes. The tail was 12,388 bytes short. Camera-roll read 16,384 of 646,691 bytes. Its first cluster 4883 was marked free on two reads. Both have `.partial` suffixes below `beforelogs/`. `older-roll.log` is an earlier generation. `partition-prefix.gz` then `partition-256-384.gz` preserve the boot sector, both FATs and all allocated FAT1 clusters at sampling. This was a live, partial image. The sparse offline check did not test full card capacity.
* Device command 774 ran **once** after the backup and handle check. Mlog 1 lines 35–85 show the unmount, format, partition helper and completion. At +3 s, 775 still returned zero. A later reply confirmed 243,992 MiB free, matching capacity, CID and a writable FAT32 mount. The kernel recorded card removal and a failed status read around re-enumeration, followed by the dirty-volume warning. Repeated reads and the restored file checks passed before staging.
* **The FAT mirror fault recurred before restoring the kit or flashing.** Two mirrored tables were advertised with flags zero. Sector 6 had 15 populated entries and sector 122003 had three, including reserved entries. This matches [17 December](../polaris-sd-recovery-20261217/SUMMARY.md). Never rebuild FAT1 from FAT2. This evidence implicates the head's storage path in the stale mirror. It cannot assign the short primary chains to a specific writer or establish a defective SD card. A complete independent reader test and a controlled stock comparison remain outstanding.
* The one-time indexes and the three original settings passed 15 checks. The official `scripts/release/release-fwpkt.sh` verified all six staged MD5s. Both orderly unmounts reported success with FAT32 byte 65 still 01. Uptime reset from 14,747 to 30 seconds. Mlog 2 lines 27, 1985 and 1988 record v134 and upgrade success. After the kit reboot Mlog 3 line 40 confirms v134. All 13 mandatory checks (12 manifest entries plus active PTP shadow), the launcher, legacy USB and both core copies match. The kit verified 40/40 on the head. All 727 SD files and three restored settings matched. HTTP 8090 returned 200. A synthetic 960×640 field at 83.8°, −5.2° solved at 83.796404°, −5.204324°.

## K-1 II evidence

**Before the flash** · [v133 session 6](v133-session6.txt), collected before erasure. This covers the evening of the [18 December report on #147](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/147#issuecomment-7853577093). The USB supervisor restarted for the arriving camera. C1117 and C1245–46 show successful init and PID 1203 owning 8080. That process was still present before the format. All 445 sent 286 replies were ready and all 437 sent 292 replies reported preview enabled. All 40 logged frame fetches returned 0x2001. None of these proves continuous display on the iPad.

* At 21:07:16–17 C1447–52 showed preview owner 102ba0 holding the camera, with a config admission refusal. M574–77 reported format 0. C5705–09 showed another refusal against config owner 100540 and M3304–07 another format 0 at 21:11:39. The owner site alone cannot identify its key. Two of five format replies were zero. M949–986 records a successful pair including both 773 events.
* The earlier kernel ring contained 894 each of the two TCP pool messages mentioning tdata_disc_grp and tdata_psh_info. These entries have no timestamps. Diagnostics also transfer substantial data. They cannot be attributed to a specific iPad exit.

**After the flash** · [v134 session 3](v134-session3.txt) uses C and M line numbers from the 01:28:06 UTC snapshot, stripping ANSI escapes and NULs. The hardware collection is `out/v134-install-20261219/last/`, with normalized logs in `final/`. Early stream evidence also uses the live Clog file because SD logging lagged by a buffer. Do not add overlapping current and SD counts together.

* 48/48 sent 286 replies were ready. All nine 282 replies returned format 3. All 42 instrumented imageformat reads returned success, with as much as 3,812 ms waiting. During a live open C4565 waited 2,706 ms and needed 3 ms inside the call. M2564 returned format 3. This is direct evidence of a successful reply after contention beyond the former one-second budget. A longer block can still exceed the new budget.
* [Stream timings and independent JPEG checks](v134-preview.txt). All nine complete wire JPEGs decoded as 720×480, matching declared lengths. 84/84 logged camera fetches returned 0x2001 across all clients. The snapshots count camera work and network delivery separately. The final pre-transfer kernel sample had zero tdata_psh_info exhaustion messages.
* The first two HTTP opens used a five-second window each to keep the consecutive session within ten seconds. The first returned 335 bytes of HTTP 200 headers with no image. That is a five-second timeout. A six-second outcome cannot be inferred. The second delivered two frames, first at 2.965 s. The separate ten-second test delivered three at 5.498, 7.497 and 9.493 s. A fourth open starting with preview off used one controller to request 286, 292, 282 and the five lists during startup. It delivered four frames beginning at 2.947 s and restored preview off. The iPad path remains open.
* **Primary diagnostic** · C1431–39 show a failed 5,031 ms f-number call before live view starts and C1658 onward covers the sustained open. The early extract includes a trailing record at C1 before termination. Its 74 calls to f-number **all failed**, taking 4,323–5,337 ms each. Entry waits were 0–1 ms. C815 lists /main/capturesettings/aperture. No corresponding f-number widget appears in the startup inventory. Direct 275 reads using aperture succeeded. The five-second block is inside the stock camera call. The exact time spent below that boundary remains unmeasured.

### Settings and capture

The controller in Mlog as App[3] changed shutter to index 15 and ISO to 6400 while the workstation gate was running. It also issued focus commands and captured SP_0001. Client number does not identify a platform. Our workstation sent no focus commands. M1535–1551 and C2844–52 show an external mod 0 autofocus request, Pentax InitiateCapture response 0xa004, then ret -1 after 12.329 s. See the driver pin's config.c around 12910. Preserve this as an independent failure for a supervised direct test. Do not infer a Nikon error definition for Pentax or equate manual-drive ACKs with physical focus.

[Control readback transcript](transcript.txt) · Workstation WBS-04.4 only. The runner reports UNKNOWN on matched list responses until Clog is checked. Every write and restore below returned 0. All five restored labels were confirmed again together. Some intermediate queries returned old cached values while Clog recorded eight refusals against another config owner. The adjacent f-number failures are strong evidence of contention. The owner key is not independently logged on each refusal.

| Control | List size | Observed change and restore | Clog set / restore | Mlog ACKs | Refused reads |
| --- | ---: | --- | --- | --- | ---: |
| ISO | 12 | 6400 → 3200 → 6400 | 5340 / 5389 | 3008 / 3033 | 0 |
| EV | 31 | 0 → +0.3 → 0 | 5457 / 5544 | 3058 / 3084 | 0 |
| White balance | 18 | auto → multi-auto → auto | 5617 / 5694 | 3105 / 3135 | 2 |
| Aperture | 22 | f/1.4 → f/1.6 → f/1.4 | 5758 / 5845 | 3158 / 3213 | 2 |
| Shutter | 56 | 1 s → 0.8 s → 1 s | 5949 / 5990 | 3248 / 3325 | 4 |

* C5639 and C5806 show fresh WB and aperture activity after stale replies. C5976 reads 0.8 s. C6079, C6146, C6168, C6209 and C6237 show the final settings. The old WB and aperture labels persisted for about five seconds and shutter for about six. For future runs, read until the value changes and check Clog for fallback. Never send a bare SET to query a value.
* [One workstation canary](canary-shot.txt) · [live gate](canary-gate.txt). Startup C435 confirmed Manual, no Bulb timer and 0.5 s. The intervening app change to one second was confirmed by EXIF before the gated shot. The gate's own separate exposure-mode query reported USB busy. Use the existing owner for mode evidence. A cached status field of photoFormat 2 alone did not determine the file count.
* App[3] M2249–2283 and C4474–4503 produced SP_0001 (51,730,664-byte DNG and 303,414-byte JPEG). The gate M2839–2870 and C5076–5105 produced SP_0002 (51,078,890 and 303,210 bytes). Both saw a 264 lifecycle, two 773 events, both files read back and normal camera-copy deletion. Both JPEGs decoded at 1920×1280 with ISO 6400, f/1.4 and one second. The extra-capture advisory at C4476 and C5078 precedes retrieval. It does not prove a lost companion.
* **Two further issues** · C2283 and C4454 record 0.000000 for 00-01 despite one-second EXIF. Investigate stock updateCaptureInfo at 1df94 before changing timing. Also, state 4 precedes ARG_CAPTURE_IMAGE return by 6.006 and 6.003 s respectively. For SP_0002 C5083–84 bracket the delay before file transfer. C5095 reports roughly 479 ms to retrieve both files into memory. Trace capture_generic, countOfCaptureImage, wait_and_handle_event and the actual event codes before reducing a timeout. A missing late RAW companion is a serious regression risk.

## Final session and Benro Connect

[Extended SD counts and selected records](last-session.txt) · [counter](session-counts.py) · [capture overlap](during-capture.txt) · [rotation and shutdown](rotation-stop.txt). Use the private 08:43 pull under `out/v134-install-20261219/last-session-logs/`. Its records overlap the earlier samples. Device and workstation clocks differed by about four seconds at shutdown. Use the device times for Mlog to Clog deltas.

* C1 precedes C2 Terminated. Starting at the first subsequent loader init C4 through C14752, **5,051 of 5,051 f-number reads failed**. Wait was at most 1 ms. Call times were 4,315–5,337 ms, totalling 22,868.424 seconds of call time. This sum does not measure CPU usage or continuous preview. All 577 imageformat reads and 193 camera frame fetches succeeded. These are device results, with no indication of how many frames a client displayed.
* App[3] started the eight-second SP_0003 exposure at 01:34:07.169. The workstation's App[46] format request reached M4837–38 at 01:34:10.652. C8502 first saw it at 01:34:26.987, **16.335 s later**. C8513 reports 0 ms waiting and 4 ms inside the call. M4874 returned format 3 after the 13 s probe timeout. This delay preceded the loader read. Check IPC intake during capture separately from the aperture fix. Ready and preview-on alone cannot prove idle. For a future test, time the request against capture state 4 and both file notifications. Avoid automatic shutter retries.
* M5014 to M5062/5067 recorded SP_0004. At 08:42:08 M45399–45402 show preview enabled again. M45637 to M45667/45672 and C14691 to C14745 show SP_0005 delivered both files in 16.22 s, including another 6.006 s between state 4 and capture return. C14748–52 show camera frames resumed. Across this sample five requests generated ten 773 events. Only SP_0002 was the workstation shot. The last three pairs have no full independent backup verification here.
* The operator identified Astro WebUI. Firefox held a connection to 8080. The final workstation query on that session returned ready, preview on, format 3 and all five lists. The workstation then sent preview off, acknowledged at 08:43:40.185 device time with 292 confirming off. Firefox still held the socket at 08:45. No browser process was killed. The workstation keepalive was stopped. The last 778 was 17% on the **gimbal**, produced by GimbalUartRxMsgProcTask. Camera charge was not measured on Polaris.
* Shared path evidence comes from `container/astro/webui/app.js` lines 517–570 (291 and 8080 MJPEG with a 12 s guard) and `container/astro/polaris-httpd.c` around 4275–4300 (control relay to 9090). Under the private Android source root `com/snoppa`, see `application/singleton/AppGlobalDataMgr.java` 74–76, `polaris/activity/MainActivity.java` 3895–3905 for non-HDMI preview and `polaris/singleton/PolarisOrderCommunication.java` 588, 1072, 1117–1121 and 1225 for 264, 286, 291/292 and 282. The same head-side controls and `/?action=stream` should benefit both clients. The iOS implementation, decoder, timeout and reconnect behavior remain unverified.
* The later kernel sample contained 936 “No more free tdata_psh_info” and 935 “Out of tdata_disc_grp” lines. Large SSH reads and browser activity both occurred during the interval. The ring lacks timestamps. For the iPad trial keep the mandated keepalive, record before and after counts and defer bulk log pulls until after the test. Do not infer a crash cause from this counter.

## Storage after the captures

[Second read-only FAT analysis](sd-after.txt). The initial 384 MiB sample was extended to 416 MiB to cover all then allocated clusters. The live sparse image is non-atomic. A later read differed in 35 sampled entries. FAT1 had 11,709 populated slots including reserved entries, FAT2 only three. The 768-file check found no new short or free-cluster chains. It still exited 1 with boot sector, label and mirror differences. This is neither a clean filesystem result nor a capacity test. The first two new pairs in `media134/` matched on-device hashes and FAT1 reconstruction, recorded in `both134.sha256`. The original pre-format pair remains separate.

For #401, PID 459 first held fd 3 on inode 31 at 2,063, 3,174 and 4,555 lines. On the same boot it held fd 4 on inode 849 matching the visible file at 5,343 and 5,722 lines. See `container/astro/camera-death-watch.sh` for the 4,000-line retention argument and `container/astro/polaris-logwatch.c` lines 100 and 189 for replacement after twice the retention count. The recorder followed a replacement and continued writing. That observation leaves the separate FAT mirror problem open.

## Follow-up source and regression evidence

[Change a1c0712](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/commit/a1c07120e874adf9231143052a376b3f60b8c301) · [ARM path replay](aperture-replay.txt) · [failure on previous loader](regression-before.txt) · [host after](new-admission.txt) · [ARM compile](new-compile.txt) · [ARM guest after](arm-unit.txt) · [offline gate](followup-gate.txt).

* In the registered `pgphoto.stage2ondisk`, `updateCameraInfos` calls the periodic lookup at 0x1d48c. The default final key is 8. Some vendors use 7. `getCameraConfigInfoAndUpdate` resolves the name and invokes command 29 at 0x1e3f4. The comparisons at 0x1d624 and 0x1d630 accept both keys. The table at 0x1dfdc/0x1dfe0 routes both to 0x1e1b8 in `updateCaptureInfo`. The fifth publication at 0x1d728 serves 275. The [replay](aperture-replay.py) runs the packaged ARM code with a simulated missing widget. Real latency comes from Clog.
* `container/stage2_loader.c` in `read_camera_info` uses key 7 only for the K-1 II periodic key 8 when the initialized camera matches the paced session. It covers initial and paced sweeps. Explicit reads, writes, K-3 III, Canon and the driver pin stay unchanged. `container/test_stage2_native_admission.c` covers both keys, rotation, explicit calls and detach. Before accepting the next build require successful periodic aperture values, disappearance of repeated f-number failures and fewer stale lists, then compare first-frame timings.
* The installed v134 live gate passed 32 checks. The nested deterministic run passed 38 with three skips. The USB supervisor test also passed separately, but its reused-address fixture could publish before the grace window closed. An absent restart file led to shell exit 2 interpreted as a skip. `container/test_camera_usb_supervisor.sh` now waits for the actual log marker and fails with exit 1 on a missing restart. Production supervisor unchanged.
* Follow-up offline gate passed 28, failed zero and skipped packaged ARM emulation because there is no new packet. Nested results were 1,344 Python passes with 12 skips and 39 deterministic passes with two packaging input skips (`test_polaris_pentax_build_package.sh`, `test_source_input.sh`). The attached Cortex-A7 unit test runs the new adapter with a fake camera. No physical claim for this change.
* [K-3 III USB](k3-usb.txt) at the package driver pin returned five decoded 1080×720 frames in 7.020 s and cleaned up. Before and after state matched with PC live view off. Manual 25 s, ISO 100, f/5, RAW to internal RAM. No K-3 III shutter or focus test. There is no Polaris Clog for direct USB.
* [Packaged ARM startup](arm-results.json) used the two extracted roots. The v115 evaluator initially rejected 71 slots. The [isolated profile](arm-guest.py) checks actual trampoline destinations and runtime counts of 68 for v133 and 71 for v134. Both minimal and legacy profiles passed the expected no-camera boundary, IPC, HTTP listener and shutdown checks. Missing legacy I/O gave -2 and adding the legacy providers reached -105 without a camera. No edits to the harness or its baseline.

### Reproduce from the patcher root

The private extracted builds, pinned harness bundle, Docker and ARM tools must be present. Use new output directories each run. These commands exercise local files only.

```sh
a=docs/evidence/astro-v134-preview-20261218-install-20261219
h=../BenroHardwareValidator/benro-polaris-test-harness
w=out/pentax-v134/harness
r=out/v134-install-20261219
run=$(date -u +%Y%m%dT%H%M%SZ)
python3 "$a/session-counts.py" "$r/last-session-logs" | diff -u "$a/last-session.txt" -
bash container/test_stage2_native_admission.sh
bash container/test_stage2_loader_compile.sh
python3 "$a/aperture-replay.py" "$w/134/rootfs/439943166/ubifs/app/lib/stage2"
PATH="$h/.venv/bin:$PATH" PYTHONPATH="$h/src" python3 "$a/arm-guest.py" "$(realpath "$h")" "$(realpath "$w")" "$PWD/$w/guest-$run"
bash "$a/arm-unit.sh" "$h/build/arm-system-28/bundle" "$r/unit-$run"
./tests/run_prerelease_gate.sh
```

For live identity follow AGENTS.md and the debugging skill first. Arm the workstation keepalive, wait for ssh-up, verify the Polaris BSSID, Wi-Fi route and /app/FwVer. Then run the following with the installed build directory. Collect the current session with `scripts/pull-mlog-clog.sh` and retain both live buffers. Confirm the session number before using 000003 again.

```sh
c=out/astro-v134-preview-20261218
scripts/verify-installed-build.sh "$c"
python3 scripts/verify-device-install.py --build-dir "$c"
python3 scripts/device-identity.py
```

For the next release use the [previous package record](../astro-v134-preview-20261218/SUMMARY.md) and the release orchestrator skill. After review, check for the next free version, run `scripts/build-doctor.sh` then `scripts/build-astro.sh --version N --summary FILE` on a clean pin. Register new hashes, run the package gate, publish and independently verify the private archive. Verify v134 rollback against its receipt and recheck storage and power before any new deployment. Use only the documented installer. Never overwrite v134.
