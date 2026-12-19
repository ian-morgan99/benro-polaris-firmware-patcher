"""Exercise v134's ARM periodic and explicit paths with the existing bench fixture.

Use the original replay's positional path to the extracted Stage-2 directory.
Only the camera callback is told to fail for the missing f-number widget.
"""
from pathlib import Path
import runpy

fixture = Path(__file__).resolve().parents[1] / 'astro-v134-preview-20261218/replay.py'
context = runpy.run_path(str(fixture))
# The existing functions refer to their defining module's writable globals.
env = context['call'].__globals__
m, call, word, put = (env[k] for k in ('m', 'call', 'word', 'put'))
sequence = 0x1d32c + 8 + word(0x1d790)
keys = [word(sequence + 4*i) for i in range(5)]
print('Stock periodic keys before vendor override', keys)
assert keys == [0, 1, 3, 2, 8]
names = []


def observe(cpu, address, size, _):
    if address == 0x1e3f4:
        key = bytes(cpu.mem_read(cpu.reg_read(env['R1']), 64)).split(b'\0', 1)[0].decode()
        names.append(key)
        env['camera_ret'] = 0xffffffff if key == 'f-number' else 0


m.hook_add(env['uc'].UC_HOOK_CODE, observe)
out = env['out']
# Expire the last poll, as at cold startup or after a stream closes.
env['ticks'] += 10000
for key in keys:
    ret = call(0x1d48c, key, out, 0)
    print('Unpaced', key, names[-1], 'simulated return', hex(ret))
    assert ret == (0xffffffff if key == 8 else 0)
assert names[-1] == 'f-number'
names.clear()
for sweep in range(6):
    put(env['symbols']['last_preview_poll'], env['ticks'])
    for key in keys:
        ret = call(0x1d48c, key, out, 0)
        if ret != 2**32 - 2110:
            print('Live sweep', sweep, key, names[-1], 'simulated return', hex(ret))
    env['ticks'] += 2000
assert len(names) == 5 and names[-1] == 'f-number'
assert call(0x1e45c, 7, out, 0) == 0 and names[-1] == 'aperture'
print('Explicit key 7', names[-1], 'simulated return 0')
