# v121 on the K-1 II (Manual/B): AF PASSED — first AF pass ever on that body. Plus a build-tree defect the new gate check caught on its first run.

**Date:** 2026-11-29/30.
**Rig:** `polaris_d13e86`, `FwVer:6.0.0.54.121;date:2026.11.28`, kit `astro-v121-companion-reporting-complete-kit-20261128`.
**Camera:** K-1 II (`25fb:0183`), dial on **B (Bulb)**, operator-driven through Benro Connect.
**Host at time of writing:** `beast`, x86-64 Ubuntu.

> **Provenance of "dial on B".** This is the **operator's own report of the physical dial
> position**, not a reading derived from software. It must not be confused with, or supported by,
> a `shootingmode` choice index: commit `cd87094a` records that inferring a mode from a printed
> `Choice: N` is invalid, because choices are emitted in `gp_widget_add_choice` order while the
> vendored `pslr.h` enum uses unrelated values (`P=0, GREEN=1, TV=4, AV=5, M=8, B=9, …`, with 7 a
> commented-out gap). No `shootingmode` reading from this session is used as evidence of the
> body's mode anywhere in this file.

This file records the operator's manual result, what I could and could not evaluate
afterwards, and one new defect found by tooling written in this session.

---

## 1. The hardware result (operator-reported, first AF pass on K-1 II)

| Function | Result | Notes |
|---|---|---|
| **Autofocus** | **PASS** | First successful AF ever recorded on the K-1 II. |
| Shutter speed setting | **FAIL** | Matches the Layer-A signature already recorded (§ "…#235 shutter failure reproduced…" in `../test-results-2026-11-29-k3iii-k01-k1ii.md`, line 227). |
| Other value settings | **FAIL** | Not individually enumerated by the operator; see §4 for what is *not* concluded from this. |
| Capture | **FAIL** | No image produced/returned. |

**Why AF passing matters and what it proves.** #359's fix (`089ae66c7`, "expose Pentax
autofocusdrive on old-focus bodies so AF works") was validated at Layer-A on a physical
K-1 II by a one-widget differential — `actions/autofocusdrive` ABSENT before the commit,
PRESENT as TOGGLE after — and a single `SET_SINGLE_CONFIG(autofocusdrive) ret=0`. This is
the first time it has worked through the *whole stack*: pgphoto on the rig, driven by the
app, on the body. It closes the loop that Layer-A could not: the widget is not merely
present in a tree, the app resolves it and the drive executes.

**What AF PASS does not prove.** `ret=0` proves the PTP transaction completed. It is not
proof of physical lens movement — no focus-distance measurement was taken, and no image
was captured to inspect for sharpness. Recorded as "AF command accepted and executed by
the body", not "focus confirmed".

---

## 2. mlog/clog: NOT PULLED. Blocked, and the reason is recorded so it is not re-attempted blindly.

The pull was attempted and **failed at the identity gate**, correctly:

```
$ curl -sSI -m 5 http://192.168.0.1/
HTTP/1.0 302 Redirect
Server: GoAhead-Webs
Location: http://192.168.0.1/login.html
```

`GoAhead-Webs` + `/login.html` is the **TP-Link router**, not the gimbal. `ip neigh show
192.168.0.1` returns nothing, and no `polaris_*` AP is in range. `scripts/pull-mlog-clog.sh`
refuses exactly this case (`cat /app/FwVer; ls /app/bin/polestar_app /app/bin/pgphoto` must
succeed) and says so — the guard described in `.github/skills/polaris-debugging/SKILL.md §2`
worked as designed.

**Consequence:** the rig-side explanation of the shutter/settings/capture failures is
**not available from this host right now**. The rig needs to be awake and joined to its own
AP (BSSID prefix `48:E7:DA`). Nothing in this file infers rig behaviour from absent logs.

No log bundle exists locally either — `find` for `polaris-logs-*.tar.gz`, `Mlog_*`, `Clog_*`
newer than 2026-11-28 returns nothing, so there is no earlier capture to fall back on.

---

## 3. K-01 and K-3 III not recognised on the rig — where the boundary actually is

Both bodies are attached to this PC right now and both are recognised by it:

