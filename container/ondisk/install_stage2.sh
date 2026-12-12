#!/bin/sh
# install_stage2.sh  --  reversible on-device install of the Stage-2 full-core
# swap (self-driving wrapper form).  Runs ON THE DEVICE.  Idempotent.
#
# It (1) backs up the real /app/bin/pgphoto to /app/sd/pgphoto.prestage2.bak
# (ONLY if that backup does not already exist -- so re-runs never overwrite the
# genuine stock binary with an already-installed wrapper), (2) populates
# /app/lib/stage2 with the loader + fresh core/port/ptp2/usb1 (+ optional
# usbscsi) + the on-disk-
# trampolined binary, (3) installs the sh-wrapper as /app/bin/pgphoto, and
# (4) prints how to resume polestar.
#
# Nothing is deleted; restore_stock.sh reverses it.  Parameterised by env:
#   SRC     bundle root holding the files (default: this script's dir + ..)
#   STAGE2  install dir           (default /app/lib/stage2)
#   BINP    launched path         (default /app/bin/pgphoto)
#   BACKUP  stock backup path     (default /app/sd/pgphoto.prestage2.bak)
#   LIBGPHOTO2_VERSION       core release       (default 2.5.34)
#   LIBGPHOTO2_PORT_VERSION  port release       (default 0.12.2)
#   PENTAX_MAX_CAPTURE_SIZE  Pentax capture file-size cap in bytes (default 268435456 = 256 MiB)
#                            libgphoto2's hard-coded default is 2 GiB which is unsafe on
#                            the Polaris' constrained RAM. See docs/PENTAX-CAPTURE-BUDGET.md
set -e

HERE=$(cd "$(dirname "$0")" && pwd)
SRC=${SRC:-$(cd "$HERE/.." && pwd)}          # bundle root (parent of ondisk/)
STAGE2=${STAGE2:-/app/lib/stage2}
BINP=${BINP:-/app/bin/pgphoto}
BACKUP=${BACKUP:-/app/sd/pgphoto.prestage2.bak}
LIBGPHOTO2_VERSION=${LIBGPHOTO2_VERSION:-2.5.34}
LIBGPHOTO2_PORT_VERSION=${LIBGPHOTO2_PORT_VERSION:-0.12.2}
PENTAX_MAX_CAPTURE_SIZE=${PENTAX_MAX_CAPTURE_SIZE:-268435456}

echo "[install] SRC=$SRC  STAGE2=$STAGE2  BINP=$BINP  BACKUP=$BACKUP"

# --- locate bundle files (accept ondisk/ subdir or flat layout) --------------
find_one() {                                  # find_one <relpath...> ; echoes first hit
    for r in "$@"; do
        [ -f "$SRC/$r" ] && { echo "$SRC/$r"; return 0; }
    done
    echo "[install] MISSING: none of: $* (under $SRC)" >&2; return 1
}
LOADER=$(find_one ondisk/libpolaris_stage2.so libpolaris_stage2.so)
STG2BIN=$(find_one ondisk/pgphoto.stage2ondisk pgphoto.stage2ondisk)
CORE=$(find_one libgphoto2.so.6)
PORT=$(find_one libgphoto2_port.so.12)
CAMLIB_SRC="$SRC/libgphoto2/$LIBGPHOTO2_VERSION"
[ -s "$CAMLIB_SRC/camlibs.manifest" ] || { echo "[install] MISSING camlibs.manifest" >&2; exit 1; }
USB1=$(find_one "libgphoto2_port/$LIBGPHOTO2_PORT_VERSION/usb1.so")
# K-5 II/K-5 IIs use the legacy USB-SCSI transport.  It is optional so the
# normal K-3 III/K-1 II bundle remains byte-for-byte compatible with bundles
# that do not contain it.
USB_SCSI=
for r in "libgphoto2_port/$LIBGPHOTO2_PORT_VERSION/usbscsi.so"; do
    if [ -f "$SRC/$r" ]; then USB_SCSI="$SRC/$r"; break; fi
