"""Workstation-only replay of the Polaris regular-file directory writeback.

Pure RAM fixtures. No mount or device I/O. The post-rename inode is the input.
Only the kernel's time conversion, locking and buffer I/O are stubbed.
"""

import hashlib
import struct
import sys
import zipfile
import zlib
from pathlib import Path

import unicorn as uc
from unicorn.arm_const import UC_ARM_REG_LR as LR
from unicorn.arm_const import UC_ARM_REG_PC as PC
from unicorn.arm_const import UC_ARM_REG_R0 as R0
from unicorn.arm_const import UC_ARM_REG_R1 as R1
from unicorn.arm_const import UC_ARM_REG_R2 as R2
from unicorn.arm_const import UC_ARM_REG_SP as SP

DIGEST = "d1b54246dc9c01202ba05192860f45c618200e2e6a4a647e07f52e5162770580"
BASE = 0xC0008000
READ, DIRTY, SYNC = 0xC02146D4, 0xC0210EBC, 0xC0212658
UNREF, LOCK, TIME = 0xC0211170, 0xC06D5220, 0xC02A9E4C
SOPS, FILE_FLUSH, WRITE_INODE = 0xC070A838, 0xC070A7F4, 0xC02A7D8C
SECTOR, SLOT = divmod(5359778, 16)


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def replay(kernel, mode, old, new, inject=False):
    arm = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
    arm.mem_map(BASE, (len(kernel) + 4095) & ~4095)
    arm.mem_write(BASE, kernel)
    arm.mem_protect(
        BASE, (len(kernel) + 4095) & ~4095, uc.UC_PROT_READ | uc.UC_PROT_EXEC
    )
    arm.mem_map(0x10000, 0x10000)
    sb, info, inode, wbc, bh, buf, filp, mapping, stop = range(0x11000, 0x1A000, 0x1000)
    entry = buf + 32 * SLOT

    def write(addr, v, fmt="I"):
        arm.mem_write(addr, struct.pack("<" + fmt, v))

    def read(addr, fmt="I"):
        return struct.unpack("<" + fmt, arm.mem_read(addr, struct.calcsize("<" + fmt)))[
            0
        ]

    check(
        read(SOPS + 12) == WRITE_INODE and read(FILE_FLUSH) == 0xC02A5DB4,
        "wrong callbacks",
    )
    write(sb + 0x24, SOPS)
    write(sb + 0x2B8, info)
    write(sb + 0x10, 512)
    write(info + 0xAC, 16)
    write(info + 0xB0, 4)
    write(info + 0x9C, 0x10, "B")  # VFAT timestamp path
    write(filp + 0xA4, mapping)
    write(mapping, inode)
    write(inode, 0o100755, "H")
    write(inode + 0x24, 11)
    write(inode + 0x1C, sb)
    write(inode - 0x30, SECTOR * 16 + SLOT, "Q")
    write(inode - 0x3C, new[0])
    write(inode + 0x30, new[1], "Q")
    write(wbc + 0x18, int(mode == "sync-writeback"))
    write(bh, 1)
    write(bh + 0x10, SECTOR)
    write(bh + 0x1C, buf)
    arm.mem_write(entry, b"CAMERA~1LOG ")
    write(entry + 26, old[0] & 65535, "H")
    write(entry + 20, old[0] >> 16, "H")
    write(entry + 28, old[1])
    events = []

    def callback(cpu, addr, size, opaque):
        result = 0
        if addr == READ:
            check(cpu.reg_read(R2) == SECTOR, "wrong directory sector")
            events.append("read")
            result = bh
        elif addr in (DIRTY, SYNC):
            check(cpu.reg_read(R0) == bh, "wrong buffer")
            events.append("dirty" if addr == DIRTY else "flush")
            if inject and addr == SYNC:
                result = 0xFFFFFFFB
        elif addr not in (LOCK, UNREF, TIME):
            raise RuntimeError(hex(addr))
        cpu.reg_write(R0, result)
        cpu.reg_write(PC, cpu.reg_read(LR))

    for addr in (LOCK, UNREF, TIME, READ, DIRTY, SYNC):
        arm.hook_add(uc.UC_HOOK_CODE, callback, begin=addr, end=addr)
    close = mode in ("close", "detached-close")
    if mode == "detached-close":
        # fat_detach at c02a6d80 clears the old file's directory position.
        write(inode - 0x30, 0, "Q")
    arm.reg_write(R0, filp if close else inode)
    arm.reg_write(R1, wbc)
    arm.reg_write(SP, 0x1F000)
    arm.reg_write(LR, stop)
    arm.emu_start(read(FILE_FLUSH) if close else WRITE_INODE, stop, count=2000)
    check(arm.reg_read(PC) == stop, "did not return")
    out = (read(entry + 26, "H") + 65536 * read(entry + 20, "H"), read(entry + 28))
    rc = arm.reg_read(R0)
    print(
        mode,
        old,
        "requested",
        new,
        "buffer",
        out,
        "rc",
        rc,
        events,
        "injected-EIO" if inject else "normal",
    )
    if mode == "detached-close":
        check(not events and out == old and rc == 0, "detached inode touched a slot")
        return
    update = close or not old[0]
    expected = ["read"]
    if update:
        expected += ["dirty"]
        if mode != "background":
            expected += ["flush"]
    check(
        events == expected and out == (new if update else old) and rc == 0,
        "unexpected behavior",
    )


def run(path):
    with zipfile.ZipFile(path) as z:
        image = z.read(next(n for n in z.namelist() if n.endswith("/camera/uImage")))
    check(hashlib.sha256(image).hexdigest() == DIGEST, "kernel mismatch")
    print(path, DIGEST)
    kernel = zlib.decompress(image[27364:], 31)
    # Isolate each input. The non-rotating append and high-word cases are
    # controls, not assertions about the size of a real file on this card.
    for old, new in [
        ((0, 0), (10259, 15026)),
        ((10259, 15026), (10259, 621951)),
        ((10259, 16384), (10641, 611177)),
        ((24595, 621951), (27627, 773190)),
        ((65536, 1024), (65537, 2048)),
    ]:
        for mode in ("background", "sync-writeback", "close"):
            replay(kernel, mode, old, new)
    replay(kernel, "detached-close", (10259, 15026), (10259, 621951))
    replay(kernel, "close", (10259, 16384), (10641, 611177), inject=True)


if __name__ == "__main__":
    for f in sys.argv[1:] or ["firmware/FwPkt.zip"]:
        run(Path(f))
