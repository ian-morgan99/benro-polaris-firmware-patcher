# AF sweep scored stale frames — fix and verification (2026-12-07)

Target: K-1 II AF/MF, live view, shutter release. Workstation-only change; **nothing
was built, copied or run on the head.** No flash performed.

## What was wrong

`container/astro/ondisk/autofocus.sh` stepped the focuser (opcode 311), slept
`AF_SETTLE` (0.8 s) and then `GET /api/snapshot`.

That request is answered from `polaris-httpd`'s cache while the cached frame's age is
inside its freshness window (`g_snap_fresh_sec`, default **12 s**). The live-view source
produces one frame every **~5.25 s** on the K-1 II (recorded in
`docs/K1II-SHUTTER-HANDOVER.md`; measured by `scripts/liveview-cadence.py`).

So on most steps the poll returned the **same frame as the step before it** — a frame
fetched *before* that step's nudge landed. Every sample was attributed to the wrong
focus position, the V-curve was noise, and the "best step" the sweep settled on was
wherever stale frames happened to score highest.

Nothing reported this. Every response was `200 image/jpeg` with a valid JPEG. This is
the AF analogue of #368 (a frozen frame indistinguishable from a live one) — same
defect, but here it silently corrupted a measurement instead of a preview.

Second-order: whole-second mtime granularity could not have fixed it. One frame per
~5.25 s inside a 12 s window means a second-granularity "is this newer?" check passes
for a dozen consecutive polls.

## What changed

`container/astro/polaris-httpd.c`
- `snap_frame_mtime_ms()` / `snap_frame_age_ms()` — sub-second frame identity from
  `st_mtim`. Whole-second mtimes also truncate **down**, so `snap_frame_age()` reported
  a frame as up to 999 ms younger than it is, which delays the refresh-ahead trigger.
- `/api/snapshot?need_after=<ms>` — serve only a frame strictly newer than `<ms>`,
  otherwise **503** with `retry_after_ms`. Checked *before* the freshness window, because
  the window says "recent enough to serve", which is true of the frame the caller just
  scored and wants replaced.
- `/api/snapshot/meta[?kick=1]` — the cached frame's `mtime_ms` as JSON, no bytes. Exists
  because the sweep runs on the head where the only client is busybox curl, and reading a
  response header portably from it is not solved here. `kick=1` also starts the fetch.
- Response headers now carry `X-Polaris-Frame-Mtime-Ms` and `X-Polaris-Frame-Age-Msec`.
- New knob `POLARIS_SNAP_RETRY_HINT_MS` (default 1000).
- **Nothing blocks.** The refusal path calls `snap_start_background()` and returns; there
  is no `usleep`/`nanosleep` anywhere in `serve_snapshot()`. This is asserted, not assumed.

`container/astro/ondisk/autofocus.sh`
- Per step: read `mtime_ms` **before** the nudge (which also kicks the upstream fetch, so
  the frame is likely landing while the focuser settles) → nudge → sleep `AF_SETTLE` →
  poll `need_after` until 200 or `AF_FRESH_WAIT` → re-read meta and confirm the frame on
  disk really post-dates it.
- Step 4 matters: an **older** httpd ignores an unknown query parameter and answers 200
  with the cached frame — which would look like success while being the exact staleness
  being removed. The mtime re-check catches that.
- Reports `handshake`, `fresh_frames`, `stale_frames`, `wait_ms`, and per-sample `fresh`.
- Degrades to the pre-handshake path (and says so with `handshake:0`) against a kit
  without the endpoint, rather than failing or pretending.
- New tunables `AF_FRESH_WAIT` (**12 s**), `AF_RETRY_S` (0.5 s), `AF_FRESH_GIVEUP` (3),
  `AF_FRESH_MODE` (0 disables). `AF_FRESH_WAIT` shipped first at 8 s and was raised to 12 s
  after measuring the head: a newer frame takes a median **9.06 s** to arrive, so an 8 s wait
  timed out on every step and the handshake silently did nothing. See "Hardware" below.

`container/astro/webui/app.js`, `app.css`
- Stale samples drawn as hollow amber dots; the read-out shows fresh/stale counts; a pass
  where most steps were scored blind says so instead of claiming "Focused."

