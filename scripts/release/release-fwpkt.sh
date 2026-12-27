#!/usr/bin/env bash
# release-fwpkt.sh — THE supported install path: stage → verify → reboot → confirm.
#
# This is the only installer that stages the extracted FwPkt/ TREE, which is what
# the on-boot watcher actually consumes. Staging only FwPkt.zip is silently ignored
# (issue #58) and has repeatedly produced "install succeeded" reports against a
# device that never changed. The two older scripts
# (scripts/attempt-fwpkt-install.sh, scripts/o-v17a-autonomous-install.sh) stage the
# zip only and are deprecated in favour of this one; see
# docs/FIRMWARE-INSTALL-PROCESS.md for the full rationale.
#
# Usage:
#   ./scripts/release/release-fwpkt.sh <build-dir> [options]
#
# Options:
#   --host IP          Polaris IP (default 192.168.0.1)
#   --ssh-user USER    SSH user (default root)
#   --skip-trigger     stage + verify only, do not reboot
#   --skip-verify      skip the post-reboot verification (fire-and-forget)
#   --max-wait SECS    max seconds to wait for device to return (default 900)
#   --post-timeout-grace SECS  after --max-wait expires, keep probing this long
#                      before giving up (default 600; 0 disables). A NAND reflash
#                      plus kit install plus reboot legitimately exceeds 900s on
#                      slow units, and abandoning the wait there skips phase [7/7]
#                      -- which is what leaves /app/astro and its boot hook deleted
#                      (see #421). Only runs on the timeout path, so a device that
#                      returns normally is unaffected. Worst-case operator wait on a
#                      genuinely dead device becomes max-wait + this value.
#   --ssh-timeout SECS per-probe SSH ConnectTimeout (default 25). The AP flaps:
#                      probes have returned in 3.2 s and hung past 30 s on the
#                      same device minutes apart, so a tight budget produces
#                      false "SSH failed" on a reachable rig.
#   --preflight-attempts N  preflight / post-reboot proof probes (default 6,
#                      10 s apart). Retries only; never turns unreachable into
#                      a pass.
#   --allow-busy       proceed even on an unrecognised 286 frame (state:1 now warns
#                      and proceeds on its own; see the preflight for why)
#   --no-kit           do not install the astro kit afterwards (default: install
#                      it whenever the candidate carries one)
#   --allow-same-version  flash even when the device already reports the target
#                      FwVer and source provenance cannot be compared. Without it
#                      an identical FwVer is only skipped when the commits match.
#
# What it does:
#   0. Gate: candidate zip digest vs install-manifest.json, device identity
#      (FwVer family), and an idle/camera check — refuse a destructive flash
#      unless all three pass.
#   1. Pre-flight: SSH reachable, /app/sd has space
#   2. Stage: stream the extracted FwPkt/ tree to /app/sd/FwPkt/, then remove any
#      stray FwPkt.zip/.part so the watcher cannot pick up a stale package
#   3. Verify: recompute MD5s on-device, compare to firmwareInfo (fail closed)
#   4. Trigger: sync + /sbin/reboot (on-boot watcher fires SP_UpgradeCheckFw)
#   5. Wait: poll SSH until the device returns (5-10 min for NAND reflash), and
#      require /proc/uptime to have RESET — an AP-link flap is not a reboot
#   6. Confirm: fail-closed exact comparison of build_id, both source commits,
#      display version and every mandatory installed file's SHA-256
#   7. Astro kit: if the candidate carries one, stage it and run install_astro.sh
#      via scripts/release/install-astro-kit.sh. A flash replaces appfs, which is
#      where /app/astro and its boot hook live, so every flash deletes the plate
#      solver and port 8090 goes closed. This step is not optional by default
#      because skipping it silently produces a device that looks installed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

STOCK_PEER=""
STOCK_TARGET=0
BUILD_DIR=""
HOST="192.168.0.1"
SSH_USER="root"
SKIP_TRIGGER=0
SKIP_VERIFY=0
MAX_WAIT=900
# Must be initialised here: the script runs under `set -u`, so an unset value would
# abort with "unbound variable" at the validation loop rather than applying a default.
POST_TIMEOUT_GRACE=600
ALLOW_BUSY=0
ALLOW_SAME_VERSION=0
INSTALL_KIT=1
GIMBAL_PORT=9090
UPTIME_BEFORE=""
UPTIME_AFTER=""
# SSH budget. Measured on the rig on 2026-11-23: probes to 192.168.0.1 returned
# in 3.2 s, timed out at exactly 5.0 s twice, and once hung past 30 s. The old
# hard-coded 5 s therefore failed the preflight on a device that was reachable,
# which is a false negative, not an unreachable device. The budget is now
# configurable so a flapping AP can be waited out without weakening any gate.
SSH_CONNECT_TIMEOUT=25
PREFLIGHT_ATTEMPTS=6
PREFLIGHT_SLEEP=10

while [ $# -gt 0 ]; do
  case "$1" in
    --stock-control-peer) STOCK_PEER="${2:?missing installed packet}"; shift 2;;
    --host) HOST="$2"; shift 2;;
    --ssh-user) SSH_USER="$2"; shift 2;;
    --skip-trigger) SKIP_TRIGGER=1; shift;;
    --skip-verify) SKIP_VERIFY=1; shift;;
    --max-wait) MAX_WAIT="$2"; shift 2;;
    --post-timeout-grace) POST_TIMEOUT_GRACE="$2"; shift 2;;
    --ssh-timeout) SSH_CONNECT_TIMEOUT="$2"; shift 2;;
    --preflight-attempts) PREFLIGHT_ATTEMPTS="$2"; shift 2;;
    --allow-busy) ALLOW_BUSY=1; shift;;
    --allow-same-version) ALLOW_SAME_VERSION=1; shift;;
    --no-kit) INSTALL_KIT=0; shift;;
    -h|--help) awk 'NR>1 { if ($0 ~ /^#/) { print; next } exit }' "$0"; exit 0;;
    *) BUILD_DIR="$1"; shift;;
  esac
