# Release entrypoints — every operation, one command

**Status:** active, binding. If an operation is not in this table, **do not improvise
it** — add it here first, with the script that performs it.

This file exists because six months of release engineering accumulated as prose in
a dozen documents plus tribal knowledge of which of several same-named scripts is
the live one. That produced hand-rolled steps that silently skipped verification:
staging a kit with `scp` (which cannot work here at all), copying `polaris-astro/`
only and leaving `polaris-wifi/` stale, and flashing without re-installing the astro
kit so the device came back with the right version and port 8090 closed.

Rules that apply to every row:

- **Never hand-stage anything to the device.** Every transfer goes through the
  script in this table. `scp` does not work against this device: its sshd has no
  `sftp-server` subsystem, so `scp` dies with `scp: Connection closed` and legacy
  `scp -O` hangs. Scripts stream one tar archive over a single ssh session.
- **Never conclude success from an exit code or a version screen.** Each script
  below verifies installed state on the device and fails closed.
- **Read the receipt.** `out/<candidate>/install-receipt.txt` is the evidence.

## The release path

| Operation | Command | Verifies |
| --- | --- | --- |
| Prove the build host works before spending a build | `./scripts/build-doctor.sh` | Docker reachability and bind mounts, ubireader actually running, libgphoto2 pin reachable from origin, stock packet + catalogue present, gate prerequisites, patcher tree clean, exec bits, installer invariants, kit footprint, publication space |
| Build an Astro candidate (the normal path) | `./scripts/build-astro.sh --version N --pin FULL_DRIVER_SHA --slug NAME --summary docs/release-change-summary-vN-astro.json` | Clean main, explicit matching driver SHA, doctor, private build environment, artifact checks and automatic post-gate version/commit binding; never installs |
| Build a camera-only candidate | `./scripts/release/build-and-install.sh --install` with `CANDIDATE_ID` and `CHANGE_SUMMARY` set | Same builder path, optional verified deploy |
| Check release gates before publishing | `python3 scripts/release/check-release-gates.py --claimed --fwver V --patcher-commit SHA --libgphoto2-commit SHA --packet-dir DIR` | Verify the builder's existing exact version/commit binding, both archives (candidate or publication layout), and shipped-script currency. Without --claimed, checks a new unused version instead |
| Execute the candidate binary before deploying it | `python3 scripts/release/check-arm-emulation.py --build out/<candidate> [--harness-src DIR] [--output FILE]` | Loads `pgphoto.stage2ondisk` under the harness ARM emulator (Unicorn): digest must match `install-manifest.json`, the ELF must be structurally sound, and every relocation must resolve. Exit 5 means a prerequisite is absent and the gate reports it as a **SKIP, never a pass** — a check that did not run must not read as OK. Normally driven through the gate with `--require-arm-emulation --arm-harness-src DIR`; `POLARIS_HARNESS_SRC` also supplies the harness path |
| Publish a candidate to PrivateResearch | `./scripts/publish-astro-candidate.sh --build out/<candidate>` | Publication archives, not the staging directory |
| Verify what a user would actually receive | `python3 scripts/verify-published-astro-candidate.py <archive>` | The shipped archives byte-for-byte against the candidate manifest |

## Installing on a device

