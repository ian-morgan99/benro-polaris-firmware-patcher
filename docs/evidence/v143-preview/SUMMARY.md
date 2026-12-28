# Astro v143 · 28 December 2026

**[DEVICE_INSTALLED · partial K-1 II tests](../v143-preview-install-20261228/SUMMARY.md).** [PrivateResearch downloads and guides](https://github.com/ian-morgan99/PrivateResearch/tree/ffc34e51070a7cb1a4b2a594862c877157d6ef95/firmware-packets/6.0.0.54.143--astro-v143-preview-20261228). Tracks #363 and #147. [Change summary](../../release-change-summary-v143-astro.json) and [previous investigation](../v142-lv-investigation/SUMMARY.md).

## Artifact and regression scope

- Full firmware and SD kit astro-v143-preview-20261228. Patcher 98b8f28cebbf056e87ead0a764d7fa1d3acd85b3, driver c87396031f77285e9b940038fcf2069e71b8a0cf. Stock SHA-256 f980fe5245a1f85b58d0c2db523402d1af72ddfff782acba99a4eadfdca54d2f.
- FwPkt.zip SHA-256 015201aeae84baaeca5d0b084dfd22008b0ade036bc387f6f5e585e897c2c64b, MD5 4a1c3fd62d6d3f0330f7c1e7dd212011. Appfs MD5 a0c0e861eb355a17cda95e78c3128d37.
- Compared all mandatory install manifest entries. Only FwVer and provenance differ from v142. Relative to v141, Stage-2 and ptp2 also differ. The snapshot change is in the SD kit polaris-httpd, SHA-256 56c5dc4231dbb5fad02ef962fabff033e681235f8c432ad76a163b1af53e4694. Firmware alone will not install the fix.
- Keep v142 timer policy, K-1 II early preview pacing, K-3 III menu fixes and Astro queue. No new code in the driver, camera admission, FAT or radio. No claim of fixing iPad rendering, USB enumeration or handling of terminal preview errors.
- Build doctor 28 passed. Focused Astro checks 81 passed and three historical solver branch checks skipped. [Full gate](gate.txt).

## Actual ARM binaries on workstation

Isolated Linux loopback under qemu-arm-static in the patcher container, without camera or external network. Snapshot test with the same truncated chart then a valid chart containing marker-like bytes in a JPEG comment. The part includes Content-Type and Content-Length. This explains the length difference from the shorter previous unit-test header. Warm-cache test forced a single persistent connection. v142 SHA-256 752fd903c19ec1e11d25c3a18bca84d27d742f74abca31d00d5ef646c80b7e5c published a 15,967-byte splice. v143 returned the exact 24,576-byte replacement through /api/snapshot and handled coalesced 65,537 then 16,384-byte images.

A cold empty cache initially returned 502. An initial fixture that served only one connection hit a broken pipe. Repeating with both clients served showed two connections at startup, then one. This is consistent with snap_stream_start and the snap_refresh_now background fallback. In both cold and warm tests all five actual K-3 III JPEGs sent in 997-byte chunks matched the snapshots and HTTP response bytes. This does not prove anything about the number of PTP owners or the actual iOS transport. [Sanitised results](arm.txt).

## K-3 III direct USB

PC, colour K-3 III firmware 2.20 MTP 25fb:0189. Four host libraries verified against out/k3-pc-20261227/candidate-hashes, including ptp2 SHA-256 8d9633359e90f619c1ef47483e89e001d066deb2ef87d359ed247592a748dffb. Camera battery read 100%. Five previews in 5.79 seconds including cleanup. Get-frame 12/14/13/13/14 ms. All pass strict libjpeg and driver bounds tests. Harness 067f257d17ac8ff3db2aee1f9d05d6a511778bed PC detection, widget shape, ISO 100 → 400 → 100 and aperture f/2.8 → f/4 → f/2.8 passed. No shutter or lens drive. [Results](pc.txt). Local private evidence under out/v143-work.

## Historical pre-install handover

Last verified head was v141. Its local out/astro-v141-k1ii-timing-20261227/FwPkt.zip SHA-256 d1358dd60d8516d52782f046f4a2f2bd255a1c3e6966fc74cccaf377e71cead6 matched its firmware receipt. Recheck the current identity and restore bytes before staging. Confirm AP, Wi-Fi route, control keepalive, SSH, safe power, idle camera, disk health and index hashes. Stop on new FAT errors. Use scripts/release/release-fwpkt.sh out/astro-v143-preview-20261228 per the [install process](../../FIRMWARE-INSTALL-PROCESS.md). Verify reboot, camera hashes, companion kit and HTTP before canary. Preserve both receipts.

Outstanding mounted matrix includes K-1 II, K-3 III and Canon R5 Mark II. Check 286, 265–268 and 275, mode-correct menus, reversible settings, short Live View, a safe bounded 264 capture with correlated 773 files and preview restoration. Separate PC, Astro and Benro Connect. Pair the iPad symptom with a numbered chart and actual client bytes before assigning cause. No focus drive without physical supervision.

The package gate passed 38 checks with zero failures or gate-level skips. Python ran 1,474 passing tests, 12 skips and 19 passing subtests. Focused solver skips were related to merged branch references. Release identity R1–R5 and archive validation passed.

## Publication and deployment status

PrivateResearch main ffc34e51070a7cb1a4b2a594862c877157d6ef95 independently fetched and archived. All six download digests in INSTALL.md matched. Firmware, companion packages, guides and evidence compared byte-for-byte. Remote archive audit 21 checks, zero failures or unknown, firmwareInfo six entries verified.

The 10:32 UTC wake session returned phase=not-advertising repeatedly, including 10:41:09, 10:42:39 and 10:45:50. No Polaris Wi-Fi association or matching AP on scans. The route to the shared IP was through Ethernet. No device SSH, staging, flashing, settings or SD writes. Physical power cycle required before attempting the checklist above. Keep v143 installation and canary pending.

### Reconnected preflight, 11:53–11:57 UTC

The operator brought the head back online. Verified v141 and all 13 mandatory digests, K-1 II 25fb:0183 ready on 286. At 11:56:58 the read-only shutter menu returned RD:1 V:0 R:20. The exposure cache confirmed mode 9, timer 1, 20 seconds, changeable 0, software 0. At 11:57:22 the wire returned 12 ISO choices from 100 to 204800, 31 EV, 18 WB and 22 aperture choices. Those are list reads only. No physical exposure or focus command.

The current boot logged an unclean FAT unmount and new cluster accounting errors. Two reads found 54 unreferenced clusters each. Camera-roll at cluster 19757 grew from 19 clusters for a reported 7,445 bytes to 20 for 192,737 bytes, with 16,384-byte clusters. FAT2 still had only three populated entries. This confirms filesystem inconsistency. It does not establish physical damage to the card. Mlog GimbalUartRxMsgProcTask reported 18%, 13%, 8%, 9% then 778 reported 10%. This measures the gimbal.

Initial hold before staging, superseded by the approved recovery linked above. Private out/v143-work/device contains both FAT snapshots, boot sectors, Mlog, Clog, verified.sha256 covering all 772 current paths and 34 checked log snapshots. Static backup sources are out/stock-control-20261227/kit.tar and out/v141-work/restore. Recheck power and refresh active logs plus file list before any separately authorised SD recovery. No staging or format performed during this preflight.
