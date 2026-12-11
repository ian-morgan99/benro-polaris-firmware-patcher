#!/bin/sh
# polaris-autofocus — sweep the camera's focus and settle at the sharpest point.
#
# Astro autofocus, the kind NINA/Ekos run: step the focuser across a range, score
# each frame by how tight the stars are (median HFR of the brightest stars, from
# polaris-extract --focus-metric), and return to the position that scored best.
#
# Focus is driven RELATIVELY (opcode 311) through the ALREADY-REGISTERED control
# link of the running polaris-httpd — POST /api/link/send — the very link the web
# UI uses. No second connection to the head is opened, and the frames come from
# the same-origin /api/snapshot proxy. The head exposes no focuser read-back, so
# "position" is only a relative step count: the sweep runs ONE direction and the
# return approaches the best step from that SAME direction, taking up the
# focuser's backlash consistently so best focus is reproduced, not missed by slop.
#
# Env in:  HTTP_PORT (required)  ASTRO (dir holding polaris-extract)
#   tunables: AF_STEPS AF_ADJ AF_SETTLE AF_BACKLASH  DOWNSAMPLE
#             AF_FRESH_WAIT (s to wait for a post-nudge frame, default 12)
#             AF_RETRY_S    (poll gap while waiting, default 0.5)
#             AF_FRESH_GIVEUP (consecutive timeouts before stopping the wait, default 3)
#             AF_FRESH_MODE (0 = never use the freshness handshake)
#   files:    AF_JSON (progress, polled by the web UI)
#   test seams: AF_MOUNT (default $ASTRO/polaris-mount)  AF_EXTRACT (default
#               $ASTRO/polaris-extract)  AF_FRAME (frame path)
#               AF_CURL still honoured for host-side tests that stub a client.
#
# Exit 0 on a completed sweep, non-zero if it could not measure a single frame.

PORT="${HTTP_PORT:-8080}"
ASTRO="${ASTRO:-/app/sd/polaris-astro}"
STEPS="${AF_STEPS:-12}"
ADJ="${AF_ADJ:-1}"
SETTLE="${AF_SETTLE:-0.8}"
BACKLASH="${AF_BACKLASH:-3}"
DS="${DOWNSAMPLE:-1}"
JSON="${AF_JSON:-/tmp/polaris-af.json}"
FRAME="${AF_FRAME:-/tmp/polaris-af.jpg}"
CURL="${AF_CURL:-}"
MOUNT="${AF_MOUNT:-$ASTRO/polaris-mount}"
EXTRACT="${AF_EXTRACT:-$ASTRO/polaris-extract}"
BASE="http://127.0.0.1:$PORT"

