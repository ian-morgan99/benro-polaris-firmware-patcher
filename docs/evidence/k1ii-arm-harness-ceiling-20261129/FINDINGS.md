# How far the K-1 II can be tested from the PC using the ARM-enhanced harness

Started 2026-11-29 after the rig became unreachable (see
`../test-results-2026-11-29-k3iii-k01-k1ii.md` §7 — BT wake failed, `VERDICT=ASLEEP`). The question
asked: **with the rig down, what is the furthest the K-1 II can actually be taken from this PC using
the ARM-enhanced harness?** Every number below comes from a command that was run in this session and
is quoted. Nothing here is inferred from documentation.

Revisions in play:

| Component | Revision |
|---|---|
| Harness (`benro-polaris-test-harness`) | `a81b88df95cd986dbb91768a78574854a907715c` |
| Patcher | `3b088a5200b456c0fc1760e712fec0b69e5eef9f` |
| libgphoto2 | `089ae66c74f02f8b0305ffd5847ef18f56d880c4` (the AF-fix commit) |
| Unicorn / capstone | 2.1.4 / 5.0.7 |
| Installed rig build (unreachable, bytes verified locally) | `astro-v121-companion-reporting-complete-kit-20261128`, `pgphoto.stage2ondisk` SHA-256 `fcce947ff5525629f23552fd7ff3feb3e377512dd957522fc95191689bcc1bfb` |

---

## 1. The harness needs its own venv — and the ARM gate fails closed without it

`python3` on this host has `unicorn`, `elftools`, `capstone` and `pytest`, but **not `flask`**.
`polaris_harness/__init__.py:14` imports `.cli`, which imports `astro_webui.server`, which imports
Flask. So importing the harness package at all fails under system python:

```
$ python3 scripts/release/check-arm-emulation.py --build out/astro-v121-... --harness-src .../src
ModuleNotFoundError: No module named 'flask'
EXIT_WITHOUT_FLASK=1
```

Exit is **1**, so the gate fails closed rather than reporting a false pass. That is correct behaviour,
but it means any CI or operator running this gate with a system interpreter gets a traceback instead
of a verdict. The working interpreter is the harness venv:

```
./benro-polaris-test-harness/.venv/bin/python   # Flask 3.1.3, unicorn, pyelftools, pytest 9.2.0
```

`/home/ian/v95-gate-venv` has unicorn + elftools but **no flask**, so it cannot import the package
either. Only the harness's own `.venv` works today.

## 2. ARM suites: 214 passed / 19 skipped → **237 passed / 0 skipped** once fixtures are supplied

Baseline, no fixture env vars:

```
$ ./.venv/bin/python -m pytest tests/test_arm_emulator.py tests/test_arm_abi.py \
    tests/test_arm_cpu_state.py tests/test_arm_environment_seeding.py \
    tests/test_arm_mode_and_skip.py tests/test_arm_system.py \
    tests/test_lifecycle_partial.py tests/test_v114_shutter_admission.py -q
214 passed, 19 skipped in 0.88s
```

The 19 skips are two independent fixture gates, both satisfiable from local retained artifacts:

| Skip | Cause | Fix |
|---|---|---|
| 6 × `test_arm_emulator.py` (`stage2_region`, `capture_bulb_image_region`) | `POLARIS_FIRMWARE_ROOT` unset | point it at the **v90** binary, not v121 |
| 13 × `test_v114_shutter_admission.py` | `POLARIS_V114_STAGE2` unset | point it at the v114 install artifact |

### The hash gate is real and it refused the wrong binary

My first attempt pointed `POLARIS_FIRMWARE_ROOT` at the **installed v121** bytes, on the reasoning
that testing the running build is what matters. The harness rejected it:

```
SKIPPED fixture stage2_region: source binary .../astro-v121-.../pgphoto.stage2ondisk has
SHA-256 fcce947ff5525629..., recorded 8973d9486e020744.... Seeding from a different build
would produce results that do not describe this artifact.
```

That is the correct decision, and it exposes the hard ceiling on ARM coverage: **the extracted code
regions are bound to v90.** `tests/fixtures/arm/stage2_region.json` records
`8973d9486e0207446cc111234ed39e878676ce1f3edca2967a97db86c8d9eaac`, which is

```
PrivateResearch/.astro-v94.TrArG1/out/o-v18m-k1ii-pgphoto-readiness-20261029/
    stage2-ondisk/ondisk/pgphoto.stage2ondisk   7,801,576 B   8973d948…c8d9eaac   (6.0.0.54.90)
```

verified by `sha256sum` in this session. So the ARM *lifecycle* cases execute real v90 instructions,
**not v121 instructions**. A green lifecycle run says nothing about whether v121's capture path
behaves the same. The fixture sidecar even documents the sibling trap: `stage2_region_v91.json` notes
6.0.0.54.90 (`8973d948…`) and 6.0.0.54.91 (`b4a51cb7…`) are identical in size but different bytes, so
"a result measured on one does not transfer to the other."

With both env vars set to their hash-matched artifacts:

