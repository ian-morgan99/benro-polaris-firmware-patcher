"""Replay a FAT32 chain extension in RAM with the stock Polaris ARM code.

Only accepts the measured kernel digest. No device, mounted volume, or network.
The storage boundary is a pair of in-memory sector buffers. This does not test
the MMC driver or card and cannot diagnose damage to the physical medium.
"""
import hashlib
from pathlib import Path
import struct
import sys
import zipfile
import zlib

import unicorn as uc
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_SP)

KERNEL = 'd1b54246dc9c01202ba05192860f45c618200e2e6a4a647e07f52e5162770580'
BASE = 0xc0008000
# Offsets resolved from this kernel's own ARM kallsyms. The FAT32 operations
# table is selected by fat_ent_access_init, not supplied by the test.
INIT, READ, WRITE = 0xc02a50dc, 0xc02a515c, 0xc02a56c4
MUTEX_INIT, BREAD = 0xc01595dc, 0xc02146d4
DIRTY, FLUSH = 0xc0210f8c, 0xc0212660
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
FIRST, LENGTH = 6, 121997  # measured sectors relative to the FAT32 partition
EOF = 0x0fffffff


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(kernel, entry, wait, copies=2):
    # Create a Linux 4.9 ARM superblock, FAT info, inode and fat_entry.
    u = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
    u.mem_map(BASE, (len(kernel) + 4095) & ~4095)
    u.mem_write(BASE, kernel)
    u.mem_protect(BASE, (len(kernel) + 4095) & ~4095, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    u.mem_map(0x10000, 0x10000)
    sb, info, inode, ent, stop = 0x11000, 0x12000, 0x13000, 0x14000, 0x1f000
    events = []

    def put(addr, value):
        u.mem_write(addr, struct.pack('<I', value))

    def get(addr):
        return struct.unpack('<I', u.mem_read(addr, 4))[0]

    put(inode + 0x1c, sb)
    put(sb + 0x2b8, info)
    put(sb + 0xc, 9)
    put(sb + 0x10, 512)
    u.mem_write(info + 8, struct.pack('<BBHI', copies, 32, FIRST, LENGTH))
    put(info + 0x1c, 15615545)
    sector, offset = divmod(entry * 4, 512)
    blocks = {FIRST + sector + i * LENGTH: 0x15000 + i * 0x1000 for i in range(copies)}
    for block, bh in blocks.items():
        put(bh, 1)  # BH_Uptodate
        put(bh + 0x10, block)
        put(bh + 0x1c, bh + 512)
        put(bh + 512 + offset, EOF)

    def hooks(machine, address, size, _):
        if address == MUTEX_INIT:
            pass
        elif address == BREAD:
            block = machine.reg_read(UC_ARM_REG_R2)
            events.append(('read', block))
            machine.reg_write(UC_ARM_REG_R0, blocks[block])
        elif address in (DIRTY, FLUSH):
            bh = machine.reg_read(UC_ARM_REG_R0)
            events.append(('dirty' if address == DIRTY else 'flush', get(bh + 16)))
        else:
            return
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    for addr in (MUTEX_INIT, BREAD, DIRTY, FLUSH):
        u.hook_add(uc.UC_HOOK_CODE, hooks, begin=addr, end=addr)

    def call(address, *args):
        for reg, value in zip(REGS, args):
            u.reg_write(reg, value)
        u.reg_write(UC_ARM_REG_SP, 0x1e000)
        u.reg_write(UC_ARM_REG_LR, stop)
        u.emu_start(address, stop, count=2500)
        require(u.reg_read(UC_ARM_REG_PC) == stop, 'incomplete routine')
        return u.reg_read(UC_ARM_REG_R0)

    call(INIT, sb)
    require(get(info + 0xbc) == 0xc070a66c, 'not FAT32 operations')
    require(call(READ, inode, ent, entry) == EOF, 'initial chain end not read')
    require(call(WRITE, inode, ent, entry + 1, wait) == 0, 'write failed')
    after = [get(bh + 512 + offset) for bh in blocks.values()]
    require(call(READ, inode, ent, entry) == entry + 1, 'primary readback failed')
    print(f'copies={copies} wait={wait} entry={entry} events={events} after={list(map(hex,after))}')
    require(after == [entry + 1] + [EOF] * (copies - 1), 'unexpected mirror state')
    actions = ['read', 'dirty'] + (['flush'] if wait else [])
    require(events == [(a, FIRST + sector) for a in actions], 'unexpected buffer operations')


if __name__ == '__main__':
    packet = Path(sys.argv[1] if len(sys.argv) > 1 else 'firmware/FwPkt.zip')
    with zipfile.ZipFile(packet) as archive:
        name, = [n for n in archive.namelist() if n.endswith('/camera/uImage')]
        image = archive.read(name)
    require(hashlib.sha256(image).hexdigest() == KERNEL, 'unrecognised kernel')
    kernel = zlib.decompress(image[27364:], 31)
    print(f'uImage SHA-256 {KERNEL}    Unicorn {uc.__version__}')
    for wait in (0, 1):
        run(kernel, 127, wait, 1)
        for entry in (127, 128, 10245, 80682):
            run(kernel, entry, wait)