done

[ -n "$BUILD_DIR" ] || { echo "usage: $0 <build-dir> [options]" >&2; exit 2; }
# Both are used in arithmetic contexts below, so a non-numeric value would abort the
# run mid-flash rather than at startup. Reject it before anything is staged.
for _n in MAX_WAIT POST_TIMEOUT_GRACE; do
  case "${!_n}" in
    ''|*[!0-9]*) echo "ERROR: --$(echo "$_n" | tr 'A-Z' 'a-z' | tr '_' '-') needs a non-negative integer, got '${!_n}'" >&2; exit 2;;
  esac
done
BUILD_DIR="$(cd "$BUILD_DIR" && pwd)"
SSH="${SSH_USER}@${HOST}"
FWPKT_DIR="$BUILD_DIR/FwPkt"

[ -d "$FWPKT_DIR" ] || { echo "ERROR: $FWPKT_DIR not found" >&2; exit 2; }
[ -f "$FWPKT_DIR/firmwareInfo" ] || { echo "ERROR: firmwareInfo missing" >&2; exit 2; }
if [ -n "$STOCK_PEER" ]; then
  [ "$SKIP_TRIGGER$SKIP_VERIFY$ALLOW_BUSY$ALLOW_SAME_VERSION$INSTALL_KIT" = 00001 ] || {
    echo "Stock comparison requires full installation and verification" >&2; exit 2;
  }
  STOCK_PEER="$(cd "$STOCK_PEER" && pwd)"
  TARGET_FWVER="$(python3 "$ROOT/scripts/release/stock-control.py" "$BUILD_DIR" "$STOCK_PEER")"
  EXPECTED_BUILD_ID="$(basename "$BUILD_DIR")"
  if [ "$EXPECTED_BUILD_ID" = benro-stock-4.0.0.32 ]; then STOCK_TARGET=1; fi
else
[ -f "$FWPKT_DIR/FwVer" ] || { echo "ERROR: candidate FwVer missing" >&2; exit 2; }
python3 "$ROOT/scripts/verify-candidate-identity.py" "$BUILD_DIR" --require-deployable

# Read the expected build_id from provenance (if present)
EXPECTED_BUILD_ID=""
if [ -f "$BUILD_DIR/build-source-provenance.txt" ]; then
  EXPECTED_BUILD_ID="$(sed -n 's/^build_id=//p' "$BUILD_DIR/build-source-provenance.txt")"
fi

fi

# The candidate zip digest must match the immutable manifest. A build dir whose
# zip has been edited, truncated or swapped since the gate ran must never be
# flashed, so this is checked before anything touches the device.
EXPECTED_ZIP_SHA256=""
if [ -f "$BUILD_DIR/install-manifest.json" ]; then
  EXPECTED_ZIP_SHA256="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["zip"]["sha256"])' \
    "$BUILD_DIR/install-manifest.json" 2>/dev/null || true)"
fi
if [ -z "$EXPECTED_ZIP_SHA256" ]; then
  echo "ERROR: install-manifest.json missing or unreadable in $BUILD_DIR" >&2
  echo "       Every candidate must carry one (generated by the release build)." >&2
  exit 2
fi
ACTUAL_ZIP_SHA256="$(sha256sum "$BUILD_DIR/FwPkt.zip" | cut -d' ' -f1)"
if [ "$ACTUAL_ZIP_SHA256" != "$EXPECTED_ZIP_SHA256" ]; then
  echo "ERROR: candidate zip digest mismatch" >&2
  echo "       actual   = $ACTUAL_ZIP_SHA256" >&2
  echo "       manifest = $EXPECTED_ZIP_SHA256" >&2
  exit 2
fi

echo "=== release-fwpkt.sh $(date -u +%FT%TZ) ==="
echo "Build dir:   $BUILD_DIR"
echo "Target:      $SSH"
echo "Build ID:    ${EXPECTED_BUILD_ID:-<none>}"
echo "Zip SHA-256: $ACTUAL_ZIP_SHA256"
echo

# --- 1. Pre-flight -----------------------------------------------------------
echo "--- [1/6] Pre-flight ---"
# ssh_probe <attempts> [sleep]: true if SSH answers within the budget.
# Retries are for flapping only; a device that never answers still fails closed
# after the attempts are exhausted, so this cannot turn an unreachable rig into
# a pass.
ssh_probe() {
  local attempts="$1" pause="${2:-$PREFLIGHT_SLEEP}" i=1
  while [ "$i" -le "$attempts" ]; do
    if timeout "$((SSH_CONNECT_TIMEOUT + 5))" ssh -o BatchMode=yes \
         -o ConnectTimeout="$SSH_CONNECT_TIMEOUT" \
         -o ServerAliveInterval=10 -o ServerAliveCountMax=3 \
         "$SSH" 'true' 2>/dev/null; then
      return 0
    fi
    [ "$i" -lt "$attempts" ] && echo "  SSH probe $i/$attempts failed; retrying in ${pause}s"
    sleep "$pause"
    i=$(( i + 1 ))
  done
  return 1
}
if ! ssh_probe "$PREFLIGHT_ATTEMPTS"; then
  echo "ERROR: SSH to $SSH failed after $PREFLIGHT_ATTEMPTS attempts"
  echo "       (${SSH_CONNECT_TIMEOUT}s connect timeout each)." >&2
  exit 3
fi
echo "SSH: OK"

