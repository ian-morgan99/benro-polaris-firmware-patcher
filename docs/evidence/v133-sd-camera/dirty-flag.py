"""Offline replay of the FAT32 state flag, pinned to the Polaris ARM kernel."""
import hashlib
from pathlib import Path
import struct
import sys
import zipfile
import zlib

import unicorn as uc
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP)

BASE = 0xc0008000
SHA = 'd1b54246dc9c01202ba05192860f45c618200e2e6a4a647e07f52e5162770580'
CALLS = {0xc02146d4: 'read', 0xc0210ebc: 'mark', 0xc0212658: 'sync',
         0xc0211170: 'release', 0xc0350514: 'warning'}


def exercise(kernel, inherited):
    u = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
    length = (len(kernel) + 4095) & ~4095
    u.mem_map(BASE, length)
    u.mem_write(BASE, kernel)
    u.mem_protect(BASE, length, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    u.mem_map(0x10000, 0x10000)
    sb, info, bh, boot, stop = 0x11000, 0x12000, 0x13000, 0x14000, 0x1f000
    for addr, val in [(sb+0x2b8, info), (sb+16, 512), (info+0x8ec, inherited),
                      (bh+0x1c, boot)]:
        u.mem_write(addr, struct.pack('<I', val))
    u.mem_write(info+9, bytes([32]))
    u.mem_write(boot+65, bytes([inherited]))
    events = []

    def boundary(machine, address, size, unused):
        if address in CALLS:
            name = CALLS[address]
            events.append(name)
            machine.reg_write(UC_ARM_REG_R0, bh if name == 'read' else 0)
            machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    u.hook_add(uc.UC_HOOK_CODE, boundary)
    for dirty in [1, 0]:
        events.clear()
        for reg, val in [(UC_ARM_REG_R0, sb), (UC_ARM_REG_R1, dirty),
                         (UC_ARM_REG_R2, 0), (UC_ARM_REG_LR, stop),
                         (UC_ARM_REG_SP, 0x1e000)]:
            u.reg_write(reg, val)
        u.emu_start(0xc02a7458, stop, count=128)
        value = u.mem_read(boot+65, 1)[0]
        print('initial', inherited, 'request', dirty, 'byte65', value, 'events', events)
        expected = ['warning'] if dirty else []
        if not inherited:
            expected = ['read', 'mark', 'sync', 'release']
        if (u.reg_read(UC_ARM_REG_PC) != stop or events != expected
                or value != (dirty | inherited)):
            raise ValueError('unexpected state transition')


if __name__ == '__main__':
    with zipfile.ZipFile(Path(sys.argv[1])) as archive:
        image = archive.read('FwPkt/camera/uImage')
    if hashlib.sha256(image).hexdigest() != SHA:
        raise SystemExit('unknown kernel')
    print(SHA, 'Unicorn', uc.__version__)
    for initial in (0, 1):
        exercise(zlib.decompress(image[27364:], 31), initial)
