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

## Resume next session (after "head is up"), from repo root:
  # STEP 1 - flash firmware (delivers the WRITE half; also required because the
  # kit is stamped .139 and the device reports .138).
  ./scripts/release/release-fwpkt.sh out/astro-v139-exposure-cache-20261223
  # STEP 2 - re-stage the astro kit (a flash replaces appfs, which deletes
  # /app/astro and its boot hook, so the kit MUST be re-installed after it).
  ./scripts/release/install-astro-kit.sh out/astro-v139-exposure-cache-20261223 --no-indexes --reboot
  ./scripts/verify-installed-build.sh out/astro-v139-exposure-cache-20261223
  # --no-indexes: astrometry indexes already on the card (v138 shipped them).
  # --reboot waits for :8090 after install (default max-wait 600s).
  # A background recovery watcher (head-recovery-watch.sh) logs to recovery-watch.log
  # when :22 and :8090 both return; it takes no action. Stop with: kill <pid>
  # STEP 3 - verify both halves landed.
  ./scripts/verify-installed-build.sh out/astro-v139-exposure-cache-20261223
Then K-1 II API tests: confirm GET /api/exposure-mode returns available:true with
plausible age_ms while pgphoto holds the camera, and canary-probe.py reads the dial
via the loader cache with no -53 USB-claim failure.
If available:false after a correct flash + kit install, check that the loader has
actually run once (the cache is written on the first shutter-mode read), rather
than concluding #420 is broken.

## Open todos (genuinely incomplete — NOT marked done)
- Install kit: blocked on power cycle
- Test K-1 II via API after install

## Latest probe (01:03Z): 22=down 8090=down — STILL_WEDGED_HOLD (~18h since reboot).
