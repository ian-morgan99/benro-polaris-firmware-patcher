# Candidate build readiness check (read-only, 2026-11-30)

Checked `scripts/build-astro-candidate.sh` against its own argument validation rather than
assuming the invocation. **This corrects a claim repeated throughout this session** -- that the
candidate was "buildable today, awaiting approval only". It is not quite true: one required input
does not exist yet.

## Required flags (from the script's own validation, lines 53-66)
| Flag | Status | Value / note |
|---|---|---|
| `--id` | free choice | e.g. `v122-astro-359-369-refusal-log` |
| `--stock-fwpkt` | READY | `/home/ian/polaris-build-71/firmware/FwPkt.zip`, md5 `90bdad511f556f25a2904ae9d2980102` |
| `--libgphoto2-source` | READY | `/home/ian/lgp-v117-src` (clean; the only tree with #369/#389) |
| `--display-fwver` | READY | **`6.0.0.54.122`** -- taken from `verify_display_fwver_monotonic.py --next`, not guessed |
| `--build-id` | free choice | operator's convention |
| `--catalog-package` | READY | `out/gaia-dr3-g10` (gaia.csv, tiles/, tiles1000.ptri present) |
| `--change-summary` | **MISSING** | must be valid JSON; none exists for this candidate |
| `--libgphoto2-commit` | READY | `276ef74378e812237d3cbbaae86088c7387781bc` (FULL_SHA required, "no default driver pin is permitted") |
| `--camera-baseline` | READY | `397320411a1355f06d21233435e144d24efc4207` (the v121 baseline) |

## The gap
`docs/release-change-summary-*.json` runs v92..v119 with no entry for this cut. The script dies on
either a missing path or invalid JSON, so the build cannot start until one is authored. Schema, read
from `release-change-summary-v99-wifi.json`:

    baseline: { candidate_id, libgphoto2_commit, libgphoto2_ref, patcher_commit, patcher_ref,
                previous_candidate_pins, why_this_is_a_cut_and_not_another_increment }
    purpose: str
    changes: [ { component, summary }, ... ]
    known_limits: [ str, ... ]
    validation_focus: [ str, ... ]

Content is already available from this session's findings (#359 AF exposure, #369/#389 section-
qualified config names, refusal attribution, the K-3 III hub-path caveat, #393 two-pass flash).
Authoring it is a documentation task, not an unknown -- but it is a required input and should not be
invented silently: the change summary ships with the candidate.

## Two guards worth knowing before building
- `verify_display_fwver_monotonic.py` runs at build time against `docs/RELEASE-VERSION-STATE.md`;
  a hand-picked fwver that is not strictly greater fails the build. Use `--next`.
- The shared camera gate runs at `[5/7]` with `--libgphoto2-src "$LIBSRC"` and dies on RED, which is
  what catches pointing `--libgphoto2-source` at the Documents clone (checker exits 1 there).

## Ready-to-run once the change summary exists
    bash scripts/build-astro-candidate.sh \
      --id v122-astro-359-369-refusal-log \
      --stock-fwpkt /home/ian/polaris-build-71/firmware/FwPkt.zip \
      --libgphoto2-source /home/ian/lgp-v117-src \
      --display-fwver 6.0.0.54.122 \
      --build-id <OPERATOR_BUILD_ID> \
      --catalog-package out/gaia-dr3-g10 \
      --change-summary docs/release-change-summary-v122-astro.json \
      --camera-baseline 397320411a1355f06d21233435e144d24efc4207 \
      --libgphoto2-commit 276ef74378e812237d3cbbaae86088c7387781bc

The script is build-only: "This never stages, reboots, flashes, or uploads."
SHAs recorded as at this check; re-read them before running.

## Baseline pins for the change summary's `baseline` block (read from provenance, not assumed)
    v121 patcher_commit      9065600f1c764666ce75193d3a50b4e664700d86
    v121 libgphoto2 pin      089ae66c7 (the #359 AF commit; matches the Documents clone HEAD)
    candidate_id to baseline astro-v121-... (use the exact id from rig-provenance-v121-20261129/SUMMARY.md)

Schema and house style taken from release-change-summary-v119-astro.json: baseline{candidate_id,
libgphoto2_commit, libgphoto2_ref, patcher_commit, patcher_ref, previous_candidate_pins}, purpose,
changes[{component, summary, issues[]}], known_limits[], validation_focus[]. v119's own entries show
the convention of stating plainly what was NOT verified -- keep that here (K-3 III hub path untested,
no flashed build carries #369/#389 yet, #393 needs two passes).

The summary is not authored here: it ships inside the candidate, so its wording needs operator
approval rather than being invented silently.

## fwver pre-flight (read-only, 2026-11-30)
$ python3 scripts/verify_display_fwver_monotonic.py --state docs/RELEASE-VERSION-STATE.md --candidate 6.0.0.54.122
  exit=0  "display firmware version accepted: 6.0.0.54.122 > 6.0.0.54.121"
  Confirms the build-time monotonic guard will accept this fwver, so it cannot fail at that step.
  v121 shipped pins read from rig-provenance-v121-20261129/SUMMARY.md by full SHA:
    libgphoto2=089ae66c74f02f8b0305ffd5847ef18f56d880c4  (matches the Documents clone HEAD exactly)
    patcher_commit=9065600f1c764666ce75193d3a50b4e664700d86

## Session end state
HEAD deliberately NOT stated here: the hash written into a file is invalidated by the commit that
adds it, and an earlier draft of this line asserted 2f105d0, a value never observed. Use
`git log --oneline -1`. Tree clean, credential guard
PASS on 1091 tracked files. Gate GREEN 23/0/1, suite 1137 passed / 13 skipped, drift guard 90/90.
All three trees clean: patcher, Documents driver clone at 089ae66c7, lgp-v117-src at 276ef7437.
Nothing pushed, flashed, installed or rolled back. No issues closed by me. #70 and #369 OPEN.

Carried forward in order: (1) push reconcile-359-369 -- the build source exists on one host only,
so a candidate is not reproducible until it is pushed; (2) author release-change-summary-v122-astro.json
-- the one mandatory build input that does not exist; (3) build with the command above; (4) rig access
for K-3 III Layer-0 on hub path 1-1.2 and the v121 Mlog/Clog pull.

## Driver repo topology, verified from the live remote (2026-11-30)
$ git -C /home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2 rev-parse --show-toplevel
  /home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2   <- single worktree, no linked worktrees
$ git status --short --branch
  ## main...origin/main    (clean, no divergence)
$ git branch -avv | head
  * main 089ae66c7 [origin/main] ptp2: expose Pentax autofocusdrive ... (#359)
  remotes/origin/main      089ae66c7
  remotes/origin/rescue/stash-0 .. stash-7   (8 pre-existing rescue stashes, untouched)
  remotes/upstream/*       gphoto/libgphoto2 (read-only upstream, not fetched into main)
$ git remote -v
  origin   https://github.com/ian-morgan99/libgphoto2.git
  upstream https://github.com/gphoto/libgphoto2.git

Key point: BOTH driver clones share one origin. The Documents clone and /home/ian/lgp-v117-src both
point at ian-morgan99/libgphoto2, so the branch pushed from lgp-v117-src is reachable from the other
clone without any new remote:
$ git ls-remote origin refs/heads/reconcile-359-369   (run inside the Documents clone)
  276ef74378e812237d3cbbaae86088c7387781bc  refs/heads/reconcile-359-369

It does not appear in that clone's 'git branch -avv' only because it has never been fetched there --
the clone predates the push. 'git fetch origin reconcile-359-369' makes the build source available in
a second location, which is what makes a candidate reproducible off this workstation.

The two clones are NOT duplicates of each other and must not be conflated:
  Documents clone  main = 089ae66c7  has #359, LACKS #369/#389  -> check-config-name-fix.py exits 1
  lgp-v117-src     reconcile-359-369 = 276ef7437  has both      -> checker exits 0
Pointing --libgphoto2-source at the Documents clone is caught: the shared camera gate runs at [5/7]
with --libgphoto2-src and dies on RED.

## Pre-commit check of the drafted v122 summary (2026-11-30)
Confirmed the draft does not disturb any existing guard before it is committed:
$   grep -rln "release-change-summary" tests/ scripts/
  tests/test_build_tooling.py, tests/test_build_and_install_env_forwarding.py,
  scripts/device-identity.py, scripts/build-astro.sh
  -> all reference SPECIFIC files (v99, v97, v108), none enumerates the set,
     so adding a v122 file cannot break them.

$   python3 -m pytest tests/test_build_tooling.py \
        tests/test_build_and_install_env_forwarding.py \
        tests/test_k3iii_claim_scope.py \
        tests/test_pentax_config_name_regression.py -q
  71 passed, 2 skipped in 3.34s

$   python3 -c "import json,...;json.load(open(...))"   (builder line 61 equivalent)
  exit=0
$   load_summary() from scripts/create-release-change-manifest.py
  ACCEPTED: 5 changes, components {libgphoto2, packaging, tests}, issues {369,389,70}

Correction to an earlier command in this session: I ran pytest against
tests/test_release_version_state.py, which does not exist. I invented the filename rather than
listing tests/ first -- the same assume-don'\''t-check error that produced the gitignored-evidence
guard and the host-path test. The real guards were found by grep, then run.

Status: docs/release-change-summary-v122-astro.json is written and validated but deliberately left
UNTRACKED pending operator approval of its wording, because it ships inside the candidate.
