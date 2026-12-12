#!/bin/sh
# restore_stock.sh  --  reverse install_stage2.sh.  Runs ON THE DEVICE.
#
# Copies the preserved stock binary back over /app/bin/pgphoto (undoing the
# wrapper).  The /app/lib/stage2 tree is left in place (harmless; nothing
# launches it once the wrapper is gone) -- pass PURGE=1 to also remove it.
#
# Parameterised by env (must match install_stage2.sh):
#   BINP    launched path      (default /app/bin/pgphoto)
#   BACKUP  stock backup path  (default /app/sd/pgphoto.prestage2.bak)
#   STAGE2  install dir        (default /app/lib/stage2)
#   PURGE   if 1, also rm -rf $STAGE2
#
# libgphoto2 / libgphoto2_port release tags are not needed here -- the camlib /
# iolib restore at lines 29-31 uses globs, and the optional STAGE2 purge is
# version-agnostic.
set -e

BINP=${BINP:-/app/bin/pgphoto}
BACKUP=${BACKUP:-/app/sd/pgphoto.prestage2.bak}
STAGE2=${STAGE2:-/app/lib/stage2}
SUPERVISOR_LOCK=${OPENPOLARIS_RUN_DIR:-/var/run}/openpolaris-camera-usb-supervisor.lock

if [ ! -e "$BACKUP" ]; then
    echo "[restore] FATAL: no backup at $BACKUP -- cannot restore stock." >&2
    echo "[restore] (was install_stage2.sh ever run? is BACKUP set correctly?)" >&2
    exit 1
fi

# Issue #95: verify the backup against the manifest install_stage2.sh wrote
# when it created the backup. A backup with no manifest entry (pre-manifest
# install) is hashed now and recorded, but flagged as unestablished
# provenance -- it is still used (refusing would strand the device), yet the
# operator is told plainly that 'stock' here means 'whatever was there'.
MANIFEST=${MANIFEST:-/app/sd/prestage2-backup-manifest.txt}
verify_backup() { # $1 = backup path
    _want=$(grep "^$1 " "$MANIFEST" 2>/dev/null | awk '{print $2}')
    if [ -n "$_want" ]; then
        _got=$(sha256sum "$1" 2>/dev/null | awk '{print $1}')
        if [ "$_got" != "$_want" ]; then
            echo "[restore] FATAL: backup $1 hash mismatch (manifest $_want, actual $_got)." >&2
            echo "[restore] Refusing to restore a backup that is not the recorded stock bytes." >&2
            echo "[restore] Recover from the canonical stock artifact instead." >&2
            exit 1
        fi
        echo "[restore] verified $1 against backup manifest"
    else
        echo "[restore] WARNING: no manifest entry for $1 -- provenance unestablished (pre-manifest backup)." >&2
    fi
}
verify_backup "$BACKUP"

cp "$BACKUP" "$BINP";  chmod +x "$BINP"
echo "[restore] restored stock $BACKUP -> $BINP"

# A supervisor is intentionally independent of pgphoto so it survives a
# pgphoto restart. Stop it before returning to the stock runtime.
# Issue #97: validate the PID still belongs to the supervisor via
# /proc/<pid>/cmdline before signalling -- a stale pidfile whose PID was
# reused would otherwise TERM an unrelated process.
if [ -f "$SUPERVISOR_LOCK/pid" ]; then
    SUPERVISOR_PID=$(cat "$SUPERVISOR_LOCK/pid" 2>/dev/null)
    case "$SUPERVISOR_PID" in ''|*[!0-9]*) SUPERVISOR_PID= ;; esac
    if [ -n "$SUPERVISOR_PID" ] && grep -q "camera_usb_supervisor" "/proc/$SUPERVISOR_PID/cmdline" 2>/dev/null; then
        kill -TERM "$SUPERVISOR_PID" 2>/dev/null || true
        echo "[restore] stopped camera_usb_supervisor (pid $SUPERVISOR_PID, cmdline verified)"
    elif [ -n "$SUPERVISOR_PID" ]; then
        echo "[restore] WARNING: pid $SUPERVISOR_PID in supervisor pidfile is not the supervisor (cmdline mismatch) -- not signalling it (issue #97)" >&2
    fi
fi

# Restore selected camlibs/iolibs placed at stock paths. A camlib absent before
# Stage-2 has an explicit marker and is removed on rollback.
for marker in /app/lib/libgphoto2/*/*.so.prestage2.absent /app/lib/libgphoto2_port/*/*.so.prestage2.absent; do
    [ -e "$marker" ] || continue
    f=${marker%.prestage2.absent}
    rm -f "$f" "$marker"
    echo "[restore] removed non-stock camlib $f"
done
for f in /app/lib/libgphoto2/*/*.so /app/lib/libgphoto2_port/*/usb1.so /app/lib/libgphoto2_port/*/usbscsi.so; do
    if [ -e "$f.prestage2.bak" ]; then
        verify_backup "$f.prestage2.bak"
        cp "$f.prestage2.bak" "$f"; echo "[restore] restored stock $f"
    fi
done

# Issue #96: restore the stock restart helper too. Stage-2 replaced
# /app/restart_gphoto with our single-owner helper; leaving it in place
# means the 'stock' runtime still runs our restart ownership/locks/
# readiness logic. The stock copy ships in the bundle as
# ondisk/restart_gphoto.stock (preserved by patch.sh at build time).
HERE=$(cd "$(dirname "$0")" && pwd)
for cand in "$HERE/restart_gphoto.stock" "$HERE/../ondisk/restart_gphoto.stock"; do
    if [ -f "$cand" ]; then
        cp "$cand" /app/restart_gphoto && chmod +x /app/restart_gphoto
        echo "[restore] restored stock restart helper -> /app/restart_gphoto"
        break
    fi
done
# Clear Stage-2 runtime state so a stock test does not inherit patched
# PID/lock/backoff state.
for s in /var/run/openpolaris-pgphoto.pid /var/run/openpolaris-pgphoto.restart.lock \
         /var/run/openpolaris-pgphoto.restart-in-progress /var/run/openpolaris-camera-usb-supervisor.lock; do
    rm -rf "$s" 2>/dev/null || true
done
echo "[restore] cleared Stage-2 runtime state"

if [ "${PURGE:-0}" = "1" ]; then
    rm -rf "$STAGE2"
    echo "[restore] purged $STAGE2"
else
    echo "[restore] left $STAGE2 in place (pass PURGE=1 to remove it)"
fi

cat <<EOF

[restore] DONE.  To relaunch the STOCK core:
    pkill -f pgphoto
    /app/restart_gphoto        # or reboot -- polestar relaunches the stock $BINP
EOF