`docs/ASTRO.md` — the auto-focus section now states the defect, the handshake and the
tunables.

## Verification — hardware (K-1 II at 192.168.0.1, 2026-12-09)

The head was reachable with a K-1 II loaded, so the offline claims were re-tested against the
real stream. Nothing was installed and the running `polaris-httpd` on :8090 (`astro-v128`,
sha256 `27e49541…`) was never touched: the new build ran as `/tmp/bgfix` on **:8099** with its
own `--astro` dir and `--snap-jpg`, and was killed afterwards.

**Two shipped defaults were wrong, and measurement caught both.**

| knob | shipped | measured reality | corrected |
|---|---|---|---|
| `g_snap_fresh_sec` | 12 s | delivered cadence **15.12 s** | **18 s** |
| `AF_FRESH_WAIT` | 8 s | newer frame arrives in **9.06 s** median | **12 s** |

The first is the more serious: the freshness window closed *before* the next frame landed, so
the poller was refused instead of served — the dead interval #368 is about. The second means
the handshake I built to stop stale scoring would have timed out on every step and quietly
scored stale frames anyway, just with `gave_up:1` attached.

Delivered cadence, preview held open on control code 291, polling `/api/snapshot` every 1 s:
content changed 6 times in 90 s, gaps **15.12 / 15.11 / 15.12 / 14.13 / 15.14 s**. This is
longer than the ~10.3 s recorded earlier at 192.168.68.25 because pgphoto gates rapid fetches —
a second request inside ~2 s returns **403** — so what a poller is *delivered* is slower than
what the source *produces*. Both figures are now in the source comment; the older one was not
deleted.

Freshness window, repeated A/B (two runs each, 60 polls per run). Repeats matter: pgphoto grabs
succeed roughly half the time, and a single run per configuration already misled me once in this
session.

```
fresh=12  run 1: codes={502: 47, 200: 13}   delivered gaps []      <- no frame at all
fresh=12  run 2: codes={502: 14, 200: 46}   p50 cadence 15.11 s
fresh=18  run 1: codes={200: 60}            p50 cadence 14.64 s
fresh=18  run 2: codes={502:  6, 200: 54}   p50 cadence 15.12 s
```

`need_after` handshake latency, 5 trials, no focuser movement:
**9.04 / 9.06 / 9.06 / 9.62 / 9.79 s** (median 9.06 s).

Non-blocking property, `scripts/verify-bg-grab-on-device.py` against the real stream.

**The verifier itself was broken and its first PASS was hollow.** Two defects, both found by
running it on hardware rather than reading it:
- `timeout 3 /tmp/bgfix --nope` — busybox needs `-t`. It failed with "can't execute '3'" and
  returned rc=0, so step 1 reported success while never executing the binary.
- It started with `POLARIS_SNAP_FRESH_SEC=1` and no preview held open, so nothing ever produced
  a frame. Every grab returned 502 in ~10 ms and the snapshot file stayed at its **11-byte** seed.
  The verdict then printed PASS on "orders are not held behind a grab" — but there was never a
  grab in flight to be slow behind. Fast answers from an empty cache are a different claim.

Both fixed: `timeout -t`, preview held open on control code 291 for the whole run, and the verdict
now asserts the snapshot file actually grew past 1 KB and prints **INCONCLUSIVE** rather than PASS
if it did not. Re-run after the fix:

```
preview start ack=state:1;ret:0;
baseline: state 18.3 ms   version 5.8 ms   linksend292 7.9 ms
trial 1: grab=502    9 ms | version=200/12  linksend264=409/14  state=200/15  media=200/17
trial 2: grab=502   11 ms | version=200/13  media=200/16        state=200/17  linksend264=409/19
trial 3: grab=502   13 ms | state=200/12    version=200/13      media=200/17  linksend264=409/19
trial 4: grab=502   12 ms | version=200/13  state=200/14        linksend264=409/16  media=200/19
trial 5: grab=200   28 ms | state=200/14    linksend264=409/15  version=200/17  media=200/19
no zombies
snapshot file after the run: 30540 bytes -> a real grab completed
slowest concurrent probe: linksend264 at 19 ms
PASS: orders and reads are no longer held behind a live-view grab
```

