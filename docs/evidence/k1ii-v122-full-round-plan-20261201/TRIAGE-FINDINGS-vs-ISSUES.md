# Triage — codex FINDINGS.md against the live issue tracker

Generated 2026-12-02. Source: `k1ii-v122-full-round-20261201-115753/FINDINGS.md` (21 sections)
plus `HANDOVER.md`, cross-checked against `ian-morgan99/benro-polaris-firmware-patcher`.

> Note on the tracker: `gh` is linked to `blaineam/benro-polaris-firmware-patcher`, which only
> has issues up to #21. The real tracker with the high-numbered issues is
> **ian-morgan99/benro-polaris-firmware-patcher**. Always pass `--repo` explicitly; a bare
> `gh issue create` files into the wrong repository.

## Verdict: do not file ~20 new issues

Every substantive finding maps onto an existing open issue, is already fixed by the driver
commits pushed today, or is a retracted claim / probe artifact. Filing fresh issues would
fragment context that has already accumulated under the existing numbers.

## Classification

### A. Already fixed on the new pin (b60d0e0a5) — no issue needed
| Finding | Resolution |
|---|---|
| §15 `-110` on delivery, holder unknown | `gp_camera_get_extra_capture_files` leaked `pc->used`; fixed in driver `b60d0e0a5`, guarded by `tests/test-camera-used-contract.py` |
| §7 WBS-04.6 FAIL (delivery) | same root cause |
| §10 "what holds the camera" blocking unknown | closed statically; `pc->used++` exists once in libgphoto2 (`gphoto2-camera.c:199`) and the decrement once (`:47`) |
| K-3 III recovery deadlock (separate trail) | driver `0c55915d3`, default-off via `LIBGPHOTO2_PENTAX_RECOVER_UNREADABLE_SESSION=1` |

These two are the only genuinely unfiled defects found, and both are already fixed — file to
close if you want public records, not as open work.

### B. Already filed — validate against the existing issue, do not duplicate
| Finding | Existing issue |
|---|---|
| §15 `-1005` collapses real gphoto codes | **#391** (allowlist propagation), plus #181 mapping |
| §15 pgphoto `capture end -39162 ms` negative duration | **#218** — exact match |
| §2 shutter `ret:-1` / `-2110` / `-6` | **#314** (K-1 II), **#316** (K-3 III), #235 |
| §3 live view stops when no client consumes it | **#377**, #376 |
| §9 per-frame preview cost (~6.1 s) | **#374**, #376 |
| §11 code 291 *is* sent, reconnect starts preview | **#376** — **DO NOT correct #376 on this finding: it is confounded by our own probe.** See below. |
| §5 stage-2 admission gate hot, `owner_held_ms` 931–4750 ms self-reentrant | **#175**, #177 (adjacent: pending-state with no path back to zero) |
| §6 / §14 capture refused, store full `-115` | **#182** (supervisor health), #146 (session lifecycle) |
| §12 our preview throttle not the cause | evidence note for #374/#376, not a defect |

#### §11 / #376: the "291 is sent" finding is confounded (checked 2026-12-02)

The triage row above originally said this finding contradicts #376's premise and that the issue should
be corrected. It should not be, because the evidence cannot distinguish the WebUI from our own probe:

- `experiment-source/liveview-off.py` does `p.send(291, payload="state:0;")` followed by
  `p.wait_code(291, 15)`. That is exactly the shape of the logged hits —
  `code[291],val[state:0;ret:0;` reads as our request plus its ack.
- `logs/31-preview-traffic.txt`, captured **before** the probe ran, has an empty
  "=== code 291 (set preview) traffic ===" section — zero hits — while the very next line reports
  204 hits for code 292. So 291 was absent at that point.
- The hits in `logs/62-preview-trigger.txt` and `logs/63-preview-interval.txt` appear only later in
  the round, after the liveview experiment had run.

FINDINGS §11 does not account for this: it concludes "the WebUI never sends code 291 needs correcting"
without separating probe-originated traffic from app/WebUI-originated traffic. The `start-PC-LV` line
it cites is a *ptp2-side* preview stage transition, which proves preview ran but not who requested it.

Two details argue against a clean refutation of #376 rather than for one: the hits include both
`state:0` and `state:1`, and the probe only ever sends `state:0`, so some 291 traffic did not come from
the probe — but nothing in these logs attributes it to the WebUI either. #376's own reproduction was
against a different host (`192.168.68.25`) and reports three frames in 39.7 s, which is consistent with
preview running at all.

