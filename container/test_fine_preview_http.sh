#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
for tool in gcc python3; do command -v "$tool" >/dev/null || exit 77; done
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 astro/embed_webui.py astro/webui "$work/webui.h"
gcc -I"$work" -o "$work/preview" test_fine_preview_http.c \
    astro/polaris-{link,jog,prog,astro}.c -lm \
    -Wl,--wrap=astro_active,--wrap=plink_status,--wrap=plink_send
"$work/preview"