```
$ lsusb -d 25fb:
Bus 001 Device 005: ID 25fb:0189 Pentax Ricoh Imaging Co., Ltd PENTAX K-3 Mark III
Bus 001 Device 006: ID 25fb:0130 Pentax Ricoh Imaging Co., Ltd K-01

$ for p in /sys/bus/usb/devices/*; do ... done
--- product=0189 PENTAX K-3 Mark III   iface 1-4:1.0 class=06 protocol=01   (PTP)
--- product=0130 K-01                  iface 1-5:1.0 class=08 protocol=50   (MSC)
```

The cable is ruled out by the operator's own control: same cable, plus a USB-C→USB-A
converter, straight into the PC — both recognised.

### What I measured here, and the two wrong conclusions it prevents

**Wrong conclusion A — "the rig's USB layer doesn't see these bodies."** False. I ran the
shipped `container/ondisk/camera_usb_supervisor.sh` against a stubbed sysfs and it
fingerprints every Pentax product ID we have, including the K-01's mass-storage ID:

| Stubbed device | Supervisor identity line |
|---|---|
| `25fb:0183` (K-1 II PTP) | `1-1.2\|25fb:0183\|1:40`, `usb_present=1` |
| `25fb:0189` (K-3 III) | `1-1.2\|25fb:0189\|1:41`, `usb_present=1` |
| `25fb:0130` (K-01 MSC) | `1-1.2\|25fb:0130\|1:42`, `usb_present=1` |
| `25fb:0131` (K-01 PTP) | `1-1.2\|25fb:0131\|1:43`, `usb_present=1` |
| `1234:5678` (non-camera) | `identity=none`, `usb_present=0` |

`camera_vendor()` gates on **vendor only** (`04a9|04b0|04cb|04da|054c|07b4|25fb`), so no
Pentax product ID is excluded at that layer. Pinned by
`tests/test_pentax_recognition_regression.py`.

**Wrong conclusion B — "the driver doesn't know these bodies."** False for the PTP modes.
`camlibs/ptp2/library.c` carries rows for `0x0183`, `0x0182`, `0x0189` and `0x0131`.

**The real boundary is the USB mode the body enumerates.** The K-01 here presents **one
interface, class 08 / protocol 50 — mass storage, no PTP interface at all**. It is driven
over SCSI by `camlibs/pentax` (`usbscsi:/dev/sg1`, recorded working in
`k3iii-k01-reattached-20261129/FINDINGS.md`). pgphoto on the rig talks PTP through ptp2; a
body exposing only MSC has nothing for it to bind. `library.c` says this in its own comment:
*"the legacy SCSI path needs MSC mode (0x0130)"* and K-01 PTP mode is *"Generic PTP only:
IT2 never supported this body"*. So a K-01 on the rig needs either PTP mode (`0x0131`,
generic PTP only — no IT2 vendor controls) or the SCSI path, which pgphoto does not use.

The rig build does ship both camlibs — `POLARIS_CAMLIBS="${POLARIS_CAMLIBS:-ptp2,pentax}"`
in `container/build_ptp2.sh`, and the v121 provenance record shows
`/app/lib/stage2/libgphoto2/2.5.34/pentax.so` present with a matching MD5 — so the pentax
SCSI camlib is on the device but pgphoto has no path to it.

