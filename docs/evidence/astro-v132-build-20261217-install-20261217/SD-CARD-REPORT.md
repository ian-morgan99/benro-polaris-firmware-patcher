# Repeatable file read errors on a 256 GB SD card

**17 December 2026 · Benro Polaris · FAT32 · card product code SK256**

Five log files on the Polaris card could only be read in part. Two sets of reads returned identical data up to the same byte in each file and then failed with `Input/output error`. The filesystem's two allocation tables differed at 19,052 entries. The evidence establishes a filesystem fault. The cause is still undetermined.

## What was measured

The device reported 500,006,912 sectors of 512 bytes. Its first partition had 499,941,376 sectors. The tests used the Polaris reader with the volume mounted. The camera had separate storage. Both attempts used the same reader and mount, so they cannot rule out a host or cache problem.

| File | Listed bytes | Read at 02:34–02:37 UTC | Read at 02:47 UTC |
| --- | ---: | ---: | ---: |
| camera-roll.log | 436,412 | 425,984 | 425,984 |
| wifi-watch.log | 688,457 | 688,128 | 688,128 |
| camera-death-20261202-181529.log | 57,121 | 16,384 | 16,384 |
| Mlog_000048.log | 4,466,083 | 4,456,448 | 4,456,448 |
| Mlog_000059.log | 405,119 | 393,216 | 393,216 |

The partition specified two mirrored FATs. A snapshot showed 19,055 nonzero entries in the first and three in the second. The Linux kernel reported requests beyond the end of allocated chains at the directory positions of the first two files. The four nonempty short chains ended at the read limits. The remaining file pointed to a cluster marked free. A changing sixth file read successfully and is excluded.

Other reads succeeded. All six firmware payloads matched their supplied MD5 checksums on the card before a firmware update. After the update, two log collections at 05:04 and 05:10 UTC each retrieved 39 logs and failed on Mlog_000059.log. Those collections recorded the failed filename only. They did not measure a new cutoff or repeat the FAT comparison.

## Scope and request

The volume was in use. No independent reader, full capacity test or isolated write and readback test has been used. Neither a physical defect nor its absence can be established from this incident. No repair or format was applied to the card as part of this investigation.

Please assess the card for a possible storage fault. I can supply the [readback details and checksums](sd-readback.txt). I need to preserve the remaining files before any destructive test.
