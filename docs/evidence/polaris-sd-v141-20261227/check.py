"""Reproduce Polaris FAT observations offline. No device access or writes."""
from pathlib import Path
import gzip
import hashlib
import runpy
import struct
import zipfile
import zlib
import numpy as np

evidence = Path(__file__).resolve().parents[1]
root = evidence.parents[1]
work = root / 'out/v141-work'
mirror = runpy.run_path(str(evidence / 'polaris-sd-recurrence-20261217/replay.py'))
wb = runpy.run_path(str(evidence / 'polaris-sd-writeback-20261220/replay.py'))
for path in ('firmware/FwPkt.zip', 'out/astro-v139-exposure-cache-20261223/FwPkt.zip',
             'out/astro-v141-k1ii-timing-20261227/FwPkt.zip'):
    with zipfile.ZipFile(root / path) as z:
        img = z.read('FwPkt/camera/uImage')
    digest = hashlib.sha256(img).hexdigest()
    print(path, digest)
    if digest != mirror['KERNEL'] or digest != wb['DIGEST']:
        raise ValueError('unexpected kernel')
    kernel = zlib.decompress(img[27364:], 31)
    # Exercise the sector of the actual growing log. The existing fixture
    # targets the next consecutive cluster, not the live noncontiguous link.
    for wait in [0, 1]:
        mirror['run'](kernel, 18725, wait, 2)
    for mode in ['background', 'sync-writeback', 'close']:
        wb['replay'](kernel, mode, (18723, 14264), (18723, 31394))

boot = (work / 'boot').read_bytes()
bps, spc, reserved, copies = struct.unpack_from('<HBHB', boot, 11)
length, flags = struct.unpack_from('<IH', boot, 36)
print('geometry', bps, spc, reserved, copies, length, flags)
assert (bps, spc, reserved, copies, length, flags) == (512, 32, 6, 2, 121997, 0)
previous = None
for name in ['fresh', 'installed', 'rescan']:
    with gzip.open(work / (name + '-fats.gz')) as f:
        first, second = np.frombuffer(f.read(), dtype='<u4').reshape(2, length*bps//4) & 0xfffffff
    print(name, 'occupied', np.count_nonzero(first), np.count_nonzero(second),
          'different', np.count_nonzero(first != second))
    assert np.flatnonzero(second).tolist() == [0, 1, 2]
    if name == 'rescan':
        for i in np.flatnonzero(previous != first):
            print('cluster', i, 'primary before/after', previous[i], first[i], 'mirror after', second[i])
    previous = first

for name in ['Mlog_000015.log', 'Clog_000015.log']:
    rel = 'system/log/' + name
    data = (work/'final'/rel).read_bytes()
    assert data == (work/'logs1'/rel).read_bytes()
    record, = [line.split() for line in (work/'verified-final').read_text().splitlines() if rel in line]
    assert record[0] == hashlib.sha256(data).hexdigest() and int(record[1]) == len(data)
    end = data.index(bytes(20), len(data)-16384)
    assert data[end-1] == 10
    binary = end + len(data[end:]) - len(data[end:].lstrip(bytes(1)))
    print(name, 'declared', record[2], 'read', len(data), 'end text', end,
          'NUL padding', binary-end, 'binary starts', binary, 'mod 512', binary % 512,
          'bytes after text including unreadable', int(record[2])-end)
