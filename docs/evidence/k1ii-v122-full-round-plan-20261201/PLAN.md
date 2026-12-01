# K-1 II full test round on v122 — plan, sequence, evidence rules

Target rig: `d13e86`, `root@192.168.0.1`.
Installed identity (read live 2026-12-01):

```text
/app/FwVer                 FwVer:6.0.0.54.122;date:2026.11.30;
build_id                   astro-v122-config-name-fix-refusal-log-20261130
libgphoto2 pin             276ef74378e812237d3cbbaae86088c7387781bc
patcher commit             e572f7f6fc0db32090c103a0cf9bcde4a57e7c60
kit                        installed-verified, /api/version aligned:true, 8090 serving
SD card                    NEW (238 GiB), 0 fat_bmap_cluster errors since boot
camera at plan time        absent from bus
keepalive                  armed (pid recorded in the run transcript)
```

Restore packet for the running build is verified byte-identical:
`out/astro-v122-config-name-fix-refusal-log-20261130/FwPkt.zip`
SHA-256 `a733d2bd728e80650055d4614fc5556412efab2760e6fdf0711eb0ceb1a06b15`,
MD5 `30b7ec81c63c247e36fd824d36530a2c`, 68420017 bytes. Reversibility gate is satisfied.

## Why this round matters — what v122 actually changed

v122 moves the driver pin `089ae66c7` → `276ef7437`. Exactly two functional driver
commits plus a merge:

