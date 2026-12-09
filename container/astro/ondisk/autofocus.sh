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
#   test seams: AF_CURL (default curl)  AF_EXTRACT (default $ASTRO/polaris-extract)
#               AF_FRAME (frame path)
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
CURL="${AF_CURL:-curl}"
EXTRACT="${AF_EXTRACT:-$ASTRO/polaris-extract}"
BASE="http://127.0.0.1:$PORT"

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
  "$CURL" -s -m 5 -o /dev/null -X POST "$BASE/api/link/send" \
    --data "cmd=311&args=mode:1;adj:$1;" 2>/dev/null
}
snap() {    # grab one same-origin frame, no freshness requirement
  "$CURL" -s -m 8 -o "$FRAME" "$BASE/api/snapshot" 2>/dev/null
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
  "$CURL" -s -m 5 "$BASE/api/snapshot/meta${1:+?$1}" 2>/dev/null
}
meta_mtime_of() { echo "$1" | sed -n 's/.*"mtime_ms":\(-\?[0-9][0-9]*\).*/\1/p'; }

# GOT_MS = mtime_ms of the frame left in $FRAME by grab_newer, or -1 if unknown.
GOT_MS="-1"

# Grab a frame strictly newer than $1 (empty $1 = no requirement). Returns 0 when a
# qualifying frame was written, 1 when it timed out and fell back to the cache.
grab_newer() {
  want="$1"; waited=0; code=""; got=""
  while :; do
    # -w '%{http_code}' is supported by this device's busybox curl (used the same way
    # in docs/POLARIS-AP-HOSTAPD-EMPTY-RECOVERY.md:124). Needed because a refusal is
    # 503 and a missing frame is 502; treating either as a frame would score garbage.
    code=$("$CURL" -s -m 8 -o "$FRAME" -w '%{http_code}' \
           "$BASE/api/snapshot?need_after=$want" 2>/dev/null)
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
  if [ -n "$prev" ]; then
    if [ "$ok" = "1" ] && [ "$GOT_MS" != "-1" ] && awk "BEGIN{exit !($GOT_MS > $prev)}"; then
      miss=0
    else
      miss=$((miss+1))
      if [ "$miss" -ge "$FRESH_GIVEUP" ]; then gave_up=1; fi
    fi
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
