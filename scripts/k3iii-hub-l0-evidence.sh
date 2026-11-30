#!/usr/bin/env bash
# k3iii-hub-l0-evidence.sh — record Layer-0 USB evidence for a K-3 III on Polaris.
#
# WHY THIS EXISTS
# On 2026-11-30 I concluded the K-3 III "never enumerated" on the rig. That was
# wrong: what was measured was *not enumerated on one physical path at one time*,
# tested through direct USB-C -- a port that has never enumerated any camera here
# (127 observations of Bus 002, all its own xHCI root hub 1d6b:0003). The body HAS
# enumerated and captured on Polaris behind the hub at 1-1.2
# (docs/evidence/o-v9p-capture-isolation-2026-09-16/SUMMARY.md: 25fb:0189, preview
# frames, 10 captures correlated 264/773, SP_0051.dng, preview restored).
# See issue #70 for the corrected reasoning and the full ordered procedure.
#
# This script records Layer-0 evidence ONLY. It deliberately does not run capture,
# AF or preview: those belong to layers L1-L3 and must not be attempted until the
# body is enumerated on the correct path. Running them against an absent device
# produces uninformative negatives -- which is exactly the mistake being corrected.
#
# Usage:
#   ./scripts/k3iii-hub-l0-evidence.sh [root@192.168.0.1] [outdir]
#
# Prerequisites (all enforced below, fail-closed):
#   - joined to the gimbal's own AP (polaris_*, BSSID 48:E7:DA...), not home Wi-Fi
#   - SSH to the head works (pull-mlog-clog.sh uses the same gate)
#   - the K-3 III is plugged into the HUB at 1-1.2, camera awake, in PTP mode
set -euo pipefail

HOST="${1:-root@192.168.0.1}"
OUTDIR="${2:-docs/evidence/k3iii-hub-l0-$(date -u +%Y%m%d-%H%M%S)}"
HUB_PATH="1-1.2"
K3III_ID="25fb:0189"

mkdir -p "$OUTDIR"
note() { printf '%s\n' "$*"; }
# Refusals print a machine-readable reason first. Tests assert on the verdict
# itself; asserting only that some string appears somewhere in the output is how a
# guard ends up passing while checking nothing (the check-af-fix.py failure mode).
refuse() { # refuse <reason-code> <message...>
  local code="$1"; shift
  printf 'REFUSE_REASON=%s\n' "$code" >&2
  printf 'FAILED: %s\n' "$*" >&2
  exit 1
}

# --- 1. Identity gate: the head, not the router -------------------------------
# 192.168.0.1 is also the TP-Link router (GoAhead-Webs, /login.html). Evidence
# collected from the router is worthless, so verify before collecting any.
note "==> 1/5 identity check (must be the gimbal, not the router)..."
IDENT="$(ssh -o ConnectTimeout=10 -o BatchMode=yes "$HOST" \
  'cat /app/FwVer 2>/dev/null; ls /app/bin/polestar_app /app/bin/pgphoto 2>/dev/null' )" \
  || refuse host_not_gimbal "$HOST is not answering like a Polaris gimbal.
  - joined to the polaris_* AP (BSSID 48:E7:DA...), not home Wi-Fi?
  - is the head awake? (BT wake per .github/skills/fwpkt-update-flow/SKILL.md)
  Note: this is an ACCESS condition, not a firmware or camera-support failure."
printf '%s\n' "$IDENT" > "$OUTDIR/identity.txt"

# --- 2. Runtime provenance ---------------------------------------------------
# /app/FwVer alone is a packet-level display stamp and proves nothing about the
# loaded stack (rig-identity-and-k3iii-port-20261127/FINDINGS.md section 1).
# v121's loaded stack IS already verified -- see
# docs/evidence/rig-provenance-v121-20261129/SUMMARY.md (maps, environ, four
# kit-vs-rig hashes, shadowing check, gate PASS). This step re-records it so a
# different build can be compared against that baseline instead of assumed equal.
note "==> 2/5 runtime provenance (FwVer is NOT sufficient)..."
ssh -o BatchMode=yes "$HOST" 'cat /app/openpolaris-libgphoto2-provenance.txt 2>/dev/null' \
  > "$OUTDIR/provenance.txt" || true
