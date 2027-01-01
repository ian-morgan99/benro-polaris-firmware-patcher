#!/bin/sh
# ============================================================================
#  solve-now.sh -- point the mount, run this, get your true sky position.
#  Runs ON THE DEVICE. One shot, one solve, no daemon, no state machine.
#
#     solve-now.sh                 capture a frame, solve it, print position
#     solve-now.sh --apply         ...and push the result to the mount (530)
#     solve-now.sh --frame F.jpg   solve an existing frame instead of capturing
#     solve-now.sh --focal 400     focal length in mm (default 400)
#
#  Requires LAT/LON for the mount hint:  LAT=35.35199 LON=-119.17208 solve-now.sh
#
#  Capture uses opcode 264 (single shot). It does NOT use the 272 step:1/2/3
#  lapse sequence -- with photoCnt:-1 that is an UNLIMITED timelapse and fired
#  28 unwanted frames during development.
# ============================================================================
set -u
ASTRO=${ASTRO:-/app/astro}
SESSION_FILE=${SESSION_FILE:-/app/sd/polaris-astro/session-id}
# "auto" (the default) means: let polaris-align.sh work the focal out from the
# frame's EXIF, the cached focal, or the range search. A number forces it.
RA_HINT=""; DEC_HINT=""; RADIUS_HINT=""
FOCAL=auto; APPLY=0; FRAME=""; WAIT=${CAPTURE_WAIT:-25}

while [ $# -gt 0 ]; do
  case "$1" in
    --hint) RA_HINT="$2"; DEC_HINT="$3"; RADIUS_HINT="$4"; shift 4;;
    --apply) APPLY=1; shift;;
    --latest) FRAME="LATEST"; shift;;
    --wait) FRAME="WAIT"; shift;;
    --frame) FRAME="$2"; shift 2;;
    --focal) FOCAL="$2"; shift 2;;
    -h|--help) sed -n '2,17p' "$0"; exit 0;;
    *) echo "unknown arg: $1" >&2; exit 2;;
  esac
done

: "${LAT:?set LAT (e.g. LAT=35.35199)}"
: "${LON:?set LON (e.g. LON=-119.17208)}"
export LAT LON

