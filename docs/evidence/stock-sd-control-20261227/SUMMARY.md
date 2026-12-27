# Stock SD control, 27 December 2026

**Reproduced stale FAT mirroring on original 4.0.0.32 after an in-device format.** Only four Benro logs existed at both stock checkpoints. No short primary chain, cross-link, orphan or new storage error appeared in that interval. The earlier unreadable files remain a separate open question. No conclusion about physical media health.

[Trace and table digests](observations.txt) · [FAT entries and geometry](stock-fat.txt) · [previous kernel replay](../polaris-sd-recurrence-20261217/kernel-replay.txt)

## Hardware run

- Reconnected at 95% gimbal charge. After stopping diagnostic writers and syncing, all 762 v141 file chains matched. Verified 738 static files and 24 log snapshots against workstation copies. The earlier 23 cluster errors were historical in that boot. The first attempted preflight stopped when the kernel buffer rotated. Verified a continuous overlap and checked the new suffix for storage errors before staging.
- Verified v141, the exact return ZIP, both gates and stock image. Used the paired release installer. Uptime went from 3195 to 47 seconds. Stock matched all seven files, with custom runtime paths absent. The wire 780 software string still reported 6.0.0.54. Use the running FwVer and hashes. Linux reported 4.9.37 #59.
- Rechecked the card identity, 738 static files and 28 logs including four new ones. Preview was off and the K-1 II was idle. Sent one Polaris format request. Mlog lines 60, 82 and 135 in the saved native log confirm unmount, successful format and successful remount script. A transient status 0 three seconds after completion cleared without repeating the request.
- Read both full 121,997-sector FATs after sync from the mounted partition. BPB offsets 16 and 40 specify two tables and enabled mirroring. Compared 28-bit entries and hashed the complete bytes. Walked the primary directory tree at 16 KiB per cluster. The first reading was after creation of the standard directories and logs. No initial equality is assumed.

| Checkpoint | Files | Nonzero FAT 1 | Nonzero FAT 2 | Differences |
|---|---:|---:|---:|---:|
| Stock logs alone | 4 | 16 | 3 | 13 |
| After status traffic | 4 | 18 | 3 | 15 |
| After restoring data | 28 | 11,317 | 3 | 11,314 |

FAT 1 extended 13 → 16 → 17. FAT 2 stayed byte-identical with only entries 0–2 populated. This agrees with the prior kernel replay. A separate reader after shutdown would test persistence. Never use the stale copy as the repair source.

OpenPolaris KeepAliveKt completed 60/60 samples alongside the standard keepalive, median 8 ms. The app-style burst received 12/18 usable responses twice. Stock reported a ready K-1 II but the five parameter queries and 823 timed out. Clog recorded configuration failures including ISO and shutter. No physical Benro Connect client, exposure, lens drive or camera qualification. Traffic coincided with log growth. It does not establish the trigger.

Private workstation evidence is under out/stock-control-20261227/resume. The native/system/log folder holds stock snapshots. Original photos and settings are under out/v141-work/restore. The consumer draft is out/Benro-Polaris-stock-SD-report.txt.

## Return completed

Both v141 and kit receipts show installed-verified. The firmware reboot reduced uptime from 459 to 38 seconds. After the kit reboot, uptime was 21.74 seconds, port 8090 responded and both build IDs matched. All 715 staged kit files and 13 mandatory runtime hashes passed. Both core paths matched and pgphoto mapped the Stage-2 core. The 24 restored files including three DNG/JPEG pairs, settings and indexes matched SHA-256 again. Historical logs remain in workstation backups.

The K-1 II reported ready. Preview was stopped and the HTTP endpoint still reported a locked 20-second Bulb timer. No capture canary was run. This is a verified installation with capture qualification pending.

The first non-atomic return scan saw a two-cluster Mlog chain before reading a 54,482-byte directory entry. Two subsequent scans showed four clusters. Camera-roll had two clusters while its directory still showed 367 bytes. Readback returned all 54,482 and 30,507 bytes respectively. The last scan had 754 files with matching chain lengths, no unreferenced clusters and no kernel FAT errors. FAT 2 still contained three nonzero entries. On a suspected recurrence, bracket the directory and FAT reads, recheck after sync and compare actual readable bytes before declaring a persistent short chain.

