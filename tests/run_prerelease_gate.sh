#!/usr/bin/env bash
# ============================================================================
# PRE-RELEASE GATE — deterministic, coded regression gate for Benro Polaris.
#
# Purpose: anything we believe is currently working gets a coded regression
# test here so releases are verified by script output, not AI interpretation.
# Run this BEFORE staging a FwPkt.zip to the SD card and before declaring a
# release ready. It is fail-closed: any runnable check that fails turns the
# gate red; missing prerequisites are reported as SKIP (never silent green).
#
# Usage:
#   ./tests/run_prerelease_gate.sh                 # all offline checks
#   ./tests/run_prerelease_gate.sh --build out/<name>/FwPkt   # + package gates
#   ./tests/run_prerelease_gate.sh --canary --expected-files 1
#   ./tests/run_prerelease_gate.sh --two-shot --expected-files 2 \
#       --expected-sp-prefix /app/sd/normal/SP_
#   ./tests/run_prerelease_gate.sh --canary --expected-files 1 \
#       --bulb-seconds 30 --expected-sw 6.0.0.54.52
#   ./tests/run_prerelease_gate.sh --canary --expected-files 1 \
#       --expected-build-dir out/<candidate>
#   ./tests/run_prerelease_gate.sh --require-arm-emulation \
#       --arm-harness-src /path/to/benro-polaris-test-harness/src
#   ./tests/run_prerelease_gate.sh --require-bulb-cancel-return
#   ./tests/run_prerelease_gate.sh --libgphoto2-src /path/to/libgphoto2 \
#       # also compiles and runs the driver's own unit tests (on by default;
#       # --skip-libgphoto2-build to opt out)
#
# --require-bulb-cancel-return turns the issue #251 cancellation-return
# diagnostic from a SKIP into a FAIL when its prerequisites are missing. It is
# implied automatically whenever --build is supplied.
#   ./tests/run_prerelease_gate.sh --host 192.168.0.1 --port 9090 --bind 192.168.0.4
#
# Exit codes: 0 = gate green (skips allowed), 1 = a runnable check failed,
# 2 = usage error.
# ============================================================================
set -uo pipefail

# Recursion guard. A usage example was once pasted into the header comment block
# without its leading '#', so bash executed it and the gate re-invoked itself
# forever -- 80,000 processes, and every gate log was nothing but
# "shell level (1000) too high" with no verdict at all. The run looked like it
# had produced no result rather than like a bug, which is the worst failure mode
# a release gate can have: silence instead of a red light.
#
# A nested invocation is never legitimate here -- no test in the suite executes
# this script, they only assert on its text -- so refuse immediately and loudly.
if [ -n "${POLARIS_GATE_RUNNING:-}" ]; then
    printf 'FATAL: run_prerelease_gate.sh is already running (depth=%s). Refusing to nest.\n' \
        "$POLARIS_GATE_RUNNING" >&2
    printf '       A gate that recurses produces no verdict, which reads as an\n' >&2
    printf '       inconclusive run rather than a failure. Check for an uncommented\n' >&2
    printf '       command line in this file (see tests/test_gate_no_self_recursion.py).\n' >&2
    exit 3
fi
POLARIS_GATE_RUNNING=1
export POLARIS_GATE_RUNNING

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

BUILD=""
CANARY=0
TWO_SHOT=0
HOST="192.168.0.1"
PORT="9090"
BIND="192.168.0.4"
EXPECTED_FILES=""
EXPECTED_SP_PREFIX=""
BULB_SECONDS=""
BULB_INDEX=""
EXPECTED_SW=""
EXPECTED_BUILD_DIR=""
DEVICE_LIBS=""
LIBGPHOTO2_SRC=""
REQUIRE_BULB_CANCEL_RETURN=0
BULB_ARGS=()
REQUIRE_ARM_EMULATION=0
ARM_HARNESS_SRC="${POLARIS_HARNESS_SRC:-}"
# Default ON whenever --libgphoto2-src is supplied: the gate's other libgphoto2
# checks read source text only, so a tree that does not compile can pass them all.
# See check_libgphoto2_build below. Opt out with --skip-libgphoto2-build.
REQUIRE_LGP_BUILD=1

while [ $# -gt 0 ]; do
    case "$1" in
        --build)   BUILD="${2:?--build needs a path}"; shift 2 ;;
        --canary)  CANARY=1; shift ;;
        --two-shot) TWO_SHOT=1; shift ;;
        --host) HOST="${2:?}"; shift 2 ;;
        --port) PORT="${2:?}"; shift 2 ;;
        --bind) BIND="${2:?}"; shift 2 ;;
        --expected-files) EXPECTED_FILES="${2:?}"; shift 2 ;;
        --expected-sp-prefix) EXPECTED_SP_PREFIX="${2:?}"; shift 2 ;;
        --bulb-seconds) BULB_SECONDS="${2:?}"; shift 2 ;;
        --bulb-shutter-index) BULB_INDEX="${2:?}"; shift 2 ;;
        --expected-sw) EXPECTED_SW="${2:?}"; shift 2 ;;
        --expected-build-dir) EXPECTED_BUILD_DIR="${2:?}"; shift 2 ;;
        --require-bulb-cancel-return) REQUIRE_BULB_CANCEL_RETURN=1; shift ;;
        --require-arm-emulation) REQUIRE_ARM_EMULATION=1; shift ;;
        --require-libgphoto2-build) REQUIRE_LGP_BUILD=1; shift ;;
        --skip-libgphoto2-build) REQUIRE_LGP_BUILD=0; shift ;;
        --arm-harness-src) ARM_HARNESS_SRC="${2:?}"; shift 2 ;;
        --device-libs)  DEVICE_LIBS="${2:?}"; shift 2 ;;
        --libgphoto2-src) LIBGPHOTO2_SRC="${2:?}"; shift 2 ;;
        -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
        *) echo "unknown arg: $1" >&2; exit 2 ;;
    esac
done

if { [ "$CANARY" = "1" ] || [ "$TWO_SHOT" = "1" ]; } &&
   [ "$EXPECTED_FILES" != "1" ] && [ "$EXPECTED_FILES" != "2" ]; then
    echo "--canary/--two-shot requires --expected-files 1 or 2 from an independent mode contract" >&2
    exit 2
fi
if [ "$TWO_SHOT" = "1" ] && [ -z "$EXPECTED_SP_PREFIX" ]; then
    echo "--two-shot requires --expected-sp-prefix from the selected Polaris output target" >&2
    exit 2
fi
if [ -n "$BULB_SECONDS" ] && ! [[ "$BULB_SECONDS" =~ ^[1-9][0-9]*$ ]]; then
    echo "--bulb-seconds must be a positive integer" >&2
    exit 2
fi
if [ -n "$BULB_INDEX" ] && ! [[ "$BULB_INDEX" =~ ^[0-9]+$ ]]; then
    echo "--bulb-shutter-index must be a non-negative integer" >&2
    exit 2
fi
if [ -n "$BULB_INDEX" ] && [ -z "$BULB_SECONDS" ]; then
    echo "--bulb-shutter-index requires --bulb-seconds" >&2
    exit 2
fi
if [ -n "$BULB_SECONDS" ] && [ "$CANARY" = "0" ] && [ "$TWO_SHOT" = "0" ]; then
    echo "--bulb-seconds requires --canary or --two-shot" >&2
    exit 2
fi
if [ -n "$EXPECTED_SW" ] && ! [[ "$EXPECTED_SW" =~ ^[0-9]+(\.[0-9]+){3,4}$ ]]; then
    echo "--expected-sw must be a four- or five-component numeric version" >&2
    exit 2
fi
if [ -n "$EXPECTED_SW" ] && [ "$CANARY" = "0" ] && [ "$TWO_SHOT" = "0" ]; then
    echo "--expected-sw requires --canary or --two-shot" >&2
    exit 2
fi
if [ -n "$EXPECTED_BUILD_DIR" ] && [ "$CANARY" = "0" ] && [ "$TWO_SHOT" = "0" ]; then
    echo "--expected-build-dir requires --canary or --two-shot" >&2
    exit 2
fi
if [ -n "$BULB_SECONDS" ]; then
    BULB_ARGS+=(--bulb-seconds "$BULB_SECONDS")
    if [ -n "$BULB_INDEX" ]; then
        BULB_ARGS+=(--bulb-shutter-index "$BULB_INDEX")
    fi
fi
# Issue #251: gating a real candidate always requires the cancellation-return
# diagnostic. It is implied rather than opt-in so a candidate can never be
# declared offline-qualified without the return path having been executed.
if [ -n "$BUILD" ]; then
    REQUIRE_BULB_CANCEL_RETURN=1
fi
pass=0; fail=0; skip=0
failed=""; skipped=""

    # --- provenance registry: every recorded hash must match the artifact on disk
    # A registry row that looks verifiable but is not is worse than no row: a
    # placeholder SHA-256 was committed once already. Any row whose artifact is
    # present locally is recomputed and compared; a mismatch is a failure.
    check_registry_hashes() {
        local registry="$ROOT/docs/FWPKT-PROVENANCE-CONTRACT.md"
        [ -f "$registry" ] || { skp "provenance registry hash check (no registry)"; return 0; }
        local checked=0 bad_rows=""
        local row id md5 sha art real_md5 real_sha
        while IFS= read -r row; do
            id="$(printf '%s' "$row" | sed -n 's/^| \([a-z0-9][a-z0-9._-]*\).*/\1/p')"
            [ -n "$id" ] || continue
            md5="$(printf '%s' "$row" | grep -oE '`[0-9a-f]{32}`' | head -1 | tr -d '`')"
            sha="$(printf '%s' "$row" | grep -oE '`[0-9a-f]{64}`' | head -1 | tr -d '`')"
            [ -n "$md5" ] || continue
            art="$ROOT/out/$id/FwPkt.zip"
            [ -f "$art" ] || continue          # artifact not built here: not checkable
            real_md5="$(md5sum "$art" | cut -d' ' -f1)"
            real_sha="$(sha256sum "$art" | cut -d' ' -f1)"
            checked=$((checked+1))
            [ "$real_md5" = "$md5" ] || bad_rows="$bad_rows $id(md5)"
            if [ -n "$sha" ] && [ "$real_sha" != "$sha" ]; then
                bad_rows="$bad_rows $id(sha256)"
            fi
        done < "$registry"
        if [ "$checked" -eq 0 ]; then
            skp "provenance registry hash check (no built artifacts to compare)"
        elif [ -n "$bad_rows" ]; then
            bad "provenance registry hash check (mismatch:$bad_rows)"
        else
            ok "provenance registry hash check ($checked artifact(s) verified against the registry)"
        fi
    }

ok()   { pass=$((pass+1)); echo "PASS: $1"; }
skp()  { skip=$((skip+1)); skipped="$skipped $1"; echo "SKIP: $1 (prerequisite unavailable)"; }

# A failure that names a log file must print that log.
#
# Every check in this gate redirects its output to /tmp/prerelease-*.log and, on
# failure, reported only the path. Locally that is fine -- the file is still there
# when you look. In CI it is not: the runner is thrown away, so the message
# "FAIL: container deterministic harness (exit 1; log: /tmp/prerelease-deterministic.log)"
# is a dead end. On 2026-11-12 PR #334 -- a docs-only change -- failed exactly this
# check, and nothing about *why* was recoverable from the run log at all. The only
# way to learn anything was to re-run, which happened to pass, so the failure was
# recorded as a flake with no evidence either way. That is the same class of problem
# as reporting OK for a check that never ran: a gate that cannot explain its own
# red verdict is not usable as a gate.
#
# Dumping happens inside bad() rather than at each call site so it also covers any
# check added later, and so a site cannot forget it.
bad() {
    fail=$((fail+1)); failed="$failed $1"; echo "FAIL: $1"
    local msg="$1" log
    for log in $(printf '%s\n' "$msg" | grep -oE '/[^ ]+\.log' | sort -u); do
        if [ -f "$log" ]; then
            # Tail, not cat: the interesting part of a failing harness is the end,
            # and some of these logs are large. 120 lines is enough to see which
            # sub-test died and its assertion, without flooding CI logs.
            echo "----- begin $log (last 120 lines) -----"
            tail -n 120 "$log" 2>/dev/null || echo "  (could not read $log)"
            echo "----- end $log -----"
        else
            echo "  (named log does not exist: $log)"
        fi
    done
}

# Resolve a FUNCTIONAL ubireader_extract_files. A wrapper can be on PATH yet
# crash at import time (its Python module installed for a different interpreter),
# so `command -v` alone is not enough. Try the PATH candidate first, then the
# known-good /work/bin wrapper used by the native build runner; require --help
# to exit 0. Prints the chosen binary on stdout; non-zero exit if none works.
resolve_ubireader() {
    local c
    for c in "$(command -v ubireader_extract_files 2>/dev/null || true)" \
             /work/bin/ubireader_extract_files; do
        [ -n "$c" ] && [ -x "$c" ] || continue
        if "$c" --help >/dev/null 2>&1; then
            printf '%s\n' "$c"
            return 0
        fi
    done
    return 1
}

# Resolve a functional ARM objdump for the pgphoto timed-Bulb dispatch check.
# The cross-toolchain is often not on PATH (e.g. only under /run/host/usr/bin,
# where it also needs the host dynamic linker + lib paths). Probe PATH then the
# known host location; require --version to exit 0. Prints a runnable command:
# either the direct binary (PATH case) or a generated exec-wrapper (host case).
resolve_objdump() {
    local c probe
    for c in "$(command -v arm-linux-gnueabi-objdump 2>/dev/null || true)" \
             /run/host/usr/bin/arm-linux-gnueabi-objdump; do
        [ -n "$c" ] && [ -x "$c" ] || continue
        # Direct probe.
        if "$c" --version >/dev/null 2>&1; then
            printf '%s\n' "$c"; return 0
        fi
        # Host-binary case: needs the host dynamic linker + host lib paths.
        if [ -x /run/host/lib64/ld-linux-x86-64.so.2 ] && \
           LD_LIBRARY_PATH=/run/host/usr/lib/x86_64-linux-gnu:/run/host/lib/x86_64-linux-gnu \
               /run/host/lib64/ld-linux-x86-64.so.2 "$c" --version >/dev/null 2>&1; then
            probe="/tmp/prerelease-objdump-host.sh"
            {
                echo '#!/bin/sh'
                printf 'exec env LD_LIBRARY_PATH=/run/host/usr/lib/x86_64-linux-gnu:/run/host/lib/x86_64-linux-gnu /run/host/lib64/ld-linux-x86-64.so.2 %s "$@"\n' "$c"
            } > "$probe"
            chmod +x "$probe"
            printf '%s\n' "$probe"
            return 0
        fi
    done
    return 1
}