PID="$(ssh -o BatchMode=yes "$HOST" \
  'ps 2>/dev/null | grep pgphoto.stage2ondisk | grep -v grep | awk "{print \$1}" | head -1')" || true
if [ -n "${PID:-}" ]; then
  ssh -o BatchMode=yes "$HOST" "cat /proc/$PID/maps" > "$OUTDIR/pgphoto-maps.txt" || true
  # The wrapper environment is what proves the Stage-2 gate is preloaded and that both
  # search paths point at /app/lib/stage2. Recorded for v121 in
  # docs/evidence/rig-provenance-v121-20261129/SUMMARY.md; captured here so a later
  # build can be compared against it rather than assumed unchanged.
  ssh -o BatchMode=yes "$HOST" "tr '\0' '\n' < /proc/$PID/environ" \
    > "$OUTDIR/pgphoto-environ.txt" || true
  # Hash what is actually mapped, not what a manifest claims.
  ssh -o BatchMode=yes "$HOST" \
    "awk '{print \$6}' /proc/$PID/maps | grep -E '^/app/lib/(stage2/)?' | sort -u | xargs -r md5sum" \
    > "$OUTDIR/mapped-library-hashes.txt" || true
  # A system-path camlib would still be reachable if anything reset CAMLIBS.
  ssh -o BatchMode=yes "$HOST" 'ls -l /usr/lib/libgphoto2/*/ptp2.so 2>/dev/null || echo "(no system ptp2.so: no shadowing)"' \
    > "$OUTDIR/system-camlib-shadow-check.txt" || true
  note "    pgphoto pid=$PID; maps, environ, mapped-library hashes and shadow check recorded"
else
  note "    pgphoto NOT running -- record that; do not infer a camera fault from it"
fi

# --- 3. Layer-0: enumeration on the CORRECT path -----------------------------
note "==> 3/5 USB enumeration + topology (hub path $HUB_PATH is the only valid route)..."
ssh -o BatchMode=yes "$HOST" 'lsusb 2>/dev/null || usb_devices=$(cat /sys/bus/usb/devices/*/idVendor 2>/dev/null)' \
  > "$OUTDIR/lsusb.txt" || true
ssh -o BatchMode=yes "$HOST" 'for d in /sys/bus/usb/devices/*; do
    [ -e "$d/idVendor" ] || continue
    printf "%s %s:%s product=%s bMaxPower=%s speed=%s parent=%s\n" \
      "${d##*/}" "$(cat $d/idVendor)" "$(cat $d/idProduct)" \
      "$(cat $d/product 2>/dev/null)" "$(cat $d/bMaxPower 2>/dev/null)" \
      "$(cat $d/speed 2>/dev/null)" "$(cat $d/parent 2>/dev/null)"
  done' > "$OUTDIR/sysfs-topology.txt" || true
ssh -o BatchMode=yes "$HOST" 'dmesg 2>/dev/null | tail -120' > "$OUTDIR/dmesg-tail.txt" || true

if ! grep -q "$K3III_ID" "$OUTDIR/lsusb.txt" 2>/dev/null; then
  note "    $K3III_ID NOT enumerated."
  if grep -qE "1a40:0101|2109:2211" "$OUTDIR/lsusb.txt" 2>/dev/null; then
    refuse hub_present_body_absent "no K-3 III, but a hub IS present. Confirm the body
  is on hub port $HUB_PATH, awake, and in PTP mode (not MSC). Then re-run. Do NOT move
  it to direct USB-C: Bus 002 has never enumerated a camera on any firmware version.
  This is 'not enumerated on this path at this time' -- not unsupported, not
  unconnectable."
  else
    refuse wrong_port_no_hub "no K-3 III and no hub visible. The known-good route is the
  hub at $HUB_PATH. Direct USB-C cannot qualify this lane -- see issue #70 before
  drawing conclusions. This is 'not enumerated on this path at this time' -- not
  unsupported, not unconnectable."
  fi
fi
note "    $K3III_ID enumerated -- Layer 0 satisfied on this path."

