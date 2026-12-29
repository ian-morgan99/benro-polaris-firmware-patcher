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

## DEVICE_INSTALLED · single duration persists

[Private packet and guides](https://github.com/ian-morgan99/PrivateResearch/tree/6fd51537fa0cb162344a19b29bcc29d0872a52f6/firmware-packets/6.0.0.54.144--astro-v144-green-20261229) · [Identity](identity.txt) · [Hardware excerpts](hardware.txt) · [Preview](preview.json)

All six private downloads matched on remote readback. Archive audit passed 21 checks. Both installer reboots reported SD unmounted. Uptime dropped from 35840 to 26 seconds. Firmware, 40 kit files, 13 required hashes and the launch environment verified. Both camera module paths matched the independently built digest. The running process mapped the legacy module path and Stage-2 core.

**The driver refusal is resolved. The timer switch failed.** The packaged CLI trace shows exactly one 0x9013 sent after two strict reads and acknowledged with 0x2001. Offset 104 changed from 12 to 0. This does not prove a timer switch. All five 576-byte responses retained mode 9, 20/1 seconds and flags 197 (0xc5, timer set and Tv locked). Postcondition failure returned -6. A fresh CLI session and the restarted owner agreed. Mlog-final 1213 still advertised RD:1 and one 20 s choice. No automatic retry. No focus, shutter or changes to the dial. ISO 100 before and after.

During handback the restart guard was already held. Clog-final 1702 and Mlog show -53 (USB claim) with the camera still enumerated. The packaged /app/restart_gphoto helper restored control, Clog-final 2574 returned 0 and 2615 reported the locked menu. Camera ready again at 01:30:24 UTC. Recheck 286 after any future exclusive diagnostic. Avoid additional Green presses until a separate mechanism is supported by evidence.

Read back 12 ISO, 31 EV, 18 WB and 22 aperture entries. A seven-second 8080 trial delivered 12 complete decodable 720×480 JPEGs. First frame 1.810 s, maximum subsequent silence 1.004 s. Preview stopped. This is not Benro Connect validation. Still canary deferred with the locked timer. K-3 III, Canon and mobile regression tests remain pending.

Post-install all eight photo files and ten indexes matched. The dirty-volume boot warning recurred. Zero unreferenced clusters in the mounted scan, but the raw directory size again lagged the growing camera-roll log. No SD resolution claimed.

Next compare actual IT2 K-1 II conditions, advertised Tv descriptor and button behaviour under a physically confirmed timer-on to timer-off change. Keep software timing gated until the body confirms the change. The earlier assumption that the IT2 Green command is equivalent to a physical timer toggle is unsupported on this setup.
