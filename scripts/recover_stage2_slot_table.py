#!/usr/bin/env python3
"""Recover STAGE2_SLOTS[] verbatim from a compiled libpolaris_stage2.so.

The loader embeds `static const struct { const char *name; uintptr_t slot; }
STAGE2_SLOTS[]` in .rodata as consecutive 8-byte entries: a 4-byte absolute
name pointer (non-PIE) followed by the slot vaddr.  Slots are contiguous from
STAGE2_SLOT_BASE, so the array is found by locating a run of entries whose slot
field lies in [base, base+64*4) and whose name pointer resolves to a printable
symbol string.  This yields the exact table the running loader uses -- no guess.
"""
import struct, sys

path = sys.argv[1]
data = open(path, "rb").read()

# --- minimal ELF32 little-endian section reader ---
assert data[:4] == b"\x7fELF" and data[4] == 1 and data[5] == 1, "need ELF32 LE"
e_shoff   = struct.unpack_from("<I", data, 0x20)[0]
e_shentsize = struct.unpack_from("<H", data, 0x2e)[0]
e_shnum   = struct.unpack_from("<H", data, 0x30)[0]

secs = []
for i in range(e_shnum):
    off = e_shoff + i * e_shentsize
    name, ptype, flags, addr, offset, size = struct.unpack_from("<IIIIII", data, off)
    secs.append((addr, offset, size))

def va_to_off(va):
    for addr, offset, size in secs:
        if addr and addr <= va < addr + size:
            return offset + (va - addr)
    return None

def read_cstr(va):
    o = va_to_off(va)
    if o is None:
        return None
    end = data.index(b"\x00", o)
    s = data[o:end]
    if not s or any(c < 0x20 or c > 0x7e for c in s):
        return None
    return s.decode()

# --- scan every 4-byte-aligned position for the slot-array signature ---
SLOT_LO, SLOT_HI = 0x30000000, 0x30000000 + 256 * 4
best, best_len = None, 0
for off in range(0, len(data) - 8, 4):
    run, entries = off, []
    ok = True
    while run + 8 <= len(data):
        name_va, slot = struct.unpack_from("<II", data, run)
        if not (SLOT_LO <= slot < SLOT_HI):
            break
        nm = read_cstr(name_va)
        if nm is None:
            break
        entries.append((nm, slot))
        run += 8
    if len(entries) > best_len:
        best_len, best = len(entries), entries

if not best or best_len < 2:
    sys.exit("could not locate STAGE2_SLOTS array")

base = best[0][1]
print(f"/* RECOVERED verbatim from {path} -- {best_len} slots */", file=sys.stderr)
print("#include <stdint.h>")
print("#include <stddef.h>")
print(f"#define STAGE2_SLOT_BASE 0x{base:08x}u")
print("static const struct { const char *name; uintptr_t slot; } STAGE2_SLOTS[] = {")
for i, (nm, slot) in enumerate(best):
    print(f'        [{i}] = {{"{nm}", 0x{slot:08x}u}},')
print("};")
print("#define STAGE2_SLOTS_LEN (sizeof (STAGE2_SLOTS) / sizeof (STAGE2_SLOTS[0]))")
