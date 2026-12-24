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
- libgphoto2 main synced to origin (34e1bb90f).
- Patcher origin/main at d8bf361; working tree clean (0 uncommitted).

## Blocked on device (needs physical power cycle)
Head hard-wedged ~15.5h since v138 flash (reboot 06:50Z): AP web :80 only,
sshd :22 + astro :8090 down, station MAC 48:e7:da:d4:b5:73 off LAN.
Recovery per docs/FIRMWARE-INSTALL-PROCESS.md = physical power cycle (not remote).

## Resume next session (after "head is up"), from repo root:
  # install-astro-kit.sh takes <build-dir> POSITIONAL (not --build); flags validated:
  ./scripts/release/install-astro-kit.sh out/astro-v139-exposure-cache-20261223 --no-indexes --reboot
  ./scripts/verify-installed-build.sh out/astro-v139-exposure-cache-20261223
  # --no-indexes: astrometry indexes already on the card (v138 shipped them).
  # --reboot waits for :8090 after install (default max-wait 600s).
  # A background recovery watcher (head-recovery-watch.sh) logs to recovery-watch.log
  # when :22 and :8090 both return; it takes no action. Stop with: kill <pid>
Then K-1 II API tests: confirm GET /api/exposure-mode returns available:true with
plausible age_ms while pgphoto holds the camera, and canary-probe.py reads the dial
via the loader cache with no -53 USB-claim failure.

## Open todos (genuinely incomplete — NOT marked done)
- Install kit: blocked on power cycle
- Test K-1 II via API after install

## Latest probe (01:03Z): 22=down 8090=down — STILL_WEDGED_HOLD (~18h since reboot).
