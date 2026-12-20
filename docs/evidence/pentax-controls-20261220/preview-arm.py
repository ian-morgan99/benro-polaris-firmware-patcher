"""Replay Stage 2 preview cadence with a virtual clock and fake camera."""
from pathlib import Path

source = Path("docs/evidence/astro-v134-preview-20261218/replay.py")
fixture = source.read_text().split('m.hook_add(uc.UC_HOOK_CODE, hook)')[0]
fixture = fixture.replace('e12f53bee7d1d9a286b9170b2a237ed429d13b61b28d287417b07519a3f264a5',
                          '30dc1cf4f7d14e605ababaee8fd3190d7c0f26307bd2a89b7a6179151ea310bc')
fixture = fixture.replace('3e128af00005a3ecad8801bdb8f8db4f809dc09bf0fd4327dbb756fa3a7297e5',
                          '3b8e70d609a7b871a97371e0303e0ca091ccb2ccb5e427b7b3a506bf4d17dc09')
exec(compile(fixture, str(source), 'exec'))

ABILITIES = 0x50010000
PREVIEW = ABILITIES + 4
RETURN = PREVIEW + 4
put(symbols['g_real_gp_camera_get_abilities'], ABILITIES)
put(symbols['g_real_gp_camera_capture_preview'], PREVIEW)


def dispatch(cpu, address, size, data):
    global ticks, calls
    name = imports.get(address)
    a, b, c = [cpu.reg_read(reg) for reg in (R0, R1, R2)]
    result = 0
    if name == 'send':
        assert a == 17 and c == 4
        ticks += 250
        result = c
    elif address == ABILITIES:
        cpu.mem_write(b, model + bytes(1))
    elif address == PREVIEW:
        calls += 1
        ticks += cost
    elif name == 'memset':
        cpu.mem_write(a, bytes([b]) * c)
        result = a
    elif name == 'strlen':
        result = len(bytes(cpu.mem_read(a, 128)).split(bytes(1))[0])
    elif name == 'strncasecmp':
        result = int(cpu.mem_read(a, c).lower() != cpu.mem_read(b, c).lower())
    else:
        return hook(cpu, address, size, data)
    cpu.reg_write(R0, result)
    cpu.reg_write(PC, cpu.reg_read(LR))


def grab(at, allowed, duration=4):
    global ticks, cost
    ticks = at
    cost = duration
    before = calls
    for reg, value in [(SP, 0x400000), (LR, RETURN), (R0, 1234), (R1, 0), (R2, 0)]:
        m.reg_write(reg, value)
    m.emu_start(symbols['stage2_shim_gp_camera_capture_preview'], RETURN, count=100000)
    assert m.reg_read(PC) == RETURN and m.reg_read(SP) == 0x400000
    assert calls == before + int(allowed), (at, calls, allowed)
    assert m.reg_read(R0) == (0 if allowed else 2**32 - 110)


# The baseline fixture predates the stream veneer at 0x2a60c.
assert word(0x2a614) == slots + 4 * 71
put(slots + 4 * 71, symbols['stream_write'])
m.hook_add(uc.UC_HOOK_CODE, dispatch)
calls = 0
for model in (b'Pentax K-1 Mark II', b'Pentax K-3 Mark III'):
    at = 10000
    put(symbols['g_pentax_preview_last_fetch'], 0, 0)
    grab(at, True)
    for interval in (2000, 1000, 1000, 500, 500, 250):
        at += interval
        grab(at - 1, False)
        grab(at, True)
    assert word(symbols['preview_pressure']) == 0
    assert call(0x105b00, 17, 0x3b9000, 4) == 4
    assert word(symbols['preview_pressure']) == 1
    grab(at + 254, False)
    grab(at + 2000, True, 320)
    grab(at + 3999, False)
    print('PASS', model.decode(), 'ramp, pressure and slow call')
model = b'Canon:EOS R5m2'
grab(20000, True)
grab(20005, True)
print('PASS Canon bypass')


# Execute updateCameraAutoFocus's waitCameraIdle BL only. Never dispatch AF.
owner = symbols['native_gate'] + 4
release_after = 3500
for camera, site, expected in [(1234, 0x101b0c, 500), (1234, 0x100540, 2500),
                               (0, 0x101b0c, 2500), (4321, 0x101b0c, 2500)]:
    put(symbols['k1ii_preview_camera'], camera)
    put(owner, 876, site)
    put(0x3792a8, 1)
    polls = 0
    result = call(0x102fec, 500)
    assert result == 0xffffffff and polls == expected, (result, polls)
    print('PASS AF wait', camera, hex(site), polls * 2, 'ms')
