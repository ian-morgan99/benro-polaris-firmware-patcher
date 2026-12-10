# Persistent live-view reader: built, gated, and shipped OFF (2026-12-10)

Follow-up to `v129-liveview-churn-k1ii-20261209.md`. The churn mechanism was confirmed there:
`liveview_grab()` opens the MJPEG stream, takes one frame and closes, and on the K-1 II each
open puts the body into live view (PCP) and each close takes it out — measured as a full
TCP cycle every ~7–9 s under one poll per second.

This file records what I did about it, what actually happened when I tested it on the
hardware, and why the feature ships **disabled**.

## Outcome up front

| | result |
| --- | --- |
| Reader implemented | yes — `liveview_stream_loop()`, one connection, successive frames |
| Host-side gates | 7 tests in `tests/test_liveview_stream_is_persistent.py`, all passing |
| Full suite | **1247 passed, 13 skipped, 0 failed** |
| ARM build | clean, 0 errors; device-side sha256 matches local exactly |
| On-device result | **reader delivers ZERO frames against the real MJPG-Streamer** |
| Shipped default | `POLARIS_SNAP_STREAM=1` required — **off by default** |

Enabling it on the head today would trade a reported annoyance for a broken overlay image.
The code is kept because it is correct against a broadcast source and the gates prove that;
what is missing is evidence that it works against MJPG-Streamer/0.2 as pgphoto runs it.

## What was built

`container/astro/polaris-httpd.c`:

* `liveview_stream_loop()` — one HTTP GET, then reads continuously, resyncs on SOI, writes
  each complete frame atomically via the existing `stream_write_frame()`, compacts the buffer.
* `snap_stream_start()` / `snap_stream_reap()` / `snap_stream_note_exit()` — parent-side
  lifecycle, demand-gated on a poll so an idle head holds no stream.
* `snap_stream_supervise()` — parent-side watchdog plus idle hangup, called from the accept
  loop (wakes ≤250 ms, so no timer fd).
* Frame accounting in `MAP_SHARED` memory, and `stream:{mode,alive,opens,frames_written,backoff_ms}`
  in `/api/snapshot/meta`.
* `/api/snapshot/meta?kick=1` no longer starts an upstream fetch while a reader is alive.

## Bugs I introduced and fixed, each found by measurement

Every one of these was caught by running something, not by reading the code.

| bug | how it showed up | fix |
| --- | --- | --- |
| Broke `test_wedged_grab_does_not_stop_refreshing_forever` | reader had no watchdog; a wedged `connect()` pinned it forever and live view never refreshed again | silence-based watchdog in `snap_stream_supervise()`. I first "fixed" this by watching the frame file's mtime — the test's own `utime()` proved that is ambiguous, so deliveries are now reported by the child through shared memory |
| Child-side frame counter invisible to parent | `frames_written` always 0 | a plain global cannot cross `fork()`. First attempt used file mtime; replaced with `MAP_SHARED` after the `utime()` ambiguity above |
| Counter reset on every reader start | meta reported `frames_written:0` while `/tmp/snap-fix.jpg` was demonstrably being rewritten | stop zeroing the buffer; successive children keep incrementing it and the parent's monotonic comparison sees every delivery |
| Loop discarded a complete final frame | every reader exited having written 0 frames in the one-frame-per-connection case | parse **before** deciding the stream ended — the ordering `liveview_grab()` already documents at :1046. I had broken this rule that was already written down |
| Zero-frame exits retried at the flat interval | ~30 stream opens/minute when live view is off — **worse churn than v129** | exponential backoff, capped at 30 s, with a gate whose negative control fails |

## On-device measurement: the reader does not work against the real source

Deployed statically (`arm-linux-gnueabi-gcc -O2 -static -mfloat-abi=soft`), because the head's
glibc predates my host toolchain's — a dynamic build fails with `GLIBC_2.38 not found`.

Install proof taken on the device, not from the transfer:

```
sha256 /tmp/phfin  = 13c37407e2558e721e6d5e4f0969ab0a049e1418df764425b77e5bcf245fa3c7
local sha256       = 13c37407e2558e721e6d5e4f0969ab0a049e1418df764425b77e5bcf245fa3c7
```

With live view held ON by a keeper connection, 40 polls at 1 s:

