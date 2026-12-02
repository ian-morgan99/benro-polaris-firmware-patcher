# Known false alarms — do not re-derive these

Every entry here has been "discovered" from scratch at least twice, each time announced as a major
finding. Check this file before reporting anything about driver loading, camera health, or which
binary is live. Pointers to the authoritative source are given; read them instead of re-measuring.

---

## 1. `/proc/<pgphoto>/maps` showing `2.5.27.1/ptp2.so` is **correct**, not a fault

**The false alarm:** "pgphoto's env says stage2 2.5.34 but the actually mapped driver is stock
`2.5.27.1` — our driver isn't loading!"

**Reality.** Benro patched libgphoto2's loader so that when a camlib filename matches `ptp2`/`ptp`/`PTP`
it calls the **statically compiled** `camera_id`/`camera_abilities`/`camera_init` instead of
`dlopen`ing the file. The on-disk `ptp2.so` is a **filename marker**; its bytes never execute. Full mode
therefore writes the fresh `ptp2.so` to **both** the `stage2/…/2.5.34` path **and** the stock
`2.5.27.1` path, precisely so the marker resolves to current bytes.

Authoritative: `docs/HOW-IT-WORKS.md` §"Where the fresh camlib/iolib actually load from" (line ~95) and
the loader-patch excerpt at line ~205. Also `docs/TESTED.md:78`, which records ptp2.so as living in
**both** directories.

**Correct way to answer "which driver is live"** — hash the file at the *mapped* path, never infer from
the path name:

```bash
PID=$(cat /var/run/openpolaris-pgphoto.pid)
grep -oE '/[^ ]*ptp2\.so' /proc/$PID/maps | sort -u          # the mapped path
sha256sum <that path> /app/lib/stage2/libgphoto2/2.5.34/ptp2.so  # must be equal
```

Verified 2026-12-02: both are `9ea52fc9072d0a3a…`, identical to the shipped v124/v125 artifact. **Our
driver is live.** A path containing `2.5.27.1` proves nothing about version.

---

## 2. `--probe` returning healthy does not mean the rig works

`canary-probe.py --probe` has repeatedly returned `state=1 storage=2` while every write failed and
capture returned `-1002`. Health is proven by a **real capture** (`--shot --expected-files 1`) or a
successful setting write, not by the probe.

## 3. A bare filename in a gphoto2 delete test never reaches the driver

`gphoto2 --delete-file ZZZ.jpg` returns `-108 File not found` from gphoto2's own filesystem layer
before `delete_file_func` is entered. Use a real, folder-qualified object and count `PTP_OC 0x100b` in
the debug log — the opcode count is the discriminator, not the exit code. See
`docs/evidence/issue170-delete-hardware-confirmed-20261202.md`.

## 4. `-2110` is **not** the configType gate

Traced keys are EV=**2**, shutter=**3**, aperture=**7 and 8** — all inside the accepted set
{≤3, 7, 8}, so `getLocalCameraParamInfo` rejects none of them. `-2110` is emitted by a branch after
the idle check, before any gphoto callback. See
`docs/evidence/k1ii-settings-failure-layers-20261202.md`.

## 5. `STAGE2_SHUTTER_FALLBACK=0` does not block shutter writes

It gates only the **read** path (synthesising an empty shutter widget). Writes are unaffected.

## 6. Settings live on **9090**, not 8080/8090

| port | process | role |
|---|---|---|
| 9090 | `polestar_app` | the app's control channel — settings and capture |
| 8090 | `polaris-httpd` | WebUI |
| 8080 | `pgphoto.stage2` | preview/tether stream, single client |

Settings can be driven from the host over 9090 with no phone attached. "Disconnect the phone to free
the 8080 slot" is not a thing.

## 7. Camera wedges are not caused by gphoto2 alone

A plain `restart_gphoto` against a live K-1 II has produced `state:-2` with no gphoto2 involved
(capture PASS 17:44:17 → `state:-2` 17:46:16 after restart only). Do not USB-rebind to recover: an
unbind/bind of the host controllers brought the camera back as `25fb:0130` bound to `usb-storage`
(mass storage) instead of `25fb:0183` PTP, leaving the app at `state:-5`. Physical power cycle is the
only confirmed recovery.

## 8. Two harness defects that produce false failures

Both confirmed present in this repo on 2026-12-02:

- `scripts/camera-qualification-round.py:662` sends capture as `p.send(264, payload="-100")` — a
  read-style request. On Pentax this enters the Bulb-stop path: `Pentax Bulb stop has no matching
  active start`, `captureImage ret -110`. The correct normal request is **subtype 4** with
  `state:1;bulb:0;c:-1;`.
- `scripts/k1ii-liveview-check.py` passes `MARKER = "[stage2] K-1 II preview ret="` to `grep` without
  `-F`, so `[stage2]` is a character class. Measured on the device: as regex → **0** matches; with
  `-F` → **8**. The marker is present and being missed.

---

## Reconciled camera status, 2026-12-02

Codex recorded K-1 II control round trips passing (shutter `00-25→00-20→00-25`, EV `5→4.7→5`,
aperture `f/16→f/14→f/16`, ISO, WB) with native readback, plus two M-mode captures. My historical Mlog
count showed shutter/EV never returning `ret:0`. Both are true — they measure different things:

- On a **healthy** body, EV and aperture writes succeed (measured directly today: `ev:25 → ret:0`,
  `f:12 → ret:0`).
- Shutter returned `-2110` on the same healthy body minutes later.
- The `ret:0=0` counts for shutter/EV were aggregated across rotated logs that include wedged-body and
  placeholder-index runs, so they understate real success.

Do not treat either dataset as a capability verdict on its own. A control result is only valid if the
body was healthy at that moment (proven per rule 2) and the value written was an advertised index.

### Shutter `-2110` is intermittent, not permanent — measured 2026-12-02

Ten consecutive shutter writes on a **healthy** body (`state:1 storage:2`, capture proven), alternating
two advertised indices:

```text
s:25 -> -2110    s:20 -> 0        s:25 -> -2110    s:20 -> 0
s:25 -> -2110    s:20 -> -2110    s:25 -> -2110    s:20 -> 0
s:25 -> -2110    s:20 -> 0
SUMMARY {'-2110': 6, '0': 4}
```

So shutter **does** work; it fails ~60% of the time on an otherwise healthy body. My earlier claim that
shutter "never returns ret:0" was an artifact of small samples and wedged-body runs, and Codex's
passing round trip is equally real. `-2110` here is **transient and retryable**, which matches the
handover note that the WebUI suite already expects automatic retry of `-2110`.

Value format matters: `s:20` and `s:00-20` are accepted (indices), while `s:1/20` — the human-readable
name from the advertised list — returns `-2110` every time. Do not send display names as write values.

Zero `camera admission refused` lines were present during this test, so Codex's K-3 III admission-owner
storm is **not** the cause of these shutter refusals. The transient cause is still unidentified.
