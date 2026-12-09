# v129 on-device verification (6.0.0.54.129, rig 192.168.0.1, K-1 II 25fb:0183)

Run 2026-12-09 immediately after flashing `astro-v129-af-fresh-frame-20261209`.
Everything below was measured against the installed build on :8090.

> **SUPERSEDED ON THE AF SECTION — read `v129-af-sweep-inert-no-curl-20261209.md` first.**
> A later sweep proved `autofocus.sh` cannot make any HTTP call on this head: it drives every
> request through `$CURL` (`${AF_CURL:-curl}`) and there is no `curl` on the device, none in the
> kit, and no busybox applet for it. The focuser never moved and no frame was ever fetched, so
> the sweep JSON is not evidence about the freshness handshake in either direction. The #370
> latency results below stand — they were taken over HTTP from the host, which does have a client.

## Install proof (not taken from the installer's own word)

| check | value |
| --- | --- |
| `/app/FwVer` | `FwVer:6.0.0.54.129;date:2026.12.09;` |
| uptime before → after | 27160 s → 18 s (a real NAND reflash, not a no-op) |
| `sha256 /app/astro/polaris-httpd` | `658006dd481897f407f3bbb0c08472ff7308e1b4315849b45bb927ebeab45795` |
| kit status | `installed-verified`, `kit_build_id=astro-v129-af-fresh-frame-20261209` |
| `INSTALLED BUILD IDENTITY` | PASS |

The httpd digest matches the binary produced by my own cross-compile of the same tree, so the
flashed kit is the code that was reviewed, not something else.

## #370 — grabs no longer block the accept thread: VERIFIED PASS

The earlier verifier run reported a PASS that was hollow and was discarded: it used a
`/api/preview` route that does not exist (404) and an order POST that threw, so no grab was ever
in flight and the low latencies proved nothing. This test asserts a grab is actually running
before judging latency.

Counting `polaris-httpd` processes on the device proves the child model works:

```
httpd processes before grab : 1
httpd processes during grabs: 2      <- a real background grab child
httpd processes after       : 2
```

With that child in flight, timing every other endpoint concurrently:

| endpoint | min ms | max ms |
| --- | --- | --- |
| `/api/state` | 5 | 7 |
| `/api/version` | 5 | 6 |
| `/api/media/list` | 6 | 8 |
| `/api/keepwifi` | 10 | 20 |
| `POST /api/link/send` (an order) | 6 | 9 |

Slowest request while a grab was in flight: **20 ms**.

Before the change, on this same device with a K-1 II attached, the identical measurements were
6141 ms for `/api/state`, `/api/version` and `/api/media/list` and **6140 ms for
`POST /api/link/send`** — which is how shutter release (264) and AF/MF drive (262) leave the
process, so one overlay image polling once a second could delay a shutter press by the whole
6 s `SO_RCVTIMEO`. That is now 9 ms.

## #402 — freshness handshake: endpoints correct, frame delivery NOT verified

Working as designed on the installed build:

```
GET /api/snapshot/meta
{"ok":false,"mtime_ms":-1,"age_ms":-1,"fresh":false,"fresh_sec":18,"retry_after_ms":1000}

GET /api/snapshot?need_after=<future>   -> 503 (refuses to serve a stale frame)
```

`fresh_sec:18` confirms the new default is live, and `need_after` correctly refuses rather than
silently serving a cached frame — which is precisely the #402 failure mode.

**But no frame was delivered during this session**, so the part that actually matters is still
unverified. Over 80 s with live view open (`291@state:1;ret:0`) the snapshot file never appeared
and `mtime_ms` stayed `-1`. Probing the upstream directly shows why it is environmental:

```
nc 127.0.0.1 8080  (GET /?action=stream)  -> connection accepted, 0 bytes in 5 s
```

The MJPEG upstream is listening but the camera is not producing frames right now. On v128 the
same rig did deliver a frame (`/tmp/polaris-snap.jpg` grew to 30540 bytes), so this is camera
state, not a regression — `liveview_grab()`'s fetch path was not modified by this release, only
the place it is called from.

Consequently the headline unknown of this release is **still open**: whether the V-curve is now
meaningful and autofocus actually improved. That needs a real AF sweep against a target with
live view actually delivering frames, reading `fresh_frames` vs `stale_frames` in the sweep JSON.

## Not verified (unchanged from the release's own known_limits)

- No AF sweep run; `AF_FRESH_GIVEUP=3` untested against a real sweep.
- `g_snap_refresh_ahead_sec=9` not re-measured at the new 18 s window.
- Physical Benro Connect / Manual / Bulb regression not performed.
- `ptp2.so` differs from v128's by one `__LINE__` constant — see
  `v129-ptp2-text-one-byte-diff-20261209.md`, which also corrects the change summary's claim
  that a comment-only delta cannot alter compiled output.