# /app/sd must hold the whole extracted FwPkt/ tree. The mount is vfat with
# errors=continue, so a full card reports a successful write while truncating
# it; a warning here would let a truncated packet reach the on-boot watcher and
# be flashed. This gate therefore fails closed.
SD_FREE_KB="$(ssh -o BatchMode=yes "$SSH" 'df -k /app/sd 2>/dev/null | tail -1' | awk '{print $4}')"
echo "/app/sd free: ${SD_FREE_KB:-unknown} KB"
FWPKT_NEED_KB="$(du -sk "$FWPKT_DIR" 2>/dev/null | awk '{print $1}')"
case "$FWPKT_NEED_KB" in (*[!0-9]*|'') FWPKT_NEED_KB=0;; esac
# +10%: FAT32 rounds every file up to its cluster, and the watcher writes a log
# beside the tree while it consumes it.
FWPKT_MIN_KB=$((FWPKT_NEED_KB + FWPKT_NEED_KB / 10))
if [ "$FWPKT_NEED_KB" -eq 0 ]; then
  echo "ERROR: cannot size $FWPKT_DIR; refusing to stage blind." >&2
  exit 3
fi
if [ -z "$SD_FREE_KB" ]; then
  echo "ERROR: cannot read free space on /app/sd; refusing to stage blind." >&2
  exit 3
fi
if [ "$SD_FREE_KB" -lt "$FWPKT_MIN_KB" ]; then
  echo "ERROR: /app/sd has $((SD_FREE_KB / 1024)) MB free but the FwPkt tree needs" >&2
  echo "       ~$((FWPKT_MIN_KB / 1024)) MB (tree + 10% FAT cluster rounding)." >&2
  echo "       vfat here is mounted errors=continue: an over-full card reports" >&2
  echo "       success and truncates the write anyway." >&2
  echo "       Use a larger card, or stage FwPkt alone, flash, then install the" >&2
  echo "       astro kit once SP_DelUpgradeFiles has freed /app/sd/FwPkt." >&2
  echo "       See docs/FIRMWARE-INSTALL-PROCESS.md, 'Card capacity and phased staging'." >&2
  exit 3
fi

# Issue #339: arm the keepalive before touching the device. This is enforced
# rather than advised because the advisory version is what lost the v107 rig: a
# deploy is a sequence of short SSH commands, none individually long, and the
# radio went down between them with no host-side recovery.
#
# Checked before the destructive flash, not after. A stale PID file is not proof
# (see issue #297 on locks surviving reboot on UBIFS), so the process must
# actually exist and still be the keepalive.
#
# Override deliberately exists: #337 criticised this script for hard-stopping
# with no documented way forward. OPENPOLARIS_ALLOW_NO_KEEPALIVE=1 proceeds, but
# says so loudly -- an unattended flash without a keepalive is a known way to
# lose the device for the rest of the session.
KEEPALIVE_PID="${OPENPOLARIS_KEEPALIVE_PID:-/tmp/polaris-bt-keepalive.pid}"
if [ "${OPENPOLARIS_ALLOW_NO_KEEPALIVE:-0}" = "1" ]; then
  echo "WARNING: proceeding with NO verified keepalive (override set). If the" >&2
  echo "         radio drops mid-deploy there is no host-side recovery." >&2
elif [ -f "$KEEPALIVE_PID" ] && kill -0 "$(cat "$KEEPALIVE_PID" 2>/dev/null)" 2>/dev/null \
     && grep -q polaris-bt-keepalive "/proc/$(cat "$KEEPALIVE_PID")/cmdline" 2>/dev/null; then
  echo "Keepalive: OK (pid $(cat "$KEEPALIVE_PID"))"
else
  echo "ERROR: no Polaris keepalive is running. Arm it first:" >&2
  echo "         nohup scripts/polaris-bt-keepalive.sh > /tmp/polaris-bt-keepalive.out 2>&1 &" >&2
  echo "         tail -f /tmp/polaris-bt-keepalive.log   # wait for phase=ssh-up" >&2
  echo "       Issue #339: the keepalive is required for every session that" >&2
  echo "       touches a Polaris, not just long live gates." >&2
  echo "       Override with OPENPOLARIS_ALLOW_NO_KEEPALIVE=1 if you accept the" >&2
  echo "       risk of losing the device mid-deploy." >&2
  exit 3
fi

# Device identity: the running FwVer must be a recognisable 6.0.0.54 family string.
# A blank or foreign version means we are not talking to the Polaris and must
# not be reflashed.
#
# Issue #337: this used to be *6.0.0.54.* , which demands a patch suffix and so
# refuses a device reporting exactly "6.0.0.54" -- in family, but with nothing
# after the dot. The guard is for family membership, not for a suffix. The
# obvious widening to *6.0.0.54* is wrong in the other direction: as a substring
# it also matches 6.0.0.541 and 6.0.0.5490, which are different families.
# [!0-9] tests the terminator instead, so 6.0.0.54 and 6.0.0.54.107 pass while
# 6.0.0.541 is still refused.
CUR_FWVER="$(ssh -o BatchMode=yes "$SSH" 'cat /app/FwVer 2>/dev/null' || true)"
if [ -n "$STOCK_PEER" ]; then
  # Both manifests and both extracted packets are SHA-pinned. Require the
  # installed source identity again over SSH before allowing either direction.
  python3 "$ROOT/scripts/verify-device-install.py" --build-dir "$STOCK_PEER" \
    --host "$HOST" --ssh-user "$SSH_USER"
else
case "$CUR_FWVER" in
  *6.0.0.54[!0-9]*|*6.0.0.54) echo "Device identity: OK (running $CUR_FWVER)";;
  *) echo "ERROR: unexpected device FwVer '${CUR_FWVER:-<unreadable>}' — refusing destructive flash" >&2; exit 3;;
