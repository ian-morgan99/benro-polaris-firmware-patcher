#!/usr/bin/env bash
# pull-mlog-clog.sh — pull Mlog/Clog + device state from a Benro Polaris gimbal.
#
# Run this on the machine that is joined to the gimbal's own AP (polaris_d13e86,
# BSSID prefix 48:E7:DA). The gimbal answers at root@192.168.0.1 — but so does
# your home router, so the script verifies device identity before trusting
# anything (see .github/skills/polaris-debugging/SKILL.md §2).
#
# Usage:
#   ./scripts/pull-mlog-clog.sh [--session NNNNNN] [user@host] [output-dir]
#   ./scripts/pull-mlog-clog.sh root@192.168.0.1 /tmp/polaris-logs
#   ./scripts/pull-mlog-clog.sh --session 000064 root@192.168.0.1 /tmp/polaris-logs
#
# Output: <output-dir>/polaris-logs-<timestamp>.tar.gz containing:
#   meta.txt          — identity check, FwVer, provenance, uptime, ps, mounts, USB/network state
#   dmesg.txt         — kernel USB/storage/crash ring buffer at collection time
#   stage2-crash.log  — persistent pgphoto crash records, if present
#   pgphoto-maps.txt  — loaded pgphoto mappings, if pgphoto is running
#   system-log/       — up to 25 recent logs per stream plus error/access logs,
#                       or only the explicitly requested pair and its sidecars
#   sd-root-listing   — what is at the SD root (FwPkt staging state)
set -euo pipefail

SESSION=""
if [[ ${1:-} == --session ]]; then
  SESSION=${2:-}
  if [[ ! $SESSION =~ ^[0-9]{6}$ ]]; then
    echo "Expected a six-digit SD log session, e.g. --session 000064" >&2
    exit 2
  fi
  shift 2
fi
HOST="${1:-root@192.168.0.1}"
OUTDIR="${2:-/tmp/polaris-logs}"
TS="$(date -u +%Y%m%d-%H%M%S)"
TS+=${SESSION:+-session-$SESSION}
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$OUTDIR"

echo "==> 1/4 identity check (must be the gimbal, not the router)..."
ssh -o ConnectTimeout=10 -o BatchMode=yes "$HOST" \
  'cat /app/FwVer; ls /app/bin/polestar_app /app/bin/pgphoto' || {
    echo "FAILED: $HOST is not answering like a Polaris gimbal." >&2
    echo "  - Are you joined to the polaris_* AP (BSSID 48:E7:DA...), not your home Wi-Fi?" >&2
    echo "  - Is the gimbal awake? (BT wake per .github/skills/fwpkt-update-flow/SKILL.md)" >&2
    exit 1
}

echo "==> 2/4 collecting device state..."
ssh -o BatchMode=yes "$HOST" '{
  echo "== identity =="
  cat /app/FwVer
  uname -a
  uptime
  echo "== provenance =="
  cat /app/openpolaris-libgphoto2-provenance.txt 2>/dev/null || echo "(no provenance file)"
  echo "== processes =="
  ps | grep -E "polestar|pgphoto" | grep -v grep
  P=$(cat /var/run/openpolaris-pgphoto.pid 2>/dev/null)
  case "$P" in ""|*[!0-9]*) ;; *)
    ls -l "/proc/$P/exe" "/proc/$P/cwd" 2>&1
    ls -ld "/proc/$P/cwd/../lib/libgphoto2_port/0.12.0" 2>&1
  esac
  echo "== mounts (SD card) =="
  cat /proc/mounts | grep -E "mmcblk|/app/sd" || true
  echo "== USB =="
  lsusb 2>/dev/null || true
  echo "== network sockets =="
  cat /proc/net/tcp /proc/net/tcp6 2>/dev/null || true
  echo "== sd root =="
  ls -la /app/sd 2>/dev/null || echo "(SD not mounted at /app/sd)"
}' > "$STAGE/meta.txt" 2>&1
for log in Mlog Clog; do
  if ! ssh -o BatchMode=yes "$HOST" "cat /app/$log.txt" > "$STAGE/$log-current.txt"; then
    [[ -n $SESSION ]] || exit 1
    echo "/app/$log.txt unavailable or incomplete. See the selected SD session." \
      | tee -a "$STAGE/meta.txt" >&2
  fi
done
ssh -o BatchMode=yes "$HOST" 'dmesg 2>&1' > "$STAGE/dmesg.txt" ||
  printf '%s\n' '(dmesg unavailable)' > "$STAGE/dmesg.txt"
ssh -o BatchMode=yes "$HOST" 'cat /app/stage2-crash.log 2>&1' > "$STAGE/stage2-crash.log" ||
  printf '%s\n' '(no /app/stage2-crash.log)' > "$STAGE/stage2-crash.log"
ssh -o BatchMode=yes "$HOST" 'P=$(ps 2>/dev/null | grep pgphoto.stage2ondisk | grep -v grep | awk "{print \$1}" | head -1); if [ -n "$P" ]; then cat /proc/$P/maps; else echo "(pgphoto not running)"; fi' > "$STAGE/pgphoto-maps.txt" ||
  printf '%s\n' '(pgphoto maps unavailable)' > "$STAGE/pgphoto-maps.txt"
ssh -o BatchMode=yes "$HOST" 'ls -la /app/sd' > "$STAGE/sd-root-listing" 2>&1 || true

mkdir -p "$STAGE/system-log"
echo "==> 3/4 streaming Mlog/Clog from the SD card..."
if [[ -n $SESSION ]]; then
  # An older Mlog returned EIO on the v131 head, aborting the full tar.
  # Keep this opt-in and fail if either requested log is missing/unreadable.
  ssh -o BatchMode=yes "$HOST" "session=$SESSION;"'
    cd /app/sd/system/log || exit 1
    set -- "Mlog_$session.log" "Clog_$session.log"
    for f in "error_$session.log" "access_$session.log"; do
      [ -f "$f" ] && set -- "$@" "$f"
    done
    tar czf - "$@"
  ' | tar xzf - -C "$STAGE/system-log"
elif ssh -o BatchMode=yes "$HOST" 'test -d /app/sd/system/log'; then
  ssh -o BatchMode=yes "$HOST" '
    cd /app/sd/system/log || exit 1
    set -- $(ls -t Mlog_* 2>/dev/null | head -25) \
           $(ls -t Clog_* 2>/dev/null | head -25)
    for f in error_* access_*; do [ -f "$f" ] && set -- "$@" "$f"; done
    [ "$#" -gt 0 ] || exit 1
    tar czf - "$@"
  ' | tar xzf - -C "$STAGE/system-log"
else
  echo "SD card log dir /app/sd/system/log not found — is the card in the gimbal?" \
    > "$STAGE/system-log/MISSING.txt"
fi

echo "==> 4/4 packaging..."
tar czf "$OUTDIR/polaris-logs-$TS.tar.gz" -C "$STAGE" .
echo "OK: $OUTDIR/polaris-logs-$TS.tar.gz ($(du -h "$OUTDIR/polaris-logs-$TS.tar.gz" | cut -f1))"
echo "Drop it into docs/evidence/ (or hand it to the agent) with a note of what you were doing when the problem happened."
