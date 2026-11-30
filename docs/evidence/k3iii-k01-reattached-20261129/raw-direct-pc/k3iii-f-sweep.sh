#!/bin/bash
# K-3 III F1-F7 re-qualification on v121, direct-PC (same methodology as the v115 sweep in #388).
# READ-ONLY wherever possible. Writes are limited to write+readback+restore of the value we found.
P=/tmp/k1ii-harness-run/v121-host-driver-prefix
export LD_LIBRARY_PATH=$P/lib
export IOLIBS=$P/lib/libgphoto2_port/0.12.2
export CAMLIBS=$P/lib/libgphoto2/2.5.34
CAM="Pentax K-3 Mark III (MTP mode)"
PORT="usb:001,005"
OUT=/tmp/k3iii-f-sweep.tsv
: > "$OUT"

gp() { timeout 150 gphoto2 --camera "$CAM" --port "$PORT" "$@" 2>&1 | grep -vE '^\[pentax\]|^\[libgphoto2\]|^Observing|^Pentax init'; }

getval() { gp --get-config="$1" | awk -F': ' '/^Value:/{print $2}'; }
gettype() { gp --get-config="$1" | awk -F': ' '/^Type:/{print $2}'; }
getro()    { gp --get-config="$1" | awk -F': ' '/^Readonly:/{print $2}'; }

row() { printf "%s\t%s\t%s\n" "$1" "$2" "$3" >> "$OUT"; echo "$1 | $2 | $3"; }

echo "=== K-3 III F1-F7 re-qualification on v121 ($(date -u +%FT%TZ)) ==="
row ITEM CONFIG RESULT

# --- baseline: full config surface + widget shapes (F10 coverage baseline) ---
gp --list-config > /tmp/k3iii-v121-configs.txt 2>/dev/null
row BASELINE list-config "count=$(grep -c '^/' /tmp/k3iii-v121-configs.txt)"

for c in capturetarget autofocus bulb autofocusdrive manualfocusdrive \
         focuspeaking liveviewzoom imageformat imagequality; do
  t=$(gettype "$c"); ro=$(getro "$c"); v=$(getval "$c")
  row WIDGET "/main/*/$c" "type=${t:-MISSING} readonly=${ro:-?} value=${v:-<empty>}"
done

# --- F1: autofocusdrive on old-focus bodies (issue #359 fix) ---
af=$(getval autofocus)
row F1 autofocus-setting "current=$af"
before=$(gp --get-config=autofocusdrive; echo "rc=$?")
row F1 autofocusdrive-readback "rc=$(echo "$before" | grep -o 'rc=[0-9-]*')"

# --- F2/F3: manualfocusdrive RANGE behaviour (out-of-range must be rejected) ---
mf=$(getval manualfocusdrive)
row MF baseline-value "value=${mf:-<empty>}"
for probe in 0 1 -1 65535; do
  out=$(gp --set-config="manualfocusdrive=$probe"; echo "rc=$?")
  rc=$(echo "$out" | grep -o 'rc=[0-9-]*')
  err=$(echo "$out" | grep -iE 'error|not supported|invalid' | head -1)
  row MF "set=$probe" "$rc ${err:-no-error}"
done
# restore
[ -n "$mf" ] && gp --set-config="manualfocusdrive=$mf" >/dev/null 2>&1
row MF restore "value=$(getval manualfocusdrive)"

# --- F4/F5: focuspeaking + liveviewzoom (were reported MISSING on v115) ---
for c in focuspeaking liveviewzoom; do
  t=$(gettype "$c")
  if [ -z "$t" ]; then row "$c" presence "MISSING from config tree"; else
    vals=$(gp --get-config="$c" | awk -F': ' '/^Choice:/{print $2}' | tr '\n' ',' )
    row "$c" presence "present type=$t choices=${vals:-none}"
  fi
done

# --- F6: imageformat / imagequality writes (reported to fail on K-1 II too, #386) ---
for c in imageformat imagequality; do
  orig=$(getval "$c")
  row "$c" baseline "value=${orig:-<empty>}"
  choices=$(gp --get-config="$c" | awk -F': ' '/^Choice:/{print $2}' | tr '\n' '|')
  row "$c" choices "${choices:-none}"
done

# --- F7: capturetarget values (must include Internal RAM for bulb tests) ---
ct=$(gp --get-config=capturetarget)
row F7 capturetarget-choices "$(echo "$ct" | awk -F': ' '/^Choice:/{print $2}' | tr '\n' '|')"
row F7 capturetarget-current "$(getval capturetarget)"

# --- F9 (recorded, not a bug): capture in MTP mode ---
out=$(gp --capture-image; echo "rc=$?")
row F9 capture-image "$(echo "$out" | grep -o 'rc=[0-9-]*') $(echo "$out" | grep -iE 'error' | head -1)"

echo "=== done ==="