# --- HTTP client -------------------------------------------------------------
#
# The head has NO curl and NO wget (verified: `find / -name 'curl*'` is empty,
# busybox offers only nc). This script used to shell out to ${AF_CURL:-curl} for
# every request, so on a real head every call returned 127 with empty output: the
# focuser never moved, no frame was ever fetched, and the sweep reported
# handshake:0 -- which reads as "older kit" but actually meant "no client".
# polaris-autoalign.sh already documents the house pattern: "the device has
# neither curl nor wget; polaris-mount does the GET".
#
# So: polaris-mount fetch for GET/POST, with --status-out replacing curl's
# -w '%{http_code}'. AF_CURL is still honoured when set (host tests stub it), and
# curl is used if present. If NONE of them exists, fail fast naming the cause
# instead of running a sweep that moves nothing and scores nothing.
STATUS_FILE="${AF_STATUS_FILE:-/tmp/polaris-af-status.txt}"
http_get() {   # $1 = path+query, $2 = outfile; prints body to stdout if $2 empty
  if [ -n "$CURL" ]; then
    if [ -n "$2" ]; then "$CURL" -s -m 8 -o "$2" "$BASE$1" 2>/dev/null
    else "$CURL" -s -m 5 "$BASE$1" 2>/dev/null; fi
  elif [ -x "$MOUNT" ]; then
    if [ -n "$2" ]; then
      "$MOUNT" --host 127.0.0.1 --port "$PORT" fetch --url-path "$1" --out "$2" >/dev/null 2>&1
    else
      _tmp=$(mktemp 2>/dev/null || echo /tmp/polaris-af-meta.json)
      "$MOUNT" --host 127.0.0.1 --port "$PORT" fetch --url-path "$1" --out "$_tmp" >/dev/null 2>&1
      cat "$_tmp" 2>/dev/null; rm -f "$_tmp"
    fi
  elif command -v curl >/dev/null 2>&1; then
    if [ -n "$2" ]; then curl -s -m 8 -o "$2" "$BASE$1" 2>/dev/null
    else curl -s -m 5 "$BASE$1" 2>/dev/null; fi
  fi
}
http_get_code() {   # $1 = path+query, $2 = outfile; echoes the HTTP status code
  if [ -n "$CURL" ]; then
    "$CURL" -s -m 8 -o "$2" -w '%{http_code}' "$BASE$1" 2>/dev/null
  elif [ -x "$MOUNT" ]; then
    "$MOUNT" --host 127.0.0.1 --port "$PORT" fetch --url-path "$1" --out "$2" \
      --status-out "$STATUS_FILE" >/dev/null 2>&1
    cat "$STATUS_FILE" 2>/dev/null
  elif command -v curl >/dev/null 2>&1; then
    curl -s -m 8 -o "$2" -w '%{http_code}' "$BASE$1" 2>/dev/null
  fi
}
http_post() {   # $1 = path, $2 = form body
  if [ -n "$CURL" ]; then
    "$CURL" -s -m 5 -o /dev/null -X POST "$BASE$1" --data "$2" 2>/dev/null
  elif [ -x "$MOUNT" ]; then
    "$MOUNT" --host 127.0.0.1 --port "$PORT" fetch --method POST --data "$2" \
      --url-path "$1" --out /dev/null >/dev/null 2>&1
  elif command -v curl >/dev/null 2>&1; then
    curl -s -m 5 -o /dev/null -X POST "$BASE$1" --data "$2" 2>/dev/null
  fi
}
# Fail fast if there is no way to talk HTTP at all. A sweep that cannot reach
# httpd must say so, not run six sleeps and report a focus position.
if [ -z "$CURL" ] && [ ! -x "$MOUNT" ] && ! command -v curl >/dev/null 2>&1; then
  printf '{"state":"failed","error":"no HTTP client on this head (no curl, no wget, no %s); autofocus cannot run","handshake":0,"gave_up":0,"fresh_frames":0,"stale_frames":0,"wait_ms":0,"samples":[]}\n' "$MOUNT" > "$JSON"
  echo "autofocus: no HTTP client available (looked for AF_CURL, $MOUNT, curl)" >&2
  exit 2
fi

# How long to wait, per step, for a frame taken AFTER the nudge, and the gap between
# polls. Both are tunables because the cadence is a property of the attached body, not
# of this script.
#
# How long to wait for a frame that post-dates the nudge. Sized on measured hardware
# behaviour, not guessed: with preview held open on a K-1 II at 192.168.0.1, asking
# /api/snapshot?need_after=<mtime_ms> and polling every 0.5 s took 9.04/9.06/9.06/9.62/
# 9.79 s to yield a genuinely newer frame (median 9.06 s). The previous default of 8 s
# was SHORTER than that, so every step timed out, fell back to the cached frame, and
# scored a stale one -- the exact bug this handshake exists to prevent, just reported
# instead of hidden. 12 s clears the observed maximum with margin.
FRESH_WAIT="${AF_FRESH_WAIT:-12}"
RETRY_S="${AF_RETRY_S:-0.5}"
# Stop waiting for a fresh frame after this many CONSECUTIVE timeouts, and finish the
# sweep on cached frames. Without it a head with live view off, or a body whose cadence
# is longer than AF_FRESH_WAIT, pays the full wait on EVERY step: 12 steps x 12 s is ~144 s
# of polling that can never produce anything, on top of the sweep's own work. Measured on
# a stalled source, a 10-step sweep goes from 81 s to 25 s with the default of 3 (that
# measurement used AF_FRESH_WAIT=8; at the corrected 12 s default the saving is larger).
# A fresh frame resets the counter, so a source that is merely slow is never abandoned.
# Once abandoned it stays abandoned for the rest of the sweep -- re-probing per step would
# reintroduce the cost this exists to remove, and a sweep is short enough that preview
# being switched on mid-sweep is not worth another wait. Giving up is reported in the JSON
# ("gave_up":1) rather than hidden.
FRESH_GIVEUP="${AF_FRESH_GIVEUP:-3}"
# AF_FRESH_MODE=0 forces the pre-handshake behaviour (score whatever is cached). It
# is also what an older kit effectively runs: if /api/snapshot/meta does not exist,
# the sweep degrades to the old path and says so in its JSON ("handshake":0) rather
# than failing or pretending.
FRESH_MODE="${AF_FRESH_MODE:-1}"