This time a frame really was fetched (trial 5 returned 200, file grew to 30540 bytes), so the
property is exercised rather than assumed. The pre-fix device measurement on this same path was
**6140 ms**, so #370 holds on hardware: **6140 ms → 19 ms**.

Binary that produced these numbers: `arm-linux-gnueabi-gcc 6.3.0`, release flags, sha256
`658006dd…`, deployed by piping over ssh (`scp` is not present on the head; busybox `timeout`
wants `-t`, and `pkill -f /tmp/bgfix` matches the ssh command line itself and kills the session).

**Not done on hardware:** no AF sweep was run — that moves the focuser, and no target was set
up for it. The handshake was measured without any nudge, so it proves a newer frame is obtainable
within `AF_FRESH_WAIT`; it does not prove the V-curve is meaningful.

## Verification — offline

All on the workstation, 127.0.0.1 only. No camera, no rig, no device writes.

New suite `tests/test_af_sweep_scores_fresh_frames.py` (7 tests) runs the **real**
`polaris-httpd` and the **real** `autofocus.sh` against a fake MJPEG source serving a
distinct frame per connection, with `polaris-extract` stubbed to score by payload.

```
7 passed in 32.05s
```

Registered in `tests/run_prerelease_gate.sh`.

### Mutation results (both directions)

| Mutation | Result |
|---|---|
| Revert `autofocus.sh` to HEAD, keep new server | **4 failed**, 2 passed |
| Revert `polaris-httpd.c` to HEAD, keep new sweep | **5 failed**, 1 passed |
| Insert `usleep(3000000)` in the `need_after` refusal | **`test_sweep_polling_does_not_delay_an_order` FAILED** — `/api/link/send` took 2910 ms |

The third row is the one worth noting: an earlier version of that latency test passed
against the sleeping server. It was vacuous, because against an instant source every
`need_after` is satisfied on the first poll and the refusal path — the only place a wait
could be introduced — is never reached. It now runs against a source that cannot produce
new frames, so every step exercises the full polling loop, and it catches the regression.

### Order-latency property

While an AF sweep hammers `/api/snapshot?need_after=`, `POST /api/link/send` (the path
shutter release 264 and AF/MF drive 262 take) stays under 1500 ms. The pre-#370 measured
value on the device was **6140 ms**.

### Compile parity

*Authoritative — the release container, GCC 6.3.0, exact `build-astro.sh` command:* the patched
tree compiles with **zero diagnostics** and links.

```
docker run --rm --entrypoint bash -v $PWD/container:/opt/patcher/container:ro \
       polaris-patcher:latest -c '<embed_webui> && arm-linux-gnueabi-gcc -O2 -std=gnu11 \
       -mfloat-abi=soft -Wall -Wextra -Werror -I/tmp -I/opt/patcher/container/astro \
       polaris-httpd.c polaris-link.c polaris-jog.c polaris-prog.c polaris-astro.c -lm'

arm-linux-gnueabi-gcc (Debian 6.3.0-18) 6.3.0 20170516
embed_webui: 5 asset(s), 258648 -> 77939 bytes (30%) -> /tmp/webui.h
RELEASE-COMPILE OK
ELF 32-bit LSB shared object, ARM, EABI5 ... interpreter /lib/ld-linux.so.3
highest glibc symbol version: GLIBC_2.17   (device has 2.24)
strings: mtime_ms, need_after, retry_after_ms present
```

`st_mtim`, the `%lld` casts and the new endpoints are therefore good on the target that ships,
and the binary will load on the board.

*Secondary — host cross-compile, GCC 13.3.0, same flags:* HEAD and patched both emit **29**
`[-Werror=format-truncation=]`, none inside the changed region (lines 1100-1700). Zero new
warnings. These are not a defect today: `-Wformat-truncation` was added in GCC 7, so the
release's GCC 6.3.0 cannot emit them — which is why releases pass. They are latent and would
break the build if the image ever moves to a newer toolchain. Pre-existing, unrelated to this
change, worth a separate issue.

### Collateral suites

