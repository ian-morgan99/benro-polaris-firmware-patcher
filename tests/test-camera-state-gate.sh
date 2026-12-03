#!/bin/sh
# SPDX-License-Identifier: MIT
# Host-only regression for the installer's camera preflight gate (#406).
# No device, camera or mount needed: the decision is pure string logic over a 286 frame.
set -eu
cd "$(dirname "$0")/.."

GATE="scripts/release/camera-state-gate.sh"
[ -f "$GATE" ] || { echo "FAIL: $GATE missing"; exit 1; }
. "$GATE"

fails=0
# expect <want_rc> <label> <CAMSTATE> <CAMSTATE_RAW> <ALLOW_BUSY>
expect() {
    want="$1"; label="$2"; cs="$3"; raw="$4"; ab="$5"
    set +e
    out="$(camera_state_gate "$cs" "$raw" "$ab" 2>&1)"
    rc=$?
    set -e
    if [ "$rc" -ne "$want" ]; then
        echo "FAIL: $label -> rc=$rc, wanted $want"
        printf '%s\n' "$out" | sed 's/^/      /'
        fails=$((fails + 1))
        return
    fi
    echo "ok:   $label (rc=$rc)"
}

CAM='286@manufacturer:ricoh imaging company, ltd.;model:pentax k-1 mark ii;state:1;storage:2;photoFormat:1;'

# --- the behaviour #406 asked for -------------------------------------------------
# state:1 is present-and-ready and must NOT block a flash. This is the change: before it,
# this case exited 3 unless --allow-busy was passed, which refused on every idle camera.
expect 0 "state:1 proceeds without --allow-busy" "$CAM" "$CAM" 0

# A ready camera must produce a visible warning, not a silent pass.
set +e
out="$(camera_state_gate "$CAM" "$CAM" 0 2>&1)"; set -e
case "$out" in
  *WARN*ready*) echo "ok:   state:1 warns that the camera is present and ready" ;;
  *) echo "FAIL: state:1 did not warn; got: $out"; fails=$((fails + 1)) ;;
esac

# --- unchanged safety properties --------------------------------------------------
expect 0 "state:-5 (camera absent) proceeds" \
    '286@model:none;state:-5;' '286@model:none;state:-5;' 0
expect 0 "no 286 frame among telemetry proceeds" \
    '' '284@mode:1;state:0;#517@az:10;' 0
expect 0 "empty reply proceeds" '' '' 0

# Unknown states still refuse without an override. This is the part that must not regress:
# we do not know which value means "exposure in flight", so anything unrecognised is denied.
expect 3 "unknown state refuses without --allow-busy" \
    '286@model:pentax k-1 mark ii;state:4;' '286@model:pentax k-1 mark ii;state:4;' 0
expect 0 "unknown state proceeds with --allow-busy" \
    '286@model:pentax k-1 mark ii;state:4;' '286@model:pentax k-1 mark ii;state:4;' 1

# --- negative controls ------------------------------------------------------------
# A test that only ever returns 0 passes vacuously. These assert the gate can still say no,
# and that it is actually reading the state field rather than accepting any frame.
expect 3 "a bare non-286-shaped frame refuses" \
    'not-a-camera-frame' 'not-a-camera-frame' 0

# state:1 must be matched from the state field, not from a coincidental substring elsewhere.
# A frame whose model contains "state:1" but whose real state is unknown must still refuse.
expect 3 "state:1 inside the model string is not treated as ready" \
    '286@model:pentax-state:1-edition;state:9;' '286@model:pentax-state:1-edition;state:9;' 0

if [ "$fails" -ne 0 ]; then
    echo "FAILED: $fails camera-state-gate check(s)"
    exit 1
fi
echo "camera-state-gate tests passed"
