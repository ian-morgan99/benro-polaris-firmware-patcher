# Astro v143 installed · 28 December 2026

DEVICE_INSTALLED. [Release, rollback ZIP, offline gates and publication](../v143-preview/SUMMARY.md) · [receipt excerpt and identity](identity.txt) · [log extracts](checks.txt) · [8080 measurements](preview.json). Private working records under out/v143-work/device. No further installation needed.

## Recovery and installation

External power confirmed. Verified v141 restore packet and installed components before staging. Verified backups covering 772 unique files including 34 logs. Retained the logs off-device. Remote format via 774 at 15:19 UTC, restored 24 files including three photo pairs, settings and indexes. Rechecked all 24 hashes and ten index checksums after installation.

scripts/release/release-fwpkt.sh installed the registered v143 and kit. Uptime fell from 13415 to 22 seconds. Firmware and kit receipts completed at 15:26:42 and 15:27:36 UTC. All 13 mandatory files and 40 Astro entries matched. Reconstructed missing component registry records from identical camera components in two independently packaged builds, checking both manifests and ZIPs. Identity exit 0. Runtime maps showed Stage-2 loader, core and port plus legacy lookup paths for ptp2 and usb1. Both aliases matched their staged modules. Core MD5 on both paths was 7fe0c8eea5da4008c6c5f9a298921378.

## SD issue remains open

54 unreferenced clusters before format, zero in two settled pre-install scans and three post-install scans. FAT2 had only three populated entries even after formatting. Both installer unmounts reported success but the kernel again warned of improper unmount. After sync the raw camera-roll.log directory size stayed at 21084 bytes while the chain grew from four to five 16 KiB clusters. The mounted view showed 81654 bytes near the last scan, consistent with five clusters. No short or cross-linked chains observed. Scans were non-atomic with an active writer. A stale directory entry while open does not establish persistent corruption after close or defective media. Before another install compare the same entry after writer close and clean unmount, retaining the boot warning and both FAT copies. Avoid another format as a diagnostic shortcut.

## Mounted K-1 II

- 286 ready before and after, storage 2. Mlog-all 699–747 showed ISO 100–204800, 31 EV, 18 WB and 22 aperture choices. Readback only. Dial 9, timer enabled, changeable 0, software 0. The shutter probe rejected the single read-only 20 s option. No shutter or focus movement.
- Mlog-all 818/841 bracket one seven-second test from the workstation to port 8080 after one second settle. Clog-all 1450–1466 reports 11 successful fetches matching all wire lengths in order. Initial Stage-2 call 1505 ms, second 4 ms. First complete frame after open 1.761 s, maximum subsequent silence 1.043 s. All 11 JPEGs decoded at 720×480, no trailing partial part. Matching lengths alone do not establish byte identity.
- Separate short Astro /api/snapshot test, Mlog-snap 1079/1107. Three cold 502s then three decoded JPEGs, two distinct contents. Clog-snap 1499–1504 records client closes and EPIPE on two sockets. No malformed HTTP 200 image observed. Preview confirmed off via 292. This did not test Benro Connect.
- Next run the one-shot gate in M at 1/125 s RAW+JPEG after storage check. Correlate 264 and both 773 outputs, then repeat preview. Pending iPad overlay and sustained rendering checks, mounted K-3 III and Canon. Keep direct PC evidence separate.
