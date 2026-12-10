# v129 live-view churn on the K-1 II — why my verification missed it (2026-12-09)

Operator report: on v129 the K-1 II screen repeatedly flashes **PCP** and then returns to the normal
menu — "clearly connecting and disconnecting."

This is a defect in what I shipped, and my verification did not test for it. This file records both
the mechanism and exactly where my testing fell short.

## Why my tests could not have caught this

What I actually ran against the head today:

| test | what it proved | what it did NOT look at |
| --- | --- | --- |
| `/api/link/send` latency, 6–9 ms vs 6140 ms | #370 fixed | how many upstream fetches that enabled |
| `--list-all-config`, `--capture-preview`, `--capture-image` on the PC | driver pin is sound | anything on the head |
| AF sweep (inert, no curl) | nothing | — |
| `/api/snapshot/meta` reads | endpoint exists | the effect of `?kick=1` on the body |

Every one of those is a **point test**: send request, read response, assert on the response. None of
them observed the *camera*. I never once looked at the body's screen state, its USB enumeration
history, or pgphoto's session lifetime over time. I verified that httpd answers quickly and then
described that as verification of the release. Answering faster is precisely what increases fetch
rate, so the property I was asserting is the one that produces this symptom.

The specific omission: #370's whole point is to stop blocking, which lets more grabs run. I measured
the latency win and never counted the grabs.

## The mechanism

Every grab opens a fresh MJPEG stream and closes it (`container/astro/polaris-httpd.c:1040`):

```c
snprintf(req, sizeof req,
         "GET /?action=stream HTTP/1.0\r\nHost: %s:%d\r\n"
         "User-Agent: polaris-httpd\r\nAccept: */*\r\nConnection: close\r\n\r\n",
         g_mount_host, g_mjpeg_port);
```

**This request is byte-identical in v128** (`git show 9776613:...` → same `action=stream`, same
`Connection: close`). So the request did not change. What changed is **how often it is issued**.

v128 grabbed inline from `serve_snapshot()` — one grab at a time, serialised by the fact that it
blocked the accept thread for up to 6 s. v129 adds four independent triggers, each of which calls
`snap_start_background()`:

| line | trigger | new in v129? |
| --- | --- | --- |
| 1482 | no cached frame yet | no |
| 1509 | `age >= g_snap_refresh_ahead_sec` (9 s) — speculative refresh-ahead | **yes** |
| 1521 | cached frame is stale, fetch now | changed to background |
| 1529 | `need_after=` caller waiting for a newer frame | **yes** |
| 1616 | `/api/snapshot/meta?kick=1` | **yes — new endpoint** |

Each of those opens and closes a stream. On the K-1 II, opening pgphoto's `:8080` stream puts the
body into live-view (PCP) mode and closing it takes it back out. Repeated open/close therefore looks
like connect/disconnect on the camera screen — which is what the operator is seeing.

## What I measured

**Stream connection churn, 4 Hz sampling, polling `/api/snapshot` once per second:**

```
t=0s     conns=0  httpd=1
t=1.75s  conns=2  httpd=2      <- grab child forked, stream open
t=7.25s  conns=2  httpd=1      <- child exited, stream still counted
t=8.75s  conns=4  httpd=2      <- next grab, TIME_WAIT + new
t=14s    conns=0  httpd=1      <- closed
t=15.5s  conns=2  httpd=2
t=20.5s  conns=0  httpd=1
t=27.25s conns=2  httpd=2
t=32.25s conns=0  httpd=1
```

A full open→close cycle every ~7–9 s, driven purely by one poll per second. `httpd=2` is the grab
child; it appears and disappears with each cycle. This is the churn, and it is caused by my change.

**70 s soak, camera presence sampled every second:** `cam=0183` at every sample — the body never
dropped off the USB bus, and pgphoto's PID stayed 3517 throughout. So this is **not** kernel-level
USB re-enumeration or a pgphoto crash. It is the PTP live-view mode toggling on the body while the
USB device stays present. That matches "flashes PCP then menu" exactly, and rules out a cable/hub
fault.

## What I could NOT verify — stated plainly

