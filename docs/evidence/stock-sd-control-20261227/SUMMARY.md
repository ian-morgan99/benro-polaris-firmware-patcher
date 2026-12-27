# Stock SD control preparation, 27 December 2026

**Preflight only. No stock hardware result.** The last verified head was astro-v141-k1ii-timing-20261227. The comparison did not stage a packet, restart the head, fire a shutter or format the card. This is an internal handover. Keep these implementation details separate from the consumer report.

[Selected observations](preflight.txt) and [stock gate](stock-gate.txt). Installer source 0b3d21f31824d20dd1679a7ea970ab9c3c661625. Only the workstation installer and tests changed. The control switches from v141 to the original application image, deliberately losing Stage-2 and Astro. Kernel, rootfs, config and both gimbal images match. No library change. No stock support assumption for any camera. No live transition in either direction has yet been verified using this installer profile.

## Safety and recovery

- The GimbalUartRxMsgProcTask producer reports 95% down to 10% while ChargeState stays at 1. During the session it reported 22% at 10.57 V then 17% at 10.51 V. This is gimbal power. Confirm a reliable supply and recheck the trend. Do not infer charging from the numeric flag. The session keepalive stopped at 11:16:46 UTC.
- Outgoing restore source out/astro-v141-k1ii-timing-20261227/FwPkt.zip matches receipt SHA-256 d1358dd60d8516d52782f046f4a2f2bd255a1c3e6966fc74cccaf377e71cead6. All 13 live hashes verified. Original receipts copied under out/stock-control-20261227. Six package downloads had been verified independently at release. ZIP and bundle compared again to the fetched copies. Local archive audit passed all 21 checks.
- The original packet in out/stock-control-20261227/benro-stock-4.0.0.32 has SHA-256 f980fe5245a1f85b58d0c2db523402d1af72ddfff782acba99a4eadfdca54d2f. Its extracted app image matched all seven expected hashes offline. Stock has no top-level FwPkt/FwVer and cannot supply patcher provenance. The installer uses the exact SHA-pinned vendor sidecar and unmodified packet only in the explicit paired mode. The ordinary family check remains unchanged.
- The [v141 return packet gate](return-gate.txt) passed all 38 checks with no skips, including ARM emulation. This is offline evidence.
- The earlier gate failed because the new verifier was absent from the release index. The corrected stock run passed 33, failed 0, skipped 4. Differential expects five version components. Stock has no Stage-2 dispatch or shipped Stage-2 libraries. ARM Stage-2 emulation had no harness source supplied for the stock run.
- No short or cross-linked chains and no unreferenced allocations among 754 files on v141. The mirror still has only three nonzero entries. Workstation backups under out/stock-control-20261227 include kit/, prelogs/, kit.sha256 and verify-prelogs. The existing out/v141-work/restore/ set matched all 24 original hashes again, including three DNG/JPEG pairs. Refresh all data and recheck file lists immediately before any format.

## Resume

Follow [the controlled stock procedure](../../FIRMWARE-INSTALL-PROCESS.md#controlled-stock-sd-comparison-40032-and-v141-only). Verify the head, route, power and both receipts first. Re-arm the 9090 keepalive before device contact and pause it for each reboot. AP recovery may need physical access. Check firmware independently over SSH. Code 780 alone is insufficient.

The existing OpenPolaris CLI KeepAliveKt probe received all 330 replies in 330 samples while the normal 266 keepalive also ran. This tests combined connectivity on v141 only. scripts/app-burst.py returned 17 of 18 responses, with no 823 reply. Do not use OpenPolaris FILE_DOWNLOAD_END as an innocuous command. The previous authorised format trace identifies 774 subtype 2 as destructive.

On stock, first confirm the seven hashes, absence of modified components and the original SD CID. A stock format would erase the backups still on the card, including any files created since preflight. Verify independent workstation copies first. Measure both FATs and file-chain lengths immediately after format and after ordinary traffic. Keep the native app logs separate. Do not attribute a stale second FAT to short primary chains. Preserve evidence and return to the verified v141 packet, companion files and settings. Check both reboots and hashes before claiming recovery.
