# Session handoff — 2026-12-23 22:14Z (paused until next session)

## Banked & verified (device-independent, committed + pushed)
- #420 code + tests: loader publishes cached exposure-mode dial -> polaris-httpd
  GET /api/exposure-mode -> canary-probe reads it over HTTP with no USB claim.
  Gate-green. Commit 76f7f682.
- Kit astro-v139-exposure-cache-20261223 (6.0.0.54.139): built GREEN 37/0/1,
  published to PrivateResearch a058b6981, REMOTE-VERIFIED byte-for-byte
  (FwPkt.zip 04ac2356cb4ef0fcf64160064c89cf9875b7ac2780f18724a6fc0629218c9f07,
   astro-bundle.tar.gz 7de4c0b775249c4624f9ac608ba284f2e2778447feda68ceff3d0b451024948f).
  Recorded in docs/FWPKT-PROVENANCE-CONTRACT.md.
- libgphoto2 main synced to origin (34e1bb90f), clean, and identical to the
  git_commit recorded in the kit's build-source-provenance.txt -- so the published
  kit is reproducible from this checkout with no drift.
- Patcher origin/main at e125c29; working tree clean (0 uncommitted). Landed since
  the kit was published: 56a12b0 handoff, 8241c49 #420 ships in two halves,
  078fd3f resume is one command, 4055764 wedge diagnosis, 30121ea defect note,
  51d0d82 installer abort fix + test, e125c29 this record.
  Changed paths are docs/, tests/ and scripts/release/release-fwpkt.sh. That last one
  is a HOST-SIDE installer that runs on the workstation; it is not in install-manifest.json
  and nothing from it is copied to the device, so the published kit and its digests above
  are unaffected and still current. But note the fix is therefore NOT inside the published
  kit -- it only takes effect when flashing from this checkout, which is what the resume
  commands below do.

## Blocked on device (needs physical power cycle)
Since the v138 flash (reboot 06:50Z) sshd :22 and astro :8090 have been unreachable,
station MAC 48:e7:da:d4:b5:73 is not on the LAN, and no polaris_* AP appears in a
rescan. An earlier note called this "AP web :80 only" -- that was wrong; see the
correction under DIAGNOSIS below, :80 on 192.168.0.1 is the ISP router.
So the head's actual state is UNKNOWN: it may be dark, flashed-but-hookless, or simply
radio-asleep, and these cannot be told apart remotely while ssh is down.
Recovery per docs/FIRMWARE-INSTALL-PROCESS.md = physical power cycle (not remote).

## CORRECTION (verified from the published bytes, not assumed)
#420 ships in TWO halves on TWO different routes. Installing the kit alone is
NOT sufficient and would give a misleading test result.
  - READ half  (GET /api/exposure-mode) is in polaris-httpd, which ships in the
    SD kit. Confirmed: strings on the bundle's polaris-httpd finds the route.
  - WRITE half (loader publishing the cache) is in libpolaris_stage2.so, which
    ships in appfs via the FwPkt flash route. Confirmed by extracting appfs with
    ubireader (the gate's own tool): lib/stage2/libpolaris_stage2.so contains
    "%s/exposure-mode-cache" and "%s/exposure-mode-cache.tmp.%d", and its SHA-256
    27cbfc03d876cdab9275b1e2f1d9f83041119187173ccdfc8ab9224c5fb2f76b matches the
    install-manifest entry byte-for-byte.
  - publish_exposure_cache() was introduced by 76f7f68, which is NOT an ancestor
    of v138's patcher commit 3653021. So the appfs currently on the device (v138)
    has NO cache publisher.
  - Therefore kit-only => endpoint exists but nothing ever writes the cache =>
    available:false forever, canary-probe falls back to the SSH gphoto2 path and
    fails with -53. That looks like a #420 failure but is really a missing flash.
  - Note: raw `strings` on appfs.ubifs is NOT a valid check (LZO/zlib compressed;
    even the build-asserted marker stage2_model_uses_r5_shims scores 0). Use
    ubireader_extract_files.

## DIAGNOSIS OF THE WEDGE (from docs/evidence/polaris-v138-install-20261223/)
The v138 flash log shows phases 1-4 all PASSED: identity PASS, FwPkt/ tree staged,
firmwareInfo MD5s verified ON THE DEVICE, SD unmounted cleanly (POLARIS_SD_UNMOUNTED),
reboot sent. Then phase [5/6] waited the full 900s and the device never returned:
  "WARN: device not back after 900s" / "ERROR: cannot read uptime after reboot -
   cannot prove the flash ran."
The log ENDS there, so the chained kit install in phase [7/7] NEVER RAN.

docs/FIRMWARE-INSTALL-PROCESS.md says a flash deletes /app/network_telnetd.sh (the
boot hook that starts the web UI) and only install_astro.sh recreates it, and that
nothing installs the astro stack at the post-flash boot. That is consistent with :22
and :8090 both being down.

CORRECTION TO AN EARLIER VERSION OF THIS DIAGNOSIS: it claimed ":80 OPEN (polestar_app
still serving)" as evidence of a partial boot. That was WRONG and is exactly the trap
documented in docs/ISSUE-WBS-2026-11-14.md section 1.1. Verified directly:
  - ip route get 192.168.0.1 -> via 192.168.68.1 dev enp11s0 (this host is on
    192.168.68.89/22, so 192.168.0.1 is NOT local; it goes out through the gateway)
  - GET http://192.168.0.1/ -> 302 to /login.html, Server: GoAhead-Webs,
    <title>Log in to Common Router - Hitron Technologies</title>
