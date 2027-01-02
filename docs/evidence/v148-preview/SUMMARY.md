# Astro v148 fine speed preview

Build `astro-v148-preview-20270102` uses patcher `5a9b203a5a0632bbcfd77e9bb3a1432168af35f1` and libgphoto2 `bb692aaf1c8be280c4ed03e41a76f3c3f6664c22`. The [registry](../../FWPKT-PROVENANCE-CONTRACT.md) records the exact packet.

## Scope and open issues

The 2 January comment on [#240](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/240) requests a gated speed setter. This build covers preview only. The Astro switch loads the preview on demand. The screen estimates per-axis rates from orientation telemetry and projects changes. These values cannot establish the commanded tracking speed. The HTTP handler in `container/astro/polaris-httpd.c` reports motion disabled and rejects writes. Keep #240 open. No motor adjustment or motor test.

The [firmware comparison](diff.txt) shows only FwVer and provenance changes among the 12 manifest files. All eight tracked camera components match v147. The companion kit changes polaris-httpd, its manifest, VERSION and licence notice. This release makes no claim on #422 Live View demand and battery use, #363 receiver crashes, or camera settings #425–427. The K-1 II timed Bulb failure on v147 remains open. Neither Pentax body nor Canon R5 Mark II is qualified by these workstation checks.

## Verification

A clean clone of the release commit isolated the untracked recursive heuristic test in the shared checkout. No gate or test registration was weakened. The [offline gate](offline.txt) passed 23 checks with seven unavailable prerequisites. The [builder gate](shared-camera-gate.txt) passed 34 with four skips. See the [browser](browser.txt), [focused tests](astro-test-transcript.txt), [ARM execution](arm.txt) and [extracted payload](verify.txt) results. All six firmwareInfo entries verified. All 21 artifact checks passed.

## Recovery and installation

The previous release is `out/astro-v147-sky-20270101/FwPkt.zip`. [Restore digests](verify.txt) matched its receipt. All 13 installed v147 checks and ten index hashes passed before contact was lost. Repeat identity and recovery checks on reconnection. Use the committed installer with the #421 grace period, verify the reboot and kit, and restore 2.4 GHz after staging on 5 GHz. Verify the default-off UI and run the conditional camera canary. A skipped or failed probe does not establish capture.

## Private publication

[Complete gate](complete-gate.txt) passed 38 checks with zero failures or skips. The package rerun used the same ZIP with stock, v147, registry and ARM harness present. The [17 remote files](downloads.txt) at PrivateResearch commit `69902159398d12f9e31945c8649cb310350b9d06` matched the publication checkout. All six downloads matched, and [readback](readback.txt) passed 21 archive checks and six firmwareInfo entries. No device qualification claimed.

## Wake on 2 January

A 12 second discovery window sometimes missed the head. Keeping the same bluetoothctl session scanning for 20 seconds, issuing connect and starting the saved profile two seconds later succeeded. Verified BSSID ending 73, 2452 MHz, wlp8s0 and FwVer v147 before Force Awake. On recheck the flag had cleared. Reapplied and verified after 90 seconds. The head reported 16% at 10.49 V via GimbalUartRxMsgProcTask at 09:52:16. Raw ChargeState 1 persisted through overnight discharge.
