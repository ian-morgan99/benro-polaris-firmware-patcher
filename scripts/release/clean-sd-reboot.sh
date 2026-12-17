#!/bin/sh
# Sent on stdin by the workstation installer after its existing gates.
# Never force or detach a busy filesystem. No file is installed by this script.
set -eu
card=/app/sd
mounted() {
    awk -v path="$card" '$2 == path {print $1}' /proc/mounts
}
[ "$(mounted)" = /dev/mmcblk0p1 ] || {
    echo "Expected the Polaris SD partition at $card. Reboot refused." >&2
    exit 1
}

# Only the two diagnostic scripts and their writers. Leave the radio,
# trackwatch, camera and the vendor application running.
diagnostics() {
    for proc in /proc/[0-9]*; do
        args=$(tr '\000' ' ' 2>/dev/null < "$proc/cmdline") || continue
        case "$args" in
            '/bin/sh /app/astro/camera-death-watch.sh '|'/bin/sh /app/astro/wifi-watch.sh '|\
            'sh /app/astro/camera-death-watch.sh '|'sh /app/astro/wifi-watch.sh '|\
            '/app/astro/polaris-logwatch --out /app/sd/polaris-astro/camera-roll.log '|\
            '/app/astro/polaris-logwatch --out /app/sd/polaris-astro/camera-roll.log --keep-lines '*)
                echo "${proc##*/}" ;;
        esac
    done
}
for pid in $(diagnostics); do
    kill -TERM "$pid" 2>/dev/null || :
done
attempt=0
while [ -n "$(diagnostics)" ]; do
    [ "$attempt" -lt 8 ] || { echo 'Recorders still running. Reboot refused.' >&2; exit 1; }
    sleep 1
    attempt=$((attempt + 1))
done
sync
[ "$(mounted)" = /dev/mmcblk0p1 ] || exit 1
umount "$card" || { echo 'SD unmount failed. Reboot refused.' >&2; exit 1; }
remaining=$(mounted)
[ -z "$remaining" ] || { echo 'SD still mounted. Reboot refused.' >&2; exit 1; }
# A successful unmount and a clean FAT flag are different observations.
# A volume dirty at mount may stay flagged. Never edit its boot sector.
if command -v hexdump >/dev/null 2>&1; then
    echo "SD boot sector after unmount (byte 65 on FAT32)"
    hexdump -C -n 96 /dev/mmcblk0p1 || echo "Boot sector unavailable"
fi
echo POLARIS_SD_UNMOUNTED
/sbin/reboot