So :80 on that address is the ISP modem/router, not the head. Nothing in this repo
treats :80 as head evidence -- install-astro-kit.sh gates on :8090 alone.

Therefore we have NO positive evidence of the head's state at all. Two explanations
remain equally live and cannot be distinguished remotely right now:
  (a) flashed to .138 but left without /app/astro and its boot hook by the skipped
      phase [7/7], and/or
  (b) plain radio sleep -- the firmware powers Wi-Fi down 60s after the last client
      disconnects, and wifi-keepalive deliberately will not hold a connection while
      the mount is unaligned (ISSUE-WBS-2026-11-14 section 1).
A nmcli rescan found no polaris_* AP in range, which is consistent with either (the
AP is off when the head is dark OR when its radio is asleep). Note the station MAC
check was never conclusive either: the head only appears on the LAN when it has
autojoined our network, which requires /app/sd/polaris-wifi/autojoin to exist.

What is actually known: the v138 flash was staged and verified on-device, the SD was
unmounted cleanly, a reboot was sent, and the script never got proof of a reboot.

DO NOT blindly re-flash. After the power cycle, read FwVer first (cheap, harmless):
  ssh -o ConnectTimeout=25 root@192.168.0.1 'cat /app/FwVer; ls -l /app/network_telnetd.sh'
  - If it reports 6.0.0.54.138 -> the v138 flash DID land and the wedge is just the
    kit/boot-hook step that never ran. #420 still needs a .139 flash for the write
    half, but you now know the previous flash worked and NAND writes are viable.
  - If it reports 6.0.0.54.137 -> the flash never applied; treat this as a failed
    reflash and expect the same failure mode to repeat.

TRAP THAT CAUSED THIS: release-fwpkt.sh waits --max-wait (default 900s) for the
device to return BEFORE phase [7/7]. If it times out, the kit is never installed and
the device is left in exactly this partial-boot state with no boot hook. A NAND
reflash plus kit install plus reboot can exceed 900s. So when flashing:
  ./scripts/release/release-fwpkt.sh out/astro-v139-exposure-cache-20261223 --max-wait 2400
and if the log shows the device did not return, run the kit install yourself once
ssh is back rather than assuming [7/7] completed:
  ./scripts/release/install-astro-kit.sh out/astro-v139-exposure-cache-20261223 --no-indexes --reboot

