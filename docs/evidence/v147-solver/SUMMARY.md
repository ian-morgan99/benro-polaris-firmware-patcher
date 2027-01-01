# Astro v147 deployment and solver checks

Candidate `astro-v147-sky-20270101` from patcher dc9feb7ee0b97997af9e0453c3b0bc3e2014832c
and libgphoto2 bb692aaf1c8be280c4ed03e41a76f3c3f6664c22. Stock SHA-256
`f980fe5245a1f85b58d0c2db523402d1af72ddfff782acba99a4eadfdca54d2f`.
Full firmware with matching Astro and Wi-Fi kit. Retains the v146 opt-in
K-1 II preview experiment. The head had no receiver marker before deployment.

## Baseline and recovery

The connected head reported v145 via SSH and 780. The installed identity and
all 13 mandatory checks matched. The v145 installation receipt and the local
restore packet `out/astro-v145-raw-preview-20261230/FwPkt.zip` agree.

- SHA-256 `2b72581d1b2680b0a1eadf126d449819875a550da3526f99f2df0b545b12d774`
- ZIP MD5 `bee0ebd90a5ddde270a8a61adac7a21e`
- appfs MD5 `bc410139e1f012bd1ba19eec6ccb9ec5`

The two files under the old staging directory matched the earlier interrupted
v146 transfer in name and location. The supported installer starts staging
from scratch. All ten installed 4110–4119 indexes matched v147 by SHA-256.
The head reported capacity 100 on 778. K-1 II reported ready in Bulb
(raw 9). The previous captures had JPEG and DNG pairs.

## Why the selected file matters

On v145 the on-card solve log for SP_0030 recorded 27 stars from the
1920×1280 JPEG, which solved at 200 mm in 1.11 seconds. Its DNG preview
downsampled by four gave 23 stars. An unhinted DNG search hit the 45 and
90 second limits. The mount-hinted DNG attempts took 21.06 and 123.84
seconds without a match. Both files had timestamp 1798769514. The same
tie occurred for SP_0034 with the head listing the DNG first.

In addition to [shared solver selection](../issue-353-solver-parity-20270101/SUMMARY.md),
`newest_frame` in solve-now.sh now checks the equal-time, nonempty JPEG
sibling of a DNG. Explicit selections and DNG-only inputs remain available.
The regression covers older, tied, empty and newer JPEGs.

## Build history

The workstation task ended during the first gate. The second build was
superseded before its gate when the paired-file evidence emerged. Both
incomplete builds are retained locally under out/v147-work/incomplete.
Neither is an installation candidate. Only the sky build contains the
timestamp fix. The build checkout excluded unrelated rate-control changes.

## Package and publication

The candidate gate passed 37 checks including 1,474 Python tests. The clean
checkout skipped ARM emulation because the harness was outside that tree.
The separate check-arm-emulation.py run against the same package and
the hardware validator resolved all 265 relocations and executed 100,000
instructions. Focused Astro tests passed 78 with six skips. All 12 manifest
entries matched the extracted appfs. All eight tracked components matched
v146. The launch wrapper, codec and optional receiver selector were checked.

[Private archive](https://github.com/ian-morgan99/PrivateResearch/tree/02e7450ada99bbbc662f9a731e5a40b37fd303b2/firmware-packets/6.0.0.54.147--astro-v147-sky-20270101)
readback matched the publication checkout. All six download digests, 21
structural checks and six firmwareInfo entries passed.

- ZIP SHA-256 `af4c6c993a02bfd68833dde76f24449500cbf32604124acab6c91ebe9d10cacd`
- ZIP MD5 `637daae266c57e4504be67ae7d4fe810`
- appfs MD5 `5fd713fc388dbc196434852d08633ced`

## Installed on 1 January 2027

The supported release-fwpkt.sh deployment staged 89,947,824 bytes and
verified all six on-card MD5s. The first clean reboot reset uptime from
57,841 to 128 seconds. Firmware verification completed at 10:50:26 UTC.
The matched installer verified 715 staged files, 40 active entries, the
boot hook and port 8090 following another clean reboot. Kit verification
completed at 10:51:30. Both identities read astro-v147-sky-20270101.
The SD staging tree was gone. Force Awake was still active while unaligned.

All 13 installed checks passed. The loaded camera process mapped the
Stage-2 core and the verified 2.5.27.1 shadow ptp2.so. Both core paths
had MD5 7fe0c8eea5da4008c6c5f9a298921378. The live HTTP server and
solve-now.sh matched the kit SHA-256 values below.

- polaris-httpd `5600a0f553c8f6d486b7f6c97472c6b087edcd033b6b88661cb55693909fc510`
- solve-now.sh `911e2b1ecc151c5721e8a9ee0a11b858ec97a6ea3efbb33fb7ca0e486efba508`

## Solver results

WebKitGTK exercised the installed pages over Wi-Fi. A first test assertion
assumed a solution object even when extraction failed. The corrected test
accepts a null solution with a confirmed zero-star log. A Wi-Fi loss during
a repeat recovered without a reboot. The final run completed.

- Gallery solved the K-1 II SP_0030.jpg via Astrometry.net in 1.10 seconds
  of solver time on the last run. Browser elapsed time was 3.5 seconds.
  Earlier solver times were 1.50 and 1.12 seconds.
- Gallery's built-in catalogue reached its search timeout after five
  attempts on that field. With an explicit RA 153.189716°, Dec 3.406128°,
  radius 1°, 200 mm and 36 mm sensor, all 40 hinted attempts were exhausted.
  This remains an experimental search limitation under #364.
- The newest camera pair was SP_0034. Gallery, Astro and Legacy all tested
  the JPEG. The log showed zero detected stars and no solution in each case.
  Both live pages retained the native selection, displayed the terminal
  status and disabled Apply. Switching Legacy to Astrometry.net also selected
  the JPEG. No alignment, guiding or motion was commanded.
- For positive parity without replacing or retiming camera files, a network
  isolated ARM replay used the shipped v147 HTTP server, scripts and solvers.
  The input SP_0030.jpg SHA-256 matched the card. Both Gallery and live latest
  returned RA 153.189716°, Dec 3.406128°, roll −8.7987°, 19.145785 arcsec
  per pixel and 23 matches with the shipped reference indexes. The same two
  paths using the small native regression catalogue returned 16 matches.
  QEMU printed unsupported syscall warnings. Both result comparisons passed.
  This does not qualify the full native catalogue or a positive live latest
  solve on the physical head. A new star field is needed for that check.

## K-1 II live gate failed

The post-install gate passed 33 checks and failed one. It verified the
installed build, code 780 and ready camera before the single five-second
Bulb request. Earlier captures had produced two files each. SP_0037.dng
downloaded from the head reads 0.760 s, ISO 6400, Pentax K-1 Mark II.
This is a different exposure and does not count toward the canary.

At 11:01:43.887 UTC client 32 requested five seconds. The head dispatched
5000 ms and assigned SP_0038.jpg. At 11:01:45.543 local client 33 requested
an ordinary frame. SP_MakeNormalPhoto reported busy and emitted -1005.
The canary saw that response and stopped. At 11:03:45.930 Clog recorded
capture_image_with_Bulb timeout. The camera service then sent state -1
specifically for SP_0038. No SP_0038 files appeared by 11:04:42.
The overlap is proven. Its role in the timeout is unknown.

No retry, USB reset, process restart or further shutter command from this
test. Preserve the session for diagnosis. The reported gimbal capacity on
778 was 17% at 11:04:38. No camera battery measurement was made.
Firmware and kit are installed. Physical capture qualification remains red.
