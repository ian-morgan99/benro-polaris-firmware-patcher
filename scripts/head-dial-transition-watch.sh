#!/usr/bin/env bash
# Capture the dial off-B transition for #412: dial position + 268 shutter list together.
# Reads only: polls /api/exposure-mode and sends opcode 268 (shutter-options get), which is
# what the webui itself issues on every poll. No camera write, no shutter fired.
# Override the destination with DIAL_WATCH_LOG=/path/to/log.
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
LOG=${DIAL_WATCH_LOG:-$SCRIPT_DIR/../docs/evidence/k1ii-dial-offb-v139-20261224/dial-transition.log}
mkdir -p "$(dirname "$LOG")"
echo "# dial off-B transition watch, started $(date -u +%FT%TZ), head=$(curl -sS -m 8 -A 'VSCode-LMStudio-Bridge' http://192.168.0.1:8090/api/version 2>/dev/null | head -c 80)" > "$LOG"
prev=""
for i in $(seq 1 360); do
  EM=$(curl -sS -m 8 -A 'VSCode-LMStudio-Bridge' http://192.168.0.1:8090/api/exposure-mode 2>/dev/null)
  RAW=$(printf '%s' "$EM" | sed -n 's/.*"exposure_mode_raw":\([0-9]*\).*/\1/p')
  CHG=$(printf '%s' "$EM" | sed -n 's/.*"changeable":\([0-9]*\).*/\1/p')
  curl -sS -m 8 -A 'VSCode-LMStudio-Bridge' -X POST http://192.168.0.1:8090/api/link/send \
    -H 'Content-Type: application/x-www-form-urlencoded' \
    --data-urlencode 'cmd=268' --data-urlencode 'args=' --data-urlencode 'confirm=0' >/dev/null 2>&1
  sleep 3
  L=$(curl -sS -m 8 -A 'VSCode-LMStudio-Bridge' http://192.168.0.1:8090/api/link 2>/dev/null \
      | python3 -c "import sys,json;d=json.load(sys.stdin);o=d.get('opcodes',{}).get('268');print(o['args'] if o else 'NONE')" 2>/dev/null)
  N=$(printf '%s' "$L" | awk -F'R:' 'NF>1 {split($2,a,";"); n=split(a[1],v,","); for(i=1;i<=n;i++) if(length(v[i])) c++} END {print c+0}')
  LINE="raw=$RAW changeable=$CHG nvals=$N 268=$L"
  if [ "$LINE" != "$prev" ]; then
    echo "$(date -u +%H:%M:%S) CHANGE $LINE" >> "$LOG"
    prev="$LINE"
  else
    echo "$(date -u +%H:%M:%S) same   raw=$RAW nvals=$N" >> "$LOG"
  fi
  sleep 2
done
echo "DONE $(date -u +%FT%TZ)" >> "$LOG"
