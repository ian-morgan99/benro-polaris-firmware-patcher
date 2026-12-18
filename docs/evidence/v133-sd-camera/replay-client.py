"""Offline ARM replay of check_client_status in the exact v133 pgphoto.
Pass extracted lib/stage2/pgphoto.stage2ondisk. A single client, synthetic
gettimeofday and uncontended locks. No I/O or timing inferred from the hook.
"""
from hashlib import sha256
from pathlib import Path
import struct
import sys

import unicorn as uc
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

image = Path(sys.argv[1]).read_bytes()
digest = sha256(image).hexdigest()
assert digest == 'fcce947ff5525629f23552fd7ff3feb3e377512dd957522fc95191689bcc1bfb'
print(digest, 'Unicorn', uc.__version__)


def word(address):
    return struct.unpack_from('<I', image, address - 0x10000)[0]


def literal(load, pc):
    start = word(load) + pc - 0x10000
    return image[start:image.index(b'\0', start)]


assert literal(0x107fe8, 0x1076a0) == b'GET /?action=stream'
assert literal(0x107ff0, 0x107714) == b'frame already sent'


def run(ms, same):
    arm = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
    arm.mem_map(0x10000, 0x400000)
    arm.mem_write(0x10000, image[:0x110000])
    arm.reg_write(UC_ARM_REG_SP, 0x400000)
    arm.reg_write(UC_ARM_REG_LR, 0x3f0000)
    arm.reg_write(UC_ARM_REG_R0, 0x380200 if same else 0x380300)
    slot = 0x1052b8 + word(0x105414) + word(0x105418)
    arm.mem_write(slot, struct.pack('<I', 0x380000))
    arm.mem_write(0x380000, struct.pack('<II', 0x380100, 1))
    arm.mem_write(0x380100, struct.pack('<I', 0x380200))
    arm.mem_write(0x380208, struct.pack('<II', 100, 800000))

    def service(cpu, address, size, arg):
        if address == 0x14bf4:
            now = divmod(100800000 + ms * 1000, 1000000)
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R0), struct.pack('<II', *now))
        elif address not in (0x14b4c, 0x156c8):
            return
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    arm.hook_add(uc.UC_HOOK_CODE, service)
    arm.emu_start(0x10529c, 0x3f0000, count=300)
    assert arm.reg_read(UC_ARM_REG_PC) == 0x3f0000
    return arm.reg_read(UC_ARM_REG_R0)


for delta in (-1, 0, 1, 254, 500, 999, 1000, 1001):
    for match in (True, False):
        result = run(delta, match)
        print('elapsed_ms', delta, 'same_record', match, 'reject', result)
        assert result == int(match and 0 < delta < 1000)
