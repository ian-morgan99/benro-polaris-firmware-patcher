#!/bin/sh
set -eu

compiler="${1:-arm-linux-gnueabi-gcc}"
# Prerequisite: an ARM cross-compiler. When absent, signal SKIP (exit 77) so the
# aggregate harness (tests/run_deterministic.sh, issue #117) classifies this as
# unavailable rather than a real failure.
command -v "$compiler" >/dev/null 2>&1 || {
    echo "SKIP: $compiler not found (ARM cross-toolchain prerequisite)" >&2
    exit 77
}
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT HUP INT TERM

cp "$(dirname "$0")/stage2_loader.c" "$work/stage2_ondisk_loader.c"
cp "$(dirname "$0")/stage2_policy.c" "$(dirname "$0")/stage2_policy.h" "$(dirname "$0")/stage2_mjpeg.h" "$work/"
cp "$(dirname "$0")/testdata/stage2_ondisk_table.h" "$work/"

"$compiler" -shared -fPIC -O2 -std=gnu11 -mfloat-abi=soft \
	-Wall -Wextra -Werror -Wl,-soname,libpolaris_stage2.so -I"$work" \
	"$work/stage2_ondisk_loader.c" "$work/stage2_policy.c" \
	-o "$work/libpolaris_stage2.so" -ldl
file "$work/libpolaris_stage2.so"

# Mirror patch.sh's provenance gate. Consume the complete strings output: under
# pipefail, grep -q can otherwise reject a present marker when strings gets
# SIGPIPE after grep's early exit.
strings "$work/libpolaris_stage2.so" |
	grep 'stage2_model_uses_r5_shims' >/dev/null

# Exercise the audited native path as well as the portable fallback above.
# No firmware image or device needed. The build checks the actual instructions.
python3 - "$(dirname "$0")" "$work" <<'PY'
import contextlib
import io
import struct
import sys
from pathlib import Path

src, out = map(Path, sys.argv[1:])
sys.path.insert(0, str(src))
sys.dont_write_bytecode = True
import stage2_patch as patch


class Fixture:
    d = bytearray(0x110000)

    def va_to_off(self, address):
        return address, None


elf = Fixture()
symbols = {}
for name, address, words in patch.PASSTHROUGH:
    symbols[name] = (address, 32)
    struct.pack_into("<III", elf.d, address, *words)
for address, instruction in [(0x1d48c, 0xeb0003c8), (0x1e3f4, 0xeb038839),
                             (0x1076cc, 0xebfff6f2), (0x100520, 0xe30028d4)]:
    struct.pack_into("<I", elf.d, address, instruction)
patch.verify_native_calls(elf, symbols)
for address in [0x1d48c, 0x1076cc, 0x100520, 0x1e3f4, 0x1e3b4, 0x10529c, 0x1004e0]:
    elf.d[address] ^= 1
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            patch.verify_native_calls(elf, symbols)
    except SystemExit as exc:
        assert exc.code == 2
    else:
        sys.exit("camera call-site drift accepted at %#x" % address)
    elf.d[address] ^= 1
with (out / "stage2_ondisk_table.h").open("w") as header:
    patch.emit_native_calls(header)
    header.write((src / "stage2_ondisk_table_diag.h").read_text())
PY
"$compiler" -shared -fPIC -O2 -std=gnu11 -mfloat-abi=soft -Wall -Wextra -Werror \
    -I"$work" "$work/stage2_ondisk_loader.c" "$work/stage2_policy.c" \
    -o "$work/native.so" -ldl
python3 - "$work/native.so" <<'PY'
from pathlib import Path
import struct
import sys

loader = Path(sys.argv[1]).read_bytes()
for prefix, resume in [((0xe92d4810, 0xe28db008, 0xe24dd09c), 0x1004ec),
                       ((0xe92d4800, 0xe28db004, 0xe24dd020), 0x1e3c0),
                       ((0xe92d4810, 0xe28db008, 0xe24dd01c), 0x1052a8)]:
    if loader.count(struct.pack("<5I", *prefix, 0xe51ff004, resume)) != 1:
        sys.exit("native continuation missing or duplicated for %#x" % resume)
print("PASS: three ARM continuations and seven ABI drift checks")
PY
