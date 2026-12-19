"""Independent v133/v134 consumer profiles for the harness ARM startup test.

Run from the patcher root with the harness venv. Requires the two private
extracted roots and exact receipts. Does not change harness files or v115 data.
"""
from pathlib import Path
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys

HARNESS = '9be451bd52ceacf3c62cc55f747320213ec0d123'
PINS = {
    '133': '5f8f00625a94d6ff5a97685a27f3175516982830d19834a336ccc78fa2a4ce49',
    '134': 'f404c6c4d75c40887c016c412ea4f866a3fc29f3fd63c15c8ddfbee87c6fd78e',
}


def run(harness, builds, dest):
    source = harness / 'scripts/arm-system'
    evidence = harness / 'docs/evidence'
    subprocess.run(['git', '-C', harness, 'diff', '--exit-code', HARNESS,
                    '--', 'scripts/arm-system', 'docs/evidence/issue-28-arm-system.json',
                    'src/polaris_harness'], check=True)
    dest.mkdir(mode=0o700)
    for version, pin in PINS.items():
        root = builds / version
        abi = root / 'stage2.json'
        if hashlib.sha256(abi.read_bytes()).hexdigest() != pin:
            raise ValueError('Unexpected ABI receipt')
        profile = dest / version
        profile.mkdir()
        for item in ['run-pgphoto.sh', 'pgphoto-init', 'pgphoto-result.py',
                     'v115-legacy-ports.json']:
            shutil.copy2(source / item, profile / item)
        prepare = (source / 'pgphoto-prepare.py').read_text()
        for before, after in [
            ('EVIDENCE = HERE.parents[1] / "docs/evidence"',
             f'EVIDENCE = Path({str(evidence.resolve())!r})'),
            ('loader = json.loads((EVIDENCE / "issue-28-v115-loader.json").read_text())',
             f'loader = {{"abi_receipt_sha256": "{pin}"}}'),
        ]:
            if prepare.count(before) != 1:
                raise ValueError('Harness source changed')
            prepare = prepare.replace(before, after)
        (profile / 'pgphoto-prepare.py').write_text(prepare.replace('v115 ', f'v{version} '))
        # The generic v115 result parser asserts 68 slots. Require the exact
        # approved count in the pinned ELF and in the guest's loader output.
        count = {'133': 68, '134': 71}[version]
        pg = root / 'rootfs/439943166/ubifs/app/lib/stage2/pgphoto.stage2ondisk'
        pair = struct.pack('<II', 0xE59FC000, 0xE59CF000)
        slots = sorted(struct.unpack('<I', m[1])[0] for m in
                       re.finditer(re.escape(pair) + b'(.{4})', pg.read_bytes(), re.S))
        if slots != [0x30000000 + i * 4 for i in range(count)]:
            raise ValueError('Unexpected trampoline destinations')
        parser = profile / 'pgphoto-result.py'
        text = parser.read_text()
        if text.count('slots filled 68/68') != 1:
            raise ValueError('Harness loader assertion changed')
        parser.write_text(text.replace('slots filled 68/68',
                                       f'slots filled {count}/{count}'))
        result = profile / 'run'
        subprocess.run(['bash', profile / 'run-pgphoto.sh',
                        root / 'rootfs/439943166/ubifs', abi,
                        harness / 'build/arm-system-28/bundle', result], check=True)
        print(version, pin, json.loads((result / 'result.json').read_text()))


if __name__ == '__main__':
    run(*(Path(x) for x in sys.argv[1:]))
