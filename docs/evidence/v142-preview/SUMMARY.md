# v142 qualification record · 28 December 2026

Tracks #387, #363, #147 and #423. Full Astro 6.0.0.54.142, based on v141 (installed, capture pending), patcher starting point 8665641bfdd2f0b654984aa4b3bd246f116b1194. Stock SHA-256 f980fe5245a1f85b58d0c2db523402d1af72ddfff782acba99a4eadfdca54d2f.
Driver 34e1bb90f953e1fcc7ee07192103efa8c12c165d → c87396031f77285e9b940038fcf2069e71b8a0cf, same 2.5.34 core and port ABI 12 (0.12.2). Retain ptp2 and pentax camlibs, usb1 and usbscsi. Generic Other path adds a supported colour K-3 III session guard for four empty enums. Fix bracket descriptor lifetime. [Physical PC evidence](https://github.com/ian-morgan99/libgphoto2/blob/c87396031f77285e9b940038fcf2069e71b8a0cf/docs/pentax/evidence/2026-12-27/k3iii-usb/SUMMARY.md).

Hardware pending for the packaged stack, including K-3 III 2.20, K-1 II 2.51, K-01 and K-5 MSC, Canon R5 Mark II and all other previously supported cameras. No hardware support change claimed.

## Built and tested

- Clean patcher a16dc4013087fddd843db58c9a1a57802a562cec. Firmware SHA-256 ea9a34d02f838dbc8ee6d0a0908d685d17371b8681bd282bf69f491c64a4f8fc. Prior lab restore [v141](https://github.com/ian-morgan99/PrivateResearch/tree/999f9b9675c80620ab52f46d24dd15fb367adca4/firmware-packets/6.0.0.54.141--astro-v141-k1ii-timing-20261227). Verify the actual installed packet against its receipt before any flash.
- Changed shipped camera components are libpolaris_stage2.so and ptp2.so. The Astro companion also updates polaris-httpd. The stock stream headers, camera JPEG payloads, radio driver, FAT driver, core and port ABI are unchanged. Retained v141 duration and locked timer policy. No firmware downgrade or installation occurred.
- [v141 timing evidence](../k1ii-v141/preview.json) shows a 2.012 s second-to-third gap. The original startup sample reset the streak. In stage2_shim_gp_camera_capture_preview the first successful K-1 II fetch under 2 s can now count once, even if it includes 1632 ms startup. A subsequent fetch below 125 ms allows a 1 s interval. A failed or slow steady fetch or transport pressure still drops acceleration. Explicit overrides remain effective.
- The new preview regression rejected the previous behaviour at the one-second mark. All 514 host checks and the same ARM build under qemu-arm-static passed. The packaged ARM loader replay matched the manifest and resolved 265/265 relocations. No claim about actual device frame times. The HTTP change admits ready sockets before silent preconnections. Five host checks passed. A client sending partial data can still consume a request deadline.
- Build doctor 28 checks, focused Astro 81 passes and 3 obsolete solver branch skips, shared gate 38 passes with zero skips including 1472 Python tests, 40 deterministic container tests and 36 driver checks. Archive review passed 21/21 locally. [Selected gate output](gate.txt). Raw private work including WebKit replay and the iPad test page remains under out/v142-work.
## iPad MJPEG investigation

The [same-camera report](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/363) distinguishes lower-image corruption from a freeze and from a process exit. Apple [lists Benro Connect for iPhone](https://apps.apple.com/gb/app/benro-connect/id1599659331). This makes layout and scaling worth testing. The Android decompilation has PolarisIjkVideoPlayView.java:1191 calling ImgProcessor.updateMjpegImg. It cannot identify the iOS player. No iPad crash report or matching recording was available.

### Decoder and stream replay

Private inputs are the v141 K-1 II open-1.bin and the five final K-3 III USB frames from 27 December. The six 720×480 multipart JPEG lengths agreed with Content-Length. The K-3 III frames were 1080×720. All eleven contained quantization, Huffman and restart tables. Restart markers cycled in order, 337 per K-1 II image and 764 per K-3 III image. The coefficient reader raised no libjpeg warnings. Repacking with and without restart markers gave identical decoded RGB pixels to each original on this workstation. No images or location metadata are in the release.

Replayed the recorded HTTP response on loopback to an offscreen WebKitGTK 2.52.6 image element on Linux. For each sample at 60 ms, compared all 720×480 canvas pixels against the six independent still decodes in that same engine. Kept the socket open through sampling. GTK reported offscreen window origin warnings. This measures the decoded canvas and omits screen compositing. First appearance times in seconds include browser startup.

| Replay | First five appearances | Sixth | Different pixels in any sampled frame |
|---|---|---|---|
| Original recorded application reads and timing | 2.202, 4.245, 5.270, 6.293, 6.805 | pending | no |
| One write per complete part | 2.225, 4.207, 5.231, 6.255, 6.767 | pending | no |
| Next Content-Type line immediately | 2.257, 4.237, 5.261, 6.285, 6.797 | pending | no |
| Complete next headers early, using known recorded lengths | 1.875, 2.258, 4.306, 5.330, 6.354 | pending | no |
| Complete next headers early without lengths, including after frame six | 1.778, 2.225, 4.208, 5.232, 6.256 | 6.768 | no |

The original JPEG bytes completed at 1.739, 2.150, 4.161, 5.193, 6.195 and 6.724 seconds. The timing points to waiting for a complete next header in this client. The final variant changed two things at once. It does not isolate removal of Content-Length as the cause. The live source cannot know a future frame length. Do not remove lengths from the shared stream based on a desktop-only replay. It could break other clients. No production framing changes in v142.

### Next physical comparison

Record the iPad model, OS and app build. First open the private iPad-check.html locally to compare the same JPEG in three encodings. The K-3 III sample is dark. Next, with other clients closed, compare Safari displaying the stream as an embedded image and Benro Connect separately on the same head. Check rotated and unrotated layouts, with overlay off and on. Test the iPhone alone last. Correlate a recording with the stream and Clog/Mlog by time. A bad still points to decoding. Clean stills and broken streaming narrow the question to framing, player or rendering. If the app exits, retain the corresponding crash or [Jetsam report](https://developer.apple.com/documentation/xcode/identifying-high-memory-use-with-jetsam-event-reports) for Benro. Never infer a memory kill from a closed socket.

[WebKit SubresourceLoader.cpp](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/loader/SubresourceLoader.cpp#L479-L494) processes buffered multipart image data at a response transition. This is consistent with the desktop observation. The installed Linux version, iPadOS build and Benro Connect player may differ. A practical follow-up is a separate test endpoint with intact Content-Length on the existing production path, timing first render and checking every sampled pixel on a physical iPad before changing shared framing.

## Published and downloaded

[PrivateResearch release and guides](https://github.com/ian-morgan99/PrivateResearch/tree/88f807988a0ba8e720ff41b96c8f6765f9f994a1/firmware-packets/6.0.0.54.142--astro-v142-preview-20261228). Remote main confirmed at that commit. All 17 files matched the publication directory. All six guide digests matched. Extracted firmware matched the build tree, all six firmwareInfo members passed and remote archive verification returned 21 passes with zero unknowns. See out/v142-work/readback, downloads.txt and audit.txt. Release state REMOTE_VERIFIED. No install, reboot or hardware canary.
