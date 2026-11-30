# Polaris workspace and artifact inventory

Snapshot date: 2026-11-30. This is a read-only inventory. Nothing was removed,
moved, overwritten, reset, or cleaned by this review.

## Reading this report

- **KEEP**: authoritative source, provenance, evidence, recovery material, or an
  active local change that must not be discarded.
- **HOLD**: dirty, local-only, detached, or otherwise not safe to classify from
  filenames alone.
- **CLEANUP CANDIDATE**: likely cache, duplicate, or superseded material. It is
  not approved for deletion; verify the checks listed first.
- **LOST/UNRECONCILED**: useful material found outside the canonical delivery
  checkout, or a local change not yet converged into the delivery line.

## Canonical delivery checkouts

| Area | Path | observed ref | status | size / notes |
|---|---|---:|---|---|
| Patcher, Stage-2, packaging | `/home/ian/Documents/VSCodeProjects/BenroPolarisPatcher` | `main` `cd87094a` | **HOLD** — dirty | `out` 30G, `docs/evidence` 640M, `builds` 326M, `.git` 1.2G. Current uncommitted v121 AF evidence and regression tests are present. |
| Camera library | `/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2` | `main` `089ae66c` | **KEEP** — clean | Exact v121 AF pin; `_baselines` 17M; evidence 84K. |
| Hardware validator | `/home/ian/Documents/VSCodeProjects/BenroHardwareValidator/benro-polaris-test-harness` | `fix/arm-emulator-flask-coupling` `ef4fc69` | **HOLD** | Branch contains the ARM/Flask coupling fix and is not the validator `main`; build 245M. |
| OpenPolaris | `/home/ian/Documents/VSCodeProjects/OpenPolaris` | `main` `13fcff01` | **KEEP** — clean | Main build 148K; evidence 4.0M. |
| Private release/archive store | `/home/ian/Documents/VSCodeProjects/PrivateResearch` | `main` `31f9adf9` | **KEEP** — clean | `firmware-packets` 12G, `.git` 14G. This is the canonical private packet and evidence store. |

The existing convergence record remains authoritative for retired branches and
preserved bundles: `docs/WORKSPACE-CONVERGENCE-20260930.md` and the matching
PrivateResearch archive. The presence of an old checkout is not evidence that it
is an alternative delivery line.

## Current evidence that must not be lost

| Material | Why it matters | disposition |
|---|---|---|
| `docs/evidence/v121-k1ii-af-pass-and-buildtree-359-20261130/` | Latest K-1 II AF result reported through v121, plus the gate finding that a local driver tree had lost the AF fix. It is currently untracked in the patcher checkout. | **KEEP/HOLD** until reviewed and committed or explicitly archived. |
| `tests/test_pentax_af_regression.py`, `tests/test_pentax_recognition_regression.py`, `tests/testdata/pentax-af/`, `scripts/check-af-fix.py`, gate changes | New regression protection for AF #359 and Pentax USB recognition. Some are uncommitted in the patcher checkout. | **KEEP/HOLD**; do not build or flash from this dirty tree. |
| `docs/evidence/k3iii-k01-reattached-20261129/FINDINGS.md` | Direct-PC K-3 III and K-01 evidence: K-3 capturetarget behaviour, K-3 capture return/file discrepancy, and K-01 SCSI reachability/packaging gap. | **KEEP**. |
| `/home/ian/lgp-v117-src` at `5e98b9d46` (`reconcile-359-369`) | Local-only merge of the AF fix `089ae66c7` with section-qualified config names `9877ed72b`; ahead two commits and not pushed. | **KEEP/HOLD**; this is the clearest currently unreconciled driver work. |
| `PrivateResearch/archives/pentax-workspace-convergence/20260930/` | Recovery archive for retired branches, dirty files, ignored build files, bundles, and hashes. | **KEEP**; do not substitute the archive for a working checkout. |
| `PrivateResearch/.astro-v94.TrArG1/` | Historical Astro research checkout containing the document inventory, emulator evidence, K-1 II controls evidence, and old source records. | **KEEP as research/archive** until unique evidence is compared. |
| `PrivateResearch/polaris-evidence/` | Raw/private Polaris evidence, approximately 159M. | **KEEP**. |
| `/home/ian/Documents/polaris-v109-sd-recovery-20261115` and `/home/ian/polaris-rescue` | Recovery/install material that may be needed if the rig becomes unreachable. | **KEEP until the morning run is complete**. |

