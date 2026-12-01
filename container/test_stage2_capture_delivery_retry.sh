#!/bin/sh
# Capture-delivery retry regression test runner.
#
# pgphoto's event thread parks inside gp_camera_wait_for_event(), which holds
# camera->pc->used for the whole blocking wait in the matched libgphoto2 core
# (CHECK_INIT, gphoto2-camera.c:196-198).  Every other thread then gets
# GP_ERROR_CAMERA_BUSY (-110) instantly from any CHECK_INIT-guarded call -- including
# gp_camera_folder_list_files(), the first call of pgphoto's getImageToBuffer().  The
# K-1 II logs show exactly that: exposure succeeds, "get file to buffer" is 0 ms (an
# instant refusal, not a transfer), captureImage returns -110, and pgphoto collapses it
# to -1005.  No file reaches the head.
#
# The loader retries only the read-only download calls, bounded, surfacing -110 unchanged
# when the budget is exhausted.  gp_camera_capture is never retried (double-exposure risk).
set -eu

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT HUP INT TERM

cc -O0 -std=gnu11 -Wall -Wextra -Werror \
    -Wno-unused-function -Wno-unused-variable \
    -I"$(dirname "$0")" -I"$(dirname "$0")/testdata" \
    "$(dirname "$0")/test_stage2_capture_delivery_retry.c" \
    "$(dirname "$0")/stage2_policy.c" \
    -o "$work/test_stage2_capture_delivery_retry" -ldl

"$work/test_stage2_capture_delivery_retry"