esac
fi

# No blind reflash: if the device already runs the target version, staging again
# is pointless and a reboot is pure risk.
#
# FwVer alone is not identity. A candidate rebuilt at the same display version --
# which is exactly what happens after a premature registry row is retracted and the
# version gate re-admits it -- carries the same FwVer with different bytes. On
# 2026-11-27 this short-circuit reported "nothing to do" against a device running
# patcher_commit 4e31f94 while the candidate carried d6b4bd4 and a different appfs
# (md5 500cfff5 on device vs 2cabc557 in the packet), so the packaging fix never
# reached the head and the kit install would have been retried against stale bytes.
# Compare source provenance as well, and only skip when both agree.
if [ -z "$STOCK_PEER" ]; then
TARGET_FWVER="$(cat "$FWPKT_DIR/FwVer" 2>/dev/null | tr -d '\r\n')"
fi
if [ -n "$TARGET_FWVER" ] && [ "$CUR_FWVER" = "$TARGET_FWVER" ]; then
  PROV_LOCAL="$BUILD_DIR/build-source-provenance.txt"
  want_git=$( [ -f "$PROV_LOCAL" ] && grep -m1 '^git_commit=' "$PROV_LOCAL" | cut -d= -f2 )
  want_patch=$( [ -f "$PROV_LOCAL" ] && grep -m1 '^patcher_commit=' "$PROV_LOCAL" | cut -d= -f2 )
  dev_prov="$(ssh -o BatchMode=yes -o ConnectTimeout="$SSH_CONNECT_TIMEOUT" "$SSH" 'cat /app/openpolaris-libgphoto2-provenance.txt 2>/dev/null' || true)"
  have_git=$(printf '%s\n' "$dev_prov" | grep -m1 '^git_commit=' | cut -d= -f2)
  have_patch=$(printf '%s\n' "$dev_prov" | grep -m1 '^patcher_commit=' | cut -d= -f2)

  if [ -z "$want_git" ] || [ -z "$want_patch" ] || [ -z "$have_git" ] || [ -z "$have_patch" ]; then
    if [ "$ALLOW_SAME_VERSION" = "1" ]; then
      echo "  WARN: provenance incomparable (candidate git=${want_git:-<none>} patcher=${want_patch:-<none>}; device git=${have_git:-<none>} patcher=${have_patch:-<none>}) — proceeding because --allow-same-version"
    else
      echo "ERROR: device already reports target FwVer ($CUR_FWVER) and source provenance"
      echo "       could not be compared (candidate git=${want_git:-<none>} patcher=${want_patch:-<none>};"
      echo "       device git=${have_git:-<none>} patcher=${have_patch:-<none>})."
      echo "       Refusing to assume the bytes match. Re-run with --allow-same-version only"
      echo "       if you have independently confirmed the device already carries this build."
      exit 4
    fi
  elif [ "$want_git" != "$have_git" ] || [ "$want_patch" != "$have_patch" ]; then
    echo "Same FwVer ($CUR_FWVER) but different source provenance — reflashing:"
    echo "  candidate: git=${want_git:0:9} patcher=${want_patch:0:9}"
    echo "  device   : git=${have_git:0:9} patcher=${have_patch:0:9}"
  else
    echo "Device already reports target FwVer ($CUR_FWVER) and identical provenance"
    echo "  (git=${want_git:0:9} patcher=${want_patch:0:9}) — nothing to do."
    exit 0
  fi
fi
echo "Target FwVer: $TARGET_FWVER (current $CUR_FWVER)"

# Idle/camera check (protocol code 286). Rebooting while a camera is mid-capture
# abandons an exposure and leaves the output unrecoverable, so refuse unless
# --allow-busy is given. A missing reply means nothing is answering, i.e. idle.
wire_send() { # $1 = wire frame; prints the device reply (may be empty)
  local frame="$1" rc
  if command -v nc >/dev/null 2>&1; then
    printf '%s' "$frame" | timeout 8 nc "$HOST" "$GIMBAL_PORT" 2>/dev/null
    rc=$?
  else
    timeout 8 bash -c '
      exec 3<>/dev/tcp/"$1"/"$2" || exit 1
      printf "%s" "$3" >&3 || exit 1
      exec 4<&3; exec 3>&-; sleep 1; cat <&4 2>/dev/null
    ' _ "$HOST" "$GIMBAL_PORT" "$frame"
    rc=$?
  fi
  # A timeout (124) means the frame was delivered and the device simply kept the
  # socket open, which is normal here.
  [ "$rc" -eq 0 ] || [ "$rc" -eq 124 ]
}
# sub=2 payload=-100 is the read form that reliably returns a 286 frame. The bare
# '1&286&0&#' this used to send returned one frame in eight seconds against the same
# head (measured 2026-12-03 with scripts/poll-camera-state.py), so the check below
# almost always saw no 286 frame at all and fell through to "Idle - OK" whatever the
# camera was doing. A gate that cannot see the state it is guarding is not a gate.
CAMSTATE_RAW="$(wire_send '1&286&2&-100#' | tr -d '\r')"
# The wire port multiplexes the device's continuous telemetry onto any socket it
# accepts, so a 286 query also returns whatever is already buffered: 284 gimbal
# state and 517 attitude frames. That noise is not a camera answer. Read only the
# 286 frame; if there is none, nothing answered the camera query.
CAMSTATE="$(printf '%s' "$CAMSTATE_RAW" | tr '#' '\n' | { grep -E '^286@' || true; } | head -1)"
echo "Camera state (286 frame): ${CAMSTATE:-<none; telemetry-only reply>}"
# The decision itself lives in camera-state-gate.sh so tests/test-camera-state-gate.sh
# can exercise every branch with synthetic frames. It gates a NAND reflash.
GATE_SH="$(dirname "$0")/camera-state-gate.sh"
if [ ! -f "$GATE_SH" ]; then
  echo "ERROR: camera preflight helper missing at $GATE_SH — refusing to flash." >&2
  echo "       Without it there is no way to check the camera state, and continuing" >&2
  echo "       would reboot the head blind. Restore the script before retrying." >&2
  exit 3
