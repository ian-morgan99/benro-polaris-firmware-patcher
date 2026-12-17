"""Exercise the packaged rotation script with a workstation build of its log writer."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import time

root = Path('container/astro').resolve()
script = root / 'ondisk/camera-death-watch.sh'
writer = root / 'polaris-logwatch.c'
for src in (script, writer):
    print(src.name, hashlib.sha256(src.read_bytes()).hexdigest())


def wait_for(predicate):
    for _ in range(100):
        if predicate():
            return
        time.sleep(0.05)
    raise TimeoutError('event not seen within 5 seconds')


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    src, roll, wrap = d / 'synthetic-input', d / 'camera-roll.log', d / 'polaris-logwatch'
    src.write_text(''.join(f'before {i}\n' for i in range(8001)))
    subprocess.run(['cc', '-O2', str(writer), '-o', str(d / 'logwatch')], check=True)
    wrap.write_text('#!/bin/sh\necho $$ > "$ASTRO/child.pid"\n'
                    'exec "$ASTRO/logwatch" --file "$ASTRO/synthetic-input" --from-start "$@"\n')
    wrap.chmod(0o700)
    # The watcher sees no camera and writes only to this temporary directory.
    env = dict(os.environ, ASTRO=tmp, CAMERA_WATCH_DIR=tmp, CAMERA_ROLL_LINES='4000',
               OPENPOLARIS_USB_CAMERA_VENDORS='none')
    with subprocess.Popen(['sh', str(script)], env=env) as proc:
        try:
            wait_for(lambda: roll.exists() and len(roll.read_bytes().splitlines()) == 4000)
            pid = int((d / 'child.pid').read_text())
            with src.open('a') as stream:
                stream.write('after rotation\n')
            def find_record():
                for f in Path(f'/proc/{pid}/fd').iterdir():
                    if f.is_symlink() and 'camera-roll.log' in os.readlink(f):
                        if f.read_bytes().endswith(b'after rotation\n'):
                            return f
                return None
            wait_for(find_record)
            handle = find_record()
            print('Visible output lines',len(roll.read_bytes().splitlines()))
            print('Post-rotation marker in visible log', b'after rotation' in roll.read_bytes())
            print('Post-rotation marker in writer handle', b'after rotation' in handle.read_bytes())
            print('Writer handle links',handle.stat().st_nlink)
            print('Same inode',roll.samefile(handle))
        finally:
            proc.terminate()
            proc.wait(timeout=6)
