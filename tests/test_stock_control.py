"""Stock hardware control safety checks, no device access."""
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/release/stock-control.py'
s = runpy.run_path(str(SCRIPT))


def test_stock_manifest_pinned():
    assert hashlib.sha256(SCRIPT.with_name('stock-4.0.0.32.json').read_bytes()).hexdigest() == s['PINS'][s['STOCK']]


def test_unknown_or_same_packet_refused(tmp_path):
    for name in ('other', s['STOCK']):
        proc = subprocess.run([sys.executable, SCRIPT, tmp_path/name, tmp_path/s['STOCK']],
                              capture_output=True, text=True)
        assert proc.returncode and 'wrong packet pair' in proc.stderr


def test_stock_manifest_substitution_refused(tmp_path):
    path = tmp_path / s['STOCK']
    path.mkdir()
    (path / 'install-manifest.json').write_text('{}')
    with pytest.raises(ValueError, match='manifest'):
        s['check'](path)


def test_changed_or_extra_file_refused(tmp_path):
    packet = tmp_path/'FwPkt.zip'
    with zipfile.ZipFile(packet, 'w') as z:
        z.writestr('FwPkt/firmwareInfo', b'original')
        z.extractall(tmp_path)
    s['verify_tree'](tmp_path, packet)
    (tmp_path/'FwPkt/firmwareInfo').write_bytes(b'changed')
    with pytest.raises(ValueError, match='differs'):
        s['verify_tree'](tmp_path, packet)
    (tmp_path/'FwPkt/extra').touch()
    with pytest.raises(ValueError, match='layout'):
        s['verify_tree'](tmp_path, packet)


def test_ambiguous_receipt_refused(tmp_path):
    f = tmp_path/'install-receipt.txt'
    f.write_text(f'build_id={tmp_path.name}\ninstall_status=installed-verified\nzip_sha256=abc\n')
    manifest = {'zip': {'sha256': 'abc'}}
    s['check_receipt'](tmp_path, manifest)
    f.write_text(f.read_text()+'zip_sha256=def\n')
    with pytest.raises(ValueError, match='conflicting'):
        s['check_receipt'](tmp_path, manifest)


@pytest.mark.parametrize("flag", ["--skip-trigger", "--skip-verify", "--allow-busy",
                                  "--allow-same-version", "--no-kit"])
def test_no_partial_comparison_install(tmp_path, flag):
    packet = tmp_path/'FwPkt'
    packet.mkdir()
    (packet/'firmwareInfo').touch()
    proc = subprocess.run(["bash", SCRIPT.with_name("release-fwpkt.sh"), tmp_path,
                           "--stock-control-peer", tmp_path, flag],
                          capture_output=True, text=True)
    assert proc.returncode == 2 and "requires full installation" in proc.stderr
