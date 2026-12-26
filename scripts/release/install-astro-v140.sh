#!/usr/bin/env bash
# Resume helper for installing astro-v140 once the head is powered on again, then
# running the camera checks that install unblocks.
#
# Written during the session that produced 07f1f5b and b1cd50b, when the install
# was blocked because the head was off. It exists so the sequence is one command
# rather than a re-derivation, and so the reachability check is not skipped --
# see the note below about why "ping answers" does not mean "the head is there".
#
# Usage: ./out/install-v140.sh [--skip-trigger] [--no-camera-checks]
#   --skip-trigger      stage + verify only, do not reboot (pass-through to installer)
#   --no-camera-checks  install only; skip the post-install camera probes
set -euo pipefail

REPO="/home/ian/Documents/VSCodeProjects/BenroPolarisPatcher"
CAND="$REPO/out/astro-v140-httpd-body-deadline-20261226"
AP="polaris_d13e86"
HEAD="192.168.0.1"

[ -d "$CAND" ] || { echo "ERROR: candidate missing: $CAND" >&2; exit 1; }
python3 -c "import json,sys;json.load(open('$CAND/release-change-manifest.json'))" \
  || { echo "ERROR: candidate manifest unreadable" >&2; exit 1; }

# Reachability must be proven on the AP, not by ping. ping 192.168.0.1 answers
# from the LAN gateway (ip route get shows it via 192.168.68.1 dev enp11s0), so
# it looks alive while the head is off. Staging in that state writes to the wrong
# machine and reports success -- exactly the failure mode #58 documents.
if ! timeout 5 bash -c "exec 3<>/dev/tcp/$HEAD/8090" 2>/dev/null; then
  echo "head not reachable on $HEAD:8090; connecting to $AP ..."
  nmcli device wifi connect "$AP" ifname wlp8s0
  for i in $(seq 1 30); do
    timeout 5 bash -c "exec 3<>/dev/tcp/$HEAD/8090" 2>/dev/null && break
    sleep 2
  done
fi

timeout 5 bash -c "exec 3<>/dev/tcp/$HEAD/8090" 2>/dev/null \
  || { echo "ERROR: $HEAD:8090 still closed after joining $AP; is the head powered on?" >&2; exit 1; }

echo "--- pre-install identity ---"
# Captured into a variable rather than piped to head. This is tidier and lets the same
# response be reused below, but note what it is NOT: `curl | head -c N` under
# set -euo pipefail only aborts when the body exceeds the 64K pipe buffer, so that head
# closes early and curl dies on SIGPIPE (141). /api/version returns ~200 bytes, measured
# while the head was up, so the old form was not actually broken here. Kept anyway because
# this print is informational and must never be able to stop an install if that endpoint
# ever grows a larger body.
PRE_VERSION="$(curl -sS -m 8 -A 'VSCode-LMStudio-Bridge' "http://$HEAD:8090/api/version" 2>/dev/null || true)"
printf '%s\n' "${PRE_VERSION:0:200}"

# Split off our own flag before handing the rest to the installer.
CAMERA_CHECKS=1
ARGS=()
for a in "$@"; do
  if [ "$a" = "--no-camera-checks" ]; then CAMERA_CHECKS=0; else ARGS+=("$a"); fi
done

cd "$REPO"
./scripts/release/release-fwpkt.sh "$CAND" ${ARGS[@]+"${ARGS[@]}"}

# Post-install identity must be confirmed before any camera claim is made against
# this build. If the head came back reporting v139, everything below would be
# measuring the wrong firmware -- which is the #58 failure mode in a different guise.
echo "--- post-install identity ---"
# One request reused for both the print and the check, instead of two curls. The original
# made a second request purely to grep it, so a blip on that retry would have printed
# "not reporting the v140 build_id" and exited 1 after a perfectly good install -- a
# transient network failure reported as a firmware mismatch.
# I also claimed `curl | grep -q` could abort via SIGPIPE under pipefail. Tested: with a
# body over the 64K pipe buffer it does fail (exit 141, and the if-branch is taken even
# though the pattern matched), but /api/version is ~200 bytes so that path was not live
# here. The real defect in the original was the redundant second request, not SIGPIPE.
POST_VERSION="$(curl -sS -m 10 -A 'VSCode-LMStudio-Bridge' "http://$HEAD:8090/api/version" 2>/dev/null || true)"
printf '%s\n' "${POST_VERSION:0:300}"
# Tested under set -euo pipefail: a false `[ ... ] && echo` list does not abort the script,
# because errexit exempts a failing command that is part of an && list. Made explicit with
# || true anyway so the intent is obvious rather than resting on that exemption rule.
[ "${#POST_VERSION}" -gt 300 ] && echo "(truncated)" || true
case "$POST_VERSION" in
  *astro-v140-httpd-body-deadline-20261226*) ;;
  *)
    echo "WARNING: head is not reporting the v140 build_id. Stopping before camera" >&2
    echo "         checks rather than attributing results to the wrong firmware." >&2
    exit 1;;
esac

if [ "$CAMERA_CHECKS" -eq 0 ]; then
  echo "camera checks skipped (--no-camera-checks)"
  exit 0
fi

# These three are the items that were blocked behind the install. They are read-only
# preflight probes: --probe and --list-shutters claim no USB interface, and
# --list-shutters is the one that answers the open M-mode question. It reads the live
# command 268 shutter list plus the cached exposure-mode dial over /api/exposure-mode
# (#420), so it reports which mode the camera is actually in instead of assuming one
# (#203). No capture is taken here -- a capture needs the K-1 II attached and the
# dial in a known position, which is a separate deliberate step.
echo "--- [1/3] probe (dial + binding state) ---"
python3 scripts/canary-probe.py --host "$HEAD" --probe || \
  echo "NOTE: --probe failed; camera may not be attached. Not fatal for install." >&2

echo "--- [2/3] shutter list + exposure-mode dial (answers the M-mode question) ---"
# IMPORTANT for #412: the dial must be physically OFF B before this is run, and the
# operator must say so. docs/evidence/k1ii-dial-offb-v139-20261224/README.md records a
# 30-minute watch that captured nothing -- 362 samples, all identical raw=9 RD:1, because
# nobody moved the dial during the window. While the dial sits on B, raw 9 is
# PENTAX_EXP_MODE_BULB and "RD:1;V:0;R:00-20," (one entry, read-only) is the CORRECT
# answer, corroborated independently by changeable:0/readonly:1 from the loader's own
# conditions read. So RD:1 after this run is not a regression -- it means the dial was
# still on B and #412 remains uncaptured. Only the list returning to the full timed set
# with shutter_list_readonly:0 after leaving B closes it.
python3 scripts/canary-probe.py --host "$HEAD" --list-shutters || \
  echo "NOTE: --list-shutters failed; the M-mode list stays unconfirmed." >&2

echo "--- [3/3] soak v140 httpd bounds on real hardware ---"
# The two fixes in this build bound request-body reads. This exercises the server
# under load on the device itself, which is the only place the ARM binary runs.
# Duration is set explicitly rather than left at the 60 s/endpoint default: this is
# a post-install sanity check, not the full soak, and the default would make the
# resume script run for several minutes. Run scripts/api-soak.py directly with no
# --duration when a real soak is wanted. Camera endpoints are deliberately excluded
# (--include-camera starts preview/AF) because the camera state here is unknown.
python3 scripts/api-soak.py --host "$HEAD" --duration 20 || \
  echo "NOTE: soak failed; report it rather than assuming the bounds hold." >&2
