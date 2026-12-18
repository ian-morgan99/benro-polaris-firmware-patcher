"""v133 versus v134 offline ARM integration checks. Pass the staged ondisk directory.
Mock the OS, the camera transaction and time. Execute the actual pgphoto
branch sites, trampolines, loader guards, stock status check and returns.
No network or hardware. Requires unicorn and pyelftools.
"""
from pathlib import Path
from hashlib import sha256
import struct
import sys
from elftools.elf.elffile import ELFFile
import unicorn as uc
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1,
    UC_ARM_REG_R2 as R2, UC_ARM_REG_SP as SP, UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC)

root = Path(sys.argv[1])
old = "--v133" in sys.argv
pg = root/'pgphoto.stage2ondisk'
so = root/'libpolaris_stage2.so'
base = 0x10000000
slots = 0x30000000
worker = 0x380200
tls = 0x390000
m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
for start, size in ((0x10000, 0x400000), (base, 0x40000), (slots, 4096),
                    (0x50000000, 0x20000), (0xffff0000, 4096)):
    m.mem_map(start, size)


def put(address, *values):
    m.mem_write(address, struct.pack('<'+'I'*len(values), *values))


def word(address):
    return int.from_bytes(m.mem_read(address, 4), 'little')


def load(path, offset, digest):
    assert sha256(path.read_bytes()).hexdigest() == digest
    print(path.name, digest)
    with path.open('rb') as f:
        elf = ELFFile(f)
        for segment in elf.iter_segments():
            if segment['p_type'] == 'PT_LOAD':
                m.mem_write(offset+segment['p_vaddr'], segment.data())
        if not offset:
            return
        names = {sym.name: offset+sym['st_value'] for sym in
                 elf.get_section_by_name('.symtab').iter_symbols() if sym.name}
        for section in ('.rel.dyn', '.rel.plt'):
            for rel in elf.get_section_by_name(section).iter_relocations():
                p = offset+rel['r_offset']
                sym = elf.get_section_by_name('.dynsym').get_symbol(rel['r_info_sym'])
                kind = rel['r_info_type']
                if kind == 23:
                    put(p, offset+word(p))
                elif kind == 17:
                    put(p, 1)
                elif kind in (21, 22):
                    if sym['st_shndx'] == 'SHN_UNDEF':
                        address = 0x50000000+4*len(imports)
                        imports[address] = sym.name
                        put(p, address)
                    else:
                        put(p, offset+sym['st_value'])
                else:
                    raise ValueError(kind)
        return names


imports = {}
load(pg, 0, 'fcce947ff5525629f23552fd7ff3feb3e377512dd957522fc95191689bcc1bfb' if old else 'e12f53bee7d1d9a286b9170b2a237ed429d13b61b28d287417b07519a3f264a5')
symbols = load(so, base, '578c2d3176095962bbeba5efdcaa6bccb1655ecd0d2b0f913a3b7e11ff476e61' if old else '3e128af00005a3ecad8801bdb8f8db4f809dc09bf0fd4327dbb756fa3a7297e5')
for i, name in enumerate(['native_wait_camera_idle', 'native_set_camera_status',
                          'native_set_camera_config', 'native_camera_command',
                          'native_camera_info', 'native_client_status'], 65):
    if not old or i <= 67:
        put(slots+4*i, symbols[name])
put(0x1052b8+word(0x105414)+word(0x105418), 0x380000)
put(0x380000, 0x380100, 1)
put(0x380100, worker)
put(0x3787f8, 1234)
ticks = 10000
elapsed = waits = checks = 0
renew = False