fi
. "$GATE_SH"
camera_state_gate "$CAMSTATE" "$CAMSTATE_RAW" "$ALLOW_BUSY" || exit 3

# --- 2. Stage ----------------------------------------------------------------
echo "--- [2/6] Staging FwPkt/ tree to /app/sd/FwPkt/ ---"
# Remove any existing partial tree first (clean slate)
ssh -o BatchMode=yes "$SSH" 'grep -q "^/dev/mmcblk0p1 /app/sd [^ ]* rw," /proc/mounts && rm -rf /app/sd/FwPkt'

# Stream the tree.
#
# ServerAliveCountMax must be raised here. The default is 3, so with
# ServerAliveInterval=10 ssh tears the session down after 30 s of silence -- and
# the remote side *is* silent for that long, because `tar xzf` plus `sync` on a
# vfat card runs at ~2.1 MB/s, so an 86 MB tree takes ~40 s with nothing written
# to stdout. The default settings therefore kill a transfer that is progressing
# normally. Observed on .106: "Timeout, server 192.168.0.1 not responding" /
# "tar: -: Wrote only 2048 of 10240 bytes", with the device never rebooting and
# a truncated tree left at /app/sd/FwPkt. 10 s x 60 = 600 s of tolerance.
echo "Streaming $(du -sh "$FWPKT_DIR" | cut -f1) to device..."
tar czf - -C "$BUILD_DIR" FwPkt | \
  ssh -o BatchMode=yes -o ServerAliveInterval=10 -o ServerAliveCountMax=60 \
      "$SSH" 'grep -q "^/dev/mmcblk0p1 /app/sd [^ ]* rw," /proc/mounts && tar xzf - -C /app/sd && sync'
echo "Staged. Verifying on-device layout..."
ssh -o BatchMode=yes "$SSH" 'ls /app/sd/FwPkt/ && echo OK'

# A short tree is the failure this whole phase exists to prevent: vfat here is
# mounted errors=continue, so a truncated write can look like a completed one.
# Compare total apparent bytes on-device against local before trusting the stage.
# Apparent bytes, not disk usage: ext4 and FAT32 allocate at different
# granularities, so `du -sk` would disagree across the two even for a byte-perfect
# copy. Summing `ls -l` field 5 is metadata-only (no re-read of 86 MB) and immune
# to `find -exec ... +` batching, which matters because the device runs BusyBox
# 1.26.2 -- it has no `find -printf`, and `wc -c` prints no "total" label when a
# batch holds exactly one file. Phase 3's firmwareInfo MD5 pass remains the
# authoritative content check; this only catches a short tree early enough to
# remove it before the on-boot watcher can consume it.
LOCAL_BYTES="$(find "$FWPKT_DIR" -type f -exec ls -l {} + 2>/dev/null | awk '{s+=$5} END{print s+0}')"
REMOTE_BYTES="$(ssh -o BatchMode=yes "$SSH" 'cd /app/sd/FwPkt 2>/dev/null && find . -type f -exec ls -l {} + 2>/dev/null | awk "{s+=\$5} END{print s+0}"' | tr -dc '0-9')"
echo "Staged tree: ${REMOTE_BYTES:-0} bytes on device vs ${LOCAL_BYTES} bytes local"
if [ "${LOCAL_BYTES:-0}" -eq 0 ]; then
  echo "ERROR: cannot total local $FWPKT_DIR; refusing to stage blind." >&2
  exit 3
fi
if [ "${REMOTE_BYTES:-0}" -lt "$LOCAL_BYTES" ]; then
  echo "ERROR: staged tree is short (${REMOTE_BYTES:-0} bytes vs $LOCAL_BYTES)." >&2
  echo "       Removing /app/sd/FwPkt so the watcher cannot consume a partial" >&2
  echo "       packet, then aborting before any reboot." >&2
  ssh -o BatchMode=yes "$SSH" 'rm -rf /app/sd/FwPkt; sync' || true
  exit 4
fi

# Remove any stray zip/partial transfer left by an earlier attempt. The watcher
# consumes the tree, but a stale FwPkt.zip beside it has caused ambiguous runs and
# in one case an uncontrolled reboot mid-transfer.
ssh -o BatchMode=yes "$SSH" 'rm -f /app/sd/FwPkt.zip /app/sd/FwPkt.zip.part 2>/dev/null; true'
echo "Stray FwPkt.zip/.part cleared."

