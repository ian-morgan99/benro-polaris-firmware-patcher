#!/bin/sh
# SPDX-License-Identifier: MIT
# Decide whether a firmware flash may proceed, from the camera's 286 state frame.
#
# Extracted from scripts/release/release-fwpkt.sh so the branches can be exercised with
# synthetic frames. This gates a NAND reflash, so it is the one preflight check in that
# script worth pinning with a test rather than reading.
#
# Usage:  camera_state_gate "$CAMSTATE" "$CAMSTATE_RAW" "$ALLOW_BUSY"
#   CAMSTATE      the single 286@... frame extracted from the reply, or ""
#   CAMSTATE_RAW  everything the socket returned (used only for a clearer message)
#   ALLOW_BUSY    "1" to override a refusal on an unrecognised frame
# Returns 0 to proceed, 3 to refuse. Prints its reasoning; never exits.
#
# Why state:1 proceeds (#406):
#   state:1 means present-and-ready, not mid-exposure. Two places in this repository read
#   it that way and they agree with each other and disagree with the check as originally
#   written here:
#     docs/CURRENT-STATE.md:2923        "Camera state verified: state:1 (ready)"
#     scripts/settings-ab-traced.py:56  aborts when state:1 is ABSENT, because it needs
#                                       the body ready before writing settings.
#   Observed on the rig 2026-12-03: an idle K-1 II reported state:1 continuously and the
#   preflight refused twice on that value alone. Refusing whenever a camera is attached
#   and powered on blocks the normal state of an installed rig, and trains operators to
#   pass --allow-busy without checking anything -- which is worse than no check at all.
#
#   What is NOT established: which value, if any, means "exposure in flight". Polling 286
#   at ~5 Hz across a deliberate capture produced 454 samples that were all state:1, but
#   the capture failed instantly on PTP_RC_StoreFull (#405), so there was no exposure to
#   observe. Until a successful capture is polled, state:1 warns loudly instead of
#   refusing, and unknown frames still refuse.

camera_state_gate() {
    CAMSTATE="$1"
    CAMSTATE_RAW="$2"
    ALLOW_BUSY="$3"

    if [ -z "$CAMSTATE" ]; then
        # No 286 frame. The wire port multiplexes continuous telemetry onto any socket it
        # accepts, so a reply of only 284/517 frames means the socket is fine and the
        # camera simply has nothing to report. An empty reply means the same.
        if [ -n "$CAMSTATE_RAW" ]; then
            echo "  Idle (no 286 answer; reply was device telemetry) — OK"
        else
            echo "  Idle (no reply to 286) — OK"
        fi
        return 0
    fi

    # Parse the state field rather than substring-matching the whole frame. A glob like
    # *state:1* also fires on a model string that happens to contain those characters,
    # which would read an unknown camera as ready. The frame is "286@k:v;k:v;".
    STATE="$(printf '%s' "$CAMSTATE" | tr ';' '\n' \
             | { grep -E '^state:' || true; } | head -1 | cut -d: -f2-)"

    case "$STATE" in
      1)
        echo "  WARN: camera present and ready (286 state:1) — proceeding."
        echo "        state:1 is documented as 'ready' in this repo, not mid-exposure. If an"
        echo "        exposure really is in flight, Ctrl-C now: rebooting would abandon it."
        if [ "$ALLOW_BUSY" = "1" ]; then
          echo "        (--allow-busy also suppresses refusal on unrecognised frames.)"
        fi
        return 0 ;;
      -5|-1*)
        # Negative states are camera-absent / camera-failed reports. -5 and the -1xx family
        # (-10, -105, -115) are the ones observed in retained evidence.
        echo "  Idle (camera absent or failed, state:$STATE) — OK"
        return 0 ;;
      *)
        # Includes state:0 and any value never seen in evidence. We do not know which
        # value means "exposure in flight", so anything unrecognised is denied rather than
        # guessed at.
        if [ "$ALLOW_BUSY" = "1" ]; then
          echo "  WARN: unrecognised 286 state '$STATE' — proceeding because --allow-busy"
          return 0
        fi
        echo "ERROR: unrecognised 286 state '$STATE' in frame '$CAMSTATE'" >&2
        echo "       refusing to reboot (--allow-busy to override)" >&2
        return 3 ;;
    esac
}
