# v129: the AF sweep is inert on this head — autofocus.sh has no HTTP client

**Corrects** `v129-ondevice-verification-20261209.md` and my own statement that "a real AF sweep
ran". A sweep ran, but it moved nothing and measured nothing. The JSON it produced is not
evidence about the freshness handshake at all.

## The finding

`container/astro/ondisk/autofocus.sh` performs every one of its four network operations through
`$CURL`, defaulting to `curl`:

```sh
CURL="${AF_CURL:-curl}"
focus() { "$CURL" -s -m 5 -o /dev/null -X POST "$BASE/api/link/send" --data "cmd=311&args=mode:1;adj:$1;" }
snap()  { "$CURL" -s -m 8 -o "$FRAME" "$BASE/api/snapshot" }
meta_json() { "$CURL" -s -m 5 "$BASE/api/snapshot/meta${1:+?$1}" }
grab_newer() { code=$("$CURL" -s -m 8 -o "$FRAME" -w '%{http_code}' "$BASE/api/snapshot?need_after=$want") }
```

**There is no `curl` on the head.** Not in `$PATH`, not anywhere on the filesystem, and not as a
busybox applet:

```
$ which curl                      -> (nothing)
$ find / -name curl -type f       -> (nothing)
$ busybox --list | grep -E '^(curl|wget|nc)$'  -> nc        # only nc
$ which wget                      -> (nothing)
```

The kit does not ship one either — `find` over `stage2-ondisk/` and `astro-bundle/` for `curl*`
returns nothing. Reproducing the script's exact calls on the device:

```
focus() call  -> focus_rc=127        # command not found
meta probe    -> meta_out=[]         # empty, silently
```

So during the sweep the focuser **never moved**, no frame was ever fetched, and `/tmp/polaris-af.jpg`
was never created. The 6 "steps" were 6 sleeps.

## This is not a v129 regression

v128's `autofocus.sh` used the identical client:

```
$ git show 9776613:container/astro/ondisk/autofocus.sh | grep CURL=
CURL="${AF_CURL:-curl}"
```

`AF_CURL` is set nowhere outside the test suite, so nothing ever overrode the default. Autofocus
via the Astro AF card has therefore never worked on a head without curl, and this head never had
one. The freshness handshake I shipped is untestable on this hardware by construction.

## How I shipped it anyway — the repo already knew

**This codebase documented the constraint six weeks before I wrote the code that ignores it.**
`container/astro/ondisk/polaris-autoalign.sh:121`:

```sh
# the device has neither curl nor wget; polaris-mount does the GET
"$ASTRO/polaris-mount" --host ... fetch --url-path ... --out "$out"
```

Introduced in `7cca8f1b`, 2026-10-26. There is an established house pattern for HTTP on the head:
`polaris-mount ... fetch`. I did not search for it, and instead wrote the opposite into
`polaris-httpd.c` as a factual claim:

```
 * autofocus.sh runs on the head, where the only HTTP client is busybox curl.
```

That sentence was false when I wrote it (commit `37c98e39`, 2026-12-09) and it is the premise the
whole design rests on — the `/api/snapshot/meta` endpoint exists specifically because I believed a
header-parsing client was available. Corrected in place to state what is actually on the head.

**And the test suite could not have caught it.** `tests/test_af_sweep_scores_fresh_frames.py:114`
sets `"AF_CURL": "curl"` and runs the sweep under `/bin/sh` **on the build host**, which has
`/usr/bin/curl`. The test exercises the handshake logic against a client that exists on the host
and does not exist on the target. It passes for exactly the reason the device fails: it is not
testing the target's environment. A test that asserts behaviour through an injected client must
also assert that the default client resolves on the deployment target, or the seam silently
becomes a fiction.

The lesson is not "AF is broken" — it is that I reasoned about the target from assumptions instead
of searching the repo, which already contained the answer, and then wrote the assumption into a
comment where it would mislead the next reader.

## Two real defects in my own v129 code, found only by running it

**1. `handshake:0` misattributes the cause.** The probe tests for the *field* rather than a value,
which is right — but it tests the *output of `$CURL`*. When the client binary is missing the output
is empty, and the script concludes the endpoint does not exist:

```sh
case "$(meta_json kick=1)" in *'"mtime_ms"'*) FRESH_OK=1 ;; esac
```

`/api/snapshot/meta` demonstrably exists and works — I read it from the host throughout this
session. The sweep reported `handshake:0`, i.e. "older kit, no handshake", when the truth is
"no HTTP client". A missing binary and a missing endpoint are indistinguishable in that output.

**2. `AF_FRESH_GIVEUP` never fires, so the wall-clock bound I added does not exist.** The miss
counter is gated on `prev` being set, and `prev` is only set when the probe succeeds:

```sh
[ "$FRESH_OK" = "1" ] && [ "$gave_up" = "0" ] && prev=$(meta_mtime_of "$(meta_json kick=1)")
...
if [ -n "$prev" ]; then
  if [ "$ok" = "1" ] && ... ; then miss=0; else miss=$((miss+1)); [ "$miss" -ge "$FRESH_GIVEUP" ] && gave_up=1; fi
fi
```

When no frame ever arrives, `prev` stays empty, `miss` never increments, and `gave_up` stays 0
forever. Every step then burns the full `AF_FRESH_WAIT`. Measured in the sweep:

```
step 1 wait_ms=12390   step 4 wait_ms=49590
step 2 wait_ms=24790   step 5 wait_ms=61990
step 3 wait_ms=37180   step 6 wait_ms=74380   gave_up=0
```

6 steps x ~12.4 s = 74.4 s with `gave_up=0`. The giveup exists precisely to stop a 12-step sweep
stalling ~144 s when live view is off; it cannot trigger in exactly the situation it was written
for. Raising `AF_FRESH_WAIT` from 8 to 12 made this dead path *slower*, not safer.

**3. The user-facing diagnosis is wrong.** The sweep ends with:

```json
{"state":"failed","error":"no live-view frame could be scored — turn preview on",
 "handshake":0,"fresh_frames":0,"stale_frames":6,"gave_up":0,"wait_ms":74380}
```

Preview *was* on (`291@state:1;ret:0`). Telling the user to turn it on sends them chasing the
wrong thing while the actual cause — no HTTP client in the kit — is never named.

## Why the operator still saw autofocus improve

Their report ("value setting, autofocus seem to work in 129 than 128") is consistent with #370
rather than with the AF card, and #370 is independently verified:

- Value sets go through `POST /api/link/send`, which before this release queued behind an inline
  grab for the full 6 s `SO_RCVTIMEO`. Measured now: **6–9 ms** while a grab child is in flight.
- `/api/prog/focus` (the focus-shift program, and the webui's manual nudge path via `send(311,...)`)
  is implemented directly in `polaris-httpd.c` — it needs no `curl`, so it works, and it benefits
  from the same fix.

So the improvement is real and is the #370 fix landing on paths that actually run. It is not the
freshness handshake, which has never executed on this head.

## What must change before AF can be claimed at all

1. Give `autofocus.sh` a client that exists. Either ship a static `curl` in the kit, or drive
   HTTP through busybox `nc`, which is present. Until then the AF card cannot function on any
   head without curl.
2. Distinguish "no client" from "no endpoint". If `$CURL` is not executable, fail fast with that
   message instead of reporting `handshake:0`.
3. Fix the giveup gate so it counts steps where no fresh frame arrived regardless of whether `prev`
   was obtained, and bound total sweep wall clock independently.
4. Correct the failure text to name the real cause.

Until 1 is done, no claim about AF sweep quality — on any body — can be substantiated on this rig.