# --- 3. Verify MD5s ----------------------------------------------------------
# NOTE: the device runs busybox sh (no bash). The script below is POSIX-only.
echo "--- [3/6] Verifying firmwareInfo MD5s on-device ---"
ssh -o BatchMode=yes "$SSH" 'sh -s' << 'VERIFY_EOF'
set -e
cd /app/sd/FwPkt
FAIL=0
while IFS= read -r line; do
  # Parse: "KEY size:N;KEY MD5:hash;"
  key=$(echo "$line" | sed -n "s/^\([a-zA-Z0-9]*\) size:.*/\1/p")
  [ -z "$key" ] && continue
  expected_md5=$(echo "$line" | sed -n "s/.*${key} MD5:\\([0-9a-fA-F][0-9a-fA-F]*\\);.*/\\1/p")
  # Find the file: camera/KEY[.ubifs] or gimbal/KEY_*.bin
  file=""
  if [ -f "camera/$key" ]; then file="camera/$key"
  elif [ -f "camera/${key}.ubifs" ]; then file="camera/${key}.ubifs"
  elif [ -f "gimbal/${key}_2.0.0.22.bin" ]; then file="gimbal/${key}_2.0.0.22.bin"
  else
    # Try glob for gimbal files
    file=$(ls gimbal/"${key}"_*.bin 2>/dev/null | head -1 || true)
  fi
  if [ -z "$file" ] || [ ! -f "$file" ]; then
    echo "  MISSING: $key (expected MD5 $expected_md5)"
    FAIL=1; continue
  fi
  actual_md5=$(md5sum "$file" | cut -d" " -f1)
  if [ "$actual_md5" = "$expected_md5" ]; then
    echo "  OK: $key ($actual_md5)"
  else
    echo "  MISMATCH: $key expected=$expected_md5 actual=$actual_md5"
    FAIL=1
  fi
done < firmwareInfo
if [ $FAIL -eq 0 ]; then
  echo "All MD5s verified. Ready to trigger."
else
  echo "MD5 verification FAILED." >&2
  exit 1
fi
VERIFY_EOF

# --- 4. Trigger --------------------------------------------------------------
if [ "$SKIP_TRIGGER" = "1" ]; then
  echo "--- [4/6] SKIPPED (--skip-trigger) ---"
else
  echo "--- [4/6] Triggering reboot (on-boot watcher will run SP_UpgradeCheckFw) ---"
  # Record uptime so we can prove the device actually booted fresh. An AP-link
  # flap makes SSH disappear for minutes while the box keeps running; treating
  # that as a reboot is how a .67 install was reported as done when it never ran.
  UPTIME_BEFORE="$(timeout "$((SSH_CONNECT_TIMEOUT + 5))" ssh -o BatchMode=yes \
      -o ConnectTimeout="$SSH_CONNECT_TIMEOUT" "$SSH" 'awk "{print int(\$1)}" /proc/uptime' 2>/dev/null || echo "")"
  echo "Uptime before reboot: ${UPTIME_BEFORE:-<unknown>}s"
  # SSH can disconnect on reboot. Require proof that the SD was released.
  reboot_rc=0
  reboot_log=$(ssh -o BatchMode=yes "$SSH" 'sh -s' < "$(dirname "$0")/clean-sd-reboot.sh") || reboot_rc=$?
  printf '%s\n' "$reboot_log"
  if ! grep -qx POLARIS_SD_UNMOUNTED <<< "$reboot_log" || [[ "$reboot_rc" != 0 && "$reboot_rc" != 255 ]]; then
      echo "ERROR: clean SD reboot unconfirmed. Check mount, diagnostics and staged files before retrying." >&2
      exit 5
  fi
  echo "Reboot sent. Device will be dark for 5-10 min (NAND reflash)."
fi

# --- 5. Wait -----------------------------------------------------------------
if [ "$SKIP_TRIGGER" = "1" ] || [ "$SKIP_VERIFY" = "1" ]; then
  echo "--- [5/6] SKIPPED ---"
