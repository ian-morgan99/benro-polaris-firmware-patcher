# Known false alarms — do not re-derive these

Every entry here has been "discovered" from scratch at least twice, each time announced as a major
finding. Check this file before reporting anything about driver loading, camera health, or which
binary is live. Pointers to the authoritative source are given; read them instead of re-measuring.

---

## 1. `/proc/<pgphoto>/maps` showing `2.5.27.1/ptp2.so` is **correct**, not a fault

**The false alarm:** "pgphoto's env says stage2 2.5.34 but the actually mapped driver is stock
`2.5.27.1` — our driver isn't loading!"

**Reality.** Benro patched libgphoto2's loader so that when a camlib filename matches `ptp2`/`ptp`/`PTP`
it calls the **statically compiled** `camera_id`/`camera_abilities`/`camera_init` instead of
`dlopen`ing the file. The on-disk `ptp2.so` is a **filename marker**; its bytes never execute. Full mode
therefore writes the fresh `ptp2.so` to **both** the `stage2/…/2.5.34` path **and** the stock
`2.5.27.1` path, precisely so the marker resolves to current bytes.

Authoritative: `docs/HOW-IT-WORKS.md` §"Where the fresh camlib/iolib actually load from" (line ~95) and
the loader-patch excerpt at line ~205. Also `docs/TESTED.md:78`, which records ptp2.so as living in
**both** directories.

**Correct way to answer "which driver is live"** — hash the file at the *mapped* path, never infer from
the path name:

```bash
PID=$(cat /var/run/openpolaris-pgphoto.pid)
grep -oE '/[^ ]*ptp2\.so' /proc/$PID/maps | sort -u          # the mapped path
sha256sum <that path> /app/lib/stage2/libgphoto2/2.5.34/ptp2.so  # must be equal
```

Verified 2026-12-02: both are `9ea52fc9072d0a3a…`, identical to the shipped v124/v125 artifact. **Our
driver is live.** A path containing `2.5.27.1` proves nothing about version.

---

## 2. `--probe` returning healthy does not mean the rig works

`canary-probe.py --probe` has repeatedly returned `state=1 storage=2` while every write failed and
capture returned `-1002`. Health is proven by a **real capture** (`--shot --expected-files 1`) or a
successful setting write, not by the probe.

## 3. A bare filename in a gphoto2 delete test never reaches the driver

`gphoto2 --delete-file ZZZ.jpg` returns `-108 File not found` from gphoto2's own filesystem layer
before `delete_file_func` is entered. Use a real, folder-qualified object and count `PTP_OC 0x100b` in
the debug log — the opcode count is the discriminator, not the exit code. See
`docs/evidence/issue170-delete-hardware-confirmed-20261202.md`.

## 4. `-2110` is **not** the configType gate

Traced keys are EV=**2**, shutter=**3**, aperture=**7 and 8** — all inside the accepted set
{≤3, 7, 8}, so `getLocalCameraParamInfo` rejects none of them. `-2110` is emitted by a branch after
the idle check, before any gphoto callback. See
`docs/evidence/k1ii-settings-failure-layers-20261202.md`.

## 5. `STAGE2_SHUTTER_FALLBACK=0` does not block shutter writes

It gates only the **read** path (synthesising an empty shutter widget). Writes are unaffected.

## 6. Settings live on **9090**, not 8080/8090

| port | process | role |
|---|---|---|
| 9090 | `polestar_app` | the app's control channel — settings and capture |
| 8090 | `polaris-httpd` | WebUI |
| 8080 | `pgphoto.stage2` | preview/tether stream, single client |

Settings can be driven from the host over 9090 with no phone attached. "Disconnect the phone to free
the 8080 slot" is not a thing.

## 7. Camera wedges are not caused by gphoto2 alone

A plain `restart_gphoto` against a live K-1 II has produced `state:-2` with no gphoto2 involved
(capture PASS 17:44:17 → `state:-2` 17:46:16 after restart only). Do not USB-rebind to recover: an
unbind/bind of the host controllers brought the camera back as `25fb:0130` bound to `usb-storage`
(mass storage) instead of `25fb:0183` PTP, leaving the app at `state:-5`. Physical power cycle is the
only confirmed recovery.

## 8. Two harness defects that produce false failures

Both confirmed present in this repo on 2026-12-02:

- `scripts/camera-qualification-round.py:662` sends capture as `p.send(264, payload="-100")` — a
  read-style request. On Pentax this enters the Bulb-stop path: `Pentax Bulb stop has no matching
  active start`, `captureImage ret -110`. The correct normal request is **subtype 4** with
  `state:1;bulb:0;c:-1;`.