## Firmware packets and release artifacts

The packet registry in `docs/FWPKT-PROVENANCE-CONTRACT.md` is the authoritative
identity index. The filesystem contains many copies, but a filename or version
number alone is not provenance.

Observed counts, including nested build/test copies rather than unique packets:

| location | packet zip count | interpretation |
|---|---:|---|
| `BenroPolarisPatcher/out` | 223 | Candidate outputs, extracted packages, and test copies. |
| `PrivateResearch/firmware-packets` | 139 | Canonical private packet archive. **KEEP.** |
| `/home/ian/polaris-v101/out` | 435 | Old checkout plus nested build/publish copies; not a canonical source. |
| `/home/ian/pr-publish-v105`, `pr-publish-v117-118`, `pr-pub-astro-v99` | 387 combined | Detached PrivateResearch worktrees with repeated packet stores. |

The latest packet records are important but are not equivalent to hardware
qualification:

- v121 is registered and published at
  `PrivateResearch/firmware-packets/6.0.0.54.121--astro-v121-companion-reporting-complete-kit-20261128/`.
  Its complete SHA-256 is
  `06287ab1576a0193d9d839a18120c8071f3665f2f60e6e1a968a58cf141f1d68`.
  The local patcher copy has the same hash. The registry currently says **not
  installed**, while the uncommitted v121 evidence reports an operator-observed
  rig run. The morning preflight must resolve this contradiction from the live
  device; do not assume either state.
- v117 is the recorded restore candidate for the previously installed rig state.
  The patcher, PrivateResearch, and `pr-publish-v117-118` copies were checked and
  have the same SHA-256:
  `2629edf1147f2f757d0bd4dace40fe37738b64de1251539697800c40c562feca`.
  Keep at least the canonical PrivateResearch copy and one local accessible copy
  until the installed identity is independently verified.

## Large roots and likely cleanup classes

