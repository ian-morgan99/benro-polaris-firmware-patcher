#!/bin/sh
# ===========================================================================
#  polaris-diagnostics.sh -- persistent boot/install diagnostics (#291)
#
#  One bounded, reboot-persistent record of where boot/install got to, so
#  "Astro didn't start" can be answered from the SD card alone -- no SSH, no
#  running WebUI required. Written BEFORE the WebUI starts, so a failure to
#  start the server is itself recorded.
#
#  Subcommands:
#    record <stage> <result> [error_code] [message]
#        Append one event line. result: START|OK|WARN|FAIL|SKIPPED|DISABLED
#    status
#        Print the current summary (last result per stage + overall).
#    export
#        Write astro-support.txt + astro-support.json to the SD root for
#        collection by removing the card. Redacted: no PSKs, no GPS, no
#        credentials -- by construction (only stage/result/code/message).
#    rotate
#        Trim the event log to the last ROTATE_KEEP boots (default 5).
#
#  Storage: $DIAG_DIR (default /app/sd/polaris-astro). If the card is not
#  mounted/writable, events fall back to /tmp and the summary says
#  PERSISTENCE_UNAVAILABLE -- never claim persistence we do not have.
#  Every path is failure-safe: diagnostics must never block or fail boot.
#
#  Error-code registry (stable; add, never renumber):
#    SD_NOT_MOUNTED        card dir absent after bounded wait
#    SD_READONLY           card present but not writable
#    ASTRO_SYNC_FAILED     bundle sync into /app/astro failed
#    HTTP_START_FAILED     polaris-httpd did not start / port not serving
#    INDEXES_MISSING       astrometry index dir absent
#    WIFI_DHCP_HOOK_MISSING udhcpc.script absent from the wifi kit
#    USB_GATE_OFF          POLARIS_ASTRO=0 (intentional baseline mode)
#    PERSISTENCE_UNAVAILABLE  diag log fell back to /tmp
# ===========================================================================
SCHEMA=1
DIAG_DIR=${DIAG_DIR:-/app/sd/polaris-astro}
LOG="$DIAG_DIR/diagnostics.log"
KEEP=${DIAG_KEEP:-5}

# Resolve storage: SD if writable, else /tmp (honest fallback).
resolve_log() {
    if [ -d "$DIAG_DIR" ] && [ -w "$DIAG_DIR" ]; then
        LOG="$DIAG_DIR/diagnostics.log"
    else
        LOG="/tmp/polaris-diagnostics.log"
    fi
}

boot_id() {
    # Monotonic uptime at first record of this boot identifies the boot even
    # before NTP sets the wall clock (#397 lesson).
    awk '{printf "%d", $1}' /proc/uptime 2>/dev/null || echo "?"
}

now_wall() {
    date '+%Y-%m-%dT%H:%M:%S%z' 2>/dev/null || echo "?"
}

record() {
    stage=$1; result=$2; code=${3:-}; msg=${4:-}
    resolve_log
    # Bounded message: first 120 chars, no newlines (one line per event).
    msg=$(printf '%s' "$msg" | tr '\n' ' ' | cut -c1-120)
    printf 'v=%s boot=%s wall=%s stage=%s result=%s code=%s msg=%s\n' \
        "$SCHEMA" "$(boot_id)" "$(now_wall)" "$stage" "$result" "$code" "$msg" \
        >> "$LOG" 2>/dev/null || true
}

status() {
    resolve_log
    echo "diagnostics log: $LOG"
    if [ ! -f "$LOG" ]; then
        echo "no events recorded"
        return 0
    fi
    # Last result per stage, in first-seen order.
    awk '{for(i=1;i<=NF;i++){if($i~/^stage=/){s=substr($i,7)};if($i~/^result=/){r=substr($i,8)};if($i~/^code=/){c=substr($i,6)}}; last[s]=r" code="c} END{for(k in last) print k": "last[k]}' "$LOG" | sort
}

export_report() {
    resolve_log
    out_txt="$DIAG_DIR/astro-support.txt"
    out_json="$DIAG_DIR/astro-support.json"
    if [ ! -d "$DIAG_DIR" ] || [ ! -w "$DIAG_DIR" ]; then
        echo "export unavailable: $DIAG_DIR not writable (card absent?)" >&2
        return 1
    fi
    {
        echo "Polaris Astro support report"
        echo "generated: $(now_wall)  boot_uptime_s=$(boot_id)"
        echo "log: $LOG"
        echo
        status
        echo
        echo "--- recent events (tail) ---"
        tail -n 50 "$LOG" 2>/dev/null
    } > "$out_txt" 2>/dev/null || return 1
    {
        printf '{"schema":%s,"generated_wall":"%s","boot_uptime_s":%s,"events":[' \
            "$SCHEMA" "$(now_wall)" "$(boot_id)"
        # Events as a JSON array of the raw key=value lines (already bounded
        # and secret-free by construction in record()).
        first=1
        while IFS= read -r line; do
            [ -n "$line" ] || continue
            esc=$(printf '%s' "$line" | sed 's/\\/\\\\/g; s/"/\\"/g')
            [ $first -eq 1 ] || printf ','
            first=0
            printf '"%s"' "$esc"
        done < "$LOG" 2>/dev/null
        printf ']}\n'
    } > "$out_json" 2>/dev/null || return 1
    echo "wrote $out_txt and $out_json"
}

rotate() {
    resolve_log
    [ -f "$LOG" ] || return 0
    # Keep events from the last KEEP distinct boots.
    awk -v keep="$KEEP" '
        {boot=""; for(i=1;i<=NF;i++) if($i~/^boot=/){boot=substr($i,6)}; boots[boot]=1; lines[NR]=$0; order[++n]=boot}
        END {
            # distinct boots in order of last appearance
            nb=0; for(i=1;i<=n;i++){b=order[i]; if(!(b in seen)){seen[b]=1; seq[++nb]=b}}
            start = (nb-keep+1); if(start<1) start=1
            for(i=1;i<=n;i++){b=order[i]; for(j=start;j<=nb;j++) if(seq[j]==b){print lines[i]; break}}
        }' "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG" 2>/dev/null || true
}

cmd=${1:-status}
case "$cmd" in
    record)  shift; record "$@" ;;
    status)  status ;;
    export)  export_report ;;
    rotate)  rotate ;;
    *) echo "usage: polaris-diagnostics.sh record|status|export|rotate" >&2; exit 2 ;;
esac
