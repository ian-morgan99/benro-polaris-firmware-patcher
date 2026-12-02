# K-1 II qualification attempt on v123 — 2026-12-02

**Verdict: the pc->used fix is NOT qualified by this run.** The camera never took an exposure, so
the delivery path the fix targets was never reached. v123 stays
`INSTALLED-IDENTITY-VERIFIED-NOT-HW-QUALIFIED`.

## Installed identity at test time

`device-identity.py --expect-release 6.0.0.54.123` → `IDENTITY VERIFIED (exit 0)`, re-run before the
round. Camera: Pentax K-1 II, `state=1`, USB `25fb:0183`. One pgphoto (`pid 1541`) owning :8080.

## Harness round

```text
python3 scripts/camera-qualification-round.py --host 192.168.0.1 \
  --ssh-host root@192.168.0.1 --outdir /tmp/k1ii-v123-qual
```

Bundle: `extracted/camera-qualification-20261202-101711.tar.gz`. Summary
`{DEVICE_VERIFIED: 2, FAIL: 2, CODE_COMPLETE_UNVERIFIED: 2, UNKNOWN: 1, BLOCKED: 1}`.

| WBS | status | reason |
|---|---|---|
| 04.1 readiness | DEVICE_VERIFIED | pgphoto pids=3, 9090 reachable |
| 04.2 preview off | DEVICE_VERIFIED | state after off=0, no new get-frame in 5 s |
| 04.3 frame integrity | CODE_COMPLETE_UNVERIFIED | must be hashed camera→pgphoto→transport |
| 04.4 control writes | FAIL | applied=[], not-applied=[ev, iso, shutter] |
| 04.4b readback | UNKNOWN | readback unavailable |
| 04.5 AF | CODE_COMPLETE_UNVERIFIED | needs mounted lens + physical observation |
| **04.6 capture/delivery** | **FAIL** | **capture produced no 264 state at all** |
| 04.7 Bulb | BLOCKED | #293 forbids unattended Bulb; needs `--with-bulb` |

04.4/04.4b are the known #314 control-write failures, unchanged from v122. 04.6 is the one that
matters here.

## Why 04.6 failed — and why it does not test the fix

A direct shot gives a real protocol trace:

```text
TX 1&264&4&state:1;bulb:0;c:-1;#
RX 264@state:1#        -> CAPTURE state=1 lifecycle=[1]
RX 264@state:-115#     -> CAPTURE state=-115 lifecycle=[1, -115]
DONE states=[1, -115] files=[]
```

Live pgphoto stderr during the same shot:

```text
[pentax] capture=5 boundary=initiate-enter focus=2 companions=1
[pentax] capture=5 boundary=initiate-return ptp=0x200c
[pentax-recovery] capture=5 path=initiate reason=initiate-not-confirmed ptp=0x200c gp=-8 output_pending=0 action=do-not-replay-initiate; ...
[stage2] capture-outcome=storefull ret=-8 -> -115 (GP_ERROR_NO_SPACE) -- pgphoto drops unmapped error codes and would report success (issue #181)
ERROR: Could not capture image.
[10:22:39:001 INFO-]:captureImage[1579]:----captureImage ret -115  p:   ;
```

The camera rejects `InitiateCapture` with **PTP 0x200c (StoreFull)** → `gp=-8`. Our v123 remap
(`3bf5b93`) converts that to `-115`, which *is* on pgphoto's allowlist, so the failure reaches the
client as `-115` instead of being silently reported as a successful exposure. **That part works
exactly as designed** — it is the #391/#181 mitigation demonstrably firing on real hardware.

But no exposure ever happened, so `gp_camera_get_extra_capture_files()` was never called, and the
`pc->used` leak path was never entered. The leak manifests as `-110` on delivery *after* a successful
exposure; you cannot observe its absence when there is no exposure.

### A/B against v122 — identical

| build | result |
|---|---|
| v122 (`k1ii-single-shot-20261202.json`) | `states=[1, -115] files=[]` |
| v123 (`/tmp/v123-shot-1.json`, `-shot-2.json`) | `states=[1, -115] files=[]` |

Same outcome on both. This confirms the fix changed nothing observable *in this failure mode*, which
is expected — and confirms this run carries no information about the fix either way.

### The card is full in the camera, not the head

Code 775 reports `totalspace:243992 freespace:243889` — but that is the **head's** SD card. The
StoreFull is on the camera's own card; `/app/sd/normal` holds 0 files and the head never received one.
Nothing in `scripts/` deletes a camera-side object programmatically (`check-af-fix.py` references
`delete_object` for AF testing only). Clearing it needs the card to be emptied physically or from the
camera body.

## What must happen before v123 can be certified

1. Free space on the **K-1 II's** card (physical action — not scriptable from here).
2. Re-run a capture round and require at least one exposure that reaches delivery, i.e. `264`
   lifecycle ending in file arrival, with several consecutive captures and no `-110`.
3. Only then compare against the v122 baseline (`-110` on delivery after exposure) to show the fix
   removed the wedge.

## Corrections to claims I made earlier today

**The boot-hook log does retain history.** I committed that `/tmp/polaris-astro-boot.log` holds
"exactly one entry per boot, no history". That is wrong — it now contains 30 lines with three entries:

```text
1:Wed Dec  2 04:00:32 UTC 2026 polaris-astro boot hook
11:Thu Jan  1 00:00:03 UTC 1970 polaris-astro boot hook
21:Fri May  9 14:37:49 UTC 2025 polaris-astro boot hook
```

I had sampled it once, at 10 lines / 1 entry, and generalised from that single reading. The file
appears to be a capped buffer (~30 lines) with newest first, so it does keep the last few boots —
though entries carry pre-NTP timestamps on some boots (the 1970 row), which makes ordering unreliable.
The D5 conclusion itself is unchanged: there is still no pstore and no `/dev/watchdog`, so a reboot's
*cause* remains unattributable even though the *fact* of recent boots is partly recoverable.

**A reboot occurred on v123 that I did not initiate.** Boot time is derived from two independent
uptime samples that agree to the second: `10:08:37Z − 1447 s` and `10:24:12Z − 2382 s` both give
**09:44:30Z** (the second computed against `date +%s` on the head itself, so it is not subject to
workstation clock skew). My last observation before that was 04:22:23Z with boot 04:00:35Z. No
installer or `reboot` command of mine ran in that window, and my keepalive process had already exited.

**Cause unknown, and I am not claiming it was spontaneous.** The camera was physically attached to the
head sometime in that window — an operator was therefore present, so a deliberate reboot or a
power-cycle cannot be excluded. `pstore` is empty and not mounted, and there is no `/dev/watchdog`, so
there is no evidence either way: a clean `reboot` and a kernel panic are indistinguishable on this
device. That inability to distinguish is itself the finding, recorded in
`docs/evidence/k1ii-v122-full-round-plan-20261201/TRIAGE-FINDINGS-vs-ISSUES.md` D5.

The boot-hook log does **not** record this boot: its newest entry is `Wed Dec 2 04:00:32 UTC 2026`,
with no 09:44 entry. Its mtime is also inconsistent with that newest entry — `stat` reports
`2025-05-09 14:37:55`, older than the Dec 2 2026 line it contains. So this file is not a dependable
boot record, and "no entry for 09:44" cannot be read as "the boot hook did not run".

## Not claimed

- No `-110` regression test was possible; no exposure occurred.
- v123 is not `CERTIFIED`.
- The storefull remap's correctness here is evidence for #391/#181, not for the pc->used fix.