done
WRAP=$(find_one ondisk/pgphoto.wrapper pgphoto.wrapper)
USB_SUPERVISOR=$(find_one ondisk/camera_usb_supervisor.sh camera_usb_supervisor.sh)

# Issue #2 follow-up: if the staged wrapper still carries the build-time
# placeholder, apply the env override to it now. A wrapper that was already
# substituted at build time (no placeholder left) keeps its baked value —
# the override scope is therefore: build-time by default, install-time only
# when the wrapper is still in template form.
if grep -q '@PENTAX_MAX_CAPTURE_SIZE@' "$WRAP" 2>/dev/null; then
    sed "s|@PENTAX_MAX_CAPTURE_SIZE@|$PENTAX_MAX_CAPTURE_SIZE|g" "$WRAP" > "$HERE/pgphoto.wrapper.fixed" \
        && mv "$HERE/pgphoto.wrapper.fixed" "$WRAP"
    echo "[install] applied PENTAX_MAX_CAPTURE_SIZE override to wrapper (was still in template form)"
else
    echo "[install] wrapper already has a baked capture cap; PENTAX_MAX_CAPTURE_SIZE env override not applied (build-time scope)"
fi

# --- 0. preflight (issue #99): verify every source exists BEFORE first
# mutation, so a missing bundle file cannot leave a half-applied install.
for f in "$LOADER" "$STG2BIN" "$CORE" "$PORT" "$WRAP" "$USB_SUPERVISOR"; do
    [ -f "$f" ] || { echo "[install] FATAL preflight: missing $f -- nothing mutated" >&2; exit 1; }
done
(cd "$CAMLIB_SRC" && sha256sum -c camlibs.manifest >/dev/null) \
    || { echo "[install] FATAL preflight: camlib manifest check failed -- nothing mutated" >&2; exit 1; }

# Backup manifest (issue #95): path -> sha256 of the backup bytes, written
# when each backup is created. restore_stock.sh verifies against it and
# refuses a backup whose bytes no longer match what install recorded.
MANIFEST=${MANIFEST:-/app/sd/prestage2-backup-manifest.txt}
record_backup() { # $1 = backup path
    _h=$(sha256sum "$1" 2>/dev/null | awk '{print $1}')
    [ -n "$_h" ] || return 0
    grep -v "^$1 " "$MANIFEST" 2>/dev/null > "$MANIFEST.tmp" || true
    echo "$1 $_h" >> "$MANIFEST.tmp"
    mv "$MANIFEST.tmp" "$MANIFEST" 2>/dev/null || true
}

