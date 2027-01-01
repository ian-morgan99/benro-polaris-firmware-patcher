# Firmware install process — the one supported path

**Status:** active, binding for every agent and every release.
**Canonical installer:** `scripts/release/release-fwpkt.sh`
**Rule:** a candidate is installed by staging the extracted `FwPkt/` tree to
`/app/sd/FwPkt/` and rebooting. Nothing else. No direct copies into `/app`.

## Why this document exists

After ~72 releases, install was still tribal knowledge rather than a scripted,
deterministic step. Three scripts existed, only one of them correct, nothing in
the release pipeline referenced it, and there was no document saying which to use.
That produced real failures, all recorded below. This file plus the wiring in
`scripts/build-release-candidate.sh` is the fix: every build now prints the exact
install command for the candidate it just produced.

## Two routes: systematic and manual

There are two ways anything reaches a Polaris, and conflating them has caused real
failures. They differ in who can perform them, what they cover, and what proof they
produce. Pick by audience, not by convenience.

| | **Systematic** (agent / developer) | **Manual** (end user) |
|---|---|---|
| Who | Us, with a PC, SSH and this repo | Anyone, with the card plus one ssh command |
| Needs | Host tooling, SSH to the device, `git` checkout | The card, the camera, and one `ssh` command to run `install_astro.sh` |
| Firmware (`FwPkt`) | `scripts/release/release-fwpkt.sh` | Copy/extract `FwPkt/` to SD root, reboot |
| Astro + Wi-Fi kits | `scripts/release/install-astro-kit.sh` (tar over ssh) | Copy the zip to SD root, unzip there, then run `install_astro.sh` over ssh |
| Proof produced | MD5s on-device, uptime reset, `build_id`, both source commits, mandatory file SHA-256s | Version screen only — **no proof of a flash** |
| Failure mode | Fails closed at seven phases | Silent: installs nothing and looks fine (#58) |

**Both routes are supported, and documentation must support both.** Which one to use
is decided by what the install has to prove, not by convenience:

- Use the **systematic route** whenever the result is evidence — qualifying a
candidate, closing an issue, or any claim that a specific build is installed. It is
the only route that can distinguish "flashed" from "booted normally after a flash
that did nothing".
- Use the **manual route** for end users, who have no PC tooling and no repo. It is
a supported path for them, but it produces no proof, so a manual install must never
be reported as evidence that a build is installed.

Never mix them in one set of instructions. Every failure recorded under "Traps" below
came from instructions that assumed the reader had the other route's tools.

**Neither route is zero-touch.** Both need exactly one ssh command after the flash, for
the same reason: a flash replaces `appfs`, which deletes `/app/astro` *and*
`/app/network_telnetd.sh` — and that hook is what starts the web UI. The hook is
installed **by** `install_astro.sh`, so it cannot run itself into existence after a
flash. See "Flashing firmware removes the astro kit".

### Why "copy the zip and reboot" is not enough for FwPkt

The on-boot watcher runs `SP_UpgradeCheckFw` against the **extracted tree** at
`/app/sd/FwPkt/`. A bare `FwPkt.zip` sitting there is ignored. This is issue #58 and
it has bitten repeatedly:

> `.67` first attempt staged `FwPkt.zip` and rebooted; the device came back on
> `.66` with the zip untouched and `--verify-only` returned `not-installed`.

Note what makes this dangerous rather than merely broken: nothing reports it. The
device boots normally, the version screen shows the old build, and if you are not
looking for the version you conclude the install worked.

### What a manual route user actually does

`FwPkt.zip` is rooted at `FwPkt/`, so extracting it at the SD root produces exactly
the tree the watcher wants — `/app/sd/FwPkt/camera/{config,uImage,rootfs.ubifs,
appfs.ubifs}`. The reboot alone is the trigger; no marker file or command is needed.

1. Copy `FwPkt.zip` to the SD root and **extract it there**, so the card ends up with
   a `FwPkt/` folder, not a zip. On Windows/macOS double-click works; the device also
   has `/usr/bin/unzip` (busybox) if they can reach it.
2. Copy `polaris-astro.zip` and `polaris-wifi.zip` to the SD root and extract each.
   Both are rooted at their own directory, so they expand to `polaris-astro/` and
   `polaris-wifi/`. Repeat every release. If the release also carries
   `astrometry-indexes.zip`, extract that once — it is ~44 MB and never changes.
3. Reboot. Only the firmware watcher runs at this boot — **nothing installs the astro
   stack for you.** The boot hook that starts the web UI lives at
   `/app/network_telnetd.sh`, which the flash just deleted, and it is created by
   `install_astro.sh`; a script cannot install the hook that is supposed to run it.
   So after this reboot the web UI is down until step 4.
4. Run the installer once, over ssh (the device's AP is `polaris_d13e86`; join it and
   the device is `root@192.168.0.1`):

   ```sh
   ssh root@<polaris ip> /app/sd/polaris-astro/install_astro.sh
   ```

   Expect both `verified every manifest entry` and `boot hook installed`. Then reboot
   again, or open `http://<polaris ip>:8090` once the script has started it.
   Wi-Fi auto-join stays off until the user creates
   `/app/sd/polaris-wifi/autojoin`.

The card mounts `vfat` with `fmask=0022`, so extracted files land `755` and binaries
execute straight off the card — no helper on the user's computer is required.

### Reboot consequences nobody warns about before the reboot

Step 3 says "reboot" as if it were free. It is not, and the effects below are both
invisible from the PC until the device is already gone.

**The address can change, and there is an unreachable window even when nothing is
broken.** If `/app/sd/polaris-wifi/autojoin` exists, the boot hook runs
`polaris-autojoin.sh`, which joins the home network *and moves the AP onto that
network's channel*, restarting `hostapd`. Between the reboot and the completed join
the head answers on neither its AP nor its station address, so probes return "No route
to host". It may also come back on a different DHCP lease. A short wait therefore looks
identical to a bricked install.

Measured on 2026-11-18: after a reboot the head was unreachable for several minutes and
then came back normally — `/app/sd/polaris-wifi/autojoin.log` recorded
`JOINED: wlan1 = 192.168.68.25 (AP still 192.168.0.1)` with the same lease as before.
Nothing was lost; the boot simply takes longer than a naive wait loop assumes. Before
rebooting a device you manage over SSH:

- record that `autojoin` is present and which SSID `wpa.conf` names;
- know the recovery route in advance: join the AP `polaris_d13e86` and reach the head
  at `root@192.168.0.1`;
- wait for the join, not just for the boot — `autojoin.log` is on the SD card and
  survives the reboot, so it is readable after the fact from either address;
- treat "unreachable" as *unknown*, never as failed, and never re-run the installer
  blind in that state.

`install-astro-kit.sh --reboot` prints this before issuing the reboot, and now fails
with exit 6 if the device does not come back on the address it was given. It must not
report success using the pre-reboot probe: that is how a lost device reads as a
finished install.

**Push the whole bundle anyway.** Both kit archives are "repeat every release" — only
`astrometry-indexes.zip` is a one-time copy — so a run that stages fewer than both is
off the supported route regardless of whether it happens to work. `install-astro-kit.sh`
refuses `--no-wifi` unless `--allow-partial` is passed, and records the omission in
`install-receipt.txt` as `kit_omitted=` so an incomplete install cannot look complete
afterwards.

**Extracting `polaris-wifi.zip` on a running, joined device fails part-way.** The
station-mode supplicant executes *off the card*: after a successful join the process is
`/app/sd/polaris-wifi/wpa_supplicant -B -i wlan1 ...`. busybox `unzip` cannot overwrite a
file that is being executed and reports

```
unzip: can't open 'polaris-wifi/wpa_supplicant': Text file busy
```

and exits non-zero, having written everything else. So the card ends up with new wifi
scripts beside an old `wpa_supplicant`, which is exactly the mixed state the "push both
kits" rule exists to prevent — and a user extracting by double-click in Windows sees no
error at all. Extract kit archives on the card **before** the reboot that starts the
stack, or while the head is on its AP with no station join running. If the message does
appear, re-extract after a reboot; it is recoverable, and in practice the binary often
already matches the release so nothing is actually stale — verify by hashing rather than
assuming:

```sh
sha256sum /app/sd/polaris-wifi/wpa_supplicant    # compare with the release SHA256SUMS
```

This is one concrete place where the systematic route is strictly better than the manual
one. `install-astro-kit.sh` stages with `tar` and then runs `sha256sum -c` against
`ASTRO-MANIFEST.sha256` on the device, so a file that could not be overwritten fails the
run with exit 4 instead of being silently skipped. Double-clicking the archive in Windows
reports nothing at all.

Worth being precise about why, because the obvious story is wrong: credentials are not
at risk from a partial astro push. `wpa.conf` lives at `/app/sd/polaris-wifi/wpa.conf`
on the SD card and `polaris-astro.zip` contains no `wpa.conf`, so extracting one archive
over the card cannot remove the other's configuration. The reason to push both is that
the boot hook executes `/app/sd/polaris-wifi/polaris-autojoin.sh` and its binaries, and
shipping a stale copy of those alongside new astro code is an untested combination —
not that omitting them wipes anything.

Check the release directory before writing instructions for a specific candidate:
`astro-v99-wifi-20261108` ships its catalogue as `polaris-astro/catalogue-tiles.ptri`
*inside* `polaris-astro.zip` and publishes no `astrometry-indexes.zip`, whereas earlier
candidates published the indexes separately. Telling a user to fetch a file that is not
in their release is its own kind of silent failure.

### What the manual route cannot do, and what we must say instead

- **It cannot verify.** The device has `sha256sum`, `md5sum`, `cmp` and `unzip`, so a
  determined user could check digests against the release README — but that is not a
  supported step and nobody should be told their install "worked" without it.
- **It cannot prove the flash happened.** A link flap or a failed watcher looks
  identical to a successful boot from the outside. See the traps section below.
- **It cannot roll back.** There is no automatic fallback; recovery means re-flashing
  a known-good packet by the same route.

So when writing user-facing instructions, state the expected version string and tell
them to read it back on the app's info screen. That is the only check available to
them, and pretending otherwise has already produced false "installed" reports.

### What the published README now says, and why it changed

`scripts/publish-astro-candidate.sh` generates the candidate README. Before this
change it told readers to "unzip polaris-astro.zip and polaris-wifi.zip at the SD card
root" and said nothing about `FwPkt`, while its closing line pointed at the systematic
route. That left a user with instructions that install the astro stack and silently do
nothing about the firmware — the exact shape of #58, produced by documentation rather
than code.

The template now states both routes explicitly: Route A (SD card plus one ssh command) covers
extracting `FwPkt/`, the two kit archives, running `install_astro.sh`, rebooting, and
**reading the version back in the app**;
Route B gives the `release-fwpkt.sh` command. The version string is interpolated from
`$DISPLAY_FWVER`, so the check a user can actually perform is stated in the artifact they
hold.

Two caveats on Route A that we should not paper over:

- It is **not** independently tested end-to-end. The mechanism is verified — `FwPkt.zip`
  is rooted at `FwPkt/`, so extraction at the SD root yields the tree the watcher reads,
  and `/usr/bin/unzip` plus `fmask=0022` were confirmed on-device — but nobody has run
  the whole user sequence on a fresh card and confirmed the flash. Until that happens,
  Route A is documented as *what a user with no other option must do*, not as a supported
  install.
- It produces **no proof**. If a candidate needs verified installation, it requires
  Route B in a supervised window. The README's "do not install until…" gate still applies
  to both routes and has not been relaxed.

## The one command

For remote installs, [switch the Polaris AP to 5 GHz before staging](#wi-fi-band-for-remote-flashes)
and restore 2.4 GHz after the last reboot and verification.

```sh
./scripts/release/release-fwpkt.sh out/<candidate-id>
```

Run the current host-aware wake/preflight before this command when the rig may
be asleep:

```sh
./scripts/polaris-preflight.sh --wake --wait 120 --scan 20
```

This is the supported Bluetooth process. It may route host tools through
`flatpak-spawn --host`, verifies a held Bluetooth link rather than trusting a
zero exit from `bluetoothctl connect`, and treats an empty BLE scan as
inconclusive. If the AP is already visible and the identity/SSH checks pass,
deployment can proceed without Bluetooth wake. If Bluetooth is unavailable,
record that as a host wake limitation, not as evidence that the firmware is
dead or that the rig is asleep.

Options: `--skip-trigger` (stage + verify, no reboot), `--allow-busy` (only after
confirming no exposure is in flight), `--max-wait SECS`, `--host IP`,
`--ssh-timeout SECS` (per-probe `ConnectTimeout`, default 25) and
`--preflight-attempts N` (default 6, 10 s apart).

The SSH budget was raised from a hard-coded 5 s because 5 s produced false
negatives on a reachable rig. Measured on the same device minutes apart: one
probe answered in 3.2 s, two timed out at exactly 5.0 s, and one hung past 30 s.
Retries only widen the window; they never turn an unreachable device into a pass,
and the post-reboot uptime proof still fails closed with `exit 5` if it cannot be
obtained. Phase A ("wait for the device to go dark") deliberately keeps a single
short probe — there a fast negative is the evidence we want, and retrying would
make "dark because reflashing" indistinguishable from "flapping".

It performs six phases and fails closed at each:

| # | Phase | Fails closed on |
|---|---|---|
| 0 | Gate | zip digest ≠ `install-manifest.json`; unrecognisable device `FwVer`; camera present (code 286 `state:1`); device already at target version |
| 1 | Pre-flight | SSH unreachable; low space on `/app/sd` |
| 2 | Stage | tar/stream failure; then removes stray `FwPkt.zip`/`.part` |
| 3 | Verify | any `firmwareInfo` MD5 mismatch on-device |
| 4 | Trigger | records `/proc/uptime` before rebooting |
| 5 | Wait | device not back within `--max-wait`; **uptime did not reset** |
| 6 | Confirm | `build_id`, both source commits, display version, or any mandatory file SHA-256 mismatch (`scripts/verify-installed-build.sh`) |

## Why the tree, not the zip (issue #58)

The on-boot watcher consumes the **extracted tree** at `/app/sd/FwPkt/`. Staging
only `FwPkt.zip` is silently ignored. This has repeatedly produced "install
succeeded" reports against a device that never changed:

> `.67` first attempt staged `FwPkt.zip` and rebooted; the device came back on
> `.66` with the zip untouched and `--verify-only` returned `not-installed`.
> — `docs/evidence/o-v17b-install-20261019/INSTALL-VERIFICATION.md`

`release-fwpkt.sh` is the only installer that stages the tree, which is why it is
canonical. The other two stage the zip and are deprecated:

| script | status | why |
|---|---|---|
| `scripts/release/release-fwpkt.sh` | **supported** | stages the tree; verifies MD5s; proves the boot |
| `scripts/o-v17a-autonomous-install.sh` | deprecated | stages `FwPkt.zip` only → ignored by the watcher (#58) |
| `scripts/attempt-fwpkt-install.sh` | deprecated | zip-only; expects a padded zip; fires 812 rather than `/sbin/reboot` |

Their useful gates (manifest digest, device identity, camera-idle check, uptime
proof) have been ported into `release-fwpkt.sh`, so nothing is lost by using it.

## Traps that produced false "installed" verdicts

**1. An AP-link flap is not a reboot.** During the `.67` install, SSH vanished
several times and each "went dark" looked like a flash. It was not: Mlog kept
writing fresh lines, Clog was empty, there were zero `FwPkt`/`upgrade`/`SYS_REBOOT`
lines, and `/proc/uptime` kept climbing past 27,000 s continuously since boot.
`/sbin/reboot` was killed mid-flap before it ran.

The installer now records `/proc/uptime` before rebooting and **requires it to be
lower afterwards**. If it is not, the script exits 5 and says plainly that nothing
was installed. Do not override this.

**2. Never compare `/app/FwVer` alone.** It does not contain the build_id. An older
script compared the wrong fields and turned a mismatch into a warning, which let a
test against `o-v15i` be reported as a test of a later candidate. Confirmation goes
through `scripts/verify-installed-build.sh`, which compares build_id, both source
commits, the display version, and every mandatory file's SHA-256.

**3. The wire port multiplexes telemetry onto any socket.** Querying code 286
(camera state) on port 9090 usually returns whatever is already buffered — the
device's continuous `284@mode:...` gimbal and `517@yaw:...` attitude frames — not a
camera answer. Reading the whole reply as camera state makes every install look
busy or unrecognisable. The installer splits the reply on `#`, takes only the frame
starting `286@`, and treats "no 286 frame" as idle (nothing answered the camera
query). Only an explicit `286@...state:1` blocks a reboot.

**4. `installed-verified` says nothing about the astro kit.** Upgrading the rig to
`.104` with `release-fwpkt.sh` printed `Install status: installed-verified`,
`build_id=v104`, `display_fwver=6.0.0.54.104` and `SP_EVENT_UPGRADE_SUCCESS` in
Mlog — all true, all about the firmware alone. Afterwards `/app/astro` was empty,
there was no boot hook, and port 8090 refused connections. The installer never
mentions `/app/astro`, so a green run reads as "the device is ready" when the plate
solver is gone entirely. See the next section.

## Flashing firmware removes the astro kit

Flashing replaces the whole `appfs` volume, and `/app/astro` lives on it. So every
firmware flash deletes the astro stack **and** the boot hook that starts it:

```
before .104:  /app/astro/polaris-httpd present, /app/network_telnetd.sh = astro boot hook
after  .104:  /app/astro absent, /app/network_telnetd.sh absent, port 8090 closed
```

`release-fwpkt.sh` now does this itself as phase 7: after a confirmed flash it
runs `scripts/release/install-astro-kit.sh`, which stages the kit, verifies every
staged byte against `ASTRO-MANIFEST.sha256`, runs `install_astro.sh`, reboots so
the new boot hook fires, and **fails closed unless port 8090 is actually
serving**. Pass `--no-kit` only when deliberately leaving the solver off, and the
script will say so. To run the step on its own:

```sh
./scripts/release/install-astro-kit.sh out/<candidate> --no-indexes --reboot
```

Route A step 4 and Route B still need `install_astro.sh` re-run after the flash,
on every release, not just the first. Confirm it took by opening
`http://<polaris ip>:8090` — a correct firmware version in the app is not evidence
that the kit came back.

**Stage with tar over ssh, never `scp`.** The device's sshd has no `sftp-server`
subsystem, so `scp` dies with `scp: Connection closed`, and legacy `scp -O` hangs.
This is why `release-fwpkt.sh` streams `FwPkt/` as one tar archive over a single
ssh session, and why the kit installer does the same:

```sh
tar czf - polaris-astro | ssh root@<ip> 'tar xzf - -C /app/sd && sync'
```

Hand staging has also tended to copy `polaris-astro/` only, leaving a stale
`polaris-wifi/` on the card. The installer stages both by default and skips only
the ~1 GB of astrometry indexes, which survive a flash because they live on the
card.

**`/app` is 68 MB and a flashed image uses most of it.** Measured on the rig after
the `.104` flash: `ubi1:ubifs 68.0M 68.0M 12.0K 100% /app`. `install_astro.sh`
copied the 20 MB catalogue into `/app/astro`, hit `cp: write error: No space left
on device`, and — because it runs under `set -e` and the catalogue copy sat *before*
the boot hook — died there. The binaries had already landed, so the device looked
installed while nothing could start. Two fixes:

- The boot hook is now installed immediately after the manifest check, while space
  is guaranteed, so a later failure costs optional data rather than autostart.
- The catalogue copies go through `copy_optional()`, which reports what did not fit
  and continues. Every consumer — `polaris-align.sh`, `polaris-guide.sh`,
  `polaris-frame-watch.sh`, `polaris-autosolve.sh`, `polaris-astro-boot.sh` — reads
  tiles from `/app/sd/polaris-astro/`, never from `/app/astro/`, so the mirror was
  dead weight. Removing it on the rig took `/app` from 100% to 83%.

Reproduced in `container/astro/test-install-enospc.sh`, which stubs `cp` to fail
only on the optional payloads. Against the pre-fix installer it fails exactly as the
device did — `polaris-httpd` installed, boot hook missing, exit 1.

**No shipped astro candidate had a manifest.** `install_astro.sh` compares bytes
against `polaris-astro.manifest`, and `build-astro-bundle.sh` has always generated
one and failed closed if empty. But production runs
`scripts/build-astro-candidate.sh`, which never created it — so every astro
candidate published to date shipped `polaris-astro.zip` without one, the installer
printed "installed files are unverified", and byte comparison silently never ran.
That is the #292 silent no-op returning through packaging rather than code.

Two bugs hid behind each other once it was fixed. `sha256sum` separates hash and
name with **two** spaces, so the existing `${line#* }` parse left a leading space on
every name and all 37 entries compared unequal; and scripts were copied *after*
verification even though the manifest lists `*.sh`, so shipping a manifest would have
made every install exit 1. Both are fixed, and `build-doctor.sh` section 8 now
asserts the ordering statically, before a build starts.

## Do not copy files into `/app` directly

`/app` is a writable UBIFS volume (`ubi1:ubifs on /app type ubifs (rw,relatime)`),
so `scp` into `/app/lib/stage2/` appears to work and the device reports the new
version. It is not an install:

- The NAND `appfs` image still holds the previous firmware, so the running system
  and the flashed image disagree. Any later full reflash silently reverts the
  change while the provenance file still claims the newer build.
- No `firmwareInfo` MD5 verification happens, so a truncated transfer boots.
- Nothing proves the boot was real, and no upgrade record is written.

**Do not use file ownership to tell a copy from a flash.** Both `.70` and a freshly
flashed `.71` show `/app/FwVer` and the camlibs owned by uid `1000`, because the
`appfs` image itself is built with that ownership. The reliable discriminators are:
the installer's uptime-reset proof, an `SP_EVENT_UPGRADE_SUCCESS` line in Mlog, and
`SP_DelUpgradeFiles` removing `/app/sd/FwPkt` after a successful flash.

**Evidence of the drift:** `.70` (`o-v17e-bulb-darkframe-poll-20261025`) runs on the
rig, and its only artifact directory `docs/evidence/o-v17e-flash-20261025/` contains
a single `byte-diff.txt` — no flash record, no MD5 verification output, no reboot
proof. Mlog has since rotated, so whether it was flashed or copied can no longer be
determined from the device. That ambiguity is exactly what this process removes:
`.71` has a complete record (see `docs/evidence/o-v18a-install-20261026/`).

Direct copies are acceptable **only** as a temporary diagnostic explicitly
authorised by the user, and they invalidate qualification evidence for that
candidate (see `AGENTS.md`). Record it in the candidate's `SUMMARY.md` when done.

## Card filesystem: FAT32, and why a flash cannot fix an unreadable card

The head runs **Linux 4.9.37** (`docs/evidence/usb-compat-off-2026-09-29/dmesg-current-boot.txt`:
`Linux version 4.9.37 (win@win) ... ARMv7`). The only card mount ever captured from it is
vfat:

```
/dev/mmcblk0p1 on /app/sd type vfat (rw,relatime,...,errors=continue)
```

Mainline Linux gained an exFAT driver in **5.4**, so a 4.9 kernel supports exFAT only if
the vendor backported it. **Whether this one did has not been checked** — no
`/proc/filesystems`, `lsmod` or kernel-config capture exists in the evidence base. FAT32 is
known good, so use it rather than gambling on the backport question.

**A flash cannot add filesystem support.** Two independent reasons:

1. **We never ship a new kernel.** The kernel is `uImage`, and every packet this project
   builds carries stock `uImage` bytes — verified by comparing `firmwareInfo` MD5s against
   `firmware/FwPkt.zip`: `uImage`, `rootfs`, `config`, `polaris403` and `polaris413` are all
   identical to stock, and **only `appfs` differs**. All our changes live in `appfs`. So no
   release of ours can change which filesystems the head understands.
2. **The card must be readable before anything on it runs.** The firmware watcher is
   already-running code reading `/app/sd`; a driver that would let it read the card would
   have to come from the card. Modules *can* load on this device — `Mlog` records
   `HI_insmod` inserting `/app/kpmod/*.ko` (e.g. `rfkill.ko`, which fails with `Cannot
   allocate memory`) — but that is the head loading its own drivers from `/app`, not from
   the SD card, and it happens after the mount either way.

So an unsupported card format is not recoverable by installing anything: it fails before
installation begins.

**The failure is silent.** If the head cannot mount the card, `/app/sd` is empty, the
watcher finds no `FwPkt/`, nothing flashes, and the device boots normally on the old
firmware — indistinguishable from a successful install unless the version is read. This is
the same class of failure as a doubled folder (see "Why the tree, not the zip") and the
same class as a truncated payload.

Check over ssh before concluding an install failed for another reason:

```sh
cat /proc/filesystems | grep -iE 'fat|exfat'
ls -la /app/sd
df -k /app/sd
```

If `/app/sd` lists the folders, the card is readable whatever its format. If it is empty
while Windows or macOS clearly shows the folders, the head cannot mount that filesystem —
reformat as FAT32 and copy again. Windows offers exFAT by default above 32 GB, so a large
card usually needs reformatting explicitly:

```
format X: /FS:FAT32
```

The card is mounted vfat with `fmask=0022`, which gives extracted files mode 755 so
binaries run straight off the card. A filesystem mounted read-only, or not mounted at all,
produces the same silent no-flash.

## Card capacity and phased staging

**Assumption for all future work: the SD card is 1 GB or larger.** Every install, test
and instruction in this project may assume that. All four payloads together need ~162 MB
(~175 MB after FAT32 cluster rounding), which fits a 1 GB card with room to spare, so on a
normal card there is no reason to phase the staging — extract all four at the SD root and
reboot. Phasing described below exists for abnormally small filesystems, not for ordinary
cards.

Do not read the figures in this section as a limit of the head. `/app/sd` is whatever
filesystem sits on the card that is inserted; a 1 GB card gives roughly 975 MB. The
"118 MB filesystem" below is an observation from one particular card, not a property of
the device, and its provenance is not recorded here. What is recorded, in the install
checklist, is that a card formatted by the camera can present a filesystem far smaller
than the card's advertised capacity — so where capacity actually matters, read
`df -k /app/sd` rather than assuming either number.

`/app/sd` is mounted vfat with **`errors=continue`**:

```
/dev/mmcblk0p1 on /app/sd type vfat (rw,relatime,...,errors=continue)
```

The kernel does not abort or remount read-only when the card fills or returns a
metadata error. A write that cannot be satisfied **reports success and truncates
the file**. `release-fwpkt.sh` verifies staged bytes with `firmwareInfo` MD5s
after staging, so a truncated packet is caught — but only if staging is
attempted at all, and only before the reboot. A card that is merely *nearly*
full is the dangerous case, because the largest member can truncate while the
smaller ones verify clean.

Measured from the published `6.0.0.54.106` packet (extracted bytes, not zip
size):

| Payload | Extracted |
|---|---|
| `FwPkt/` tree | 87,728 KB (`appfs.ubifs` alone is 64,356,352 B) |
| `polaris-astro/` | 19,770 KB |
| `polaris-wifi/` | 3,924 KB |
| `astrometry/` indexes | 45,135 KB |

`release-fwpkt.sh` now **fails closed** before staging if free space on `/app/sd`
is below the tree size plus 10% (FAT32 rounds every file up to its cluster, and
the watcher writes a log beside the tree while consuming it). Previously it only
printed `WARN: low space` and continued.

**Phased staging is only needed on an abnormally small filesystem.** With the 1 GB
minimum assumed above, all four payloads fit at once and there is no reason to phase.
The sequence below is for the case where `df -k /app/sd` reports less than ~200 MB —
which happens when the camera has formatted the card into a small filesystem, not
because of anything intrinsic to the head. The on-boot watcher's `SP_DelUpgradeFiles`
step removes `/app/sd/FwPkt` after a successful flash, so the ~86 MB the firmware
consumes is returned before the astro kit needs the card. Sequence:

1. Stage **only** the `FwPkt/` tree and flash. The gate needs ~94 MB free for
   `.106`. The figures quoted in this sequence — a 118 MB filesystem with 115 MB free,
   passing with ~21 MB spare — are one such small test card, recorded to demonstrate the
   failure mode. They are not the head's capacity and must not be quoted as it.
2. Confirm the flash (uptime reset, `SP_EVENT_UPGRADE_SUCCESS`, and
   `/app/sd/FwPkt` gone — that last one is both proof of a real flash and the
   signal that space has been reclaimed).
3. Then run `scripts/release/install-astro-kit.sh`. `polaris-astro` alone needs
   ~21 MB, `polaris-astro` + `polaris-wifi` ~26 MB, and adding the indexes ~74 MB;
   all three fit in 115 MB free.

Do **not** stage the firmware tree and the astro kit together where `df -k /app/sd`
reports under ~200 MB: the combined payload exceeds that filesystem, and with
`errors=continue` the failure can present as a successful stage. This is a check against
the *measured* free space, not against the card's advertised size — on a 1 GB card the
combined payload fits and staging everything at once is correct.

`install-astro-kit.sh` separately requires **≥3 MB free on `/app`** (a 68 MB
ubifs) because `install_astro.sh` copies binaries there before writing the boot
hook; a short write after the binaries skips autostart (issue #312). After a
flash `/app` is nearly full — check `df -k /app` and free space before the kit
step rather than letting the gate abort mid-install.

## Registry coverage

Checklist item 1 requires a row in `docs/FWPKT-PROVENANCE-CONTRACT.md` before
staging. Two facts about that requirement, both learned the hard way:

1. **Nothing enforces it.** No script reads the provenance table.
   `release-fwpkt.sh` only reads `build-source-provenance.txt` for a `build_id`.
   The rule is documentation-only, which is how `.104` and `.105` were flashed
   with no row at all. Rows for `.104`, `.105` and `.106` were added
   retroactively on 2026-11-11 from digests re-read out of the published
   artifacts, so the table is now continuous through `.106`.
2. **The Astro flow does not claim versions.** `build-astro-candidate.sh` takes
   `--display-fwver` as an argument and nothing writes back to
   `docs/RELEASE-VERSION-STATE.md`. Two builds can therefore carry the same
   display version. This has happened at `.97` (issue #169) and again at `.106`,
   where an unpublished local build declares the same version with a different
   driver pin and a different zip digest. **Identify a candidate by zip SHA-256,
   never by display version.**

Before staging anything, confirm the zip digest against the registry row. For
`.106` that is `273c697a3465b13bd0ba780f184ae7632c2d5b738688ccce2a92d0dfabc3415e`
(68,407,830 bytes).

## Release process wiring

`scripts/build-release-candidate.sh` now does two things so install cannot be
forgotten or improvised:

1. Prints the exact command for the candidate it just built:
   `== 6. install this candidate (the only supported path) ==`
   That phrase means the only supported *installer script* — it does not exclude
   Route A, which is the supported route for end users who have no PC tooling.
2. Writes `install-status.txt` next to the candidate with `install_command` and
   `install_status=not-installed`. After phase 6 passes, the supported
   `release-fwpkt.sh` installer changes that status to `installed-verified` and
   writes `install-receipt.txt` with the target, device version, ZIP digest, and
   reboot evidence. A staged-only or fire-and-forget run never gets that status.

   It is a separate file on purpose. `build-source-provenance.txt` is written
   inside the patcher container and arrives owned by `nfsnobody`, so appending to
   it from the host fails with `EACCES`; under `set -e` that aborted the build
   *after* publishing, which is what happened on `.72`.

## Arm the keepalive before touching the device

**Binding for every agent session that talks to a Polaris, install or not.** Start
`scripts/polaris-bt-keepalive.sh` in the background *before* the first SSH command,
and leave it running until the work is finished and verified.

```sh
nohup scripts/polaris-bt-keepalive.sh > /tmp/polaris-bt-keepalive.out 2>&1 &
tail -f /tmp/polaris-bt-keepalive.log     # wait for phase=ssh-up
```

The reason is not tidiness — it is that **losing the radio has no remote recovery
path**. Three documented behaviours combine into that:

| mechanism | effect | source |
|---|---|---|
| Wi-Fi auto-off | 60 s after the *last registered* client leaves, the firmware powers the radio down and unloads `bcmdhd_wlan`. The SSID disappears; ssh, :8090, Alpaca and LX200 all go with it. | `docs/ASTRO.md`, "The Wi-Fi turns itself off 60 seconds after the app disconnects" |
| AP idle timer | ~5 min with no traffic on TCP 9090. Polling 284/822 does **not** reset it. | `scripts/polaris-bt-keepalive.sh` header, `KEEPALIVE-WAKE-INVESTIGATION-2026-09-07` |
| Bluetooth visibility varies | Earlier LE scans failed. On 1 January 2027, scanning and connecting in one BlueZ session was followed by successful Wi-Fi association even after a profile error. | [Exact recovery commands](../.github/skills/polaris-debugging/SKILL.md#5-starting-the-device-with-bluetooth-connecting-wirelessly-incl-sandbox) · [Earlier negative evidence](evidence/rig-le-advertising-absent-20261027/SUMMARY.md) |

Keep the session alive. Each short-lived SSH session ends with a client
leaving and Bluetooth recovery is not guaranteed.

Two distinct mechanisms, both worth having — they guard different timers:

- **Device-side Keep Awake** waits for alignment before registering a Wi-Fi
  client with `1&808&2&type:0;#`. On an unaligned head, even a running helper
  can leave the radio subject to auto-off after about 60 seconds. For an
  approved bench session see [Force Awake and verification](../.github/skills/polaris-debugging/SKILL.md#hold-wi-fi-after-a-successful-wake).
  The override persists, uses battery and can cause a compass prompt.
- **Host-side `polaris-bt-keepalive.sh`** sends `1&266&0&#` on 9090 and
  attempts to retain a GATT link. A successful ping does not register a
  Wi-Fi client. Read the terminal `phase=` line and check for later drops.
  Possible phases include
  `ssh-up`, `joined-ssh-down`, `not-advertising`, `connect-aborted`,
  `ap-not-visible`, `control-up`. For `not-advertising`, try the single-session
  scan and connect above before requesting a physical wake.

### What this cost on 2026-11-12 (v107)

The flash itself verified clean — `4.0.0.32 → 6.0.0.54.107`, uptime reset, all 11
mandatory files SHA-256 matched, kit auto-starting on :8090 after a cold boot. Then
access was lost and never came back:

```
20:06:02Z  flash reboot issued          (uptime 2934.06, FwVer 4.0.0.32)
20:07:19Z  AP associated                (boot #1, uptime 57.28)
20:12:13Z  reboot #2 issued deliberately, to test boot-hook persistence
20:12:18Z  AP dropped                   (this one was our own reboot)
20:13:14Z  last confirmed alive         (canary PROBE-DONE, camera answered, rxerr 0)
20:13:29Z  AP gone                      (never re-associated; ssid-not-found at 20:14:19)
```

About **6 minutes of usable uptime** across two boots, and the cause of the final
drop is *not established* — no client ever registered via 808, so the 60 s rule has
nothing to hang on, and `rxerr` was 0 at the last healthy read. Diagnosing it needed
`/app/Mlog.txt`, which needed the device, which needed a power cycle. That is the
whole point of arming the keepalive first: the verification window is short and the
cost of losing it is physical access.

Batch post-flash verification into one session rather than bursty one-shots, and do
not reboot a second time until the checks that need the reboot are queued up.

## Wi-Fi band for remote flashes

Use 5 GHz for the transfer and return to 2.4 GHz for operating range.
The installer does not switch bands automatically.

1. With the workstation near the head, verify the Polaris identity and
   keepalive. Check the actual association with `iw dev wlp8s0 link`.
   If needed, select **5 GHz** in the Polaris Wi-Fi band control before
   starting the installer. Expect a disconnect when the AP changes band.
2. Rejoin the saved Polaris network. Confirm the expected BSSID, a
   5 GHz frequency in MHz, and `ip route get 192.168.0.1` via `wlp8s0`.
   Confirm keepalive and read `/app/FwVer` again. Record the frequency.
   If 5 GHz is unavailable or unstable, record the reason and use a
   verified stable 2.4 GHz connection.
3. Leave the band alone throughout staging, checks, reboots and kit
   installation. After a reboot look for the AP on either band.
4. Once the installer has finished and the head is stable, select
   **2.4 GHz** if needed, even if the session began on 5 GHz. Recheck
   association, frequency, route, keepalive and firmware as above.
   Confirm the Web UI still responds for Astro installs. Record the
   final frequency or flag restoration as pending if unreachable.
   After an aborted install, wait until any active transfer or update
   has stopped before restoring the band.

Use the measured frequency to verify each change. Historical reports
disagree on the numeric band codes. Do not edit hostapd files on the head.

## Checklist for every install

0. **Restore packet for the *currently installed* release is on hand and digest-verified.** `/app`
   and `/` are writable UBIFS (`ubi1:ubifs on /app`) — there is no read-only image, no A/B slot and
   no automatic fallback, so a flash cannot be undone by rebooting. Read the installed identity and
   its `install-receipt.txt`, locate the zip that produced it, and confirm its SHA-256 matches the
   receipt's `zip_sha256`. If it does not exist, stop: flashing now makes the current state
   unrecoverable. Record the restore packet path + digests in this flash's evidence. See AGENTS.md
   "Patching must always be reversible".
1. **Keepalive armed and `phase=ssh-up`** (see "Arm the keepalive before touching
   the device"). This precedes staging; there is no remote recovery once the radio
   drops.
1. Candidate has a registry row in `docs/FWPKT-PROVENANCE-CONTRACT.md` (zip MD5 +
   SHA-256, appfs MD5, both commit links). No row → do not stage. Confirm the zip
   digest matches the row before staging: display version alone cannot identify a
   candidate (see "Registry coverage").
2. `/app/sd` has room for the extracted `FwPkt/` tree plus 10%. The installer
   checks this and refuses to stage if it does not (see "Card capacity and phased
   staging"). A card formatted by the camera can be far smaller than the card's
   advertised capacity — read `df -k /app/sd`, do not assume.
3. `install-manifest.json` present and zip digest matches (the installer checks
   this; it must never be bypassed).
4. Camera idle, or `--allow-busy` only after confirming no exposure is in flight.
5. [Verify the transfer band](#wi-fi-band-for-remote-flashes) before running
   the installer. Do not interrupt the 5–10 min dark period.
6. Confirm phase 6 passed and uptime reset was reported.
7. Confirm the installer wrote `install_status=installed-verified` and
   `install-receipt.txt`; add the dated install record to `docs/CURRENT-STATE.md`,
   and save evidence under `docs/evidence/<candidate>-install-<date>/`.
8. If the candidate carries an astro kit, re-run `install_astro.sh` after the flash
   and confirm it printed both `boot hook installed` and `verified every manifest
   entry`. "installed files are unverified" means the card holds an older kit.
   Check `df -k /app` first: a flash leaves `/app` nearly full, and issue #312
   costs autostart on a short write there. Confirm `/app/sd/FwPkt` is gone — that
   is both proof of a real flash and the signal that space has been reclaimed.
9. Open `http://<polaris ip>:8090`. The web UI is the only proof the kit survived
   the flash; `installed-verified` on its own does not cover it.
10. Restore and verify 2.4 GHz for range before handing back the head.

## Related

- `docs/FWPKT-PROVENANCE-CONTRACT.md` — artifact registry and handoff values
- `docs/LIBGPHOTO2-UPGRADE-PROCESS.md` — building a candidate
- `scripts/verify-installed-build.sh` — the fail-closed identity comparison
- `docs/evidence/o-v17b-install-20261019/INSTALL-VERIFICATION.md` — both traps, in full
- `container/astro/test-install-enospc.sh` — reproduces the full-`/app` install failure
  and asserts the boot hook survives it (`NOSPACE=0` runs the happy path,
  `WITH_MANIFEST=1 TAMPER=1` asserts a stale binary is rejected)

### Verified SD unmount before installer reboot (#401)

For an installer-triggered reboot both workstation entry points send
`scripts/release/clean-sd-reboot.sh` over SSH. No script is installed on the head.
Expect the normal SD partition on /app/sd. The helper stops the two diagnostic
recorders, waits for exit, syncs, requests a regular unmount and checks the mount
table again. A busy volume blocks reboot. The pre-existing uptime and identity
checks still apply. Inspect the optional FAT32 boot-sector byte at offset 65
separately. A successful unmount can leave a previously dirty volume flagged.

Missing `POLARIS_SD_UNMOUNTED` or a command failure stops the installer.
Re-check the AP, route, firmware, uptime, mount table and open SD handles.
The diagnostic writers may be stopped and a verified FwPkt may already be
staged. Do not stage again or force an unmount. If the card is still mounted,
resolve the active operation and verify the staged tree before resuming the
documented reboot procedure. If the card is absent from the mount table,
check whether reboot already started before intervening. A kit transfer must
never target the bare /app/sd directory on internal flash.

### Controlled stock SD comparison (4.0.0.32 and v141 only)

This experiment deliberately removes the patched camera stack and Astro during
the control interval. There is no stock Pentax qualification. Ordinary installs
continue to reject stock firmware. The only comparison pair accepted by
`scripts/release/release-fwpkt.sh TARGET --stock-control-peer CURRENT` is the
original May 2025 Benro packet and the exact v141 timing build. CURRENT must
be the installation being left, including its verified firmware receipt.
Reverse the arguments for recovery. Neither direction permits a busy override,
a skipped trigger or verification, or kit suppression.

Use the normal preflight, backup, power, identity, keepalive, package gates and
clean unmount rules above for both transitions. Confirm a recovery operator can
reach the head if the radio or boot path fails. A 9090 session cannot wake a
powered-off radio. Save both receipts outside the build directories before
reinstalling. Do not try a second flash after an inconclusive first reboot.

The unmodified original archive lacks a top-level FwPkt/FwVer. Prepare a clean
workstation directory named benro-stock-4.0.0.32 containing firmware/FwPkt.zip
as FwPkt.zip, its unchanged extracted FwPkt directory, and a copy of
scripts/release/stock-4.0.0.32.json named install-manifest.json alongside the
ZIP. Its version and seven hashes come from the original application image.
The packet SHA-256 must equal the full value in firmware/SOURCE.md. Do not
insert files into FwPkt or generate a patcher build ID for the vendor runtime.

The comparison verifier pins both manifests and checks both ZIPs and every
extracted member before any staging. The source receipt and mandatory live
hashes must agree. The normal v141 candidate and post-install verification
remain mandatory. Stock verification uses its original file hashes and checks
that the Stage-2, Astro and provenance paths are absent. The receipt uses the
packet identifier for stock. It is not a vendor-supplied runtime ID.

On stock, independently confirm control traffic, keep the matching AP and
route under observation and verify card identity before any separately
authorised format. Preserve both FATs, the boot sector and directory sizes
before and after normal traffic. Avoid capture if the stock camera is
unrecognised or locked in Bulb. Preserve new user data before recovery.
Provision verified indexes and settings before returning to v141. After
restoration verify the kit, HTTP, camera identity and files again.
