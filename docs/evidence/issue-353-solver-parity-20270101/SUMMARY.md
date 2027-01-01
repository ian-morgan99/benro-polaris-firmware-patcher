# Gallery, Astro and Legacy solver routing (#353 and #424)

Workstation verification only against the source changes based on 96f17f8.
No firmware package, installation, camera capture or mount alignment.

## First difference and changes

- In the baseline, Gallery supplied its solver, geometry and search limits to
  `start_test_solve`. Astro and Legacy passed only mode and apply to
  `start_solve`. The top Astro control also read `result` while live state
  exposed `solution`, and had a fixed polling cutoff.
- `webui/solver-options.js`, `webui/index.html`, `webui/app.js` and the Legacy
  HTML in `polaris-httpd.c` share a selector. State follows the accepted
  job and distinguishes busy, running, solved and alignment acknowledgement.
- `solve_options_read` supplies both HTTP jobs with the Gallery settings.
  Both use explicit sky hints instead of inferring one from the mount.
  The reference solve and range limits are 45 and 90 seconds. A wide
  search may now time out earlier than the old live path. The independent
  search uses 45 seconds, a 10-second matcher limit and no blind fallback.
- `ondisk/solve-now.sh` forwards geometry to `polaris-align.sh`. The live
  job retains capture, latest and wait. Gallery still solves a selected
  file without motor control or EXIF writeback. The experimental live
  path suppresses EXIF writes and exits before target publication or apply.
  The HTTP server rejects immediate native apply and stores results
  separately from the file read by `polaris-guide.sh --from-solve`.
  The preview file also blocks later apply through `last_solution`. No change
  to the catalogue algorithm or camera driver. See #364 for search limits.

## Verification

`tests/test_dng_platesolve.py` builds a local HTTP server with isolated
job and media paths. The paired fixture uses a synthetic indexed field at
250 mm, 36 mm sensor, hint (84.5°, −2.7°), radius 15°. Each solver matched
its own Gallery output exactly on both JPEG and DNG preview via latest.

| Solver | RA ° | Dec ° | Scale ″/px | Matches |
| --- | ---: | ---: | ---: | ---: |
| Astrometry.net | 84.499324 | −2.701871 | 7.250722 | 19 |
| Built-in catalogue | 84.50000314 | −2.69999823 | 7.251513 | 16 |

The comparison includes reference roll or catalogue rotation separately.
The reference executable was the local host benchmark binary. The native
search and matcher were compiled from this checkout. The paired test skips
when its local benchmark inputs are missing. The routing test uses a stub
to check invalid options, unsafe apply, duplicate submission, target
isolation and recovery to reference without benchmark data.

Offscreen WebKitGTK used the embedded pages and a local DNG. Gallery to
Astro to Legacy retained the catalogue selection and displayed 16 matches
with Apply disabled. Switching Legacy to reference returned 19 matches
and enabled Apply. No apply command was sent. The Node test in
`tests/test_astro_solve_apply_node.py` covers shared controls, busy feedback,
long jobs, missing results and unconfirmed alignment.

Focused suite passed 103 tests with three historical branch checks skipped.
Node syntax, shell syntax and diff whitespace checks passed.

## Still to verify on an attended head

Follow the same-frame procedure in docs/ASTRO.md with a real K-1 II and
K-3 III frame. Check actual duration, full catalogue coverage, browser
reconnect, capture and wait, cancellation, and reference alignment with
mount readback. No speedup on the head or physical iOS result is claimed.

## Offline gate

Ran `./tests/run_prerelease_gate.sh --libgphoto2-src "$PWD/out/.libgphoto2-v144"`
in the shared checkout. The first run caught a missing script in the exposure
test DOM stub. Updated `container/test_webui_exposure_reconcile.js` to load
the shared solver before app.js. A subsequent run reported a snapshot HTTP
502 in the autofocus fresh-frame test. It passed individually and on the
final complete run without any autofocus changes. Cause unconfirmed.

Final run at 02:26 UTC passed 29 checks with zero failures. Stage-2 ARM
emulation skipped without a candidate. Python reported 1,525 passed, 13
skipped and 19 subtests passed. The container suite passed 41 checks and
skipped test_polaris_pentax_build_package.sh and test_source_input.sh
for missing prerequisites. The shared checkout included concurrent rate
control work outside these commits. No package or device gates ran.