- `scripts/k1ii-liveview-check.py` passes `MARKER = "[stage2] K-1 II preview ret="` to `grep` without
  `-F`, so `[stage2]` is a character class. Measured on the device: as regex → **0** matches; with
  `-F` → **8**. The marker is present and being missed.

Both fixed in commit `04f1fd82`.

## 9. Harness bugs that produced false alarms today — check your probe before blaming the rig

Three of my own probe bugs generated bogus "camera" results this session. All three fail **closed**
into a plausible-looking camera verdict, which is why they survived:

- **Returning on the first `socket.timeout` instead of waiting out the deadline.** The daemon idles
  between pushes, so one quiet recv interval was reported as "no reply" and the script aborted with
  `ABORT camera not ready` on a perfectly healthy body. Correct form: `except socket.timeout:
  continue`, and loop until the deadline.
- **Assuming an unsolicited push will arrive.** `286` is not guaranteed after registration; it must be
  requested explicitly (`send(286)`), with retries. Relying on the push produced empty camera reads.
- **Correlating trace lines by set difference.** Trace lines repeat verbatim
  (`key=3 value="0" ret=0` appears many times), so diffing sets of identical strings silently reports
  "no new line" for a write that *did* reach the driver. Count occurrences before and after instead.

Related, from an earlier run: an ad-hoc capture loop that stopped listening on the first recv timeout
left the exposure running on-device. It produced `SP_0015.jpg` successfully while my client reported
nothing, and that orphaned capture then poisoned the next attempt with `-1005` — the documented
pattern in `docs/CURRENT-STATE.md:850`. Use `scripts/canary-probe.py --shot`, which handles the full
lifecycle, rather than an inline loop.

## 10. `/app/bin/pgphoto` is BusyBox-constrained and owned by uid 1000

No `python3`, no `scp`, and `cat` has no `-n`. Transfer files with `ssh 'cat > /tmp/x' < local`, edit
with `awk`/`sed`, and number lines with `awk '{print NR": "$0}'`. `sed -i` on the wrapper silently
changes ownership to root — capture `stat -c "%a"` first, restore mode after, and `chown 1000:1000`
back. Always `sh -n` a spliced wrapper before installing it over the live launcher.

## 11. A shutter write during an exposure times out — that is the #306 race, not a defect

A stress run showed shutter writes timing out immediately after `264` subtype 4. It is not a fault:
issue #306 measured a ~39 s gap between `will captureImage` and `captureImageEvent` on a K-1 II, so a
SET issued while the body is mid-exposure is answered late. Measured directly
(`scripts/shutter-after-capture-ab.py`):

```text
trial0 shutter-during-exposure -> TIMEOUT ; capture terminal=0 after  5.2s ; shutter-after-completion -> ret:0
trial1 shutter-during-exposure -> TIMEOUT ; capture terminal=0 after 34.8s ; shutter-after-completion -> ret:0
```

Trial 1's 34.8 s matches #306. So write settings **after** the capture lifecycle reaches a terminal
state, or expect timeouts. Rapid back-to-back SETs (12 writes with no delay) and SETs during live-view
all returned `ret:0`, so there is no rate limit to work around.

### Unresolved measurement artifact — do not treat as evidence

That script reported `driver_calls=0` for both the timed-out write and the successful post-completion
write, while a direct test shows pgphoto *does* call the driver for a repeat of an already-current
value (`s:0` twice → `driver_calls=1` both times; a different value → 1). The likely cause is windowing:
a request that times out client-side is executed by pgphoto later, outside the before/after count
window. So `driver_calls=0` there means "not observed inside the window", **not** "pgphoto
short-circuited without entering libgphoto2". Do not conclude short-circuiting from it.

