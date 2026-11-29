# Test results log — K-3 III / K-01 / K-1 II visibility

**Date:** 2026-11-29 (overnight session).
**Rig:** `polaris_d13e86`, BSSID `48:E7:DA:D4:B5:73`, `root@192.168.0.1`.
**PC:** `beast`, local USB.
**Operator layout:** K-3 III on the Polaris; K-1 II and K-01 on the PC.

---

## 1. Flash of v121 onto the rig — PASSED (with one installer defect)

| Step | Result |
|---|---|
| Device identity before staging | PASS — SSID `polaris_d13e86`, BSSID `48:E7:DA:D4:B5:73` matches `docs/CURRENT-STATE.md:1439`. `192.168.0.1` is the rig, not the router false positive. |
| Candidate identity gate | PASS — `verify-candidate-identity.py --require-deployable` |
| Keepalive gate (issue #339) | Installer **refused to start** with no pidfile. Correct fail-closed behaviour; my ad-hoc 9090 ping loop was not accepted and I replaced it with `scripts/polaris-bt-keepalive.sh` (pid 494143, `phase=control-up`). |
| Staging | PASS — 89,947,824 bytes on device == local |
| On-device MD5s | PASS — all six: config, uImage, rootfs, appfs, polaris403, polaris413 |
| Reboot + return | PASS — back after ~75 s, uptime 53993 s → 32 s |
| Phase 6 identity check | **FAILED** — `kit build_id: expected='...v121...' actual='astro-v119-build-20261127'` |
| Firmware actually flashed | PASS — device reports `FwVer:6.0.0.54.121;date:2026.11.28` |
| Kit re-install (`install-astro-kit.sh --no-indexes --reboot`) | PASS — `kit_status=installed-verified`, port 8090 answering after 30 s, boot hook registered |
| Re-run phase 6 | **PASS** — `build_id`, `display_fwver`, `kit_build_id` all match v121 |

**Final device state: v121 firmware + v121 kit, both verified.**

### Installer defect found (not fixed)

`release-fwpkt.sh` runs the kit-identity check in **phase 6** but installs the kit in **phase 7**, under `set -euo pipefail`. `/app/sd/polaris-astro/VERSION` lives on the SD card and **survives** a flash, so after any fresh flash it still holds the *previous* kit's `build_id`. Phase 6 therefore compares new firmware against the old kit, fails, and phase 7 never runs.

Consequence: **every fresh flash of a kit-bearing candidate needs two passes** — first pass flashes firmware and fails at phase 6, then `install-astro-kit.sh`, then re-verify. Evidence this is long-standing rather than new: v117 and v119 receipts each contain **two** `verified_at` stamps (17:26:31 + 17:27:38; 16:08:34 + 16:50:08), i.e. the same two-pass dance was performed manually. The kit check itself was added 2026-11-26 (`791ab779`), and phase 7 on 2026-11-10 (`27b4799e`).

The check is *correct* — it caught a genuinely stale kit. Only the ordering is wrong. Not filed as an issue yet; no fix attempted.

---

## 2. K-3 III on the rig — NOT VISIBLE. Root cause is below our code.

### What was checked

| Probe | Result |
|---|---|
| `lsusb` on rig | 3 devices only: `1d6b:0002` xHCI, `1d6b:0003` xHCI, `1a40:0101` USB2.0 HUB. **No `25fb` (Pentax) anywhere.** |
| `/sys/bus/usb/devices/` | 6 entries: `1-0:1.0`, `1-1`, `1-1:1.0`, `2-0:1.0`, `usb1`, `usb2`. Hub has **zero enumerated children**. |
| debugfs `/sys/kernel/debug/usb/devices` | 3 devices. Hub `1a40:0101` reports `MxCh=4` — four ports, all empty. |
| USB role | Host mode. `/sys/class/udc` absent → **not** in peripheral/gadget mode, so the port *can* enumerate devices. |
| Camera USB state per Mlog | `manufacturer:none;model:none;state:-5` |
| Supervisor | Running (`/app/lib/stage2/camera_usb_supervisor.sh`, pid 442) |

### Hypothesis I tested and it FAILED (recorded so nobody re-tests it)

I suspected runtime suspend: `usbcore.autosuspend=2` with every device on `power/control=auto`, and all three (`usb1`, `1-1`, `usb2`) showing `runtime_status=suspended`. A suspended hub has no downstream VBUS, which would hide a camera entirely.

I forced them awake: `echo on > power/control` on `usb1` and `1-1` → both reached `runtime_status=active`. **Result: zero new devices, zero new dmesg lines.** Autosuspend was not hiding the camera. I restored `power/control=auto` afterwards (verified).

### Why this cannot be our code

Enumeration happens in the kernel, before any userspace component we ship runs. A device absent from `/sys/bus/usb/devices` never announced itself on the wire — no pgphoto, stage2 gate, or libgphoto2 policy can produce that. Verified by grep across `container/`:

- **No writes** to `/remove`, `drivers/unbind`, `drivers/bind`, or `/sys/bus/usb/drivers` anywhere in `container/`.
- The supervisor's **only** sysfs write is `echo on > "$d/power/control"` (line 318) — it pins camera power **on**, never off.
- "Rebind"/"quarantine" in the supervisor means re-applying our shims against a stable identity, not a driver unbind.

So no firmware version we have ever built could make this camera appear or disappear at enumeration. **Flashing back to v92/v94 would not demonstrate anything** — the camera never reaches userspace in any version, so there is no version-dependent behaviour to observe. Rollback is not the right experiment.

### What I could NOT see (honest limits)

- **Per-port VBUS/connect status is unavailable.** The kernel exposes no `port*` directories under `1-1:1.0`, and `/sys/class/regulator/*` is empty. So I cannot read "is power on this specific port" directly — the operator's suggestion was the right instinct, but this kernel doesn't expose it. Forcing the hub active was the closest available proxy, and it produced no attach.
- **`dmesg` is useless here.** All 1310 lines are `FAT-fs (mmcblk0p1): fat_bmap_cluster: request beyond EOF`. Zero USB lines survive (`dmesg | grep -ci usb` = 0). Historical attach attempts, if any, have been flushed. My first two greps for USB events returned empty and I nearly concluded "no attach ever happened" — that was a false negative caused by the buffer being full of unrelated noise, not by absence of events.
- **`/app/Mlog.txt` is only 7 lines** with `grep -c model` = 0, yet earlier in the same session it returned `model:none;state:-5` and `state:1` lines. It is rotating or being truncated extremely fast — likely related to the SD corruption below. Camera-state history is not reliably available.

### Separate real defect found: SD card filesystem corruption

`/dev/mmcblk0p1` (59.5 GB, mounted rw at `/app/sd`) is emitting continuous `fat_bmap_cluster: request beyond EOF` errors — **1310 of them**, filling the entire kernel log. This is filesystem corruption on the card that holds the firmware staging tree and the astro kit. It does not explain USB enumeration, but it is destroying log observability and threatens kit integrity. Worth its own issue.

---

## 3. PC side — control measurements

| Check | Result |
|---|---|
| K-1 II on PC | **VISIBLE** — `Bus 001 Device 010: ID 25fb:0183 Pentax Ricoh Imaging Co., Ltd PENTAX K-1 Mark II` |
| K-01 on PC | **NOT VISIBLE** — no second `25fb` device present |

The PC's USB and the K-1 II are both healthy. This is the key control: a working camera enumerates fine when connected to a working host.

---

## 4. Decisive next test (no rollback required)

Two swaps that isolate rig-port vs camera/cable in minutes, using the K-1 II as a known-good probe:

**Test A — K-1 II → rig USB.** The K-1 II is currently enumerating on the PC. Move it to the rig.
- If it **also fails** to enumerate on the rig → the rig's port/hub/cable path is at fault, independent of camera, cable and firmware version. This proves conclusively that no firmware version could have made a camera appear, and closes out the "flash back" question permanently.
- If it **does** enumerate → the fault is specific to the K-3 III or its cable/battery, not the rig port.

**Test B — K-3 III → PC USB.** Does `25fb` appear on the PC?
- Appears → camera and cable are fine; fault is rig-side.
- Absent → camera, cable, battery, or its USB mode setting is the problem. (Note #390: HDMI failure on K-01/K-3 III/K-1 II at v115 was also physical-layer.)

Both watchers are staged so the moment a swap happens we capture attach events rather than guessing afterwards.

---

## 5. Deferred / not done

- **K-3 III F1–F7 re-qualification on v121** — blocked, no camera visible. This is the test that would confirm or refute the v115 gate bisect in `docs/K3III-REGRESSION-BISECT-v92-v115.md`.
- **K-01 and K-1 II tests on PC** — not started; K-01 currently not visible on the PC either.
- **Installer phase 6/7 ordering fix** — diagnosed, not fixed, no issue filed.
- **SD corruption** — observed, not investigated further, no issue filed.
