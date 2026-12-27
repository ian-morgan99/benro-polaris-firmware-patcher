# Polaris SD faults after v141 recovery, 27 December 2026

**The packaged stock kernel reproduces both missing FAT mirroring and skipped directory writes entirely in RAM.** This identifies software defects independently of any SD hardware. The cause of the last incomplete vendor log remains open. No device operation was performed in this investigation.

## Mirror failure

[Reproduction and results](results.txt) use the same ARM kernel hash for stock, v139 and v141. These are packet measurements. The saved BPB specifies 512-byte sectors, two 121997-sector tables starting at partition sectors 6 and 122003, and mirror flags zero. For cluster 18725 the sectors are 152 and 122149. The [stock entry writer](../polaris-sd-recurrence-20261217/SUMMARY.md) at 0xc02a56c4 updates one buffer. Even the synchronous replay reads, dirties and flushes sector 152 alone. The mock supplies a consecutive link and traces the actual kernel operations.

The post-format sample after restoring files, before staging, already had 11313 occupied entries versus three. After installation, the two saved scans show primary 18725 moving from EOF to 18731 and 18726 from EOF to 18732. Both destinations become EOF. All four secondary entries remain free. This is an observed failure to mirror new writes. Never use the second table to restore the first.

## Skipped directory updates

The [writeback replay](../polaris-sd-writeback-20261220/replay.py) uses the observed CAMERA~1LOG cluster 18723 and directory size 14264 with a requested size of 31394 from the intervening live stat. These are separate observations, not an atomic snapshot. At 0xc02a7edc–0xc02a7ef0 either nonzero half of an existing start cluster branches past the size and cluster stores. Background and synchronous writeback return success after just a read. The close path updates the size and requests a flush in this fixture.

Stock disassembly also explains why relying solely on fsync is risky. fat_file_fsync at 0xc02a5ddc calls generic_file_fsync and sync_mapping_buffers. The conditional metadata path goes through __generic_file_fsync at 0xc02082a4, sync_inode_metadata, writeback_single_inode and __writeback_single_inode. The latter passes a writeback control pointer at 0xc0209368 and calls the superblock callback at 0xc0209378. The replay starts at the callback, not at the syscall. A sync request alone cannot be taken as proof the existing entry was updated.

This accounts for stale sizes and helps explain the [older rename-over fault](../polaris-sd-writeback-20261220/SUMMARY.md). [Our recorder](../../../container/astro/polaris-logwatch.c#L132-L178) already changed the replacement sequence before v139. Do not attribute all subsequent failures to that earlier strategy. The v141 primary scans showed an overlong chain relative to a stale size, not a demonstrated short chain.

## Correction to the v139 backup assessment

Two identical reads establish reproducibility, not valid text. In both saved session 15 files a complete line ends before zero padding and binary data beginning exactly on a sector boundary.

| File | Text ends at byte offset | Zero bytes | Non-log bytes read after padding | Unreadable bytes |
| --- | ---: | ---: | ---: | ---: |
| Mlog | 14831910 | 218 | 11776 | 900 |
| Clog | 1650429 | 259 | 293 | 0 |

The Mlog read stopped after exactly 906 clusters. Mlog's directory size exceeds its readable extent. Skipped size growth alone predicts the opposite mismatch. The paired tails are consistent with incomplete data persistence, but cannot distinguish shutdown timing, host writes, controller or medium failure. There was no raw snapshot of those chains before reformatting. The stock mirror defect is proven without that snapshot.

## Reproduce and isolate

From repository root run `python3 docs/evidence/polaris-sd-v141-20261227/check.py` with NumPy, Unicorn, the three archived packets and private out/v141-work evidence. No connection or write to the head is needed.

For the next controlled test, use a spare backed-up card and a disposable known-pattern file. Compare the directory slot, both chain copies and per-sector data against the expected sequence after append, sync, close, clean unmount and independent reader inspection. Preserve the first divergence before any repair or format. Compare stock and patched systems with the same shutdown sequence. Test the medium separately in a reader before claiming defective hardware. Avoid a kernel flash on the working head.
