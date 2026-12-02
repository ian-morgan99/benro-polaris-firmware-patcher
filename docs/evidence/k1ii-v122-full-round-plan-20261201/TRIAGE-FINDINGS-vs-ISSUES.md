# Triage — codex FINDINGS.md against the live issue tracker

Generated 2026-12-02. Source: `k1ii-v122-full-round-20261201-115753/FINDINGS.md` (21 sections)
plus `HANDOVER.md`, cross-checked against `ian-morgan99/benro-polaris-firmware-patcher`.

> Note on the tracker: `gh` is linked to `blaineam/benro-polaris-firmware-patcher`, which only
> has issues up to #21. The real tracker with the high-numbered issues is
> **ian-morgan99/benro-polaris-firmware-patcher**. Always pass `--repo` explicitly; a bare
> `gh issue create` files into the wrong repository.

## Verdict: do not file ~20 new issues

Every substantive finding maps onto an existing open issue, is already fixed by the driver
commits pushed today, or is a retracted claim / probe artifact. Filing fresh issues would
fragment context that has already accumulated under the existing numbers.

## Classification

### A. Already fixed on the new pin (b60d0e0a5) — no issue needed
| Finding | Resolution |
|---|---|
| §15 `-110` on delivery, holder unknown | `gp_camera_get_extra_capture_files` leaked `pc->used`; fixed in driver `b60d0e0a5`, guarded by `tests/test-camera-used-contract.py` |
| §7 WBS-04.6 FAIL (delivery) | same root cause |
| §10 "what holds the camera" blocking unknown | closed statically; `pc->used++` exists once in libgphoto2 (`gphoto2-camera.c:199`) and the decrement once (`:47`) |
| K-3 III recovery deadlock (separate trail) | driver `0c55915d3`, default-off via `LIBGPHOTO2_PENTAX_RECOVER_UNREADABLE_SESSION=1` |

These two are the only genuinely unfiled defects found, and both are already fixed — file to
close if you want public records, not as open work.

### B. Already filed — validate against the existing issue, do not duplicate
| Finding | Existing issue |
|---|---|
| §15 `-1005` collapses real gphoto codes | **#391** (allowlist propagation), plus #181 mapping |
| §15 pgphoto `capture end -39162 ms` negative duration | **#218** — exact match |
| §2 shutter `ret:-1` / `-2110` / `-6` | **#314** (K-1 II), **#316** (K-3 III), #235 |
| §3 live view stops when no client consumes it | **#377**, #376 |
| §9 per-frame preview cost (~6.1 s) | **#374**, #376 |
| §11 code 291 *is* sent, reconnect starts preview | **#376** — this finding *contradicts* #376's premise; correct the issue rather than filing a new one |
| §5 stage-2 admission gate hot, `owner_held_ms` 931–4750 ms self-reentrant | **#175**, #177 (adjacent: pending-state with no path back to zero) |
| §6 / §14 capture refused, store full `-115` | **#182** (supervisor health), #146 (session lifecycle) |
| §12 our preview throttle not the cause | evidence note for #374/#376, not a defect |

### C. Not product defects — exclude from any fix count
| Finding | Why excluded |
|---|---|
| §16 codex's own probe bugs | its instrumentation, recorded so they are not re-read as device faults |
| §4 USB "flapping" | **retracted** by codex itself — wrong log generation, kernel shows no disconnect this boot |
| §10 same-tid ⇒ self-reentrancy inference | **retracted** in HANDOVER §10 |
| §8 iPad crash | no device-side evidence at all; Benro Connect iOS app, not Stage-2. Cannot be diagnosed from head logs |
| §7 WBS-04.4 / 04.4b UNKNOWN | readback unavailable — an evidence gap, not a defect |
| §7 WBS-04.5 AF | needs mounted lens + physical observation — a test gap |
| §7 WBS-04.7 Bulb | BLOCKED by #293 policy, not a failure |

### D. Process / provenance gaps (real work, not camera defects)
1. **v122 registry row** — was absent; `device-identity.py` returned FATAL. **RESOLVED 2026-12-02**:
   row added as CERTIFIED, `device-identity.py --expect-release 6.0.0.54.122` now returns
   `IDENTITY VERIFIED (exit 0)` against the live head.
2. **Manifests disagree on v122's driver pin** — `astro-candidate-manifest.json` says
   `276ef74378…`; `release-change-manifest.json` `baseline.libgphoto2_commit` says
   `089ae66c74…`, which is **v121's** baseline. `install-manifest.json` records none. Recorded in
   the registry row's `gap` field; should be corrected or explained.
3. **Clamp/retry transcripts never persisted** — `/app/Clog.txt` rotated on the 18:02 reboot. Two
   conflicting figures exist in prose (40×50 ms vs 120 attempts/11911 ms). Do not quote either.
4. **Experimental loader binaries unrecoverable** — no hash, no artifact; reproducible only from
   `experiment-source/93a0b7d+dirty.diff`.
5. **Post-install reboot on 2026-11-30 unexplained** (`rig-install-v122-20261130/SUMMARY.md`).
6. **#183 empty-path guard coverage gap** — present in v122 but cannot catch pgphoto fabricating
   success without calling the core (observed once at 00:45: `ret 0` in 1 ms, no `initiate-return`,
   then `state:5`). Belongs to #391.

## New finding from this round's raw logs (not in FINDINGS.md)
The 00:45 false success is a **distinct** failure mode from the leak: pgphoto returned success
without ever entering libgphoto2. Our guard checks `ret == 0` from the real call
(`stage2_loader.c:2309`) and had nothing to intercept. Worth a comment on #391 so it is not
closed by the leak fix alone.

## Blast radius, corrected
`libgphoto2.so.6` md5 `e3f295b3…` is byte-identical in v117 and v122, so the leaking function
shipped in both. The trigger — `stage2_report_extra_capture_files` — arrived in patcher commit
`f867a20` (2026-11-28, issue #362). Releases before that carry the defective driver but never
call it and do not wedge. **Earlier `-110` reports under #160 are NOT explained by this leak and
must not be closed by it.**