echo "=== Polaris pre-release gate ($(date -u +%Y-%m-%dT%H:%M:%SZ)) ==="

# ----------------------------------------------------------------------------
# 1. Deterministic container regression harness (patch/patcher behaviour).
#    Exit policy: runnable failure -> red; exit 2/77 = prerequisite skip.
# ----------------------------------------------------------------------------
if bash tests/run_deterministic.sh > /tmp/prerelease-deterministic.log 2>&1; then
    ok "container deterministic harness ($(grep -o '[0-9]* passed' /tmp/prerelease-deterministic.log | tail -1))"
else
    rc=$?
    if [ "$rc" = "2" ] || [ "$rc" = "77" ]; then
        skp "container deterministic harness"
    else
        bad "container deterministic harness (exit $rc; log: /tmp/prerelease-deterministic.log)"
    fi
fi

# ----------------------------------------------------------------------------
# 2. Coded Python regression tests (scenario routing, stability catalogue,
#    trace tooling, Bulb variation matrix, astro multi-shot contract, app-burst
#    wire framing, canary file-check contract, capture-outcome classification and
#    shipped-artifact verification).
#    These encode the invariants of everything we believe is working; a new
#    regression must break one.
#
#    MAINTENANCE: this explicit list drifted once and five suites -- including
#    test_verify_installed_build.py, which is directly release-relevant -- went
#    unrun while the gate still reported GREEN. The list now lives in PY_TESTS below
#    and the drift guard fails the gate whenever a tests/test_*.py exists that is not
#    named there, so adding a suite forces a deliberate decision.
#
#    Every suite listed must be offline-safe: it may bind loopback and monkeypatch
#    socket.socket.connect, but must not require the Polaris. Device-dependent work
#    belongs in section 4, which is opt-in.
# ----------------------------------------------------------------------------
# Single source of truth: this array is what runs AND what the drift guard below
# checks against. An earlier version kept the list inline in the pytest invocation
# and re-extracted it with sed, which is fragile and was itself wrong once.
PY_TESTS=(
    tests/test_pentax_scenario_routing.py
    tests/test_pentax_stability_scenarios.py
    tests/test_pentax_stability_trace.py
    # #359 -- the K-1 II drove AF successfully on the rig for the first time ever
    # (v121, Manual/B mode, 2026-11-29) and nothing protected it. scripts/
    # check-af-fix.py existed but was named by one line of prose and executed by
    # no runner: a guard that never runs protects nothing, the same blindness
    # that let test_verify_installed_build.py sit unrun while this gate reported
    # GREEN. Pins the checker against two verbatim config.c extracts (fix commit
    # and its parent) so it cannot silently stop matching functions -- it once
    # "passed" while looking for _set_Pentax_AutofocusDrive, which does not exist.
    # Offline-safe: no camera, no rig, 0.1 s.
    tests/test_pentax_af_regression.py
    # The same session: the K-01 and K-3 III were not recognised on the rig but
    # both were recognised on the PC with the same cable seconds later. Two wrong
    # conclusions were available from that -- "the rig can't see Pentax" (false:
    # the supervisor fingerprints every Pentax product ID, asserted here against
    # a stubbed sysfs) and "the driver doesn't know these bodies" (false for PTP
    # modes). The real boundary is the USB mode the body enumerates. Offline-safe;
    # the three fork-source checks SKIP when the libgphoto2 checkout is absent,
    # never silently pass.
    tests/test_pentax_recognition_regression.py
    # v121 is pinned to 089ae66c7, which does NOT contain 9877ed72b -- so every
    # section-qualified config read on a K-1 II costs 63 transactions / ~8.27 s
    # instead of 13 / ~2.19 s, ~100 times per boot. The gate checked #359 (which
    # 089ae66c7 does contain) and reported GREEN on exactly that tree, so a green
    # gate proved nothing about config-read cost. The checker compiles the four
    # _confname_* helpers against an 11-row truth table rather than grepping for
    # their names; five mutations (three behavioural, symbols intact) are asserted
    # to fail. Offline-safe: needs a compiler, no camera, no rig, ~0.3 s.
    tests/test_pentax_config_name_regression.py
    # #405: the checker that makes a full body SD card attributable. PTP_RC_StoreFull
    # arrives as GP -8 and pgphoto discards it, which is exactly how the 2026-12-04 AF
    # failure presented (opcode 262 ret:-8, opcode 286 state:1, nothing in Clog naming
    # the cause). The checker verifies both CALL SITES, not the helper's name, so a
    # defined-but-never-called helper cannot pass -- that distinction is the whole point,
    # because /home/ian/lgp-v117-src (276ef7437) passes check-af-fix.py and
    # check-config-name-fix.py while lacking dc2848f84 entirely. Four mutations (comment
    # stripping, capture path, header declaration, each storage query) are asserted to
    # fail; two of them survived a first draft of these tests, which is why the storage
    # assertions are now per-query rather than an either/or. Offline-safe: no camera.
    tests/test_check_storefull_reporting_fix.py
    # The gate's own --build argument validation. Passing the candidate DIRECTORY instead
    # of <candidate>/FwPkt used to satisfy `[ -e ]` and then fail five package checks at
    # once, which on 2026-12-04 made a GREEN candidate (v128, 34/0/1) read as unshippable --
    # and I misread it twice before checking the documented form in this script's header.
    # A release gate that sends you to fix something that is not broken is the worst failure
    # mode it has. Tests extract check_build_shape from this file, so they cannot drift from
    # it, and one asserts the embedded python3 -c block still compiles: a dedent there turns
    # a SyntaxError into "no stock firmware/FwPkt.zip in repo", silently downgrading a
    # mandatory gate to a SKIP. Offline-safe: pure path inspection, ~0.05 s.
    tests/test_gate_build_shape.py
    # I wrote that the K-3 III "never enumerated" on the rig and its case was
    # "below our code". Too strong: the observation was *not enumerated on one path
    # at one time*, via direct USB-C -- a port that has never enumerated any camera
    # here. The body HAS enumerated and worked on Polaris (o-v9p: 25fb:0189, preview
    # frames, 10 captures correlated 264/773, SP_0051.dng, preview restored), and a
    # rig-side Clog carries the ID independently of any PC. I also inferred "power
    # delivery" from runtime-PM state; VBUS is unobservable on this kernel. This
    # suite pins the corrected framing and the evidence it rests on, so the absolute
    # wording cannot return. Offline-safe: reads docs only, no camera, no rig, 0.03 s.
    tests/test_k3iii_claim_scope.py
    # Offline tests for scripts/k3iii-hub-l0-evidence.sh, the harness that records
    # Layer-0 USB evidence on the hub path. Stubbed ssh means no rig, no network and
    # no camera are needed. They pin three things that would otherwise produce a
    # bundle that looks valid but proves nothing: the identity gate refusing the
    # TP-Link router at 192.168.0.1, refusals staying scoped to "this path at this
    # time" instead of asserting unsupported/unconnectable, and power being reported
    # unobservable rather than absent. Mutation-tested against the script itself.
    tests/test_k3iii_hub_evidence_harness.py
    # scripts/verify-device-install.py is the only read-only way to answer "what is
    # actually installed on the device". The gate's own closing message used to send
    # the reader to o-v17a-autonomous-install.sh, which is hard-blocked (#398) because
    # its install path stages FwPkt.zip while the on-boot watcher reads the extracted
    # tree -- it installs nothing while looking fine (#58). These tests pin the
    # verifier's exit codes (0/3/4/5, never a default success) and, most importantly,
    # its read-only guard: an AST walk asserting every ssh_run() call site passes a
    # literal command whose verb is cat/sha256sum/sed. Writing it surfaced three ways
    # that guard would have been silently inert -- ast.Name carries the identifier in
    # .id not .name, the command is args[1] not args[0], and a substring check for text
    # that also appears in its own caller -- so five mutations must be detected here.
    # Offline-safe: fake ssh on PATH, no device, no network, 0.5 s.
    tests/test_verify_device_install.py
    tests/test_canary_bulb.py
    tests/test_canary_two_shot.py
    # #420: the probe must read the loader's cached exposure-mode dial over HTTP so the
    # B-mode guard works on a live body without claiming USB (the SSH gphoto2 path loses
    # at -53 before any PTP request). These pin the probe-side reader: it parses the JSON,
    # camera_exposure_mode() prefers the cache and launches NO gphoto2 subprocess when it
    # answers, an unreachable cache falls back to the documented SSH path, and the default
    # (no base URL) keeps the old behaviour so existing callers are unaffected. Offline-safe:
    # urlopen is faked, no device, no network, ~0.03 s.
    tests/test_canary_exposure_cache.py
    # #412 -- command 268 answers RD:1 with a single collapsed entry while the dial
    # is physically on B, which is correct for Bulb. shutter_options() refused RD:1
    # unconditionally, so --list-shutters exited 1 in exactly the state the issue must
    # be observed in. Pins that the read path tolerates RD:1 and that every write path
    # still refuses it, since RD:1 genuinely blocks a WRITE.
    tests/test_canary_shutter_readonly.py
    # #420 server half: runs the real polaris-httpd against a fixture cache file and asserts
    # /api/exposure-mode returns the loader's dial labelled as a cache with its age, reports
    # available:false (never a fabricated mode) when no cache exists, and cannot be mutated by
    # a stray query string. Skips loudly if gcc/webui.h are unavailable -- an unexecuted gate
    # test is the #292/#299 failure mode. Offline-safe: loopback only, ~1.7 s.
    tests/test_exposure_mode_endpoint.py
    tests/test_pentax_bulb_variations.py
    tests/test_astro_multishot.py
    tests/test_display_fwver_monotonic.py
    tests/test_release_number_matches_display_fwver.py
    # A firmware-only builder must not publish under an astro-vNNN name. v120 did
    # exactly that: six published files where .118 publishes seventeen, no kit
    # archives, and nothing complained because the completeness gate is not on
    # that code path. Pinned here so the guard cannot silently stop working --
    # the same class of blindness that let .117 and .118 ship without
    # astro-bundle.tar.gz.
    tests/test_firmware_only_builder_rejects_astro_id.py
    # Added for #389: the widget-enumeration A/B was run twice badly before it was
    # run once well. INI settings syntax made libgphoto2's verify_settings() unlink
    # the file, so cachetime=30 silently measured the default and a 45% "improvement"
    # was retracted; separately a refused OpenSession (0x02fa) looked like the fastest
    # run because op counts were tiny and wall clock huge. Both traps are asserted here
    # so a future A/B cannot repeat them. Offline-safe: no camera, no network, 0.1 s.
    tests/test_bench_widget_enumeration.py
    tests/test_webui_shows_running_build.py
    tests/test_fwpkt_private_upload.py
    tests/test_manual_states_sd_layout.py
    tests/test_build_and_install_entrypoint.py
    tests/test_build_tooling.py
    tests/test_polaris_bulb_dispatch_arm.py
    tests/test_polaris_bulb_cancel_result_arm.py
    tests/test_agent_sandbox_check.py
    tests/test_agent_host_config_check.py
    tests/test_app_burst_protocol.py
    tests/test_canary_file_check.py
    tests/test_pull_mlog_clog.py
    tests/test_camera_layer_report.py
    tests/test_camera_death_watch_detects_pentax.py
    tests/test_sd_reliability.py
    tests/test_manifest_covers_usb_supervisor.py
    tests/test_skills_reference_real_tooling.py
    # polaris-evidence-discipline tells agents to run
    # scripts/find-authoritative-source.py before claiming a defect is not ours.
    # If that script silently returns nothing the guard reads as confirmation the
    # defect is upstream -- the exact wrong conclusion #359 got. Pinned here so the
    # guard cannot stop working without failing the gate.
    tests/test_authoritative_source_lookup.py
    tests/test_install_astro_boot_hook_failclosed.py
    tests/test_autonomous_install.py
    tests/test_assert_orphan_wrote.py
    tests/test_autojoin_boot_loop_self_heal.py
    tests/test_capture_outcomes.py
    tests/test_bulb_timeline.py
    tests/test_camera_menu_audit.py
    tests/test_control_liveness.py
    tests/test_qualification_verdict.py
    tests/test_verify_installed_build.py
    tests/test_verify_shipped_artifacts.py
    tests/test_verify_candidate_differential.py
    tests/test_candidate_identity.py
    tests/test_release_change_manifest.py
    tests/test_watch_app_crash.py
    tests/test_bt_wake_radio_liveness.py
    tests/test_astro_build_wrapper.py
    tests/test_wifi_kit_packaging.py
    tests/test_wifi_licence_on_every_build_path.py
    tests/test_apsta_down_stops_station.py
    tests/test_verify_published_candidate.py
    # publish-astro-candidate.sh dropped astro-bundle.tar.gz and the README appfs
    # row when re-publishing an existing candidate. verify-published-astro-candidate.py
    # reports an absent tarball as NOT_APPLICABLE, so the check above cannot see that
    # gap -- 6.0.0.54.117 and .118 shipped incomplete and nothing failed.
    tests/test_publish_republish_completeness.py
    # astrometry-indexes.zip shipped upstream's whole-series md5sums.txt while
    # carrying only 4110..4119, so `md5sum -c .md5sums.txt` on the rig reported
    # three phantom FAILED entries. On 2026-11-26 a genuinely truncated index-4110
    # was indistinguishable among them, and the real defect was nearly missed.
    tests/test_index_manifest_pruning.py
    # probe-config-gate.py and stress-config-gate.py match the literal prefix
    # "admission refused: site=... kind=...". A field inserted before site= makes
    # both match nothing, and a gate probe that sees zero refusals reports a clean
    # pass -- a silent false negative on the gate that catches the v115..v117 wedge.
    tests/test_refusal_line_format.py
    tests/test_probe_config_gate.py
    tests/test_setup_wifi_psk_not_in_argv.py
    # Added alongside scripts/release/install-astro-kit.sh and
    # docs/RELEASE-ENTRYPOINTS.md. Registered here deliberately: test_astro_regression.py
    # was committed by PR #299 and never listed, so it ran for nobody until #301.
    # A guard that is never executed protects nothing.
    tests/test_astro_kit_install_entrypoint.py
    tests/test_astro_kit_installer_behaviour.py
    # Re-install over an existing /app/astro must refresh VERSION. Found on real
    # hardware while deploying a kit-only build: the manifest copy loop skipped any
    # destination that already existed, so VERSION was never replaced after the
    # first install and verification failed on every subsequent release -- leaving
    # the device permanently reporting the wrong build_id (#169's failure mode).
    tests/test_install_astro_reinstall_refreshes_version.py
    tests/test_release_entrypoints.py
    # #329 apply-last contract: the .js holds the decision table, the _node.py is
    # the pytest wrapper that actually invokes it under node.
    tests/test_astro_solve_apply_node.py
    tests/test_camera_qualification_round.py
    tests/test_plate_solving_present.py
    tests/test_astro_candidate_wrapper.py
    tests/test_shipped_marker_check.py
    # #341: the WebUI upload path passes no DOWNSAMPLE, so a downscaled upload is
    # decoded at 1/4 whatever its size and the solver gets single-digit stars. It
    # returns "search_exhausted", which reads like missing index files -- the
    # indexes were verified byte-for-byte intact, so the misdiagnosis was easy.
    # Offline: drives the shipped polaris-align.sh with stubbed extract/solve.
    tests/test_align_starved_downsample_retry.py
    # The host re-exec dropped every documented env override. CANDIDATE_ID and
    # BUILD_ID have timestamp defaults, so a named candidate silently rebuilt as
    # o-main-<timestamp> -- only CHANGE_SUMMARY's mandatory check made it visible.
    # Offline: stubs flatpak-spawn and runs the real script with no docker on PATH.
    tests/test_build_and_install_env_forwarding.py
    # #337: both device-identity guards read *6.0.0.54.* , which demands a patch
    # suffix and refuses a device reporting exactly "6.0.0.54" -- in family, but
    # with nothing after the dot. The guard is for family membership, so it was
    # stricter than the thing it claims to test, and it fails exit 3 mid-deploy
    # with no override. Widening to *6.0.0.54* would be worse: it matches
    # 6.0.0.541. The shipped pattern tests the terminator instead. Offline: pulls
    # the pattern out of both scripts and evaluates it under real bash, which also
    # pins the two copies together -- they share no helper.
    tests/test_release_fwpkt_identity_pattern.py
    tests/test_stock_control.py
    # Installing v138 on 2026-12-23 hit the post-reboot "cannot read uptime" abort
    # and exited 5. Failing closed was right; what was missing is that it stopped
    # talking. The reboot had already been sent, so the flash may well have landed --
    # in which case appfs was replaced, deleting /app/astro and its boot hook, and
    # because the script exits before phase [7/7] nothing restored them. The rig then
    # served :80 with no :8090 and no autojoin for ~19h, looking like a hung device
    # rather than a half-finished install, and the log gave neither cause nor fix.
    # Pinned here so the abort keeps failing closed AND keeps naming the consequence,
    # the FwVer check to run first, and the phase-[7/7] command it skipped. Offline:
    # extracts that block from the shipped script with awk and runs it under bash.
    tests/test_release_fwpkt_timeout_recovery.py
    # scripts/api-soak.py is how "the UI says connecting again" becomes numbers, so a bug
    # in it is worse than having no harness at all: it would call a healthy driver broken,
    # or a broken one healthy. Pinned here for the two behaviours that were both wrong while
    # being written -- HTTP error bodies must be captured (502-warm-up and 502-stale-frame are
    # different defects and collapse into one class without the text), and --ignore-cold-start
    # must fail on steady-state failures but not warm-up ones (failing on cold start made every
    # real device run red for a documented artefact). Offline: serves from a throwaway
    # http.server on 127.0.0.1, no Polaris, no external network, ~16 s.
    tests/test_api_soak_harness.py
    # polaris-httpd is a single-threaded select() server, so one request that holds the
    # thread holds the entire web UI. The body-drain loop was bounded in BYTES
    # (have < sizeof req - 1) while SO_RCVTIMEO is per read(), so a client claiming a big
    # Content-Length and dribbling one byte per read re-armed the timeout ~8191 times.
    # Measured on the live v139 head: /api/version timed out outright at 25030 ms behind a
    # client dribbling 1 byte per 2 s, and took 14202 ms behind one silent client. Pinned
    # here because an absolute deadline alone does NOT fix the silent case -- a blocking
    # read() returns nothing for a deadline to be checked against -- so the suite asserts
    # both bounds hold. Builds polaris-httpd with host gcc and runs it; skips with a reason
    # if gcc or the webui embed is unavailable. ~10 s, no device, no external network.
    tests/test_httpd_body_drain_deadline.py
    tests/test_httpd_pending_connections.py
    tests/test_stock_shutter_seconds.py
    tests/test_astro_identity_poll.py
    # Added by PR #299 (ta/astro-regression-suite) but never registered here, which left
    # main RED: the drift guard below fails whenever a tests/test_*.py exists that this
    # array does not name. The suite is offline-safe -- it runs astro_regression/runner.py
    # with --offline and asserts on checked-in fixtures, no device, no network, 0.05 s.
    tests/test_astro_regression.py
    # Added for #265: the Astro bundle was complete and its solver worked on-device,
    # but nothing invoked polaris-astro-boot.sh, so the web UI never started on a
    # fresh install. These tests need no device -- SD_ROOT/APP_ROOT are overridable
    # precisely so the launch decision and the ssh-chaining decision (the one that
    # decides whether an operator keeps ssh) can be checked here instead of only on
    # hardware.
    tests/test_astro_boot_hook.py
    # Added for the v102 build blocker: `flatpak-spawn --host docker` resolves
    # `docker` on the HOST's PATH, where a shim of that same shape re-enters itself
    # and dies with rc=127 -- indistinguishable from "docker is not installed". It
    # stopped the v102 build 82 minutes after v101 shipped, with nothing in the repo
    # changed. These tests pin the absolute-path rule and check that the doctor no
    # longer advises creating the very shim that causes it.
    tests/test_host_docker_resolution.py
    # Added for #309: the WebUI shutter dispatch. Offline-safe -- it shells out to
    # node against container/astro/webui/shutter.js, which is DOM-free by design so
    # the payload strings can be asserted without a browser or a device. The gate's
    # own drift guard is what caught this: the suite existed but was not listed here,
    # so it would have run on nothing at all.
    tests/test_astro_shutter_node.py
    # #407 -- polaris-link keeps one frame per opcode, and 262 carries both AF (mod:0) and
    # MF (mod:1). On the rig an AF answer of mod:0;f:0;ret:-8 was replaced by a mod:1 reply
    # 5 ms later, before the UI's next poll, so a real camera failure was reported as "no
    # response". This runs findReply() out of the real app.js under node, and fails loudly on
    # a skip rather than passing silently when node is absent.
    tests/test_webui_reply_correlation_node.py
    # #273: the auto-join toggle posted a parameter the handler never read,
    # so every flip was a silent no-op reported as success. This suite compiles
    # polaris-httpd for the host and issues real HTTP requests against it, because
    # only a live response distinguishes 'answered ok' from 'answered ok because
    # nothing matched'. It fails on the unfixed server and passes on the fixed one.
    tests/test_wifi_api_contract.py
    # #302: chmod 600 is a no-op on vfat (fmask=0022), so wpa.conf is world-readable
    # and the script's own comments claimed otherwise. These assert the CLAIMS are
    # honest, which is the part fixable without the relocation decision.
    tests/test_setup_wifi_no_false_privacy_claim.py
    # Added for #321: a plate-solve that timed out left no record of how long it ran,
    # so "slow but eventually fine", "burned the whole cpulimit" and "failed in
    # milliseconds" were indistinguishable in the log. These extract the real
    # pick_downsample/solve_frame from the shipped script and execute them against
    # stubbed polaris-extract/polaris-align.sh, asserting on produced log output rather
    # than grepping source; mutation-tested (deleting a duration fails them, restoring
    # passes). Offline-safe: no device, no network. Also pins that both functions stay
    # POSIX-sh clean, since the script declares #!/bin/sh and runs under busybox on the
    # device -- a bashism there is a real defect, unlike the bash-declaring scripts.
    tests/test_autosolve_timing.py
    # Issue #321 follow-up, found on hardware rather than in source. solve_finish()
    # matched only polaris-solve.c's "error":"timeout" and so filed every
    # polaris-solve-independent-search timeout -- which reports
    # "failure_reason":"timeout" with rc=7 -- under "no match". The salvaged solve.log
    # from a K-3 III shows exactly that: 'solve no match: 50.37s rc=7' beside a solver
    # line saying failure_reason:timeout. Executes the real solve_finish() extracted
    # from polaris-align.sh and asserts on produced log lines, including that
    # search_exhausted stays a non-match so the two remain distinguishable in both
    # directions. Mutation-tested (removing the new clause fails 3 of 7, restoring
    # passes). Offline-safe: no device, no network.
    tests/test_solve_timeout_classification.py
    # R5 in scripts/release/check-release-gates.py. R3 only proves the build commit
    # is an ancestor of origin/main, so a candidate built from a merged-but-behind
    # commit passes every gate while shipping stale payload. That happened to v106:
    # patcher 73e3066123b7 is an ancestor of main, R3 printed OK and "(build commit
    # is contained in origin/main)", yet main had moved 20 commits ahead and two of
    # those change files that ship inside the packet (polaris-autosolve.sh and
    # polaris-align.sh, both #321). The built copies lacked FRAME_DIMS_FILE entirely.
    # These tests build a throwaway patcher repo with a real local origin remote and
    # assert R5 refuses a stale packet, accepts a current one, stays scoped to shipped
    # paths (a docs-only advance on main must not block a release), fails closed when
    # the comparison cannot run, and catches a copy matching neither commit. Verified
    # against the pre-R5 script: all five fail there, where it prints "All gates
    # passed." Offline-safe: every remote is a bare repo under tmp_path.
    tests/test_release_gate_shipped_payload_currency.py
    # build-doctor.sh section 3 is titled "at a reachable pin" and RELEASE-ENTRYPOINTS
    # advertises that it checks the pin is reachable from origin, but the script never
    # contacted origin -- it read refs/remotes/origin/main off disk and tested ancestry
    # against that. A months-old local ref still printed OK (the vacuous-pass class
    # behind issue #286), and a good pin could be reported orphaned against a stale
    # tip, which the script's own header records as a lost build attempt. Now it asks
    # origin what main actually is, refreshes if behind, and SKIPs rather than OKs when
    # origin is unreachable. These tests force a clone whose remote-tracking ref is
    # deliberately stale and assert the doctor notices, plus that --offline never
    # prints a reachability claim it did not verify. Offline-safe: origin is a local
    # bare repo; no network.
    tests/test_build_doctor_pin_reachability.py
    # The bundle README.txt shipped an instruction to run
    #   scp -r COPY-TO-SD-CARD-ROOT/. root@<ip>:/app/sd/
    # under the heading "the same layout works". It does not work: this device's sshd
    # has no sftp-server subsystem, so scp dies with "Connection closed" and legacy
    # `scp -O` hangs -- documented as binding in RELEASE-ENTRYPOINTS.md, and already
    # forbidden inside the staging scripts by test_astro_kit_install_entrypoint.py.
    # Nothing covered the prose we ship to users, which is how it survived every
    # release. Parses the heredoc that generates README.txt, so a comment in
    # build-astro.sh explaining why scp is wrong does not trip it. Offline-safe.
    tests/test_bundle_readme_no_scp.py
    # bad() must print the log a failure names. Every check here redirects to
    # /tmp/prerelease-*.log and used to report only the path, which is fine locally
    # and useless in CI where the runner is discarded. PR #334 (docs-only) failed
    # "container deterministic harness" with nothing recoverable from the run log;
    # the only way to learn anything was a re-run, which passed, so it went down as
    # an unexplainable flake. Extracts bad() from this script and executes it,
    # asserting on produced output rather than grepping source: the named log's
    # contents must appear, a trailing ')' must not corrupt the path, a message with
    # no log stays unaffected, a missing log says so, and the fail counter still
    # increments exactly once. Offline-safe: writes only under tmp_path.
    tests/test_gate_failure_prints_its_log.py
    # The gate once re-invoked itself forever because a usage example in this
    # file's header lost its leading '#': 80,787 processes and no verdict at
    # all. This asserts the recursion guard is installed before anything can
    # spawn, that a nested invocation exits 3 immediately, and that no line in
    # the header block is executable. It must run early and always -- a gate
    # that produces no output is worse than one that fails.
    tests/test_gate_no_self_recursion.py
    tests/test_webui_serves_and_stays_serving.py
    # /api/snapshot used to answer 200 image/jpeg with a frame from hours ago
    # whenever liveview_grab() failed, because the grab's return value was
    # discarded and SNAP_JPG was opened regardless. Runs the real binary, so it
    # needs the same host-gcc path as the serving suite above -- and it is the
    # only test that would have caught polaris-httpd failing to build on x86-64,
    # which silently skipped both suites while the gate still said GREEN.
    tests/test_snapshot_refuses_stale_frame.py
    # A live-view grab ran inline on polaris-httpd's single select() thread, so while
    # one /api/snapshot was in flight every other endpoint waited for the full 6 s
    # SO_RCVTIMEO. Measured on 192.168.0.1 with a K-1 II attached: /api/state 6141 ms,
    # /api/version 6141 ms and POST /api/link/send 6140 ms -- that last one being the
    # path every order takes, including shutter release (264) and AF/MF drive (262). So
    # one overlay image polling once a second could delay a shutter press by six seconds.
    # The grab now runs in a child; these tests run the real binary against a controlled
    # MJPEG source on a free port (--mjpeg-port) and assert the other endpoints answer in
    # milliseconds while it is stuck. Offline-safe, skips loudly without gcc.
    tests/test_snapshot_grab_does_not_block_httpd.py
    # autofocus.sh stepped the focuser (311), slept AF_SETTLE and then GET /api/snapshot,
    # which is served from cache inside its freshness window while the K-1 II delivers one
    # frame every ~15.1 s (measured on 192.168.0.1; the ~5.25 s figure in older notes is
    # first-frame latency after the stream opens, not the steady-state gap).
    # So most steps scored the frame fetched BEFORE their nudge: the V-curve was noise and
    # the "best step" it settled on was wherever stale frames happened to score highest.
    # Every response was 200 with a valid JPEG, so nothing said so -- the AF analogue of
    # #368. /api/snapshot/meta + ?need_after= make "a frame newer than this one" expressible
    # in milliseconds; these tests run the real httpd and the real sweep against a fake
    # source and assert each step scores a distinct, post-nudge frame. Mutation-checked both
    # directions: reverting either half fails this file. Offline-safe.
    tests/test_af_sweep_scores_fresh_frames.py
    # /api/version is the only way to tell, from the device, which astro kit is
    # installed and which firmware it was built against. Before it existed the sole
    # version on a Polaris was /app/FwVer -- the appfs version -- which an SD-kit-only
    # release never changes, so after astro-v112 the head still read .110 and a
    # correct install looked identical to a failed one. These tests run the real
    # binary (same host-gcc path as the two suites above) and assert the
    # aligned/mismatch comparison picks the right branch: a grep cannot show that,
    # and "aligned" computed wrong is worse than no stamp at all -- it would certify
    # a kit and firmware that were never built as a pair.
    tests/test_version_endpoint_reports_kit_identity.py
    # build-release-candidate.sh advertises "<stock-FwPkt.zip|dir>" but its acceptance
    # check grepped `unzip -l`, whose member names are padded with leading spaces -- so an
    # anchored (^|/)FwPkt/firmwareInfo$ pattern can never match and every zip packet on
    # disk was refused with "stock input must contain FwPkt/firmwareInfo". The packet was
    # fine; the check was broken, and it blocks firmware releases outright. These drive the
    # real script (not a duplicated regex) with a clean git tree so execution actually
    # reaches the stock check -- an earlier version used a non-git source, died on the
    # libgphoto2 check that runs first, and passed vacuously.
    tests/test_release_candidate_accepts_zip_stock.py
    # solve-now.sh discarded polaris-mount's reply (send defaults to listen_s=0,
    # so it never even read one) and printed "no frame appeared" for every
    # failure. The head was answering opcode 264 with state:-1005 while the log
    # pointed at capture timing. This drives the real script against a stub mount
    # and asserts the diagnosis, not just the exit code.
    tests/test_solve_now_reports_capture_verdict.py
    # Keep all offline-safe camera/astro helper contracts under the same gate;
    # the drift guard must not report these as unrun after they are added.
    tests/test_dng_platesolve.py
    tests/test_extract_threshold_hoist.py
    tests/test_fetch_indexes_integrity.py
    tests/test_pick_downsample_shared.py
    tests/test_solve_stage_timings.py
    # Issue N1: scripts/check-no-cookies.py existed for weeks and ran only when a
    # human remembered to run it, which is the exact failure mode this gate was
    # built to remove (#308 item 1). It is now invoked by check_credentials_not_in_
    # tracked_files above. This suite pins that wiring AND the guard's own detection,
    # because a detector whose patterns silently stop matching is the same failure in
    # a different shape. It also pins the redactor/guard marker contract and documents
    # that PSK findings have no automated remediation yet.
    # Offline-safe: reads the git index and two scripts, no camera, no network, ~2 s.
    tests/test_credential_guard.py
    # #393: release-fwpkt.sh verified identity in phase 6 and installed the astro
    # kit in phase 7 under set -euo pipefail. The kit stamp lives on the SD card
    # and survives a flash, so any fresh flash of a kit-bearing candidate compared
    # the new firmware against the previous candidate's kit, exited nonzero, and
    # phase 7 was never reached -- observed installing v121. --defer-kit-check
    # suppresses only the kit comparison; this pins both halves, because a flag
    # that silenced the whole verifier would turn a hard gate into a no-op: with
    # the flag a stale kit must not fail but a firmware/driver mismatch must still
    # fail, and without it the default stays strict. Runs the shipped
    # verify-installed-build.sh under real bash with a stub ssh on PATH.
    # Offline-safe: no device, no network, 0.15 s.
    tests/test_release_kit_check_ordering.py
    # #396: test_upload_name_ok() allowed only [A-Za-z0-9._-], so
    # "IMG_20261129 (1).jpg" -- what a browser saves when the same file is
    # downloaded twice -- came back 400, and every refusal was text/plain while the
    # client parsed JSON, so d.error was undefined and the user saw only "Upload
    # failed." Builds and runs the shipped polaris-httpd on 127.0.0.1 (loopback
    # only) so the assertions are against the binary we ship, and pins what must
    # STILL be refused -- param() URL-decodes before validation, so %2F reaches the
    # check as a literal '/', which is load-bearing for traversal. Skips with a
    # stated reason if gcc or webui generation is unavailable rather than going
    # quiet. Offline-safe: no camera, no external network, 0.6 s.
    tests/test_upload_name_acceptance.py
    # #398 -- on 2026-12-03 the v126 install was assembled by hand because
    # build-astro-candidate.sh printed artifact paths and no install command, while
    # build-release-candidate.sh did emit one. The rule lived only in prose in
    # docs/FIRMWARE-INSTALL-PROCESS.md, so it was enforced for one builder and not
    # the other. Asserts every build-*candidate*.sh names release-fwpkt.sh AND writes
    # install_command= to install-status.txt, and that the two deprecated zip-only
    # installers (#58: stages FwPkt.zip, which the on-boot watcher ignores) refuse
    # before any device contact. Verified non-vacuous by negative control: removing
    # install_command from the astro builder fails this suite. Offline-safe: reads
    # script text and runs the deprecated installers with no device present -- their
    # refusal precedes any ssh/tcp call, which is what makes executing them here safe.
    tests/test_install_path_is_enforced.py
    # #400 -- scripts/af-iteration-harness.py reported "tally: {'PASS': 8}" minutes before
    # real-world testing proved AF was completely dead. It keyed PASS on the control leg's
    # ret and never asserted that AF reached libgphoto2, so "accepted" was reported as
    # "worked"; it also returned exit 0 unconditionally, so a run where every iteration
    # failed still looked green to anything checking $?. The device evidence is 4 AF enable
    # calls with 0 "Pentax autofocus drive" lines in the operator's window, against 40
    # enables and 40 drives in my own -- ret:0 in both. The verdict logic was extracted into
    # pure functions so it can be tested without a camera. Both fixes verified non-vacuous
    # by negative control: dropping the drive requirement fails two tests, and restoring the
    # unconditional exit 0 fails two more. Offline-safe: no camera, no rig, 0.02 s.
    tests/test_af_harness_verdict.py
    # v130: the persistent live-view reader is default-on, proven on hardware
    # (0 stream opens / 60 polls vs 5 for v129). This suite pins the default, the
    # POLARIS_SNAP_STREAM=0 escape hatch, and the fallback-starvation fix (a reader
    # that exists but delivers nothing must not suppress the one-shot grab). Both
    # defaults were flipped on evidence and each flip needs its gate to fail if
    # someone silently reverses it. Offline-safe: compiles polaris-httpd for the
    # host against a fake broadcast source, loopback only.
    tests/test_liveview_stream_is_persistent.py
    tests/test_liveview_reliability_counter.py
    tests/test_liveview_snapshot_evidence.py
    # v130: opcode 263 (video record) has no implementation in any layer, but the
    # WebUI offered a working-looking record button that toggled local state and
    # sent it. Pins the button disabled, the handler refusing to toggle while
    # disabled, and the OPCODES note saying UNSUPPORTED. Offline-safe: reads
    # shipped text only, 0.02 s.
    tests/test_record_opcode_unsupported.py
    # v130: the focus jog/rack now send 262 mod:1;f:0..6 (Benro Connect values,
    # steps 1/2/3) instead of 311 adj:+/-1,+/-4, which measured ~7 s per call vs
    # 11-17 ms for 262. Pins the emitted frames, the six button values, and the
    # electronic-focus-drive labelling (the previous copy told operators to set
    # manual focus, which would make every drive fail). 311 remains for the AF
    # sweep. Offline-safe: reads shipped text only, 0.02 s.
    tests/test_focus_jog_uses_262.py
    # #217: capture-shutter-list.py counted choices with a regex that matches
    # nothing in real gphoto2 output (`Choice: 0 1/125`, not `0: ...`), so a
    # populated list reported a false EMPTY verdict, and any rc!=0 (camera busy)
    # also read as EMPTY. Pins the real grammar, the rc/type requirements, and
    # INCONCLUSIVE on error. Offline-safe: pure functions, 0.02 s.
    tests/test_capture_shutter_list_verdict.py
    # #397: head reboots were unattributable (no pstore/watchdog, dmesg resets,
    # boot log with 1970 rows + a missing entry + mtime older than content).
    # The boot hook now appends a structured record (monotonic uptime + wall +
    # previous record) to boot-record.log on the SD card every boot. Offline:
    # runs the real hook against a temp SD_ROOT.
    tests/test_boot_record.py
    # #376: test_webui_protocol.py / test_webui_full.py claimed read-only while
    # sending state-changing POSTs (Wi-Fi save, apply, shutter 264, solve-capture)
    # unconditionally, with a hard-coded device address. Both now gate writes
    # behind --allow-writes and take --host/POLARIS_HOST. This suite pins the
    # guards (negative control verified: unguarding the shutter call fails it).
    # Offline-safe: text only, never executes the probes.
    tests/test_probe_scripts_readonly_by_default.py
    # #302: wpa.conf (a PSK hash = credential) sat world-readable on vfat SD
    # where chmod is a no-op. All four touch-points (setup-wifi.sh write,
    # apsta/autojoin reads, httpd write+read) now resolve /var/lib/polaris
    # (UBIFS, mode 600 honoured) first with SD read-fallback. Offline-safe.
    tests/test_wpa_conf_ubifs_location.py
    # #291: persistent boot/install diagnostics. polaris-diagnostics.sh records
    # bounded secret-free stage events (boot/card/sync/httpd) to the SD card,
    # exports a support bundle without SSH or a running WebUI, and rotates to
    # the last boots. Boot script records at each transition, guarded for old
    # cards. Offline-safe: real script against a temp DIAG_DIR.
    tests/test_polaris_diagnostics.py
    # #352: Device panel shows the secondary-network IP (from /api/wifi sta_ip),
    # labelled separately from the AP address, 'Not connected' when no lease.
    # Offline-safe: text assertions on shipped app.js.
    tests/test_device_secondary_ip.py
    # #95-#99: Stage-2 installer safety -- backup manifest verification,
    # stock restart_gphoto restore, supervisor PID cmdline validation,
    # fail-closed stock-path discovery, preflight + rollback transaction.
    # Offline-safe: text assertions on the shipped on-device scripts.
    tests/test_stage2_installer_safety.py
    # Verify ARM call routing and fail closed on any changed instruction.
    tests/test_stage2_stream_calls.py
    # #106: enc_movw used the modified-immediate split instead of MOVW imm4:imm12
    # (wrong for imm >= 0x800; 720/1080 coincidentally passed). Exhaustive
    # round-trip against an independent decoder oracle. Offline-safe.
    tests/test_hdmi_movw_encoding.py
    # #202: autonomous installer expanded ${STAGE_RETRY_WAIT} bare under set -u
    # in the unreachable-device branch, aborting instead of retrying. Now
    # initialised once with a default. Offline-safe: text assertions.
    tests/test_autonomous_install_retry_wait.py
    # #254: direct native matcher ignored --cpulimit. Now a monotonic deadline
    # checked in catalogue-selection and triangle-matching loops, JSON timeout
    # on expiry. Behavioural: compiles the real matcher, synthetic catalogue.
    tests/test_solve_independent_deadline.py
    # Gate log race: concurrent gate runs clobbered the fixed
    # /tmp/prerelease-pytest.log, false-RED on a green suite. Per-invocation
    # mktemp path now. Offline-safe: text assertions.
    tests/test_gate_pytest_log_isolation.py
)

