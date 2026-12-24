#!/usr/bin/env bash
# k3iii-pc-driver-diagnostic.sh — explain why a K-3 III "will not connect" on a PC.
#
# WHY THIS EXISTS
# On 2026-12-24 the K-3 III was reported unable to connect. It was not missing and not
# faulty: it was enumerated on the PC (25fb:0189, usb:001,010, body firmware 2.20, SD card
# readable) and answered a full PTP --summary. What failed was the CONTROL PLANE, and the
# cause is which libgphoto2 is in use:
#
#   stock Ubuntu gphoto2 2.5.28 / libgphoto2 2.5.31 ptp2.so
#     -> "USB PTP Class Camera", --list-config yields 13 GENERIC entries and none of them
#        is a Pentax control; --get-config /main/capturesettings/shutterspeed fails.
#     -> strings on that ptp2.so: zero occurrences of "K-3 Mark III", zero of
#        "pentaxconditions". It knows K3/K3 II/K1/K70/KP only, so 25fb:0189 falls through
#        to the generic PTP device with no Pentax extensions.
#   our patched driver (tree checked out at v139's 34e1bb90f)
#     -> "Pentax K-3 Mark III (MTP mode)", 94 config entries including
#        /main/status/pentaxconditions, shutterspeed Current: 00:25 with choices to 1/16000.
#
# The discriminator is therefore NOT the entry count -- stock publishes a small generic
# tree too -- it is whether the Pentax extension controls are reachable at all.
#
# So the symptom is a driver-selection problem on the PC, not a camera or firmware fault.
# This script measures that directly instead of asserting it.
#
# IT REFUSES TO REPORT ON AN UNKNOWN DRIVER BUILD. On 2026-12-24 I ran this comparison and
# nearly published it as "v139's driver works", when the tree I had pointed CAMLIBS at was
# _baselines/825d999b6... -- v138's baseline, not v139's 34e1bb90f. A passing test against
# an unattributed build is not evidence about a release, so the build must name itself.
# Pass --allow-unattributed to proceed anyway; the output then says UNATTRIBUTED explicitly.
#
# Usage:
#   ./scripts/k3iii-pc-driver-diagnostic.sh [--prefix DIR] [--port usb:001,010]
#                                           [--allow-unattributed]
# --prefix defaults to the newest libgphoto2 build tree that carries a host ptp2.so.
set -uo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
LIBGPHOTO_DIR=${LIBGPHOTO_DIR:-/home/ian/Documents/VSCodeProjects/LibGphoto2/libgphoto2}
PREFIX=""
PORT=${K3III_PORT:-usb:001,010}
ALLOW_UNATTRIBUTED=0

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX=$2; shift 2 ;;
    --port) PORT=$2; shift 2 ;;
    --allow-unattributed) ALLOW_UNATTRIBUTED=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

fail() { echo "FAIL: $*" >&2; exit 1; }

# Layers 0 and 1 must measure the SYSTEM driver. A previous run inherited CAMLIBS/IOLIBS/
# LD_LIBRARY_PATH from the calling shell -- I had exported them while probing by hand -- so
# "stock" reported our 94 entries and the verdict came out wrong. Scrub them here; Layer 2
# sets its own explicitly.
unset CAMLIBS IOLIBS LD_LIBRARY_PATH

echo "== Layer 0: is the body on USB at all =="
if ! lsusb | grep -qi "25fb"; then
  echo "  no Pentax (25fb) device on this PC's USB."
  echo "  Check the head instead: ssh root@192.168.0.1 'lsusb | grep 25fb'"
  echo "  NOTE: a K-3 III plugged into the head appears there, NOT here."
  exit 1
fi
lsusb | grep -i "25fb" | sed 's/^/  /'

echo
echo "== Layer 0b: does it answer basic PTP (stock driver) =="
if ! timeout 60 gphoto2 --auto-detect 2>/dev/null | grep -qi "usb\|pentax"; then
  fail "gphoto2 sees no camera even though lsusb does -- a permissions or busy-device problem"
fi
timeout 60 gphoto2 --auto-detect 2>/dev/null | sed 's/^/  /'

