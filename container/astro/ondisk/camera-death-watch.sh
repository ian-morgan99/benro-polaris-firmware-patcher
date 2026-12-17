#!/bin/sh
# ===========================================================================
#  camera-death-watch.sh -- flight recorder for "the camera battery died and
#  the mount drove itself somewhere bad".
#
#  THE PROBLEM: when the camera dies mid-session the Polaris moves its motors
#  into a bad position. To fix that we need to know what it did and why, and
#  the event is unpredictable -- it happens when a battery happens to run out.
#  So this runs continuously and cheaply, and when the camera goes away it
#  writes a self-contained dossier.
#
#  WHY A ROLLING BUFFER: /app/Mlog.txt is TRUNCATED by the device, repeatedly
#  and without warning -- found at 0 bytes minutes after holding thousands of
#  lines. Reading it after the fact gets you nothing. polaris-logwatch follows
#  it at 20 ms and is truncation-safe, so we keep our own copy and can look
#  BACKWARDS from the moment of failure.
#
#  Captures nothing but local state: log, dmesg, process table, USB tree. It
#  opens no connection to the mount, so it cannot influence what it records.
# ===========================================================================
ASTRO=${ASTRO:-/app/astro}
DIR=${CAMERA_WATCH_DIR:-/app/sd/polaris-astro}
ROLL="$DIR/camera-roll.log"          # rolling copy of the device log
STATE="$DIR/camera-death-state"
KEEP_LINES=${CAMERA_ROLL_LINES:-4000}
POST_SECONDS=${CAMERA_POST_SECONDS:-180}

mkdir -p "$DIR" || exit 1

# 1. rolling copy of everything the device logs
[ -x "$ASTRO/polaris-logwatch" ] || { echo "missing polaris-logwatch" >&2; exit 2; }
"$ASTRO/polaris-logwatch" --out "$ROLL" --keep-lines "$KEEP_LINES" &
LW=$!
POST_PID=
cleanup() {
    kill "$LW" ${POST_PID:+"$POST_PID"} 2>/dev/null || :
    wait "$LW" 2>/dev/null || :
    if [ -n "$POST_PID" ]; then wait "$POST_PID" 2>/dev/null || :; fi
}
trap cleanup EXIT
trap 'exit 0' INT TERM

usb_snapshot() {
    for d in /sys/bus/usb/devices/*/; do
        [ -r "$d/idVendor" ] || continue
        printf '    %s %s:%s %s\n' "$(basename "$d")" \
            "$(cat "$d/idVendor" 2>/dev/null)" "$(cat "$d/idProduct" 2>/dev/null)" \
            "$(cat "$d/product" 2>/dev/null)"
    done
}

# "The camera is attached" signal -- more reliable than parsing log text.
#
# This was `= "04a9"`, Canon only, which silently disabled the whole flight
# recorder for every non-Canon body. That is exactly the class of bug this script
# exists to investigate: on a Pentax it reported "no camera" from boot, so it
# never armed and wrote no dossier for any drop -- including the K-3 III loss in
# #347 and the K-1 II drops seen on v110/v111. The evidence we needed was being
# discarded by the tool that was built to capture it.
#
# The vendor list is deliberately identical to camera_usb_supervisor.sh's
# camera_vendor(), which already carries the supported bodies. Two lists that can
# drift are how a camera ends up invisible to one watcher and visible to the
# other. Override with OPENPOLARIS_USB_CAMERA_VENDORS if a new body needs adding.
CAMERA_VENDORS=${OPENPOLARIS_USB_CAMERA_VENDORS:-04a9 04b0 04cb 04da 054c 07b4 25fb}

camera_present() {
    for d in /sys/bus/usb/devices/*/idVendor; do
        [ -r "$d" ] || continue
        v=$(cat "$d" 2>/dev/null | tr 'A-F' 'a-f')
        for want in $CAMERA_VENDORS; do
            [ "$v" = "$want" ] && return 0
        done
    done
    return 1
}