focus() {   # $1 = signed adj; nudge the focuser through the http link
  http_post "/api/link/send" "cmd=311&args=mode:1;adj:$1;"
}
snap() {    # grab one same-origin frame, no freshness requirement
  http_get "/api/snapshot" "$FRAME"
}
score_of() { echo "$1" | sed -n 's/.*score=\([0-9][0-9.]*\).*/\1/p'; }
hfr_of()   { echo "$1" | sed -n 's/.*hfr=\(-*[0-9][0-9.]*\).*/\1/p'; }

# --- frame freshness handshake ------------------------------------------------
#
# WHY THIS EXISTS. The loop used to be: focus +ADJ; sleep $SETTLE (0.8 s); GET
# /api/snapshot. That GET is answered from polaris-httpd's cache while the cached
# frame is inside its freshness window, and the K-1 II delivers one preview frame
# every ~15.1 s (measured on 192.168.0.1 with preview held open; scripts/
# liveview-cadence.py). So on most steps the poll returned the SAME frame as the step
# before it — a frame fetched BEFORE the nudge landed. Every sample was attributed to
# the wrong focus position, the V-curve was noise, and the best step the sweep settled
# on was wherever the stale frames happened to score highest. Nothing said so: each
# response was 200 with a valid JPEG.
#
# The handshake is in milliseconds because whole seconds cannot distinguish two
# frames here at all: one frame per ~15 s inside an 18 s window means a second-
# granularity check passes for fifteen consecutive polls.
#
#   1. GET /api/snapshot/meta?kick=1 -> mtime_ms of the cached frame, and start the
#      background refresh now so the fetch is underway while the focuser moves.
#   2. Nudge, then sleep AF_SETTLE (mechanical settling — unchanged).
#   3. GET /api/snapshot?need_after=<mtime_ms> until it answers 200 or AF_FRESH_WAIT
#      expires. need_after is answered from disk and never blocks the accept thread,
#      so waiting for a fresh frame cannot delay a shutter release (264) or an AF/MF
#      drive (262).
#   4. Re-read meta and confirm the frame on disk really post-dates $3's argument.
#
# Step 4 is not paranoia: an OLDER httpd ignores an unknown query parameter and
# answers 200 with the cached frame, which would look like success while being the
# exact staleness this removes. The mtime check catches that case too.

meta_json() {   # $1 = extra query string (may be empty)
  http_get "/api/snapshot/meta${1:+?$1}" ""
}
meta_mtime_of() { echo "$1" | sed -n 's/.*"mtime_ms":\(-\?[0-9][0-9]*\).*/\1/p'; }

# GOT_MS = mtime_ms of the frame left in $FRAME by grab_newer, or -1 if unknown.
GOT_MS="-1"

