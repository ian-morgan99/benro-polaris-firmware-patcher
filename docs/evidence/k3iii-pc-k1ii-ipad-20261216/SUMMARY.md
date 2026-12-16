# K-1 II live view on Polaris v131 and K-3 III on PC, 16 December 2026

The K-1 II still missed three of four stream starts against the six-second
workstation target after reboot. The successful fast open followed a slow one.
The control connection remained usable during the controlled failures.
Benro Connect on iPad was the reported client. Its own deadline, disconnect
reason and screen output have not been measured.

## Evidence and scope

- [Events](events.txt) uses one-based source lines. C66 means Clog_000066,
  M67 means Mlog_000067. The suffix current identifies the separately
  buffered active file. Line numbers preserve the SD records, including
  old records flushed into the next file. ANSI escapes and peer addresses
  were removed. Timestamps in Clog/Mlog are the head clock. The host and
  camera clocks differ. Use socket IDs, ordering and matching payloads.
- [Bench results](bench.txt) includes the installed hashes, process mappings,
  uptime and wire measurements. [Settings](settings.csv) lists every
  response with raw wire line, matching Clog and Mlog lines, and the Clog
  line for any explicit local fallback. Matching requires ordered identical
  code and payload, distinct Mlog rows within 100 ms of the IPC send.
- [Raw hashes](raw.sha256) are relative to `out/bench-20261216-2113/`.
  Use the before-reboot and end archives for sessions 66 and 67. Raw media,
  full app traffic, crash reports and captures stay local.
- Camera USB on PC was K-3 III 2.20, 25fb:0189. The separate driver record
  on local main `2b8b001c979b1b7730375084df8d06d4bccbc4f3` is
  `docs/pentax/evidence/2026-12-16/k3iii-usb/SUMMARY.md` in libgphoto2.
  That session used driver `825d999b67aeb27c33284421a630a9eaacfbf046`.
  Direct tests have USB/PTP evidence only. Its two downloaded 25 s DNGs
  unpacked, five setting changes restored and retained preview delivered
  31 decoded frames for a 30-frame request. Physical lens observation remains
  outstanding. The shutter checker now reports SET and verification separately.
  The camera library and release pin were unchanged.

## K-1 II on Polaris, 25fb:0183

Installed `astro-v131-build-20261215`, 6.0.0.54.131, patcher
`567af41c2f46e1153bbc533fb45bd2a6a1afed5b`, driver as above.
Before and after reboot all 13 component MD5s matched the
[prior v131 inventory](../k1ii-v131-launch-20261216/components.txt).
Maps show Stage-2 core/port and the legacy lookup paths for ptp2 and usb1
with identical hashes. The measured runtime lacks the new source changes.

### The restart loop and reported iPad failure

- C66.5077 exhausted six restarts. The SD snapshot contains 105 failed
  quarantine rebinds, 101 on the same 1:5 identity, and 112 pgphoto stop
  messages. M66 has 56 watchdog restart messages. These are separate
  counts, not a count of unique crashes. M66.1740 predates the preview
  sequence. The boot clock changed before this window.
- C66.12351–12358 shows PC-LV start, three frame reads, a broken pipe and
  closure. C66.12577 shows another frame returned in 2 ms. Frames in Clog
  prove production only. M66.2366, 2837–2839 and 2968 show Wi-Fi socket
  turnover. C66.12578 starts a viewfinder update at 20:30:28.353.
  M66.2968 closes client 7 at 20:30:28.363. C66.12580–12583 then reports
  missing 286 and defers another rebind. The viewfinder returns −1 at
  C66.12587. C66.12590 stops PID 13744 and M66.3035 records a watchdog
  restart at 20:30:44.677. This later restart cannot explain the earlier
  close. The log does not link the iPad's Bluetooth identity to a specific
  Wi-Fi socket, or identify which endpoint initiated the close.
- The 21:28:51 read returned 286 state 1 (M66.current.86–88), while the
  PID changed from 24072 to 25852 and restart_gphoto was active. No
  exposure was initiated. No update payload was present. The authorised
  reboot at 21:29:43 reset uptime from 3992.82 to 81.98 s on first check.
  The older 21:29:21 C67.764 init belongs to the previous boot. New boot
  C67.1006 identified 1:3, M67.342 recorded one startup watchdog message,
  C67.1969 init succeeded, C67.2070 published 286 and C67.2099 reported
  init OK. No quarantine rebinds in the post-boot evidence. PID 1379
  persisted from 21:31:08 through 21:44:23.
- The probe returned ready at M67.546–548, 777–779 and M67.current.66–68.
  These queries have no new Clog init each time. C67.2070 is the prior
  producer. Kernel FAT errors for mmcblk0p1, position 6733462, remained
  after reboot. Both selected sessions were readable. The earlier partial
  [Mlog 59](../k1ii-v131-restart-review-20261215/SUMMARY.md) had the same
  position. No deletion, filesystem repair, or attribution to the camera card.