## Resume next session (after "head is up"), from repo root:
  # STEP 0 - cheap, harmless, and decides everything else. Read FwVer over ssh
  # BEFORE flashing (see DIAGNOSIS above). It tells you whether the v138 flash
  # actually landed and whether NAND reflashing on this unit is viable at all.
  ssh -o ConnectTimeout=25 root@192.168.0.1 'cat /app/FwVer; ls -l /app/network_telnetd.sh'

  # STEP 1 - one command for the rest. release-fwpkt.sh is the canonical installer
  # and already chains: gate -> stage FwPkt/ tree -> on-device MD5 verify ->
  # reboot -> wait for return -> [7/7] install-astro-kit.sh --no-indexes --reboot
  # -> [7/7] verify-installed-build.sh. Verified in the script at lines ~605-612,
  # not inferred from its header comment.
  # --max-wait 2400 is REQUIRED, not optional: the default 900s is what caused the
  # current wedge. The device never returned inside 900s, so phase [7/7] was skipped
  # and the kit + boot hook were never installed.
  ./scripts/release/release-fwpkt.sh out/astro-v139-exposure-cache-20261223 --max-wait 2400

  # Do NOT follow it with a manual install-astro-kit.sh / verify-installed-build.sh:
  # that re-installs the kit and re-verifies, costing an extra reboot cycle for no
  # benefit. This is the same hand-written-sequence drift that issue #58 documents.
  # EXCEPTION: if the flash log again shows "device not back after <N>s", then [7/7]
  # did NOT run. In that case, once ssh is back, install the kit yourself:
  #   ./scripts/release/install-astro-kit.sh out/astro-v139-exposure-cache-20261223 --no-indexes --reboot
  # Only add --no-kit if you deliberately want to stage firmware without the kit;
  # the script then warns that :8090 stays closed until the kit is installed.

Then K-1 II API tests: confirm GET /api/exposure-mode returns available:true with
plausible age_ms while pgphoto holds the camera, and canary-probe.py reads the dial
via the loader cache with no -53 USB-claim failure.
If available:false after a correct flash + kit install, check that the loader has
actually run once (the cache is written on the first shutter-mode read), rather
than concluding #420 is broken.

## v139 artifacts re-verified end-to-end (all 12 manifest entries)
Extracted FwPkt.zip and then appfs.ubifs with ~/.local/bin/ubireader_extract_files
(probed with --help first, per the gate's resolve_ubireader rule that a wrapper can be
on PATH yet crash at import). Hashed every install-manifest.json entry against the
extracted bytes:

  manifest entries=12 verified=12 mismatch=0 not-located=0

Note on method: manifest paths are DEVICE paths (/app/FwVer, /app/lib/stage2/...), so a
naive os.path.join(build_dir, path) finds almost nothing -- my first attempt reported
"checked=1" and looked like a pass while silently skipping 11 entries. The mapping that
works is /app/X -> appfs_x/<volume>/ubifs/X. A low checked count is the signal that the
mapping is wrong, not that the kit is fine.
Confirmed again in the shipped loader: lib/stage2/libpolaris_stage2.so carries both
"%s/exposure-mode-cache" and "%s/exposure-mode-cache.tmp.%d", sha256
27cbfc03d876cdab9275b1e2f1d9f83041119187173ccdfc8ab9224c5fb2f76b, matching the manifest.
Published blobs unchanged: FwPkt.zip 04ac2356cb4ef0fcf64160064c89cf9875b7ac2780f18724a6fc0629218c9f07,
astro-bundle.tar.gz 7de4c0b775249c4624f9ac608ba284f2e2778447feda68ceff3d0b451024948f.
Temp extraction removed afterwards (disk is at 93%).

