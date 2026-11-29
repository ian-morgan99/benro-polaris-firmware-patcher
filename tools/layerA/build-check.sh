#!/usr/bin/env bash
# Compile-check every probe against a native libgphoto2 tree. No camera needed.
# Usage: ./build-check.sh [source-tree]   (default /home/ian/lgp-v117-src)
set -uo pipefail
SRC=${1:-/home/ian/lgp-v117-src}
cd "$(dirname "${BASH_SOURCE[0]}")"
[[ -d "$SRC/gphoto2" ]] || { echo "no libgphoto2 headers under $SRC"; exit 1; }
ok=0; bad=0
for f in *.c; do
  # test-*.c link the ptp2 camlib directly to exercise its internal helpers,
  # so they need -l:ptp2.so plus an rpath instead of the libgphoto2 link line.
  case "$f" in
    test-*.c)
      LINK=(-L"$SRC/b-native/camlibs/ptp2" -l:ptp2.so "-Wl,-rpath,$SRC/b-native/camlibs/ptp2")
      ;;
    *)
      LINK=(-L"$SRC/b-native/libgphoto2" -L"$SRC/b-native/libgphoto2_port/libgphoto2_port"
            -lgphoto2 -lgphoto2_port)
      ;;
  esac
  if gcc -Wall -Wextra -o "/tmp/layerA-check-${f%.c}" "$f" \
       -I"$SRC" -I"$SRC/gphoto2" "${LINK[@]}" 2>/tmp/layerA-check.err; then
    ok=$((ok+1))
  else
    bad=$((bad+1)); echo "FAIL: $f"; grep -E "error:" /tmp/layerA-check.err | head -3
  fi
done
printf 'compiled=%d failed=%d\n' "$ok" "$bad"
[[ $bad -eq 0 ]]
