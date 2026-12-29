# K-1 II Green button trace · 29 December 2026

v143 identity verified, driver c87396031f77285e9b940038fcf2069e71b8a0cf, 25fb:0183. [Trace and offline result](trace.txt). Raw SSH debug private under out/v143-work/device/it2. This diagnoses the failed remote switch. It does not explain why camera timing was initially enabled.

## One remote attempt

Starting with preview off and the camera idle, handed USB ownership from pgphoto to the packaged CLI. One setter invocation, no shutter or focus. Before vendor enable, 0x900f returned 0x2017. library.c:12049 armed recovery. Vendor enable succeeded and the next 0x900f returned 576 bytes. The _put_Pentax_BulbTimerProbe gate (config.c:9972–9977) returned -110 before readiness checks. No 0x9013 request occurred in the traced session. A widget lookup mentioning 0x9013 is not a transfer. The subsequent 0x9001 was vendor teardown.

Before and after, camera timer on, 20 seconds, Tv locked. The restart guard was already held. The replacement service recovered. First 282 returned 0 during startup, then 3. Rechecked 286 ready, 268 read-only 20 and restored 292 off. No firmware changes or repeat attempts.

## IMAGE Transmitter 2.6.2.5

RemoteAssistant/MtpDevice.cs Connect 3582–3607 enables vendor mode before querying conditions, disconnect releases it at 3644. Compare library.c:12560 onwards which checks for interrupted work first. IT2 decodes Tv permission and timer separately at 5117–5132. It constructs camera duration choices only with both flags at 2484 and 2519. MainWindow.cs:3679–3723 displays camera time and disables app timing when the timer is on. Lines 3987–4004 gate editing. The Green click at 6102 invokes MtpDevice.cs:3751 and 5300, zero-argument 0x9013, response discarded. No verified timer-off command follows.

With the body timer off, IT2 selects held release mode 2 in the applicable Bulb branch at 4840. CamRelease at 3659 and transport at 5226–5238 start and terminate. MainWindow.cs:4964–4991 and 6890–6944 count after release and terminate on expiry. The software presets in our UI are local choices. IT2 does not prove Green switches the timer on this body.

## Reproduction and boundary

[Offline fixture](replay.py) ran against a fresh native Meson build of the pinned source with ptp2 and research capture enabled. It injects the recovery flags into the existing mock transport test, reproducing -110 with zero requests, then restores the clean fixture as a control. It does not simulate initialization or demonstrate a physical timer switch.

The K-1 II is mounted on Polaris. No direct PC body was visible. Before editing the driver, reproduce initialization with the same pin directly over USB per the driver ownership rule. If confirmed, test a narrowly scoped post-enable recheck for previously unreadable conditions only. Require independent proof of idle and Live View off. Preserve prior recovery, candidate, activity, transfer and pending-output barriers. Never blindly clear recovery or use a shot to clear it. Only a traced 0x9013 followed by timer off, software enabled and a changed 268 list establishes the switch.

## v144 preflight · 29 December 2026

The source was still c87396031 on both local and remote main. Meson test-pentax-reconcile and test-pentax-config-name-path both passed. The revised offline replay also read the camera conditions through the public widget before the setter. Using both the reduced fixture and the private 576-byte response from the trace produced the same result, rc=-110, requests=0, Green=0. Both start with the observed recovery flags injected. Neither exercises camera initialization. Run replay.py from the dedicated build directory with OBSERVED unset for the reduced case or pointing to the extracted binary conditions payload for the private case.

The first read after enable had zero pending fields at +32 and +36, activity 0x0c at +104, mode 9 at +184, timer 20/1 at +272 and +276 and flags 0xc5 at +504. A single idle observation cannot clear the barrier. Check the actual initialization path on direct PC USB before changing it or record the operator exception. The prior fixture remains a negative control for a generic recovery flag.

The head matched v143 and all 13 hashes. The v143 rollback ZIP matched its receipt. Build doctor passed 28 checks. Mounted FAT scan found zero unreferenced clusters. The open log had 46 clusters and 740051 bytes in the mounted view, versus 440608 bytes in the raw directory. Recheck after writer close before staging. No card changes, driver edits, version claim or flash during this preflight. Local records in out/v144-work.
