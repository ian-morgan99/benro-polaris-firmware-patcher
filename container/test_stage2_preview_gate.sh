#!/bin/sh
# Issue #147 deterministic runner for the Pentax preview gate.
#
# Why this exists: the preview state machine in stage2_shim_gp_camera_capture_preview()
# had no host coverage at all, and its sibling test_stage2_init_nullcall.sh was
# tracked but wired into nothing -- a guard that never runs is worse than none,
# because it reads as covered. This runner is invoked by tests/run_prerelease_gate.sh
# so the gate cannot regress silently while #143/#147 restructure ownership.
#
# Deterministic by construction: windows are armed and then advanced by writing
# the absolute deadline, so nothing sleeps and nothing can flake on wall-clock
# or CI load.
set -eu

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT HUP INT TERM

cc -O0 -std=gnu11 -Wall -Wextra -Werror \
    -Wno-unused-function -Wno-unused-variable \
    -I"$(dirname "$0")" -I"$(dirname "$0")/testdata" \
    "$(dirname "$0")/test_stage2_preview_gate.c" \
    "$(dirname "$0")/stage2_policy.c" \
    -o "$work/test_stage2_preview_gate" -ldl

"$work/test_stage2_preview_gate"
