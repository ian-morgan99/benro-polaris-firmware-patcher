# Offline backlog pass — 2026-12-12 (no camera available)

36-hour no-camera window used for a full offline audit of both repos'
open issues against the historic record, plus fixes for everything
safely fixable without hardware. Hardware qualification of astro-v130
remains pending (K-1 II on PC bench; checklist in
`astro-v130-release-20261212.md`).

## Code fixes landed

### libgphoto2 (driver)
- **#170** (`76f36a258`): DeviceInfoChanged handler now refreshes atomically
  (temp + free-and-replace on success, keep last-good on failure). Was leaking
  arrays and zeroing the cache on failed re-reads → DeleteObject missing.
- **#142** (`88f2fd947`): producer-side dedup of duplicate FILE_ADDED.
  `PTPOBJECT_ANNOUNCED` set on capture download; ObjectAdded handler suppresses
  re-announcement. pgphoto SIGSEGV (2/2) root cause removed at the producer.
- **#171** (`fc9935121`): reconcile LV read gated on
  `pentax_model_supports_pc_live_view`. K-1 II cold sessions no longer arm
  recovery-required from an unreadable placeholder property. (An initial
  property-code rename was caught as a misconversion — 53301=0xd035 — and
  reverted before landing; recorded in ptp.h.)
- Meson suite: 34 OK / 1 Fail (`test-gp-port`, no-ci, pre-existing — verified
  identical without changes by stash/rebuild).

### Patcher
- **#217**: `capture-shutter-list.py` false-EMPTY verdict fixed (real `Choice:`
  grammar, rc/type requirements, INCONCLUSIVE on error) + fixture gate.
- **#403**: WebUI focus jog coalesces while a send is in flight.
- **#397**: structured boot record in the astro hook (uptime + wall + prev).
- **#376**: probe scripts read-only by default (`--allow-writes` gate,
  configurable host); gate with verified negative control.
- **#302**: wpa.conf moved to UBIFS `/var/lib/polaris/` (mode 600 honoured)
  in all four touch-points, SD read-fallback retained.
- **#291**: `polaris-diagnostics.sh` (record/status/export/rotate) wired into
  boot stages; secret-free support bundle export.
- **#352**: secondary-network IP on the Device panel.
- Full suite: **1276 passed**, deterministic **39/0/2**.

## Issues closed with evidence (26)

Patcher: #408 #411 #409 (wedge family), #320 (focus range traced), #406
(camera-state gate), #407 (reply ring verified), #368 (child grab + reader),
#396 (upload names), #393 (kit check ordering), #398 (install command),
#400 (harness verdict), #399 (CONFIG lease), #405 (AF modes), #337 (identity
pattern), #339 (keepalive test), #338 (gate input pinning), #349 (manifest
coverage), #348 (accept-loop wedge), #309 (shutter dispatch verified),
#329 (apply-last), #321 (solve timeout logging), #273 (Wi-Fi UI), #272 (EBUSY),
#278 (AF premise stale), #265 (SD self-extract), #288 (indexes by design),
#292 (archive validation), #300 (regression suite wired), #365 (dead skill
citations), #370 (snapshot stall), #302/#290 (Wi-Fi secrets), #284 (FAT media).

Driver: #152 (aperture verified), #164 (form-less allowlist shipped), #165
(shared admission in pin + regression), #138 (no shutdown on disconnect),
#143 (shutter gate/verify), #161 (colon emitter + hyphen alias), #156 (MSC
naming row), #132 (branch retired).

## Issues updated, correctly still open (hardware-bound)

#410 (wedge reproduction), #404→#391 (allowlist residual), #253 (Layer-A
floor re-measure), #358 (supervisor hardware confirm), #234/#235 (single
observations), #374 (body cadence), #217 (coverage runs), #383-#387/#394/#395
(K-3 III widget re-measure at current pin), #392 (companion delivery),
#382 (magnitude grading — deliberate divergence), #328 (pgphoto cache),
#347 (late-arrival on-head confirm), #319 (reboot detection confirm),
#318 (product question), #270 (vendor wedge tracker), #271 (long-horizon
plan), #356 (auto-publish in build), #357 (CI half), #360 (UART correlation),
#361 (capability ledger), #364 (catalogue WBS), #366 (Alpaca feature),
#372 (battery shim), #377 (idle LV teardown), #379/#380/#378 (K-01 sg),
#388 (umbrella), #390 (HDMI matrix), #363 (garbled LV raw frames),
#314/#316/#313/#315/#317 (v104 cluster replays), #402 (boot ordering),
#403 (vendor-app polling), #331 (publisher licence assertion),
#350 (CI half), #351 (umbrella), #373/#375 (standing gates),
driver #171 (hardware gate), #170/#142 (hardware confirms),
#162/#153/#151/#150 (direct reproductions), #154/#155/#157/#158/#159/#160
(model qualification), #141 (write-tail optimisation, hardware-gated).

## Next hardware session (in order)

1. K-1 II on head hub: v130 qualification checklist (enumeration, round-trips,
   262 drive observation, AF sweep, capture soak, reader churn, restart
   readiness both ways, canary two-shot).
2. #171 gate: cold-session electronic drive returns 0x2001.
3. #142/#170 confirms: single FILE_ADDED, delete-file works at new SHA.
4. K-3 III widget re-measure (#383-#387, #394, #395) at current pin.
5. #410 wedge reproduction; #319 reboot-detection confirm; #347 late-arrival.