PY_LOG=$(mktemp /tmp/prerelease-pytest.XXXXXX.log)
if python3 -m pytest -q "${PY_TESTS[@]}" > "$PY_LOG" 2>&1; then
    # The count is not decoration. This gate once printed
    # `python regression suite ()` and still reported PASS, because a pytest
    # verbosity flag suppressed the summary line and nothing checked for it. A
    # suite that ran zero tests exits 0 too, so an exit code alone cannot prove
    # anything was executed -- require the number, and fail closed without it.
    PY_COUNT=$(grep -oE '[0-9]+ passed' "$PY_LOG" | tail -1)
    if [ -z "$PY_COUNT" ]; then
        bad "python regression suite produced no 'N passed' summary (log: $PY_LOG)"
    elif [ "${PY_COUNT% passed}" -eq 0 ]; then
        bad "python regression suite collected and ran 0 tests"
    else
        ok "python regression suite ($PY_COUNT)"
    fi
else
    bad "python regression suite (log: $PY_LOG)"
fi

# Drift guard: fail the gate when a tests/test_*.py exists that this array does not
# name. A suite nobody runs cannot catch a regression, and that is exactly how
# test_verify_installed_build.py sat unrun while this gate reported GREEN.
MISSING_TESTS="$(comm -13 \
    <(printf '%s\n' "${PY_TESTS[@]}" | sort) \
    <(ls tests/test_*.py 2>/dev/null | sort))"