```
tests/test_snapshot_grab_does_not_block_httpd.py      passed
tests/test_snapshot_refuses_stale_frame.py            passed
tests/test_af_harness_verdict.py                      passed
tests/test_pentax_af_regression.py                    passed
tests/test_astro_shutter_node.py                      passed
tests/test_webui_* (3 suites) + audit_astro_controls  18 passed
tests/test_plate_solving_present / wifi_api_contract /
  upload_name_acceptance / version_endpoint / astro_boot_hook   68 passed, 3 skipped
tests/test_verify_published_candidate.py              passed (exec bit intact: 0755)
sh -n and dash -n on autofocus.sh                     clean
node --check app.js                                   clean
```

### Full offline gate

```
./tests/run_prerelease_gate.sh
  === Pre-release gate summary: 23 passed, 0 failed, 6 skipped ===
  GATE: GREEN — OFFLINE-QUALIFIED only (no package/device gates ran).
```

The 6 skips are all prerequisite-gated (`--libgphoto2-src` absent, no candidate build dir for
ARM emulation), not failures. The gate's own closing note is the standing truth: this is **not**
device-qualified or release-qualified; the device install hash check and the physical Benro
Connect / Manual / Bulb regression both remain.

## Same-class defects found, deliberately NOT fixed

The #370 root cause is "a blocking `liveview_grab()` on the single-threaded select() server".
Auditing every remaining call site turned up two more instances of the same class. Neither was
touched: both sit in paths that are device-verified today, and changing a capture or plate-solving
path without hardware to observe it would trade a known-good behaviour for an unverified one.
Recorded here so they are not lost.

1. **`alpaca_cam_capture()` — polaris-httpd.c:1111.** `liveview_grab("/tmp/alpaca-cam.jpg", 8000)`
   inline on the request path, reached from Alpaca `startexposure`. The 8 s budget is shorter
   than pgphoto actually takes: fetching `:8080/?action=snapshot` directly on the head today
   returned a valid 720x480 JPEG in **14.39 / 6.61 / 5.02 / 5.04 s**, and a second request
   inside ~2 s is refused with **403**. So roughly half of these grabs expire, and while one
   expires every other request queues behind it — the same 260x degradation #370 fixed for
   `/api/snapshot`. NINA capturing through this driver would stall the overlay, the shutter path
   and AF/MF drive for up to 8 s per exposure.
   The fix shape is already proven here: serve the cached frame via the background grab instead
   of grabbing inline. **Not exercised on hardware**: reaching it means issuing an Alpaca
   `startexposure`, which fires a real camera exposure, so it was left alone rather than probed.
   Needs a deliberate NINA + camera session to confirm the returned frame is still what the
   client expects.

2. **`polaris-goto-solve.sh:103-108` — post-GOTO plate solve.** `sleep "$SETTLE"` then a direct
   `fetch --url-path "/?action=snapshot"`. This is the *staleness* half of the same bug, and it is
   worse than AF's was: the script never asks whether the frame post-dates the GOTO it just
   performed. If the live-view source is serving a cached or slow-updating frame, the solver
   aligns stars from *before* the slew and reports a pose the mount is not at — silently, because
   the solve succeeds. AF now has `need_after` for exactly this; the solve path has no equivalent.
   Fixing it means routing that fetch through `/api/snapshot?need_after=<ms>` with the pre-GOTO
   mtime, which requires knowing the solve script's real settle/cadence interaction on hardware.

Both are reachable only with a camera attached. Defect 1 was partly confirmed on hardware today
via the pgphoto latencies above, but exercising it end-to-end needs a real exposure; defect 2
was not exercised at all because it drives the mount.

## What this does NOT prove

- ~~**No hardware run.** The K-1 II at 192.168.0.1 answers only its own web server on :8080
  (`501: Not Implemented! / no www-folder configured`) — the astro kit is not reachable there, so
  no measurement against a real focuser or sky was made.~~ **Partly closed.** The head *is*
  reachable at 192.168.0.1 over ssh, and `polaris-httpd` runs there on :8090 — the earlier "not
  reachable" conclusion came from probing only :8080, which is pgphoto's own server and answers
  501 to everything except `/?action=snapshot`. Measurements in the Hardware section above are
  against that live instance's stream. **Still not done:** no AF sweep (it moves the focuser and
  no target was set up), and nothing was installed or flashed.
