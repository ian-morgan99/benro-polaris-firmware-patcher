# Why camera-roll.log points at a free cluster, 20 December 2026

**High confidence for this file.** The Polaris kernel can leave an existing FAT directory entry unchanged while reporting successful writeback. Our recorder replaces that entry and keeps the new log open. Closing the old file can free its chain before a correct replacement pointer is durable. A restart without a successful close of the current writer exposes the old directory entry. No failing flash cells are needed to produce this pattern. The card itself has not been independently tested.

## What the card contained

The v135 head reported Linux 4.9.37 build 59 dated 4 September 2024. The full kernel banner matches the packet. We did not hash the live kernel. The stock, v133 SD (18 December), v134, v135 and released v136 packet uImages all have SHA-256 `d1b54246dc9c01202ba05192860f45c618200e2e6a4a647e07f52e5162770580`. v136 retains this behavior.

The same 16 KiB entry was present at 17:29, 17:44 and 20:53 UTC. FAT i_pos 5359778 resolves to partition sector 334986, offset 64. CAMERA~1LOG names cluster 10259. Both FAT sectors 86 and 122083 at offset 76 say free. A successful short read or status 775 cannot certify that allocation.

The five cluster-aligned starts below were matched independently to Mlog 3 after stripping ANSI and NUL. Line numbers use LF. The first match covers 15,026 bytes. Each subsequent match covers a full 16 KiB. These are first clusters, not the full extent list.

| Generation | Mlog line | First cluster | Primary FAT |
| --- | ---: | ---: | --- |
| Initial | 227 | 10259 | Free |
| First replacement | 4228 | 10383 | Free |
| Second | 8229 | 10469 | Free |
| Third | 12230 | 10556 | Free |
| Fourth | 16231 | 10641 | Allocated, 39 clusters |

Every step is exactly 4,001 lines. The deleted temporary entry at offset 256 names 10641 and records 432,951 bytes, exactly the first 4,000 lines at that start. Following FAT1 from 10641 recovered all 611,177 bytes through line 21881 of Mlog 3, including 1,651 further lines after the rename. The stale visible file has the original 15,026 bytes from Mlog 3 followed by 1,358 bytes from Mlog 4 after empty-line filtering. That split is at a newline. These comparisons show a later boot writing into the old first cluster. They do not establish a particular instant of power loss.

The previous v134 event also had four replacements. The old entry named 24595 and its 38 clusters were free. The last replacement began at 27627 and matched all 773,190 bytes of the Mlog tail. That happened before the latest format, with different allocations.

## How the two pieces interact

1. [camera-death-watch.sh](../../../container/astro/ondisk/camera-death-watch.sh#L22-L32) selects 4,000 lines. [polaris-logwatch.c](../../../container/astro/polaris-logwatch.c#L80-L107) compacts at 8,001, flushes and fsyncs the temporary file, renames it over the current log, holds the new handle and closes the old one. The next rotation discards 4,001 more lines. The earlier open-handle issue was addressed in 7b49d6f. That fix does not change how the kernel writes a directory entry.
2. In the packet kernel, vfat_rename detaches the target and source then attaches the source at the target slot (0xc02abe68–0xc02abe98). For ordinary asynchronous directory flags it calls __mark_inode_dirty at 0xc02ac004. A synchronous directory has a different branch at 0xc02abebc. The observed mount has neither sync nor dirsync. The source slot is removed at 0xc02abf2c. The old target loses its link at 0xc02abf9c. With no links, fat_evict_inode calls fat_truncate_blocks at 0xc02a7bac.
3. With a writeback control structure, fat_write_inode checks the two halves of the directory entry's existing cluster at 0xc02a7edc–0xc02a7ef0. If either is nonzero, it skips the update and returns zero through 0xc02a7fb0. It never reaches the stores for size and cluster or the buffer dirty call. The same skip occurs for synchronous writeback. A previously empty slot does get populated.
4. The file flush callback at 0xc02a5db4 passes a null control pointer through the superblock table. That takes the different __fat_write_inode path at 0xc02a7fdc. It updates a still-attached entry and requests synchronous I/O. Closing the detached old file has no position to update. The callback itself returns zero even on simulated I/O failure. A successful close alone is insufficient proof of durability.

## How to check

[ARM replay](replay.py) · [results](replay.txt). From the patcher root with Unicorn installed, run the following.

```sh
python3 docs/evidence/polaris-sd-writeback-20261220/replay.py firmware/FwPkt.zip out/astro-v135-aperture-20261219/FwPkt.zip out/astro-v136-shutter-20261220/FwPkt.zip
```

The actual ARM writeback and flush handlers execute against RAM. The tests supply the post-rename inode and stub block I/O, locking and timestamp conversion. They exercise 17 cases per packet, including empty, low and high cluster words, detached close and a simulated error. Rename and eviction are disassembly observations. This does not simulate a full mount, the power supply, SD controller, a power cut or a physical recovery. Replay success reproduces the fault.

There is a [separate backup FAT omission](../polaris-sd-recurrence-20261217/SUMMARY.md). The same earlier replay against v135 and v136 again updated FAT1 only. At 20:53 the first 131,072 entries sampled in each table had 5,506 populated in FAT1 and only three in FAT2. Never restore the primary by copying FAT2. The boot-time mmc0 disconnect merits separate investigation. Neither that event nor the stale mirror alone explains the exact log-generation sequence. Other historical files and the first SD card lack this level of attribution.

## What to do

- Preserve a full image before repair. Work on a copy and validate the user files. Keep the original untouched for diagnosis. No in-place repair, format, flash or capture was attempted in this investigation.
- For the next build, avoid replacing the live FAT file. A bounded memory ring with closed diagnostic snapshots on events avoids the rolling rename. Measure memory and crash-history loss first. If continuous history is essential, test two fixed files with independently validated records and a fallback to the older generation. A parent directory fsync alone does not address the skipped regular-file update.
- Prove the change on disposable media with the same stock kernel, comparing the existing writer and the candidate across four rotations. Check raw directory entries and FAT1 chains before close, after orderly close and after remount. Include vendor Mlog and Wi-Fi logging as controls. Preserve the prior log before any interruption test. Use a separate, backed-up card for a full-capacity independent write/read test before blaming the medium.