Related: `/app/Clog.txt` rotates to 0 bytes while new lines land in `/app/sd/system/log/Clog_NNNNNN.log`
(pgphoto's fd 2 points at `/app/Clog.txt`). Count trace lines across **all** Clog files; counting only
`Clog.txt` returns 0 and makes a write that did reach the driver look like it never left pgphoto.

## 12. Check `tid=` before trusting a measurement — and one SET is exactly one traced call

The trace prints the calling thread. Verify who is writing before attributing anything:

```bash
grep -rah -- "setCameraConfig key=" /app/Clog.txt /app/sd/system/log/Clog_*.log \
  | grep -oE "tid=[0-9]+" | sort | uniq -c | sort -rn
# and per file, to date them:
for f in $(ls -t /app/sd/system/log/Clog_*.log | head -4); do
  echo "$(basename $f) mtime=$(date -r $f +%H:%M) t1448=$(grep -ahc tid=1448 $f)"
done
```

Measured 2026-12-02 after the reboot: only `tid=1448` (a pgphoto thread, present in `/proc/<pid>/task`)
writes — 67 lines in the current log, zero from the other tids. The `tid=18632`/`tid=20755` lines that
appear in the aggregate come from **pre-reboot pgphoto instances**, not concurrent clients. So current
measurements are uncontaminated.

Counting clients: BusyBox `netstat -tn` lists **each** localhost connection twice (one line per end),
so `grep :9090 | grep ESTABLISHED | wc -l` returning 4 means **two** connections, not four. Measured
2026-12-02: those two were both `127.0.0.1` (internal `polestar_app` <-> pgphoto) and 8080 had zero
clients, so there was no external client and no live-view consumer competing. Reading that "4" as four
clients would manufacture a contention story out of nothing.

Two things this does *not* license:
- It is **not** proof that concurrent clients caused the earlier `-2110` storm. Those tids are undated
  relative to my failures, so contention remains a hypothesis. If it recurs, this same per-file `tid=`
  breakdown is how to test it — and it would line up with Codex's K-3 III admission-owner finding.
- A single shutter SET produces exactly **one** traced call (verified: `s:5` → all-keys delta 1,
  key=3-only delta 1). So a window showing more than one is either rotation mid-window or a queued write
  flushing after the window closed — never fan-out to multiple configTypes.

## 13. The mode dial and `Tv-changeable` — a partial lead, NOT an explanation (and two errors of mine to avoid)

`docs/CURRENT-STATE.md:936` records `s:5 ret:-1` while the dial is on **B**, with parameter-SET refusals
clearing on **M**. That is `-1`, not `-2110`, but it makes dial position a plausible confound.

**Error 1 — "the dial cannot be read without wedging the rig."** Half wrong. pgphoto logs the Pentax
Conditions dump itself from `print_widget[1712]`; no gphoto2 claim on interface 0 is needed. I had only
tried gphoto2 (which gets `usb-busy -53` while pgphoto holds the camera) and generalized one failure to
"unreadable".

**Error 2 — I committed a conclusion twice, both wrong, from mangled output.** First "the dial does NOT
explain the storm", then a reversal to "every cluster was in Bulb". Both were artifacts: BusyBox grep
emits ANSI colour codes that corrupt `cut`/`sort`, and I merged clock times across rotated logs spanning
**Dec 1 and Dec 2** as if they were one day. Always scope by file and check `date -r` before correlating
clock times, and strip colour first:

```bash
strip() { tr -d "\033" | sed "s/\[[0-9;]*m//g"; }
for f in /app/sd/system/log/Clog_*.log; do
  echo "$(basename $f) $(date -r $f '+%m-%d_%H:%M')"
  grep -ahE "exposure-mode-raw=[0-9]+;" "$f" | strip | cut -c2-9
done
```

**Corrected Dec-2 data, per file:**

| time | dial dump (`Clog_0000NN`) | shutter `-2110` (`Mlog_0000NN`) |
|---|---|---|
| 15:32:13, :27 | `raw=9` Bulb, **`Tv-changeable=no`**, bulb-timer=yes | — |
| 17:07:18, :36 | `raw=9` Bulb, **`Tv=no`** | — |
| **17:19:48** | `raw=9` Bulb, **`Tv=no`** | **17:20:31, :38, :40, :46** (43 s later) |
| 17:42:22, :40 | `raw=9` Bulb, `Tv=no` | — |
| **18:34:06** | `raw=9` Bulb, `Tv=yes`, bulb-timer=yes | **18:34:28, :29** (22 s later) |
| 18:36:22 | `raw=9` Bulb, `Tv=yes` | **18:37:44** |
| 18:46:07 | `raw=8` Manual, `Tv=yes`, bulb-timer=no | — |
| — (no dump for 1 h 47 m) | last known Manual | **20:15:43 … 20:22:49** (7) |
| 20:33:22, :36 | `raw=8` Manual, `Tv=yes` | — |
| — | last known **Manual, `Tv=yes`**, 5 min earlier | **20:38:40 … 20:44:47** (5) |
| 20:59:47, 21:00:01 | `raw=8` Manual, `Tv=yes` | clean run, 36/36 `ret:0` |

**What this supports and what it refutes.** The 17:20 cluster is the strongest single match in the
dataset: a dump 43 s earlier shows `exposure-mode=Bulb` with **`Tv-changeable=no`** — literally "shutter
speed cannot be changed", which is exactly what a shutter SET refusal means. That field is the most
promising observable found all day, and it is worth a targeted test.

But the hypothesis does **not** hold overall: the 20:38–20:44 refusals occurred five minutes after a
dump showing `Manual` with `Tv-changeable=yes`, and the clean post-reboot run was also Manual/`Tv=yes`.
So within Manual there were both refusals and successes. Either the dial moved in the gaps (unverifiable
— dumps are ~2 per file), or `Tv-changeable`/Bulb is a symptom of some other busy state rather than the
cause.

**Status: open lead, not an explanation, and not ruled out either.** The decisive test is cheap and safe:
dial on **M**, run `scripts/shutter-refusal-layer.py`; dial on **B**, run it again; read
`exposure-mode-raw`/`Tv-changeable` from the log at each boundary. If refusals track Bulb or `Tv=no`,
`-2110` and the `-1` in #936 likely share a cause.

**Why per-write sampling is impossible today.** The dump comes from `print_widget[1712]`, not
per-operation: **2** dumps in all of `Clog_000030.log`, **0** in `/app/Clog.txt`. It cannot be provoked
either — querying 268, 267, 275, 286, 292, 258 and 257 on 9090 each produced **+0** dumps, and a
successful capture (15.2 s, delivered) produced none either: the newest dump before and after was the
same line, its age advancing exactly by the elapsed wall time while `raw`/`mode`/`Tv-changeable` stayed
identical. So "grep the log around the write" does not work, and absence of a dump near a refusal means
nothing. Per-write correlation needs a stage2 hook logging `exposure-mode-raw` and `Tv-changeable`
alongside each traced SET.

One measurement trap here: comparing `dial_state()` before/after by tuple equality always returns False,
because the age field changes every call. Compare `(raw, mode, tv)` and check that the age delta equals
elapsed wall time — that is what distinguishes "same old dump" from "new dump with the same values".

**The decisive A/B cannot be run remotely.** No 9090 command sets exposure mode: grepping every `send(2xx)`
in `scripts/` for mode/exposure writes returns only shutter (261) and capture (264). There is no writer for
the dial, and reading it needs gphoto2, which cannot claim interface 0 while pgphoto holds the camera. So
testing Bulb-vs-Manual requires physically moving the dial — this item is operator-blocked, not something
to keep re-probing. Everything needed to run it is already in place: `scripts/shutter-refusal-layer.py`
reports `exposure-mode`, `Tv-changeable` and dump age per write, so two runs (dial on M, then on B) settle
it without any further instrumentation.

---

## 14. `-2110` is not a body refusal — most of it is our own admission gate

Item 12's follow-up left this open: "`-2110` is transient, and **the refusing layer is
still unattributed**". It is now attributed, offline, from logs already in this repo.

`-2110` is `-0x83e`. That literal occurs at exactly one place in the shipped daemon
(`pr-publish/pgphoto-re/decompiled/gpManager.decompiled.c`,
`deal_camera_control_handler` @ `0x1004e0`):

```c
iVar1 = waitCameraIdle(500);
if (iVar1 == -1) {
  cbParams.p.r = -0x83e;      /* -0x83e == -2110 */
}
```

So `-2110` means only "`waitCameraIdle(500)` returned -1" — the caller could not take
the camera lease inside 500 ms. It says nothing about the body, the property or the
value. There is no second producer in pgphoto.

`container/stage2_loader.c` hooks that same function (`native_wait_camera_idle` →
`native_claim_from`) and returns `-1` on refusal, so **our gate manufactures `-2110`**.
Measured with `scripts/analyze-2110-attribution.py docs/evidence` (72 files, 1677
refusals, 459 `-2110` lines):

| class | count | share |
|---|---|---|
| our gate (refusal for the same site immediately prior) | 279 | 60.8% |
| file has no refusals at all — build predates the gate | 179 | 39.0% |
| unexplained | 1 | 0.2% |

Widened to a 50-line window across the 44 files carrying both signals: **293 of 293**
have a prior refusal, none have one more than 50 lines earlier, none have none at all.
The only unexplained line is `[stage2] setCameraConfig key=8 value="21" ret=-2110`, our
own SET trace showing the value arrived from below with no gate refusal — the stock
producer.

All 1677 refusals are `tid != owner_tid`; none are re-entrant, so this is not a thread
blocking on its own claim. The dominant shape is one `deal_camera_control_handler`
claim at site `0x100540` excluding another (1277 of 1677).

**Do not conclude the gate should be removed or widened.** It exists because of the
v115–v117 field faults: a claim that never releases wedges the camera permanently. What
is refuted here is the *diagnosis* — "the body refuses shutter writes" — and any fix
aimed at that is aimed at the wrong layer. The open design question is whether a refused
request should carry its own code instead of sharing `-2110` with stock lease timeouts.

This also explains item 12's measurements without contradiction: shutter writes do
succeed, are not value-specific and cluster at the start of a fresh session — which is
exactly when a concurrent claim (preview) is most likely to be held. A clean rig after
reboot has no competing claim, so nothing to correlate against, which is why it looked
transient rather than self-inflicted.

AF is unrelated: across 115 AF Clog deltas there are **0** refusals and **0** `-2110`
lines, while all 180 `updateCameraAutoFocus enable:1` results return `-1`. See #278 and
`docs/evidence/af-iterations-20261203/FINDINGS.md`.

---

## Reconciled camera status, 2026-12-02

Codex recorded K-1 II control round trips passing (shutter `00-25→00-20→00-25`, EV `5→4.7→5`,
aperture `f/16→f/14→f/16`, ISO, WB) with native readback, plus two M-mode captures. My historical Mlog
count showed shutter/EV never returning `ret:0`. Both are true — they measure different things:

- On a **healthy** body, EV and aperture writes succeed (measured directly today: `ev:25 → ret:0`,
  `f:12 → ret:0`).
- Shutter returned `-2110` on the same healthy body minutes later.
- The `ret:0=0` counts for shutter/EV were aggregated across rotated logs that include wedged-body and
  placeholder-index runs, so they understate real success.

Do not treat either dataset as a capability verdict on its own. A control result is only valid if the
body was healthy at that moment (proven per rule 2) and the value written was an advertised index.

### Shutter `-2110` is intermittent, not permanent — measured 2026-12-02

Ten consecutive shutter writes on a **healthy** body (`state:1 storage:2`, capture proven), alternating
two advertised indices:

```text
s:25 -> -2110    s:20 -> 0        s:25 -> -2110    s:20 -> 0
s:25 -> -2110    s:20 -> -2110    s:25 -> -2110    s:20 -> 0
s:25 -> -2110    s:20 -> 0
SUMMARY {'-2110': 6, '0': 4}
```

So shutter **does** work; it fails ~60% of the time on an otherwise healthy body. My earlier claim that
shutter "never returns ret:0" was an artifact of small samples and wedged-body runs, and Codex's
passing round trip is equally real. `-2110` here is **transient and retryable**, which matches the
handover note that the WebUI suite already expects automatic retry of `-2110`.

Value format matters: `s:20` and `s:00-20` are accepted (indices), while `s:1/20` — the human-readable
name from the advertised list — returns `-2110` every time. Do not send display names as write values.

Zero `camera admission refused` lines were present during this test, so Codex's K-3 III admission-owner
storm is **not** the cause of these shutter refusals.

### What has since been ruled out (same day, after a reboot)

Three hypotheses were tested and each failed to hold:

| hypothesis | test | result |
|---|---|---|
| value-specific (index 25 refused) | five consecutive writes of index 25, then five of index 0 | **10/10 ok** — index 25 had failed 5/5 earlier the same day, so it is not the value |
| preview ON causes refusal (the 21 Nov handover's claim) | interleaved round-robin sweep, 4 rounds × 6 writes per state | preview **ON 24/24 ok**, preview **OFF 22/24 ok** — the opposite direction, and both failures fell in the very first block |
| first-write-of-session only | fresh socket per attempt, write immediately, 3 sessions | **12/12 ok**, twice (24 writes, 0 refusals) |

After a reboot the refusal did not reproduce at all: 24 consecutive shutter writes across six fresh
sessions, every one returning `ret:0` and every one traced as reaching the driver
(`[stage2] setCameraConfig key=3 … ret=0`). So `-2110` is transient, and **the refusing layer is still
unattributed** — no refusal occurred once the rig was clean, so there was nothing to correlate against
the trace. Do not record "pgphoto refuses before the driver" as established: that was inferred from a
comment in `stage2_loader.c`, and the comment's configType explanation is itself refuted (see #4).

The reboot-safe trace hook (`STAGE2_SET_TRACE` via `/var/run/openpolaris-stage2.env`, see
`container/ondisk/pgphoto.wrapper.in`) is what makes catching one possible without wedging the body:
it arms at boot, so no pgphoto restart is needed. Next time a `-2110` appears, correlate by counting
trace occurrences before and after that single write — `scripts/shutter-refusal-layer.py` does this.
