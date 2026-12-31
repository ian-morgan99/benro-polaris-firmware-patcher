# Benro Connect on iPad · crash review · 31 December 2026

**All six reports show the same crash in the app’s video-output thread.**
Two align with head sessions reporting v141, three with v144 and one
with v145. The fault predates v144 and recurred after the v145 install.
These six reports cannot establish a change in crash frequency.

**Workaround status · logic-tested.** The experimental K-1 II stream option
passed workstation replay. It is off by default. The subsequent
[v146 package and verification](../v146-ipad-preview/SUMMARY.md) are recorded
separately. The effect on Benro Connect is unknown.

## [Redacted findings published on #363](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/363#issuecomment-8259811221)

**User impact.** Benro Connect exited while displaying video. All six iPad
reports show an invalid memory read on the same video-output thread. The
separate iPhone report shows a similar failure on a different app build.
There is no evidence here that the Gallery change fixed this. Keep the
earlier garbled image, autofocus and crash observations separate until a
matched trace links them.

**Solution architecture.** Treat camera acquisition, delivery to the phone,
decoding and display as separate checks. The camera can deliver frames while
the receiving app still fails. Test one handset at a time with the same
camera settings on stock and patched firmware. Cover fresh launch, resume,
reconnect and repeated Live View starts and stops. Require clean full-frame
rendering and no exits on both mobile devices.

**Technical findings.** All six iPad reports have the same native call stack
on the same app build. They show a memory read failure during a video copy.
The earlier Bluetooth events do not coincide with the reported exits.
Archived head logs show nearby control disconnects and stream write failures.
The writer records local send progress without identifying the receiving
handset. A failed write can follow a client crash. The exact input to the
decoder and the cause of the invalid read remain unknown.

**Risks and next test.** Repeated exits and incorrectly treating a partial
write as the cause are the main risks. Resolve the app frames with matching
symbols for each build. Check decoded dimensions, row stride, plane lengths
and buffer lifetime during reconnects. Compare the same frames at the source,
receiver and display. Record the endpoint, frame boundaries, camera model
and overlay setting. A browser replay alone cannot qualify the native app.

## Local evidence

The [earlier head-side timeline](../v145-raw-preview/IPAD-1705.md) now has
matching iPad reports. The logs identify a K-1 Mark II in the corresponding
sessions. A control connection close fell within a second of each reported
crash on the recorded clocks. Those clocks have uncertainty and several
clients were present. The association remains circumstantial.

The private analysis and verifier are under
`out/issue-363-ipad-crashes-20261231/`. Run
`python3 -B out/issue-363-ipad-crashes-20261231/verify.py` on this workstation.
The dated log sets include two different sessions with the same number.
Use the exact directories recorded in the private report.