[Benro support draft](benro-support.txt) includes enough compact data to reconstruct both full tables at both stock checkpoints. All four hashes were checked from those entries. No report was sent.

## Earlier preflight and run instructions

[Selected observations](preflight.txt) and [stock gate](stock-gate.txt). Installer source 0b3d21f31824d20dd1679a7ea970ab9c3c661625. Only the workstation installer and tests changed. The control switches from v141 to the original application image, deliberately losing Stage-2 and Astro. Kernel, rootfs, config and both gimbal images match. No library change. No stock support assumption for any camera. No live transition in either direction has yet been verified using this installer profile.

## Safety and recovery

- The GimbalUartRxMsgProcTask producer reports 95% down to 10% while ChargeState stays at 1. During the session it reported 22% at 10.57 V then 17% at 10.51 V. This is gimbal power. Confirm a reliable supply and recheck the trend. Do not infer charging from the numeric flag. The session keepalive stopped at 11:16:46 UTC.
- Outgoing restore source out/astro-v141-k1ii-timing-20261227/FwPkt.zip matches receipt SHA-256 d1358dd60d8516d52782f046f4a2f2bd255a1c3e6966fc74cccaf377e71cead6. All 13 live hashes verified. Original receipts copied under out/stock-control-20261227. Six package downloads had been verified independently at release. ZIP and bundle compared again to the fetched copies. Local archive audit passed all 21 checks.
- The original packet in out/stock-control-20261227/benro-stock-4.0.0.32 has SHA-256 f980fe5245a1f85b58d0c2db523402d1af72ddfff782acba99a4eadfdca54d2f. Its extracted app image matched all seven expected hashes offline. Stock has no top-level FwPkt/FwVer and cannot supply patcher provenance. The installer uses the exact SHA-pinned vendor sidecar and unmodified packet only in the explicit paired mode. The ordinary family check remains unchanged.
- The [v141 return packet gate](return-gate.txt) passed all 38 checks with no skips, including ARM emulation. This is offline evidence.
- The earlier gate failed because the new verifier was absent from the release index. The corrected stock run passed 33, failed 0, skipped 4. Differential expects five version components. Stock has no Stage-2 dispatch or shipped Stage-2 libraries. ARM Stage-2 emulation had no harness source supplied for the stock run.
- No short or cross-linked chains and no unreferenced allocations among 754 files on v141. The mirror still has only three nonzero entries. Workstation backups under out/stock-control-20261227 include kit/, prelogs/, kit.sha256 and verify-prelogs. The existing out/v141-work/restore/ set matched all 24 original hashes again, including three DNG/JPEG pairs. Refresh all data and recheck file lists immediately before any format.

### Original resume instructions (completed)

Follow [the controlled stock procedure](../../FIRMWARE-INSTALL-PROCESS.md#controlled-stock-sd-comparison-40032-and-v141-only). Verify the head, route, power and both receipts first. Re-arm the 9090 keepalive before device contact and pause it for each reboot. AP recovery may need physical access. Check firmware independently over SSH. Code 780 alone is insufficient.

The existing OpenPolaris CLI KeepAliveKt probe received all 330 replies in 330 samples while the normal 266 keepalive also ran. This tests combined connectivity on v141 only. scripts/app-burst.py returned 17 of 18 responses, with no 823 reply. Do not use OpenPolaris FILE_DOWNLOAD_END as an innocuous command. The previous authorised format trace identifies 774 subtype 2 as destructive.

On stock, first confirm the seven hashes, absence of modified components and the original SD CID. A stock format would erase the backups still on the card, including any files created since preflight. Verify independent workstation copies first. Measure both FATs and file-chain lengths immediately after format and after ordinary traffic. Keep the native app logs separate. Do not attribute a stale second FAT to short primary chains. Preserve evidence and return to the verified v141 packet, companion files and settings. Check both reboots and hashes before claiming recovery.
