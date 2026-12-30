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
