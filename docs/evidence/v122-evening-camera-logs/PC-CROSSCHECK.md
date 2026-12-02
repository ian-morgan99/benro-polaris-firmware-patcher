# K-3 III USB recognition, 30 November 2026

The operator moved the K-3 III to workstation `beast` using the same cable and a USB-C to USB-A converter. At 21:24–21:25 UTC the workstation listed just one Pentax device, the K-01. The K-3 III's absence is reproducible at the level of an OS inventory on both hosts. The shared observation does not identify a faulty component: the host and adapter changed, and the K-3 III's power and USB state at each observation were not independently measurable.

## Workstation evidence

| Time (UTC) | Observation |
|---|---|
| Nov 29 20:05:05 | Kernel journal: `usb 1-4: New USB device found, idVendor=25fb, idProduct=0189, bcdDevice= 2.20`, followed by `Product: PENTAX K-3 Mark III`. |
| Nov 30 00:04:49 | Kernel journal: `usb 1-4: USB disconnect, device number 5`. |
| Nov 30 20:51:02 | The PC enumerated `25fb:0130`, product `K-01`, at `1-5`. |
| Nov 30 21:25:03 | Full `lsusb`, `lsusb -t`, and sysfs agreed. Nine USB buses, K-01 at bus 001 device 007, no K-3 III. The previously successful port `usb1-port4` reported `state=not attached`, `disable=0`, `over_current_count=0`. Which physical receptacle the operator used tonight is unconfirmed. |

Recheck on the PC with `lsusb`, `lsusb -t`, and `journalctl -k -b --utc | grep -Ei 'usb 1-4:|25fb|descriptor|unable to enumerate'`. For a controlled reconnect, start `udevadm monitor --kernel --subsystem-match=usb` first. A monitor timeout alone cannot establish that a physical reconnect took place.

A four-minute USB kernel-event monitor ended at approximately 21:28 UTC with zero events (timeout exit 124). At 21:28:17 the only Pentax identity still listed was `25fb:0130`. No physical reseat was confirmed during that interval. The journal remains available to check a later reseat by time.

The operator subsequently confirmed reseating the PC-side converter. Post-confirmation inventories at 21:29:43 and 21:29:51 UTC showed only `25fb:0130` among Pentax devices. The readable kernel journal from 21:23 UTC through the check contained no USB attach, disconnect, or descriptor-error message. As a control, the same journal returned earlier named K-01 and K-3 III attach events. The K-3 III had no address for the model-specific init probe. The observations do not establish whether the camera, cable, converter or host port caused this.

## Polaris cross-check

The [raw log archive](polaris-logs-20261130-211412.tar.gz) has SHA-256 `c5969741d8d657ffd9a640047a71948e6066bead271c74812486f4a47308c819`. The relevant members are `system-log/Clog_000062.log` and `system-log/Mlog_000062.log`. The release and source identities are in the [installation record](../rig-install-v122-20261130/SUMMARY.md).

- **K-3 III.** The v122 USB snapshots and rotations 61 and 62 supplied no K-3 III identity. Earlier [v97 rig evidence](../issue-297-k3iii-stale-restart-lock/layer-report-client-attached.txt) explicitly shows `1-1.2 25fb:0189 PENTAX K-3 Mark III`. The older stale-restart-lock failure occurred *after* enumeration. Clearing such a lock cannot test the missing enumeration observed here.
- **K-01.** On v122, `1-1.2|25fb:0130|1:3` at 20:49:50 and `1-1.2|25fb:0130|1:4` at 20:50:34 prove two MSC enumerations. The supervisor recorded `camera_init_ok=0`. Compare the [K-01 transport probe](../k01-polaris-scsi-absent-20261128/SUMMARY.md) before investigating PTP.
- **K-1 II.** At 20:52:21 the same rig port reported `25fb:0183`. At 20:53:28 the shutter widget advertised choice 10 as `00-03` and 11 as `25/10`. These were genuine advertised choices. At 20:53:31 the log records a Stage-2 admission refusal (500 ms budget, owner held 2757 ms), then `s:10;ret:-2110`. At 20:53:44 and 20:53:49 pgphoto reports failing to set `shutterspeed=11`; Mlog carries `s:11;ret:-6` back to the app. A later read at 20:55:44 still says `00:30`. The first failure has admission evidence; the second needs the failing widget/PTP call traced. Valid preview-frame replies and client-close messages also occur in this interval. They do not timestamp the visible flicker.

## Decision for the next physical observation

**Plug reversed, 21:33:20 UTC.** After the operator reported reversing the plug, a full `lsusb` still showed only the K-01 among Pentax devices. The kernel journal had no USB/xHCI/descriptor/Type-C entries since the previous check at 21:32:15. The connector end reversed and use of a replacement cable were unspecified.

**Different PC socket, 21:32 UTC.** After the operator reported moving the connection, full `lsusb` at 21:32:09 and a Pentax VID check at 21:32:15 still showed only the K-01 (`25fb:0130`). The kernel journal contained no USB/xHCI/descriptor/Type-C events since 21:31:14. The socket change did not restore enumeration. Whether the cable or converter also changed was unconfirmed.

After the operator confirmed cycling only the K-3 III's power, `lsusb -d 25fb:` at 21:31:04 UTC still showed only the K-01. At 21:31:14, a full sysfs inventory showed the same USB devices and port `usb1-port4` still reported `not attached`. The kernel journal contained no USB/xHCI/descriptor/Type-C entries since 21:29:45 UTC. Cycling the body did not restore PC enumeration on this connection. A known-working USB-A to USB-C data cable in the same PC receptacle would test the original cable and converter together.

The clean driver checkout matched the installed driver pin. An isolated Meson build completed on the workstation at `/tmp/k3iii-v122-pc-3tvuaD` (245 Ninja steps). The init harness is `examples/pentax-safe-focus`. With the build's library search path, `ldd` resolved both core and port libraries inside that directory. The build contains `camlibs/ptp2/ptp2.so` and `libgphoto2_port/libusb1/usb1.so`. This prepares the [read-only init card](../../../..//LibGphoto2/libgphoto2/docs/pentax/CAMERA-WINDOW-OPERATIVE-CARDS.md); it has yet to run against the K-3 III in this session.

1. Keep the same powered body, cable, adapter and host port. Reseat the USB-A plug once during a kernel watch. Record whether Linux detects any attach, a descriptor error, or a stable VID/PID.
2. On stable `25fb:0189`, bind the read-only init probe to that exact bus/device with the v122 driver pin `276ef74378e812237d3cbbaae86088c7387781bc`. The concurrently connected K-01 makes untargeted autodetection unsuitable as an initialization test.
3. If a confirmed reseat produces no attach, change one physical variable at a time, beginning with a known data-capable connection on the previously successful PC path. If the PC passes, repeat on Polaris port path `1-1.2` with a timed attach trace. That comparison is needed before assigning the failure to firmware or choosing a rollback.
