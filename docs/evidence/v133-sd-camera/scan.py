"""Read the recovered pre-format stream and new tar without extracting paths.
Run with python3 scan.py forensic-logs.gz live18.tar OUTPUT_DIRECTORY.
Line references use LF only. The private sources stay off git.
"""
import csv
import gzip
import hashlib
from pathlib import Path
import re
import sys
import tarfile

old, new, dest = map(Path, sys.argv[1:])
dest.mkdir(exist_ok=True)
sessions = {}


def add(prefix, name, buf):
    m = re.search(r'([CM])log_(\d+)\.log$', name)
    if not m:
        return
    tag = prefix + str(int(m[2]))
    slot = sessions.setdefault(tag, {})
    if m[1] in slot:
        raise ValueError('duplicate log')
    slot[m[1]] = re.sub(rb'\x1b\[[\d;]*m',b'',buf).replace(b'\0',b'').decode('utf8','replace').split('\n')


raw = gzip.open(old,'rb').read()
for chunk in raw.split(b'=====POLARIS_RECOVERY_FILE=====')[1:]:
    name,_,buf = chunk.partition(b'\n')
    add('pre-',name.decode(),buf[:-1])
with tarfile.open(new) as t:
    for f in t:
        if f.isfile():
            add('post-', f.name,t.extractfile(f).read())
if not sessions:
    raise SystemExit('no logs')
for p in (old,new):
    print(p.name, hashlib.sha256(p.read_bytes()).hexdigest())


def count(rows, term):
    return sum(term in s for s in rows)


with (dest/'sessions.csv').open('w') as a, (dest/'lists.csv').open('w') as l, (dest/'sets69.csv').open('w') as j:
    w,lists,sets = (csv.writer(f,lineterminator='\n') for f in (a,l,j))
    lists.writerow('session Mline code count selected in_range'.split())
    sets.writerow('Mline time code index ret'.split())
    w.writerow('session C_lines M_lines LV_starts frame_OK other_frame pipe client_close refused format0 cached socket_error jpeg_warning set_OK set_error capture4 files'.split())
    for tag,pair in sessions.items():
        c,m = pair['C'],pair['M']
        sent = [row for row in m if 'SP_SendMsgToApp success' in row]
        success = failure = 0
        for i,row in enumerate(m,1):
            if 'SP_SendMsgToApp success' not in row:
                continue
            result = re.search(r'code\[(258|259|260|261|276)\],val\[\w+:(-?\d+);ret:(-?\d+);',row)
            if result:
                if tag=='pre-69':
                    sets.writerow([i,row.lstrip()[1:13],*result.groups()])
                if result[3]=='0':
                    success+=1
                else:
                    failure+=1
            values = re.search(r'code\[(265|266|267|268|275)\],val\[RD:[^;]+;V:(-?\d+);R:([^;]*);',row)
            if values:
                code,sel,body=values.groups()
                n=len(body.rstrip(',').split(',')) if body else 0
                lists.writerow([tag,i,code,n,sel,int(0<=int(sel)<n)])
        ok=count(c,'stage get-frame returned 0x2001')
        w.writerow([tag,len(c)-int(not c[-1]),len(m)-int(not m[-1]),count(c,'stage start-PC-LV'),ok,
                    count(c,'stage get-frame returned')-ok,count(c,'handle_sign_pipe'),count(c,'on client close'),
                    count(c,'camera admission refused'),count(sent,'code[282],val[format:0;'),count(c,'getCameraConfig from local'),
                    count(m,'SOCKET_ERROR('),count(m,'camera format no include jpg'),success,failure,
                    count(sent,'code[264],val[state:4;'),count(sent,'code[773],val[')])
for tag,lines in [('pre-62',{'C':[4567,4568,4569,4570,4571,4572]}),('pre-71',{'C':[1272,1481,1482,1483,1484,1487,1488,1685,1686,1687,1698,1699,1705,1706,1711,1712,1717,1718,1723,1791,1792,1793,1794,1795,1796,1797,1800],
                              'M':[403,703,1066,1258,1332,1345,1368,1370,1371,1373,1391,1395,1396,1397,1398,1399,1400,1408,1415,1423,1626]}),
                  ('pre-69',{'C':[3058,3959,33339,33555,33570,34797,35244,35481,35482],
                             'M':[1369,1420,1425,1718,1743,1748,6636,6695,6700,7058,7130,7135,7379]}),
                  ('post-3',{'C':[906,1007],'M':[234,235,316]})]:
    with (dest/(tag+'.txt')).open('w') as f:
        for kind,nums in lines.items():
            for i in nums:
                msg=sessions[tag][kind][i-1].strip().split(' address[')[0]
                print(kind+str(i),msg[:180],file=f)
