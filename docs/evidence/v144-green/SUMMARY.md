# K-1 II Green probe · Astro v144 · 29 December 2026

[Release scope](../../release-change-summary-v144-astro.json) · [v143 failure and IT2 analysis](../k1ii-v143-green-20261229/SUMMARY.md)

## Behaviour

The explicit pentaxbulbtimerprobe action can now make a single readiness recheck following the K-1 II pre-vendor 0x2017. No timer switch on boot or menu read. The shutter list must remain read-only while the internal timer is locked. The 64 software durations require timer-off readback. There is no automatic fallback to a different exposure.

Only the ptp2 module, release version and provenance differ in the 13 mandatory files compared with v143. The ARM driver was independently rebuilt using the clean pin and the stock appfs link libraries. SHA-256 of both copies is 4bc9ebcad2bb011164b2a6f7a954db9a1169c411cf85f398e739a19182b34bb1. No Stage-2 or core change. Camera capture still observes the original recovery flag. No change intended to K-3 III, Canon, iOS or SD handling.

## Validation boundary

The operator accepted the exclusive head USB trace and isolated reproduction for development. Direct PC K-1 II qualification is pending. The new driver test failed before the correction at the second-sample check. With the fix the mock transport refuses a generic recovery flag, a pending output, active preview and a new candidate during the second sample. A simulated successful switch leaves the capture barrier set. The [startup replay](replay-init.py) also runs the source reconciliation function against a prior barrier, generic error and the reported 0x2017 before invoking the real native widget setter. It does not prove how a physical body reacts to Green.

Build doctor passed 28 checks. The first partial native build lacked port modules. After building all targets, all 37 standard tests passed. The additional no-ci test-gp-port failed on unsupported DTR. Focused Astro tests passed 81 with three skips. Private records in out/v144-work.

## Device preflight

Rollback packet out/astro-v143-preview-20261228/FwPkt.zip matched its receipt, SHA-256 015201aeae84baaeca5d0b084dfd22008b0ade036bc387f6f5e585e897c2c64b, MD5 4a1c3fd62d6d3f0330f7c1e7dd212011. All 13 running digests matched. Gimbal 778 reported 100 percent. Verified all ten indexes, the 24 restored files, and a fresh private backup of eight files under normal. The first non-atomic FAT snapshot overlapped an active Clog append. The same length was readable and the next scan covered it. The raw camera-roll directory size lagged the open file. No repair claimed.

After stopping the installer-listed diagnostic writers and syncing, camera-roll.log was fully readable at 496780 bytes. All 16 log snapshots were backed up and hashed. Two complete scans (closed and confirm) showed 756 files, no size differences, short chains, cross-links or orphans. An intervening read across a Clog append showed one fewer cluster. Clog was subsequently hashed at the reported 1487206 bytes and the extra cluster was present in confirm. These sequential mounted reads cannot prove offline filesystem integrity. FAT2 still had only three populated entries. The original improper-unmount warning rolled out of dmesg during Wi-Fi driver pool messages. No further storage messages in the retained ring. No formatting or FAT writes by the diagnostic tooling.

[Package gate](gate.txt) passed. Python reported 1474 passed, 12 skipped and 19 subtests passed. The deterministic suite passed 40 and skipped test_polaris_pentax_build_package.sh and test_source_input.sh for prerequisites. The separately rebuilt ARM driver matched the package.
