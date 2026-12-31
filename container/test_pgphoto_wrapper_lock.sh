#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM

# Reproduce the v131 launch from an SSH home directory. The stock paths
# below must resolve for both that caller and the normal /app/bin caller.
WRAPPER=$TMP/app/bin/pgphoto
mkdir -p "$TMP/root" "$TMP/app/bin" "$TMP/app/lib/libgphoto2/2.5.27.1" \
    "$TMP/app/lib/libgphoto2_port/0.12.0"
sed -e 's|@CAMLIBS_VERSION@|2.5.34|g' -e 's|@IOLIBS_VERSION@|0.12.2|g' \
    -e "s|^peer_file=/app/sd/|peer_file=$TMP/|" \
    "$ROOT/container/ondisk/pgphoto.wrapper.in" > "$WRAPPER"
touch "$TMP/app/lib/libgphoto2/2.5.27.1/ptp2.so" "$TMP/app/lib/libgphoto2_port/0.12.0/usb1.so"
mkdir -p "$TMP/stage2/libgphoto2/2.5.34" "$TMP/stage2/libgphoto2_port/0.12.2"
cat > "$TMP/stage2/pgphoto.stage2ondisk" <<'EOF'
#!/bin/sh
echo "daemon_cwd=$(pwd -P)"
if [ -f ../lib/libgphoto2_port/0.12.0/usb1.so ] && [ -f ../lib/libgphoto2/2.5.27.1/ptp2.so ]; then
    echo "stock_paths=present"
fi
echo launched
echo "preview_backoff=$STAGE2_PENTAX_PREVIEW_BACKOFF"
echo "preview_interval=$STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS"
echo "preview_peer=$STAGE2_K1II_422_PEER"
echo "capture_trace=$STAGE2_CAPTURE_TRACE"
echo "keep_lv=${STAGE2_PENTAX_KEEP_LV-<unset>}"
echo "injected_other=${OTHER_KEY-<unset>}"
echo "pgphoto_preload=$LD_PRELOAD"
EOF
chmod +x "$TMP/stage2/pgphoto.stage2ondisk"

# The USB supervisor must NOT inherit LD_PRELOAD: the Stage-2 loader prints a
# banner from an ELF constructor, so a preloaded `sleep` in its poll loop floods
# the log (issue #160). It reports what it was launched with.
cat > "$TMP/stage2/camera_usb_supervisor.sh" <<'EOF'
#!/bin/sh
echo "supervisor_preload=${LD_PRELOAD:-UNSET}"
sleep 30
EOF
chmod +x "$TMP/stage2/camera_usb_supervisor.sh"

run_wrapper() {
    OPENPOLARIS_RUN_DIR=$TMP/run \
    OPENPOLARIS_PROC_ROOT=$TMP/proc \
    OPENPOLARIS_STAGE2_DIR=$TMP/stage2 \
    OPENPOLARIS_PRINTK_PATH=$TMP/printk \
    OPENPOLARIS_SUPERVISOR_LOG=$TMP/supervisor-default.out \
    sh "$WRAPPER"
}