# Grab a frame strictly newer than $1 (empty $1 = no requirement). Returns 0 when a
# qualifying frame was written, 1 when it timed out and fell back to the cache.
grab_newer() {
  want="$1"; waited=0; code=""; got=""
  while :; do
    # The status code is load-bearing: a refusal is 503 and a missing frame is 502;
    # treating either as a frame would score garbage. polaris-mount fetch reports it
    # via --status-out (curl's -w '%{http_code}' equivalent).
    code=$(http_get_code "/api/snapshot?need_after=$want" "$FRAME")
    if [ "$code" = "200" ] && [ -s "$FRAME" ]; then
      if [ -z "$want" ]; then GOT_MS="-1"; return 0; fi
      got=$(meta_mtime_of "$(meta_json "")")
      if [ -n "$got" ] && awk "BEGIN{exit !($got > $want)}"; then GOT_MS="$got"; return 0; fi
    fi
    if awk "BEGIN{exit !($waited >= $FRESH_WAIT)}"; then break; fi
    sleep "$RETRY_S"
    waited=$(awk "BEGIN{printf \"%.2f\", $waited + $RETRY_S}")
  done
  # Timed out. Fall back to the cached frame: a measured-but-stale sample beats no
  # sample, and it is recorded as stale in the JSON so the user can see the sweep ran
  # blind rather than being told it found best focus.
  snap
  [ -s "$FRAME" ] || return 1
  got=$(meta_mtime_of "$(meta_json "")")
  if [ -n "$got" ]; then GOT_MS="$got"; else GOT_MS="-1"; fi
  return 1
}

# Does the running httpd speak the handshake? One probe for the whole sweep, so an
# older kit is not polled per step for an endpoint it has never heard of. The probe
# looks for the FIELD, not a plausible value: with no frame on disk yet meta returns
# "mtime_ms":-1, which still proves the endpoint exists.
FRESH_OK=0
if [ "$FRESH_MODE" = "1" ]; then
  case "$(meta_json kick=1)" in *'"mtime_ms"'*) FRESH_OK=1 ;; esac
fi

# --- take up backlash at the near end, then sweep outward ---
i=0; while [ "$i" -lt "$BACKLASH" ]; do focus "-$ADJ"; i=$((i+1)); done
[ "$SETTLE" != "0" ] && sleep "$SETTLE"