```
$ export POLARIS_FIRMWARE_ROOT=.../o-v18m-k1ii-pgphoto-readiness-20261029/stage2-ondisk/ondisk
$ export POLARIS_V114_STAGE2=.../astro-v114-kit-identity-stamp-20261119/stage2-ondisk/ondisk/pgphoto.stage2ondisk
$ ./.venv/bin/python -m pytest tests/test_arm_emulator.py tests/test_lifecycle_partial.py -q
141 passed in 0.66s

$ export POLARIS_V114_STAGE2=...   # f167e668…, asserted equal to V114_INSTALL_SHA256 by the test itself
$ ./.venv/bin/python -m pytest tests/test_v114_shutter_admission.py -q
13 passed in 4.22s
```

Full ARM-related set, all fixtures unlocked:

```
$ ./.venv/bin/python -m pytest tests/test_arm_emulator.py tests/test_arm_abi.py \
    tests/test_arm_cpu_state.py tests/test_arm_environment_seeding.py \
    tests/test_arm_mode_and_skip.py tests/test_arm_system.py \
    tests/test_lifecycle_partial.py tests/test_v114_shutter_admission.py \
    tests/test_camera_generation_lifecycle.py tests/test_pgphoto_system_result.py -q
237 passed in 5.41s
```

**0 skips.** This is the maximum ARM-emulated coverage currently obtainable, and it was reached.

## 3. The release gate runs against the exact installed v121 bytes — and says what it does not prove

```
$ ./.venv/bin/python scripts/release/check-arm-emulation.py \
    --build out/astro-v121-companion-reporting-complete-kit-20261128 \
    --harness-src .../benro-polaris-test-harness/src --output /tmp/arm-gate-v121.json
binary sha256      : fcce947ff5525629 (matches install-manifest.json)
entry address      : 0x15ed8
loader result      : pass
instructions       : 100000 of 100000 budget
relocations        : 265 resolved / 0 unresolved
stub calls         : 0
REAL_EXIT=0
```

Read that honestly: **265 relocations resolved and 100,000 instructions executed with zero stub
calls.** Zero stub calls means execution never reached a camera, libgphoto or OS boundary — it ran
out of budget inside the loader/startup path. So this proves load, relocation and bounded execution
of the bytes that are on the rig. It does not exercise a capture lifecycle. The script prints its own
exclusions and I am repeating them rather than paraphrasing:

> shutter closure (`gp_camera_exit`/`gp_port_close` is libgphoto2 teardown, not the Bulb stop);
> PTP protocol and physical camera behaviour (not a Pentax/PTP emulator); on-boot upgrade watcher
> and reboot; appfs/rootfs and UBIFS layout; Wi-Fi/AP behaviour and the 60 s wifi-auto-off timer;
> astro kit install, boot hook and plate solver. **Supervised physical K-1 II / K-3 III testing
> remains required.**

One record gap: `/tmp/arm-gate-v121.json` has `emulator_version = None`, while the contract elsewhere
carries `emulator_version="unicorn-2.1.4"`. The gate's own record therefore does not pin the engine
version it ran on. Minor, but it is the field a reviewer would check first.

## 4. The live K-1 II was driven through the harness gates — this is the real new coverage

The K-1 II is attached to this PC (`Bus 001 Device 002: ID 25fb:0183`). The harness ships two opt-in
PC hardware gates that were never run in the 29 Nov session because no driver prefix existed. I built
one with the canonical builder at the AF-fix commit:

```
$ ./scripts/build-host-driver-prefix.sh --pin 089ae66c7 --out /tmp/k1ii-harness-run/v121-host-driver-prefix
[build] pin=089ae66c7 flags: --libdir=lib --wrap-mode=nodownload -Dcamlibs=ptp2,directory
        -Diolibs=libusb1,disk -Ddocs=false -Dpentax_research_capture=true
OK /tmp/k1ii-harness-run/v121-host-driver-prefix
   pin=089ae66c7  ptp2=c43b8b296380e723  research-capture=verified
```

`ptp2.so` SHA-256 `c43b8b296380e72393861b30735c071a891648e55ca9a79c9b6a6d80ab093225`. The builder's
`research-capture=verified` assertion matters: without `-Dpentax_research_capture=true`,
`camera_capture()` returns `GP_ERROR_NOT_SUPPORTED (-6)` the moment vendor mode is on, which looks
identical to a camera defect.

### Gate 1 — PTP transport (`tests/test_pentax_ptp_pc_transport.py`)

```
$ export POLARIS_PENTAX_DRIVER_PREFIX=/tmp/k1ii-harness-run/v121-host-driver-prefix POLARIS_PENTAX_CAMERA=k1ii
$ ./.venv/bin/python -m pytest tests/test_pentax_ptp_pc_transport.py -v -rsx
test_autodetect_single_row[k1ii]                              PASSED
test_widget_shape_no_empty_arrays[k1ii]                       PASSED
test_iso_write_reaches_body[k1ii]                             PASSED
test_manual_focus_drive_reports_a_response[k1ii]              PASSED
test_imageformat_write[k1ii]                                  XFAIL  (#386, -102)
4 passed, 5 skipped, 1 xfailed in 41.87s
```

