#!/bin/sh
set -eu
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cc -O2 -std=gnu11 -Wall -Wextra -Werror -Wno-unused-variable -Wno-unused-function \
    -Itestdata test_stage2_mjpeg.c stage2_policy.c -o "$work/mjpeg" -rdynamic -pthread -ldl
"$work/mjpeg"