**For the K-3 III the situation is different — and my wording in the paragraph above was too
strong, so it is corrected here.** What §2 of
`../test-results-2026-11-29-k3iii-k01-k1ii.md` ("K-3 III on the rig — NOT VISIBLE. Root
cause is below our code.") actually establishes is: **not enumerated on that physical path at that
time**, observed through direct USB-C. Hub `1a40:0101` reported `MxCh=4` with zero children, and
runtime suspend was tested and ruled out as a hiding mechanism *in that test* (forcing
`power/control=on` produced zero new devices and zero dmesg lines).

That does **not** mean "never enumerated", "unsupported" or "unconnectable", and I should not have
written it that way. The K-3 III has enumerated and worked on Polaris:
`docs/evidence/o-v9p-capture-isolation-2026-09-16/SUMMARY.md` records it present as `25fb:0189`
with preview frames (15 JPEG SOI/EOI pairs), 10 captures correlated 264/773, post-sequence
ordinary capture `SP_0051.dng`, preview restored, and final health "K-3 III still `25fb:0189`".
A rig-side system log also contains the ID independently of any PC:
`docs/evidence/benro-connect-crash-20261010/raw/system-log/Clog_000274.log`. Across all evidence
both bodies always sit on **Bus 001 behind the hub at `1-1.2`**; Bus 002 has only ever shown its
own root hub `1d6b:0003`.

So the correct statement is: **L0 enumeration under v121 on the hub path `1-1.2` is untested** —
the failed test used direct USB-C, which has never enumerated a camera on any firmware. Power is
**unobservable**, not absent: this kernel exposes no `port*` directories under `1-1:1.0` and
`/sys/class/regulator/*` is empty (`test-results-2026-11-29-k3iii-k01-k1ii.md:68`), so
`runtime_status=suspended` / `power/control=auto` are runtime-PM states and prove nothing about
VBUS. Layers L1–L3 were not reached in that test because no device existed to initialise; they
remain qualified historically and unqualified under v121.

---

## 4. What "other value settings failed" does *not* license

The operator reported other settings failing without naming each one. The Layer-A matrix
already measured on this body at `089ae66c7` is:

| Property | Result |
|---|---|
| `capturesettings/shutterspeed` (`0xd00f`) | **-1**, acknowledged then not applied |
| `imgsettings/iso` | **0 OK, applied** |
| `capturesettings/aperture` | **0 OK, applied** |
| `capturesettings/exposurecompensation` | **-6 Unsupported operation** |

So "all Pentax vendor writes are broken" is **disproven** — ISO and aperture write and
read back correctly on this exact body. The rig-side failures must be attributed per
property, and without mlog/clog they currently cannot be attributed at all. Do not record
this as a general vendor-write failure.

---

## 5. NEW DEFECT (found by the gate check written in this session) — build tree lacks the AF fix

`check_libgphoto2_af_fix` was wired into `tests/run_prerelease_gate.sh` and run against the
driver checkout the builders use. It went **RED on its first execution**:

```
FAIL: libgphoto2 AF fix #359 MISSING from the pinned tree -- AF is broken again on K-1 II/K-1
    FAIL: getter still gates on PC live view (widget hidden on K-1 II)
=== Pre-release gate summary: 21 passed, 1 failed, 1 skipped ===
GATE: RED — do not stage/install the FwPkt until the failed checks pass.
```

Cause, in `/home/ian/lgp-v117-src`:

```
$ git rev-parse HEAD
9877ed72bcfd4fb596ce2cd8cab6b03472df71fa        # detached HEAD
$ git merge-base --is-ancestor 089ae66c7 HEAD
NO: 089ae66c7 NOT in HEAD history
```

The two commits are **siblings** diverging from `f48a05e08`, neither containing the other:

```
* 089ae66c7 (origin/main) ptp2: expose Pentax autofocusdrive on old-focus bodies so AF works (#359)
| * 9877ed72b (HEAD)      Accept section-qualified config names in ptp2 single get/set  (#369/#389)
|/
* f48a05e08 (main)        Record K-1 II Bulb timer versus shutter widget observations
```

`local main` is 1 commit **behind** `origin/main`; `9877ed72b` is **not published** anywhere.

**Impact.** The released v121 is fine — its provenance binds
`libgphoto2=089ae66c74f02f8b0305ffd5847ef18f56d880c4`, the rig's `ptp2.so` MD5 matches the
published bytes, and AF worked on hardware. The defect is in the **working tree**: building
from it right now would ship firmware with AF broken again on the K-1 II/K-1 — losing the
result in §1 — and nothing except this new check would have said so. Provenance would still
have printed a plausible commit, which is precisely the blindness this class of check exists
to remove.

**Not fixed here** — it is a state change in a separate repository that was not requested.
But it is smaller than it looks, and I measured rather than assumed:

```
$ git diff --stat f48a05e08 089ae66c7     # AF fix
   camlibs/ptp2/config.c              | 32 ++--
   tests/test-pentax-aperture-alias.c | 18 ++-

$ git diff --stat f48a05e08 9877ed72b     # section-qualified names
   camlibs/ptp2/config.c                |  80 ++-
   tests/meson.build                    |  18 ++
   tests/test-pentax-config-name-path.c | 338 +++++++++

$ git merge-tree $(git merge-base 089ae66c7 9877ed72b) 089ae66c7 9877ed72b | grep -c "<<<<<<<"
0
```

**Zero conflict markers**, and the two edits land in different parts of `config.c` — one in
`_get_Pentax_AutofocusDrive`, the other in the `_confname_*` name-matching helpers used by
`_get_config`/`_set_config`. They are independent fixes that happen to share a parent, so
reconciling them is a mechanical merge, not a design decision about which behaviour wins.
Both are wanted: AF exposure (#359) and the ~6 s-per-property latency win (#369/#389).

---

## 8. Reconciliation performed on operator approval (2026-11-30)

The operator chose "merge `9877ed72b` into a branch off `origin/main`". Done, and verified
beyond the merge itself:

```
$ git checkout -b reconcile-359-369 origin/main      # base contains 089ae66c7 (AF fix)
$ git -c user.name=... -c user.email=... merge --no-ff 9877ed72b
  Merge made by the 'ort' strategy.
   camlibs/ptp2/config.c                |  80 ++-
   tests/meson.build                    |  18 ++
   tests/test-pentax-config-name-path.c | 338 +++++++++
$ git log --oneline -1
  5e98b9d46 (HEAD -> reconcile-359-369) Merge 9877ed72b ... into origin/main
## reconcile-359-369...origin/main [ahead 2]
```

The repo has no `user.email` configured, so the first merge attempt aborted with
`fatal: unable to auto-detect email address`. Completed with `-c user.name/-c user.email`
taken from the existing commits (`Ian Morgan <ian@morgan-multinational.co.uk>`); **no git
config was written**. Pre-merge HEAD `9877ed72b` remains reachable by SHA.

**Verification, not just "the merge said OK":**

| Check | Result |
|---|---|
| AF clause present in merged `_get_Pentax_AutofocusDrive` | yes — live-view gate absent, `supported_model`/`vendor_mode_enabled` retained |
| #369/#389 helpers present | 18 references to `_confname_*`; `tests/test-pentax-config-name-path.c` added |
| `scripts/check-af-fix.py` on merged tree | `VERDICT: fix present and correctly scoped`, exit 0 |
| Compile (`meson -Dcamlibs=ptp2`) | `[236/236] Linking target camlibs/ptp2/ptp2.so`, `ninja exit=0` |
| Fork test suite | **28 ok / 2 fail** |
| Control build of pre-merge base `089ae66c7` | **28 ok / 2 fail — the same two** |
| `run_prerelease_gate.sh --libgphoto2-src /home/ian/lgp-v117-src` | **GREEN: 22 passed, 0 failed, 1 skipped**, including `PASS: libgphoto2 AF fix #359` and `PASS: libgphoto2 capture contract` |

The full gate output is kept beside this file as `gate-with-merged-driver-tree.log`, and the
per-check verdicts (checker exit codes on all three trees, collected test counts, AF-getter
byte-identity, driver branch/SHA/ahead-count, pre-merge reachability, absence of local git
identity) as `verification-transcript.txt`. Both are in this directory so every claim above is
checkable after `/tmp` is cleared. Before the merge the same gate command returned
`FAIL: libgphoto2 AF fix #359 MISSING from the pinned tree`.

**Stronger than "the checker passes": the AF code path is byte-identical.** A checker verdict can
be satisfied by a function that merely still exists, so the merge was re-tested at body level —
brace-matched extraction of `_get_Pentax_AutofocusDrive` compared across three sources:

```
fixture vs 089ae66c7 : IDENTICAL
fixture vs merged   : IDENTICAL
merged  vs 089ae66c7: IDENTICAL
```

The merge therefore did not alter AF behaviour at all — it only added the `_confname_*` name
matching elsewhere in the file, exactly as predicted from the disjoint-region analysis. This also
confirms the fixtures still track real source rather than drifting from it, which is the failure
mode §6 was written to prevent.

**The two fork-test failures are pre-existing, not merge-induced.** Proven by building the
base commit in a throwaway worktree and running the same suite: identical names, identical
counts. Both are environmental under `-Dcamlibs=ptp2`: `test-gp-port` is tagged `no-ci` and
fails on `get_pin` being unsupported for the disk io-driver; `test-gphoto2` fails with
`ERROR: Unknown model` because only the ptp2 camlib was built. Neither touches Pentax code.

**What this changes.** A build from `/home/ian/lgp-v117-src` now carries both fixes and the
gate is GREEN against it. Before this, the same command returned
`FAIL: libgphoto2 AF fix #359 MISSING from the pinned tree`.

**What this does not change.** No release has been rebuilt or re-pinned. Historical records
correctly bind v119/v120/v121 to `089ae66c7` and were left untouched — they describe what was
shipped, and the registry is append-only. `reconcile-359-369` is local only; nothing was pushed.

**Correction (found by tracing the build path rather than assuming it).** I first wrote that "the
next candidate built from this tree will record `5e98b9d46`". **That is false.** Verified:

- Neither builder hard-codes `/home/ian/lgp-v117-src`. The driver tree is an operator argument in
  both: `build-release-candidate.sh` positional `$3`, `build-astro-candidate.sh --libgphoto2-source`.
- `scripts/resolve-release-inputs.sh` **requires branch `main`**, so it rejects this tree outright:
  `ERROR: no clean libgphoto2 checkout on main found`. `lgp-v117-src` is a *test* source tree —
  probed by `container/test_pentax_capture_wedge_offline.sh` and the recognition suite — not a
  build tree.

**The live hazard is therefore elsewhere, and larger.** The resolver currently finds **three**
clean checkouts on `main` and refuses to guess between them; two lack the AF fix:

| Selectable via `POLARIS_LIBGPHOTO2` | SHA | AF fix #359 |
|---|---|---|
| `LibGphoto2/libgphoto2` — canonical, used for v119–v121 | `089ae66c7` | **PRESENT** |
| `LibGphoto2-v113-release` | `4ef07e920` | **MISSING** |
| `LibGphoto2-v86-clone` | `83240b36a` | **MISSING** |

Building against either of the last two ships AF broken on the K-1 II/K-1 while provenance prints a
plausible commit — precisely the silent failure this work targets. **The new gate check is what
protects against it**, because `check_libgphoto2_af_fix` runs against whatever `--libgphoto2-src`
the builder actually passes, so both bad trees go RED before packaging. The reconciliation is
useful hygiene; the gate check is the protection.

`5e98b9d46` is currently **unbuildable by design** — it reaches a release only if merged to `main`
or if the resolver's branch rule is deliberately relaxed, and either path must be an explicit
decision, not an accident of which checkout gets passed.

---

## 6. What was added, and how it is wired

| File | Purpose |
|---|---|
| `tests/test_pentax_af_regression.py` | 24 tests (15 originally, plus the 9 mutation tests added after §7). Pins `scripts/check-af-fix.py` against two **verbatim** `config.c` extracts — fix commit and its parent — so the checker cannot silently stop matching functions (it once "passed" while looking for `_set_Pentax_AutofocusDrive`, which does not exist; the set path is `_put_…`). Asserts both states, not just the good one. |
| `tests/testdata/pentax-af/config-{fixed,prefix}.c` | Those extracts, each naming the commit it came from. |
| `tests/test_pentax_recognition_regression.py` | 14 tests. Supervisor recognition per product ID against stubbed sysfs; camlib list; driver table rows (whitespace-tolerant); the PC-side evidence record. Three fork-source checks SKIP when the checkout is absent, never silently pass. |
| `tests/run_prerelease_gate.sh` | Both suites added to `PY_TESTS`; new `check_libgphoto2_af_fix` runs the checker against `--libgphoto2-src`. |

Verified:

```
$ python3 -m pytest tests/ -q
1088 passed, 13 skipped, 19 subtests passed in 196.26s

$ ./tests/run_prerelease_gate.sh                       # no driver source
PASS: python regression suite (1088 passed)
PASS: python test-list drift guard (87 suites, all listed)
SKIP: libgphoto2 AF fix #359 (no --libgphoto2-src supplied)
GATE: GREEN — OFFLINE-QUALIFIED only

$ ./tests/run_prerelease_gate.sh --libgphoto2-src /home/ian/lgp-v117-src
FAIL: libgphoto2 AF fix #359 MISSING ... GATE: RED          # the real finding, §5
```

All four paths of the new check were exercised directly: unset → SKIP, fixed tree → PASS,
pre-fix tree → FAIL, functions absent → FAIL. A guard that only ever prints OK is worse than
none, so the failure paths are what make it worth having.

`tests/run_deterministic.sh` needed no change — it runs `container/test_*.sh`, not
`tests/test_*.py`; the Python suites are owned by the gate's `PY_TESTS` array and its drift
guard. That was verified by running it rather than by reading it:
**37 passed, 0 failed, 2 skipped**, exit 0 (unchanged from the pre-session baseline).

---

## 7. A second defect, found by mutation-testing the checker itself — now fixed

Writing "the checker must reject broken input" tests is only meaningful if the mutations are
real, so each one was applied to a copy of `config-fixed.c` and run against
`scripts/check-af-fix.py`. **Two mutations survived**, i.e. the checker reported
`fix present and correctly scoped` for code that was demonstrably broken:

| Mutation | Before fix | After fix |
|---|---|---|
| Restore the PC-live-view gate in the getter | caught | caught |
| **Delete the whole `if (conditions.af_mode == 0) { … }` guard** | **survived** | caught |
| **`if (0 && conditions.af_mode == 0)` — text kept, guard unreachable** | **survived** | caught |
| Replace the guard with a comment mentioning `af_mode` | **survived** | caught |
| `if (conditions.af_mode \|\| 1)` — always true, AF always refused | **survived** | caught |
| Add `ptp_delete_object` inside the set-path body | caught | caught |
| Drop `_pentax_readiness_preflight` | caught | caught |
| Drop `supported_model` from the getter | caught | caught |

**Root cause.** The clause was `if "af_mode" not in put`. That is a substring test over the
raw function body, and `af_mode` also appears in the explanatory comment *above* the guard —
so deleting the entire 224-byte guard left the substring intact and the check passed. AF could
have been sent with the AF/MF switch in MF and this gate would still have said GREEN.

This is precisely the vacuity the tool was written to eliminate: its own docstring records that
it once "passed" while checking nothing, because it looked for `_set_Pentax_AutofocusDrive`, a
function that does not exist. The same failure mode had recurred in a different clause.

**Fix.** Clause checks now run on comment-stripped code (`strip_comments`), and the af_mode
clause uses `af_mode_gated()`, which requires a *reachable* condition that actually tests
`af_mode` for falsiness — rejecting `0 && …`, `… || 1`, and prose mentions. Stripping is
applied in both directions on purpose: a comment naming `pentax_model_supports_pc_live_view`
must not cause a false failure either, since false failures get checks disabled.

**The fix is itself guarded.** Reverting `af_mode_gated()` to the substring test makes exactly
four tests fail (`af-mode-guard-neutralised`, `af-mode-mentioned-in-comment-only`,
`trivially_true_af_mode_condition`, plus the clause assertion) — so the hardening cannot be
silently undone. Nine mutation tests added; AF suite 15 → 24, whole repo **1097 passed**.

Verdicts on real trees are unchanged by the hardening: `config-fixed.c` exit 0,
`config-prefix.c` exit 1, `/home/ian/lgp-v117-src` exit 1.

---

## Addendum (same day): the reconciled tree gained a third change

The SHAs above (`5e98b9d46`) are historical and were accurate when written. The branch has since
advanced to `276ef7437`, which adds refusal-attribution logging on top of #359 + #369/#389:
`_pentax_exposure_write_preflight` returned a bare `GP_ERROR_NOT_SUPPORTED` (-6) with no log line, so
a K-1 II `exposurecompensation … -6` could not be attributed to our gate or the camera. 19 of 28
`_put_Pentax_*` paths do this. Behaviour is unchanged; verified by a diagnostic build (ninja 236/236,
string present in `ptp2.so`, no new warnings). The commit exists because both builders reject a dirty
driver tree, and an uncommitted edit would have made provenance record a SHA that does not match the
code shipped.

`build-astro-candidate.sh` takes `--libgphoto2-source` directly and does **not** invoke
`resolve-release-inputs.sh`, so the resolver's branch-`main` rule does not apply to it — a candidate
carrying all three changes can be built from this tree today, given a stock FwPkt.
