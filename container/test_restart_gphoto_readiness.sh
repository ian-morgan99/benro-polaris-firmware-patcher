#!/bin/sh
# Regression test for issue #253: a slow but progressing camera init must not
# be mistaken for a dead pgphoto process, while a genuinely hung init must
# still fail within the configured bounded readiness window.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
RESTART=$ROOT/container/ondisk/restart_gphoto.sh
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM

PROC=$TMP/proc
RUN=$TMP/run
LOGF=$TMP/clog.txt
BIN=/app/lib/stage2/pgphoto.stage2ondisk
LAUNCHES=$TMP/launches
mkdir -p "$PROC/net" "$RUN"
printf '0\n' > "$LAUNCHES"

cat > "$TMP/wrapper-slow" <<'EOF'
#!/bin/sh
PR="$OPENPOLARIS_PROC_ROOT"
BIN="$OPENPOLARIS_PGPHOTO_BINARY"
COUNT="$OPENPOLARIS_LAUNCH_COUNT"
mkdir -p "$PR/$$"
printf '%s' "$BIN" > "$PR/$$/cmdline"
count=$(cat "$COUNT" 2>/dev/null || printf '0')
printf '%s\n' $((count + 1)) > "$COUNT"
(
    # Publish a foreign listener first. The regression must not accept it as
    # readiness for this process; only the later listener whose inode is owned
    # by this PID is valid.
    sleep 1
    printf '  sl  local_address rem_address   st\n   0: 00000000:1F90 00000000:0000 0A 00000000:0000 00:00000000 00000000   100        0 99999 1 0000000000000000 100 0 0 10 0\n' > "$PR/net/tcp"
    # This deliberately exceeds the old production 20-second bound. The
    # regression must be red on the parent revision, not merely prove that a
    # three-second delay fits inside both the old and new implementations.
    sleep 21
    mkdir -p "$PR/$$/fd"
    ln -s 'socket:[12345]' "$PR/$$/fd/3"
    printf '  sl  local_address rem_address   st\n   0: 00000000:1F90 00000000:0000 0A 00000000:0000 00:00000000 00000000   100        0 12345 1 0000000000000000 100 0 0 10 0\n' > "$PR/net/tcp"
) &
trap 'rm -f "$PR/net/tcp"; rm -rf "$PR/$$"; exit 0' TERM INT
while :; do sleep 0.2; done
EOF

cat > "$TMP/wrapper-hung" <<'EOF'
#!/bin/sh
PR="$OPENPOLARIS_PROC_ROOT"
BIN="$OPENPOLARIS_PGPHOTO_BINARY"
COUNT="$OPENPOLARIS_LAUNCH_COUNT"
mkdir -p "$PR/$$"
printf '%s' "$BIN" > "$PR/$$/cmdline"
count=$(cat "$COUNT" 2>/dev/null || printf '0')
printf '%s\n' $((count + 1)) > "$COUNT"
trap 'rm -rf "$PR/$$"; exit 0' TERM INT
while :; do sleep 0.2; done
EOF
chmod +x "$TMP/wrapper-slow" "$TMP/wrapper-hung"

run_restart() {
    wrapper=$1
    output=$2
    OPENPOLARIS_RUN_DIR="$RUN" \
    OPENPOLARIS_PROC_ROOT="$PROC" \
    OPENPOLARIS_PGPHOTO_WRAPPER="$wrapper" \
    OPENPOLARIS_PGPHOTO_BINARY="$BIN" \
    OPENPOLARIS_PGPHOTO_LOG="$LOGF" \
    OPENPOLARIS_LAUNCH_COUNT="$LAUNCHES" \
    OPENPOLARIS_286_PROBE="$TMP/probe-ready" \
        sh "$RESTART" > "$output" 2>&1
}

# 286 probe stubs (issue #410). The helper must distinguish three outcomes that
# port ownership alone cannot: initialised (state:1), no camera (state:-5, a
# healthy idle), and wedged (state:-2, must fail closed).
cat > "$TMP/probe-ready" <<'EOF'
#!/bin/sh
printf '286@manufacturer:ricoh imaging company, ltd.;model:pentax k-1 mark ii;state:1;storage:2;photoFormat:1;#\n'
EOF
cat > "$TMP/probe-wedged" <<'EOF'
#!/bin/sh
printf '286@manufacturer:none;model:none;state:-2;storage:0;photoFormat:0;#\n'
EOF
cat > "$TMP/probe-nocam" <<'EOF'
#!/bin/sh
printf '286@manufacturer:none;model:none;state:-5;storage:0;photoFormat:0;#\n'
EOF
cat > "$TMP/probe-silent" <<'EOF'
#!/bin/sh
exit 0
EOF
chmod +x "$TMP/probe-ready" "$TMP/probe-wedged" "$TMP/probe-nocam" "$TMP/probe-silent"

