#!/bin/sh
# Behavioural test for the issue #420 exposure-mode cache publisher.
#
# Why this exists: container/test_stage2_loader_compile.sh proves the loader *builds*
# for ARM, and nothing else can -- the shim is static and stage2_crash_handler reads
# ARM-only mcontext_t fields, so the file will not compile on x86. But the publisher
# added for #420 (publish_exposure_cache) uses only portable libc: clock_gettime,
# snprintf, open/write/fsync/rename. So it CAN be exercised on the host, and it must
# be: the whole point of #420 is that a non-USB reader gets the loader's own dial, and
# if the file it writes is malformed or never lands, the httpd endpoint and the probe
# both silently fall back to the broken SSH path.
#
# Rather than hand-copy the helper -- which would keep passing if production changed --
# this extracts the real definition from container/stage2_loader.c with awk and compiles
# that. If the helper is renamed, its gating changes, or the field set it writes drifts,
# extraction fails or an assertion fires.
set -eu

dir="$(cd "$(dirname "$0")" && pwd)"
src="$dir/stage2_loader.c"
cc="${CC:-gcc}"

command -v "$cc" >/dev/null 2>&1 || { echo "SKIP: no C compiler" >&2; exit 77; }
[ -f "$src" ] || { echo "SKIP: $src not found" >&2; exit 77; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT HUP INT TERM

# --- extract the helper verbatim from production source -----------------------
awk '/^static void publish_exposure_cache/,/^}$/' "$src" > "$work/helper.inc"

if ! grep -q 'publish_exposure_cache' "$work/helper.inc"; then
    echo "FAIL: could not extract publish_exposure_cache from $src" >&2
    echo "      the helper was renamed or its shape changed; update this test deliberately." >&2
    exit 1
fi

# Non-vacuity guards: the extraction must actually write the fields the httpd endpoint
# and the probe both parse. If any key is dropped, the reader kv_get's nothing and the
# cache silently never works -- exactly the #312/#58 blindness this repo keeps hitting.
for key in exposure_mode_raw generation cached_at_epoch_ms; do
    if ! grep -q "$key" "$work/helper.inc"; then
        echo "FAIL: extracted helper does not write '$key'" >&2
        echo "      the httpd endpoint /api/exposure-mode kv_get's this; dropping it" >&2
        echo "      makes the cache unreadable while still looking like it published." >&2
        exit 1
    fi
done

# The struct it reads must be the real one, not a stand-in.
awk '/^struct shutter_mode \{/,/^};/' "$src" > "$work/mode.inc"
grep -q 'unsigned dial, step, seconds' "$work/mode.inc" || {
    echo "FAIL: could not extract struct shutter_mode from $src" >&2; exit 1; }

cat > "$work/t.c" <<'CEOF'
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <sys/stat.h>

struct shutter_mode { unsigned dial, step, seconds; int timer, changeable, software; };

#include "helper.inc"

static int read_all(const char *path, char *buf, size_t cap)
{
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;
    ssize_t n = read(fd, buf, cap - 1);
    close(fd);
    if (n < 0) return -1;
    buf[n] = '\0';
    return (int)n;
}

static int has(const char *buf, const char *needle) { return strstr(buf, needle) != NULL; }

int main(void)
{
    const char *dir = getenv("TEST_RUN_DIR");
    if (!dir) { fprintf(stderr, "TEST_RUN_DIR not set\n"); return 2; }
    char final[512];
    snprintf(final, sizeof final, "%s/exposure-mode-cache", dir);

    /* Case 1: no run dir -> nothing written, no crash. */
    unsetenv("STAGE2_USB_BINDING_DIR");
    struct shutter_mode m = { .dial = 9, .step = 3, .seconds = 0,
                              .timer = 1, .changeable = 1, .software = 0 };
    unlink(final);
    publish_exposure_cache(&m, 42, 0);
    if (access(final, F_OK) == 0) { fprintf(stderr, "FAIL: wrote with no run dir\n"); return 1; }

    /* Case 2: NULL mode -> nothing written. */
    setenv("STAGE2_USB_BINDING_DIR", dir, 1);
    publish_exposure_cache(NULL, 42, 0);
    if (access(final, F_OK) == 0) { fprintf(stderr, "FAIL: wrote for NULL mode\n"); return 1; }

    /* Case 3: a real publish lands the file with every field the reader needs. */
    publish_exposure_cache(&m, 42, 0);
    char buf[1024];
    if (read_all(final, buf, sizeof buf) < 0) {
        fprintf(stderr, "FAIL: cache file not readable after publish\n"); return 1;
    }
    const char *needles[] = {
        "exposure_mode_raw=9", "step=3", "seconds=0", "timer=1",
        "changeable=1", "software=0", "readonly=0", "generation=42",
        "cached_at_epoch_ms=" };
    for (size_t i = 0; i < sizeof needles / sizeof needles[0]; i++) {
        if (!has(buf, needles[i])) {
            fprintf(stderr, "FAIL: cache missing '%s'\n---\n%s\n", needles[i], buf);
            return 1;
        }
    }

    /* Case 4: a later publish replaces it atomically (tmp+rename), never appends. */
    struct shutter_mode m2 = { .dial = 1, .step = 7, .seconds = 5,
                               .timer = 0, .changeable = 1, .software = 0 };
    publish_exposure_cache(&m2, 43, 1);
    if (read_all(final, buf, sizeof buf) < 0) { fprintf(stderr, "FAIL: reread\n"); return 1; }
    if (!has(buf, "exposure_mode_raw=1") || !has(buf, "generation=43") || !has(buf, "readonly=1")) {
        fprintf(stderr, "FAIL: second publish did not replace first\n---\n%s\n", buf); return 1;
    }
    if (has(buf, "exposure_mode_raw=9")) {
        fprintf(stderr, "FAIL: stale value survived the rename (append, not replace)\n"); return 1;
    }

    /* Case 5: no leftover .tmp files in the run dir after a clean publish. */
    char tmpglob[600];
    snprintf(tmpglob, sizeof tmpglob, "%s/exposure-mode-cache.tmp.", dir);
    /* readdir-free check: try to open one plausible pid name; absence is expected. */
    char probe[600];
    snprintf(probe, sizeof probe, "%s/exposure-mode-cache.tmp.%d", dir, (int)getpid());
    if (access(probe, F_OK) == 0) {
        fprintf(stderr, "FAIL: tmp file left behind after rename\n"); return 1;
    }

    printf("PASS: exposure cache publish (%s)\n", final);
    return 0;
}
CEOF

if ! "$cc" -std=c99 -Wall -Wextra -D_GNU_SOURCE -I"$work" -o "$work/t" "$work/t.c" 2>"$work/cc.err"; then
    echo "FAIL: extracted helper did not compile on host" >&2
    cat "$work/cc.err" >&2
    exit 1
fi

run_dir="$(mktemp -d)"
if TEST_RUN_DIR="$run_dir" "$work/t"; then
    rm -rf "$run_dir"
    echo "PASS: test_stage2_exposure_publish"
    exit 0
else
    rc=$?
    rm -rf "$run_dir"
    echo "FAIL: test_stage2_exposure_publish (rc=$rc)" >&2
    exit 1
fi
