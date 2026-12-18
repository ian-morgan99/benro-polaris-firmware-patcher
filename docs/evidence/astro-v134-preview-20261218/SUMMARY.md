# Pentax v134 handover · 18 December 2026

**Package tested on the workstation. v133 remains the last verified installation.** No new shots, focus commands, live sessions, SD changes or install. Wake preflight ended ASLEEP. The 15:45 and 15:51 UTC rescans found neither the Polaris AP nor a Pentax USB body. Never use the home router at the shared address.

## Why the stream and format query need separate tests

- [v133 K-1 II trial and paired Clog/Mlog lines](../v133-sd-camera/HANDOVER.md). C5 1303–1312 and M5 513–515, 542–543 cover three opens while preview stayed enabled. With one control session and no 282 query, the wire carried one complete JPEG at 7.746 s, a 403 after 12 ms, then one JPEG at 5.381 s. The two files decoded. The [new continuity test](wire-result.txt) rejects all three recorded eight-second responses. Two single deliveries cannot show a stable stream. Late first frames also shorten the remaining observation window.
- Earlier session 71 had an independent failure. M1345 requested format 282, C1698–1699 refused at the shared config site, M1368–1371 reported 0 and missing JPEG, then M1626 returned 3. C1705–1718 reached 3,904 ms of **elapsed** ownership. The remaining wait at M1345 is unknown. M1373/1391/1400/1408/1415 returned lists including EV. M1423 records a socket error and C1791–1797 successful fetches and broken pipes. These events lack a matched iOS crash report or wire capture. They do not identify the failed client.
- Settings are a regression target. Preserve the 20 acknowledged session 69 writes and require independent readback and restoration on hardware. Keep the 00-01 shutter parsing to zero at M1395–1398 open. K-3 III last [head evidence for 268](../k3iii-v122-live-20261130/SUMMARY.md) predates v134. Direct USB performance cannot close that failure.

## What changed in [e8a8b238](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/commit/e8a8b238a5d61822c9ca90e7d399113c75f21bf2)

| Site in the pinned pgphoto | Change | Remaining limit |
|---|---|---|
| deal_camera_control_handler 1004e0 clears 2,260 bytes at 100534 before wait 10053c. It releases at 100658 and publishes a pointer at 1006e0. | stage2_loader.c handle_camera_command acquires before clear and keeps the claim across nested release. Successful command 29 from 1e3f4 gets a thread-local copy before outer release. A generation or owner change rejects that result. | Covers the audited read caller only. Confirm loaded paths, generation and model on each body. |
| getCameraImageFormat 21698 reads key 9. On failure 216a8 skips imageFormat at 216b8. | Only the imageformat read gets up to 2,500 two-ms polls instead of 500. Explicit settings calls keep their own budgets. No saved result is substituted. | This adds possible latency. The stock getWidgetsName at 10008c can rename a missing widget to imagequality. That fallback keeps its previous budget. Verify the actual key in Clog. |
| updateCameraPreview at 1da74 calls updateCameraInfos on the producer. Each periodic pass previously called 1d48c for five reads in series. | read_camera_info admits no read on the first active sweep, then rotates ISO, WB, shutter, EV and aperture with a two-second minimum interval after completion. A recent poll, caller and update flag scope this behavior. Explicit reads bypass the rotation. | A slow admitted read can still block frames. Dial changes can take a full rotation to appear. The existing preview interval and backoff remain in force. |
| Live GET at 1076cc calls check_client_status. Its recent-frame test refuses a timestamp aged 1–999 ms. | stream_status lets one blocked live GET recheck after 1.01 s against the same generation. Both checks use the original routine. Snapshots keep the stock behavior. | A refreshed timestamp can still refuse. This tests timestamp age, not socket liveness. No guarantee of first-frame speed or iOS stability. |
| stage2_policy.c stage2_camera_claim, release and gate_reset | Serialize owner, depth, busy and lease updates across cameras. A waiting request balances its own counts across reset. The [old policy fails](reset-before.txt) the new reset test. | Shared code reaches other models. Require real Canon regression. The reset test demonstrates a race, not its frequency on the head. |

The reply, rotation and live GET changes are scoped to an initialized K-1 II or K-3 III. [Model tests](native-admission.txt) exercise both. [Manifest comparison](manifest.txt) matches all twelve manifest files to extracted appfs and confines the change in pgphoto to three 12-byte entries. The additional launcher at /app/bin/pgphoto has SHA-256 `4c57c8619d1c75f25075001b9b8ec283c5416d8bcd6425d50a96240cb01b3d47`, as in v133. The camera libraries, supervisor and polestar_app match. Preserve v133 recorder, Wi-Fi and SD precautions. No filesystem repair or new driver claim.

## Reproduction

[ARM results](replay.txt) come from the actual packaged pgphoto and Stage-2 binaries with pinned hashes. Unicorn runs the patched branches, getWidgetsName, getConfigName, getCameraImageFormat, inner wait/release, response copy and stream status code. The script supplies the initialized model selector, OS calls, widget availability, cb_arg_run response, contention and time. These are simulated inputs. It neither drives PTP nor measures real latency. At 3,904 simulated ms of remaining contention v133 returned 0 after 1,000 ms for both RAW+JPEG and JPEG. v134 returned 3 and 1 respectively. With 6,000 ms of contention v134 still returned 0 after 5,000 ms and preserved the other caller's data. The 254 ms reconnect passed after one recheck only if the timestamp stopped updating in this fixture.

Run from the patcher root with Python, Unicorn and pyelftools. The final replay uses the private raw recordings, emulates preview control, and tests the workstation probe separately from the candidate.