### Controlled v131 stream and settings results

The workstation held the 9090 control socket while reading 8080 with
`scripts/liveview-reliability.py --settle 0 --max-first 6`.
292 reported 1 before and after every run. No redundant 291 was sent.
This tests opening a stream with preview requested. It does not test
an iPad pressing the switch or the off-to-on transition.

| UTC host start | Delivered, first complete JPEG | Mlog 67 | Clog 67 |
| --- | --- | --- | --- |
| 21:32:17 | 335 bytes, zero frames in 12 s | 814–838 | 2676–2689, enable failed after 9.125 s, one frame produced |
| 21:34:33 | 2 in 23 s, first at 13.71 s | 1045–1133 | 2690–2697, enable failed after 7.260 s |
| Same controller, 0.5 s gap | 5 in 23 s, first at 0.28 s | same client 13 | 2698–2712, no second enable scan |
| 21:39:36, with settings | 2 in 24 s, first at 13.56 s | 1853–2090 | 3719–4259, enable failed after 7.028 s |

The stream tool counts complete JPEG markers. The K-1 II frames were not
individually decoded. C67.2682–2684 shows a 1450 ms first preview, including
209 ms in get-frame. Later C67.2696–2707 and 4063, 4252–4254 report 1–8 ms
get-frame times. Slow delivery persists well beyond USB fetch time.

| Settings run | Wire replies | Explicit local cache | Evidence |
| --- | ---: | ---: | --- |
| Three initial rounds | 15 | 0 | C67.2127–2675, M67.592–711 |
| Five rounds and five-read burst, no viewer | 30 | 4 | C67.2715–2734, M67.1530 onward |
| Three rounds and burst during opening | 20 | 7 | C67.3723–3769, M67.1874–2068 |

All 13 sets reported 12 ISO, 18 WB, 31 EV, 56 Tv and 22 aperture choices.
The first probe exited 2 because Clog had not flushed. Later snapshots
resolved all 15 replies. Fresh camera values require independent readback.
The 11 local reads are identified by `getCameraConfig from local` followed
by the IPC reply. C67.3723–3744 links three to viewfinder contention.
C67.2715–2734 and 3750–3769 link eight to another config reader.
Median ISO/WB/EV latency rose from 4.7/5.0/5.9 ms to 1045.6/1045.9/1047.9 ms.
The samples are small. No K-1 II SET or shutter was sent. Its wire status
cannot establish the physical exposure mode or confirm a restored setting.

## Workstation changes and remaining checks

1. `container/ondisk/camera_usb_supervisor.sh` now allows one failed
   quarantine rebind per stable identity. A stable disconnect or new identity
   permits another. The old test fixture reproduced retries even without a
   camera. The new regression requires a failed normal restart, one failed
   rebind, then one each on same-address replug and identity change. This
   affects all models after budget exhaustion. If the single rebind fails,
   the head remains degraded until a real USB change or reboot.
2. In the installed pgphoto MD5 `79d4454fe2a674b32127698d0ee7aac1`,
   ARM disassembly places the legacy wait at 0x102cd0, return 0x102cd4,
   with a −1 early exit at 0x102ce0. The caller loads "viewfinder" from
   0x29ced8, calls _find_widget_by_name at 0x102d48 and falls back from
   single config at 0xf2710 to full config at 0xf2754 on a miss.
   At the pinned driver, ptp2/config.c around 15080 registers this widget
   for Canon, Panasonic and Nikon. K-1 II instead starts PC-LV in
   ptp2/library.c around 3859 through actual preview. The timing of the
   individual lookup and fallback calls was not separately instrumented.
3. The SHA-guarded table in `container/stage2_patch.py` identifies this
   one wait site. `container/stage2_loader.c` declines it before lock
   acquisition only for a successfully initialised matching K-1 II camera.
   It preserves the negative result and leaves the real preview, capture,
   AF and config gates intact. Host tests cover other bodies, failed init,
   pointer change and nested ownership. The config/config contention and
   sustained cadence remain open. No bandwidth or JPEG changes were made.
4. The [offline gate](gate.txt) passed 28 checks with one skip for ARM
   emulation because no candidate package was supplied. A separate ARM
   EABI5 diagnostic compile using the native table included the new guard.
   The clean driver check passed 35 tests. No packet built, published
   or installed. Before claiming improvement, use a registered, restorable
   release and repeat the same four opens, cache checks, manual controls,
   capture/output, disconnection recovery, and an actual iPad Benro Connect
   off/on cycle. Confirm no lock theft, no missing frames after disable and
   re-enable, and no phantom success. Repeat K-3 III and Canon R5 II on the
   head. None of those paths is qualified by these source tests.
