# v124 shipped-artifact verification (2026-12-02)

Candidate `astro-v124-all-driver-fixes-20261202`, display `6.0.0.54.124`.
Driver pin `a4d4ce0e433ed9d55cc743c515b69087ebc86a47`, patcher `e532b4ae3dc74d32ca2d923d331e8a7fde5e2031`.

This file answers one question only: **does the shipped binary contain the code the
provenance claims?** It exists because of the v95 incident (2026-11-05), where a
candidate passed every gate while its `ptp2.so` did not contain the fix its pin was
supposed to carry. Ancestry and hashes prove an artifact matches itself; they never
ask what is inside it.

## Gate result

```
=== Pre-release gate summary: 32 passed, 0 failed, 0 skipped ===
GATE: GREEN
```

v123's equivalent run was `30 passed, 1 failed, 1 skipped`. Both deltas are real:

- **+2 passed** — `test_release_kit_check_ordering.py` (#393) and
  `test_upload_name_acceptance.py` (#396) existed on disk but were never in `PY_TESTS`,
  so they had never executed in any release. The gate's own drift guard caught this and
  went RED; they are now registered (patcher `e532b4ae`). Standalone: 7 passed / 0.15 s
  and 16 passed / 0.63 s.
- **−1 skipped** — ARM emulation of Stage-2 now runs instead of skipping, because the
  harness Flask-coupling fix (harness `ef4fc69`, issue #32) lets
  `polaris_harness.arm_emulator.dynamic_loader` import under an interpreter without
  Flask. Control reproduced first: on harness main the import raised
  `ModuleNotFoundError: No module named 'flask'`; after the fast-forward it printed
  `import OK`.

## Content verification

### 1. The binaries actually changed

| file | v123 sha256 (16) | v124 sha256 (16) |
|---|---|---|
| `ptp2.so` | `62ce7140cd2b0cfc` | `9ea52fc9072d0a3a` |
| `pentax.so` | `06c03311b4abfbc2` | `9a5c211b2ffa9b43` |

Both are `ELF 32-bit LSB shared object, ARM, EABI5`. A pin advance that produced
byte-identical `.so` files would have been the first thing to disprove.

### 2. Regression direction — nothing lost

`scripts/shipped-marker-check.sh` against v123 as baseline:

```
scope    : camlibs/ptp2  (derived from ptp2.so)
no shipped-code commits missing from the candidate
RESULT: PASS -- nothing to verify
```

### 3. Positive direction — the six new fixes are present

The marker tool only checks the reverse direction, so this was done separately.

**Literal survival in `pentax.so`** (production literals confirmed to exist in
`camlibs/pentax/library.c` at the pin, then searched with `strings -a`):

| literal | v123 | v124 |
|---|---|---|
| `download of %s failed repeatedly for 60 seconds` | 0 | **1** |
| `camera_init: pslr_connect failed (%i); camera not usable` | 0 | **1** |

Present in v124, absent in v123 — these are new code paths, not pre-existing text.

One literal was checked and correctly rejected as evidence:
`identification found no known body` returns 0 in *both* artifacts because it sits
inside a `/* */` comment, not a log call. Reported as unverifiable rather than counted
as a pass or a failure.

**Structural fixes have no literals**, so they were verified in the corresponding-source
archive shipped at `licenses/libgphoto2-2.5.34.tar.xz`:

| fix | pattern | count |
|---|---|---|
| c26eb509c quality choices | `add_jpeg_quality_choices` | 2 |
| bcec3e44b lastfn leak | `free (camera->pl->lastfn)` | 2 |
| c26eb509c model-derived stars | `pslr_get_model_max_jpeg_stars (&camera->pl->pslr)` | 2 |
| 0854b51fe RAW MIME | `strncpy (info.file.type, mimes[i], sizeof (info.file.type) - 1)` | lines 582 **and** 770 |

The last one is the strongest of the four: the fix made `camera_capture()` match
`camera_wait_for_event()`, and both call sites now appear — line 582 is the previously
hardcoded `GP_MIME_JPEG` path, line 770 was already correct.

**Byte-identity between archive and pinned commit:**

```
IDENTICAL  camlibs/ptp2/pentax-utils.c
IDENTICAL  camlibs/ptp2/pentax-utils.h
IDENTICAL  camlibs/pentax/library.c
IDENTICAL  libgphoto2/gphoto2-camera.c
DIFFERS    camlibs/ptp2/library.c        <- expected, see below
```

`camlibs/ptp2/library.c` is the one file the patcher patches during the build. The diff
is 10 lines and every hunk is a known patcher edit:

- `Canon:EOS 5Rm2` → `Canon:EOS R5m2` (upstream typo correction)
- four `CR (camera_keep_device_on (camera))` / `C_PTP (ptp_check_eos_events (params))`
  sites rewritten to discard the value explicitly

The #170 change is intact through those edits:

```
pentax_delete_object_is_supported          2   (both delete paths)
delete_object_supported_before_vendor      3   (record + two reads)
```

`pentax_delete_object_is_supported` is not in `.dynsym` in either artifact — the release
binaries are stripped and it is an internal helper, so a symbol check cannot prove or
disprove it. The byte-identical `pentax-utils.c` plus the surviving call sites in the
compiled `library.c` are what stand in its place.

### 4. Provenance hygiene

`build-source-provenance.txt`:

```
git_commit=a4d4ce0e433ed9d55cc743c515b69087ebc86a47
dirty_diff_hash=                      <- empty: built from a clean tree
selected_camlibs=ptp2,pentax
build_doctor_status=green
deployment=not-performed
firmware_flash=not-performed
hardware_qualification=not-performed
```

The empty `dirty_diff_hash` matters: it rules out the other v95 failure mode, where the
contract test ran against a different tree than the one that was built.

## What this does NOT establish

Nothing here is hardware qualification. The build log ends with:

```
NOT INSTALLED. Nothing was staged, flashed or uploaded.
Physical qualification on a real camera is still required.
```

Specifically unproven:

- **The #170 delete fallback has never run against a K-1 II.** It is unit-tested and
  mutation-controlled (removing it fails `test-pentax-utils.c` line 2193 exactly; the
  suite is 34 ok / 0 fail), but whether `gp_camera_delete_file` now succeeds after the
  vendor-mode transition on a live body is unobserved.
- **v123's `pc->used` fix is still unqualified and carries forward unchanged.** It
  manifests as `-110` on delivery after a successful exposure, and no exposure completes:
  the attached K-1 II rejects `InitiateCapture` with PTP `0x200c` (StoreFull) on its own
  card. Until that card is freed, the capture path cannot be exercised at all.
- **Five of the six fixes are in `camlibs/pentax`, the legacy SCSI driver.** Neither
  attached body uses it — K-1 II and K-3 III are PTP/MTP and load `ptp2.so`. Those five
  have unit-test and mutation evidence only, and no attached hardware can exercise them.
- The driver suite is 34 ok / 0 fail on this host. The two failures previously recorded
  in `DEVELOPMENT_PLAN.md` (`test-gp-port`, `test-gphoto2` "Unknown model") did not
  reproduce; that note was written against a different tree and is not treated as
  evidence about this cut.

## Reproduce

```bash
cd ~/Documents/VSCodeProjects/BenroPolarisPatcher
V124=out/astro-v124-all-driver-fixes-20261202/stage2-ondisk/libgphoto2/2.5.34
V123=out/astro-v123-pc-used-leak-fix-20261202/stage2-ondisk/libgphoto2/2.5.34

# binaries differ, and are ARM
file "$V124/ptp2.so"
for f in ptp2.so pentax.so; do sha256sum "$V123/$f" "$V124/$f"; done

# regression direction
bash scripts/shipped-marker-check.sh "$V124/ptp2.so" \
  ~/Documents/VSCodeProjects/LibGphoto2/libgphoto2 \
  a4d4ce0e433ed9d55cc743c515b69087ebc86a47 \
  b60d0e0a5f072dfbcb353855205a5ba0b414fd59 "$V123/ptp2.so"

# positive direction: new literals present in v124, absent in v123
for lit in "download of %s failed repeatedly for 60 seconds" \
           "camera_init: pslr_connect failed (%i); camera not usable"; do
  printf "v123=%s v124=%s  %s\n" \
    "$(strings -a "$V123/pentax.so" | grep -cF "$lit")" \
    "$(strings -a "$V124/pentax.so" | grep -cF "$lit")" "$lit"
done

# structural fixes in the corresponding source, and byte-identity to the pin
T=$(mktemp -d) && tar -xf out/astro-v124-all-driver-fixes-20261202/licenses/libgphoto2-2.5.34.tar.xz -C "$T"
cd ~/Documents/VSCodeProjects/LibGphoto2/libgphoto2
for f in camlibs/ptp2/pentax-utils.c camlibs/pentax/library.c libgphoto2/gphoto2-camera.c; do
  diff <(git show a4d4ce0e4:$f) "$T/libgphoto2-2.5.34/$f" >/dev/null && echo "IDENTICAL $f" || echo "DIFFERS   $f"
done
```
