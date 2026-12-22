# K-1 II Bulb wheel and shutter menu, 22 December 2026

Operator reports a pause matching the selected wheel duration before exposure, and a single 00-20 entry in B. No new shutter was fired. The exact operator shot has no timestamped trace here.

## The wheel already carries the duration

[Prior timing evidence](pentax-controls-20261220/SUMMARY.md) is from v135, M5:2018–2021 and C5:4153–4160. A 5 s request became b:5000 immediately. The interval from 12:34:17.018 to 12:34:22.019 preceded initiate-enter. Initiate returned 0x2001. That does not establish sensor timing, actual duration or successful image delivery.

The decompiled gpManager.decompiled.c capture_image_with_Bulb takes time at entry (4801), starts a toggle through cb_arg_run, waits on elapsed time, then issues the end toggle. Driver 825d999b6 camlibs/ptp2/library.c:7214–7240 records the start without firing when the camera timer is enabled. Lines 7915–7958 derive seconds from the elapsed interval at stop, set 0xd00f and initiate a timed capture. The v137 ptp2.so also contains the error path that continues at the current setting after a failed write. No proof that a rejected write occurred on this operator shot.

## Why only one shutter entry

[PC conditions and v137 ARM replay](k1ii-availability-20261222.md) show B, timer 20/1 and Tv-changeable=no. container/stage2_loader.c project_shutter emits only 00-20 read-only. The underlying 56-entry descriptor includes 1/800 and 00:00. It cannot supply a trustworthy B menu. Code 264 carries a separate duration.

## Acceptance for the fix

1. Preserve the wheel milliseconds from pgphoto before the wait. Scope them to a single request, session and body. Never treat the old body timer or time between callbacks as the requested value.
2. For camera-timed Bulb, apply and verify an authorised duration before initiating once. If unsupported, rejected or unverifiable, return an explicit error without firing at the previous setting. Bypass the simulated hold only on that path. Keep real held Bulb and manual cancellation separate. Never fire on cancellation.
3. Preserve the one-entry locked selector until a writable timer list is demonstrated. Test changing 5 to 10 seconds while the previous timer is 20. Correlate 264 with the first initiate, verify one output per request via 773 and EXIF, then check restoration and the next session. A matching EXIF alone misses the extra wait.

## IT2 2.6.2.5 selector investigation

In RemoteAssistant/MtpDevice.cs:5115–5139, the conditions word at 504 has separate bits 0x40 (camera timer) and 0x02 (Tv changeable). MainWindow.cs:3679–3723 displays CamBulbTimerValue and disables the app timer when the camera timer is active. The selector is gated at 3987. MtpDevice.cs:2460–2529 reads 0xd00f, skips zero numerators and formats timer choices only when both bits are set. TvCurrentIndex at 1566 writes the selected 64-bit value. There is no K-1 II duration ladder in that code.

With the body timer off and app timing enabled, MainWindow.cs:4964–4991 starts timing after CamRelease returns 2. Lines 6890–6944 count down and call CamRelease again. MtpDevice.cs:3659 onward handles start and termination. This is the relevant precedent for the Benro wheel. Do not map synthetic durations to descriptor indexes. Physical K-1 II 2.51 testing with the internal timer disabled remains outstanding.

Historical evidence in libgphoto2/docs/pentax/evidence/2026-08-22/K3III-session-log.md:2572–2599 records K-1 II attempts at 25 s and 20 s acknowledged while remaining at 30 s. The note names firmware 1.02, so it cannot establish behaviour on the current 2.51 body. Ricoh lists the internal timer as 10 s to 20 min at https://www.ricoh-imaging.co.jp/english/products/k-1-2/spec/. App timing is a separate range.