if [ -n "$MISSING_TESTS" ]; then
    bad "python suites exist but are not run by this gate: $(printf '%s ' $MISSING_TESTS)"
    echo "      Add each to PY_TESTS above (offline-safe only) or delete the file."
else
    ok "python test-list drift guard (${#PY_TESTS[@]} suites, all listed)"
fi

# ----------------------------------------------------------------------------
# 2b. Live agent-host checks (issues #184, #185). These run against THIS
#     host, not fixtures: the sandbox must be enabled AND functional (a
#     missing slirp4netns silently pushed every command outside the
#     sandbox), and the model pins must exist so selection is identical
#     whether chat.experimentalModelPicker is true or false. Exit 77 =
#     no VS Code-family settings here (e.g. CI container) = prerequisite
#     SKIP, never silent green. Contract: docs/AGENT-HOST-CONFIG.md.
# ----------------------------------------------------------------------------
for checker in scripts/check-agent-sandbox.py scripts/check-agent-host-config.py; do
    set --
    [ "$checker" = "scripts/check-agent-host-config.py" ] && \
        set -- --workspace-settings .vscode/settings.json
    if out="$(python3 "$checker" "$@" 2>&1)"; then
        ok "agent host check: $checker ($(printf '%s' "$out" | head -1))"
    else
        rc=$?
        if [ "$rc" = "77" ]; then
            skp "agent host check: $checker (no VS Code settings on this host)"
        else
            bad "agent host check: $checker (exit $rc) — $out"
        fi
    fi
