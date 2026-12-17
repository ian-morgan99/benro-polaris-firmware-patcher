# v132 WBS-04 qualification round — 2026-12-17

`scripts/camera-qualification-round.py --host 192.168.0.1` (no bulb;
requires physical presence). Head on v132, aligned:true, K-1 II session
healthy. Bundle: camera-qualification-20261217-051045.tar.gz.

## Verdicts

| Case | Verdict | Note |
|------|---------|------|
| WBS-04.1 crash/readiness | DEVICE_VERIFIED | pgphoto pids=3, 9090 reachable |
| WBS-04.2 preview OFF/idle | DEVICE_VERIFIED | state after off=0, 0 new get-frame lines in 5s |
| WBS-04.3 live-view integrity | CODE_COMPLETE_UNVERIFIED | frame integrity must be hashed camera→pgphoto→transport→iOS; iPad crash reproduced separately; not automatable |
| WBS-04.4 control stickiness | **FAIL** | applied=['shutter'] not-applied=['ev','iso'] |
| WBS-04.4b re-apply probe | UNKNOWN | a control readback was unavailable, so re-apply cannot be distinguished from an unreadable camera |
| WBS-04.5 autofocus | CODE_COMPLETE_UNVERIFIED | AF requires a mounted lens and physical observation of focus change; no automated proxy can prove lens movement |
| WBS-04.6 capture lifecycle | UNKNOWN | states=['1','4','0'] files=[SP_0041.dng, SP_0041.jpg]; no complete SP_ output set within the transfer window, cannot attribute |
| WBS-04.7 bulb cancel | BLOCKED | requires --with-bulb; #293 forbids unattended Bulb tests |

Summary: {DEVICE_VERIFIED: 2, CODE_COMPLETE_UNVERIFIED: 2, UNKNOWN: 2,
FAIL: 1, BLOCKED: 1}. No case qualifies a camera on its own (#293 still
requires independent review).

## The one FAIL — WBS-04.4 control stickiness (EV/ISO readback gap)

Per-control evidence:
- **shutter (261)**: applied, attempts=1, readback="0" ✓
- **ev (260)**: not-applied, attempts=29, ack_ret=0, **readback=null**
- **iso (258)**: not-applied, attempts=29, ack_ret=0, **readback=null**

EV and ISO writes are **acknowledged (ack_ret=0) but never read back**
(readback=null after 29 attempts), while shutter applies and reads back
on the first attempt. This is the "round-trip every writable setting"
goal hitting a real gap: the EV/ISO write path acks but the readback is
unavailable, so stickiness cannot be confirmed. Matches #276/#277/#233/
#232 (control stickiness). WBS-04.4b (re-apply) is UNKNOWN for the same
reason — an unreadable control cannot be distinguished from a non-
re-applied one.

This is distinct from the AF 0xa004 failure (WBS-04.5, which is
CODE_COMPLETE_UNVERIFIED pending physical lens observation): EV/ISO is a
readback/verification gap on an otherwise-healthy session.

### Root cause probed directly (canary-probe Polaris client, 9090)

Two distinct behaviours, filed as #414:
1. **ISO writes (258) refused ret:-2 for every value** — iso:100/200/400/
   800/1600 all return `iso:<v>;ret:-2` (echoes value, rejects it). EV
   writes (260) ack cleanly: `ev:0;ret:0`. The ISO ret:-2 is the
   actionable camera/driver defect.
2. **On-demand bare reads of 258/260/261 all return `-100ret:-2`** — the
   camera refuses a standalone read query and only reports values inside
   the periodic settings snapshot (778/775/286 burst). The -100 is a
   sentinel. This is why the harness's `read_control()` poll can never
   confirm EV/ISO: bare reads always return -100/ret:-2, so
   `readback == str(value)` never matches → "not-applied" after 29
   attempts even though the EV write acked ret:0 with the value echoed.

So WBS-04.4's FAIL is partly a harness readback-path limitation (bare
reads refused) and partly a real ISO write refusal. Shutter "applied"
only because it uses `shutter_options()` (a different working path).

### Full writable-setting round-trip (completes the goal)

WB (259) and aperture (276) probed directly:
- **WB writes**: ack `ret:0` for wb:0/1/2 ✓
- **Aperture writes**: ack `ret:0` for f:1.4/2.8/4 ✓
- **Bare reads**: 259 → `-100ret:-2`, 276 → `-100ret:-1` — both refuse
  on-demand reads (same -100 sentinel pattern as 258/260/261).

Complete round-trip result for every writable control:
| Control | Write | On-demand read |
|---------|-------|----------------|
| shutter (261) | ret:0 (via shutter_options) | -100 ret:-2 |
| ISO (258) | **ret:-2 all values** | -100 ret:-2 |
| WB (259) | ret:0 | -100 ret:-2 |
| EV (260) | ret:0 | -100 ret:-2 |
| aperture (276) | ret:0 | -100 ret:-1 |

**ISO is the only write defect** (ret:-2 for every value); EV/WB/
aperture all write cleanly. **No opcode supports on-demand bare
readback** — all return the -100 sentinel, so stickiness can only be
confirmed via the periodic settings snapshot, not by polling. This
confirms #414's scope precisely.

## Cross-reference

- Capture lifecycle (WBS-04.6) produced SP_0041.dng + .jpg with states
  1→4→0, consistent with the clean capture trace in
  v132-capture-test-20261217/SUMMARY.md; UNKNOWN is a transfer-window
  attribution limit, not a capture failure.
- AF (WBS-04.5) CODE_COMPLETE_UNVERIFIED here; the separate
  af-iteration-harness run measured FAIL_AF_ONLY 0xa004 (see
  v132-capture-test-20261217/SUMMARY.md, #234).