else
  echo "--- [5/6] Waiting up to ${MAX_WAIT}s for device to return ---"
  # Phase A: wait for the device to actually go DOWN (reboot in progress).
  # Without this, a fast first probe can succeed before the reboot takes
  # effect and we'd "confirm" against a half-rebooted box.
  echo "  Phase A: waiting for device to go dark..."
  # Deliberately a single SHORT probe, not ssh_probe: here a fast negative is the
  # evidence we want (the box is dark because it is reflashing). Retrying would
  # make "dark" indistinguishable from "flapping" and blow the 60 s budget.
  down=0
  while [ $down -lt 60 ]; do
    if ! timeout 10 ssh -o BatchMode=yes -o ConnectTimeout=8 "$SSH" 'true' 2>/dev/null; then
      down=999; break
    fi
    sleep 5
    down=$(( down + 5 ))
  done
  if [ $down -ge 999 ]; then
    echo "  Device is dark (reboot in progress)."
  else
    echo "  WARN: device still up after 60s; reboot may not have taken. Continuing."
  fi
  # Phase B: wait for SSH to return (NAND reflash + boot, 5-10 min).
  elapsed=0
  while [ $elapsed -lt $MAX_WAIT ]; do
    if timeout "$((SSH_CONNECT_TIMEOUT + 5))" ssh -o BatchMode=yes \
         -o ConnectTimeout="$SSH_CONNECT_TIMEOUT" "$SSH" 'true' 2>/dev/null; then
      echo "Device back after ~${elapsed}s."
      break
    fi
    sleep 15
    elapsed=$(( elapsed + 15 ))
    [ $(( elapsed % 60 )) -eq 0 ] && echo "  ...still waiting (${elapsed}s)"
  done
  if [ $elapsed -ge $MAX_WAIT ]; then
    echo "WARN: device not back after ${MAX_WAIT}s."
    # Giving up here is usually the wrong call. The reboot was already sent, so the
    # flash may well have landed; abandoning now skips phase [7/7], which is what
    # leaves /app/astro and /app/network_telnetd.sh deleted with nothing to restore
    # them. Observed 2026-12-23 installing v138: the run ended at this WARN and the
    # rig stayed unreachable ~19h until a physical power cycle (#421). The PREFLIGHT_
    # ATTEMPTS retries below total only ~60-210s and are tuned for a transient AP
    # flap, not a device still booting from a NAND reflash, so they do not cover it.
    # Probe for a further bounded window first. This runs ONLY when the primary wait
    # timed out, so a device that returns normally is unaffected.
    if [ "$POST_TIMEOUT_GRACE" -gt 0 ]; then
      echo "  Grace window: probing for a further ${POST_TIMEOUT_GRACE}s before failing."
      grace=0
      while [ $grace -lt "$POST_TIMEOUT_GRACE" ]; do
        sleep 15
        grace=$(( grace + 15 ))
        if timeout "$((SSH_CONNECT_TIMEOUT + 5))" ssh -o BatchMode=yes \
             -o ConnectTimeout="$SSH_CONNECT_TIMEOUT" "$SSH" 'true' 2>/dev/null; then
          echo "Device back after ~$((MAX_WAIT + grace))s total (inside the grace window)."
          break
        fi
        [ $(( grace % 60 )) -eq 0 ] && echo "  ...grace still waiting (${grace}s of ${POST_TIMEOUT_GRACE}s)"
      done
      if [ $grace -ge "$POST_TIMEOUT_GRACE" ]; then
        echo "WARN: device still not back after ${MAX_WAIT}s + ${POST_TIMEOUT_GRACE}s grace. Best-effort verify follows."
      fi
    else
      echo "  Grace window disabled (--post-timeout-grace 0); best-effort verify follows."
    fi
  fi
  # Prove the reboot actually happened: a fresh boot resets /proc/uptime, whereas
  # an AP-link flap leaves it climbing. Fail closed rather than confirm against a
  # device that never reflashed.
  if [ -n "$UPTIME_BEFORE" ]; then
    # This read is the proof that a flash actually ran. Losing it to one transient
    # flap would discard a successful reflash, so it gets the same retry budget as
    # the preflight. It still fails closed (exit 5) if never obtained.
    UPTIME_AFTER=""
    for _ua in $(seq 1 "$PREFLIGHT_ATTEMPTS"); do
      UPTIME_AFTER="$(timeout "$((SSH_CONNECT_TIMEOUT + 5))" ssh -o BatchMode=yes \
        -o ConnectTimeout="$SSH_CONNECT_TIMEOUT" "$SSH" \
        'awk "{print int(\$1)}" /proc/uptime' 2>/dev/null || echo "")"
      [ -n "$UPTIME_AFTER" ] && break
      sleep "$PREFLIGHT_SLEEP"
    done
    if [ -z "$UPTIME_AFTER" ]; then
      echo "ERROR: cannot read uptime after reboot — cannot prove the flash ran." >&2
      # This abort is correct, but on its own it is dangerously incomplete. A reboot
      # has already been triggered and the flash may well have landed, in which case
      # appfs has been replaced and /app/astro plus its boot hook are gone -- and
      # because we exit here, phase [7/7] never reinstalls them. Nothing then starts
      # the astro stack at boot, so :8090 stays closed indefinitely, which reads as a
      # hung device rather than a half-finished install. Observed on 2026-12-23
      # installing v138: the log ends at this line and the rig stayed unreachable for
      # ~19h until a physical power cycle. Say what was left behind and how to finish
      # it, so the operator is not left guessing.
      echo "       The reboot was already sent, so the flash may have succeeded even" >&2
      echo "       though we cannot prove it. If it did, /app/astro and its boot hook" >&2
      echo "       were deleted and this run did NOT restore them: nothing starts the" >&2
      echo "       astro stack at boot, so port 8090 stays closed until the kit is" >&2
      echo "       re-installed. Do NOT read a live :80 on $HOST as evidence the head" >&2
      echo "       is up -- with the AP down that address can be answered by another" >&2
      echo "       device entirely (see docs/ISSUE-WBS-2026-11-14.md section 1.1)." >&2
      echo "       Recovery once ssh returns (do not re-flash first -- read FwVer and" >&2
      echo "       check for the hook, so you know whether the flash actually landed):" >&2
      echo "         ssh -o ConnectTimeout=$SSH_CONNECT_TIMEOUT $SSH_USER@$HOST \\" >&2
      echo "           'cat /app/FwVer; ls -l /app/network_telnetd.sh'" >&2
      if [ "$INSTALL_KIT" = "1" ] && [ -d "$BUILD_DIR/astro-bundle/COPY-TO-SD-CARD-ROOT/polaris-astro" ]; then
        echo "       Then finish the install (this is phase [7/7], skipped by this abort):" >&2
        echo "         $ROOT/scripts/release/install-astro-kit.sh $BUILD_DIR --no-indexes --reboot" >&2
      fi
      echo "       A NAND reflash plus kit install plus reboot can exceed ${MAX_WAIT}s;" >&2
      echo "       pass --max-wait 2400 on the next attempt if the device is slow to boot." >&2
      exit 5
    fi
    echo "Uptime after reboot: ${UPTIME_AFTER}s (was ${UPTIME_BEFORE}s)"
    if [ "$UPTIME_AFTER" -ge "$UPTIME_BEFORE" ]; then
      echo "ERROR: uptime did not reset (${UPTIME_BEFORE}s -> ${UPTIME_AFTER}s): the device never rebooted." >&2
      echo "       This is an AP-link flap, not a flash. Nothing was installed." >&2
      exit 5
    fi
    echo "Reboot confirmed by uptime reset."
  else
    echo "WARN: uptime before reboot unknown; cannot prove the flash ran from uptime alone."
  fi
  # Settle for polestar_app to finish init
  sleep 30
fi

# --- 6. Confirm --------------------------------------------------------------
if [ "$SKIP_VERIFY" = "1" ]; then
  echo "--- [6/6] SKIPPED (--skip-verify) ---"