done

# The code-780 version patch rewrites machine code inside polestar_app, so a
# defect in it is invisible to every Python test above. Four candidates shipped
# with the patch overwriting the instruction that sets the following memset's
# length, which corrupted device info while still reporting the right version.
# This check is a shell test on a synthetic image, so it must run even when no
# built package is supplied.
if sh container/test_polestar_fwver_patch.sh > /tmp/prerelease-fwver-patch.log 2>&1; then
    ok "code-780 version patch (exact copy, memset length preserved)"
else
    bad "code-780 version patch (log: /tmp/prerelease-fwver-patch.log)"
fi

# Same reasoning as above, for the three pgphoto machine-code patches. Each one
# rewrites ARM instructions inside pgphoto, and a wrong encoding is invisible to
# every Python test: an earlier draft of the cancel writer encoded "mov r2,#0" as
# "and r2,r0,#0" and "strb r2,[ip]" as a post-indexed str, which would have shipped
# a pgphoto that corrupted memory instead of cancelling. All three are offline
# (patch_data works on bytes) and must run even with no built package supplied.
for patch_test in container/test_polaris_bulb_dispatch_patch.sh \
                  container/test_polaris_bulb_poll_budget_patch.sh \
                  container/test_polaris_cancel_writer_patch.sh; do
    name="$(basename "$patch_test" .sh)"
    if bash "$patch_test" > "/tmp/prerelease-${name}.log" 2>&1; then
        ok "pgphoto machine-code patch: $name"
    else
        bad "pgphoto machine-code patch: $name (log: /tmp/prerelease-${name}.log)"
    fi
done

# The pgphoto restart helper's lock handling, offline and package-free.
#
# These were never registered anywhere: container/test_restart_gphoto_launch_lock.sh
# has existed since issue #77 without being run by any gate, which is how the same
# class of defect reached a device. A stale /var/run/openpolaris-pgphoto.restart.lock
# made every restart answer "refusing to race" and exit 1; because /var/run here is
# UBIFS root flash rather than tmpfs, that survived reboots indefinitely, the USB
# supervisor's bounded rebind could never succeed, and a correctly enumerated K-3 III
# (25fb:0189 present in sysfs) was held quarantined for the whole boot while the WebUI
# published model:none. Nothing above would have caught it: the helper is shell, it is
# not exercised by any Python suite, and the symptom looks like a camera problem.
for lock_test in container/test_restart_gphoto_launch_lock.sh \
                 container/test_restart_gphoto_restart_lock.sh; do
    name="$(basename "$lock_test" .sh)"
    if sh "$lock_test" > "/tmp/prerelease-${name}.log" 2>&1; then
        ok "pgphoto restart helper lock handling: $name"
    else
        bad "pgphoto restart helper lock handling: $name (log: /tmp/prerelease-${name}.log)"
    fi
done

# The camera USB supervisor, offline against a fake sysfs.
#
# container/test_camera_usb_supervisor.sh is the behavioural suite for the process
# that decides when pgphoto gets restarted on a USB identity change, and it had
# never been run by any gate -- 569 lines of assertions that only executed if a
# human thought to run them. That is the same class of gap as the restart-helper
# locks above and the credential guard: a check that depends on remembering is not
# a gate. It is fully offline (fake sysfs under mktemp, stub restart helper, no
# device, no network) and takes ~57 s, which is affordable next to the suites above.
if sh "$ROOT/container/test_camera_usb_supervisor.sh" \
        > /tmp/prerelease-camera-usb-supervisor.log 2>&1; then
    ok "camera USB supervisor behaviour (restart/absence/quarantine)"
else
    bad "camera USB supervisor behaviour (log: /tmp/prerelease-camera-usb-supervisor.log)"
fi

# Behavioural coverage for the issue #297 one-shot init trace (STAGE2_TRACE_INIT_ENTRY).
#
# container/test_stage2_loader_compile.sh only proves the loader builds for ARM. The trace logic
# itself had no coverage: the shim is static (the .so exports 12 symbols and gp_camera_init is not
# among them) so it cannot be called from outside, stage2_crash_handler reads ARM-only mcontext_t
# fields so the file will not compile on x86, and qemu-arm is not in PATH here. The test therefore
# extracts the real helper from container/stage2_loader.c with awk and compiles that, so it follows
# production instead of drifting from it -- verified non-vacuous by mutating the array back to a
# single shared flag, which makes it exit 1.
if sh "$ROOT/container/test_stage2_init_trace.sh" \
        > /tmp/prerelease-stage2-init-trace.log 2>&1; then
    echo "PASS: stage2 init-trace one-shot logic (#297)"
    pass=$((pass + 1))
else
    rc=$?
    if [ "$rc" -eq 77 ]; then
        echo "SKIP: stage2 init-trace one-shot logic (no C compiler)"
        skip=$((skip + 1))
    else
        echo "FAIL: stage2 init-trace one-shot logic (#297) -- see /tmp/prerelease-stage2-init-trace.log"
        tail -20 /tmp/prerelease-stage2-init-trace.log || true
        fail=$((fail + 1))
    fi
fi

# container/test_stage2_exposure_publish.sh is the behavioural suite for the #420
# exposure-mode cache publisher. Like the trace test it extracts the real helper from
# container/stage2_loader.c with awk and compiles that on the host, because the loader
# itself only builds for ARM. It proves the file the loader writes carries every field
# the httpd endpoint and the probe both parse, and that a re-publish replaces it
# atomically rather than appending -- the failure mode that would make the cache look
# published while reading back stale or malformed values.
if sh "$ROOT/container/test_stage2_exposure_publish.sh" \
        > /tmp/prerelease-stage2-exposure-publish.log 2>&1; then
    echo "PASS: stage2 exposure-mode cache publish (#420)"
    pass=$((pass + 1))
else
    rc=$?
    if [ "$rc" -eq 77 ]; then
        echo "SKIP: stage2 exposure-mode cache publish (no C compiler)"
        skip=$((skip + 1))
    else
        echo "FAIL: stage2 exposure-mode cache publish (#420) -- see /tmp/prerelease-stage2-exposure-publish.log"
        tail -20 /tmp/prerelease-stage2-exposure-publish.log || true
        fail=$((fail + 1))
    fi
fi

# The capture wedge (docs/evidence/capture-wedge-unsafe-activity-20261126) previously
# needed hardware plus a reboot just to observe. This extracts the real admission logic
# from the libgphoto2 fork with awk and compiles it standalone, so the recorded state
# (field32=1 field36=1 field104=0x0e) is reproducible here. Skips 77 when the fork or a
# compiler is absent, same convention as the init-trace suite above.
if sh "$ROOT/container/test_pentax_capture_wedge_offline.sh" \
        > /tmp/prerelease-pentax-capture-wedge.log 2>&1; then
    echo "PASS: pentax capture wedge reproduced offline (#175 dead end)"
    pass=$((pass + 1))
else
    rc=$?
    if [ "$rc" -eq 77 ]; then
        echo "SKIP: pentax capture wedge (no libgphoto2 fork or C compiler)"
        skip=$((skip + 1))
    else
        echo "FAIL: pentax capture wedge -- see /tmp/prerelease-pentax-capture-wedge.log"
        tail -20 /tmp/prerelease-pentax-capture-wedge.log || true
        fail=$((fail + 1))
    fi
fi

# Behavioural coverage for the Pentax preview gate (#147).
#
# stage2_shim_gp_camera_capture_preview() held ~10 pieces of process-global state
# (capability disable, failure budget, cooldown deadline, session-unhealthy mark,
# settle deadline, min-interval timestamp, K-1 II cadence flag) with no host test
# of any of it. #147's invariants -- permanent errors not retried forever, terminal
# classes never relabelled as CAMERA_BUSY, generation reset clearing sticky state --
# were therefore unprotected by construction.
#
# The suite drives the real shim (it includes stage2_loader.c with STAGE2_NO_CONSTRUCTOR,
# same pattern as test_stage2_init_nullcall.c) and advances every window by writing the
# absolute deadline, so it never sleeps and cannot flake on CI load. It was mutation-
# checked: disabling the NOT_SUPPORTED disable branch fails 3 checks (and shows 51 PTP
# calls where 1 is expected), and neutralising the I/O transport branch fails 9.
#
# container/test_stage2_init_nullcall.c is registered here too. It has been tracked
# since 2026-09-21 with a working runner that passes, but no gate ever invoked it --
# a guard that never runs reads as coverage while providing none, which is the failure
# mode this issue's archaeology turned up repeatedly.
for lv_test in container/test_stage2_preview_gate.sh \
               container/test_stage2_init_nullcall.sh; do
    name="$(basename "$lv_test" .sh)"
    log="/tmp/prerelease-${name}.log"
    if sh "$ROOT/$lv_test" > "$log" 2>&1; then
        echo "PASS: $name (preview/LV state machine, #147/#124)"
        pass=$((pass + 1))
    else
        rc=$?
        if [ "$rc" -eq 77 ]; then
            echo "SKIP: $name (no C compiler)"
            skip=$((skip + 1))
        else
            echo "FAIL: $name -- see $log"
            tail -20 "$log" || true
            fail=$((fail + 1))
        fi
    fi
done

# This gate itself shipped two bare command lines, `s` and `ped`, on 2026-11-09 -- the
# tail fragments of "as" and "shipped" from a comment pasted in already hard-wrapped at
# terminal width, so the wrapped remainder landed outside the comment as executable code.
# It passed every check available: `bash -n` accepts it (two valid commands), `--help`
# never reaches it, and the gate runs `set -uo pipefail` without `-e`, so the missing
# commands returned 127 and execution continued to a green summary. Review on PR #298 is
# what found it.
#
# The lesson generalises beyond this file: any script here can absorb a wrapped paste the
# same way, and nothing in the toolchain would notice. So the check covers every tracked
# .sh, not just this one.
if sh "$ROOT/tests/test_shell_no_bare_fragments.sh" "$ROOT" \
        > /tmp/prerelease-shell-fragments.log 2>&1; then
    ok "no stray bare command lines in tracked shell scripts"
else
    bad "stray bare command lines in shell scripts (log: /tmp/prerelease-shell-fragments.log)"
    sed -n '1,20p' /tmp/prerelease-shell-fragments.log
fi

# ----------------------------------------------------------------------------
# 3. FwPkt package gates — only when a built package is supplied.
#    a) structural validation (layout, duplicates, stock SHA-256 cross-check)
#    b) firmwareInfo manifest self-consistency vs the STOCK manifest
#       (the on-board crcInfo gate: any mismatch = silent no-op install)
# ----------------------------------------------------------------------------
# --build shape check. The documented form is <candidate>/FwPkt (this script's header,
# line 13). Passing the candidate DIRECTORY instead satisfies `[ -e ]`, so the package
# block below used to run anyway and fail five checks at once: validate_fw_package reads
# a different member list, verify_firmwareinfo wants a FwPkt dir, CAND_DIR resolves to
# `out` so the install manifest looks missing, the differential reads the wrong tree, and
# appfs extraction is handed a nonexistent path. On 2026-12-04 that produced two RED runs
# against a candidate that was actually GREEN (34/0/1), and I misread it first as a defect
# in v128 and then as a defect in this gate. A wrong --build value must say so once, in
# terms of the fix, rather than impersonating five package defects. Deliberately NOT
# auto-corrected: silently retargeting which bytes get gated is how a release ends up
# describing commits that were not built. A zip path is accepted untouched --
# validate_fw_package.py branches on os.path.isdir and handles both forms.
BUILD_SHAPE_OK=1
check_build_shape() {
    local b="$1"
    if [ -d "$b" ] && [ ! -f "$b/camera/appfs.ubifs" ]; then
        BUILD_SHAPE_OK=0
        if [ -f "$b/FwPkt/camera/appfs.ubifs" ]; then
            bad "--build points at a candidate DIRECTORY, not its extracted packet: $b"
            printf '       expected --build %s/FwPkt (the form in this script header, line 13)\n' "$b" >&2
        else
            bad "--build has no camera/appfs.ubifs: $b"
            printf '       expected an extracted FwPkt packet: <candidate>/FwPkt containing\n       camera/appfs.ubifs, firmwareInfo and the other shipped members.\n' >&2
        fi
        return 1
    fi
    return 0
}
if [ -n "$BUILD" ]; then
    if [ ! -e "$BUILD" ]; then
        bad "build path not found: $BUILD"
    elif check_build_shape "$BUILD"; then
        if python3 container/validate_fw_package.py "$BUILD" > /tmp/prerelease-validate.log 2>&1; then
            ok "FwPkt structural validation ($BUILD)"
        else
            bad "FwPkt structural validation (log: /tmp/prerelease-validate.log)"
        fi

        STOCK_FI="$(mktemp)"
        if python3 -c "
import sys, zipfile
try:
    data = zipfile.ZipFile('firmware/FwPkt.zip').read('FwPkt/firmwareInfo')
except Exception as e:
    print(f'stock manifest unavailable: {e}', file=sys.stderr); sys.exit(1)