def hook(cpu, address, size, data):
    global elapsed, waits, checks, ticks, polls
    a, b, c = map(cpu.reg_read, (R0, R1, R2))
    name = imports.get(address)
    result = 0
    if address == 0x1e3c0:
        accepted.append(a)
        return
    if address == 0x14e7c:  # memset in the original dispatcher
        assert a == shared and c == 2260
        assert old or word(0x3792a8) == 1
        cpu.mem_write(a, bytes([b])*c)
        result = a
    elif address == 0xfc1b4:  # cb_arg_run is the camera boundary
        assert word(0x3792a8) == 1 and word(c+16) == 29
        assert cpu.mem_read(shared,2260) == bytes(2260)
        cpu.mem_write(shared, payload)
        put(word(cpu.reg_read(SP))+4, camera_ret)
    elif address == 0x1006e0:
        assert word(0x3792a8) == int(not old)  # held after stock inner release
        return
    elif address in (0xfdba8, 0x1ece94):  # no vendor-specific fallback, no device log
        pass
    elif address == 0x1553c:
        result = bytes([a]).lower()[0]
    elif address in (0x15698, 0x15218):
        token = bytes([b]) if address == 0x15698 else cpu.mem_read(b,32).split(b'\0')[0]
        i = cpu.mem_read(a,64).split(b'\0')[0].find(token)
        result = a+i if i >= 0 else 0
    elif name == 'usleep':
        assert a == 2000
        polls += 1
        ticks += 2
        if polls == release_after:
            put(owner, 0)
            put(0x3792a8, 0)
    elif name == 'gmtime_r':
        pass
    elif name == 'syscall':
        result = 321
    elif address == 0xf26d0:  # simulate a supported or missing format widget
        if miss_format and cpu.mem_read(b,12) == b'imageformat\x00':
            result = 0xffffffff
    elif address in (0x14d2c, 0x421c0):
        pass
    elif name == 'memcpy' or address == 0x15380:
        cpu.mem_write(a, bytes(cpu.mem_read(b,c)))
        result = a
    elif name == 'strcmp' or address == 0x154d0:
        result = int(cpu.mem_read(a,32).split(b'\x00')[0] != cpu.mem_read(b,32).split(b'\x00')[0])
    elif address == 0x14bf4:
        checks += 1
        put(a, *divmod(100800000+elapsed*1000, 1000000))
    elif address in (0x14b4c, 0x156c8, 0xffff0fa0):
        pass
    elif address == 0xffff0fc0:
        result = int(word(c) != a)
        if not result:
            put(c, b)
    elif name == 'nanosleep':
        assert (word(a),word(a+4)) == (1,10000000)
        waits += 1
        elapsed += 1010
        if renew:
            put(worker+8, *divmod(100800000+(elapsed-10)*1000, 1000000))
    elif name in ('getenv','fprintf'):
        pass
    elif name == '__tls_get_addr':
        result = tls+word(a+4)
    elif name == 'clock_gettime':
        put(b, ticks//1000, ticks%1000*1000000)
    elif name:
        raise ValueError(name)
    else:
        return
    cpu.reg_write(R0, result)
    cpu.reg_write(PC, cpu.reg_read(LR))


def call(site, *args):
    m.reg_write(SP, 0x400000)
    for reg, arg in zip((R0,R1,R2),args):
        m.reg_write(reg,arg)
    # A prior run may have translated the same site inside a longer function.
    m.ctl_flush_tb()
    m.emu_start(site, site+4, count=2500000)
    assert m.reg_read(PC) == site+4 and m.reg_read(SP) == 0x400000
    return m.reg_read(R0)


m.hook_add(uc.UC_HOOK_CODE, hook)
accepted = []
out = 0x3a0400
shared = 0x3a1000
put(0x100504 + word(0x1006f4) + word(0x1006fc), shared-120)
for miss_format in (True, False):
    assert call(0xfff74) == 0
    key9 = m.mem_read(shared-120+3020+9*64,64).split(b'\x00')[0]
    print('getWidgetsName fallback' if miss_format else 'getWidgetsName normal', key9.decode())
    assert key9 == (b'imagequality' if miss_format else b'imageformat')
camera_ret = 0

# Simulate another owner for a known interval and release it from usleep.
# The 3904 ms scenario models contention. A real held_ms is elapsed,
# not a measurement of how long a new arrival has left to wait.
put(0x2165c+word(0x21750)+word(0x21754), 0x3a3000)
put(0x3a3000, 0x3a4000)
put(0x3a4000+208,2)
if not old:
    put(symbols['paced_camera'],1234)
owner = symbols['native_gate'] + (0 if old else 4)
for release_after, value in [(1,b'RAW+JPEG'),(1952,b'RAW+JPEG'),(1952,b'JPEG'),(3000,b'RAW+JPEG')]:
    payload = (bytes(132)+value).ljust(2260,b'\0')
    put(owner, 876)
    put(0x3792a8, 1)
    m.mem_write(shared,b'*'*2260)
    polls = 0
    result = call(0x21610,1)
    intact = m.mem_read(shared,2260) == b'*'*2260
    print('v133' if old else 'v134','format call',value.decode(),'busy ms',release_after*2,
          'waited ms',polls*2,'result',result,'previous bytes intact',intact)
    limit = 500 if old else 2500
    assert polls == min(release_after,limit)
    if release_after > limit:
        assert result == 0 and intact == (not old)
    else:
        assert result == (3 if b'+' in value else 1)
    put(owner,0)
    put(0x3792a8,0)
if old:
    sys.exit(0)
ticks = 10000
payload = bytes(i % 251 for i in range(2260))
for target, site, age, renew, rejected, nwait in [
    (1,0x1076cc,254,False,0,1), (1,0x1076cc,254,True,1,1),
    (1,0x1076cc,1000,False,0,0), (1,0x1076cc,0,False,0,0),
    (0,0x1076cc,254,False,1,0), (1,0x10721c,254,False,1,0),
    (1,0x1072bc,254,False,1,0)]:
    put(symbols['paced_camera'], 1234 if target else 0)
    put(worker+8, 100, 800000)
    elapsed, waits, checks = age, 0, 0
    result = call(site, worker)
    assert (result, waits, checks) == (rejected, nwait, 1+nwait)
    print('PASS', hex(site), 'target',target, 'age',age,'renew',renew,'refused',result,'waits',waits)

for want in (None, 0, 1, 3, 2, 8):
    put(symbols['last_preview_poll'], ticks)
    accepted.clear()
    for key in (0,1,3,2,8):
        assert call(0x1d48c, key, out, 0) == (0 if key == want else 2**32-2110)
    assert accepted == ([] if want is None else [want])
    print('PASS periodic at ms', ticks, 'accepted', accepted)
    ticks += 2000
for site,key in ((0x1e45c,3), (0x21698,9)):
    accepted.clear()
    assert call(site, key, out, 0) == 0 and accepted == [key]
    print('PASS explicit',hex(site))
    assert word(0x3792a8) == 0 and word(out) != shared
    m.mem_write(shared, bytes(2260))
    assert m.mem_read(word(out),2260) == payload
    print('PASS key',key,'busy at clear, dispatch and output, released, 2260 bytes retained')
camera_ret = 2**32-110
assert call(0x21698, 9, out, 0) == camera_ret and word(0x3792a8) == 0
print('PASS 282 read error -110 propagated and camera released')
