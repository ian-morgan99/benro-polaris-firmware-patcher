# K-1 II on v139, 27 December 2026

Local review of VS Code Insiders Copilot session c84c176e, the operator's report, both 24 December dial watches, v139/v140 manifests and the live head. Session 000019 pulled at 01:07 UTC into out/review-20261227. [Selected Mlog and Clog lines](trace.txt) use LF numbering with ANSI removed. No changes to the head or camera. No iOS exception report.

## Release decision

Installed identity 6.0.0.54.139, K-1 II 25fb:0183. Both v139 and v140 use driver 34e1bb90f. SHA-256 of pgphoto.stage2ondisk, libpolaris_stage2.so and ptp2.so agree across both manifests and live files, including ptp2.so mapped at the legacy 2.5.27.1 path. The only container source diff c8a33a8..b1cd50b is astro/polaris-httpd.c. The v140 install status is not-installed. Kernel log 495 and 506 onward show an unclean FAT volume and 22 cluster-count errors. Preserve data and hold staging. This does not establish defective media.

## Findings for #412

The earlier two watches never moved off B. Their nvals counts include the trailing empty field. The live menu audit now proves both directions, one to 55 to one, with no invalid index in these replies. M1261 and C3287 show M at 1/800. At 00:20:02.127 M1322–1330 and C3553–3557 show the index 49 request acknowledged at 1/2500. No independent body readback. At 00:20:06.365 M1337 closes Wi-Fi client 5. C3566–3568 show a broken preview connection and app disconnect. Only at 00:20:17.864 does M1354 send the locked B menu. This reply cannot explain that earlier socket close. No exact physical dial timestamp. The next Wi-Fi session starts at M1451. Capture previously reached 264 states 1, 4, 0 and two 773 sends at M980–1073.

C3571–3574 show pgphoto interpreting 00-20 as 20 seconds. M1357–1360 show SP_GetCameraShutter deriving zero microseconds from it. Compare M1264–1267 where 1/800 gives 1250 microseconds. Replay the controller parser with 1, 20, 65 and 600 seconds before changing any public label. Preserve choice indexes and test the phone parser separately.

IT2 2.6.2.5 RemoteAssistant/MtpDevice.cs 2460–2529, 4840 and 5126–5140 distinguish camera timing, Tv permission and held release. MainWindow.cs 3679–3723 and 3987 switch controls. Live cache reported dial 9, timer 1, seconds 20, changeable 0, software 0, readonly 1. The 64 presets are a local design gated on timer off. The matched ptp2.so contains pentaxbulbtimerprobe. [Earlier source review and probe procedure](../k1ii-software-bulb-20261223/SUMMARY.md). Do not fire the wheel with the camera timer on.

Local client 3 requested 286 paired with 292 every 30 s (97 identity requests), matching telemetry_poll in container/astro/polaris-httpd.c. Two of 103 identity sends had state 0 at startup, 101 had state 1. Test whether these replies also reach a second listener before blaming repeated USB enumeration. There were 18 stream EPIPE reports, including abandoned connections before frame one, and one white balance admission refusal behind preview at C2499–2500. None identifies which process closed a phone socket.

Next run on v139 with the phone screen recorded and the phone clock aligned. Compare M to B first with preview off and no setting write, then with preview on, then repeat the index 49 write without touching the dial. Collect the matching iOS crash report if available. Keep a single camera owner. Separately disable the internal timer and confirm software 1 plus 64 choices before testing one short duration.