```
t=00 poll=502 stream={'mode':1,'alive':True,'opens':2,'frames_written':0,'backoff_ms':2000}
t=03 poll=502 stream={'mode':1,'alive':True,'opens':8,'frames_written':0,'backoff_ms':2000}
t=14 poll=200/23337 mtime=+NEW  stream={'opens':10,'frames_written':0}   <- the FALLBACK served this
t=33 poll=200/25517 mtime=+NEW  stream={'opens':25,'frames_written':0}   <- and this
```

`frames_written` stayed **0** for the whole run while the v129 one-shot path delivered frames
in the same window. `opens` climbed to 25 in 40 s. So on this hardware the reader is currently
both useless and noisier than the code it replaces.

Baseline measured the same day, same camera, keeper held on: **4 stream opens / 60 polls**.

### Root cause, narrowed by a byte dump on the device

I instrumented the reader to dump what it actually receives (env-gated via
`POLARIS_SNAP_DEBUG_LOG`, removed before commit) and ran it against the real source:

```
[7606] recv=335 jpg_start=-1 n=335
HTTP/1.0 200 OK\r\nAccess-Control-Allow-Origin: *\r\nConnection: close\r\n
Server: MJPG-Streamer/0.2\r\nCache-Control: no-store, no-cache, must-revalidate...
Content-Type: multipart/x-mixed-replace;boundary=boundarydonotcross\r\n\r\n
--boundarydonotcross\r\n
---
[15764] recv=-1 jpg_start=-1 n=335          <- same 335 bytes, 20 s later
```

The source answers the GET immediately with its headers and the **first boundary**, then sends
nothing for at least 20 s. `recv=-1` is `SO_RCVTIMEO` expiring, so the reader exits empty,
backs off, reconnects, repeats — exactly the `opens: 25 / frames_written: 0` pattern above.
A probe from my workstation on the same source returns frames at ~7.8 s intervals (2 SOI in
15.6 s). What that leaves standing:

| hypothesis | status |
| --- | --- |
| Request shape (`Connection: close` missing) | **RULED OUT ON THE HEAD.** Rebuilt the reader sending `Connection: close`, deployed it, polled 20 times over 40 s: still `frames_written: 0`, no frame file. The earlier workstation test that looked like a discriminator was measuring the wrong thing entirely |
| Source refuses a second concurrent client | **ruled out** — three staggered clients each received frames (47911/46463/71237 bytes) |
| glibc / arch / connect failure | **ruled out** — static build runs, connects every time, receives 335 bytes |
| Buffer or parse bug in my loop | **unlikely** — `jpg_start=-1` means no SOI ever arrived; there was nothing to parse |
| Endpoint mismatch vs `liveview_grab()` | **ruled out** — both use `htons(g_mjpeg_port)` with the same `inet_pton`/`gethostbyname` fallback on `g_mount_host`, verified by diffing the two blocks |
| MJPG-Streamer serves localhost differently from LAN | **open** — the reader connects locally, my working probes came from the LAN |
| MJPG-Streamer emits a frame only when it has a *new* one and the previous client just left | **open** — consistent with headers+boundary then silence |

### What I changed and then reverted

Sending `Connection: close` from the reader to match `liveview_grab()` looked like the obvious
fix. Built, deployed to the head, 40 s of polling: no change. Reverted. Shipping an unverified
change that merely *looks* like a fix is how v129 got shipped broken in the first place.

Note for whoever picks this up: `curl | wc -c` is useless for probing this stream — curl buffers
when stdout is not a tty and returned 0 bytes for both request variants, so that form of test
proves nothing and should not be repeated.

### Next step

Reproduce the 335-byte-then-silence result from a second client **on the head**, in the same
process space as the reader, and find what makes a LAN client succeed where the local one stalls.
Do not enable this feature on the strength of the host suite.

## Four measurement attempts were invalid before the one that counted

Recording these because each produced a plausible-looking number and I nearly reported it.

1. **`pgrep -f` self-match.** `pkill -f "port 8091"` matched the ssh command line carrying it,
   killing my own session; later the candidate was simply dead and "phase B" polled an empty
   port. Fixed by launching with `setsid`, redirecting stdio, and verifying liveness from the
   host via `/api/version` before measuring.