echo
echo "== Layer 1: what the STOCK driver exposes =="
STOCK_VERSION=$(gphoto2 --version 2>/dev/null | head -1)
STOCK_CAMLIBS=$(ls -d /usr/lib/*/libgphoto2/*/ 2>/dev/null | tail -1)
STOCK_PTP2=${STOCK_CAMLIBS}ptp2.so
echo "  $STOCK_VERSION"
echo "  camlibs: ${STOCK_CAMLIBS:-unknown}"
if [ -f "$STOCK_PTP2" ]; then
  STOCK_K3=$(strings "$STOCK_PTP2" | grep -c "K-3 Mark III")
  STOCK_COND=$(strings "$STOCK_PTP2" | grep -c "pentaxconditions")
  echo "  stock ptp2.so: 'K-3 Mark III' x$STOCK_K3, 'pentaxconditions' x$STOCK_COND"
else
  echo "  could not locate a system ptp2.so at $STOCK_PTP2"
fi
STOCK_TREE=$(timeout 90 gphoto2 --auto-detect --list-config 2>/dev/null)
STOCK_N=$(printf '%s\n' "$STOCK_TREE" | grep -c "^/")
STOCK_COND_LIVE=$(printf '%s\n' "$STOCK_TREE" | grep -c "pentaxconditions")
echo "  stock --list-config entries: $STOCK_N (Pentax extension controls: $STOCK_COND_LIVE)"
echo "  stock model string: $(timeout 60 gphoto2 --auto-detect 2>/dev/null | awk 'NR>2 && NF{print $1; exit}')"

echo
echo "== Layer 2: what OUR driver exposes =="
if [ -z "$PREFIX" ]; then
  # Newest build tree carrying a host ptp2.so. Prefer an installed prefix layout, else builddir.
  PREFIX=$(find "$LIBGPHOTO_DIR" -name ptp2.so -size +100k -printf "%T@ %p\n" 2>/dev/null \
            | sort -rn | head -1 | cut -d' ' -f2-)
  [ -n "$PREFIX" ] || fail "no host ptp2.so under $LIBGPHOTO_DIR; build libgphoto2 first"
  PTP2=$PREFIX
  # Derive the override dirs from wherever the .so landed, so LD_LIBRARY_PATH resolves
  # libgphoto2.so.6 from the SAME tree as the camlib. Mixing a new camlib with an older
  # core library is what produced the undefined-symbol failure this replaced.
  CAMLIBS_DIR=$(dirname "$PTP2")
  LIBDIR=$(dirname "$(dirname "$(dirname "$PTP2")")")
  if [ ! -e "$LIBDIR/libgphoto2.so.6" ] && [ -d "$CAMLIBS_DIR/../.libs" ]; then
    LIBDIR=$(cd "$CAMLIBS_DIR/../.." && pwd)
  fi
else
  # Do not assume the layout. A meson install with a multiarch libdir lands at
  # <prefix>/lib/x86_64-linux-gnu/libgphoto2/2.5.34/, not <prefix>/lib/libgphoto2/...,
  # so a hardcoded lib/ path silently finds nothing and the run dies on a missing .so.
  PTP2=$(find "$PREFIX" -name ptp2.so -size +100k 2>/dev/null | sort -r | head -1)
  [ -n "$PTP2" ] || fail "no ptp2.so under --prefix $PREFIX"
  CAMLIBS_DIR=$(dirname "$PTP2")
  LIBDIR=$(find "$PREFIX" -name "libgphoto2.so.6*" -printf "%h\n" 2>/dev/null | sort -u | head -1)
  [ -n "$LIBDIR" ] || LIBDIR=$(dirname "$CAMLIBS_DIR")
