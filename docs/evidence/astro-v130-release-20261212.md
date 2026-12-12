# astro-v130: built, gated, published, remote-verified, installed (2026-12-12)

Candidate `astro-v130-build-20261211` (`6.0.0.54.130`) taken through the release
orchestrator milestones. Hardware qualification is **pending** — the K-1 II is on the PC
bench, not on the head.

## Milestones

| milestone | result | evidence |
| --- | --- | --- |
| BUILT | ✅ | `scripts/build-astro.sh --version 130 --pin 866eca27…` after `build-doctor.sh` GREEN (28 checks). FwPkt.zip SHA-256 `2d8b2ec4…`, MD5 `80f5a739…`; bundle SHA-256 `b3410b81…` |
| ARCHIVES_VERIFIED | ✅ (local) | Manifest + hashes recomputed from disk; appfs MD5 `25e69ea5…` from extracted member |
| DOCS_GENERATED | ✅ | `docs/release-change-summary-v130-astro.json` + generated `RELEASE-IDENTITY.md` / `release-change-manifest.json` in the candidate |
| PRIVATE_PUBLISHED | ✅ | PrivateResearch commit `87da7d9b6`, path `firmware-packets/6.0.0.54.130--astro-v130-build-20261211/` (15 files). Completed manually after the publisher hit a missing git identity in its temp clone; staged bytes verified identical before commit |
| REMOTE_VERIFIED | ✅ | `verify-published-astro-candidate.py`: **ARTIFACTS_INTERNALLY_CONSISTENT (21 checks, 0 fail, 0 unknown)** against published bytes |
| DEVICE_INSTALLED | ✅ | `scripts/release/release-fwpkt.sh`: staged tree, on-device MD5 verify, reboot (uptime 56242→23), kit reinstall, `INSTALLED BUILD IDENTITY: PASS`. Receipt: `install_status=installed-verified`, `zip_sha256=2d8b2ec4…` |
| HARDWARE_QUALIFIED | ⏳ pending | K-1 II is on the PC. Head currently has the K-01 (`286 state:-105`). Qualification checklist below |

## Build incidents (all resolved, recorded for honesty)

1. First build failed the gate's drift guard: three new suites
   (`test_focus_jog_uses_262`, `test_liveview_stream_is_persistent`,
   `test_record_opcode_unsupported`) existed but were not in `PY_TESTS`. Registered with
   rationale; gate then GREEN (36 passed, 0 failed, 1 skipped: ARM emulation, no harness src).
2. Second build failed at release-identity generation: `baseline.patcher_commit` was a
   short SHA. Fixed to v129's full `11bd8c2d…`; third build succeeded.
3. Publish failed on missing git identity in the temp clone (known machine quirk).
   Completed manually in the same clone after verifying staged bytes.

## Verified live on the head after install

* `FwVer:6.0.0.54.130;date:2026.12.11;`, uptime reset proves a real reboot.
* `/app/restart_gphoto` carries the #410 camera check (`wait_camera_ready`, 3 refs).
* Served WebUI carries the rewired jog: `data-f` 0/1/2/4/5/6 ×2 groups, `send(262` in app.js.
* HTTP 200 on :8090; kit `installed-verified`.

## Reversibility

Restore packet for the previously installed v129 verified **before** publication:
`install-receipt.txt` `zip_sha256=4b42d905…` matches the on-disk
`out/astro-v129-af-fresh-frame-20261209/FwPkt.zip` exactly. A v129 registry row was
backfilled (it had been installed without one — same fault as .104/.105/.117).

## Qualification checklist (Phase 5, needs K-1 II on head hub 1-1.2)

- [ ] Enumeration + `286 state:1`; `282` stable across 6 reads
- [ ] EV/ISO/shutter/WB/aperture round-trips with restoration
- [ ] Electronic focus drive via `262` f=0/1/2/4/5/6 both directions, direction observed
      (expect `0xa00c` in cold session until libgphoto2 #171 lands — record, don't chase)
- [ ] AF sweep end-to-end (`handshake:1`, scores, settles) + giveup with preview off
- [ ] Capture soak ×6 with `773` events; bulb ×1
- [ ] Liveview reader churn: 0 opens / 60 polls; cadence recorded
- [ ] Preview on/off cycling ×3, session intact
- [ ] `restart_gphoto` into healthy session reports camera-ready; into wedged session fails closed
- [ ] `./tests/run_prerelease_gate.sh --canary --two-shot`

## Explicitly not claimed

* K-3 III on head (hub L0 #70 unresolved; qualified on PC only at this pin)
* K-01 on head (no sg driver on kernel 4.9.37; `286 state:-105`)
* Electronic focus drive acceptance on K-1 II cold sessions (libgphoto2 #171)