2. **Shared cache file.** Both instances used `/tmp/polaris-snap.jpg`, so one could serve frames
   the other had fetched. Fixed with per-instance `--snap-jpg`.
3. **The probe destroyed the state it was measuring.** Opening and closing a stream on :8080 is
   exactly what takes the K-1 II out of live view, so my liveness check turned the thing off and
   the next phase ran against a headers-only source. That is how I got "35 opens vs 4" — a real
   number measuring two different camera states. Fixed by holding one keeper connection for the
   whole run and verifying state through the instance's own meta endpoint, which cannot toggle
   the camera.
4. **A "simultaneous grab vs reader" test that measured nothing.** I started the reader on :8098
   and polled both it and the baseline build. Every reader poll failed with `Connection refused`
   — the process had not started — and the baseline's frame file was stamped 20:29, hours stale,
   so "baseline works" was false too. Both sides of the comparison were broken and I nearly read
   a conclusion off it. Same lesson as #1: verify the thing you are measuring is actually running,
   from outside, before believing any number that comes from it.

`scripts/measure-liveview-churn.py` encodes these fixes and **aborts** rather than reporting a
number when a precondition fails. Its first run correctly aborted both phases.

## Two tests I deleted rather than ship

Both were vacuous — they passed with the bug present, which is the #292/#299 failure mode this
repo has been bitten by twice.

* `test_reader_failure_does_not_starve_the_fallback` — my negative control (re-sharing
  `g_snap_fail_t`) still passed, so it proved nothing. My diagnosis was also wrong: the actual
  mechanism is `snap_refresh_now()` returning early whenever a reader *process exists*, not the
  shared clock. Deleted; the coupling remains unfixed and unfixed-but-known is better than
  fixed-by-a-test-that-does-not-test.
* A `FlakyThenWorkingSource` fixture written for it, removed with the test.

The gates that remain each have a negative control that **fails**:

| gate | negative control result |
| --- | --- |
| `test_reader_is_off_by_default` | flipping the default to 1 → `assert 1 == 0` fails |
| `test_reader_that_gets_no_frames_backs_off_instead_of_reconnecting` | flat interval → `13 stream opens … assert 13 <= 8` fails |
| `test_stream_mode_off_restores_per_poll_reconnect` | asserts ≥2 connections with the knob off, so a no-op kill switch fails |

## Default-off is a decision, not a defeat

`g_snap_stream_mode = 0`, with the reason in the source comment and this file. `test_reader_is_off_by_default`
pins it, so flipping it requires new on-device evidence rather than a greener host suite.

Verified on the head that the shipped build behaves identically to v129: `mode:0, alive:false,
opens:0`, zero :8080 churn over 20 s, and `/api/snapshot` answering byte-for-byte like the
installed build (both `502 18b` with live view off — the pre-existing cold-start behaviour).

## Performance note

The disabled path costs nothing new per accept-loop tick: `snap_stream_supervise()` returns
before `time(NULL)` when the feature is off and no reader exists, and `snap_stream_reap()`
already returns on `pid <= 0`. No mmap is allocated until the feature is enabled.

### #370 latency re-verified against the committed binary

This change touches the accept loop -- the same loop that made `/api/link/send` block for
6140 ms before #370. Re-measured on the head with the committed ARM build deployed alongside
the installed one, requests interleaved so both see the same network and camera state
(25 samples each):

| build | min | median | p95 | max |
| --- | --- | --- | --- | --- |
| installed v129 (`:8090`) | 7.5 ms | 12.9 ms | 25.0 ms | 30.7 ms |
| committed build (`:8099`) | 5.1 ms | 7.2 ms | 8.8 ms | 13.9 ms |

**No regression**; the headline #370 property holds and the tail is tighter. Do not read
"faster" as a win from this change: with the feature off the added code is three early-return
checks, which cannot make anything quicker. The gap is most likely process state (the installed
instance had been running far longer and was serving other traffic), so the honest claim is
*equal or better, within noise* -- not "improved".

## What has to happen before this ships enabled

1. Dump the reader's first 512 bytes on device and diff against a working `liveview_grab()`.
2. Re-measure with `scripts/measure-liveview-churn.py` — it must show `frames_written > 0`
   **and** fewer opens than baseline, with both preconditions green.
3. Only then flip the default, and keep `POLARIS_SNAP_STREAM=0` as the incident escape hatch.