open('$STOCK_FI','wb').write(data)
" 2>/dev/null; then
            if python3 container/verify_firmwareinfo.py "$STOCK_FI" "$BUILD" > /tmp/prerelease-firmwareinfo.log 2>&1; then
                ok "firmwareInfo manifest gate (stock manifest vs $BUILD)"
            else
                bad "firmwareInfo manifest gate (log: /tmp/prerelease-firmwareinfo.log)"
            fi
        else
            skp "firmwareInfo manifest gate (no stock firmware/FwPkt.zip in repo)"
        fi
        rm -f "$STOCK_FI"

        # Immutable install manifest (issue #199): the post-reboot verify phase
        # compares every mandatory installed file's SHA-256 against this file.
        # It must exist for the candidate and its recorded zip digest must match
        # the current FwPkt.zip — a stale manifest would verify the wrong build.
        CAND_DIR="$(dirname "$BUILD")"
        if [ -f "$CAND_DIR/install-manifest.json" ]; then
            MZIP="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["zip"]["sha256"])' "$CAND_DIR/install-manifest.json" 2>/dev/null)"
            ZZIP="$(sha256sum "$CAND_DIR/FwPkt.zip" 2>/dev/null | cut -d' ' -f1)"
            if [ -n "$MZIP" ] && [ "$MZIP" = "$ZZIP" ]; then
                ok "install manifest present and current (zip sha256 matches $CAND_DIR)"
            else
                bad "install manifest stale or invalid (manifest=$MZIP zip=${ZZIP:-<missing>}; regenerate with scripts/generate-fwpkt-manifest.py)"
            fi
        else
            bad "install manifest missing for candidate ($CAND_DIR/install-manifest.json; run scripts/generate-fwpkt-manifest.py)"
        fi

        # Shipped-artifact differential (#214 follow-up). A display version is a claim
        # about behaviour, so two candidates whose shipped bytes are identical cannot
        # both be true -- and one version moving several components must describe them
        # all. The commit binding cannot see either case: the patcher sha moves when a
        # README is edited. Ground truth this catches: `.69` was registered as carrying
        # only the dark-frame budget while `libpolaris_stage2.so` also moved.
        DIFF_LOG="/tmp/prerelease-differential.log"
        if python3 scripts/verify-candidate-differential.py \
                --current "$CAND_DIR" --auto-detect > "$DIFF_LOG" 2>&1; then
            if grep -q '^SKIP:' "$DIFF_LOG"; then
                skp "shipped-artifact differential: $(grep -m1 '^SKIP:' "$DIFF_LOG" | cut -c7-)"
            elif grep -q '^WARN:' "$DIFF_LOG"; then
                ok "shipped-artifact differential (WARN: multi-component version, see $DIFF_LOG)"
                sed -n '/^WARN:/,/must describe/p' "$DIFF_LOG" | sed 's/^/      /'
            else
                ok "shipped-artifact differential ($(grep -cE '^  /app' "$DIFF_LOG") shipped files changed vs previous candidate)"
            fi
        else
            bad "shipped-artifact differential failed (see $DIFF_LOG)"
            sed 's/^/      /' "$DIFF_LOG" | head -12
        fi

        # Audit both the app-side request branch and pgphoto's concrete timed
        # Bulb dispatch in the exact repacked appfs.
        # Use a FUNCTIONAL ubireader (PATH first, then /work/bin); a broken
        # wrapper on PATH must not shadow a working one, and a missing/broken
        # tool is a prerequisite gap -> SKIP (never silent green).
        if UBI="$(resolve_ubireader)"; then
            PATCH_AUDIT_DIR="$(mktemp -d)"
            if "$UBI" -o "$PATCH_AUDIT_DIR" "$BUILD/camera/appfs.ubifs" \
                >/tmp/prerelease-appfs-extract.log 2>&1; then
                APP_BIN="$(find "$PATCH_AUDIT_DIR" -type f -path '*/bin/polestar_app' -print -quit)"
                if [ -n "$APP_BIN" ] && \
                   python3 container/polestar_bulb_patch.py "$APP_BIN" \
                       >/tmp/prerelease-polestar-bulb.log 2>&1; then
                    ok "polestar_app original Bulb branch intact in repacked appfs"
                else
                    bad "polestar_app contains a retired Bulb patch or unknown branch (log: /tmp/prerelease-polestar-bulb.log)"
                fi
                PGPHOTO_BIN="$(find "$PATCH_AUDIT_DIR" -type f -path '*/lib/stage2/pgphoto.stage2ondisk' -print -quit)"
                if [ -n "$PGPHOTO_BIN" ]; then
                    if OBJDUMP_BIN="$(resolve_objdump)"; then
                        if OBJDUMP="$OBJDUMP_BIN" python3 container/polaris_bulb_dispatch_patch.py "$PGPHOTO_BIN" --check \
                            >/tmp/prerelease-pgphoto-bulb.log 2>&1; then
                            ok "pgphoto timed Bulb dispatch present in repacked appfs"
                        else
                            bad "pgphoto timed Bulb dispatch missing or invalid (log: /tmp/prerelease-pgphoto-bulb.log)"
                        fi
                    else
                        skp "pgphoto timed Bulb dispatch check (no functional arm-linux-gnueabi-objdump on PATH or /run/host/usr/bin)"
                    fi
                else
                    # Machine-checkable predicate (issue #199): a SKIP for the
                    # pgphoto.stage2ondisk check is acceptable ONLY when the
                    # repacked appfs has no lib/stage2 tree at all (the
                    # candidate is not a full-libgphoto2 build, so the on-disk
                    # trampoline is nonmandatory). If lib/stage2 IS present but
                    # pgphoto.stage2ondisk is missing, the selected gate fails.
                    if [ -d "$PATCH_AUDIT_DIR/lib/stage2" ]; then
                        bad "pgphoto.stage2ondisk missing although appfs ships a lib/stage2 tree (mandatory for full-libgphoto2 candidates)"
                    else
                        skp "pgphoto timed Bulb dispatch check (no lib/stage2 tree in repacked appfs — stage2ondisk nonmandatory, machine-checked)"
                    fi
                fi
            else
                bad "appfs extraction for Bulb dispatch checks (log: /tmp/prerelease-appfs-extract.log)"
            fi
            rm -rf "$PATCH_AUDIT_DIR"
        else
            skp "polestar_app and pgphoto Bulb marker gates (no functional ubireader_extract_files on PATH or /work/bin)"
        fi
    fi
else
    echo "INFO: no --build given; package gates skipped (offline gate only)"
fi

# ----------------------------------------------------------------------------
# 3b. Shipped-artifact gates (#214 D1, D2).
#     The upstream regression suite runs against a meson build configured
#     -Dcamlibs=ptp2,pentax,directory, while the shipped libraries come from an
#     autotools build with --without-libxml-2.0 --without-jpeg --without-libcurl.
#     Same commit, different dependency graph, so those tests never exercise what
#     actually ships. Rather than reconciling the two configurations, assert the
#     artifact: every DT_NEEDED of every shipped .so must resolve inside the shipped
#     tree or from the device runtime, and the loader's compiled-in module directories
#     plus the manifest's mandatory paths must match the tree that was built.
#     Needs no device and no container runtime, so it runs whenever a build exists.
if [ -n "$BUILD" ] && [ "$BUILD_SHAPE_OK" = 1 ]; then
    STAGE2_DIR="$(dirname "$BUILD")/stage2-ondisk"
    if [ ! -d "$STAGE2_DIR" ]; then
        # Some candidates stage the tree under the build dir itself.
        for cand in "$BUILD/../stage2-ondisk" "$BUILD/stage2-ondisk"; do
            [ -d "$cand" ] && STAGE2_DIR="$(cd "$cand" && pwd)" && break
        done
    fi
    if [ -d "$STAGE2_DIR" ]; then
        VERIFY_ARGS=("$STAGE2_DIR")
        if [ -n "$DEVICE_LIBS" ]; then
            if [ -f "$DEVICE_LIBS" ]; then
                VERIFY_ARGS+=(--device-libs "$DEVICE_LIBS")
            else
                bad "--device-libs file not found: $DEVICE_LIBS"
            fi
        else
            echo "INFO: no --device-libs given; using the built-in allowlist derived from a captured loader trace. Capture \`ls -1 /app/lib\` on the target for an authoritative reading."
        fi
        if [ -n "$LIBGPHOTO2_SRC" ] && [ -d "$LIBGPHOTO2_SRC" ]; then
            VERIFY_ARGS+=(--source "$LIBGPHOTO2_SRC")
        fi
        if python3 scripts/verify-shipped-artifacts.py "${VERIFY_ARGS[@]}" \
                > /tmp/prerelease-shipped-artifacts.log 2>&1; then
            ok "shipped .so dependencies and version pins"
        else
            bad "shipped .so dependencies or version pins (log: /tmp/prerelease-shipped-artifacts.log)"
            sed -n '1,20p' /tmp/prerelease-shipped-artifacts.log
        fi

        # The two cameras this product is sold to work with must be present in the
        # camlib bytes that ship, not merely in the source tree.
        #
        # container/patch.sh logs "local-source target models: K-1 II and K-3 III
        # present" after grepping source, and test_polaris_pentax_build_package.sh
        # asserts that log line. Neither opens a .so. A camlib built from correct
        # source but with the model table filtered or truncated passes all of it and
        # still ships a camera nobody can see -- which is the shape of #297, where
        # the operator's symptom was real while every source-side check was green.
        #
        # Asserted against ptp2.so specifically: verified on a real build that
        # pentax.so carries Pentax:K1II/K3/K3II and 14 others but NOT
        # 'Pentax:K-1 Mark II (PTP mode)' or 'Pentax:K-3 Mark III (MTP mode)'.
        if sh "$ROOT/container/check_camlib_target_models.sh" "$STAGE2_DIR" \
                > /tmp/prerelease-camlib-target-models.log 2>&1; then
            ok "shipped camlib serves K-1 II and K-3 III"
        else
            bad "shipped camlib target models (log: /tmp/prerelease-camlib-target-models.log)"
            sed -n '1,20p' /tmp/prerelease-camlib-target-models.log
        fi
    else
        skp "shipped .so dependency and version-pin gates (no stage2-ondisk tree beside $BUILD)"
    fi
fi

# ----------------------------------------------------------------------------
# 4. Live device gates — only when requested AND the Polaris is reachable.
#    Camera must be ON and attached for these (see AGENTS.md canary rule).
#    The probe first checks reachability so a powered-off gimbal reports SKIP,
#    not FAIL.
# ----------------------------------------------------------------------------
if [ "$CANARY" = "1" ] || [ "$TWO_SHOT" = "1" ]; then
    LIVE_LOGS=$(mktemp -d /tmp/prerelease-live.XXXXXX) || exit 1
    echo "Live gate transcripts: $LIVE_LOGS"
    if python3 scripts/canary-probe.py --host "$HOST" --port "$PORT" --bind "$BIND" --probe \
        > "$LIVE_LOGS/probe.log" 2>&1 && grep -Eq ' SUMMARY model=.* state=1 ' "$LIVE_LOGS/probe.log"; then
        ok "canary probe (device reachable, camera state=1)"
        VERSION_GATE_OK=1
        if [ -n "$EXPECTED_BUILD_DIR" ]; then
            if scripts/verify-installed-build.sh "$EXPECTED_BUILD_DIR" --host "$HOST" > "$LIVE_LOGS/installed-build.log" 2>&1; then
                ok "installed build identity"
            else
                bad "installed build identity (log: $LIVE_LOGS/installed-build.log)"
                VERSION_GATE_OK=0
            fi
        fi
        if [ -n "$EXPECTED_SW" ]; then
            if python3 scripts/canary-probe.py --host "$HOST" --port "$PORT" --bind "$BIND" --probe \
                --expected-sw "$EXPECTED_SW" \
                > "$LIVE_LOGS/firmware-version.log" 2>&1; then
                ok "code-780 firmware version ($EXPECTED_SW)"
            else
                bad "code-780 firmware version ($EXPECTED_SW; log: $LIVE_LOGS/firmware-version.log)"
                VERSION_GATE_OK=0
            fi
        fi

        # Do not put the shutter through a candidate whose identity check has
        # failed.  This keeps a bad version response a red release check,
        # rather than allowing a later capture result to obscure it.
        if [ "$VERSION_GATE_OK" = "1" ] && [ "$fail" -eq 0 ]; then
            if [ "$CANARY" = "1" ]; then
                if python3 scripts/canary-probe.py --host "$HOST" --port "$PORT" --bind "$BIND" --shot \
                    --expected-files "$EXPECTED_FILES" \
                    "${BULB_ARGS[@]}" \
                    > "$LIVE_LOGS/canary-shot.log" 2>&1; then
                    ok "canary shot (lifecycle + file event)"
                else
                    bad "canary shot (log: $LIVE_LOGS/canary-shot.log)"
                fi
            fi
            if [ "$TWO_SHOT" = "1" ] && [ "$fail" -ne 0 ]; then
                skp "two-shot withheld after failed canary"
            elif [ "$TWO_SHOT" = "1" ]; then
                if python3 scripts/canary-two-shot.py --host "$HOST" --port "$PORT" --bind "$BIND" \
                    --expected-files "$EXPECTED_FILES" \
                    --expected-sp-prefix "$EXPECTED_SP_PREFIX" \
                    "${BULB_ARGS[@]}" \
                    > "$LIVE_LOGS/twoshot.log" 2>&1; then
                    ok "two-shot gate (two distinct files, fail-closed)"
                else
                    bad "two-shot gate (log: $LIVE_LOGS/twoshot.log)"
                fi
            fi
        else
            skp "capture withheld after failed prerequisite or identity check"
        fi
    elif grep -Eq ' SUMMARY model=.* state=-2 ' "$LIVE_LOGS/probe.log"; then
        bad "camera init failed (286 state=-2; log: $LIVE_LOGS/probe.log)"
    else
        skp "live device gates (probe failed or camera not ready; log: $LIVE_LOGS/probe.log)"
    fi
fi

check_registry_hashes

