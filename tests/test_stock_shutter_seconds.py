"""Replay the stock SP_GetCameraShutter seconds branch through its microsecond store."""
from pathlib import Path
import ctypes
import struct

import pytest


def test_controller_shutter():
    uc = pytest.importorskip("unicorn")
    from unicorn import arm_const as arm
    ELFFile = pytest.importorskip("elftools.elf.elffile").ELFFile
    path = next(Path("out").glob("sd-investigation*/stock-check/stock/*/ubifs/bin/polestar_app"), None)
    if not path:
        pytest.skip("local stock controller ELF unavailable")
    cpu = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
    cpu.mem_map(0, 0x1000000)
    with path.open("rb") as f:
        for segment in ELFFile(f).iter_segments():
            if segment["p_type"] == "PT_LOAD":
                cpu.mem_write(segment["p_vaddr"], segment.data())
    cpu.reg_write(arm.UC_ARM_REG_C1_C0_2, 0xf00000)
    cpu.reg_write(arm.UC_ARM_REG_FPEXC, 0x40000000)
    fp = 0xe00000
    cpu.reg_write(arm.UC_ARM_REG_FP, fp)
    cpu.reg_write(arm.UC_ARM_REG_SP, fp-128)
    cpu.mem_write(fp-16, struct.pack("<I", fp+64))

    def string(ptr):
        return bytes(cpu.mem_read(ptr, 32)).split(b"\0")[0]

    def intercept(c, pc, size, data):
        r0 = c.reg_read(arm.UC_ARM_REG_R0)
        r1 = c.reg_read(arm.UC_ARM_REG_R1)
        if pc == 0x20e9c:
            pos = string(r0).find(bytes([r1]))
            result = r0 + pos if pos >= 0 else 0
        elif pc == 0x21718:
            fmt = string(r1)
            assert fmt in (b"%f", b"%d/%d")
            fields = (ctypes.c_int * 2)()
            result = ctypes.CDLL(None).sscanf(string(r0), fmt, ctypes.byref(fields), ctypes.byref(fields, 4))
            for i in range(result):
                c.mem_write(c.reg_read(arm.UC_ARM_REG_R2+i), struct.pack("<i", fields[i]))
        elif pc in (0x590ac, 0x58eec):
            c.emu_stop()  # r2 is now the value for the store, before GOT lookup
            return
        else:
            return
        c.reg_write(arm.UC_ARM_REG_R0, result)
        c.reg_write(arm.UC_ARM_REG_PC, c.reg_read(arm.UC_ARM_REG_LR))

    cpu.hook_add(uc.UC_HOOK_CODE, intercept)
    for label, expected in [("00-20", 0), ("1/800", 1250), ("1", 1000000),
                            ("20", 20000000), ("65", 65000000), ("600", 600000000)]:
        cpu.mem_write(fp+64, label.encode()+b"\0")
        cpu.emu_start(0x58ea0, 0x59104, count=150)
        assert cpu.reg_read(arm.UC_ARM_REG_PC) in (0x590ac, 0x58eec)
        assert cpu.reg_read(arm.UC_ARM_REG_R2) == expected