run_restart_probe() {
    wrapper=$1
    output=$2
    probe=$3
    camwait=$4
    OPENPOLARIS_RUN_DIR="$RUN" \
    OPENPOLARIS_PROC_ROOT="$PROC" \
    OPENPOLARIS_PGPHOTO_WRAPPER="$wrapper" \
    OPENPOLARIS_PGPHOTO_BINARY="$BIN" \
    OPENPOLARIS_PGPHOTO_LOG="$LOGF" \
    OPENPOLARIS_LAUNCH_COUNT="$LAUNCHES" \
    OPENPOLARIS_286_PROBE="$probe" \
    OPENPOLARIS_PGPHOTO_CAMERA_WAIT_MAX="$camwait" \
        sh "$RESTART" > "$output" 2>&1
}

run_restart_bounded() {
    wrapper=$1
    output=$2
    wait_max=$3
    OPENPOLARIS_RUN_DIR="$RUN" \
    OPENPOLARIS_PROC_ROOT="$PROC" \
    OPENPOLARIS_PGPHOTO_WRAPPER="$wrapper" \
    OPENPOLARIS_PGPHOTO_BINARY="$BIN" \
    OPENPOLARIS_PGPHOTO_LOG="$LOGF" \
    OPENPOLARIS_LAUNCH_COUNT="$LAUNCHES" \
    OPENPOLARIS_PGPHOTO_START_WAIT_MAX="$wait_max" \
        sh "$RESTART" > "$output" 2>&1
}

cleanup_launched() {
    if [ -f "$RUN/openpolaris-pgphoto.pid" ]; then
        pid=$(cat "$RUN/openpolaris-pgphoto.pid" 2>/dev/null || true)
        case "$pid" in ''|*[!0-9]*) pid= ;; esac
        if [ -n "$pid" ]; then
            kill "$pid" 2>/dev/null || true
            # Wait for it to actually die: the next case's helper stops the old
            # instance itself, and a still-dying wrapper makes that wait race.
            _n=0
            while [ $_n -lt 25 ] && kill -0 "$pid" 2>/dev/null; do sleep 0.2; _n=$((_n+1)); done
            kill -9 "$pid" 2>/dev/null || true
        fi
    fi
    rm -f "$RUN/openpolaris-pgphoto.pid" "$PROC/net/tcp"
    rm -rf "$RUN/openpolaris-pgphoto.restart.lock" "$RUN/openpolaris-pgphoto.launch.lock"
    rm -rf "$PROC"/[0-9]*
}

# A slow init publishes readiness after 21 seconds, beyond the old production
# 20-second bound. The fixed helper must wait for the real listener and
# succeed, and it must launch pgphoto only once while doing so.
OUT_SLOW=$TMP/slow.out
run_restart "$TMP/wrapper-slow" "$OUT_SLOW"
grep -q 'OK: pgphoto PID .* owns the port-8080 listener' "$OUT_SLOW"
test "$(cat "$LAUNCHES")" = 1
cleanup_launched

# A process that never publishes readiness must still fail closed at an
# explicitly configured one-second bound. Measuring the elapsed wall time makes
# the override assertion fail against the old hard-coded 20-second helper.
printf '0\n' > "$LAUNCHES"
OUT_HUNG=$TMP/hung.out
STARTED=$(date +%s)
rc=0
run_restart_bounded "$TMP/wrapper-hung" "$OUT_HUNG" 1 || rc=$?
FINISHED=$(date +%s)
test "$rc" -ne 0
test "$((FINISHED - STARTED))" -lt 5
grep -q 'FAIL: pgphoto stayed alive but port 8080 did not become ready' "$OUT_HUNG"
test "$(cat "$LAUNCHES")" = 1
cleanup_launched

echo 'PASS: restart_gphoto waits for slow readiness but fails closed on hung startup (issue #253)'

