# Pentax control and live view follow-up, 20 December 2026

Local main through 2bd38d7, logic-tested. The last verified head ran v135. Published v136 has no physical result on this head. These newer components have no FwPkt, installation or hardware qualification. Keep the [active storage fault](../polaris-sd-writeback-20261220/SUMMARY.md) separate. Do not stage on the affected volume.

## First differences from the v135 recording

Times below use normalized private log pair M5 and C5 under out/v136-work/log135. Line numbers count LF separators. Run from the patcher root.

    python3 scripts/bulb-timeline.py out/v136-work/log135/M5 out/v136-work/log135/C5 2018

| Evidence | What it establishes |
|---|---|
| C5 3904, 3962–3963 | Current 00:02 became 0.000000 in updateCaptureInfo. The separate 5 s Bulb request used 5000 ms at C5 4137 and 4149. No evidence the conversion caused this capture failure. |
| M5 2018–2021, C5 4153–4160 | App request at 12:34:16.918. Bulb interval ran from +100 to +5101 ms. Camera initiation returned PTP 0x2001. That line has no independent timestamp. |
| M5 2142, C5 4221–4231 | First stop at +24659 ms. IPC received it at +26296 ms after two local configuration replies. |
| M5 2168, C5 4236–4247 | Second stop at +34662 ms. IPC received it at +43345 ms after two autofocus waits refused with owner 101b0c and budget 2500. The IPC delays include all queue and processing time. |
| M5 2189, 2283–2285, C5 4299–4317 | Two app state-zero replies, PTP No Device and USB absence. Sixteen local config replies before USB loss. No matching 773 in the observed window. The cause of the earlier stall and the physical fate of the image remain unknown. |
| C5 5452–5456 | After restart, ISO admission expired behind preview at 500 polls. Stock getCameraConfig returned local configType 0 and code 265 with values. |

The timeline tool reads one same-boot pair. It stops looking for camera events on USB loss. It groups Mlog and Clog separately, leaves untimed offsets null, and bounds the app window at 90 seconds or the next start. Matching filenames alone cannot certify capture. It never retries a shutter.

## Source and regression boundaries

- 724df97 changes container/stage2_patch.py and container/stage2_loader.c. The checked call at 1e0cc uses the displaced config body at 2a624. Only the two paced models parse strict MM:SS or MM-SS there. Stock myAtol still handles ordinary fractions, other inputs and other bodies. The K-1 II preview collision budget for ISO now matches Tv at 1000 two-millisecond polls.
- fb09897 changes the loader. A refused ISO read can take the next available background slot, at most every other slot, within the camera generation. Existing local fallback replies remain possible. A recovery log means an admitted read returned successfully. Check actual camera values independently.
- The same change starts automatic preview at a 2 s target after prompt startup. Two successes under 125 ms per step reduce the target to 1000, 500 and 250 ms. Slow fetches, failed fetches, long idle gaps, control pressure and slow or failed writes reset the ramp. Slow or failed K-1 II startup retains the 8 s retry. Explicit interval overrides and terminal error handling remain in place. A slow peer can reduce the shared rate. No new queue or socket timeout was added.
- Stock send_stream already copies into the worker buffer at 1059fc and unlocks at 105a24 before compression and transmission. The four audited writes retain the v136 short-send loop. The first and every thirtieth complete multipart write report per-worker counters. A frame counts after its boundary. Socket completion cannot establish successful iPad decoding. A header-only connection can still occur.
- 7875043 adds scripts/bulb-timeline.py and registers tests/test_bulb_timeline.py. 2bd38d7 keeps the stock 500-poll budget at updateCameraAutoFocus (102fec) while the K-1 II Bulb routine owns the camera (101b08). The normal 2500-poll floor remains for other control contention. A busy camera may reject AF sooner during Bulb. No change to initiation, cancellation, download or deletion.
- No camera library, kernel, wrapper, installer, OpenPolaris or Benro Connect changes. Tests in container/test_stage2_native_admission.c, container/test_stage2_preview_gate.c and tests/test_stage2_stream_calls.py cover isolation, timing, stale sessions, ordinary reads, invalid strings, partial sends and invalid firmware offsets.