# --- 4. Power: report observability, never infer VBUS -------------------------
# runtime_status=suspended and power/control=auto are RUNTIME-PM states, not proof
# about VBUS. This kernel exposes no port* dirs under 1-1:1.0 and
# /sys/class/regulator/* is empty (test-results-2026-11-29-k3iii-k01-k1ii.md:68).
note "==> 4/5 power observability (NOT a VBUS measurement)..."
{
  ssh -o BatchMode=yes "$HOST" 'for d in usb1 usb2 1-1 1-1.2; do
      p=/sys/bus/usb/devices/$d/power
      [ -d "$p" ] && printf "%s control=%s runtime_status=%s\n" \
        "$d" "$(cat $p/control 2>/dev/null)" "$(cat $p/runtime_status 2>/dev/null)"
    done' || true
  echo "--- port status dirs under 1-1:1.0 (absent => power unobservable) ---"
  ssh -o BatchMode=yes "$HOST" 'ls -d /sys/bus/usb/devices/1-1:1.0/port* 2>/dev/null || echo "(none)"' || true
  echo "--- /sys/class/regulator (empty => power unobservable) ---"
  ssh -o BatchMode=yes "$HOST" 'ls /sys/class/regulator/ 2>/dev/null | head || echo "(empty)"' || true
} > "$OUTDIR/power-observability.txt" 2>&1
if grep -qE "^\(none\)$|^\(empty\)$" "$OUTDIR/power-observability.txt"; then
  note "POWER_VBUS=unobservable"
  note "    per-port VBUS is UNOBSERVABLE on this kernel: runtime_status and power/control
    are runtime-PM states, not proof about VBUS. Report power as unobservable --
    never as absent, and never as 'no USB power'."
fi

# --- 5. Logs: current AND rotated --------------------------------------------
note "==> 5/5 Mlog/Clog (current + rotated)..."
ssh -o BatchMode=yes "$HOST" 'cat /app/Mlog.txt 2>/dev/null' > "$OUTDIR/Mlog-current.txt" || true
ssh -o BatchMode=yes "$HOST" 'cat /app/Clog.txt 2>/dev/null' > "$OUTDIR/Clog-current.txt" || true
if ssh -o BatchMode=yes "$HOST" 'test -d /app/sd/system/log'; then
  ssh -o BatchMode=yes "$HOST" 'cd /app/sd/system/log && ls -1 | head -60' > "$OUTDIR/log-inventory.txt" || true
  # Rotated logs cover a window: absence of a string in them cannot support "never".
  ssh -o BatchMode=yes "$HOST" 'cd /app/sd/system/log && tar cf - . 2>/dev/null' \
    | tar xf - -C "$OUTDIR" 2>/dev/null || true
else
  note "    /app/sd/system/log absent -- rotated logs not available"
fi

cat > "$OUTDIR/README.md" <<EOF
# K-3 III Layer-0 evidence, hub path $HUB_PATH

Collected $(date -u +%FT%TZ) from $HOST.

Identity: $OUTDIR/identity.txt · provenance: provenance.txt · mapped hashes: mapped-library-hashes.txt

## Scope of this bundle
Layer 0 (USB enumeration) only. Layers L1-L3 (pgphoto init, Stage-2/daemon,
Benro Connect/OpenPolaris) are NOT exercised here and must not be judged from it.

## Reading rules
- \`FwVer\` alone is a packet display stamp; use provenance.txt + pgphoto-maps.txt.
- power-observability.txt is NOT a VBUS measurement. If port status dirs and
  regulators are absent, report power as **unobservable**, never "no power".
- Rotated logs cover a window. Absence of a string in them does not support "never".
- A failure here means "not enumerated on this path at this time" -- it does NOT
  mean unsupported or unconnectable. The body has enumerated and captured on
  Polaris before (issue #70, o-v9p SUMMARY).

## Next steps only if $K3III_ID is present
Per issue #70: camera-ready detection -> full config tree -> one setting
write/read-back/restore -> AF -> preview and restoration -> two ordinary captures
(complete 264 lifecycle, attributable 773 events, two distinct published files,
returned control, stable USB identity) -> only then reconnect/hotplug.
EOF
note "==> wrote $OUTDIR"