newest_frame() {
    for d in /app/sd/normal /app/sd/starskyStack /app/sd/HDR /app/sd/panorama \
             /app/sd/focusStack /app/sd/sun /app/sd/Lapse/class_*; do
        [ -d "$d" ] && ls -t "$d"/*.jpg "$d"/*.JPG "$d"/*.jpeg "$d"/*.JPEG "$d"/*.[dD][nN][gG] "$d"/*.[pP][eE][fF] "$d"/*.[nN][eE][fF] "$d"/*.[aA][rR][wW] "$d"/*.[cC][rR]2 2>/dev/null | head -1
    done | while IFS= read -r f; do
        [ -n "$f" ] || continue
        epoch=$(date -r "$f" +%s 2>/dev/null || echo 0)
        # FAT timestamps can tie for both outputs of one exposure. BusyBox
        # then lists the DNG first. Prefer only its same-time JPEG sibling.
        case "$f" in
            *.[dD][nN][gG])
                for jpg in "${f%.*}".jpg "${f%.*}".JPG "${f%.*}".jpeg "${f%.*}".JPEG; do
                    if [ "$epoch" != 0 ] && [ -s "$jpg" ] && [ "$(date -r "$jpg" +%s 2>/dev/null)" = "$epoch" ]; then
                        f=$jpg
                        break
                    fi
                done ;;
        esac
        printf "%s %s\n" "$epoch" "$f"
    done | sort -rn | head -1 | cut -d" " -f2-
}

# --latest: solve the newest frame already on disk. --wait: sit until a NEW one
# appears, so YOU trigger the shot in the Benro app and we solve it.
#
# Both exist because astro mode will not accept an externally-initiated capture:
# opcode 264 is ignored outright, and the 272 lapse sequence worked once and was
# then refused while tracking was running. Rather than keep guessing at the
# astro-mode capture opcode, let the app do what it is good at and have the
# solver follow.
if [ "$FRAME" = "LATEST" ]; then
    FRAME=$(newest_frame)
    [ -n "$FRAME" ] || { echo "[solve-now] no frames found" >&2; exit 1; }
    echo "[solve-now] newest frame: $FRAME" >&2
elif [ "$FRAME" = "WAIT" ]; then
    before=$(newest_frame)
    echo "[solve-now] waiting for a new frame -- take a shot in the Benro app" >&2
    i=0
    while [ $i -lt "${WAIT_FOR_FRAME:-300}" ]; do
        sleep 1; i=$((i+1))
        FRAME=$(newest_frame)
        [ -n "$FRAME" ] && [ "$FRAME" != "$before" ] && break
        FRAME=""
    done
    [ -n "$FRAME" ] || { echo "[solve-now] no new frame appeared" >&2; exit 1; }
    sleep 2                      # let the write finish
    echo "[solve-now] got: $FRAME" >&2
elif [ -z "$FRAME" ]; then
    before=$(newest_frame)
    echo "[solve-now] firing one frame..." >&2
    # --listen is NOT optional here. polaris-mount's listen_s defaults to 0, so
    # without it send writes the command and exits without reading a single
    # reply -- the head's answer is never seen. Combined with >/dev/null 2>&1
    # this meant every rejection looked identical to a slow camera: measured on
    # 192.168.68.25 the head answered opcode 264 with state:-1005 while the log
    # said only "no frame appeared in 25s", which sent everyone looking for a
    # timing bug instead of an error code. -1005 is intermittent (the same
    # command succeeded minutes later and produced SP_0041.jpg), so it can only
    # be diagnosed if the reply is recorded when it happens.
    reply=$(mktemp 2>/dev/null || echo /tmp/polaris-264-reply.$$)
    "$ASTRO/polaris-mount" --host 127.0.0.1 send \
        --msg '1&264&2&state:1;bulb:0;c:-1#' --listen 3 >"$reply" 2>&1
    # Only the 264 answer matters; 778/775 battery-and-storage telemetry streams
    # in between and would otherwise be reported as if it were the verdict.
    verdict=$(grep '^264@' "$reply" 2>/dev/null | head -1)
    rm -f "$reply"
    echo "[solve-now] head replied: ${verdict:-<nothing within 3s>}" >&2
    i=0
    while [ $i -lt "$WAIT" ]; do
        sleep 1; i=$((i+1))
        FRAME=$(newest_frame)
        [ -n "$FRAME" ] && [ "$FRAME" != "$before" ] && break
        FRAME=""
    done
    if [ -z "$FRAME" ]; then
        # Distinguish "the head refused" from "the head accepted but nothing
        # arrived": they need completely different fixes and previously printed
        # the same line.
        case "$verdict" in
            *state:-*) echo "[solve-now] head REJECTED the capture: $verdict" >&2 ;;
            *)         echo "[solve-now] no frame appeared in ${WAIT}s (reply: ${verdict:-none})" >&2 ;;
        esac
        exit 1
    fi
    sleep 1     # let the write finish
    echo "[solve-now] frame: $FRAME" >&2
fi

echo "[solve-now] solving with ${SOLVER_BIN:-polaris-solve}..." >&2
[ "$FOCAL" = "auto" ] && FOCAL=""
date -r "$FRAME" +%s > /tmp/polaris-job.frame-epoch 2>/dev/null || \
    date +%s > /tmp/polaris-job.frame-epoch
printf '%s\n' "$FRAME" > /tmp/polaris-job.frame 2>/dev/null
SOL=$(FOCAL_MM="$FOCAL" sh "$ASTRO/polaris-align.sh" "$FRAME" "$FOCAL" "$RA_HINT" "$DEC_HINT" "$RADIUS_HINT") || {
    echo "[solve-now] solver failed" >&2; exit 1; }
echo "$SOL"

echo "$SOL" | grep -q '"solved":true' || { echo "[solve-now] NOT SOLVED" >&2; exit 1; }

# Experimental catalogue results are for inspection only.
[ "${SOLVE_PREVIEW_ONLY:-0}" = 1 ] && exit 0
RA=$(echo "$SOL"  | sed -n 's/.*"ra_deg":\([-0-9.]*\).*/\1/p')
DEC=$(echo "$SOL" | sed -n 's/.*"dec_deg":\([-0-9.]*\).*/\1/p')
SESSION_ID=$(sed -n '1p' "$SESSION_FILE" 2>/dev/null | tr -cd 'A-Za-z0-9._-')
echo "[solve-now] SOLVED  RA=$RA  Dec=$DEC" >&2
mkdir -p /app/sd/polaris-astro 2>/dev/null
TARGET_FILE=${TARGET_FILE:-/app/sd/polaris-astro/target.json}
TARGET_TMP="${TARGET_FILE}.tmp.$$"
printf '{"session_id":"%s","target_ra_deg":%s,"target_dec_deg":%s,"solved_ra_deg":%s,"solved_dec_deg":%s,"updated":"%s"}\n' \
    "$SESSION_ID" "$RA" "$DEC" "$RA" "$DEC" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
    > "$TARGET_TMP" 2>/dev/null && mv "$TARGET_TMP" "$TARGET_FILE" 2>/dev/null || \
    { rm -f "$TARGET_TMP" 2>/dev/null; echo "[solve-now] could not publish target record" >&2; exit 1; }

if [ "$APPLY" = "1" ]; then
    # ------------------------------------------------------------------
    # THE CLOCK, AND THE FRAME'S TIME. Both were missing here.
    #
    # 1. The device runs LOCAL time and reports it as UTC. Applying without
    #    correcting for that is wrong by the whole offset -- seven hours is
    #    about 105 DEGREES of hour angle. This script previously called
    #    `align` with neither --utc nor --clock-offset, so every apply from
    #    the web page would have pushed that error into the mount.
    # 2. RA/Dec is fixed in the sky frame, so converting it needs the time the
    #    SHUTTER OPENED, not the time the apply runs. The sky turns 15.041"
    #    per second; a 25 s solve is 376" of error on its own.
    #
    # If the offset is not known we REFUSE rather than apply a wrong heading.
    # ------------------------------------------------------------------
    TZOFF=""
    [ -r /tmp/polaris-tzoffset ] && \
        TZOFF=$(sed -n 's/^\(-\{0,1\}[0-9][0-9]*\)$/\1/p' /tmp/polaris-tzoffset | head -1)
    if [ -z "$TZOFF" ] && [ -r /app/sd/polaris-astro/site.conf ]; then
        TZOFF=$(sed -n 's/^TZ_OFFSET_SEC=\(-\{0,1\}[0-9][0-9]*\).*/\1/p' \
                /app/sd/polaris-astro/site.conf | head -1)
    fi
    if [ -z "$TZOFF" ]; then
        echo "[solve-now] REFUSING to apply: the clock offset is unknown." >&2
        echo "[solve-now]   The device reports local time as UTC; applying without" >&2
        echo "[solve-now]   correcting that would be wrong by hours of hour angle." >&2
        echo "[solve-now]   Start the autosolve daemon (it resolves the offset from" >&2
        echo "[solve-now]   the app's 782 message) or set TZ_OFFSET_SEC in site.conf." >&2
        exit 4
    fi

    FEPOCH=$(date -r "$FRAME" +%s 2>/dev/null || date +%s)
    AGE=$(( $(date +%s) - FEPOCH ))
    FUTC=$(date -u -d "@$(( FEPOCH + TZOFF ))" "+%Y-%m-%dT%H:%M:%S" 2>/dev/null \
           || date -u -r "$(( FEPOCH + TZOFF ))" "+%Y-%m-%dT%H:%M:%S" 2>/dev/null)
    echo "[solve-now] applying to mount (530) at the frame's time $FUTC (${AGE}s ago)..." >&2
    if [ "$AGE" -gt "${APPLY_MAX_AGE:-600}" ]; then
        echo "[solve-now] REFUSING: that frame is ${AGE}s old. The mount has probably" >&2
        echo "[solve-now]   moved since, so this solution no longer describes where it" >&2
        echo "[solve-now]   points. Take a fresh frame. (APPLY_MAX_AGE overrides.)" >&2
        exit 5
    fi
    "$ASTRO/polaris-mount" --lat "$LAT" --lon "$LON" --utc "$FUTC" align \
        --solved-ra "$RA" --solved-dec "$DEC"
else
    echo "[solve-now] dry run -- pass --apply to push this to the mount" >&2
fi
