"""Report boot-delimited v134 SD records. Never append the overlapping live buffers."""
from collections import Counter
import hashlib
from pathlib import Path
import re
from statistics import median
import sys

root = Path(sys.argv[1])
for name in ('C.txt', 'M.txt', 'dmesg.txt'):
    print(hashlib.sha256((root / name).read_bytes()).hexdigest(), name)
c, m, d = ((root / name).read_text(errors='replace').splitlines()
           for name in ('C.txt', 'M.txt', 'dmesg.txt'))
starts = [i for i, line in enumerate(c) if 'init: stubbed 71 slots' in line]
if not starts or starts[0] != 3 or c[1] != "Terminated":
    raise ValueError('Expected a termination and fresh v134 loader records')
start = starts[0]
print('Counting Clog from C' + str(start + 1), 'through C' + str(len(c)))
calls = '\n'.join(c[start:])
for key in ('f-number', 'aperture', 'imageformat'):
    entries = re.findall(r'read key=' + key + r' generation=\d+ wait_ms=(\d+) call_ms=(\d+) ret=(-?\d+)', calls)
    if not entries:
        print(key, 'no entries')
        continue
    times = [int(t) for _, t, _ in entries]
    print(key, 'returns', dict(Counter(r for _, _, r in entries)),
          'max wait_ms', max(int(w) for w, _, _ in entries),
          'call_ms min/median/max/sum', min(times), median(times), max(times), sum(times))
print('Camera frame results', dict(Counter(re.findall(r'get-frame returned (\w+)', calls))))
print('Mlog through M' + str(len(m)))
print('Capture requests', sum('rcv msg from App' in s and 'code:264;' in s for s in m))
print('File events', sum('SP_SendMsgToApp success' in s and 'code[773]' in s for s in m))
print('Format replies', dict(Counter(re.findall(r'SP_SendMsgToApp success;type\[2\],code\[282\],val\[format:(\d+)', '\n'.join(m)))))
for phrase in ('No more free tdata_psh_info', 'Out of tdata_disc_grp'):
    print(phrase, sum(phrase in line for line in d))
for label, lines, locations in (
    ('M', m, [45399, 45402, 45637, 45667, 45672]),
    ('C', c, [14691, 14725, 14726, 14742, 14745, 14748, 14752]),
):
    for n in locations:
        print(label + str(n), re.sub(r'K1II\d+\.JPG', '<camera-file>', lines[n-1]).split(';cTime:')[0])
