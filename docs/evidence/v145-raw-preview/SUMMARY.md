# v145 RAW plate solving and iPad qualification

## RAW and JPEG

The Gallery HTTP server validates the RAW container and extension, retains the uploaded file, and streams its embedded JPEG to the browser. The extractor seeks to the same preview for thumbnails and star extraction. Sensor mosaics and small thumbnails are excluded. The minimum rendered size is 640 by 400 in either orientation. The compressed JPEG limit is 32 MiB. Upload limits are 128 MiB for RAW and 32 MiB for JPEG. Unknown containers, missing previews and unsupported encodings produce an error. JPEG EXIF writeback is disabled for RAW originals. Both solver choices consume stars in the rendered image's pixel coordinates.

| Source tested | Rendered preview |
| --- | --- |
| Pentax K-1 II DNG | 7360 × 4912 |
| Pentax K-3 III DNG | 6192 × 4128 |
| Pentax K10D PEF | 3872 × 2592 |
| Nikon D90 NEF | 4288 × 2848 |
| Sony A700 ARW | 1616 × 1080 |
| Canon EOS 400D CR2 | 3888 × 2592 |

The two DNG models are saved camera captures from this project. The other examples come from the [TagLib RAW test collection](https://github.com/f-spot/raw-samples/tree/54425e2cd53ec17d5fd88ee3277d03f54bf1fe84). Files and private images stay outside git. No CR3, RAF, ORF or RW2 decoding has been qualified. An embedded preview can be resized, cropped or rotated relative to the raw sensor. Reported WCS describes the preview. This build does not write WCS into a RAW sensor array.

The ARM HTTP server and extractor were cross-compiled on the workstation. Under QEMU the Gallery uploaded all four non-DNG camera examples and a 42,264,651-byte K-1 II DNG. Full-image and thumbnail endpoints returned JPEGs. Through the same Gallery job endpoint, the synthetic indexed sky and a DNG containing that sky each yielded 19 matches, RA 84.499322°, Dec −2.701854°, roll −162.9758° and scale 7.250751 arcsec/pixel using the v144 ARM reference solver. Native testing also returned identical star positions and independent-solver coordinates. An ordinary photograph exercising the decoder is not a known-position sky test. Regressions run in `tests/test_dng_platesolve.py` and `tests/test_upload_name_acceptance.py`.

## Live view

Installed baseline 6.0.0.54.144 matched 13 mandatory hashes on 29 December. The K-1 II was ready in B. One seven-second read of its already-enabled :8080 stream delivered six complete 720 × 480 JPEGs with 4:2:0 sampling. The first completed at 1.770 s. Linux WebKit replay showed five distinct frames with 166 pixel comparisons and zero mismatches. Closing the stream inside its last JPEG at 27,512 bytes produced 112 comparisons and zero mismatches. No camera settings, focus or shutter were used for this test.

The retained Clog for this boot, Clog_000007 lines 1259, 1289 and 1303, distinguishes a peer closing after 27,512 of 29,449 bytes, a completed 29,553-byte frame, and a peer closing on the following header. errno 32 is a broken pipe. Neither the receiver type nor a corrupted displayed frame can be identified from these entries. The next conclusive observation needs Benro Connect on the iPad. Keep #363 open. Retain v144 preview timing and camera code.

Start with the iPad alone, a numbered chart and the original overlays. Record the screen, note app build and orientation, then toggle peaking, histogram and grid separately in the same session. Capture the actual iPad connection from before live view starts. Inspect which endpoint it used. For a plaintext HTTP multipart response run `python3 scripts/liveview-wire-audit.py --tcp-stream N receiver.pcapng`. That path uses tshark TCP reassembly and reports hashes and decoded geometry. Compare the visible counter with the actual receiver frame. Other transport types require their own decoder. Apple documents [USB Remote Virtual Interface packet recording](https://developer.apple.com/documentation/network/recording-a-packet-trace). Keep captures private.

## Installation and hardware gates

The v144 restore packet SHA-256 matches its install receipt. Live FAT inspection found zero orphaned clusters, with the camera-roll directory size at 407,088 bytes and 32 allocated 16 KiB clusters. The head logged repeated kernel cluster-count errors. Resolve active faults and verify backups before staging firmware. The source and ARM results above do not establish hardware qualification, successful iPad rendering or an installed v145. Track the actual release and installation receipts separately.

## Workstation qualification of the packaged v145 binaries

The actual ARM Gallery, extractor, align script and solvers from the v145 SD kit ran under QEMU on the workstation. The Gallery uploaded saved K-1 II (42,264,651 bytes) and K-3 III (29,387,945 bytes) DNGs and returned their full embedded JPEGs and thumbnails. PEF, NEF, ARW and CR2 samples also passed. Neither camera sample depicts a known-position sky.

| ARM Gallery test with the same sky as DNG and JPEG | Result for both inputs |
| --- | --- |
| Reference solver, shipped indexes, independently rendered Gaia region | 24 matches, RA 84.502215°, Dec −2.698628°, 7.249846 arcsec/pixel. Same roll, parity and full preview bytes. |
| Reference solver, 19-star paired benchmark indexes | 19 matches, RA 84.499322°, Dec −2.701854°, 7.250751 arcsec/pixel. |
| Native solver, paired benchmark catalogue | 16 matches, RA 84.500000°, Dec −2.700000°, 7.251497 arcsec/pixel. |
| Native solver, shipped 648-tile catalogue, Gaia tile 000-008 | Both formats reached the 45 s search deadline after five attempts under emulation. Full-catalogue native performance on the head remains open. |

The ARM search also reported an empty catalogue on the host bind mount. The directory opened and its first getdents64 returned 25,968 bytes. Copying the same 648 tile files into tmpfs and comparing each file byte-for-byte let the same binary enumerate the catalogue and start searching. Filesystem-sensitive enumeration in this test setup and the search timeout were separate observations. No physical device was involved.

[Gallery transcripts](gallery-results.txt) · [Repeatable Gallery parity test](replay-gallery.py) · [Gaia chart provenance](../dual-solver-gaia-20261028/SUMMARY.md)

To repeat the shipped reference-catalogue test, use the release build image with an isolated network, an executable tmpfs and these read-only inputs from the patcher checkout.

```sh
build=out/astro-v145-raw-preview-20261230
docker run --rm --network none --read-only --tmpfs /tmp:rw,exec,size=256m \
  -v "$PWD/$build/astro-bundle/COPY-TO-SD-CARD-ROOT:/sd:ro" \
  -v /usr/arm-linux-gnueabi:/arm:ro \
  -v "$PWD/tests/dng_fixture.py:/test/dng_fixture.py:ro" \
  -v "$PWD/docs/evidence/v145-raw-preview/replay-gallery.py:/test/replay-gallery.py:ro" \
  -v "$PWD/out/gaia-region-84p5--2p7/scene.jpg:/data/scene.jpg:ro" \
  --entrypoint python3 polaris-patcher /test/replay-gallery.py reference 84.5 -2.7
```

For the native full-catalogue observation, mount `out/native-gaia-corpus-20261028/000-008/scene.jpg` as the sky and pass `native 5 -5`. The positive native benchmark uses `out/dual-solver-test-tuned2/scene.jpg`, `native 84.5 -2.7 --paired-catalogue`, and the 19-star fixture at `/fixture`. Generate its catalogue from the matching `paired.csv` with `tools/build_catalogue_tiles.py --max-mag 99` and `tools/build_catalogue_triangle_index.py`. Mount the resulting tile directory, manifest and triangle index with the same relative names as in the kit and mount the benchmark index directory as `/fixture/astrometry`.

The v145 firmware install manifest has 12 entries. Ten payload hashes match v144 byte-for-byte, including every listed camera binary. Only the display version and source provenance changed. RAW support is in the matching Astro kit. K-1 II locked Bulb behaviour and Benro Connect rendering remain pending physical qualification. The operator requested workstation build and publication only.

## Release checks

Build `astro-v145-raw-preview-20261230`, firmware `6.0.0.54.145`, patcher `d982d6eca728b22e62771c05bd2bd294c7c4f7c9`, libgphoto2 `bb692aaf1c8be280c4ed03e41a76f3c3f6664c22`. Firmware ZIP SHA-256 `2b72581d1b2680b0a1eadf126d449819875a550da3526f99f2df0b545b12d774`.

The build doctor passed 28 checks. The [packaged gate](gate.txt) passed all 38 checks, including the ARM Stage-2 emulation, 40 deterministic checks and 1,485 Python tests. The Astro suite passed 81 tests with three skips for historical solver branches. The 78 focused regressions passed. The archive audit passed 21 checks, and all six firmwareInfo entries matched the extracted packet. No hardware installation or canary was run for v145.

The [private v145 release](https://github.com/ian-morgan99/PrivateResearch/tree/c106a8e7ea4577224a8d7831596b2814d399adda/firmware-packets/6.0.0.54.145--astro-v145-raw-preview-20261230) passed remote readback. All six downloads matched the install guide and original bytes. The archive audit passed 21 checks with zero unknowns. The separate source-only gate passed 29 checks and skipped the packet-dependent ARM check. That check passed against the built packet.

On 30 December the operator reported two or more rapid iPad failures around 17:05. We verified all 13 installed v144 hashes and captured the matching logs. [iPad timeline, Bluetooth removal and kernel correlation](IPAD-1705.md).