# --- issue #410: camera-init readiness -------------------------------------
# A fast wrapper (port ready immediately) isolates the camera check.
cat > "$TMP/wrapper-fast" <<'EOF'
#!/bin/sh
PR="$OPENPOLARIS_PROC_ROOT"
BIN="$OPENPOLARIS_PGPHOTO_BINARY"
COUNT="$OPENPOLARIS_LAUNCH_COUNT"
mkdir -p "$PR/$$/fd"
printf '%s' "$BIN" > "$PR/$$/cmdline"
count=$(cat "$COUNT" 2>/dev/null || printf '0')
printf '%s\n' $((count + 1)) > "$COUNT"
ln -s 'socket:[12345]' "$PR/$$/fd/3"
printf '  sl  local_address rem_address   st\n   0: 00000000:1F90 00000000:0000 0A 00000000:0000 00:00000000 00000000   100        0 12345 1 0000000000000000 100 0 0 10 0\n' > "$PR/net/tcp"
trap 'rm -f "$PR/net/tcp"; rm -rf "$PR/$$"; exit 0' TERM INT
while :; do sleep 0.2; done
EOF
chmod +x "$TMP/wrapper-fast"

# Exercise the real probe pipeline. The stub above bypasses v131's bug:
# BusyBox 1.26.2 treats "timeout 4 nc ..." as an attempt to execute "4".
mkdir "$TMP/bin"
cat > "$TMP/bin/timeout" <<'EOF'
#!/bin/sh
if [ "$1" = -t ]; then
    shift
else
    exit 127
fi
case "$1" in 1|2|3|4) shift ;; *) exit 127 ;; esac
exec "$@"
EOF
cat > "$TMP/bin/nc" <<'EOF'
#!/bin/sh
[ "$*" = "127.0.0.1 9090" ] || exit 1
[ "$(cat)" = '1&286&2&-100#' ] || exit 1
printf '292@state:0;#286@model:pentax k-1 mark ii;state:1;#'
EOF
chmod +x "$TMP/bin/timeout" "$TMP/bin/nc"
OUT_BUSYBOX=$TMP/busybox.out
rc=0
PATH="$TMP/bin:$PATH" run_restart_probe "$TMP/wrapper-fast" "$OUT_BUSYBOX" "" 3 || rc=$?
cleanup_launched
if [ "$rc" != 0 ] || ! grep -q 'camera initialised (286 state:1)' "$OUT_BUSYBOX"; then
    echo 'FAIL: on-head BusyBox probe did not reach the ready camera'
    cat "$OUT_BUSYBOX"
    exit 1
fi

# The v131 SSH launch published this frame without loading a USB driver.
# It must fail closed without diagnosing a PTP wedge from the frame alone.
printf '0\n' > "$LAUNCHES"
OUT_WEDGED=$TMP/wedged.out
rc=0
run_restart_probe "$TMP/wrapper-fast" "$OUT_WEDGED" "$TMP/probe-wedged" 3 || rc=$?
test "$rc" -ne 0
grep -q 'FAIL: pgphoto is up but the camera is not initialised' "$OUT_WEDGED"
grep -q 'state:-2' "$OUT_WEDGED"
grep -q 'cwd=' "$OUT_WEDGED"
grep -q 'No iolibs found' "$OUT_WEDGED"
if grep -Eq 'resident PTP session not recovered|reboot the Polaris' "$OUT_WEDGED"; then
    echo 'FAIL: state:-2 alone misclassified as a resident PTP failure'
    exit 1
fi
cleanup_launched

# No camera attached (state:-5): a healthy idle, must succeed.
printf '0\n' > "$LAUNCHES"
OUT_NOCAM=$TMP/nocam.out
run_restart_probe "$TMP/wrapper-fast" "$OUT_NOCAM" "$TMP/probe-nocam" 5
grep -q 'no camera attached' "$OUT_NOCAM"
grep -q 'restart successful' "$OUT_NOCAM"
cleanup_launched

# Silent control link (no 286 reply at all): must fail closed, not succeed.
printf '0\n' > "$LAUNCHES"
OUT_SILENT=$TMP/silent.out
rc=0
run_restart_probe "$TMP/wrapper-fast" "$OUT_SILENT" "$TMP/probe-silent" 3 || rc=$?
test "$rc" -ne 0
grep -q 'no 286 reply' "$OUT_SILENT"
if grep -q 'reboot the Polaris' "$OUT_SILENT"; then
    echo 'FAIL: missing reply classified as a proven camera wedge'
    exit 1
fi
cleanup_launched

echo 'PASS: restart_gphoto fails closed on init failure (state:-2), succeeds with no camera (state:-5), and fails on a silent control link (issue #410)'
