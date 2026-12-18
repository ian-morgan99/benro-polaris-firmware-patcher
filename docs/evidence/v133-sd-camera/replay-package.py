"""In an isolated container with /kit and /stock read-only, /app tmpfs."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import time

if not Path('/.dockerenv').exists() or not Path('/kit/polaris-logwatch').is_file():
    raise SystemExit('Run inside the local test container only')
assert " /app tmpfs " in Path("/proc/mounts").read_text()
old = sys.argv[1] == 'v132'
out = Path('/app/camera-roll.log')
src = Path('/app/Mlog.txt')
src.touch()
for name in ['camera-death-watch.sh','polaris-logwatch']:
    print(name, hashlib.sha256((Path('/kit')/name).read_bytes()).hexdigest())
wrapper = Path('/app/polaris-logwatch')
wrapper.write_text('#!/bin/sh\necho $$ > /app/pid\nexec qemu-arm-static -L /stock /kit/polaris-logwatch "$@"\n')
wrapper.chmod(0o755)
env = dict(os.environ, ASTRO='/app', CAMERA_WATCH_DIR='/app',
           CAMERA_ROLL_LINES='4000', OPENPOLARIS_USB_CAMERA_VENDORS='none')


def wait_for(pred):
    for _ in range(200):
        if pred():
            return
        time.sleep(.04)
    raise TimeoutError('expected event not observed')


with subprocess.Popen(['sh','/kit/camera-death-watch.sh'], env=env) as proc:
    try:
        wait_for(out.exists)
        pid = int(Path('/app/pid').read_text())
        time.sleep(.2)
        with src.open('a') as f:
            for i in range(8001):
                f.write('before %d\n' % i)
        wait_for(lambda: out.read_bytes().startswith(b'before 4001\n'))
        with src.open('a') as f:
            f.write('post-rotation-marker\n')
        def marked():
            return [p for p in Path('/proc/%d/fd' % pid).iterdir()
                    if p.is_symlink() and 'camera-roll.log' in os.readlink(str(p))
                    and p.read_bytes().endswith(b'post-rotation-marker\n')]
        wait_for(marked)
        handle = marked()[0]
        print('visible', out.samefile(handle), 'links',handle.stat().st_nlink,
              'visible lines', len(out.read_bytes().splitlines()))
        assert out.samefile(handle) != old
        assert (b'post-rotation-marker' in out.read_bytes()) != old
    finally:
        proc.terminate()
        proc.wait(timeout=8)

if not old:
    run = subprocess.run(['qemu-arm-static', '-L', '/stock','/kit/polaris-logwatch',
                          '--from-start','--once','--out','/dev/full'],timeout=5)
    print('full disk exit',run.returncode)
    assert run.returncode == 1