# --- rig tooling self-tests: a broken probe must not masquerade as a device state
# wait-for-rig.py reported AP_UP_SSHD_CLOSED for months against a healthy sshd,
# because its argv had no program name and subprocess raised FileNotFoundError on
# "-o", which run() swallowed as rc=2. That is a programming error reported as a
# device condition, and it wasted a whole install attempt.
check_rig_tooling_selftest() {
    local script failures="" ran=0
    for name in wait-for-rig.py capture-shutter-list.py; do
        script="$ROOT/scripts/$name"
        [ -f "$script" ] || continue
        ran=$((ran + 1))
        if python3 "$script" --self-test >/dev/null 2>&1; then
            ok "rig tooling self-test ($name argv well-formed)"
        else
            failures+="$name: $(python3 "$script" --self-test 2>&1 | head -1); "
        fi
    done
    [ "$ran" -gt 0 ] || { skp "rig tooling self-test (no rig scripts present)"; return 0; }
    [ -z "$failures" ] || bad "rig tooling self-test (invalid argv) -- $failures"
}
check_rig_tooling_selftest

# --- credential guard (issue N1) ---------------------------------------------
# The vendor account flow (code:790) writes account material -- PIN and security
# answer -- into the rotating camera log on every session. Those logs get captured
# into docs/evidence/ and this repository is public, so eight credential-bearing
# files reached origin/main. scripts/redact-evidence-credentials.py cleaned them at
# HEAD and scripts/check-no-cookies.py was written to catch the next one, but
# neither was wired to anything: the guard existed and ran only when a human or
# agent remembered to invoke it. That is precisely the failure mode this gate
# exists to remove (see #308 item 1), and a leak-detection check that nobody runs
# is worse than none, because it advertises protection that does not exist.
#
# The guard scans the git index rather than the working tree, so gitignored device
# logs are correctly out of scope -- they never reach the repository. It needs no
# rig, no docker and no built package, so it runs unconditionally here.
check_credentials_not_in_tracked_files() {
    local script="$ROOT/scripts/check-no-cookies.py" out
    [ -f "$script" ] || { skp "credential guard (scripts/check-no-cookies.py absent)"; return 0; }
    if out="$(python3 "$script" 2>&1)"; then
        ok "credential guard ($(printf '%s' "$out" | tail -1))"
    else
        bad "credential guard (tracked files contain credential material) -- $(printf '%s\n' "$out" | head -1)"
        printf '%s\n' "$out" | sed 's/^/    /' >&2
    fi
}
check_credentials_not_in_tracked_files

# --- libgphoto2 source contracts, run against the exact tree that built this candidate
# .75 (libgphoto2 e7d0cf1dd) made every timed capture spin forever waiting for a file
# that never arrives -- a fail-closed shutter write plus an unsupported GetDevicePropValue
# readback. Nothing in the build caught it, because the gate never ran libgphoto2's own
# source contract: build-release-candidate.sh did not pass --libgphoto2-src, so the gate
# only checked provenance. This is the check that would have blocked .75 at build time.
check_libgphoto2_capture_contract() {
    if [ -z "$LIBGPHOTO2_SRC" ] || [ ! -d "$LIBGPHOTO2_SRC" ]; then
        skp "libgphoto2 capture contract (no --libgphoto2-src supplied)"
        return 0
    fi
    local contract="$LIBGPHOTO2_SRC/tests/test-pentax-capture-contract.py"
    local lib="$LIBGPHOTO2_SRC/camlibs/ptp2/library.c"
    if [ ! -f "$contract" ] || [ ! -f "$lib" ]; then
        bad "libgphoto2 capture contract (source tree at $LIBGPHOTO2_SRC lacks tests/test-pentax-capture-contract.py or camlibs/ptp2/library.c)"
        return 0
    fi
    local out
    if out="$(python3 "$contract" "$lib" 2>&1)"; then
        ok "libgphoto2 capture contract (timed Bulb fallback reaches the capture)"
    else
        bad "libgphoto2 capture contract: $(printf '%s' "$out" | head -1)"
    fi
}
check_libgphoto2_capture_contract

# --- #359: the AF fix must be in the exact tree that built this candidate
# On 2026-11-29 the K-1 II drove autofocus on the rig for the first time ever, on
# v121 (pin 089ae66c7). The fix is one removed condition in
# _get_Pentax_AutofocusDrive: it used to return GP_ERROR_NOT_SUPPORTED unless the
# model was in the PC-live-view table, which deleted the widget from the tree so
# pgphoto's _find_widget_by_name failed and AF reported -1 with no diagnostic.
# That is a single-line deletion in a 15k-line file, and a rebase or pin bump can
# drop it silently -- provenance would still report a plausible commit and every
# other check would stay green while AF went back to broken on old-focus bodies.
#
# scripts/check-af-fix.py already existed but was run by nothing: named in one
# line of docs prose and never invoked by any runner. This wires it to the tree
# that actually compiled the candidate, which is the only place the check means
# anything. A missing --libgphoto2-src is a SKIP (prerequisite gap); a supplied
# tree without the fix is a FAIL, because shipping it regresses the one AF result
# we have on hardware.
check_libgphoto2_af_fix() {
    local checker="$ROOT/scripts/check-af-fix.py"
    if [ -z "$LIBGPHOTO2_SRC" ] || [ ! -d "$LIBGPHOTO2_SRC" ]; then
        skp "libgphoto2 AF fix #359 (no --libgphoto2-src supplied)"
        return 0
    fi
    if [ ! -f "$checker" ]; then
        bad "libgphoto2 AF fix #359 (scripts/check-af-fix.py absent)"
        return 0
    fi
    local cfg="$LIBGPHOTO2_SRC/camlibs/ptp2/config.c"
    if [ ! -f "$cfg" ]; then
        bad "libgphoto2 AF fix #359 (no camlibs/ptp2/config.c under $LIBGPHOTO2_SRC)"
        return 0
    fi
    local out
    if out="$(python3 "$checker" "$cfg" 2>&1)"; then
        ok "libgphoto2 AF fix #359 (autofocusdrive exposed on old-focus bodies)"
    else
        bad "libgphoto2 AF fix #359 MISSING from the pinned tree -- AF is broken again on K-1 II/K-1: $(printf '%s' "$out" | head -1)"
        printf '%s\n' "$out" | sed 's/^/    /' >&2
    fi
}
check_libgphoto2_af_fix

# --- issues #369/#389: section-qualified config names must resolve -------------
# _get_config()/_set_config() compared the requested name against a bare submenu
# name, so "/main/imgsettings/iso" -- the form pgphoto's own tooling reports --
# matched nothing and returned GP_ERROR_BAD_PARAMETERS without sending a single
# PTP request. The caller then re-reads the whole tree: 63 transactions and
# ~8.27 s for a property that costs 13 transactions and ~2.19 s by leaf name,
# ~100 times per boot on the astro build. Measured on a K-1 II (25fb:0183).
#
# v121 is pinned to 089ae66c7, which does NOT contain the fix (9877ed72b), so
# building from the canonical tree today ships the slow path again. The AF check
# above passes on exactly that tree, which is how this went unnoticed: a green
# gate proved nothing about config-read cost.
#
# The checker compiles the four helpers against a truth table rather than grepping
# for their names, so an unused helper or a prose mention cannot satisfy it.
check_libgphoto2_config_name_fix() {
    local checker="$ROOT/scripts/check-config-name-fix.py"
    if [ -z "$LIBGPHOTO2_SRC" ] || [ ! -d "$LIBGPHOTO2_SRC" ]; then
        skp "libgphoto2 config-name fix #369/#389 (no --libgphoto2-src supplied)"
        return 0
    fi
    if [ ! -f "$checker" ]; then
        bad "libgphoto2 config-name fix #369/#389 (scripts/check-config-name-fix.py absent)"
        return 0
    fi
    local cfg="$LIBGPHOTO2_SRC/camlibs/ptp2/config.c"
    if [ ! -f "$cfg" ]; then
        bad "libgphoto2 config-name fix #369/#389 (no camlibs/ptp2/config.c under $LIBGPHOTO2_SRC)"
        return 0
    fi
    local out
    if out="$(python3 "$checker" "$cfg" 2>&1)"; then
        ok "libgphoto2 config-name fix #369/#389 ($(printf '%s' "$out" | head -1))"
    else
        bad "libgphoto2 config-name fix #369/#389 MISSING from the pinned tree -- every section-qualified read costs ~8.27 s / 63 transactions instead of ~2.19 s / 13: $(printf '%s' "$out" | head -1)"
        printf '%s\n' "$out" | sed 's/^/    /' >&2
    fi
}
check_libgphoto2_config_name_fix

# --- issue #405: a StoreFull refusal must be attributable ----------------------
#
# PTP_RC_StoreFull (0x200c) becomes GP -8, which pgphoto discards, so an AF drive or a
# capture the body refused for want of card space arrives as -8/-115 with nothing in Clog
# to say why. Measured on the rig 2026-12-04: opcode 262 carried ret:-8 while opcode 286
# reported state:1, and nothing on the head could distinguish "the card is full" from any
# other -8. The fix queries GetStorageIDs/GetStorageInfo at both rejection sites so Clog
# states the free space outright.
#
# This check exists because the two above do NOT cover it. Both pass on
# /home/ian/lgp-v117-src (276ef7437), which does not contain dc2848f84, and
# docs/CURRENT-STATE.md names that tree as "the only correct --libgphoto2-source" -- so
# following the documentation today silently ships a driver in which a full card is
# invisible. Same hole #369/#389 recorded for the AF check: "a green gate proved nothing"
# about the thing that actually mattered. The checker verifies both call sites, not merely
# the helper's existence, so a defined-but-never-called helper cannot pass.
check_libgphoto2_storefull_reporting() {
    local checker="$ROOT/scripts/check-storefull-reporting-fix.py"
    if [ -z "$LIBGPHOTO2_SRC" ] || [ ! -d "$LIBGPHOTO2_SRC" ]; then
        skp "libgphoto2 StoreFull reporting #405 (no --libgphoto2-src supplied)"
        return 0
    fi
    if [ ! -f "$checker" ]; then
        bad "libgphoto2 StoreFull reporting #405 (scripts/check-storefull-reporting-fix.py absent)"
        return 0
    fi
    local cfg="$LIBGPHOTO2_SRC/camlibs/ptp2/config.c"
    if [ ! -f "$cfg" ]; then
        bad "libgphoto2 StoreFull reporting #405 (no camlibs/ptp2/config.c under $LIBGPHOTO2_SRC)"
        return 0
    fi
    local out
    if out="$(python3 "$checker" "$cfg" 2>&1)"; then
        ok "libgphoto2 StoreFull reporting #405 ($(printf '%s' "$out" | head -1))"
    else
        bad "libgphoto2 StoreFull reporting #405 MISSING from the pinned tree -- a full body card reads as an opaque GP -8: $(printf '%s' "$out" | head -1)"
        printf '%s\n' "$out" | sed 's/^/    /' >&2
    fi
}
check_libgphoto2_storefull_reporting

# --- compile-and-run the driver's own unit tests
#
# Every other libgphoto2 check in this gate reads source TEXT; none of them
# compiles anything (grep -c 'meson setup|meson compile|ninja' on this file
# returned 0 on 2026-12-06). That is not theoretical: on that date this gate
# reported GREEN -- 26 passed, 0 failed, including the #405, #369/#389 and #359
# checks -- against a tree that ninja refused to build an hour earlier.
# pentax-utils.h was not self-contained after dc2848f84 (#405), and four
# standalone test targets could not link the ptp_getstorageids/
# ptp_getstorageinfo calls that same commit added. A green gate proved "the
# strings are still present", not "the driver builds".
#
# This check does what the others do not: configure, compile, and run. Flags
# match scripts/build-host-driver-prefix.sh so the tree is exercised the way a
# release prefix build would be, plus -Dpentax_research_capture=true because the
# capture path is #ifndef'd out without it -- a driver built without that flag
# returns -6 on every capture and has previously been misread as a camera defect.
#
# On by default whenever --libgphoto2-src is supplied: a check that only runs
# when someone remembers to ask for it is the exact failure mode #369/#389
# recorded for the AF check.
check_libgphoto2_build() {
    if [ -z "$LIBGPHOTO2_SRC" ] || [ ! -d "$LIBGPHOTO2_SRC" ]; then
        skp "libgphoto2 compile + unit tests (no --libgphoto2-src supplied)"
        return 0
    fi
    if [ "$REQUIRE_LGP_BUILD" != "1" ]; then
        skp "libgphoto2 compile + unit tests (--skip-libgphoto2-build)"
        return 0
    fi
    local missing=""
    for t in meson ninja; do
        command -v "$t" >/dev/null 2>&1 || missing="$missing $t"
    done
    if [ -n "$missing" ]; then
        skp "libgphoto2 compile + unit tests (not installed:$missing)"
        return 0
    fi

    # Out of tree so the source checkout is never dirtied: the release path
    # refuses to build from a dirty tree, and build artefacts left behind here
    # would break it.
    local bdir="${TMPDIR:-/tmp}/polaris-gate-lgp-build"
    local log="$bdir.gate.log"
    rm -rf "$bdir" "$log"

    if ! meson setup "$bdir" "$LIBGPHOTO2_SRC" --libdir=lib \
            --wrap-mode=nodownload -Dcamlibs=ptp2,directory \
            -Diolibs=libusb1,disk -Ddocs=false \
            -Dpentax_research_capture=true >"$log" 2>&1; then
        bad "libgphoto2 compile + unit tests (meson setup failed)"
        tail -15 "$log" | sed 's/^/    /' >&2
        rm -rf "$bdir" "$log"
        return 0
    fi
    if ! meson compile -C "$bdir" >>"$log" 2>&1; then
        bad "libgphoto2 compile + unit tests (compile failed -- the source-text checks above can all pass on a tree that does not build)"
        grep -E "error:|FAILED:|undefined reference" "$log" | head -8 | sed 's/^/    /' >&2
        rm -rf "$bdir" "$log"
        return 0
    fi

    # The shipped capture path must be compiled in, not #ifndef'd out. Same
    # assertion build-host-driver-prefix.sh makes, restated so this gate cannot
    # go green on a driver that returns -6 on every capture.
    local ptp2="$bdir/camlibs/ptp2/ptp2.so"
    if [ ! -f "$ptp2" ]; then
        bad "libgphoto2 compile + unit tests (compile succeeded but no ptp2.so was produced)"
        rm -rf "$bdir" "$log"
        return 0
    fi
    if [ "$(grep -ac 'boundary=camlib-enter' "$ptp2")" != "1" ]; then
        bad "libgphoto2 compile + unit tests (ptp2.so has no Pentax capture path; pentax_research_capture did not take)"
        rm -rf "$bdir" "$log"
        return 0
    fi

    # --no-suite no-ci matches scripts/build-release-candidate.sh: test-gp-port
    # needs a serial DTR/CTS fixture this host does not have.
    local tout=()
    command -v timeout >/dev/null 2>&1 && tout=(timeout 900)
    if "${tout[@]}" meson test -C "$bdir" --no-suite no-ci >>"$log" 2>&1; then
        ok "libgphoto2 compile + unit tests ($(grep -E '^Ok:' "$log" | tail -1 | tr -d ' ') $(grep -E '^Fail:' "$log" | tail -1 | tr -d ' '), capture path present)"
    else
        bad "libgphoto2 compile + unit tests (meson test failed)"
        grep -E "(FAIL|TIMEOUT|CRASH)" "$log" | head -8 | sed 's/^/    /' >&2
        rm -rf "$bdir" "$log"
        return 0
    fi
    rm -rf "$bdir" "$log"
}
check_libgphoto2_build