fi
[ -f "$PTP2" ] || fail "ptp2.so not found: $PTP2"
IOLIBS=$(find "$(dirname "$CAMLIBS_DIR")" -maxdepth 2 -type d -name "0.12.*" 2>/dev/null | head -1)
[ -n "$IOLIBS" ] || IOLIBS=$(ls -d "$LIBDIR"/libgphoto2_port/*/ 2>/dev/null | tail -1)

echo "  ptp2.so: $PTP2"
OUR_K3=$(strings "$PTP2" | grep -c "K-3 Mark III")
OUR_COND=$(strings "$PTP2" | grep -c "pentaxconditions")
echo "  our ptp2.so: 'K-3 Mark III' x$OUR_K3, 'pentaxconditions' x$OUR_COND"

# Build-equivalence with what actually ships. meson defaults pentax_research_capture to
# FALSE, but the release build turns it on -- and _get_Pentax_Bulb returns
# GP_ERROR_NOT_SUPPORTED without it, so a default-config build publishes 93 entries and is
# MISSING /main/actions/bulb entirely. I measured that 93-entry tree, saw bulb gone, and
# nearly filed it as a v139 regression on the K-3 III. It was my own build configuration.
# The shipped head driver carries pentaxbulbtimerprobe; so must any local build claiming to
# represent it.
RC=$(strings "$PTP2" | grep -c "pentaxbulbtimerprobe")
if [ "$RC" -eq 0 ]; then
  echo "  WARNING: this ptp2.so was built WITHOUT pentax_research_capture."
  echo "           The shipped driver has it. Without it /main/actions/bulb is absent and"
  echo "           bulb get/put return NOT_SUPPORTED, so results are NOT comparable to a"
  echo "           released build. Rebuild with: meson setup -Dpentax_research_capture=true"
else
  echo "  research-capture paths present (matches shipped build configuration)"
fi

# Build identity. Without this a green run says nothing about any release.
#
# The SHA must come from the ARTIFACT, not from the checkout. The first version of this
# check ran `git rev-parse HEAD` in $LIBGPHOTO_DIR and printed "matches v139 exactly" while
# exercising _baselines/825d999b.../prefix/.../ptp2.so -- a different commit's tree. The
# working checkout's HEAD has no bearing on which source produced that .so, so the same
# false-confidence this guard exists to prevent was happening inside the guard itself.
# _baselines/<sha>/ records the source SHA in the path, so prefer that; only fall back to
# git HEAD when the artifact is genuinely inside the working tree, and say it is inferred.
BUILD_SHA=""
BUILD_SHA_SOURCE=""
PATH_SHA=$(printf '%s\n' "$PTP2" | grep -oE '/[0-9a-f]{40}/' | head -1 | tr -d '/')
if [ -n "$PATH_SHA" ]; then
  BUILD_SHA=$PATH_SHA
  BUILD_SHA_SOURCE="path component of the artifact"
elif printf '%s\n' "$PTP2" | grep -q "^$LIBGPHOTO_DIR/" \
     && git -C "$LIBGPHOTO_DIR" rev-parse HEAD >/dev/null 2>&1; then
  # Even here the inference only holds if the artifact was built AT OR AFTER HEAD. The
  # builddir tree on this machine is dated 2026-12-15 while HEAD (v139's 34e1bb90f) is
  # 2026-12-23, so that .so cannot have come from HEAD and must not be labelled as it.
  HEAD_EPOCH=$(git -C "$LIBGPHOTO_DIR" show -s --format=%ct HEAD 2>/dev/null || echo 0)
  ART_EPOCH=$(stat -c %Y "$PTP2" 2>/dev/null || echo 0)
  if [ "$ART_EPOCH" -ge "$HEAD_EPOCH" ]; then
    BUILD_SHA=$(git -C "$LIBGPHOTO_DIR" rev-parse HEAD)
    BUILD_SHA_SOURCE="inferred: built in this tree at/after HEAD (still not proven)"
  else
    echo "  NOTE: $PTP2 is older than HEAD ($(date -d "@$ART_EPOCH" +%F) vs $(date -d "@$HEAD_EPOCH" +%F)),"
    echo "        so it was NOT built from the current checkout. Not attributing it to HEAD."
  fi
fi
V139_SHA=$(grep -m1 "libgphoto2 commit" \
  "$REPO"/out/astro-v139-exposure-cache-20261223/RELEASE-IDENTITY.md 2>/dev/null \
  | grep -oE "[0-9a-f]{40}")
echo "  artifact source SHA : ${BUILD_SHA:-unknown}"
[ -n "$BUILD_SHA_SOURCE" ] && echo "  how that was known  : $BUILD_SHA_SOURCE"
echo "  v139 shipped driver : ${V139_SHA:-unknown}"
if [ -n "$BUILD_SHA" ] && [ -n "$V139_SHA" ]; then
  if [ "$BUILD_SHA" = "$V139_SHA" ]; then
    echo "  ATTRIBUTION: matches v139 exactly"
  else
    echo "  ATTRIBUTION: DOES NOT match v139 -- this tree is $(git -C "$LIBGPHOTO_DIR" log --oneline -1 2>/dev/null | cut -c1-60)"
    if [ "$ALLOW_UNATTRIBUTED" -ne 1 ]; then
      echo
      echo "REFUSING to present results as evidence about v139. Re-point --prefix at a tree"
      echo "checked out at $V139_SHA, or pass --allow-unattributed to record this run as"
      echo "UNATTRIBUTED (it then describes the driver only, never a release)."
      exit 3
    fi
    echo "  PROCEEDING AS UNATTRIBUTED: results describe this driver build only."
  fi
else
  if [ "$ALLOW_UNATTRIBUTED" -ne 1 ]; then
    echo "REFUSING: cannot determine the driver build identity. Pass --allow-unattributed"
    echo "to run anyway; output will be labelled UNATTRIBUTED."
    exit 3
  fi
  echo "  PROCEEDING AS UNATTRIBUTED: build identity unknown."
fi

export LD_LIBRARY_PATH=$LIBDIR
export CAMLIBS=$CAMLIBS_DIR
[ -n "$IOLIBS" ] && export IOLIBS

OUR_TREE=$(timeout 90 gphoto2 --auto-detect --list-config 2>/dev/null)
OUR_N=$(printf '%s\n' "$OUR_TREE" | grep -c "^/")
OUR_COND_LIVE=$(printf '%s\n' "$OUR_TREE" | grep -c "pentaxconditions")
echo "  our --list-config entries: $OUR_N (Pentax extension controls: $OUR_COND_LIVE)"
echo "  our model string: $(timeout 60 gphoto2 --auto-detect 2>/dev/null | awk 'NR>2 && NF{print $1; exit}')"
echo "  controls:"
timeout 90 gphoto2 --auto-detect --list-config 2>/dev/null \
  | grep -E "shutterspeed|imgsettings/iso|capturesettings/aperture|whitebalance|pentaxconditions" \
  | sed 's/^/    /'

echo
echo "== Layer 3: the control that stock cannot reach =="
timeout 90 gphoto2 --auto-detect --get-config /main/capturesettings/shutterspeed 2>/dev/null \
  | grep -E "^Label|^Readonly|^Type|^Current|^Choice: (0|1|2)\b" | sed 's/^/  /'

echo
echo "== VERDICT =="
if [ "$STOCK_COND_LIVE" -eq 0 ] && [ "$OUR_COND_LIVE" -gt 0 ]; then
  echo "  The body is healthy and answers PTP. Stock libgphoto2 does not know 25fb:0189, so it"
  echo "  publishes only a generic tree ($STOCK_N entries, no Pentax controls) and every camera"
  echo "  control read fails -- which reads to a user as 'unable to connect'. Our driver"
  echo "  publishes $OUR_N entries including pentaxconditions. Use our build for PC-side work:"
  echo "    LD_LIBRARY_PATH=$LIBDIR CAMLIBS=$CAMLIBS_DIR${IOLIBS:+ IOLIBS=$IOLIBS}"
elif [ "$STOCK_COND_LIVE" -gt 0 ]; then
  echo "  Stock already exposes Pentax controls here, so driver selection is NOT the cause."
  echo "  Look elsewhere: a process holding the device, or the body being attached to the head"
  echo "  rather than this PC."
else
  echo "  Neither driver exposed pentaxconditions (stock=$STOCK_N ours=$OUR_N). This is not the"
  echo "  documented case -- investigate before concluding anything."
fi
