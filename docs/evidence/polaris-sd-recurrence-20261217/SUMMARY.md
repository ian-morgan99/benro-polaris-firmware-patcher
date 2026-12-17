# Does Polaris damage its SD cards? 17 December 2026

**The stock Polaris kernel can leave the second FAT stale on a healthy volume. The cause of the short chains in the first FAT is still open.** We have no independent evidence of physical failure on either card. The [media diagnosis on #401](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/401#issuecomment-7643806021) and [#284](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/284#issuecomment-7645988291) was premature.

## Two cards, same class of failure

- On 29–30 November the [smaller card](../test-results-2026-11-29-k3iii-k01-k1ii.md) reported repeated beyond-EOF requests. The [v122 kernel log](../k3iii-v122-live-20261130/offload/x/dmesg.txt) has 1,033 lines at directory position 211692700 and ten at 491580. These counts include retries. The old file identities and FAT copies are unknown.
- The [1 December v122 record](../k1ii-v122-full-round-plan-20261201/PLAN.md) describes a new 238 GiB card with zero observed beyond-EOF errors. No independent baseline image exists. By [3 December](../rig-install-v126-20261203/logs-realworld/FINDINGS.md) the head reported 1,364 messages at position 6733462. This is a directory slot, not a sector failure counter. Slots can be reused.
- The [15 December record](../k1ii-sweep-v131-20261215.md) describes replacing a broken rolling log. On 17 December the [two read passes](../astro-v132-build-20261217-install-20261217/sd-readback.txt) still found five short files, including two vendor Mlogs. The current rolling log failed at 425,984 bytes, different from the earlier 442,368. Mlog 59 failed collection twice after v132 booted. [Boot and transfer evidence](../astro-v132-build-20261217-install-20261217/SUMMARY.md).

## What the firmware actually does

[Image digests](images.txt) list packet path, ZIP SHA-256 and kernel SHA-256. Stock and every inspected v120–v132 packet contain the same Linux 4.9.37 uImage. This comparison covers the packages. There was no new live kernel measurement.

The [upstream Linux 4.9 FAT implementation](https://github.com/torvalds/linux/blob/v4.9/fs/fat/fatent.c#L349-L393) mirrors changed buffers when two FATs are configured. Inspecting the Polaris kernel's own symbols and ARM instructions gives a different result.

1. The measured volume declares two FATs, mirroring flags zero. Its second table has only reserved entries 0 and 1 and the root allocation at 2. The other 19,052 occupied entries in the first table have no counterpart.
2. The packaged kernel's FAT32 entry writer at 0xc02a4ddc marks the selected buffer dirty. At 0xc02a56c4 the generic writer invokes it, then returns or branches to fat_sync_bhs. That routine submits the supplied buffers. The inspected allocation and free routines at 0xc02a570c and 0xc02a53b0 also lack the usual mirror calls.
3. [Replay](replay.py) runs the digest-pinned kernel's actual FAT initialisation, entry read, update and readback in Unicorn. It substitutes RAM buffers for block I/O and records dirty and flush requests. [All eight two-FAT cases](kernel-replay.txt) updated only the first copy, including four synchronous cases. Two single-FAT controls passed. Stock and v132 output matched exactly. This tests existing chain link updates, not the whole kernel or a power interruption.
4. All primary readbacks succeeded. The stale backup alone therefore cannot explain the short primary chains. The [Linux FAT mapping code](https://github.com/torvalds/linux/blob/v4.9/fs/fat/cache.c#L273-L282) can itself return EIO when the chain ends before the requested offset. The observed read error does not establish a bad flash sector. A full kernel message buffer also cannot exclude earlier hardware errors.

## Separate failure reproduced in our recorder

[The watcher](../../../container/astro/ondisk/camera-death-watch.sh#L155-L160) replaces camera-roll.log after 8,000 lines but [the writer](../../../container/astro/polaris-logwatch.c#L86-L90) retains its original open handle. [Local reproduction](rotation.py) fed 8,001 synthetic lines through the real watcher and a workstation build of the writer. The [next record](rotation.txt) landed in a file with zero directory links. The visible log stayed at 4,000 lines. This can lose evidence and keep consuming space. It does not demonstrate FAT damage. The 17 December head sample showed a named open file, so the precise live writer state at the original failures is unknown.

Use one writer to rotate and reopen, check every write and flush, bound recording, and verify post-rotation markers. The [Wi-Fi recorder](../../../container/astro/ondisk/wifi-watch.sh#L15-L25) appends separately. Neither should produce unbounded retries on a failing volume. The observed polestar_app AutoOffTask calls PowerOffsaveLog at 0x33b54, sleeps one second and requests power off at 0x33b60. The save path can call sync at 0x4136c. This does not prove quiescence of independent writers or identify the shutdown sequence in any particular incident.

## Test that separates the causes

1. Back up the head's SD in an independent reader before erase, including a verified full image, site settings, indexes, log evidence and SP_0040/0041. Both camera originals were deleted during transfer. Preserve both FATs. Never substitute the nearly empty second table for the first.
2. Use a backed-up or sacrificial card. Verify its full capacity by writing and reading test data on a PC. Repeat a failure in a second reader. For a passing card establish a fresh two-FAT baseline, safely eject and recheck a known file set and the tables on the PC.
3. Keep v132 fixed. Compare one idle boot and controlled shutdown, a logging interval spanning rotation, then a bounded capture on safe media. Between stages inspect an unmounted snapshot, file hashes, first-table chains, both FATs and newly recorded kernel errors. Keep the same hardware and power. A stale mirror alone is expected on the tested path. New short chains or lost bytes after Polaris-only use implicate the head or its shutdown environment. Repeat against a PC-only control.
4. Separate further causes with the same workload on a registered build with the added recorders disabled, then a stock control if still necessary. No on-device edits. A full reinstall now would confound the comparison and restore the same kernel. [Remote formatting](../astro-v132-build-20261217/SUMMARY.md) can proceed after a failed unmount. It also removes the SD kit and indexes.

Reproduce from the checkout with Python 3, Unicorn and a host C compiler. The packet is local and excluded from git.

```sh
python3 docs/evidence/polaris-sd-recurrence-20261217/replay.py firmware/FwPkt.zip
python3 docs/evidence/polaris-sd-recurrence-20261217/replay.py out/astro-v132-build-20261217/FwPkt.zip
python3 docs/evidence/polaris-sd-recurrence-20261217/rotation.py
```
