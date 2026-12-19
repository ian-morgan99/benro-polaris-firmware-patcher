# Benro Connect disconnect review · 19 December 2026

**A repeated head-side failure preceded two client disconnects. The iPad crash cause remains unknown.** Both times, a second peer requested the image format while another configuration call owned the camera. The request was refused. Polaris then reported an unknown format and logged that the camera did not include JPEG. Both sessions still returned populated exposure lists.

[Selected Mlog and Clog lines](client-events.txt) use the original LF line numbers. Peer labels represent anonymised Wi-Fi addresses within a session. Bluetooth discovery cannot tie an iPad to a TCP socket. The same DHCP address across boots does not prove the same device.

| Observation | v132 · 17 December · session 71 | v133 · 18 December · session 6 |
| --- | --- | --- |
| Nearby iPad identified over Bluetooth | M1066 | M2985 |
| Second peer accepted | M1273, client 8 at 17:52:56.502 | M3181, client 10 at 21:11:36.955 |
| Client requests format 282 | M1345 | M3269 |
| Read denied while another configuration operation owns site 100540 | C1698–99 | C5707–08 |
| Head sends format 0 | M1371 at 17:52:58.876 | M3303 at 21:11:39.335 |
| Preview status on | M1389 | M2308 before connection and M3380 during |
| EV choices | M1408, 31 choices, index 15 | M3466, 31 choices, index 15 |
| Control connection ends | M1423 socket error, 7.591 s after zero | M3474 close, 9.677 s after zero |
| Format 3 again | M1626 | M3490, then peer reconnects at M3493 |

The v133 access log records two successful 362,209-byte JPEG downloads by peer 2 at 21:08:17 and 21:08:21. The user agent identifies Polaris 1.5.1 with an iPhone label. There is no equivalent HTTP user agent for peer 3. M3381 and M3386 show clients 9 and 10 requesting ISO at the same millisecond. Both also requested the other four lists. C6068, C6074 and C6080 show cached replies. Preview was already active when client 10 joined. No explicit 291 from client 10 was found. This is evidence of overlapping activity. A separate single-client trial is needed.

**Counterexample** · Client 9 also requested format earlier and Polaris emitted zero at M577. The same client continued past the format 3 recovery at M808, and its control socket remained until M4568. Zero alone does not predict a disconnect. A send record cannot prove receipt or parsing by a particular client. The three successful fetches and broken pipe at v132 C1791–97 do not show what the iPad decoded. There is no time-correlated wireless driver error or matching iOS .ips, JetsamEvent or app crash report in the available evidence.

The [v134 change](../astro-v134-preview-20261218/SUMMARY.md) extends admission for the format lookup and isolates replies. [v134 on the K-1 II](last-session.txt) returned format 3 on all eleven logged replies in the SD sample, including a reply too late for a separate probe. The WebUI trial does not clear Benro Connect. The [workstation streams](v134-preview.txt) still include a five-second cold open without a frame. A separate source fix for repeated background aperture failures is outside v134.

**Next discriminating trial** · Close Firefox and other app sessions. Use only Benro Connect on the iPad for one short open. Record the app version, OS, exact UTC start and whether it returns to the Home Screen. Keep the workstation keepalive but avoid a second preview, bulk transfers or setting sweeps until after the trial. Match the 286/282/291/292 exchanges and HTTP response with the first complete JPEG and socket termination. An exit with correct format and valid JPEGs still needs the iOS diagnostic. A settings or image-format failure before a first frame directs investigation to the head.

Private source records stay under patcher out/sd-investigation-20261217/recovery1814/forensic-logs.gz and out/v134-install-20261219/beforelogs/system/log/. The latter includes access_000006.log. The review covers the recovered sessions and the v134 lab log, with no direct access to iPad storage.