PREV_DMESG=$(dmesg 2>/dev/null | wc -l)
WAS=0
camera_present && WAS=1
# Name the body we armed for. "camera present=0" on a Pentax used to be
# indistinguishable from "this camera is unsupported", which is how the Canon-only
# match hid for so long: the log looked like a healthy watcher with no camera.
camera_identity() {
    for d in /sys/bus/usb/devices/*/idVendor; do
        [ -r "$d" ] || continue
        v=$(cat "$d" 2>/dev/null | tr 'A-F' 'a-f')
        for want in $CAMERA_VENDORS; do
            if [ "$v" = "$want" ]; then
                # $d is the idVendor *file*, so strip the filename to get the
                # device directory. ${d%/} would only remove a trailing slash and
                # leave ".../idVendor/idProduct", which never exists -- that made
                # the identity line print "25fb: " with no product or name.
                dev="${d%/idVendor}"
                printf '%s:%s %s' "$v" "$(cat "$dev/idProduct" 2>/dev/null)" \
                    "$(cat "$dev/product" 2>/dev/null)"
                return 0
            fi
        done
    done
    return 1
}
echo "$(date '+%m-%d %H:%M:%S') camera-death-watch started (camera present=$WAS; vendors: $CAMERA_VENDORS; seen: $(camera_identity || echo none))" >> "$DIR/camera-watch.log" || exit 1

while :; do
    kill -0 "$LW" 2>/dev/null || { wait "$LW"; exit 1; }
    NOW=0
    camera_present && NOW=1

    if [ "$WAS" = "1" ] && [ "$NOW" = "0" ]; then
        # ---- THE EVENT ----
        TS=$(date '+%Y%m%d-%H%M%S')
        F="$DIR/camera-death-$TS.log"
        {
            echo "=============================================================="
            echo " CAMERA DISAPPEARED FROM USB"
            echo " when: $(date '+%Y-%m-%d %H:%M:%S')  (device clock)"
            echo " uptime: $(uptime 2>/dev/null | head -1)"
            echo "=============================================================="
            echo
            echo "--- what was running ---"
            ps 2>/dev/null
            echo
            echo "--- USB tree now (camera should be absent) ---"
            usb_snapshot
            echo
            echo "--- kernel messages (tail) ---"
            dmesg 2>/dev/null | tail -60
            echo
            echo "--- DEVICE LOG, THE 400 LINES BEFORE THE EVENT ---"
            echo "--- this is the part that says what the mount decided to do ---"
            tail -400 "$ROLL" 2>/dev/null
            echo
            echo "--- now recording for ${POST_SECONDS}s AFTER the event ---"
        } > "$F" 2>&1 || exit 1
        echo "$(date '+%m-%d %H:%M:%S') CAMERA LOST -- dossier: $F" >> "$DIR/camera-watch.log" || exit 1

        # Capture the post-event interval independently. A byte offset in
        # the rolling file is invalid as soon as that file rotates.
        "$ASTRO/polaris-logwatch" --out "$F" &
        POST_PID=$!
        D0=$(dmesg 2>/dev/null | wc -l)
        i=0
        while [ $i -lt "$POST_SECONDS" ]; do
            i=$((i + 5)); sleep 5
        done
        kill -TERM "$POST_PID" 2>/dev/null || exit 1
        wait "$POST_PID" || exit 1
        POST_PID=
        {
            echo
            echo "--- NEW kernel messages after the event ---"
            D1=$(dmesg 2>/dev/null | wc -l)
            [ "$D1" -gt "$D0" ] && dmesg 2>/dev/null | tail -n $((D1 - D0))
            echo
            echo "--- processes after ---"
            ps 2>/dev/null
            echo
            echo "=== end of dossier ==="
        } >> "$F" 2>&1 || exit 1
        echo "$(date '+%m-%d %H:%M:%S') dossier complete: $F" >> "$DIR/camera-watch.log" || exit 1
    elif [ "$WAS" = "0" ] && [ "$NOW" = "1" ]; then
        echo "$(date '+%m-%d %H:%M:%S') camera reappeared on USB" >> "$DIR/camera-watch.log" || exit 1
    fi
    WAS=$NOW

    sleep 2
done