**What would settle it:** send nothing from the probe, open the WebUI stream, and grep for 291 with the
requester identified (source socket or httpd request log). Until then #376 stands as filed and §11 is
not evidence against it.

### C. Not product defects — exclude from any fix count
| Finding | Why excluded |
|---|---|
| §16 codex's own probe bugs | its instrumentation, recorded so they are not re-read as device faults |
| §4 USB "flapping" | **retracted** by codex itself — wrong log generation, kernel shows no disconnect this boot |
| §10 same-tid ⇒ self-reentrancy inference | **retracted** in HANDOVER §10 |
| §8 iPad crash | no device-side evidence at all; Benro Connect iOS app, not Stage-2. Cannot be diagnosed from head logs |
| §7 WBS-04.4 / 04.4b UNKNOWN | readback unavailable — an evidence gap, not a defect |
| §7 WBS-04.5 AF | needs mounted lens + physical observation — a test gap |
| §7 WBS-04.7 Bulb | BLOCKED by #293 policy, not a failure |

### D. Process / provenance gaps (real work, not camera defects)
1. **v122 registry row** — was absent; `device-identity.py` returned FATAL. **RESOLVED 2026-12-02**:
   row added as CERTIFIED, `device-identity.py --expect-release 6.0.0.54.122` now returns
   `IDENTITY VERIFIED (exit 0)` against the live head.
2. **Manifests disagree on v122's driver pin** — **RESOLVED 2026-12-02: there was no disagreement.**
   This was my own misreading of the schema. `source.libgphoto2_commit` names the commit that was
   built; `baseline.libgphoto2_commit` names the *previous* release's pin, which is what
   `create-release-change-manifest.py` passes to `commit_inventory()` as the ancestor for the
   "commits since baseline" inventory. Verified across all 11 candidates in `out/`: where a release
   moved the pin (v107, v109, v117, v119, v122, v123) the two fields differ by exactly one step;
   where it did not (v108, v113, v114, v118, v121) they are equal. If `baseline` meant "what was
   built" the inventory would always be empty, and `commit_inventory()` requires baseline to be an
   ancestor of HEAD — which v121's pin is of v122's. Nothing in the manifests needs correcting; the
   registry row's `gap` field has been amended to say so.
3. **Clamp/retry transcripts never persisted** — `/app/Clog.txt` rotated on the 18:02 reboot. Two
   conflicting figures exist in prose (40×50 ms vs 120 attempts/11911 ms). Do not quote either.
   Neither is recoverable: the clamp was removed from the shipped loader and the surviving source
   comment (`container/stage2_loader.c`, wait-event tracing section) records only that clamping to
   100 ms delivered no files on the K-1 II — it does not record attempt counts. The two figures are
   unreconciled prose from a run whose primary log is gone.
4. **Experimental loader binaries unrecoverable** — the *binaries* are gone (no hash, no artifact),
   but the source is not lost: `k1ii-v122-full-round-20261201-115753/experiment-source/93a0b7d+dirty.diff`
   is tracked in git, 357 lines. So the experiment is reproducible *from source* but not
   byte-for-byte, because no build inputs or output hashes were recorded.