The six original files remain private and unchanged. The verifier checked
the six signatures and seven head-side time comparisons, including the
separate iPhone excerpt already on GitHub. No handset crash was reproduced
in this review. Use the report body's crash time following
[Apple's field definitions](https://developer.apple.com/documentation/xcode/interpreting-the-json-format-of-a-crash-report)
and [build-specific symbols](https://developer.apple.com/documentation/xcode/adding-identifiable-symbol-names-to-a-crash-report).

## Why try a different preview format?

The common fault is an invalid read in a copy on the `ff_vout` thread.
The reports do not identify the source buffer. The observed K-1 II JPEGs
all decode as 720 × 480 with 4:2:0 chroma. In one
[reference player](https://github.com/bilibili/ijkplayer/blob/master/ijkmedia/ijksdl/ffmpeg/ijksdl_vout_overlay_ffmpeg.c#L172-L184),
an I420 or YV12 overlay can reference a 4:2:0 decoder frame directly.
A 4:2:2 frame instead needs a [managed conversion buffer](https://github.com/bilibili/ijkplayer/blob/master/ijkmedia/ijksdl/ffmpeg/ijksdl_vout_overlay_ffmpeg.c#L210-L226).
This gives us a way to vary the display path without changing picture dimensions.
The Android app refers to IjkPlayer and an HTTP stream on port 8080.
The iPad's endpoint, player, overlay format and buffer ownership remain unconfirmed.
Changing JPEG encoding also changes quantization, markers and timing. A successful
test would identify a useful workaround without isolating the faulty instruction.

## Changed components relative to v145

Patcher base `1237742212d71ffbbc8136f811dd18ff27bebbf5`. The changes below
are workstation source. The v145 packet does not contain the experiment.

| Component | Existing behaviour | Change and limits |
|---|---|---|
| [pgphoto launcher](../../../container/ondisk/pgphoto.wrapper.in) | No per-receiver format setting | Read bounded data from the optional SD marker before preload. Never execute marker contents. Absent marker clears selection. |
| [Native stream writer](../../../container/stage2_loader.c) | Complete short writes for all peers | For the selected K-1 II stream only, defer the part header until conversion succeeds, check original length and session, rewrite length, preserve timestamp and boundaries. Use the existing send loop. |
| [Format conversion](../../../container/stage2_mjpeg.h) | Native camera JPEG | Use the existing ARM TurboJPEG library on demand. Decode planar YCbCr, duplicate each chroma row vertically, encode 4:2:2 and validate the header. Preserve the camera buffer. |
| [Build](../../../container/patch.sh) and [ARM compile check](../../../container/test_stage2_loader_compile.sh) | Copy loader and policy sources | Include the new header. No new packaged library. |

[CALL_REDIRECTS](../../../container/stage2_patch.py) already routes four calls
from `send_stream`. In the v145 on-disk binary the return PCs are
`0x105858` (response), `0x105ae0` (part header), `0x105b04` (JPEG) and
`0x105b6c` (boundary). The stock writer has released the frame lock before
these part writes and checks for negative returns. The existing model check
uses [camera abilities](../../../container/stage2_policy.c) and the active
camera pointer. No changes to libgphoto2, exposure, camera acquisition,
snapshot handler, Gallery, motor control or radio policy are part of this fix.

The selector is for a future lab build only. It reads one exact receiver IPv4
address (`192.168.0.2` through `192.168.0.254`) from
`polaris-k1ii-422.txt` at the SD root when pgphoto starts. The address selects
all matching native stream connections, regardless of application. DHCP
can reassign it. Verify the live peer and look for `K-1 II 422 preview fd=`
before counting a trial. Loopback, unselected peers and other camera models
keep the original stream. No marker was placed on any card.

The selected path accepts the measured two-table JPEG prefix, 720 × 480
YCbCr 4:2:0 and at most 512 KiB per JPEG. It serializes conversion without
waiting, uses 691,200 bytes for planes and bounds encoder capacity at 2 MiB.
It shrinks the output before sending. A busy encoder, changed session,
unsupported JPEG, unavailable codec or failed conversion aborts that stream
before its next part header. A socket failure can still interrupt a write.
Test reconnects, RAM use, throughput, power and control latency on the head.

## Physical K-1 II on USB and offline replay

On 31 December the PC harness at `067f257d17ac8ff3db2aee1f9d05d6a511778bed`
passed `test_autodetect_single_row[k1ii]` for Pentax USB `25fb:0183`.
Used its driver environment and port selection with
[pentax-safe-preview](https://github.com/ian-morgan99/libgphoto2/blob/bb692aaf1c8be280c4ed03e41a76f3c3f6664c22/examples/pentax-safe-preview.c).
The host checkout `37f472aaaeca4325be3fe54f4c012e0b0a050876` differs from
the v145 driver pin `bb692aaf1c8be280c4ed03e41a76f3c3f6664c22` only in two
documentation files. Loader tracing verified the locally built core, port,
ptp2 and usb1 paths. All ten previews returned `0x2001` and the helper
reported `completed_frames=10 cleanup=ok`. The camera was idle in Bulb
before and after, with its battery reading 100%. No still capture or
configuration setters were requested.

[ARM replay](replay.py) builds a test executable in the local patcher image
and runs the actual writer logic under QEMU with v145's ARM JPEG codec.
The test simulates the four call sites, peer address and 137-byte short writes.
It checks multipart lengths, timestamps, boundaries and complete Pillow decodes.
GStreamer libav independently demultiplexes and decodes the streams, requiring
I420 on bypass and Y42B after conversion, then converts to I420 for display.
The stock camera process, Wi-Fi and iOS renderer are outside this test.

| Input | Unique frames | Original JPEG bytes | 4:2:2 JPEG bytes | Mean luma RMS error | Worst bottom 20 rows RMS |
|---|---:|---:|---:|---:|---:|
| Fresh K-1 II USB | 10 | 275,303 | 280,121 | 0.389 | 0.867 |
| K-1 II archive in v144-work | 12 | 353,062 | 357,703 | 1.708 | 3.662 |
| K-1 II v141 archive in v142-work | 6 | 178,147 | 180,360 | 1.561 | 3.062 |

Luma errors are computed on decoded 8-bit samples. Fixed quality 90 grew
the direct stream about 2.5 times. Estimating quality from each frame's
first luma quantizer limited the aggregate increase to 1.75% on fresh
frames, with an 8.0% largest individual increase. Repeating the fresh set
30 times through one ARM worker yielded 300 complete JPEGs identical to the
first converted set. The disabled path reproduced all 28 originals and five
archived 1080 × 720 K-3 III frames byte for byte.

- All ten harness preview tests passed. Its length-prefixed loopback listener
  also returned the ten converted JPEGs intact. HTTP is tested separately.
- WebKitGTK 2.52.6 showed all ten fresh frames in order on both paths.
  Every sampled canvas matched a full-frame still decode of the corresponding
  stream, 124 original samples and 130 converted samples. Timing was synthetic
  at four frames per second with a repeated first part to release the last.
  Offscreen GTK and DRI warnings limit this to canvas pixels.
- The real codec rejected a missing EOI, truncated scan with EOI restored,
  and wrong dimensions before any part header. The [host test](../../../container/test_stage2_mjpeg.c)
  covers selector and model isolation, chroma row order, malformed headers,
  disconnect during encoding, generation changes, short sends and broken
  pipes. Address, undefined behaviour and leak sanitizer checks passed.

### Reproduce on the workstation

Private inputs and detailed results are under
`out/issue-363-ipad-crashes-20261231/preview/`. See `lineage.txt`,
`before.txt`, `direct.log`, `after.txt`, `repeat.txt`, `webkit.txt`
and `sanitizer.txt`. No pictures or Apple report identifiers belong in git.
Run from the patcher root with the local harness, Pillow, GStreamer with
libav and the patcher Docker image. Omit `--webkit` without a GTK display.

```sh
./container/test_stage2_mjpeg.sh
./container/test_stage2_loader_compile.sh
./container/test_pgphoto_wrapper_lock.sh
work=$(mktemp -d)
zip=out/astro-v145-raw-preview-20261230/FwPkt.zip
echo "2b72581d1b2680b0a1eadf126d449819875a550da3526f99f2df0b545b12d774  $zip" | sha256sum -c - || exit 1
unzip -p "$zip" FwPkt/camera/appfs.ubifs > "$work/appfs.ubifs"
ubireader_extract_files -o "$work/contents" "$work/appfs.ubifs"
app="$work/contents/958962934/ubifs"
sha256sum "$app/lib/stage2/pgphoto.stage2ondisk" "$app/lib/libturbojpeg.so.0"
PYTHONPATH=../BenroHardwareValidator/benro-polaris-test-harness/src \
  python3 -B docs/evidence/issue-363-ipad-crashes-20261231/replay.py \
  "$app/lib/libturbojpeg.so.0" --repeat --webkit
```

The on-disk pgphoto SHA-256 is
`59453d2f1551411f57169e3e7cdb3c4fed2a0d0a93f26786dd3230e379f6c936`.
The replay requires codec SHA-256
`da58f3bd4e6a17dff2a9585b604ae378e9bc00a160804f8b207634d1bc750b0d`.

## Hardware still outstanding

| Target | Decisive check |
|---|---|
| Head and K-1 II | After a registered build, package gate, verified recovery packet and supported installation, check loaded component hashes, preview rate, memory, controls, stills and reconnects. |
| Benro Connect on iPad | Confirm the native endpoint, record a numbered full-frame target and test off, on, off on the same build, one handset at a time. Cold start between settings. Include resume, repeated opens, orientation and individual overlays. Record time to any corruption or crash and retain matching diagnostics privately. |
| iPhone | Repeat separately on its own app build. Require clean lower rows and no exits. |
| K-3 III, Canon R5 Mark II, Android and Astro WebUI | Physical regression checks remain open. Compare default preview, controls, capture and reconnect with the baseline. |

If the selected stream is confirmed and the crash recurs, keep conversion
disabled. A matching app binary and symbols would let Benro identify the
failed copy and inspect buffer ownership, lifetime, row pitch and plane sizes.