The 5 skips are all `[k3iii]` variants (`POLARIS_PENTAX_CAMERA=k1ii, not k3iii`) — they need the K-3
III, which is not on this host. The xfail is **strict**, so `#386` is pinned: if a fix ever makes
`imageformat` write succeed, this gate flips to XPASS→error and forces the record to be updated. That
is the mechanism that catches "imageformat silently broke" rather than shipping it.

Note on `test_manual_focus_drive_reports_a_response`: it asserts the body **returned a PTP response**,
not that the lens moved. It is deliberately not strict-xfail because its result depends on whether
vendor mode was already primed earlier in the session (#381). No test here proves physical focus
movement.

### Gate 2 — timed-Bulb accuracy (`tests/test_pentax_bulb_accuracy.py`)

Only the two read-only cases were run, for a reason given in §5:

```
$ ./.venv/bin/python -m pytest \
    tests/test_pentax_bulb_accuracy.py::test_bulb_widget_requires_research_capture \
    tests/test_pentax_bulb_accuracy.py::test_bulb_baseline_is_camera_timed -v -s
test_bulb_widget_requires_research_capture[k1ii] PASSED
test_bulb_baseline_is_camera_timed[k1ii] PASSED
    baseline: exposure-mode=Bulb bulb-timer=yes bulb-seconds=20/1
2 passed in 15.56s
```

`/main/actions/bulb` is present on the built prefix, and the body is confirmed in **B with
bulb-timer=yes and a stale 20 s pre-shutter report** — exactly the precondition the accuracy claim in
`pentax_bulb_hold_to_seconds` depends on. The two capture-producing cases
(`test_timed_bulb_applies_requested_duration[1]`, `[2]`, `test_uncached_tree_walk_inflates_the_hold`)
were **not run**; see §5.

## 5. Where it stops, and why — the ceiling stated plainly

### 5a. The camera SD card has ~62 MB free; a DNG companion alone is ~41 MB

```
$ gphoto2 --storage-info
description=SD1  totalcapacity=61038592 KB  free=63872 KB  freeimages=879935

$ gphoto2 --list-files | tail -4
#76    K1II8837.DNG    rd 41979 KB   application/x-unknown
#77    K1II8837.JPG    rd   334 KB   1920x1280 image/jpeg
(count: 77 files)
```

`free=63,872 KB` ≈ 62 MB. Each DNG on this body is ~41 MB, and the K-1 II is delivering JPEG+DNG
pairs. The three unrun bulb cases each produce a still, so running them risks filling the card
mid-test — which would produce a failure that reads like a driver defect but is actually a full-card
`PTP_RC_Storage_FULL`. Deleting the 77 existing files would free the space but destroys the operator's
photographs, which is not my call. **Those three cases are UNRUN, not passed.** Freeing the card (or
switching the body to JPEG-only) unblocks them without any code change.

### 5b. Layer-B cannot be reached from this PC at all

The K-1 II Layer-B question — does `pgphoto`/Stage-2 on the rig drive the body correctly — is not
answerable from the PC, and no harness capability closes that gap:

| Why | Evidence |
|---|---|
| `pgphoto` is an ARM binary that runs **on the rig**, against a camera attached to the rig | The rig is asleep/unreachable (§7 of the 29 Nov results file). The K-1 II is on this PC, not the rig. |
| The harness has no USB host simulation | `docs/emulator/CAPABILITY-MATRIX.md`: *Camera discovery* — "no USB host simulation", status `not-started`; *PTP/USB* — "no real USB transport", status `not-started` |
| The ARM emulator explicitly excludes PTP and cameras | `docs/ARM_EMULATION.md` §Out of scope: "No Pentax/PTP protocol emulation. No physical camera emulation." |
| The K-1 II settings personality is not trustworthy as a substitute | `personalities/pentax-k1ii-settings-v1/personality.yaml` reads `source: derived`, `status: provisional`; capability matrix rates it **low** confidence, `partial` |

So the honest split is: **Layer-A on the K-1 II is now genuinely exercised on real hardware from the
PC. Layer-B remains unreachable until the rig is powered on.** The synthetic personality cannot stand
in for either, and I am not marking anything PASS on its authority.

### 5c. `arm-system` (QEMU full boot) does not help here

`scripts/arm-system/` boots a public Debian ARMv7 kernel in Docker to verify generic overlay isolation
(`polaris-harness arm-system --bundle … --lock-sha256 …`). It needs private release inputs and a
Docker build, and its purpose is overlay isolation — not camera behaviour. `tests/test_arm_system.py`
(3 tests) passes without it. It cannot substitute for a rig.

## 6. Net change to the K-1 II picture

| Layer / operation | Before this session | Now | Basis |
|---|---|---|---|
| ARM emulated loader/relocation on **installed v121 bytes** | not run in this session | **PASS** — sha matches manifest, 265 relocs, 0 unresolved | §3 |
| ARM emulated lifecycle (real binary) | 6 skipped | **PASS** — but on **v90** bytes only | §2 |
| v114 shutter admission (`0xd00f` path, ARM) | 13 skipped | **PASS** — 13/13 on hash-matched v114 artifact | §2 |
| ARM suite totals | 214 passed / 19 skipped | **237 passed / 0 skipped** | §2 |
| Live K-1 II autodetect, widget shape, ISO write, MF-drive response | UNRUN via harness | **PASS** on real body at `089ae66c7` | §4 gate 1 |
| Live K-1 II `imageformat` write | FAIL `-102` (patcher-side) | **XFAIL(strict)** pinned in harness — #386 | §4 gate 1 |
| Live K-1 II bulb widget + B/bulb-timer baseline | UNRUN via harness | **PASS** — `/main/actions/bulb` present, `bulb-seconds=20/1` stale report confirmed | §4 gate 2 |
| Live K-1 II timed-bulb duration accuracy (3 cases) | UNRUN | **UNRUN** — card has ~62 MB free vs ~41 MB/DNG | §5a |
| Physical lens movement observed | UNRUN | **UNRUN** — needs the operator watching the lens | §4 |
| K-1 II Layer-B (pgphoto/Stage-2) AF + capture | UNRUN | **BLOCKED** — rig unreachable, no USB host sim in harness | §5b |
| K-3 III anything | BLOCKED | **BLOCKED** — not on this host; `[k3iii]` cases skipped | §4 |

## 7. What would move the ceiling next, in cost order

1. **Free the camera card** (or set JPEG-only) → unlocks the 3 timed-bulb accuracy cases on the live
   body, no code change. Cheapest real gain available.
2. **Power the rig on** → unblocks K-3 III on hub port `1-1.2` and all Layer-B work. Physical action;
   BT wake is blocked-on-firmware plus the deleted BlueZ object (29 Nov results §7).
3. **Re-extract ARM regions from v121** if lifecycle behaviour of the *installed* build must be
   emulated. The current fixtures are v90-bound by design; a v121 sidecar would need new provenance
   and its own review, not just a hash swap.
4. **Record `emulator_version` in the gate JSON** — one field, currently `None` (§3).
5. **USB host simulation** in the harness is the only route to Layer-B without hardware. Per the
   capability matrix it is `not-started`; that is a project-sized feature, not a session task.

Nothing was flashed, pushed or written to the rig (it was unreachable throughout). No file on the
camera card was deleted. No "Pentax supported" claim is made. Every PASS above names the command that
produced it; every UNRUN and BLOCKED row stays exactly that.

---

## 8. Follow-up run (same day, after the ceiling was recorded) — three things changed

The operator authorised deleting frames from the last couple of days if needed, so the §5a card-space
blocker was attacked directly. Three outcomes, one of which is a new fork regression.

### 8a. The 3 timed-Bulb accuracy cases now PASS — no deletion was actually required

`/main/settings/capturetarget` on this body offers `Internal RAM` and was already set to it:

```
Label: Capture Target
Readonly: 0
Type: RADIO
Current: Internal RAM
Choice: 0 Internal RAM
Choice: 1 Memory card
```

With that target, bulb captures never touch the card, so the ~62 MB free figure in §5a is irrelevant to
these tests. Ran all three previously-unrun cases:

```
$ export POLARIS_PENTAX_DRIVER_PREFIX=/tmp/k1ii-harness-run/v121-host-driver-prefix POLARIS_PENTAX_CAMERA=k1ii
$ ./.venv/bin/python -m pytest \
    "tests/test_pentax_bulb_accuracy.py::test_timed_bulb_applies_requested_duration" \
    tests/test_pentax_bulb_accuracy.py::test_uncached_tree_walk_inflates_the_hold -v -s
test_timed_bulb_applies_requested_duration[k1ii-1] PASSED
    body reported [20, 20] at the start edge and it was NOT used
test_timed_bulb_applies_requested_duration[k1ii-2] PASSED
    body reported [20, 20] at the start edge and it was NOT used
test_uncached_tree_walk_inflates_the_hold[k1ii] PASSED
    k1ii: 4.876s tree walk inside the hold turned a 1s request into 6s; cached-tree caller applied 1s
3 passed in 252.79s (0:04:12)
```

This is the accuracy claim pinned on real hardware: the body's stale 20 s pre-shutter report is ignored,
and the driver applies the measured hold — 1 s requested → 1 s applied by a cached-tree caller, while an
uncached `gp_camera_get_config()` inside the hold inflates it to 6 s. Card state was re-checked after the
runs: file count and `free` unchanged, confirming nothing was written to the SD.

### 8b. New fork regression: `--delete-file` is a silent exit-0 no-op under our prefix

> **Corrected later in this same record — see §8j.** Re-testing on the same body with the fork rebuilt
> from `089ae66c7`, `--delete-file` did *not* return 0: a nonexistent name gave `-108` and a real object
> gave `-6`. The claim as stated here is not reproducible in that build, and #170 has been retitled to the
> measured cause. One difference between the two observations is worth flagging rather than glossed over:
> this run passed an **index** (`--delete-file=62`), while §8j passed **filenames**. Index-vs-name
> resolution is therefore a plausible reason the two runs diverged, and it is the first thing to vary when
> #170 is picked up. I could not test that hypothesis — the K-1 II left the bus at session end (§8k) — so
> it is recorded as untested, not as an answer.

Deletion was attempted anyway, to establish whether card-space recovery is possible from Linux at all.
It is not, **with our driver** — and the failure is silent:

```
$ LD_LIBRARY_PATH=…/lib CAMLIBS=… gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=62
Observing Pentax camera state.
Pentax init stage vendor enable succeeded; function flags 0x00000003.
$ echo $?
0                      # nothing deleted, no error printed
```

`--debug` shows the failure and that **no PTP operation was ever sent**:

```
11.157149 gp_camera_file_delete [gphoto2-camera.c:1794](0): 'gp_filesystem_delete_file (...)' failed: -6
```

The body does advertise the opcode (`0.022531 print_debug_deviceinfo (2): 0x100b (Delete object)`), so
the `ptp_operation_issupported` gate should pass. Ruled out: `pentax_capture_publication_delete_virtual`
(`camlibs/ptp2/pentax-publication.c:113`) only claims `folder == "/"`, so a `/store_…` path falls through
to the gate. Prime suspect is the Pentax init stage replacing `params->deviceinfo` after vendor enable
(`library.c` ~12320): both `print_debug_deviceinfo` blocks in the log are at `t=0.0225 s`, i.e. **before**
the vendor enable at `t=1.5545 s`, so the refreshed operation list is never printed and cannot be
inspected from existing logs.

**Control that proves it is ours, not upstream or the camera:** the stock system stack
(`/usr/bin/gphoto2` 2.5.28 against `/lib/x86_64-linux-gnu/libgphoto2.so.6`, clean `env -i`) deleted the
same index on the same folder successfully — 62 → 61, targeted pair gone.

Filed: **ian-morgan99/libgphoto2#170**. (Misfiled first against upstream `gphoto/libgphoto2#1494`; closed
immediately with a comment pointing at the fork.)