5. **Post-install reboot on 2026-11-30 unexplained** — **CLOSED 2026-12-02 as structurally
   unrecoverable, not as solved.** The head has no way to record why it rebooted:
   - `/sys/fs/pstore` is empty and pstore is not mounted (`mount | grep -c pstore` = 0), so a kernel
     panic or oops leaves nothing behind;
   - there is no `/dev/watchdog`, so a forced restart would not be attributable to one;
   - the boot hook writes `echo "$(date) polaris-astro boot hook"` to stdout only, and
     `/tmp/polaris-astro-boot.log` currently holds exactly **one** such line — one entry per boot,
     no history. (`/tmp` is on `ubi0:ubifs` root, so it does survive a reboot; the log simply does
     not accumulate.)
   So the Nov 30 20:10 reboot cannot be attributed after the fact by any means available on the
   device, and the two hypotheses in the v122 summary (boot-time upgrade watcher re-running, or an
   operator-side action) can neither be confirmed nor eliminated. The first is weakened but not
   disproved: the serial-log-flood mitigation (`PRINTK_QUIET`, `echo 1 > /proc/sys/kernel/printk`)
   ships in `container/astro/ondisk/polaris-astro-boot.sh`, entered that file in `7cca8f1b`
   (2026-10-26) and is present at v122's patcher commit — confirmed live on the head now as
   `printk = 1`. So the flood mechanism described in `/app/network_telnetd.sh` was already mitigated
   on Nov 30. That weakens one reboot mechanism; it does not address the upgrade-watcher hypothesis.
   **Actionable follow-up (not done):** make reboots attributable going forward — append a boot
   marker with a monotonic counter to persistent storage under `/app/sd/polaris-astro/`, and record
   whether each boot followed an explicit installer reboot. Without that, every future spontaneous
   reboot is equally unanswerable.
   Observation from the v123 install: no spontaneous reboot in the first ~22 minutes after the kit
   reboot (boot 04:00:32Z, uptime monotonic to 1308 s at 04:22:23Z; `printk=1`, zero
   `tdata_psh_info` lines in `dmesg`, HTTP 200 on 8090).

   **Superseded 2026-12-02 — a second reboot occurred on v123.** Boot time is derived from two
   independent uptime samples agreeing to the second (`10:08:37Z − 1447 s` and `10:24:12Z − 2382 s`,
   both = **09:44:30Z**; the latter computed against `date +%s` on the head, not the workstation).
   Nothing of mine rebooted it in that window. **I am not claiming it was spontaneous** — the camera
   was physically attached during that window, so an operator was present and a deliberate reboot or
   power-cycle cannot be excluded. The point is narrower and stronger: on this device a clean `reboot`
   and a kernel panic are *indistinguishable*, because pstore is neither populated nor mounted and
   there is no `/dev/watchdog`. Full detail in
   `docs/evidence/k1ii-v123-qualification-20261202/SUMMARY.md`.

   Also corrected: I wrote that `/tmp/polaris-astro-boot.log` holds "exactly one entry per boot, no
   history". Wrong — it held 30 lines with three entries when re-checked. I had generalised from a
   single early reading. It is a capped buffer, newest first, but unreliable as a record: some entries
   carry pre-NTP timestamps (a `1970` row), its mtime (`2025-05-09`) is older than the newest line it
   contains (`Dec 2 2026`), and it has **no entry at all** for the 09:44 boot. The core D5 conclusion
   stands — no pstore, no `/dev/watchdog`, so a reboot's *cause* is unattributable — but the *fact* of
   recent boots is partly recoverable, which is exactly what the proposed monotonic-counter follow-up
   would make dependable.
6. **#183 empty-path guard coverage gap** — the *structural* point stands on its own: the guard
   tests `ret == 0` from the real call (`stage2_loader.c:2309`), so a pgphoto that returns success
   without ever entering libgphoto2 gives it nothing to intercept. That is an argument about code,
   verifiable by reading it, and belongs to #391.
   The specific 00:45 observation attached to it **is not supported by the evidence** — see below.

## "New finding" retracted — no primary evidence (2026-12-02)
The 00:45 false success was written up here as a distinct failure mode observed in this round's raw
logs. It is **not** in the logs. Searching the whole evidence tree:

- `grep -rhoE "capture end +[-0-9]+ ms" docs/evidence/` returns only negative durations
  (`-39162`, `-12682`, `-10289`, …). There is no positive-duration capture anywhere, so the
  "`ret 0` in 1 ms" line does not exist.
- `state:5` appears nowhere in `k1ii-v122-full-round-20261201-115753/logs/`.
- No file under `docs/evidence/k1ii-v122-full-round-plan-20261201/` contains a `00:4x` timestamp at
  all; the round's logs run 12:05–14:23. The only `Clog_000045.log` / `Mlog_000045.log` files are in
  `k3iii-v122-live-20261130/`, a different camera on a different day.

The negative durations that *are* present are the #218 bug, not a fabricated success. The claim was
almost certainly a misreading of one of those lines. It is recorded here rather than deleted so the
error is visible if the claim resurfaces.

What survives is the code-level argument in item D6 above, which needs no log to support it. Do not
post the 00:45 observation to #391.

## Blast radius, corrected
`libgphoto2.so.6` md5 `e3f295b3…` is byte-identical in v117 and v122, so the leaking function
shipped in both. The trigger — `stage2_report_extra_capture_files` — arrived in patcher commit
`f867a20` (2026-11-28, issue #362). Releases before that carry the defective driver but never
call it and do not wedge. **Earlier `-110` reports under #160 are NOT explained by this leak and
must not be closed by it.**