# Transactional rollback (issue #99): any failure after mutation begins
# restores every stock path from its .prestage2.bak (or removes files that
# did not exist before, via .prestage2.absent markers) and removes the
# stage2 tree, so the device is left previous-good -- never a hybrid.
# The wrapper is installed last, so a failure before it leaves stock
# pgphoto in place throughout.
rollback_install() {
    _rc=$?
    trap - EXIT
    [ "$_rc" -eq 0 ] && return 0
    echo "[install] FAILURE (rc=$_rc) -- rolling back to previous-good state (issue #99)" >&2
    if [ -e "$BACKUP" ] && [ -e "$BINP" ]; then
        # Only restore BINP if the wrapper was already installed over it.
        if grep -q "stage2" "$BINP" 2>/dev/null; then
            cp "$BACKUP" "$BINP" 2>/dev/null && chmod +x "$BINP" 2>/dev/null || true
            echo "[install] rollback: restored stock $BINP" >&2
        fi
    fi
    for marker in /app/lib/libgphoto2/*/*.so.prestage2.absent /app/lib/libgphoto2_port/*/*.so.prestage2.absent; do
        [ -e "$marker" ] || continue
        rm -f "${marker%.prestage2.absent}" "$marker" 2>/dev/null || true
    done
    for f in /app/lib/libgphoto2/*/*.so /app/lib/libgphoto2_port/*/usb1.so /app/lib/libgphoto2_port/*/usbscsi.so; do
        [ -e "$f.prestage2.bak" ] && cp "$f.prestage2.bak" "$f" 2>/dev/null || true
    done
    rm -rf "$STAGE2" 2>/dev/null || true
    echo "[install] rollback complete: previous-good state restored" >&2
    exit 1
}
# EXIT trap (POSIX sh has no ERR trap): fires on set -e exits too, with the
# failing status in $?. Disarmed implicitly by the rc==0 check on success.
trap rollback_install EXIT

# --- 1. back up the REAL stock binary (only once) ----------------------------
if [ -e "$BACKUP" ]; then
    echo "[install] backup already present ($BACKUP) -- NOT overwriting"
    record_backup "$BACKUP"
else
    cp "$BINP" "$BACKUP"
    record_backup "$BACKUP"
    echo "[install] backed up $BINP -> $BACKUP"
fi

# --- 2. populate /app/lib/stage2 ---------------------------------------------
mkdir -p "$STAGE2/libgphoto2/$LIBGPHOTO2_VERSION" "$STAGE2/libgphoto2_port/$LIBGPHOTO2_PORT_VERSION"
cp "$LOADER"  "$STAGE2/libpolaris_stage2.so"
cp "$STG2BIN" "$STAGE2/pgphoto.stage2ondisk";  chmod +x "$STAGE2/pgphoto.stage2ondisk"
cp "$CORE"    "$STAGE2/libgphoto2.so.6"
cp "$PORT"    "$STAGE2/libgphoto2_port.so.12"
(cd "$CAMLIB_SRC" && sha256sum -c camlibs.manifest)
while read -r _hash camlib_file; do
    cp "$CAMLIB_SRC/$camlib_file" "$STAGE2/libgphoto2/$LIBGPHOTO2_VERSION/$camlib_file"
done < "$CAMLIB_SRC/camlibs.manifest"
cp "$CAMLIB_SRC/camlibs.manifest" "$STAGE2/libgphoto2/$LIBGPHOTO2_VERSION/camlibs.manifest"
cp "$USB1"    "$STAGE2/libgphoto2_port/$LIBGPHOTO2_PORT_VERSION/usb1.so"
if [ -n "$USB_SCSI" ]; then
    cp "$USB_SCSI" "$STAGE2/libgphoto2_port/$LIBGPHOTO2_PORT_VERSION/usbscsi.so"
fi
cp "$USB_SUPERVISOR" "$STAGE2/camera_usb_supervisor.sh"; chmod +x "$STAGE2/camera_usb_supervisor.sh"
echo "[install] populated $STAGE2 (loader + core/port + selected camlibs + usb1${USB_SCSI:+ + usbscsi} + stage2 binary)"

# --- 2b. also place fresh ptp2/usb1 at the STOCK camlib/iolib paths -----------
# The swapped 2.5.34 core dlopens its camlib from the stock on-disk layout
# (/app/lib/libgphoto2/<rev>/ptp2.so), NOT from the CAMLIBS the wrapper exports,
# and the port loader dlopens usb1 from /app/lib/libgphoto2_port/<rev>/usb1.so.
# So the fresh driver must live there too or the core loads the stale stock one.
# Back up the stock files once so restore_stock.sh can reverse this.
# Issue #98: never select an ABI-critical stock path by lexical head -1.
# Require exactly one revision directory; ambiguity fails closed BEFORE any
# stock-path mutation (the stage2 tree above is inert until the wrapper
# lands, and the rollback trap below removes it on failure).
STOCK_PTP2_CANDS=$(ls /app/lib/libgphoto2/*/ptp2.so 2>/dev/null || true)
STOCK_USB1_CANDS=$(ls /app/lib/libgphoto2_port/*/usb1.so 2>/dev/null || true)
count_lines() { [ -z "$1" ] && echo 0 || printf '%s\n' "$1" | wc -l; }
if [ "$(count_lines "$STOCK_PTP2_CANDS")" -gt 1 ] || [ "$(count_lines "$STOCK_USB1_CANDS")" -gt 1 ]; then
    echo "[install] FATAL: ambiguous stock camlib/iolib revision (multiple candidates):" >&2
    echo "[install]   ptp2 candidates: $STOCK_PTP2_CANDS" >&2
    echo "[install]   usb1 candidates: $STOCK_USB1_CANDS" >&2
    echo "[install] Refusing to guess which revision the core loads (issue #98)." >&2
    exit 1
fi
STOCK_PTP2=$STOCK_PTP2_CANDS
STOCK_CAMLIB_DIR=
[ -n "$STOCK_PTP2" ] && STOCK_CAMLIB_DIR=$(dirname "$STOCK_PTP2")
STOCK_USB1=$STOCK_USB1_CANDS
if [ -d "$STOCK_CAMLIB_DIR" ]; then
    while read -r _hash camlib_file; do
        stock_camlib="$STOCK_CAMLIB_DIR/$camlib_file"
        if [ -e "$stock_camlib" ]; then
            if [ ! -e "$stock_camlib.prestage2.bak" ]; then
                cp "$stock_camlib" "$stock_camlib.prestage2.bak"
                record_backup "$stock_camlib.prestage2.bak"
            fi
        else
            : > "$stock_camlib.prestage2.absent"
        fi
        cp "$CAMLIB_SRC/$camlib_file" "$stock_camlib"
        echo "[install] placed selected camlib at stock path $stock_camlib"
    done < "$CAMLIB_SRC/camlibs.manifest"
fi
if [ -n "$STOCK_USB1" ]; then
    if [ ! -e "$STOCK_USB1.prestage2.bak" ]; then
        cp "$STOCK_USB1" "$STOCK_USB1.prestage2.bak"
        record_backup "$STOCK_USB1.prestage2.bak"
    fi
    cp "$USB1" "$STOCK_USB1"
    echo "[install] placed fresh usb1 at stock iolib path $STOCK_USB1 (backup kept)"
    if [ -n "$USB_SCSI" ]; then
        STOCK_USB_SCSI="$(dirname "$STOCK_USB1")/usbscsi.so"
        if [ -e "$STOCK_USB_SCSI" ]; then
            if [ ! -e "$STOCK_USB_SCSI.prestage2.bak" ]; then
                cp "$STOCK_USB_SCSI" "$STOCK_USB_SCSI.prestage2.bak"
                record_backup "$STOCK_USB_SCSI.prestage2.bak"
            fi
        else
            : > "$STOCK_USB_SCSI.prestage2.absent"
        fi
        cp "$USB_SCSI" "$STOCK_USB_SCSI"
        echo "[install] placed legacy usbscsi at stock iolib path $STOCK_USB_SCSI"
    fi
fi

# --- 3. install the self-driving wrapper as /app/bin/pgphoto -----------------
cp "$WRAP" "$BINP";  chmod +x "$BINP"
echo "[install] installed wrapper -> $BINP"

# --- 4. how to resume --------------------------------------------------------
cat <<EOF

[install] DONE.  To (re)start with the Stage-2 core:
    /app/restart_gphoto       # single-owner restart (PID-file + 8080 unbind wait, issue #33)
                              # or reboot -- polestar relaunches $BINP (now the wrapper)
  If /app/restart_gphoto is still the STOCK script (pkill /app/bin/pgphoto),
  copy ondisk/restart_gphoto.sh over it first — the stock pkill matches nothing
  once the wrapper execs pgphoto.stage2ondisk, so the old instance survives and
  the new one dies on port 8080 (crash loop, issue #34).

  Watch the first launch:
    tail -f /tmp/stage2ondisk.log 2>/dev/null   # if you tee; else check console
  Success markers (in order):
    [stage2] mmap slot page @0x30000000 ok
    [stage2] dlopen core ok / dlopen port ok
    [stage2] slots filled 64/64
    Setting abilities ('Canon EOS R5m2')  ->  gp_camera_init ret 0

  Revert at any time:   sh $HERE/restore_stock.sh
EOF
