#!/bin/sh
# No radio, browser, firmware, or external packages required.
set -eu
cd "$(dirname "$0")"
command -v node >/dev/null 2>&1 || exit 77
node --check astro/webui/app.js
node --check astro/webui/fine-preview.js
exec node test_webui_fine_preview.js