1. **`9877ed72b` — section-qualified config names (#369/#389).** Before it, a caller
   passing `/main/imgsettings/iso` failed the bare `strcmp`, escalated to a full tree
   walk and re-read every descriptor. Measured on a physical K-1 II: **63 transactions /
   8.274 s** versus **13 transactions / 2.19 s** by leaf name. pgphoto passes
   section-qualified names, so this ran ~100× per boot. This is the first build where
   that fix exists on the head. It has **never been re-timed on a body running v122.**
2. **`276ef7437` — refusal attribution.** Adds `pentax-write: refusing write; body
   reports %s=no` at the shared Pentax write choke point. Present in the shipped
   `ptp2.so`, **never emitted on real hardware.**

Two facts that bound what this round can claim:

- The ARM Stage-2 emulation gate was **skipped** at build (no harness src). These
  Stage-2 bytes' first execution anywhere was this boot.
- AF is **not new in v122**. #359 shipped in v119 (`089ae66c7`, an ancestor of this pin)
  and was qualified at Layer-A on a physical K-1 II on 2026-11-27. What is still open is
  AF **through the head's own runtime**, and the K-3 III regression check.

## The single highest-value measurement

`docs/evidence/issue369-389-measurements-20261127/FINDINGS.md` decomposed the leaf read:

| shape | ops | wall |
|---|---|---|
| 1 leaf, fresh session, leaf name | 13 | 2.25 s |
| 4× same leaf, one session | 13 | 2.275 s |
| section-qualified `/main/imgsettings/iso` (pre-fix) | 63 | 8.45 s |

90.7 % of the 2.25 s is two vendor-mode round-trips **per process** (enable ≈1.528 s,
disable ≈0.504 s), not per read. So:

- The fix should move a section-qualified read from ~63 ops/8.4 s to ~13 ops/2.2 s.
- It will **not** remove the ~2.0 s floor. Anything still above ~2.5 s after this build is
  a different defect, not #369/#389.

That gives a hard pass/fail line for T4 below instead of a subjective "feels faster".

## Sequence (strict order; each gate blocks the next)

Batch all cable moves. Every physical move is recorded as
`CAMERA / ATTACHMENT / LAYER / PATH / USB=<freshly observed identity>`.

### Phase 0 — readiness, no camera commands

| # | Action | Pass line |
|---|---|---|
| 0.1 | `nmcli dev wifi \| grep 48:E7:DA`, `ip route get 192.168.0.1`, `ssh cat /app/FwVer` | all three agree it is the rig, not the router |
| 0.2 | keepalive armed (#339) | pid present in transcript |
| 0.3 | `scripts/probe-config-gate.py` | every code answers a real list; **UNKNOWN ≠ 0** |
| 0.4 | pgphoto pid, `/proc/<pid>/maps`, `/proc/<pid>/environ`, md5 of both `libgphoto2.so.6` copies | stage2 paths loaded, cores match |
| 0.5 | `scripts/pull-mlog-clog.sh` baseline snapshot | pre-run log offsets recorded |
| 0.6 | confirm exactly one camera owner, no stale listener | stop if a second gphoto client exists |

### Phase 1 — attach K-1 II to the Polaris (hub port `1-1.2`)

Known-good route is the hub at `1-1.2`. Direct USB-C (Bus 002) has **never** enumerated a
camera on any firmware — do not use it to conclude anything.

| # | Action | Pass line |
|---|---|---|
| 1.1 | power camera, poll `lsusb` for `25fb:0183` | appears at `1-1.2` (observed today) |
| 1.2 | `canary-probe.py --probe` until `state:1` | model resolves, not `model:none state:-5/-53` |
| 1.3 | record `dmesg` attach lines + Clog init | no `sp_Gphoto_Init ret -5`, no `-53` persisting |

`state:-53` after enumeration means the daemon cannot claim interface 0 — that is a Layer-B
finding, not a recognition failure. Capture it and stop before shooting.

### Phase 2 — read-only config surface (no writes)

| # | Action | Pass line / what it proves |
|---|---|---|
| 2.1 | `canary-probe.py --list-shutters --result-json …` | writable slot list published; record index for `00-20` style values |
| 2.2 | full config tree read, timed | baseline for #369/#389; compare to the 4.95/4.48/4.62 s v121-era figures |
| 2.3 | `capture-outcomes.py` + `find-unmatched-capture-attempts.py` on current logs | distinguishes *nothing wrong* from *nothing looked at* |

### Phase 3 — the v122-specific measurement (T4)

Time a section-qualified read against the leaf-name control, same session:

```sh
# on the PC, Layer-A only, camera directly attached, v122 driver tree
gphoto2 --debug --get-config /main/imgsettings/iso     # expect ~13 ops / ~2.2 s on v122
gphoto2 --debug --get-config iso                        # control, should be identical cost
```

Count `gp_send_and_receive` lines for ops and use the debug timestamps for wall time.
Pass = section-qualified ≤ leaf-name ops **and** ≤ ~2.5 s. If it is still ~63 ops, the fix
is not in the running bytes — that is a packaging finding, not a driver finding.

Then on Layer-B (head), measure the same property through the head's own path and record
`held_ms` from any refusal line. Expectation: refusals should now be **named** by
`pentax-write: refusing write; body reports <bit>=no`. First emission of that line on real
hardware is itself a result worth recording.

### Phase 4 — the bounded qualification round (Layer B)

```sh
scripts/camera-qualification-round.py --host 192.168.0.1 \
  --ssh-host root@192.168.0.1 --plan          # print cases, touch nothing
scripts/run-qualification-round.sh            # no Bulb on the first pass
```

Cases and the issues each one is the evidence for:

| case | covers | open issue it feeds |
|---|---|---|
| WBS-04.1 | K-1 II crash + readiness | #285, **#253** (startup exceeds readiness window) |
| WBS-04.2 | preview OFF and idle | #275, #274, #377 |
| WBS-04.3 | live-view integrity | #147, #146, **#363** (garbled lower region >50 % on K-1 II) |
| WBS-04.4 | control stickiness | #276, #277, **#233** EV readback, **#232** `0xd02b`/`0xd035` |
| WBS-04.4b | whole-window re-apply | #276, #277, #233 |
| WBS-04.5 | autofocus | **#359 runtime path**, #278, #234 |
| WBS-04.6 | capture lifecycle | **#235**, **#315** (negative durations), **#392/#362** companions, #305 |
| WBS-04.7 | Bulb cancel safety | #251 — **second pass only**, `--with-bulb --i-am-present` |

Verdict is decided by `scripts/qualification-verdict.py`, not by grepping PASS/FAIL.
Exit 0 = clean, exit 2 = qualified with gaps (each SKIP needs a machine-evaluated reason).
Never collapse `PASS` / `BLOCKED` / `UNKNOWN` / `CODE_COMPLETE_UNVERIFIED`.

### Phase 5 — targeted known-defect probes (only after Phase 4)

| probe | issue | expected on v122 | why it is still worth running |
|---|---|---|---|
| shutter write `0xd00f` + live readback + exact restore | **#235** | likely still FAIL | ISO/aperture succeed, so "all Pentax writes fail" is already disproven; v122's new refusal line may finally **name the bit** that blocks it — that is the missing piece of #235 |
| dual-format capture, count delivered files | **#392/#362** | `companions=1` expected, RAW still not published | detection works; delivery does not |
| capture duration sign in Clog | **#315** | expect negative again | 32 negative / 0 positive across every log ever written on this rig |
| bare `--capture-image` vs `--capture-image-and-download` | #395-adjacent | bare reports OK, nothing enumerable | open anomaly, cheap to re-confirm |
| preview frame rate over 60 s | **#374/#376** | ~0.08 FPS expected | WebUI never sends code 291; measure before/after any fix |

### Phase 6 — Layer C (OpenPolaris), only if the matching Layer-B case passed

One read-only discovery/settings check on `:8090`, then one operator-approved capture.
Route a defect to OpenPolaris **only** when Layers A and B both pass.

### Phase 7 — Bulb, separate supervised pass

`--with-bulb --i-am-present`. Requires a human who can physically interrupt the shutter.
Include cancellation and recovery evidence (#251). Never combine cable reconnect, camera
power cycle, pgphoto restart and Polaris reboot in one recovery step — one variable at a time.

## Evidence capture — exactly what to produce

One dated directory, mirroring `docs/evidence/polaris-morning-camera-run-20261201/README.md`:

```sh
export RUN_ID=k1ii-v122-full-round-$(date +%Y%m%d-%H%M%S)
export EVIDENCE=docs/evidence/k1ii-v122-full-round-plan-20261201/$RUN_ID
mkdir -p "$EVIDENCE"/{identity,layer-a,layer-b,layer-c,logs,json}
```

Per case, mandatory:

- exact command line and exit code;
- UTC start/end;
- `CAMERA / ATTACHMENT / LAYER / USB` header recorded after every physical move;
- result JSON (`--result-json`) where the tool supports it;
- a **redacted** correlated log slice via `scripts/k1ii-capture-trace.py` — never a raw
  `cat` of Clog/Mlog;
- for any capture: pre-settings, lifecycle events, exact output path, size, mtime, SHA-256,
  EXIF `ExposureTime` compared against the exposure the case claims (#186), and proof the
  file is new rather than stale;
- before/after Wi-Fi counters (`monitor-wifi-qualification.sh`) for anything long-running;
- first divergence point and the single recovery action used.

Hard rules from `polaris-evidence-discipline`:

- **Never quote credential values** — name the field only. `code:790` writes account
  material into rotating logs; use the redacting scripts, never raw log dumps.
- An empty grep is a broken probe, not a healthy device. Prefer
  `probe-config-gate.py`, `capture-outcomes.py`,
  `find-unmatched-capture-attempts.py` over ad-hoc greps. `/app/Clog.txt` does not exist on
  `.115+`; logs are at `/app/sd/system/log/Clog_*`.
- Every mechanism claim cites the producing code, not the log line. Run
  `scripts/find-authoritative-source.py <symbol>` before any "vendor limitation" sentence.
  A symbol missing from our repos is **not** evidence of vendor ownership — that exact
  mistake cost a whole AF investigation.
- Label every result as exactly one of `logic-tested` / `device-installed` /
  `hardware-qualified`. A harness pass is never recorded as a hardware fix.

## What to do with the results

1. **Update the existing issues, do not file new ones for known symptoms.** The v118 triage
   in `docs/K1II-ISSUE-PLAN-20261126.md` already mapped every K-1 II symptom to an open
   issue. Re-confirming a failure on v122 is a comment with new evidence, not a new issue.
2. **New issues only for genuinely new first divergences**, and only after
   `find-authoritative-source.py` has been run.
3. **Close or advance #369/#389** if Phase 3 shows the op count actually dropped on a body.
   The fix is currently `logic-tested` + `device-installed`; a measured Layer-B timing makes
   it `hardware-qualified`.
4. **Record the first emission of the refusal-attribution line** against v122 — that
   promotes `276ef7437` from "present in bytes" to exercised.
5. Update `docs/FWPKT-PROVENANCE-CONTRACT.md` for v122: its row currently says
   *DEVICE_INSTALLED only, not HARDWARE_QUALIFIED*. Only the specific operations that pass
   may be upgraded, per body, with evidence paths cited.
6. Keep results bound to the build that produced them. A v118 result is not a v122 result.

## Efficiency rules that came from real lost sessions

- **Batch cable moves.** Layer-A PC work and Layer-B head work are separate blocks; do not
  interleave. Every move costs minutes and risks a stale session.
- **Read-only before any write; writes before any shutter.** A failed read is cheap; a
  failed capture leaves an unknown file on the card.
- **Never delete an unknown RAW/DNG or transfer candidate to clear state.** Establish
  ownership first. `OUTCOME UNKNOWN` is a stop, not permission to shoot again.
- **Save the first failure before retrying.** Retrying without saving hides the failure mode.
- **Do not reboot to make a test look clean**, and do not re-run a case whose inputs have
  not changed — re-scoring is offline: `camera-qualification-round.py --analyze-only BUNDLE`.
- **One camera owner at a time.** A second gphoto2 client produced false failures twice
  already (`usb-busy … -53`).
- Do not tune the Stage-2 gate lease/budget to chase LV flicker — `held_ms` is a downstream
  symptom of #389, and #389's remaining floor is the per-process vendor-mode round-trip.

## Impact on other camera bodies

**K-3 III — currently BLOCKED on the head, and that is now proven not to be software.**
Today the K-3 III failed to enumerate on **v114** as well as v122. v115 (`fbfa133a`)
introduced the native camera-admission gate; v114 predates it. Therefore the non-enumeration
cannot be caused by that gate or any later camera change. The same body and cable enumerate
on the PC, and the K-1 II enumerates fine on the same Polaris hub path. Remaining candidates
are body-specific electrical/connector behaviour. Use `scripts/k3iii-hub-l0-evidence.sh` for
the Layer-0 record; it refuses to infer VBUS because per-port power is unobservable on this
kernel — report power as **unobservable**, never as "no USB power".

**AF blast radius (#359, shipped v119, present in this pin).** `supports_pc_live_view = 1`
is set for only two models, and the old AF getter required it, so `autofocusdrive` previously
existed on **only** K-3 III and K-3 III Monochrome. Removing that requirement exposes the
widget on **every supported Pentax model**:

| body | before v119 | after | status |
|---|---|---|---|
| K-3 III / Monochrome | present | unchanged | **needs a regression pass** — was the only body where AF worked |
| K-1 II | absent → `-1` | present | Layer-A qualified 2026-11-27; **head runtime still open** |
| K-1, K-P, K-70, K-3, GR III, 645D, 645Z, KF | absent → `-1` | present | untested, no hardware — record as UNVERIFIED |

The set path is gated on `conditions.af_mode != 0` and returns a clean error in MF, so a body
that cannot drive AF *should* fail cleanly — but that is not evidence.

**Shared paths this round touches for every body:** the config-name matching (`9877ed72b`)
affects any caller passing section-qualified names, which is pgphoto's normal behaviour on
all bodies; the refusal-attribution line fires at the shared Pentax write choke point for all
Pentax models. Neither changes control flow, but both are in bytes that run for every body.

**K-01 is a separate transport.** It presents as `25fb:0130` MSC/SCSI or `25fb:0131` PTP.
Do not classify an MSC-only K-01 as a ptp2 failure, and do not apply K-1 II/K-3 III capture
criteria to it (#378/#379/#380).

**Non-Pentax coverage.** Any change to shared Stage-2/loader paths needs representative
non-Pentax coverage before claiming no regression (#361, #259).

## Stop conditions

Stop and preserve evidence if: the Wi-Fi identity is the router; a second gphoto owner or
stale listener appears; the camera becomes unresponsive or a shot never returns to ready; a
file appears with no matching lifecycle event; the radio drops (record keepalive phase); or
an operation is about to be retried without saving its first failure. Physical power cycles
and cable changes are operator actions, never improvised remote workarounds.