else
  echo "--- [6/6] Confirming install ---"
  if [ -z "$EXPECTED_BUILD_ID" ]; then
    echo "ERROR: candidate build-source-provenance.txt has no build_id" >&2
    exit 4
  fi
  # /app/FwVer does not contain the build_id.  The old script compared the
  # wrong fields and turned a mismatch into a warning, which allowed a test
  # against 15i to be reported as a test of a later candidate.  Compare the
  # immutable build_id, both source commits, and the display version together.
  #
  # Issue #393: the astro kit is installed in phase 7, after this check, and its
  # stamp lives on the SD card which survives a flash.  Verifying it here compares
  # the new firmware against the *previous* candidate's kit, so under set -e a
  # fresh flash of any kit-bearing candidate aborted before phase 7 could run.
  # Defer only the kit comparison here and re-verify in full after installing it.
  VERIFY_ARGS=()
  if [ "$SKIP_TRIGGER" != "1" ] && [ "$INSTALL_KIT" != "0" ] \
     && [ -d "$BUILD_DIR/astro-bundle/COPY-TO-SD-CARD-ROOT/polaris-astro" ]; then
    VERIFY_ARGS+=(--defer-kit-check)
  fi
  if [ "$STOCK_TARGET" = 1 ]; then
    python3 "$ROOT/scripts/verify-device-install.py" --build-dir "$BUILD_DIR" \
      --host "$HOST" --ssh-user "$SSH_USER"
    ssh -o BatchMode=yes "$SSH" 'test ! -e /app/lib/stage2 && test ! -e /app/astro && test ! -e /app/openpolaris-libgphoto2-provenance.txt'
  else
  "$(dirname "$0")/../verify-installed-build.sh" "$BUILD_DIR" \
    --host "$HOST" --ssh-user "$SSH_USER" \
    "${VERIFY_ARGS[@]+"${VERIFY_ARGS[@]}"}"

  fi

  # Check Mlog for the upgrade result
  UPGRADE_LOG="$(ssh -o BatchMode=yes "$SSH" 'grep -aiE "CHECK_FW|UPGRADE|FwVer|SP_UpgradeCheckFw" /app/Mlog.txt 2>/dev/null | tail -10' || true)"
  if [ -n "$UPGRADE_LOG" ]; then
    echo "Recent upgrade log lines:"
    echo "$UPGRADE_LOG" | sed 's/^/  /'
  fi
fi

echo
echo "=== release-fwpkt.sh complete ==="

# Leave a machine-readable handoff beside the candidate only after the full
# install path has passed.  The build step deliberately starts this file at
# `not-installed`; never turn a staged-only or fire-and-forget run into an
# installed claim.
if [ "$SKIP_TRIGGER" = "0" ] && [ "$SKIP_VERIFY" = "0" ]; then
  DEVICE_FWVER="$(ssh -o BatchMode=yes "$SSH" 'cat /app/FwVer 2>/dev/null' | tr -d '\r\n')"
  VERIFIED_AT="$(date -u +%FT%TZ)"
  {
    echo "build_id=$EXPECTED_BUILD_ID"
    echo "target=$SSH"
    echo "display_fwver=$TARGET_FWVER"
    echo "device_fwver=$DEVICE_FWVER"
    echo "zip_sha256=$ACTUAL_ZIP_SHA256"
    echo "uptime_before=${UPTIME_BEFORE:-unknown}"
    echo "uptime_after=${UPTIME_AFTER:-unknown}"
    echo "verified_at=$VERIFIED_AT"
    echo "install_status=installed-verified"
  } > "$BUILD_DIR/install-receipt.txt"
  {
    echo "build_id=$EXPECTED_BUILD_ID"
    echo "install_command=./scripts/release/release-fwpkt.sh $BUILD_DIR"
    echo "install_status=installed-verified"
    echo "verified_at=$VERIFIED_AT"
  } > "$BUILD_DIR/install-status.txt"
  echo "Install receipt: $BUILD_DIR/install-receipt.txt"
  echo "Install status: installed-verified"
fi

# --- 7. Astro kit ------------------------------------------------------------
# A flash replaces appfs, and /app/astro plus its boot hook live there, so the
# plate solver and everything that starts it are gone the moment the new
# firmware boots. The device then reports the right FwVer with port 8090 closed,
# which reads as a good install. Install the kit here so it cannot be forgotten;
# --reboot lets the new boot hook run, since install_astro.sh only registers it.
if [ "$SKIP_TRIGGER" = "1" ]; then
  echo "(staged only, no flash performed; the astro kit is left untouched)"
elif [ "$INSTALL_KIT" = "0" ]; then
  if [ -d "$BUILD_DIR/astro-bundle/COPY-TO-SD-CARD-ROOT/polaris-astro" ]; then
    echo "WARN: --no-kit given, and the flash just removed /app/astro and its boot"
    echo "      hook. Port 8090 stays closed until the kit is re-installed:"
    echo "        ./scripts/release/install-astro-kit.sh $BUILD_DIR"
  fi
elif [ -d "$BUILD_DIR/astro-bundle/COPY-TO-SD-CARD-ROOT/polaris-astro" ]; then
  echo
  echo "--- [7/7] Installing the astro kit (a flash removed it) ---"
  "$ROOT/scripts/release/install-astro-kit.sh" "$BUILD_DIR" \
    --host "$HOST" --ssh-user "$SSH_USER" --no-indexes --reboot
  # Close out the kit comparison deferred in phase 6 (issue #393). Without this
  # the release would finish having never proven the kit matches the candidate,
  # which is the exact silent-stale-kit failure the check exists to prevent.
  echo "--- [7/7] Re-verifying identity now that the kit is installed ---"
  "$(dirname "$0")/../verify-installed-build.sh" "$BUILD_DIR" \
    --host "$HOST" --ssh-user "$SSH_USER"
else
  echo "(no astro kit in this candidate; nothing further to install)"
fi