# --- the device-install verifier must exist and stay read-only
# The gate's own closing message tells the reader to run this script, so a gate
# that goes green while it is missing or has acquired a write path would be
# pointing at nothing. o-v17a-autonomous-install.sh was hard-blocked for exactly
# the failure this guards against (#398/#58: "installs nothing while looking
# fine"), so the replacement must be provably incapable of writing.
check_device_verifier_readonly() {
    local v="$ROOT/scripts/verify-device-install.py"
    if [ ! -f "$v" ]; then
        bad "device-install verifier (scripts/verify-device-install.py absent -- the gate's closing message points at it)"
        return 0
    fi
    # AST-based, not a prose grep: the file's own docstring contains the words
    # "reboot", "rm" and "install", so grepping for write verbs false-fails, and
    # grepping for read verbs false-passes on a file that simply stopped checking.
    local out
    if out="$(python3 "$v" --self-test 2>&1)"; then
        ok "device-install verifier present and read-only ($out)"
    else
        bad "device-install verifier is NOT provably read-only -- the gate's closing message points at it as the mandatory device check"
        printf '%s\n' "$out" | sed 's/^/    /' >&2
        return 0
    fi
    # The manifest it consumes must still carry the fields it compares.
    if ! grep -qE 'fwver_content|stage2_mandatory' "$v"; then
        bad "device-install verifier no longer compares fwver_content/stage2_mandatory"
        return 0
    fi
}
check_device_verifier_readonly

# --- issue #251: exact-binary cancellation-return diagnostic
# The dispatcher retargets capture_image_with_Bulb's GP_ERROR_CANCEL branch onto
# its normal stop path. Two stock instructions then overwrite the helper's return
# slot after wait_and_handle_event has recorded -52 there: the stop-callback
# result at +0x438 and the getImageToBuffer result at +0x6dc. Until both were
# fixed, a cancelled Bulb capture returned 0 - indistinguishable from success -
# which is exactly what made the v87 red-cancel report so dangerous: the app was
# told the shot completed.
#
# This is the only offline check that executes that return path at all, so a
# green gate without it has never looked at cancellation. It runs against the
# immutable v90 binary by SHA-256 and reconstructs the patch in memory; nothing
# on disk is modified. Its input lives under out/ and is not committed, so a
# missing prerequisite is a SKIP unless a real candidate is being gated (--build)
# or --require-bulb-cancel-return was given, in which case it is a FAIL.
check_bulb_cancel_return() {
    local want="8973d9486e0207446cc111234ed39e878676ce1f3edca2967a97db86c8d9eaac"
    local why="" input=""

    # Issue #338: this used to be a single hardcoded path under out/, which is
    # gitignored and routinely pruned. Under --build a missing input is a FAIL,
    # so "I cleaned my scratch directory" turned into a red candidate with the
    # message "immutable v90 diagnostic input is absent" -- which reads like a
    # corrupted artifact and invites someone to substitute a similar-looking
    # binary. Three copies exist on disk and only some of them are the right
    # bytes: builds/v9k-74-77 holds pgphoto.stage2ondisk at 00d8e9e8..., not
    # 8973d948..., so a naive "use whichever file is present" would have run the
    # wrong binary and reported a false green.
    #
    # So: search the durable locations, but accept a candidate only if it hashes
    # to $want. The hash stays the single authority; the search only removes the
    # dependency on one prunable directory. PRIVATE_RESEARCH is optional and the
    # gate runs under `set -u`, so default it rather than referencing it bare.
    local prroot="${PRIVATE_RESEARCH:-$HOME/Documents/VSCodeProjects/PrivateResearch}"
    for cand in \
        "$ROOT/out/o-v18m-k1ii-pgphoto-readiness-20261029/stage2-ondisk/ondisk/pgphoto.stage2ondisk" \
        "$prroot/firmware-packets/6.0.0.54.90--o-v18m-k1ii-pgphoto-readiness-20261029/extracted_appfs/stage2-ondisk/ondisk/pgphoto.stage2ondisk"
    do
        [ -f "$cand" ] || continue
        if [ "$(sha256sum "$cand" | awk '{print $1}')" = "$want" ]; then
            input="$cand"
            break
        fi
    done

    if [ -z "$input" ]; then
        # Distinguish "no copy anywhere" from "a copy exists but is not the
        # pinned bytes". They need opposite responses: the first is a missing
        # local prerequisite (skip, or fail under --build), the second means the
        # immutable artifact is corrupt or has been substituted, which must stay
        # loud in every mode -- that refusal is the whole point of pinning it.
        if ls "$ROOT"/out/*/stage2-ondisk/ondisk/pgphoto.stage2ondisk \
              "$HOME"/Documents/VSCodeProjects/PrivateResearch/firmware-packets/*o-v18m-k1ii-pgphoto-readiness*/extracted_appfs/stage2-ondisk/ondisk/pgphoto.stage2ondisk \
              >/dev/null 2>&1; then
            bad "Bulb cancellation-return diagnostic: a v90 pgphoto is present but does not hash to $want -- refusing to run it, and do NOT substitute a similar-looking binary"
            return 0
        fi
        why="immutable v90 diagnostic input is absent. Restore it from PrivateResearch firmware-packets/6.0.0.54.90--o-v18m-k1ii-pgphoto-readiness-20261029 (expected sha256 $want); out/ is gitignored so it is not committed."
    elif ! python3 -c "import unicorn, elftools" 2>/dev/null; then
        why="unicorn or pyelftools not importable"
    else
        local objdump_bin
        if ! objdump_bin="$(resolve_objdump)"; then
            why="no functional arm-linux-gnueabi-objdump on PATH or /run/host/usr/bin"
        elif OBJDUMP="$objdump_bin" python3 tools/audit_polaris_bulb_cancel.py "$input" \
                >/tmp/prerelease-bulb-cancel-return.log 2>&1; then
            ok "Bulb cancellation-return diagnostic (cancellation survives cleanup and publication; a failed stop still outranks it)"
        else
            bad "Bulb cancellation-return diagnostic (log: /tmp/prerelease-bulb-cancel-return.log)"
        fi
        return 0
    fi
    if [ "$REQUIRE_BULB_CANCEL_RETURN" = "1" ]; then
        bad "REQUIRED Bulb cancellation-return diagnostic not run: ${why:-no prerequisite reason recorded}"
    else
        skp "Bulb cancellation-return diagnostic (${why:-no prerequisite reason recorded})"
    fi
}
check_bulb_cancel_return

# ----------------------------------------------------------------------------
# issue #340: execute the candidate's own Stage-2 binary under the harness ARM
# emulator. This is the only check that runs the shipped pgphoto at all, so a
# green gate without it has never loaded the bytes we intend to install -- an ABI
# or camlib mismatch is invisible to every hash comparison in this script.
#
# It asserts only what an emulator can honestly prove: the executed bytes match
# install-manifest.json, every dynamic relocation resolves, and the entry point
# runs a bounded instruction budget without fault. It does NOT qualify the
# candidate for deployment; the script prints its exclusions on every run so a
# pass is not over-read as device qualification.
#
# Deliberately NOT implied by --build. The harness lives in a separate workspace
# and unicorn is not a declared dependency of this repo, so implying it would
# turn "I do not have the harness checked out" into a red build -- the same
# failure mode issue #338 documents for the v90 diagnostic input. Opt in with
# --require-arm-emulation once the harness is a declared prerequisite.
# ----------------------------------------------------------------------------
check_arm_emulation() {
    local build_dir="${BUILD:-$EXPECTED_BUILD_DIR}"
    if [ -z "$build_dir" ]; then
        if [ "$REQUIRE_ARM_EMULATION" = "1" ]; then
            bad "ARM emulation of Stage-2: --require-arm-emulation given but no --build/--expected-build-dir"
        else
            skp "ARM emulation of Stage-2 (no candidate build directory given)"
        fi
        return
    fi
    local out="/tmp/prerelease-arm-emulation.json"
    local log="/tmp/prerelease-arm-emulation.log"
    # --build is the packet directory (out/<candidate>/FwPkt), but the manifest
    # and the Stage-2 binary live at the candidate root. check-arm-emulation.py
    # looks for install-manifest.json inside --build and rglobs it for
    # pgphoto.stage2ondisk, so passing FwPkt made it exit 2 -- "manifest not
    # found" -- before its prerequisite checks ran. That converts a missing
    # harness into a hard failure: the script's own contract is that an absent
    # prerequisite exits 5 and the gate reports SKIP, never a pass. A check that
    # cannot find its inputs must not read as a defect in the candidate.
    local emu_dir="$build_dir"
    if [ ! -f "$emu_dir/install-manifest.json" ] \
       && [ -f "$(dirname "$emu_dir")/install-manifest.json" ]; then
        emu_dir="$(dirname "$emu_dir")"
    fi
    local args=(--build "$emu_dir" --output "$out")
    [ -n "$ARM_HARNESS_SRC" ] && args+=(--harness-src "$ARM_HARNESS_SRC")

    # The harness package __init__ imports its whole surface, including the
    # Flask-based Astro webui server. Importing polaris_harness.arm_emulator
    # therefore needs Flask + unicorn in whatever interpreter runs the check.
    # The system python3 has neither, so calling it directly made the ARM gate
    # die on "No module named 'flask'" -- a hard FAIL that reads like a defect
    # in the candidate when it is really an interpreter mismatch. Pick the first
    # interpreter that can actually import the loader: the harness's own venv
    # (which declares Flask/unicorn in pyproject.toml) if present, else any
    # python3 that satisfies the import. If none does, fall through to python3
    # and let the script's own PREREQ/exit-5 path report an honest SKIP.
    local emu_py="python3"
    _harness_root=""
    [ -n "$ARM_HARNESS_SRC" ] && _harness_root="$(dirname "$ARM_HARNESS_SRC")"
    for cand in "${_harness_root}/.venv/bin/python" "python3"; do
        [ "$cand" = "python3" ] && ! command -v python3 >/dev/null 2>&1 && continue
        [ -x "$cand" ] || [ "$cand" = "python3" ] || continue
        if POLARIS_HARNESS_SRC_PROBE="${ARM_HARNESS_SRC:-}" \
           "$cand" -c 'import os,sys; s=os.environ.get("POLARIS_HARNESS_SRC_PROBE");
sys.path.insert(0,s) if s else None; import flask, unicorn;
from polaris_harness.arm_emulator.dynamic_loader import DynamicLoader' >/dev/null 2>&1; then
            emu_py="$cand"
            break
        fi
    done

    "$emu_py" "$ROOT/scripts/release/check-arm-emulation.py" "${args[@]}" >"$log" 2>&1
    local rc=$?
    case "$rc" in
        0)
            ok "ARM emulation of Stage-2 (loads, relocates and executes the candidate binary; see $out)" ;;
        3|2)
            bad "ARM emulation of Stage-2 (log: $log)"
            sed -n 's/^FAIL: /      /p' "$log" | head -6 ;;
        5)
            if [ "$REQUIRE_ARM_EMULATION" = "1" ]; then
                bad "REQUIRED ARM emulation of Stage-2 not run: $(grep -m1 '^PREREQ:' "$log" || echo 'prerequisite unavailable')"
            else
                skp "ARM emulation of Stage-2 ($(grep -m1 '^PREREQ:' "$log" | sed 's/^PREREQ: //' || echo 'prerequisite unavailable'))"
            fi ;;
        *)
            bad "ARM emulation of Stage-2 (unexpected exit $rc; log: $log)" ;;
    esac
}
check_arm_emulation

# ----------------------------------------------------------------------------
# Summary. Green gate = zero runnable failures; skips are reported, never
# silently green.
# ----------------------------------------------------------------------------
echo "=== Pre-release gate summary: ${pass} passed, ${fail} failed, ${skip} skipped ==="
[ -n "$skipped" ] && echo "Skipped:${skipped}"
[ -n "$failed" ] && echo "Failed:${failed}"
if [ "$fail" -gt 0 ]; then
    echo "GATE: RED — do not stage/install the FwPkt until the failed checks pass."
    exit 1
fi
if [ -z "$BUILD" ] && [ "$CANARY" != "1" ] && [ "$TWO_SHOT" != "1" ]; then
    echo "GATE: GREEN — OFFLINE-QUALIFIED only (no package/device gates ran)."
    echo "This is NOT device-qualified or release-qualified. Two mandatory gates remain:"
    echo "  1. device install hash check (read-only, safe against a live session):"
    echo "       python3 scripts/verify-device-install.py --build-dir out/<candidate>"
    echo "     It compares /app/FwVer and every install-manifest.json digest on the"
    echo "     device. Do NOT use o-v17a-autonomous-install.sh for this: it is hard-"
    echo "     blocked (issue #398) and its install path installs nothing while looking"
    echo "     fine (#58). A published candidate is not evidence it was installed."
    echo "  2. the physical Benro Connect / Manual / Bulb regression."
else
    echo "GATE: GREEN (skips, if any, are prerequisite gaps — record them in the release evidence)."
fi
exit 0