- **I did not observe the camera screen.** The flash is the operator's observation. I measured host
  side churn consistent with it; I have not correlated it to the body's display.
- **dmesg is useless here.** `dmesg | grep -ic usb` returns **0** — the ring buffer is entirely full
  of `FAT-fs (mmcblk0p1): error, fat_bmap_cluster: request beyond EOF`, which is the known SD-card
  problem. So I cannot see USB connect/disconnect events at all on this head, and I should have
  noticed that my "no USB events" reading was an absence of evidence, not evidence of absence.
- **No v128 baseline.** I ran the `REFRESH_AHEAD_SEC=0` A/B (below) but never ran v128 itself, so
  "v129 grabs more often than v128" is still an inference from reading the diff, not a measurement.
- **The AF sweep makes this worse and I could not test it.** Every sweep step calls
  `meta_json kick=1` → line 1616 → a stream open/close, then polls `need_after` up to
  `AF_FRESH_WAIT=12` s. With no curl on the head the sweep is inert today, so this is latent, not
  live — but it is the worst case of this mechanism and it is unmeasured.

## A/B test — and it refuted my own hypothesis

I started a second instance on :8091 with `POLARIS_SNAP_REFRESH_AHEAD_SEC=0`, polled it once per
second for 40 s with the identical pattern used against production, and sampled `:8080` at 4 Hz:

```
refresh-ahead ON  (production :8090)   refresh-ahead OFF (:8091)
t=1.75s  conns=2                        t=2s     conns=2
t=8.75s  conns=4                        t=9.25s  conns=4
t=14s    conns=0                        t=14.75s conns=2
t=15.5s  conns=2                        t=19.5s  conns=0
t=20.5s  conns=0                        t=22.25s conns=3
t=27.25s conns=2                        t=28.75s conns=1
t=32.25s conns=0                        t=32.25s conns=4
```

**Disabling refresh-ahead did not stop the churn.** Same ~7 s open/close cadence either way. So my
first explanation — that the speculative refresh-ahead I added is driving it — is wrong, and I would
have shipped a "fix" that changed nothing.

What survives: the churn is real, it is roughly one stream open/close every 7–9 s under one poll per
second, and the body never leaves the USB bus. The trigger that remains standing after the A/B is the
**stale-frame path** (line 1521): with `fresh_sec=18` and a delivered cadence of ~15.1 s, every
poll after expiry asks for a frame, gets refused, and kicks another fetch. That is consistent with
the observed cycle and with `age_ms:215000 fresh:false` on the cached frame right now.

**Confound that must be stated:** both instances share `SNAP_JPG_DEFAULT = "/tmp/polaris-snap.jpg"`
(`:876`). Two servers reading and writing one cache file means the :8091 run was not isolated — it
could see frames the production instance had just written, and vice versa. That makes this A/B
suggestive at best. A clean comparison needs a separate `POLARIS_SNAP_JPG` per instance, or v128 and
v129 run one at a time on the same head.

## What is actually defensible to change now

1. **Stop open/close-per-grab.** Hold one stream and read successive parts instead of reconnecting
   for each frame. This addresses the mechanism directly and is independent of which trigger fires,
   which is exactly what the A/B supports: the rate knob doesn't matter, the connection pattern does.
2. **Do not kick a fetch from `/api/snapshot/meta`.** A metadata read starting an upstream grab is
   wrong regardless of churn, and it is what the AF sweep leans on.
3. **Re-measure with a separate cache file per instance**, and add "stream opens per minute" as a
   tracked metric alongside latency. Do not re-tune `REFRESH_AHEAD_SEC` on the strength of this run.
4. **Get a v128 baseline** before calling any of this a regression; today it is inference.

## The process lesson

I ran point tests on the endpoints I changed, got green results, and reported the release verified.
The failure mode of a change whose purpose is "stop blocking" is *more concurrent work against the
device*, and that is invisible to a test that only measures response time. Verification needs to
watch the thing being driven, not just the driver's replies — and on this head that means sampling
the body's live-view/USB state over minutes, which I did not do until the operator reported it.