## libgphoto2 repo state (inspected, not assumed)
Toplevel /home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2; ONE worktree;
working tree clean; main == origin/main == 34e1bb90f ("Exercise all 12 K-1 II ISO
labels through the built driver"), which is the exact git_commit recorded in the v139
kit's build-source-provenance.txt -- so the published kit is reproducible from here.
Remotes: origin = ian-morgan99/libgphoto2, upstream = gphoto/libgphoto2.
Branch reachability checked with merge-base --is-ancestor rather than by name:
  - origin/reconcile-359-369 (276ef7437) IS an ancestor of main, so the #359/#369
    capability-bit naming fix is already in the driver the kit builds against.
  - All eight origin/rescue/stash-* branches are NOT reachable from main. They are
    pushed to origin, so nothing is lost, but they hold orphaned WIP (issue190 timed-
    Bulb probe, K-3 III PID edits, pre-rescue rollbacks). Do not assume any of that
    work is in the shipped driver -- it is not.
  - main is 424 ahead / 157 behind upstream/master: a long-lived fork, expected.

## Open todos (genuinely incomplete — NOT marked done)
- Flash FwPkt + re-stage kit: blocked on physical power cycle of the head
- Test K-1 II via API after install: not started

## Watcher verified sound (immune to the :80 trap)
Restart it from the tracked copy with:
  nohup bash docs/evidence/polaris-sd-v137-live-20261222/head-recovery-watch.sh \
    > /dev/null 2>&1 &
bash -n on the tracked copy: SYNTAX OK. Caveat found while checking: line 4 hardcodes
LOG as an absolute path under this checkout, so a restart works from any cwd but the
script will write to the wrong place if the repo is ever moved or cloned elsewhere.
Read /tmp/head-recovery-watch.sh (PID 135106) rather than assuming. It probes only
:22 and :8090 and declares RECOVERED only when BOTH are open, so the Hitron router's
:80 cannot produce a false recovery. Caveat: it lives in /tmp, not in the repo, so it
is gone if the host reboots -- restart it with the same two-port logic if needed.

## Latest probe (03:32Z): 22=down 8090=down, MAC not on LAN, no polaris_* AP in scan.
:80 answers but that is the Hitron router, NOT the head -- see the correction above.
VERDICT: UNKNOWN head state (dark, or flashed-but-hookless, or radio asleep). Needs a
physical power cycle to make progress. Recovery watcher PID 135106 is running; stop
with `kill 135106`.

## FIXED: the flash-timeout abort now explains what it leaves behind (51d0d82)
Root cause of this wedge, from docs/evidence/polaris-v138-install-20261223/: phases
1-4 passed (identity PASS, FwPkt/ tree staged, firmwareInfo MD5s verified on-device,
SD unmounted cleanly, reboot sent), then phase [5/6] waited the full 900s, the device
never returned, and the log ends at "cannot read uptime after reboot — cannot prove
the flash ran" with exit 5. Failing closed there is correct. What was missing is that
it stopped talking: the reboot had already been sent, so if the flash landed then appfs
was replaced, deleting /app/astro and the boot hook at /app/network_telnetd.sh, and
because the script exits before phase [7/7] nothing restored them. The device then
serves :80 forever with no :8090 and no wifi autojoin — indistinguishable from a hung
device, and FwVer cannot be read to tell which it is until ssh returns. Cost: ~19h.

Checked gh across open AND closed issues for boot hook / network_telnetd / max-wait /
partial boot / 8090 closed: zero matches, so this was untracked. Implemented rather
than filed, since the fix is small and offline-testable.

The abort still exits 5 — fail-closed behaviour unchanged — but now states the
consequence, says to read FwVer rather than blindly re-flash, prints the exact phase
[7/7] command this run skipped (only when the candidate carries a kit and INSTALL_KIT=1),
and mentions --max-wait.
Deliberately did NOT raise MAX_WAIT from 900: that is a maintainer decision, and it
doubles worst-case operator wait on every flash. The message tells the operator to pass
--max-wait 2400 instead.
Test: tests/test_release_fwpkt_timeout_recovery.py (13 passed), registered in PY_TESTS
per #361. The gate's own drift guard caught the initial omission — exactly the "unrun
while the gate still reported GREEN" failure it exists to prevent.
Gate after the change: 24 passed, 0 failed, 6 skipped; python suite 1415 passed;
drift guard 125 suites all listed. GATE: GREEN — OFFLINE-QUALIFIED only.

Still open as a design proposal (NOT implemented): stage the kit before rebooting so
[7/7] cannot be skipped by a timeout at all. That is a behavioural change to the
canonical installer and needs a maintainer decision.