mkdir -p "$TMP/proc"
printf '7 4 1 7\n' > "$TMP/printk"
mkdir -p "$TMP/run/openpolaris-pgphoto.launch.lock"
echo 999999 > "$TMP/run/openpolaris-pgphoto.launch.lock/pid"
OUT=$(cd "$TMP/root" && run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -qx 'stock_paths=present' || {
    echo "FAIL: stock camera modules unreachable from SSH launch"
    printf '%s\n' "$OUT" | grep '^daemon_cwd='
    exit 1
}
printf '%s\n' "$OUT" | grep -Fxq "daemon_cwd=$TMP/app/bin"
printf '%s\n' "$OUT" | grep -q 'reclaiming stale pgphoto launch lock'
printf '%s\n' "$OUT" | grep -q '^launched$'
printf '%s\n' "$OUT" | grep -q '^preview_backoff=1$'
printf '%s\n' "$OUT" | grep -q '^capture_trace=0$'
# The on-demand preview interval is pinned ONLY when explicitly set; otherwise
# it stays unset so the Stage-2 loader applies its model-specific default
# (8 s for the slow K-1 II live view, 2 s otherwise).
printf '%s\n' "$OUT" | grep -q '^preview_interval=$'
printf '%s\n' "$OUT" | grep -q '^preview_peer=$'
test ! -e "$TMP/run/openpolaris-pgphoto.launch.lock"

# An explicitly-set interval must be pinned through to the launched process.
rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
printf '192.168.0.42\n' > "$TMP/polaris-k1ii-422.txt"
OUT=$(cd "$TMP/app/bin" && STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS=5 run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -Fxq 'preview_peer=192.168.0.42'
rm -f "$TMP/polaris-k1ii-422.txt"
printf '%s\n' "$OUT" | grep -qx 'stock_paths=present'
printf '%s\n' "$OUT" | grep -q '^preview_interval=5$'

# Tracing remains available only through an explicit runtime override.
rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
OUT=$(STAGE2_CAPTURE_TRACE=1 run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -q '^capture_trace=1$'

# Issue #347: STAGE2_PENTAX_KEEP_LV must be toggleable on a running device. The
# loader defaults it ON and pgphoto is launched by the vendor watchdog with a
# fixed environment, so the documented "=0 to A/B" escape hatch was unreachable
# on hardware until the wrapper began reading one allowlisted key from a file.
rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
OUT=$(run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -q '^keep_lv=<unset>$'

rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
printf 'STAGE2_PENTAX_KEEP_LV=0\n' > "$TMP/run/openpolaris-stage2.env"
OUT=$(run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -q '^keep_lv=0$'
printf '%s\n' "$OUT" | grep -q 'keep-lv: override from .* -> STAGE2_PENTAX_KEEP_LV=0'

rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
printf 'STAGE2_PENTAX_KEEP_LV=1\n' > "$TMP/run/openpolaris-stage2.env"
OUT=$(run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -q '^keep_lv=1$'

# The file is read, not sourced: only the allowlisted key is honoured, and a
# malformed value must fall back to the loader default rather than be exported.
# The payload below is what would execute if anyone ever replaced the grep with
# `. "$STAGE2_ENV_FILE"`, so it is a real regression guard, not a tautology.
rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
printf 'STAGE2_PENTAX_KEEP_LV=0; touch %s/pwned\nOTHER_KEY=pwned\n' "$TMP" \
    > "$TMP/run/openpolaris-stage2.env"
OUT=$(run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -q '^keep_lv=<unset>$'
printf '%s\n' "$OUT" | grep -q 'ignoring STAGE2_PENTAX_KEEP_LV='
printf '%s\n' "$OUT" | grep -q '^injected_other=<unset>$'
[ ! -e "$TMP/pwned" ]
rm -f "$TMP/run/openpolaris-stage2.env"

# A live but unrelated PID is stale ownership (PID reuse); it must not wedge
# every future launch.rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
mkdir -p "$TMP/run/openpolaris-pgphoto.launch.lock"
echo $$ > "$TMP/run/openpolaris-pgphoto.launch.lock/pid"
mkdir -p "$TMP/proc/$$"
printf '%s\0' /bin/sh > "$TMP/proc/$$/cmdline"
OUT=$(run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -q 'reclaiming stale pgphoto launch lock'
printf '%s\n' "$OUT" | grep -q '^launched$'

# A live owner whose executable is the exact stage-2 binary is genuine and is
# preserved.
rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
mkdir -p "$TMP/run/openpolaris-pgphoto.launch.lock"
echo $$ > "$TMP/run/openpolaris-pgphoto.launch.lock/pid"
printf '%s\0' "$TMP/stage2/pgphoto.stage2ondisk" > "$TMP/proc/$$/cmdline"
OUT=$(run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -q "launch is already in progress (PID $$)"
test -d "$TMP/run/openpolaris-pgphoto.launch.lock"

# --- issue #34 TA review regression: a TERM during the backoff sleep must
# terminate the wrapper BEFORE it can publish a PID / exec a new pgphoto
# instance.  Seed the backoff file so DELAY=5, run the wrapper in the
# background, send TERM ~2 s into the backoff, and assert: (a) exit code 143,
# (b) the "backing off" path was taken, (c) no PID file was published, and
# (d) the fake stage-2 binary never launched. ---
rm -rf "$TMP/run/openpolaris-pgphoto.launch.lock"   # clear the live-owner lock from the previous section
rm -f "$TMP/run/openpolaris-pgphoto.pid"
NOW=$(date +%s)
echo "0 $NOW" > "$TMP/run/openpolaris-pgphoto.backoff"   # -> COUNT=1, DELAY=5
OUTF="$TMP/term-during-backoff.out"
OPENPOLARIS_RUN_DIR=$TMP/run OPENPOLARIS_PROC_ROOT=$TMP/proc \
OPENPOLARIS_STAGE2_DIR=$TMP/stage2 OPENPOLARIS_PRINTK_PATH=$TMP/printk \
    sh "$WRAPPER" >"$OUTF" 2>&1 &
WPID=$!
sleep 2
kill -TERM "$WPID" 2>/dev/null || true
rc=0
wait "$WPID" || rc=$?
test "$rc" = "143"
printf '%s\n' "$(cat "$OUTF")" | grep -q 'backing off'
test ! -e "$TMP/run/openpolaris-pgphoto.pid"
! printf '%s\n' "$(cat "$OUTF")" | grep -q '^launched$'

# The default containment changes only console loglevel, and opt-out preserves
# the original value. The fake file makes this safe and deterministic.
test "$(cat "$TMP/printk")" = "1"
printf '7 4 1 7\n' > "$TMP/printk"
rm -rf "$TMP/run/openpolaris-pgphoto.launch.lock"
rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
OPENPOLARIS_PRINTK_QUIET=0 run_wrapper >/dev/null 2>&1
test "$(cat "$TMP/printk")" = "7 4 1 7"

# The USB supervisor must be launched without LD_PRELOAD, while pgphoto keeps
# it. Otherwise every subprocess the supervisor's poll loop forks re-runs the
# Stage-2 ELF constructor and floods the log (issue #160).
rm -rf "$TMP/run/openpolaris-pgphoto.launch.lock"
rm -f "$TMP/run/openpolaris-pgphoto.pid" "$TMP/run/openpolaris-pgphoto.backoff"
SUP_OUT="$TMP/supervisor-default.out"; : > "$SUP_OUT"
OUT=$(run_wrapper 2>&1)
printf '%s\n' "$OUT" | grep -q '^launched$'
printf '%s\n' "$OUT" | grep -q '^pgphoto_preload=.*/libpolaris_stage2.so$'
sleep 1
grep -q '^supervisor_preload=UNSET$' "$SUP_OUT" || {
    echo "FAIL: USB supervisor inherited LD_PRELOAD: $(cat "$SUP_OUT")"; exit 1; }

echo 'PASS: pgphoto wrapper validates lock ownership, contains console log floods, and exits safely during backoff (issue #34)'