- ~~The ~5.25 s cadence is taken from existing recorded measurements, not re-measured today.~~
  **Closed.** Re-measured on the head: delivered cadence p50 **15.12 s** (gaps
  15.12/15.11/15.12/14.13/15.14), and `need_after` yields a newer frame in **9.06 s** median.
  The ~5.25 s figure is the *first-frame* latency after the stream opens, not the steady-state
  gap, and using it as if it were the cadence is what made both defaults too small.
- ~~`st_mtim` availability on the ARM target is inferred from `_GNU_SOURCE` + glibc on both
  build targets; it has not been compiled for ARM in this session.~~ **Closed, twice.**

  *Release toolchain (authoritative).* The patched tree was compiled inside `polaris-patcher:latest`
  with the exact command and flags from `build-astro.sh` — `arm-linux-gnueabi-gcc (Debian 6.3.0)`,
  `-O2 -std=gnu11 -mfloat-abi=soft -Wall -Wextra -Werror`, webui embedded first — and it produced
  **`RELEASE-COMPILE OK`** with zero diagnostics. The output is `ELF 32-bit LSB, ARM, EABI5`, and
  its highest glibc symbol version is **GLIBC_2.17**, comfortably inside the board's 2.24, so it
  will load. `mtime_ms`, `need_after` and `retry_after_ms` are present in the binary.

  *Host cross-compile (secondary).* `arm-linux-gnueabi-gcc 13.3.0` with the same flags emits **29**
  `-Werror=format-truncation` diagnostics on HEAD and the same **29** on the patched tree — none
  inside the changed snapshot region (lines 1100-1700). Those are not a defect: `-Wformat-truncation`
  was introduced in GCC 7, so GCC 6.3.0 cannot emit them at all, which is why releases pass. They
  are latent truncation warnings that would break the build if the image ever moves to a newer
  toolchain — pre-existing, unrelated to this change, and worth a separate issue.
- Whether the handshake actually improves *focus quality* is unmeasured — only that each
  step now scores a distinct, post-nudge frame. The V-curve being meaningful still needs
  a real lens and sky.
- ~~`AF_FRESH_WAIT` default (8 s) is one cadence plus slack by construction, not tuned on
  hardware.~~ **Closed.** It was measured and found too small — a newer frame takes 9.06 s median,
  so 8 s timed out on every step. Raised to 12 s. Still unmeasured on hardware: whether 3 is the
  right `AF_FRESH_GIVEUP` for a real sweep, since no sweep was run.
- **`g_snap_refresh_ahead_sec = 9` is now stale-by-inheritance.** Its tuning table (ahead=6 →
  24/45, ahead=9 → 31/45, ahead=0 → 22/45) was measured at `fresh=12`. The window is now 18 s, so
  the lead before expiry is larger than when 9 s was chosen. It was carried forward unchanged and
  is almost certainly not worse, but it has **not** been re-measured at 18 s and should not be
  called optimal until it has.
- ~~A sweep can now take up to `steps × AF_FRESH_WAIT` longer than before when no fresh frame
  arrives; that trade-off has not been judged in the field.~~ **Measured and mitigated.**
  Against a stalled live-view source a 10-step sweep cost **81.3 s** with the wait paid on
  every step. `AF_FRESH_GIVEUP` (default 3 consecutive timeouts, reset by any fresh frame)
  cuts the same sweep to **24.5 s** and reports `gave_up:1`; guarded by
  `test_sweep_gives_up_instead_of_waiting_on_every_step`, which fails on both the flag and
  the wall clock. Note the measurement itself needed care: running both configurations
  against one server gave identical times because the second sweep in a process always hit
  81 s regardless of setting — the fixture, not the fix. One server per configuration is
  required for this comparison.
- Still unmeasured on hardware: whether 8 s is the right wait and 3 the right give-up for a
  real K-1 II cadence. Both are by construction, not tuned.
- ~~No build was produced and nothing was flashed.~~ A device binary **was** produced
  (`polaris-httpd`, ARM EABI5, from the release container) and is at
  `/tmp/armrel/out/polaris-httpd` on the build host. Nothing was flashed, and no full
  `build-astro.sh` release image was assembled — that needs the stock FwPkt mounted at `/in`.