best="-1"; beststep=0; besthfr="null"; samples=""; measured=0; step=0
fresh_n=0; stale_n=0; wait_total="0"
miss=0; gave_up=0
while [ "$step" -lt "$STEPS" ]; do
  # Kick the fetch BEFORE the nudge. The frame we want is one taken after the lens
  # moved, so starting the upstream fetch now means it is likely already landing while
  # the focuser settles. snap_start_background() keeps at most one child alive, so this
  # cannot pile grabs onto pgphoto's loader gate.
  prev=""
  [ "$FRESH_OK" = "1" ] && [ "$gave_up" = "0" ] && prev=$(meta_mtime_of "$(meta_json kick=1)")

  focus "$ADJ"
  [ "$SETTLE" != "0" ] && sleep "$SETTLE"

  t0=$(awk '{print $1}' /proc/uptime 2>/dev/null || echo 0)
  ok=0
  if grab_newer "$prev"; then ok=1; fi
  # Track consecutive misses so the wait can be abandoned once it is clearly futile.
  # A fresh frame resets the counter, so a source that is merely slow keeps waiting.
  #
  # NOT gated on $prev being set. It used to be, which meant that when no frame ever
  # arrived (prev empty because the probe found nothing) miss never incremented and
  # gave_up stayed 0 forever -- every step burned the full AF_FRESH_WAIT, which is
  # precisely the situation the giveup exists for. Measured on the head: wait_ms
  # climbed 12390/24790/37180/49590/61990/74380 with gave_up=0. A step that did not
  # produce a frame newer than the pre-nudge one is a miss whether or not we managed
  # to read that pre-nudge mtime.
  if [ "$ok" = "1" ] && [ -n "$prev" ] && [ "$GOT_MS" != "-1" ] &&
     awk "BEGIN{exit !($GOT_MS > $prev)}"; then
    miss=0
  else
    miss=$((miss+1))
    if [ "$miss" -ge "$FRESH_GIVEUP" ]; then gave_up=1; fi
  fi
  t1=$(awk '{print $1}' /proc/uptime 2>/dev/null || echo 0)
  wait_total=$(awk "BEGIN{printf \"%.2f\", $wait_total + ($t1 - $t0)}")

  # A sample counts as fresh only if it post-dates the pre-nudge frame. With no
  # handshake (prev empty) or after a timeout it is stale by definition, and that is
  # reported rather than hidden.
  isfresh=0
  if [ "$ok" = "1" ] && [ -n "$prev" ] && [ "$GOT_MS" != "-1" ]; then
    awk "BEGIN{exit !($GOT_MS > $prev)}" && isfresh=1
  fi
  if [ "$isfresh" = "1" ]; then fresh_n=$((fresh_n+1)); else stale_n=$((stale_n+1)); fi

  line=""
  if [ -s "$FRAME" ]; then line=$("$EXTRACT" --jpeg "$FRAME" --downsample "$DS" --sigma 4 --focus-metric 2>/dev/null); fi
  sc=$(score_of "$line"); hf=$(hfr_of "$line")
  [ -z "$sc" ] && sc=0
  [ -z "$hf" ] && hf="null"
  [ "$sc" != "0" ] && measured=$((measured+1))
  samples="$samples{\"step\":$step,\"score\":$sc,\"hfr\":$hf,\"fresh\":$isfresh},"
  if awk "BEGIN{exit !($sc > $best)}"; then best="$sc"; beststep="$step"; besthfr="$hf"; fi
  step=$((step+1))
  printf '{"state":"running","step":%d,"steps":%d,"best":{"step":%d,"score":%s,"hfr":%s},"handshake":%d,"gave_up":%d,"fresh_frames":%d,"stale_frames":%d,"wait_ms":%s,"samples":[%s]}\n' \
    "$step" "$STEPS" "$beststep" "$best" "$besthfr" "$FRESH_OK" "$gave_up" "$fresh_n" "$stale_n" \
    "$(awk "BEGIN{printf \"%.0f\", $wait_total * 1000}")" "${samples%,}" > "$JSON"
done

# --- return to best focus, approaching from the SWEEP direction (take up backlash) ---
# After the loop the focuser sits at the far end (STEPS forward nudges from start).
# Best focus is at forward-position (beststep+1). Move near past it by BACKLASH,
# then forward BACKLASH, so the final motion is outward — matching how the winning
# frame was measured. Net displacement = -(STEPS-1-beststep).
back=$(( (STEPS - 1 - beststep) + BACKLASH ))
i=0; while [ "$i" -lt "$back" ]; do focus "-$ADJ"; i=$((i+1)); done
[ "$SETTLE" != "0" ] && sleep "$SETTLE"
i=0; while [ "$i" -lt "$BACKLASH" ]; do focus "$ADJ"; i=$((i+1)); done

WAIT_MS=$(awk "BEGIN{printf \"%.0f\", $wait_total * 1000}")
if [ "$measured" -eq 0 ]; then
  printf '{"state":"failed","step":%d,"steps":%d,"error":"no live-view frame could be scored — turn preview on","best":{"step":0,"score":0,"hfr":null},"handshake":%d,"gave_up":%d,"fresh_frames":%d,"stale_frames":%d,"wait_ms":%s,"samples":[%s]}\n' \
    "$STEPS" "$STEPS" "$FRESH_OK" "$gave_up" "$fresh_n" "$stale_n" "$WAIT_MS" "${samples%,}" > "$JSON"
  exit 1
fi
printf '{"state":"done","step":%d,"steps":%d,"best":{"step":%d,"score":%s,"hfr":%s},"handshake":%d,"gave_up":%d,"fresh_frames":%d,"stale_frames":%d,"wait_ms":%s,"samples":[%s]}\n' \
  "$STEPS" "$STEPS" "$beststep" "$best" "$besthfr" "$FRESH_OK" "$gave_up" "$fresh_n" "$stale_n" \
  "$WAIT_MS" "${samples%,}" > "$JSON"
exit 0