## Workstation evidence

The default library checkout was ahead of its remote. The existing self-contained v136 library pin 825d999b67aeb27c33284421a630a9eaacfbf046 in out/.libgphoto2-v131 passed all 28 build-doctor checks. Rebuilt only pgphoto.stage2ondisk and libpolaris_stage2.so with the workstation ARM toolchain against the v136 inputs. [Replay transcript and component SHA-256 values](preview-arm.txt). The local out/v137-work name denotes a work directory only.

    python3 docs/evidence/pentax-controls-20261220/preview-arm.py out/v137-work/s2

The [ARM replay](preview-arm.py) checks component hashes and runs the loader under Unicorn with a virtual clock, camera and socket. Both Pentax models rejected polls one millisecond early at each step. A 250 ms send forced the slower interval. Canon bypassed pacing. Only the K-1 II Bulb case retained stock AF timing. The AF replay stops before lens dispatch.

Private out/v137-work/final-arm.log covers 1472 and 1660 ms ISO and Tv overlaps, a 2400 ms owner capped at 2000 ms, 1/3200 at M index 50, locked 20 s Bulb, stale writes in both directions and 2, 20, 65 and 600 s duration parsing. With sends capped at 4096 bytes, all nine complete v134 JPEGs matched and decoded. The fourth input contained only headers. This reproduces a transport failure mechanism without proving that the iPad experienced it.

## Next physical checks, all pending for this source

1. Start with verified healthy storage, a verified restore packet, registered build, package gate, supported install, reboot and full identity check. Preserve v136 as the unchanged comparison. Verify the actual runtime interval override before interpreting cadence.
2. K-1 II and K-3 III separately, Benro Connect on iPad alone first, overlays off. Compare 5–10 s opens, then phone alone and both join orders. Record first JPEG, gaps, complete frames, short and slow counts, disconnect time, Clog, Mlog, kernel radio counters, app and OS versions and Apple crash report. Separate the Astro client result.
3. Read and restore ISO, Tv, aperture, WB and EV during preview. Verify body readback and check for refused or recovered reads. Check M 1/3200 with live view off and on. Change M to B and back, verify fresh lists and stale-index rejection. Record mechanical and electronic settings separately where available.
4. Confirm short Manual exposure on the body before a bounded canary. Check state 4, each 773 and actual file contents. Stop on the first failure. No focus drive. Test timed Bulb separately only with verified timer and safe storage. Compare request, stop and IPC times. Preserve the Canon R5 Mark II physical regression requirement.

## Component comparison and test accounting

Compared against extracted v136 in out/v136-work/appfs/958962934/ubifs/lib/stage2. The sorted undefined dynamic symbols and NEEDED libraries of libpolaris_stage2.so are identical. Exactly 15 pgphoto bytes differ across five ARM words. Addresses 1e0cc and 2a624–2a62c implement duration dispatch. Word 2a620 moves the existing compare_shutter slot to 30000124. Keep the loader and pgphoto together. These checks do not verify the ABI of any future packaged build.

The first offline run started before the timeline suite was registered. Its drift guard correctly failed. Use the subsequent full run for the final result. The optional library checks require an explicit source argument. They were run separately against the clean pin above. Capture contract, AF, config names and StoreFull checks passed. A host Meson build with pentax_research_capture enabled contained one boundary=camlib-enter marker in ptp2.so. All 34 host tests passed. Private files are library-contracts.log, library-build.log and library-tests.log. These are host checks only.

[Final offline gate](offline-gate.txt) exited 0 with 23 passed, 0 failed, 6 skipped. Five skips were the separately exercised library checks. The sixth needs a candidate directory for full Stage 2 emulation. The focused ARM component replay covers only the stated paths. The deterministic suite passed 39 with two prerequisite skips (package and source-input fixtures). Python passed 1375 with 13 skips and 19 passing subtests. No release, installation or physical gate ran.
