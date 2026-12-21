# v137 installed, K-3 III absent from USB, 21 December 2026

[Private release and instructions](https://github.com/ian-morgan99/PrivateResearch/tree/026ee31cefee6fb10d19b0477d74fcf916979652/firmware-packets/6.0.0.54.137--astro-v137-controls-20261220) · [Receipts](receipt.txt) · [Checks](checks.txt) · [Source changes](../pentax-controls-20261220/SUMMARY.md)

## K-3 III reported attached, 21:54–21:58 UTC

The first missing event is the downstream USB attach. No camera identity reached the supervisor. The kernel found a 1a40:0101 four-port hub at 1-1, then no downstream device or descriptor error. Repeated sysfs and lsusb reads saw just the hub and two root controllers. A two-minute watch saw no child. No physical reconnect was confirmed during that watch. The head's USB hub active time stayed at 580 ms, with runtime status suspended and all four port objects active. Port status does not measure VBUS. The screen illuminating establishes a reaction to connection. It cannot tell us whether a USB data link formed.

The PC separately showed 25fb:0183 (K-1 II) and 25fb:0130 (K-01). No commands were sent to either. No K-3 III battery measurement was available. No capture or lens command was issued in this session.

Private archive under out/v137-work/k3/logs, normalized line numbers count LF separators. Within rotations 1–8 there were no K-3 III identity hits. Earlier rotations did detect the K-1 II. The following rows show supervisor absence, pgphoto initialization and the app-facing reply. Do not infer the time of the physical camera swap from these rows.

| Rotation | Clog usb_present=0 | Clog init -5 | Clog 286 | Mlog 286 none, state -5 |
|---|---:|---:|---:|---:|
| 6 | 105 | 144 | 145 | 71 |
| 7 | 93 | 132 | 133 | 46 |
| 8 | 107 | 146 | 147 | 98 |

An independent 286 at 21:56:14 also returned manufacturer none, model none and state -5. All 13 installed hashes matched v137. The pinned [driver](https://github.com/ian-morgan99/libgphoto2/blob/825d999b67aeb27c33284421a630a9eaacfbf046/camlibs/ptp2/library.c) includes 25fb:0189. The [supervisor](../../../container/ondisk/camera_usb_supervisor.sh) matches 25fb and can only pin power after it reads a matching USB identity. The new preview and controls code runs later.

## Version comparison

- [v109 evidence](../astro-v109-camera-mainline-20261115/SUMMARY.md) records no capture on that release. The PC previews are a separate test. Local out/k3iii-polaris-b-20261121/after-reboot-ssh.txt lines 3–7 show v114 with 1a40:0101 and 25fb:0189 on bus 001. [Earlier captures](../o-v9p-capture-isolation-2026-09-16/SUMMARY.md) confirm the body can work on Polaris.
- [v118 tests](../k3iii-v118-20261126/FINDINGS.md) saw the same missing USB attach even with autosuspend disabled. [December 11](../write-cost-and-k3iii-hub-20261211.md) and [issue 70](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/70) include another cable and a reboot without recovery.
- The v109, v114, v118 and v137 packet kernel and rootfs SHA-256 values match across versions. Kernel d1b54246dc9c01202ba05192860f45c618200e2e6a4a647e07f52e5162770580. Rootfs 26d4787fcddc49f577c60a21988d0cff49e245dd02ed35a21a1dfa1b5e9a3d37. Extracted v109, v114 and v137 bootapp and polestar_app hashes match each other and the live head. Camera launch and restart scripts differ. This narrows the search without proving a component defective or excluding timing effects.
- Next controlled test when attended and charged: keep v137 fixed, confirm USB MTP, compare a direct data cable with the same path through a separately powered data hub. Observe USB attach before opening Benro Connect. A positive hub result changes power and signalling together. If 25fb:0189 appears, capture Clog binding, 286 and camera readiness before any settings tests. No current evidence supports rolling back the firmware.

## Install and storage

The verified v135 baseline packet is at out/astro-v135-aperture-20261219/FwPkt.zip, SHA-256 6fffaa8488cfff2b51510b2ee3255fc7a7af74f2f87de1e51fd7081123a2e0f8. It is retained for rollback. Installed v137 directly from v135. Backed up 764 visible paths including a decoded DNG and JPEG and log snapshots. Only the visible 16 KiB of the damaged recorder file could be verified. After the authorised remote format, restored settings and all indexes, installed through release-fwpkt.sh, verified two regular SD unmounts, firmware and kit receipts, runtime maps, both library locations, 730 SD checks and HTTP 200. Photos and prior logs remain in the private workstation backup. No public media or raw logs.

The K-1 II reported Manual and RAW+JPEG. Clog 3 lines 1028–1029 show 00:30 converted to 30.000000. Mlog 3 lines 543, 552 and 556 show EV, WB and aperture responses. The single canary stopped before a shutter change or exposure because the separate mode probe could not claim the USB interface held by pgphoto. No capture pass claimed. iPad behaviour remains unverified.

**Storage fault recurred.** The early 746-file scan found no short or overlapping primary chains. FAT2 already lacked the updates. The evening kernel recorded invalid chains at position 5359266. Sector 334954 offset 64 still lists CAMERA~1LOG, size 51055, cluster 10263. Both FATs now mark that cluster free. This is the [same failure pattern](../polaris-sd-writeback-20261220/SUMMARY.md) at a different position. Do not stage again on the faulty volume. No evidence ties this file to the missing USB attach.
