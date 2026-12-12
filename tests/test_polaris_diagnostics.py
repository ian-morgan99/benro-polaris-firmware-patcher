"""polaris-diagnostics.sh: persistent boot/install record (#291) + boot wiring.

The diagnostics script must:
  * record bounded, secret-free events (stage/result/code/message);
  * resolve storage honestly (SD if writable, else /tmp fallback);
  * export a support bundle (txt + json) with no secrets by construction;
  * rotate to the last KEEP boots.

And polaris-astro-boot.sh must call it at the key stage transitions, guarded
so cards predating the script still boot. Offline-safe: runs the real script
against a temp DIAG_DIR; never touches a device.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DIAG = REPO / "container/astro/ondisk/polaris-diagnostics.sh"
BOOT = REPO / "container/astro/ondisk/polaris-astro-boot.sh"


def _run(diag_dir: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, DIAG_DIR=str(diag_dir))
    return subprocess.run(["sh", str(DIAG), *args], env=env,
                          capture_output=True, text=True, timeout=60)


def test_record_status_export_roundtrip(tmp_path):
    d = tmp_path / "diag"
    d.mkdir()
    assert _run(d, "record", "boot", "START", "", "boot began").returncode == 0
    assert _run(d, "record", "sync", "FAIL", "ASTRO_SYNC_FAILED", "sync broke").returncode == 0
    assert _run(d, "record", "httpd", "OK", "", "serving").returncode == 0

    log = (d / "diagnostics.log").read_text()
    assert "stage=sync result=FAIL code=ASTRO_SYNC_FAILED" in log
    assert "boot=" in log and "wall=" in log

    st = _run(d, "status")
    assert st.returncode == 0
    assert "sync: FAIL code=ASTRO_SYNC_FAILED" in st.stdout
    assert "httpd: OK" in st.stdout

    assert _run(d, "export").returncode == 0
    txt = (d / "astro-support.txt").read_text()
    js = json.loads((d / "astro-support.json").read_text())
    assert len(js["events"]) == 3
    # Secret-free by construction: no credential material in either export.
    for blob in (txt, json.dumps(js)):
        low = blob.lower()
        assert "psk=" not in low and "password" not in low


def test_record_is_bounded_and_single_line(tmp_path):
    d = tmp_path / "diag"
    d.mkdir()
    long_msg = "x" * 500 + "\nINJECTED LINE"
    assert _run(d, "record", "boot", "START", "", long_msg).returncode == 0
    lines = (d / "diagnostics.log").read_text().strip().splitlines()
    assert len(lines) == 1, "message newline must not create a second event line"
    assert len(lines[0]) < 220, "event line must stay bounded"


def test_boot_script_records_key_stages():
    s = BOOT.read_text(errors="replace")
    for stage in ("diag boot START", "diag card OK", "diag card FAIL",
                  "diag astro DISABLED", "diag sync START", "diag sync OK",
                  "diag sync FAIL", "diag httpd START"):
        assert stage in s, f"boot script missing diagnostics record: {stage}"
    # Guarded: older cards without the script must still boot.
    assert '[ -x "$DIAG" ]' in s
