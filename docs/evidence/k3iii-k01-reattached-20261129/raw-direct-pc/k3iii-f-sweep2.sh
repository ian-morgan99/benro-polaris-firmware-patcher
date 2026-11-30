#!/bin/bash
# Corrected K-3 III F1-F7 re-qualification on v121 (direct-PC, same methodology as #388's v115 sweep).
# Fixes two bugs in the first attempt:
#   1) exit codes were taken from a grep pipeline, not gphoto2 -> now captured directly
#   2) values parsed from "Value:" but gphoto2 prints "Current:" -> now parses Current
# Read-mostly. Writes are limited to manualfocusdrive probes that are restored, and one capture-image
# with capturetarget=Internal RAM (verified before running) so nothing is written to the SD card.
P=/tmp/k1ii-harness-run/v121-host-driver-prefix
export LD_LIBRARY_PATH=$P/lib IOLIBS=$P/lib/libgphoto2_port/0.12.2 CAMLIBS=$P/lib/libgphoto2/2.5.34
CAM="Pentax K-3 Mark III (MTP mode)"
PORT="usb:001,005"
OUT=/tmp/k3iii-v121-sweep.tsv
LOG=/tmp/k3iii-v121-sweep.log
: > "$OUT"; : > "$LOG"

# run gphoto2, keep true exit code, strip driver chatter from the captured output only
gp() {
  local out rc
  out=$(timeout 150 gphoto2 --camera "$CAM" --port "$PORT" "$@" 2>&1); rc=$?
  printf '\n--- gphoto2 %s -> rc=%d ---\n%s\n' "$*" "$rc" "$out" >> "$LOG"
  GP_RC=$rc; GP_OUT="$out"
  return $rc
}
cur()   { gp --get-config="$1"; echo "$GP_OUT" | awk -F': ' '/^Current:/{print $2}'; }
typ()   { gp --get-config="$1"; echo "$GP_OUT" | awk -F': ' '/^Type:/{print $2}'; }
ro()    { gp --get-config="$1"; echo "$GP_OUT" | awk -F': ' '/^Readonly:/{print $2}'; }
choices(){ gp --get-config="$1"; echo "$GP_OUT" | awk -F': ' '/^Choice:/{printf "%s|",$2}'; }
row()   { printf "%s\t%s\t%s\n" "$1" "$2" "$3" | tee -a "$OUT"; }

echo "=== K-3 III F1-F7 re-qualification on v121, $(date -u +%FT%TZ) ==="
gp --list-config; row BASELINE list-config "count=$(grep -c '^/' <<<"$GP_OUT") rc=$GP_RC"

for c in capturetarget autofocus bulb autofocusdrive manualfocusdrive imageformat imagequality focuspeaking liveviewzoom; do
  t=$(typ "$c"); r=$(ro "$c"); v=$(cur "$c")
  if [ -z "$t" ]; then row WIDGET "$c" "MISSING (rc=$GP_RC)"; else
    row WIDGET "$c" "type=$t readonly=$r current='${v}' rc=$GP_RC"
  fi
done

# F1: autofocusdrive present and driveable on old-focus bodies (#359)
row F1 autofocusdrive "type=$(typ autofocusdrive) readonly=$(ro autofocusdrive)"

# F2/F3: manualfocusdrive RANGE - out-of-range must be rejected, in-range accepted
base=$(cur manualfocusdrive); row MF baseline "current='${base}'"
for probe in 0 1 -1 65535; do
  gp --set-config="manualfocusdrive=$probe"; rc=$GP_RC
  err=$(echo "$GP_OUT" | grep -iE "error|not supported|invalid|range" | head -1 | tr -s ' ')
  row MF "set=$probe" "rc=$rc ${err:-clean}"
done
if [ -n "$base" ]; then gp --set-config="manualfocusdrive=$base"; row MF restore "rc=$GP_RC now='$(cur manualfocusdrive)'"; else row MF restore "skipped: baseline empty"; fi

# F4/F5: focuspeaking / liveviewzoom presence (reported MISSING on v115)
for c in focuspeaking liveviewzoom; do
  t=$(typ "$c")
  [ -z "$t" ] && row "$c" presence "MISSING from config tree (rc=$GP_RC)" \
              || row "$c" presence "present type=$t choices=$(choices "$c")"
done

# F6: imageformat / imagequality surface (#386 blocks writes on K-1 II)
for c in imageformat imagequality; do
  row "$c" surface "current='$(cur "$c")' choices=$(choices "$c") readonly=$(ro "$c")"
done

# F7: capturetarget must offer Internal RAM (needed so bulb tests never touch the card)
row F7 capturetarget "current='$(cur capturetarget)' choices=$(choices capturetarget)"

# F9: capture in MTP mode. Only run if capturetarget is Internal RAM, so nothing lands on the SD card.
ct=$(cur capturetarget)
if [ "$ct" = "Internal RAM" ]; then
  gp --capture-image; rc=$GP_RC
  name=$(echo "$GP_OUT" | grep -oE "Saving image in subdirectory.*|/\S+\.(JPG|DNG)|Camera file structure" | head -1)
  row F9 capture-image "rc=$rc ${name:-no-path-reported}"
else
  row F9 capture-image "SKIPPED: capturetarget='$ct' (would write to card)"
fi
echo "=== done; full log: $LOG ==="