| path | observed size | classification | check before any future removal |
|---|---:|---|---|
| `BenroPolarisPatcher/out/.build-env` | 5.8G | **CLEANUP CANDIDATE** — build environment/cache | Keep logs and any unregistered artifact needed to explain a release; confirm every registered packet and evidence bundle is elsewhere. |
| `BenroPolarisPatcher/out/.host-tmp` | 822M | **CLEANUP CANDIDATE** — host build scratch | Search for unique logs, source pins, and unregistered binaries first. |
| `BenroPolarisPatcher/out/astro-v117-*`, `astro-v118-*`, `astro-v119-*`, `astro-v120-*`, `astro-v121-*` | 164–491M each | **KEEP/HOLD** — named candidate evidence and recovery lineage | Compare packet hash to registry/private copy and retain the evidence summary before considering the build tree. |
| `BenroPolarisPatcher/out` older `o-v*` candidate directories | many 163M trees | **CLEANUP CANDIDATE, not blanket disposable** | Use the registry row, evidence directory, and published/private copy. Preserve any candidate that is the only local restore packet. |
| `/home/ian/polaris-v101/out/.build-env` | 65G | **HOLD** | This checkout has dirty release scripts and `install-v115-loop.sh`; inspect/reconcile those files before touching the cache. |
| `/home/ian/polaris-v101/out/.publish-privateresearch` | 12G | **CLEANUP CANDIDATE after provenance comparison** | It is likely a publish staging duplicate, but compare packet hashes and check for unpublished artifacts. |
| `/home/ian/polaris-build-73/.buildtmp` | 5.0G | **CLEANUP CANDIDATE** | Preserve the v90 build log and any unique build/source-provenance records first. The parent is a non-Git 7.6G old build workspace. |
| `/home/ian/.cache/polaris-build-tmp` | 4.9G | **CLEANUP CANDIDATE** | Contains v113 build/flash logs and qualification transcripts; copy unique records into evidence before cleanup. |
| `/home/ian/.cache/polaris-tmp` | 934M | **CLEANUP CANDIDATE** | Treat as temporary only after checking modification dates and open processes. |
| `/home/ian/.cache/polaris-live` | 7.5M | **HOLD** | Contains `pgphoto.live`; provenance is not established. Keep until no longer needed for emulator/research comparison. |
| `/home/ian/tmp/polaris-cat-test-*` | 16K each | **CLEANUP CANDIDATE** | Synthetic test fixtures only, after confirming no process references them. |
| `/home/ian/pr-publish-v105` | 9.2G | **CLEANUP CANDIDATE after comparison** | Detached PrivateResearch worktree; most space is repeated firmware packets. Check unique non-packet files first. |
| `/home/ian/pr-publish-v117-118` | 11G | **CLEANUP CANDIDATE after comparison** | Detached PrivateResearch worktree; contains exact v117 restore copies and research patches. Retain one restore copy and unique notes. |
| `/home/ian/pr-pub-astro-v99` | 17G | **CLEANUP CANDIDATE after comparison** | Old PrivateResearch main checkout, behind remote; compare its evidence and packet set before retiring. |
| `/home/ian/polaris-build-71`, `polaris-build-72` | 816M, 838M | **HOLD** | `polaris-build-72` has an uncommitted gate edit; `polaris-build-71` may contain the corresponding evidence tree. |
| `/home/ian/astro-v106-build` | 1.7G | **CLEANUP CANDIDATE after comparison** | Clean old Astro branch with a large evidence tree; compare unique evidence to canonical Patcher/PrivateResearch. |

Exact duplicate packet copies were demonstrated for v117 and v121, so the
duplicate class is real. It is not safe to infer that every same-sized old
candidate directory is duplicate: packet name, appfs hash, driver SHA, patcher
SHA, and evidence all matter.

## Unreconciled local work

These were found and must not be silently discarded:

| path | state | action needed |
|---|---|---|
| `/home/ian/lgp-v117-src` | `reconcile-359-369`, `5e98b9d46`, ahead 2, local only | Review and either push/merge deliberately or preserve as a named recovery branch. |
| `/home/ian/polaris-v101` | `main` at `34e28bb`, dirty release scripts and untracked installer loop | Decide whether this is still an active release investigation; do not clean the 65G cache first. |
| `/home/ian/v95-build` | dirty `feature/astro-native-platesolve` | Preserve as separate Astro work, not camera-support delivery. |
| `/home/ian/pw99` | untracked `docs/pc-side-camera-descriptor-probe.md` | Useful read-only descriptor result; compare/recover into the owning documentation if still needed. |
| `/home/ian/polaris-build-72` | dirty `tests/run_prerelease_gate.sh` | Compare with canonical gate before any cleanup. |
| `OpenPolaris/.codex-next-21` | detached `a28c0059`, clean, 377M | Review ancestry and purpose before retiring the linked worktree. |

## Recommended cleanup order, when explicitly approved

1. Freeze and hash the current inventory; do not delete while Copilot or another
   agent has an active session.
2. Preserve the current dirty files and the local driver merge in a named branch
   or archive, after review.
3. Deduplicate packet bytes by SHA-256, retaining the canonical PrivateResearch
   copy, the installed-release restore copy, and any packet that has unique
   evidence.
4. Move old build caches to a dated quarantine rather than deleting them first;
   re-run provenance and evidence searches from the quarantine.
5. Only then retire detached worktrees and old clones whose unique files have
   been compared and recorded.

No part of this sequence was performed in this session.
