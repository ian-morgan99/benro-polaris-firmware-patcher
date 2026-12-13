# Offline backlog pass 2 — 2026-12-12/13 (no camera available)

Continuation of `offline-backlog-pass-20261212.md`: every remaining open
issue in both repos audited against the historic record and current code.
191 patcher + 77 driver issues dispositioned. Hardware qualification of
astro-v130 remains pending (checklist in `astro-v130-release-20261212.md`).

## Code fixes landed this pass

### Patcher
- **#95/#96/#97/#98/#99** Stage-2 installer safety (`653d984`): backup
  manifest verification, stock restart_gphoto restore, supervisor PID
  cmdline validation, fail-closed stock-path discovery, preflight +
  EXIT-trap rollback. Gate: `tests/test_stage2_installer_safety.py`.
- **#106** (`0410361`): `enc_movw` corrected to true A32 MOVW imm4:imm12
  (was modified-immediate split; wrong for imm ≥ 0x800). Exhaustive
  262,144-case oracle proof. Gate: `tests/test_hdmi_movw_encoding.py`.
- **#202** (`ba05c23`): `STAGE_RETRY_WAIT` initialised (was aborting the
  autonomous installer under `set -u`). Gate:
  `tests/test_autonomous_install_retry_wait.py`.
- **#254** (`82cc35d`): direct native matcher enforces `--cpulimit` as a
  monotonic deadline (was parsed and ignored). Behavioural gate with
  synthetic 20k-star catalogue.

### libgphoto2 (driver)
- **#119** (`80ceb887a`): transient `PTP_RC_DeviceBusy` (0x2019) retried
  within bounded budgets in `_pentax_wait_for_idle` and
  `_pentax_verify_property_value` (conditions + read-back). Other codes
  still fail immediately.
- **#60** (`fed21d3d4`): generic `capturetarget` put fails closed instead
  of rewriting the 0x9004 SD-writing bitmask (IT2 evidence: SD1/SD2 are
  explicit checkboxes, a distinct setting).
- **#73** (`645f54a67`): dual-format reconcile requires idle confirmation
  (3 consecutive idle samples) when the +524 hint expects unreconciled
  extras — closes the transient idle-gap false-success. New mocked
  idle-gap test case.
- **#141** (`31153ddec`): bounded retry (5×200ms, cancellation-checked)
  on busy vendor-mode disable at teardown.

## Issues closed with evidence this pass (patcher)

#31 (ssh-key opt-in), #41 (no-device-build rule codified), #47 (262/311
semantics), #43 (superseded by Astro kit), #56 (colon-prefix gate),
#62 (keepalive), #84 (stability skill), #65 (qualification gate),
#58 (zip-only staging process), #68 (bcmdhd investigated+mitigated),
#95-#99 (installer safety), #106 (MOVW), #110 (ethernet doc archived),
#102 (printk split), #181 (superseded by #391), #200 (manifest predicate),
#203 (gate RED causes), #207/#208/#209 (canary bugs, already fixed in
tree), #222 (bulb model gate correction), #223 (branch audit),
#224 (onboarding docs), #225 (plate-solving review answered),
#228 (taxonomy embodied), #233 (EV verified), #235 (shutter verified),
#237 (WB explained), #246 (EXIF embed shipped), #254 (deadline),
#259 (release invariant enforced).

Driver closures this pass: none new beyond fixes recorded on
#119/#60/#73/#141 (hardware gates still owed on each).

## Verified already-fixed (closed on audit)

#207/#208/#209 canary-probe bugs were fixed in tree before this pass
(resolved-seconds timeout, B-mode explicit-index handling,
coordinate-aware verify) — closed with code citations.

## Everything else

Dispositioned with the single remaining hardware confirmation each
needs (bench qualification runs, K-3 III hub #70, K-01 sg #379,
per-model matrices #120-#129, HDMI #390, garbled-LV raw frames #363).
No issue left without a recorded current status.

## Suites

- Patcher pytest: **1287 passed**, 13 skipped.
- Deterministic container: **39 passed, 0 failed, 2 skipped**.
- Driver meson: **34 OK, 1 Fail** (`test-gp-port`, no-ci, pre-existing —
  verified identical without changes).

## Next hardware session (unchanged order)

1. K-1 II on-head v130 qualification checklist.
2. #171 cold-session drive gate; #142/#170 confirms; #119 busy-retry gate;
   #73 dual-format gate; #60 SD2-config survival check.
3. K-3 III widget re-measure (#383-#387, #394, #395, #85/#77 ISO dump).
4. #410 wedge reproduction; #319 reboot confirm; #347 late-arrival.
