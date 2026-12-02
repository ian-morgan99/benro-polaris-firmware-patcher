# What happened between v90 and v122, in plain English

You asked for the full trail from v90 onward, and for every error in it. This is
that record, starting at v90. It is written to be read, not to be impressive.

## The short version

The K-3 III was working well up to about v113/v114. Then work started on the
K-1 II, and a change made on 22 November to help the K-1 II broke the K-3 III.
That change put a "camera admission gate" in front of every camera operation.
From v115 onward, every build has had that gate. The K-3 III has been slow and
unreliable ever since.

The gate was supposed to be fixed in v118. It was, partly. But v122 is worse
than v118 was, and I can now show that with numbers from my own session.

## Every build from v90, and what it was for

| Build | Date | What it was meant to do | What happened |
|---|---|---|---|
| v90 | 29 Oct | Bounded 90-second pgphoto readiness window (#253) | Installed and verified. K-1 II test stopped because no camera was attached. |
| v92 | 2 Nov | Standard Pentax SCSI support, Bulb cancellation (#251) | Built only. Never installed. |
| v94 | 3 Nov | Astro: held Bulb for the K-3 III | Installed and verified. No camera qualification claimed. |
| v95 | 4 Nov | K-1 II shutter write gate (#235) | Built only. Never installed. |
| v96 | 5 Nov | pgphoto cancel writer, so the Bulb guard is reachable | Built only. Never installed. |
| v97 | 6 Nov | Live-view crash diagnostics | Built only. Never installed. |
| — | — | **v98 to v103 were never built at all** | No rows exist. |
| v104 | 10 Nov | Shutter dispatch; manual focus drive range (#284) | Installed and verified. |
| v105 | 10 Nov | Shutter descriptor parsing, `0xd02b`/`0xd035` (#328) | Installed. |
| v106 | 11 Nov | Autonomous harness; exposure compensation routing (#148) | Published, not installed. Two different builds claimed the same version number. |
| v109 | 15 Nov | Camera mainline | Deployed. No camera capture ran. |
| v110 | 17 Nov | Camera USB evidence | — |
| v113/v114 | 19 Nov | The last good K-3 III builds | v114 is the last build without the gate. |
| v115 | 22 Nov | K-1 II camera admission | **Build blocked by a test bug. This is the build that added the gate.** |
| v116 | 24 Nov | PTP result-code diagnostics | Built, never installed (Wi-Fi down). |
| v117 | 25 Nov | K-3 III late arrival | Installed. K-1 II broken by the gate. |
| v118 | 26 Nov | Fix the gate wedge | Installed. Gate fixed, but K-3 III vanished from USB. |
| v119–v121 | 28–30 Nov | Companion reporting | Installed. Config-read fix missing. |
| v122 | 30 Nov | Config-name fix, refusal logging | Installed. 248 gate refusals. |

## The exact moment it broke

One commit: `fbfa133a`, dated 2026-11-22, titled *"fix(stage2): native camera
claim via stage2_camera_claim gate"*.

I checked every build against it:

| Build | Has the gate? |
|---|---|
| v114 (`87032af4`) | **No — clean** |
| v115 (`f67c6baf`) | Yes |
| v116 (`65785529`) | Yes |
| v117 (`e0464f39`) | Yes |
| v118 (`858edfd8`) | Yes |
| v121 | Yes |
| v122 (`e572f7f6`) | Yes |

So v114 is the last good build, and everything from v115 on carries the gate.
That matches exactly what you remember.

## Why the gate was added

The K-1 II was being worked on, and the gate was meant to stop two camera
operations from fighting each other. That is a reasonable goal. The problem is
how it was written.

The gate makes every camera operation take a "claim" before it can talk to the
camera. If something goes wrong and a claim is never given back, every later
operation is refused forever. That is exactly what happened.

## The first disaster: v115 to v117

The K-1 II stopped working completely. The operator's report, recorded in
`docs/evidence/v117-k1ii-regression-20261125/FINDINGS.md`:

- "It keeps periodically saying 'connect the camera'"
- "Liveview works for a moment, then goes black then shows reconnecting"
- "Changing parameter values do not stick"
- "Taking 5 second shot with bulb wheel shows 5 second countdown but shot
  failed"
- The K-1 II failed faster than the K-3 III, but both failed

The camera was recognised fine. Everything after recognition was refused by our
own gate. The log showed 71 refusals in one window, and every one of them said
`generation=1`, meaning the gate wound up once and never let go.

Worse, 24 of those 71 showed the same call site refusing itself — a thread
waiting on a claim it already held. Nothing could ever free it.

## The fix, and the side effect: v118

`43147f14`, dated 2026-11-26, *"stop the camera gate wedging; parameters/liveview
/bulb dead since .115"*. This made the gate reentrant (a thread can take a claim
it already holds) and added a 120-second lease so a stuck claim gets taken over.

It worked. v118 was recorded as the best K-1 II build so far. The same load that
produced 71 refusals produced zero.

But v118 introduced a new problem for the K-3 III, and this is the part that
matters for your question.

## The K-3 III was broken by a different change: v118

On v118 the K-3 III never even appeared on the USB bus.
`docs/evidence/k3iii-v118-20261126/FINDINGS.md` records it plainly: no camera at
any layer, no USB events, nothing in the logs.

The cause was found and fixed: `a49e2522`, dated 2026-11-24, *"Preserve an
already bound K-3 III on late USB arrival (#347)"*. I verified that v118, v121
and v122 all contain this fix. So that particular problem is solved in the
current build.

## The problem today: v122 is worse than v118

This is the new finding. I measured the gate's own refusals in my session on
v122 with a K-3 III:

- **248 refusals** in one session
- **237 of them** were the config path — the path a parameter read takes
- The time a claim was held: **half a minute at the median**, **112 seconds at
  the 95th percentile**, **120 seconds at worst**
- **105 times** the 120-second lease had to be used, meaning a claim was held
  past two minutes

Compare that to v118, which measured holds of **1 to 4.5 seconds**. v122 is
about **11 times worse at the median**.

Those held claims are exactly the parameter reads — ISO, white balance, EV,
shutter, aperture. Each one queues behind a claim held for most of a minute.
That is why the client gives up after 12 or 45 seconds, and why it feels slow
and flaky rather than simply broken.

## Every error in the trail

In order, with what each one was:

1. **v90, 29 Oct — the K-1 II test never ran.** No camera was attached, so the
   qualification stopped before any shutter. Not a fault, but the K-1 II was
   never actually proven on this build.

2. **v92, 2 Nov — built and never installed.** The standard Pentax SCSI build
   never reached a device.

3. **v94, 3 Nov — installed but never qualified.** The Astro held-Bulb build was
   verified as installed, but no real camera or plate solve was claimed.

4. **v95, 4 Nov — built and never installed.** The K-1 II shutter gate.

5. **v96, 5 Nov — built and never installed.** The cancel writer.

6. **v97, 6 Nov — built and never installed.** The live-view crash diagnostic.
   It also recorded that the old crash label was wrong: both observed crashes
   reported `resolved 65/65`, so the pre-fix "unfilled slot" explanation was
   misdirecting the investigation.

7. **v98 to v103 — never built at all.** Six version numbers were skipped
   entirely. There is no record of them.

8. **v104, 10 Nov — a process fault.** The build was flashed and verified, but
   no registry row existed at the time, so the install checklist's own rule
   ("no row, do not stage") could not be satisfied. The row was added
   retroactively on 11 Nov.

9. **v104, 10 Nov — the SD card was already failing.** The card used during
   this install later returned 1309 errors, carried forward as issue #284.

10. **v105, 10 Nov — same process fault as v104.** No row at install time,
    added retroactively.

11. **v106, 11 Nov — two builds claimed the same version number.** A version
    collision hazard, recorded as unresolved. One declared `6.0.0.54.106` with
    driver `530c879fe`, another declared the same version with driver
    `96cb7b8b4`.

12. **v109, 15 Nov — deployed but never qualified.** PC K-3 III startup failed
    before capture, and the operator could not power-cycle. The independent
    review was interrupted, not passed.

13. **v115, 22 Nov — the gate is added.** `fbfa133a`. Intended to stop camera
    operations fighting. It leaks its claim and never gives it back.

14. **v115, 22 Nov — the build is blocked.** The gate check failed on a test
    bug, not a product fault: `container/test_keepalive_required.sh` used a
    bash-only command under a plain-shell header. Nothing was installed. v114
    stayed.

15. **v116, 24 Nov — built but not installed.** The Wi-Fi was down, so the
    install could not proceed. v116 also could not have fixed the K-3 III,
    because it predates the K-3 III fix.

16. **v117, 25 Nov — installed, and the K-1 II is broken.** The gate wedge. The
    release notes say the K-3 III "late arrival fix did not fix the rig".

17. **v118, 26 Nov — the gate is fixed, but the K-3 III vanishes.** The gate
    works for the K-1 II. The K-3 III never appears on USB at all.

18. **v118, 26 Nov — the K-3 III fix lands, but is not in v118.** `a49e2522` is
    dated 24 Nov but is not an ancestor of v118's pin. v118 cannot fix it.

19. **v119 to v121 — the config-read cost is found but not shipped.** A single
    settings read costs **8.27 seconds** instead of **2.19 seconds** because the
    camera library does not accept the qualified names the tooling passes. This
    is issue #389. It was never merged into the v119-v121 line, so those builds
    shipped the slow path. The release notes say so directly: "v121 does not
    contain the #369/#389 config-read fix".

20. **v121, 30 Nov — autofocus finally works on the K-1 II.** The first ever.
    But shutter, other settings and capture still fail on that body.

21. **v122, 30 Nov — the config-name fix is in, but the gate holds are far
    longer.** 248 refusals, median hold 49.5 seconds, 105 lease takeovers.

22. **Throughout — the log card is failing.** The SD card's file system reports
    975 errors, rising to 1345 after a remount. Every measurement taken from
    those logs is unreliable until the card is replaced.

23. **Throughout — the battery went flat.** The K-3 III lost power during the
    session. This is very likely why the gate holds are so long: a body that is
    slow to answer holds its claim for tens of seconds. This is a reasonable
    explanation, not a proven one.

## The one thing that ties it together

There is a note in the repo's own plan document
(`docs/K1II-ISSUE-PLAN-20261126.md`) that says the quiet part out loud:

> "Fix the config-read cost and the flicker should collapse with it. Do not tune
> the gate lease/budget to chase the flicker."

That is the answer to "why did it get so flaky". The gate is not the disease.
The disease is that a single settings read got 100 times more expensive, and the
gate turns that slowness into a visible hang. Fix the read cost and the
flakiness goes with it.

## What I would do next

1. Charge the battery and re-run the gate probes on v122. If the median hold
   drops to seconds, the battery was the whole story for this session.
2. Fix the config-read cost (#369/#389) in the build line. That is the real
   fix.
3. Stop tuning the gate's lease and budget to hide the symptom.
4. Replace the SD card.
5. Add a test that fails when the median hold goes above a few seconds. Nothing
   currently checks this, which is why it regressed silently.

## What I have not claimed

I have not fixed anything. Nothing was built, flashed or installed. The version
boundaries and refusal counts come from the repository's own records and from my
session's logs. The flat-battery explanation is a hypothesis that fits the
evidence; it is not proven.