```sh
n=docs/evidence/astro-v134-preview-20261218
python3 "$n/replay.py" out/astro-v133-sd-20261218/stage2-ondisk/ondisk --v133
python3 "$n/replay.py" out/astro-v134-preview-20261218/stage2-ondisk/ondisk
python3 "$n/wire-replay.py" out/v133-checks/wire133 out/pentax-v134/wire-report.json
python3 -m pytest -q tests/test_liveview_reliability_counter.py
```

The [independent rebuild](rebuilt.txt) used [this recipe](rebuild.sh) in the workstation patcher container. Bind the extracted stock appfs as /src and v134 stage2-ondisk as /built, both read-only, with writable scratch /work and /tmp. Both changed binaries compared identical. The overlap check found zero collisions with 108 protected ranges.

## Release and recovery

**REMOTE_VERIFIED · installation and hardware qualification pending**. [Private release and guides at dcb2c6a81](https://github.com/ian-morgan99/PrivateResearch/tree/dcb2c6a81f674b7364c46469bb2943d59907d556/firmware-packets/6.0.0.54.134--astro-v134-preview-20261218). The [registry](../../FWPKT-PROVENANCE-CONTRACT.md) links both commits. The generated RELEASE-IDENTITY lists no validation focus or limits because the summary used an unrecognized not_proven field. Use the published CHANGELOG and this matrix for limits. Leave the registered bytes intact. For the next build supply known_limits and validation_focus in the change summary.

- Workstation build `out/astro-v134-preview-20261218`, driver 825d999b67aeb27c33284421a630a9eaacfbf046, stock ZIP SHA-256 f980fe5245a1f85b58d0c2db523402d1af72ddfff782acba99a4eadfdca54d2f. [Gate](shared-camera-gate.txt) 37/0/0. [Nested counts and skips](checks.txt) include two missing standalone input fixtures, 12 pytest skips and three Astro skips. The optional sustained-delivery probe was added on the workstation after packaging. [21 probe tests](probe-test.txt) cover it separately.
- Fetched the [remote main commit](rev.txt) with a second Git object store. Exported [17 files](tree.txt) and compared all bytes to the publication checkout, then checked [all six archive digests](downloads.txt) against INSTALL and compared with local originals. Extracted firmware matches the build tree. [Local audit](local-audit.txt) and [remote audit](audit.txt) each passed 21 checks. Six firmwareInfo entries verified. [Combined SD and paired kit check](paired.txt) covers 723 combined files, all 727 kit files and ten index digests. Re-run `python3 paired.py DIRECTORY` on the exported directory.
- Recovery baseline `out/astro-v133-sd-20261218/FwPkt.zip` matched the firmware receipt, SHA-256 a537d8c245e6fa586cfec4d54725aa383beb687a0e5e815884cd8cac08bde1bc. [Private restore copy and kit](https://github.com/ian-morgan99/PrivateResearch/tree/0a7a6ad3526e4c447c8643f9dbee9d03c52c4b96/firmware-packets/6.0.0.54.133--astro-v133-sd-20261218). Reverify the actual installed version and hashes before deployment. No receipt exception carried over.

## Next physical window

1. Power up Polaris and the K-1 II. Confirm 9090 keepalive, actual Polaris AP, Wi-Fi route, FwVer, installed hashes, matching restore receipt and currently loaded camera modules. Preserve Clog, Mlog, dmesg and SD state. Stop on a new filesystem error. Follow [the supported installer](../../FIRMWARE-INSTALL-PROCESS.md) for an authorized deployment, using `scripts/release/release-fwpkt.sh out/astro-v134-preview-20261218`. Verify reboot, 13 firmware hashes, loaded core and module paths, both receipts and kit. No manual file replacement or format.
2. With one client and the body ready, log 286, 282, list 268 and the other exposure lists before preview and during startup. Pair Clog read key, generation, wait_ms and call_ms with Mlog request, format reply, list sizes and indices. Check readback and restore settings. For any 0 format record whether imageformat was attempted, refused or failed below the gate. Distinguish a fallback to imagequality. A refused format query must not become an invented value.
3. Recheck two immediate stream opens with the original zero gap. Separately use one 10 s sustained session. The four-second silence threshold below is a proposed diagnostic budget of two normal preview intervals. This may fail during existing backoff. Store raw images privately. Use fresh output names on repeat. The test keeps its control socket open and restores the initial preview state. Check that state separately if a connection drops.

```sh
python3 scripts/liveview-reliability.py --trials 2 --per-trial 8 --settle 0 --gap 0 --max-first 6 --wire-dir out/v134-opens --json out/v134-opens.json
python3 scripts/liveview-reliability.py --trials 1 --per-trial 10 --settle 0 --max-first 6 --max-frame-gap 4 --wire-dir out/v134-flow --json out/v134-flow.json
python3 docs/evidence/v133-sd-camera/analyse.py out/v134-flow
```

4. If mode, current shutter and output count are verified, take one canary. For RAW+JPEG use `./tests/run_prerelease_gate.sh --canary --expected-files 2 --expected-build-dir out/astro-v134-preview-20261218`. Use 1 for a single file. Check 264 lifecycle, distinct 773 events, expected files on SD and the normal transfer/deletion outcome. Stop on failure. No focus drive. Keep series to 2–3 shots at most.
5. Run Benro Connect alone on the iPad. Match wall time, app version, peer and any .ips to both logs. Compare first frame, longest silence and end of stream with workstation results, separating an app exit from a closed socket. Repeat 268, format, settings, live view and capture on a K-3 III mounted on Polaris. Canon R5 Mark II needs its own controls, capture and preview regression. All three camera rows and iOS remain open. For #401 check the same recorder inode and visible lines after actual rotation past 8,000 lines.