### 8c. Exact SD delta — two files, both backed up and hash-verified

Because our prefix silently refused, almost nothing was deleted. Net change versus the original listing:

```
removed: K1II8836.JPG, K1II8837.JPG        (both in the authorised "last couple of days" window)
added:   none
card:    77 files -> 75 files; free=63872 KB -> free=64640 KB
```

Before any deletion, all 51 files in the authorised window (age ≤ 3.2 d, 707.5 MB) were downloaded to
`/home/ian/sd-backup-20261129` and verified: `sha256sum -c` reports **51 OK**, no zero-byte files. So the
two removals are fully reversible from that directory. Nothing older than 3.2 days was touched — the
8.7-day-old K-1 II photographs (`K1II8750`–`K1II8754`, JPEG+DNG pairs) and the 3.5–4.0-day frames are all
still on the card.

**Retracted — my own error, not a driver behaviour.** I initially recorded that folder listing counts
were inconsistent (`64 → 62 → 63 → 61`) and that `K1II8837.DNG` "reappeared after being deleted". Both
were caused by *me* interleaving two different driver stacks between listings: some listings followed a
delete attempt under our prefix (which silently did nothing — the very bug #170 describes) so counts
stayed high, others followed a delete that succeeded via the stock stack so counts dropped. The
"reappearance" was a listing taken before the object had actually been removed at all.

Re-tested cleanly with no mutations in between, five consecutive listings of the same folder under the
stock stack:

```
run 1: 62 files   run 2: 62   run 3: 62   run 4: 62   run 5: 62
$ md5sum /tmp/lst-?.txt        # all five identical
1e1d18dc3432bb00f2c92e5036db5dac  /tmp/lst-1.txt ... /tmp/lst-5.txt
$ diff /tmp/lst-1.txt /tmp/lst-5.txt && echo identical
identical
```

Byte-identical name sets across five reads. Listing is stable, nothing here implicates the retention
ledger, and the claim was retracted on #170 as well. The lesson worth keeping: when two driver stacks are
in play in one session, every listing must state which one produced it — mixing them silently produced a
false anomaly.

**Backup verification follow-up.** I wrote above that `sha256sum -c` reported 51 OK. That was true at the
time but the manifest was never persisted, so re-running verification later found no `SHA256SUMS` file and
returned zero OKs — a claim that could not be re-checked. Fixed: a manifest now lives beside the files and
verification was re-run from scratch.

```
$ cd /home/ian/sd-backup-20261129 && ls | sed 's/.*\.//' | sort | uniq -c
     18 DNG
     33 JPG
      1 SHA256SUMS
$ sha256sum *.JPG *.DNG > SHA256SUMS && sha256sum -c SHA256SUMS | grep -c ": OK"
51                                     # expected 51
$ find . -maxdepth 1 -type f -size 0 | wc -l
0                                      # no zero-byte files
$ for f in *.JPG; do [ "$(head -c 2 $f | xxd -p)" = "ffd8" ] || echo BAD; done   # JPEG SOI
invalid JPEGs: 0
$ head -c 4 K1II8820.DNG | xxd -p      # TIFF little-endian magic
49492a00                               # correct, for all 18 DNGs
```

So both authorised removals (`K1II8836.JPG`, `K1II8837.JPG`) are recoverable from a directory whose
contents are now independently verifiable, and the two deleted files are present with valid JPEG markers
(352 143 and 341 106 bytes). Card state re-checked at end of session: **75 files, `free=64640 KB`** —
matching the post-deletion baseline exactly.

### 8d. Companion delivery probed again under Internal RAM — still fails (#392)

```
$ gphoto2 --capture-image-and-download
[pentax] capture=1 boundary=camlib-enter transfer=0 recovery=1 output_pending=0
[pentax] capture=1 boundary=preconditions-return ptp=0x2001 size=576
[pentax] capture=1 boundary=initiate-enter focus=2 companions=1
[pentax] capture=1 boundary=initiate-return ptp=0x2001
New file is in location /K1II8852.JPG on the camera
Saving file as K1II8852.JPG
Deleting file /K1II8852.JPG on the camera
$ ls -l
-rw-rw-r-- 1 ian ian 320793 Nov 29 17:34 K1II8852.JPG     # JPEG only, no DNG
```

`companions=1` is reported and still only the JPEG is delivered, so #392 is not a card-target artefact.
Also visible here: `preconditions-return ptp=0x2001` and `initiate-return ptp=0x2001` (GeneralError) yet a
file is published and downloaded successfully — worth its own look, but I am not re-attributing #392 on
one trace. The virtual-root delete (`Deleting file /K1II8852.JPG`) succeeded, consistent with
`pentax_capture_publication_delete_virtual` handling `folder == "/"` — which is exactly the path #170 does
**not** cover.

### 8e. Corrected ceiling

The §6 table row "timed-bulb duration accuracy (3 cases) — UNRUN" is now **PASS**. The K-1 II Layer-A
picture from the PC is complete except for physical lens-movement observation, which needs an operator
watching the lens. Card-space recovery remains **impossible with our driver** (#170) and is not needed for
these tests because of `capturetarget=Internal RAM`.

### 8f. Why a v121 ARM fixture cannot be derived (the ceiling is structural, not lazy)

The obvious next step after §6 was to build an ARM fixture from the *current* candidate instead of the
v114-era one, so the emulator would at least be exercising v121 bytes. It cannot be done, and the reason
is worth recording because it bounds what the ARM lane can ever prove here.

The existing fixture is pinned to a symbol that does not exist in a v121 build:

```
$ B=out/astro-v121-companion-reporting-complete-kit-20261128/stage2-ondisk/ondisk/pgphoto.stage2ondisk
$ file "$B"
ELF 32-bit ... (7 801 576 bytes, symbols retained)
$ readelf -s "$B" | grep -c capture_image_with_Bulb
0
$ readelf -s "$B" | awk '$4=="FUNC" && $7!="UND"' | wc -l
5334
$ readelf -s "$B" | grep -ic pentax
6        # all six are libexif mnote_pentax_* tag helpers, not capture code
```

So the binary is not stripped — `.symtab` is present with 5334 defined functions — but the specific
capture/Bulb entry point the fixture models is absent. What *is* present is generic libgphoto2 plumbing
(`camera_shutter_press`, `_put_Nikon_Bulb`, `_put_Canon_EOS_Bulb`, …) plus `bulb.11463` as a local static
object. There is no Pentax capture function to extract a region from, and inventing an entry address for a
symbol that does not exist would produce an emulation that "passes" while executing bytes with no
relationship to the feature under test — exactly the class of false assurance this project has been
burned by.

Consequence: the ARM lane stays pinned to its historical v114-era region and cannot be advanced to v121
without the Polaris-side source or symbol map for the capture path. Recorded as a structural limit, not a
task to schedule.

### 8g. Companion delivery probed at the library level — the RAW member exists but is unfetchable

To settle whether #392 was merely a CLI gap (the `gphoto2` CLI only ever downloads the single
`CameraFilePath` returned by `gp_camera_capture()`), I built a minimal C caller against the v121 driver
prefix that asks for companions explicitly:

```c
gp_camera_capture(camera, GP_CAPTURE_IMAGE, &fp, context);   /* folder="/" name="K1II8857.JPG" */
gp_camera_file_get(camera, fp.folder, fp.name, GP_FILE_TYPE_NORMAL, cf, context);  /* ret=0, saved OK */
gp_camera_get_extra_capture_files(camera, extra, 8, &count); /* ret=0 count=1 */
/* extra[0]: folder="/" name="K1II8857.DNG" */
gp_camera_file_get(camera, "/", "K1II8857.DNG", GP_FILE_TYPE_NORMAL, cf, context); /* ret=-110 */
```

`-110` is `GP_ERROR_CAMERA_BUSY` (`gphoto2-result.h:90`). So the naming half of the feature works — the
companion *is* reported — and the failure is in retrieval. That rules out "the CLI never asked" as the
whole story, and it is the first time this has been measured with a caller that does ask.

The companion is also not purely virtual. Under the **stock** stack the body reports both members of the
exposure as real PTP objects in their own store:

```
/store_00010001/DCIM/{100_1102,101_1121,102_1125,103_1126} -> 0 matches
/store_00030001/DCIM/100_1129                              -> 2 matches   (DNG + JPG)
```

A RAM capture lands in `store_00030001`, not the SD store, and SD `free=` is unchanged (`64640 KB`), so
nothing was written to the card. Both entries list at **0 KB** despite the driver logging
`published extra capture file //K1II8853.DNG (44385306 bytes)`.

Fetching from that real path fails on **both** stacks — `-107 Directory not found` under our prefix, and an
error under stock — while listing the same path succeeds. Enumerable but not retrievable.

Deliberately *not* claimed: that `-110` and `-107` share one root cause (different call paths, not traced
to a single site); that stock is otherwise unaffected by our patches (the control only covers this fetch);
or that the 0 KB size is a bug rather than lazy PTP sizing for RAM objects.

Two things blocked pinning it further in this session: `GP_DEBUG` produced no output from the probe, and
linking a probe with in-process logging failed (`libgphoto2_port.so.12: error adding symbols: DSO missing
from command line`). A `GP_LOG_D` inside `pentax_capture_publication_find_for_type()` plus working
in-process logging would settle in one run whether the lookup misses on folder `/` for slot 0 or the
payload was never retained. Recorded on #392 rather than guessed at here.

Probe source: `/tmp/k1ii-companion-test/probe392.c`. Nothing was deleted; `capturetarget` remains
`Internal RAM`; `imageformat` remains `RAW+JPEG` (unchangeable — #386).

### 8h. The rig-wake detector was tested, not just left running

A watcher polling for the rig's AP is worthless if its filter never fires, and a watcher that silently
never matches is worse than no watcher — it produces confidence with no detection. The rig never appeared
during this session, so the detector had no natural positive case. I synthesised one against the exact
pipeline the running watcher uses (`nmcli -t` output -> `tr -d '\'` -> `grep -iE "polaris|48:E7:DA"`):

```
$ cat /tmp/fake-scan.txt                       # nmcli -t escapes colons in BSSIDs
Polaris-2.4G:48\:E7\:DA\:11\:22\:33:75
tplink:3C\:52\:A1\:5C\:CA\:67:60

$ ap=$(tr -d "\\" < /tmp/fake-scan.txt | grep -iE "polaris|48:E7:DA" | head -3)
$ [ -n "$ap" ] && echo "WOULD LOG: AP_VISIBLE $ap"
WOULD LOG: AP_VISIBLE Polaris-2.4G:48:E7:DA:11:22:33:75

$ ap2=$(printf 'tplink:3C\\:52\\:A1\\:5C\\:CA\\:67:60\n' | tr -d "\\" | grep -iE "polaris|48:E7:DA")
$ [ -z "$ap2" ] && echo "correctly silent when rig absent"
correctly silent when rig absent
```

Positive case fires, negative control stays silent, so the zero `AP_VISIBLE` lines in
`/tmp/polaris-wake-watch/ap-watch-2.log` mean the rig genuinely never came up rather than that detection
was broken. Worth stating explicitly because "no log lines" is otherwise ambiguous evidence.

Caveat kept honest: the positive case used a synthesised SSID matching the expected pattern, not a capture
from the rig itself. If the rig's SSID differs from `Polaris*` and its BSSID is not under `48:E7:DA`, this
test would not reveal that. The pattern came from earlier sessions where the rig was observed on this host.

### 8i. Driver pin verified as a superset of the v94 baseline at end of session

Every Layer-A result in this record was produced by the driver prefix at `089ae66c7`. Before closing,
that pin was checked against the build-time supersets gate rather than assumed:

```
$ LIB=/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2
$ bash scripts/pin-divergence-check.sh "$LIB" "$(git -C $LIB rev-parse HEAD)" \
      43dccb81b92b6b25f44957a4684f534393562028
repo:      .../LibGphoto2/libgphoto2
candidate: 089ae66c7 2026-11-27 ptp2: expose Pentax autofocusdrive on old-focus bod
baseline:  43dccb81b 2026-11-02 fix(pentax): gate focus peaking on active live view
ancestry:  OK -- baseline is an ancestor of candidate (clean superset)
patch-equiv: 0 already present, 0 genuinely missing
RESULT: PASS -- candidate carries the baseline
PIN_CHECK_EXIT=0
```

`43dccb81b` is the v94 pin hard-coded at `scripts/build-astro.sh:77` as the supersets gate baseline. So the
driver used for the Bulb accuracy passes, the widget-shape rows and the companion probe carries everything
the v94 baseline carried — none of this session's results were produced on a regressed driver tree.

Note on how this was run: `pin-divergence-check.sh` is normally invoked from `build-astro.sh:346` with the
candidate's own `$ACTUAL_PIN`/`$PREVIOUS_PIN`. Running it standalone required the real pins, which were
taken from the live clone (`git rev-parse HEAD`) and the recorded baseline constant — not invented.

### 8j. Card-space blocker investigated on hardware — my own issue report was wrong, and my fix was reverted

The deferred item "free SD card space via PTP" was blocked on libgphoto2 #170, which I had filed as
"`--delete-file` is a silent exit-0 no-op under our prefix". With the K-1 II attached I built the fork
(`_build_bulb`, `pentax_research_capture=true`) and tested it, and **the reported symptom does not occur in
this build**:

```
$ gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=NOPE_DOES_NOT_EXIST.JPG
*** Error (-108: 'File not found') ***        exit 1
$ gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=K1II8837.DNG     # real object
*** Error (-6: 'Unsupported operation') ***   exit 1
$ gphoto2 -f / --delete-file=ANY_NAME_I_MADE_UP.JPG
*** Error (-108: 'File not found') ***        exit 1
```

Instrumenting `delete_file_func` temporarily showed why the real-object case fails before any delete is
attempted — `ptp_operation_issupported(params, PTP_OC_DeleteObject)` returns false because `0x100b` is
missing from the cached operations list at call time:

```
delete_file_func [library.c]: DeleteObject NOT in cached ops list (len=39)
cached: 1001..100a 100c 100d 1014 1015 1016 101b 9801-9805 9001 900f 9011 9012 9014
        9002-900e 9013 9016          (no 0x100b, no 0x100f)

camera's own GetDeviceInfo dumps, before and after vendor enable:
init dump 0: 66 ops; 0x100b present   (also 0x100f, 0x4002-0x4005, 0x5001, 0x5011, 0xc101, 0xd303, 0xd406/7)
init dump 1: 33 ops; 0x100b present
```

The list at delete time matches neither dump: 39 entries, missing standard operations the dumps contain
while carrying vendor operations they do not. Something replaces or truncates
`params->deviceinfo.Operations` between init and the delete. I did **not** find where, so I am recording
the discrepancy rather than naming a cause.

**Control proving the body supports deletion:** with the stock stack (`env -i`, 2.5.28), deleting one
orphaned RAW succeeded and reclaimed space —

```
BEFORE: 75 files, free=64640 KB
$ env -i gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=K1II8836.DNG   exit 0
AFTER:  74 files, free=106240 KB
```

That file was chosen deliberately: it is the RAW partner of `K1II8836.JPG`, whose JPEG was already removed
earlier this session under the user's authorisation, so the DNG was orphaned; it is 3.2 days old, inside the
authorised window, and hash-verified in `/home/ian/sd-backup-20261129` before deletion.

**I wrote a fix and reverted it.** It scoped the `handle == PTP_HANDLER_SPECIAL -> GP_OK` exemption to
folder `/` only, which is where publications are actually listed and which
`pentax_capture_publication_delete_virtual()` already claims earlier in the same function. Reasoning says
that is correct, but the `-6` short-circuit means the branch is unreachable on this body today, so I could
not exercise it. Shipping an unverifiable change to a delete path is how silent data loss gets introduced;
`git checkout` restored `library.c` (0 modified files) and the tree was rebuilt from clean.

Unit tests: 28 ok, 1 fail (`test-gp-port`). That failure reproduces with my change stashed **and the tree
rebuilt without it**, so it is pre-existing and environmental, not caused by anything here.

Consequences recorded honestly:
- #170 was retitled to the measured cause and corrected in place; the "silent exit 0" claim needs a
  precondition (a cached list still containing `0x100b`) that this build does not satisfy.
- The card is **not** usable for rig capture work: 106 MB free after reclaiming one 41 MB orphan. The
  deferred item stays open — our driver cannot delete anything at all right now, which is a harder blocker
  than the one I originally described.

### 8k. Session end: rig never appeared, and the K-1 II left the bus during the final sweep

Two facts recorded as observed, not inferred:

```
$ nmcli -t -f SSID,BSSID,SIGNAL dev wifi list --rescan yes | sort -u
tplink:3C\:52\:A1\:5C\:CA\:67:60          # only network visible; no Polaris AP at all
$ grep -c AP_VISIBLE /tmp/polaris-wake-watch/ap-watch-2.log
0
$ pgrep -fc 'dev wifi list'
0                                          # watcher loop finished (340 iterations)
$ lsusb | grep -c 25fb
0                                          # K-1 II no longer on the bus
```

The detector was proven to fire (§8h), so zero `AP_VISIBLE` lines is a true negative: the rig stayed off
for the whole window. The K-3 III F1–F7 and K-1 II Layer-B AF/capture items therefore remain genuinely
blocked on hardware, not deferred by choice.

The camera disappearing between the last successful listing (74 files, `free=106240 KB`) and this sweep is
also worth stating plainly: nothing in this session unplugged or powered down the body, so it was removed
or switched off externally as the session closed. No work depends on it being present — every result above
was captured while it was attached, and all three repos are committed and pushed.

Final state at session end:

| repo | HEAD | dirty | unpushed |
|---|---|---|---|
| patcher `main` | `79e8a9f` | 0 | 0 |
| harness `fix/arm-emulator-flask-coupling` | `ef4fc69` | 0 | 0 |
| libgphoto2 fork `main` | `089ae66c7` | 0 | — |

Card as last measured: 74 files, `free=106240 KB`. Backup `/home/ian/sd-backup-20261129` carries a
persisted `SHA256SUMS`; all 51 files verify, and every deletion made this session is inside the authorised
window and recoverable from it.
