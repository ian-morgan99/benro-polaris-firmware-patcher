"""Pass a private --wire-dir from liveview-reliability.py. No images in output."""
from pathlib import Path
import bisect, io, re, sys, hashlib
from PIL import Image
for p in sorted(Path(sys.argv[1]).glob('open-*.bin')):
 data=bytearray()
 stops=[]
 times=[]
 with p.open('rb') as f:
  while line:=f.readline():
   t,n=line.split()
   chunk=f.read(int(n))
   assert len(chunk)==int(n)
   data.extend(chunk)
   stops.append(len(data))
   times.append(float(t))
 print(p.name,len(data),'bytes',len(times),'reads')
 header,_,rest=data.partition(b'\r\n\r\n')
 print(bytes(header[:400]))
 pos=0
 last=0
 while (i:=data.find(b'\xff\xd8\xff',pos))>=0:
  j=data.find(b'\xff\xd9',i+3)
  if j<0:
   print('partial at cutoff',len(data)-i)
   break
  payload=data[i:j+2]
  h=data[pos:i]
  if pos==0:print(bytes(h[-220:]))
  length=re.search(rb'(?i)content-length:\s*(\d+)',h)
  t=times[bisect.bisect_right(stops,j+1)]
  try:
   with Image.open(io.BytesIO(payload)) as img:
    img.load()
    outcome=img.size
  except OSError as exc:outcome=str(exc)
  print('complete %.4f delta %.4f'%(t,t-last),'declared',int(length[1]) if length else None,'actual',len(payload),'decode',outcome,hashlib.sha256(payload).hexdigest()[:12])
  pos=j+2
  last=t
