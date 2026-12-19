# Polaris handover · 18 December 2026 · #401

**Current handover · [19 December v134 installation, test evidence and code map](../astro-v134-preview-20261218-install-20261219/SUMMARY.md).** Use the new receipt for recovery. The v133 instructions below are historical.

**18 December plan · [v134 package, ARM comparison and exact test plan](../astro-v134-preview-20261218/SUMMARY.md).** At that time v133 was the last verified installation and recovery baseline. Preserve the evidence below. The v134 plan supersedes the earlier proposed experiments.

## Start here after v133

**DEVICE_INSTALLED. K-1 II live view failed. Capture pending.** PrivateResearch commit 1e4714701368dfe0db226383aa65e3d35060d53a was fetched independently after a truncated API download. All 21 archive checks and six firmware entries passed. Status commit 0a7a6ad3526e4c447c8643f9dbee9d03c52c4b96 adds the install receipt and changes only the README and status. Use the [v133 packet](https://github.com/ian-morgan99/PrivateResearch/tree/0a7a6ad3526e4c447c8643f9dbee9d03c52c4b96/firmware-packets/6.0.0.54.133--astro-v133-sd-20261218) for future recovery.

Both ordinary unmounts succeeded with byte 65 still 01. Uptime reset 25783→23 s. M4 lines 27, 2015, 2018 show v133 and upgrade success. Both firmware and kit IDs matched. All 13 mandatory and 727 SD hashes passed including ten indexes. Port 8090 returned 200 and the synthetic field solved. The loaded USB and PTP paths use legacy directories with identical shadow bytes. The same recorder PID 430 pointed to the visible file at 4,391 and 5,767 lines. At 6,010 lines both inodes were 11. A full physical rotation remains unverified.

### Reproduced on the workstation using Polaris, without Benro Connect

See [matched logs](v133-lines.txt), [raw refusal](rejection.txt), [wire analysis](decode.txt), [probe](lv133.json) and [exact ARM replay](replay-client.txt). Raw inputs are private under out/v133-checks. C5 lines 1086/1189 show camera ready. App 9 had preview already enabled at both ends (M5 513–515, 542–543). The three immediate GETs used one control connection and no rearm. Times below are measured on the receiving host. Device clocks differ.

| Open | HTTP | First complete JPEG | Evidence |
|---|---|---|---|
| 1 | 200 | 7.746 s, slow | C5 1303–08. 8,502 bytes, 9 attempts, 270 ms in get-frame, 1,494 ms in the preview call |
| 2 | 403 | none | C5 1309–10. Response after 12 ms, frame already sent |
| 3 | 200 | 5.381 s | C5 1311–12. 8,514 bytes, 1 attempt, 1 ms |

Both lengths matched and both images decoded at 720×480. The next two fetches succeeded with pipes and closes at C5 1313–19. No 282 query was required for this failure. Only one open met the 6 s budget. Do not subtract unsynchronised log timestamps or equate a fast camera fetch with fast delivery.

The installed pgphoto matches the v132 disassembly byte for byte. At 1092bc–cc getnameinfo passes the numeric host to add_client, which reuses matching entries (105094). The stream GET at 107694–cc calls check_client_status. The same record with timestamp age **1–999 ms** returns 1 at 10538c–b0, leading to HTTP 403 at 107710–18. send_stream updates the timestamp at 105a34 before writing the JPEG at 105b00. The second open followed receipt by approximately 254 ms. The third was accepted almost immediately after the refusal, consistent with the refusal path changing state. Do not assume every rapid reopen fails. This explains the lab rejection. The previous iPad event has no HTTP trace or crash stack.

### Next bench session

1. Confirm AP, route, receipt, kit, camera-ready state, current shutter and 282 format again. The live gate started 01:53 but the workstation session ended during offline pytest, before the live phase. No new still evidenced. Check Mlog for any 264/773 before resuming. The operator allows small series and 5–10 s live views, no lens movement. Use one canary with the correct file count. Keep both logs and verify files on SD.
2. Repeat scripts/liveview-reliability.py with --trials 2 --per-trial 8 --settle 0 --gap 1.2 --max-first 6 and a fresh private --wire-dir. Use analyse.py on that directory. Compare with the zero-gap baseline. Check if the 403 disappears independently of first-frame delay. Keep the same control session. The updated probe identifies this specific rejection and passed 13 host tests.
3. For the next packet instrument request, waitCameraIdle, config refresh, preview admission, successful frame and socket write times. Test maintaining the last valid JPEG for the next subscriber with bounded age and generation invalidation. Preserve the existing stream across UI changes where possible. Avoid blind retries and global timing changes. Check for the separate 282 failure below. Reproduce with Benro Connect on the iPad and obtain the matching .ips before claiming an app fix.

## Card findings

Keep the original card and backups. The [in-place recovery](../polaris-sd-recovery-20261217/SUMMARY.md) already saved 43 photos, reformatted and restored the kit. Reformatting again would destroy evidence and cannot change the kernel. [Kernel replay](../polaris-sd-recurrence-20261217/) and the same replay on the Dec 18 ZIP reproduce a primary FAT update without a corresponding secondary write. The discrepancy was present immediately after format. The head is producing inconsistent FAT copies. This does not explain every earlier short chain or prove defective flash media. Never restore FAT2 over FAT1.

On v132, the same boot with recording on for 60.16 s wrote 169 sectors (6253→6422), then with the recording processes stopped for 60.14 s wrote 14 (6492→6506). These are whole-device counters in two sequential windows. No attribution to individual writers or claim of v133 performance. An ordinary unmount using the installer helper succeeded, with byte 65 still 01. Boot changed from f8c21c36 to 5839225d, uptime fell to 33.26 s. All 13 firmware and 727 SD hashes passed. A read-only sparse prefix covering all then-allocated clusters showed 760 files, 4,792 differing FAT entries, dirty bit and free count out by one, no short chain. The snapshot was taken while mounted. See fsck.txt and the private raw windows in out/v133-checks. This is not a full media test.

The packaged ARM fat_fill_super reads byte 65 at 0xc02a84f0 and saves the inherited state at info+0x8ec. fat_set_state at 0xc02a7458 warns on mount and skips clearing an inherited bit at put_super (call at 0xc02a7aa4). See dirty-flag.py and dirty-flag.txt. A repeated warning alone cannot date damage. If short chains recur, preserve the first bad pathname, file size, both chains and dmesg before further writes. A refund diagnosis requires a separate backed-up full capacity write/read check on a known-good reader.

The head's v132 recorder had /proc/594/fd/3 open on a deleted log. Saved 41,718 lines (4,512,678 bytes) privately while the visible path had 4,000 lines. See detached.txt. The packaged ARM replay under QEMU distinguishes the two versions by link count and a marker after rotation. v133 moves rotation into the writer and checks errors. It also reduces repeated Wi-Fi logging and requires ordinary unmount before installer reboot. Test real rotation past 8,000 lines before closing #401.

## Camera evidence

Run scan.py with out/sd-investigation-20261217/recovery1814/forensic-logs.gz and out/v133-checks/live18.tar plus an output directory. Input hashes, sessions.csv, lists.csv and sets69.csv cover every recovered Clog and Mlog pair 52–71 and post-format 1–3 through the snapshot. File 59 is incomplete. File numbers can span boots. C and M references count LF lines after removing ANSI and NUL. The 2,524 successful get-frame records span multiple builds and do not count received images. The one other result (pre-62 C4567–72) coincides with USB disappearance, unlike the iPad window.

* Preserve session 69 behaviour. App 5 got 20 successful replies (ISO 1, WB 2, EV 2, shutter 10, aperture 5). This is acknowledgement evidence. Four non-bulb requests M1369/1718/6636/7058 reached C3058/3959/33339/35244 state 4. M1420–25, 1743–48, 6695–6700 and 7130–35 published SP_0042–45 DNG/JPEG pairs. Trigger to second 773 took 15.170, 13.115, 13.207 and 15.197 s. USB disappeared then returned between shots 3 and 4.
* Session 71 first failure at C1481–88. A format read refused while preview owned site 102ba0 turned RAW+JPEG into unknown. M403→703 sent 3→0. First frame needed 19 attempts and 611 ms inside a 1,847 ms preview call. Ten successful frames precede close.
* M1066 reports an iPad nearby. M1258 still shows format 3. App 8 requested 282 at 17:52:57.764 (M1345). C1698–99 refused admission with another thread holding the shared config site 100540, then returned unknown. M1368–71 sent format 0 and logged missing JPEG at 17:52:58.876. C1705–18 fell back to local ISO, shutter and aperture while hold time reached 3,904 ms. M1373/1391/1400/1408/1415 returned 12/56/22/31/18 choices with valid indices, including EV. Separately investigate shutter index 15, 00-01, parsed as zero microseconds M1395–98.
* M1423 socket error for client 8 at 17:53:06.467. C1791–97 shows three successful frame fetches (2/1/5 ms), client closures and SIGPIPE. Those frame lines lack timestamps. M1626 shows format 3 again. Neither client identity nor crash cause follows from this. No evidence here of EV enumeration collapse or a failed camera fetch.

## Next camera change

1. Replay concurrent 282 and preview start, then concurrent 282 and settings refresh. Trace key, caller, generation and owner before native_claim. In out/bench-20261217-0204/pgphoto.asm getCameraImageFormat initializes zero at 2165c, requests type 9 at 21694–98 and branches past imageFormat on failure at 216a8. The owner site alone cannot identify its key. Coalesce matching requests within one generation. Defer the reply on contention until valid, invalidate on set/disconnect and test cold cache, genuine format changes and replug. Never hardcode 3 or weaken global locking.
2. Measure timestamps through updateCameraPreview, sendPreview (1da2c), updateCameraInfos (1da74) and the receiving socket. container/stage2_loader.c lines 269–290, 802–804, 953–977 schedule intervals of 2 s and K-1 II backoff to 8 s. A fast fetch does not imply smooth delivery. Validate multipart lengths, boundaries and JPEG decode. Match iPad Analytics .ips and time to the actual Benro Connect session. Change pacing separately after isolating contention. Preserve the 69 settings and capture controls.
3. K-3 III absent from workstation USB on Dec 18. See LibGphoto2/libgphoto2/docs/pentax/evidence/2026-12-17/k3iii-usb and the previous day's run for direct 2.20 evidence (10.14 fps, two DNGs, settings restored). Repeat 268 on Polaris against the [older head failure](../k3iii-v122-live-20261130/SUMMARY.md), then repeat the startup race. No new K-3 III or Canon qualification. No focus drive.

## Release record

Only astro-v133-sd-20261218 is the intended candidate. See packets.txt for digests and paths. The two Dec 17 attempts failed gate inventory and documentation checks respectively. Do not use them. Operator accepted the missing v132 firmware receipt for this deployment only. Its kit receipt is separate. Preserve the v132 restore bytes.

The legacy component registry stopped at v123. Before extending it, both extracted appfs images and the head matched wrapper SHA-256 4c57c8619d1c75f25075001b9b8ec283c5416d8bcd6425d50a96240cb01b3d47. The conditional export is in both packets, absent from PID 249 environment. All eight registry components were recomputed from both packages and checked against their respective SHA-256 manifests. Gate 37/0/0 including 39 deterministic tests. Nested pytest 1,333 passed, 12 skipped. Astro 81 passed, 3 skipped.