| Operation | Command | Verifies |
| --- | --- | --- |
| Check the stock SD experiment pair offline | `python3 scripts/release/stock-control.py TARGET CURRENT` | Pins the original stock and v141 packets and checks the current receipt. No device I/O. See the controlled stock comparison in FIRMWARE-INSTALL-PROCESS.md before using the installer. |
| **Flash firmware** (the only supported installer script; end users without a PC use Route A in the candidate README) | `./scripts/release/release-fwpkt.sh out/<candidate>` | Six phases: gate (zip digest vs `install-manifest.json`, device identity, camera state), stage the extracted `FwPkt/` tree, on-device MD5s vs `firmwareInfo`, reboot, `/proc/uptime` must have RESET, then exact `build_id` + both source commits + every mandatory file's SHA-256. **Phase 7 installs the astro kit** |
| Installer reboot helper | `clean-sd-reboot.sh` in scripts/release | Internal SSH input to both installers. Stops diagnostic writers, syncs and verifies a normal SD unmount before reboot. Never run on the workstation directly. |
| Install/re-install the astro kit alone | `./scripts/release/install-astro-kit.sh out/<candidate> --no-indexes --reboot` | Stages via tar over ssh, verifies every staged byte against `ASTRO-MANIFEST.sha256`, runs `install_astro.sh`, requires the boot hook, `/app/astro/polaris-httpd`, and port 8090 actually serving |
| Confirm what is running right now | `./scripts/verify-installed-build.sh out/<candidate>` | `build_id`, both source commits, display version, mandatory installed file hashes |
| Install astro-v140 and run the checks it unblocks | `./scripts/release/install-astro-v140.sh` | One-shot resume path for the httpd body-deadline candidate when the head was off at build time. Joins `polaris_d13e86`, proves reachability on **port 8090 rather than ping** (`ping 192.168.0.1` is answered by the LAN gateway, so it looks alive while the head is off -- staging then writes to the wrong machine and reports success, which is issue #58), runs `release-fwpkt.sh`, then refuses to continue unless `/api/version` actually reports the v140 `build_id`. Only then: `canary-probe.py --probe`, `--list-shutters`, and a bounded `api-soak.py`. `--no-camera-checks` installs only. For #412 the dial must be physically off B first: while it sits on B, `RD:1;V:0;R:00-20,` is the correct answer (raw 9 is `PENTAX_EXP_MODE_BULB`), so `RD:1` afterwards means uncaptured, not regressed |

**A flash deletes the astro kit.** Flashing replaces the whole `appfs` volume and
`/app/astro` lives on it, so every flash removes the plate solver *and* the boot hook
that starts it. `release-fwpkt.sh` does this as phase 7 by default; `--no-kit` exists
only for deliberate camera-only work and prints a warning naming the command to fix
it. See [FIRMWARE-INSTALL-PROCESS.md](FIRMWARE-INSTALL-PROCESS.md).

**The camera gate is `scripts/release/camera-state-gate.sh`, sourced, not run.** It is the
one preflight check that gates a NAND reflash, so its branches are pinned by
`tests/test-camera-state-gate.sh` with synthetic 286 frames rather than only read. It reads
`1&286&2&-100#` — the form that reliably returns a 286 frame; the bare `1&286&0&#` returned
one frame in eight seconds and so usually saw no camera answer at all, whatever the camera
was doing. `state:1` means present-and-ready and **warns without refusing** (#406): refusing
it blocked every flash on an installed rig with a powered-on camera, because that is the
normal state of such a rig. Unknown states still refuse, since which value means "exposure in
flight" has never been observed — every 286 sample taken so far was `state:1`, including
through a capture that failed instantly on `PTP_RC_StoreFull` (#405). A missing helper file
aborts the flash rather than falling through.

## Two files named `build-astro.sh`

This has cost time repeatedly. They are different scripts:

| Path | What it is |
| --- | --- |
| `scripts/build-astro.sh` | **The one to run.** One-command candidate build: doctor, provisioning, builder, artifact verification. |
| `build-astro.sh` (repo root) | Internal bundle builder invoked by `scripts/build-astro-candidate.sh` and `scripts/build-astro-bundle.sh`. Generates the shipped `astro-bundle/README.txt`. Not an entrypoint — do not run it directly. |

## What is deliberately not here

No operation in this project is performed by ad-hoc `ssh`, `scp`, `tar`, `dd`, or
`cp` against a device. If you find yourself typing one, the script is missing — write
it, add the row above, and add a test in `tests/test_release_entrypoints.py`.

`tests/test_release_entrypoints.py` asserts every command in this file exists and is
executable, and that every script in `scripts/release/` appears here. A new release
script that is not indexed fails the gate.
