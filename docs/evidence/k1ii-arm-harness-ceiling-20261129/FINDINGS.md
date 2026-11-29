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
