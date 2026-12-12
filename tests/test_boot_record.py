"""Boot hook must leave a structured, attributable boot record (issue #397).

Head reboots were unattributable: no pstore, no watchdog, dmesg resets, and
the one boot log had pre-NTP 1970 timestamps, a missing entry, and an mtime
older than its newest line. The hook now appends one line per boot to
$CARD_DIR/boot-record.log carrying monotonic uptime (trustworthy ordering
even before NTP), wall time, and the previous record -- so a reboot's
predecessor is identifiable without trusting file order or mtime.

Offline-safe: runs the real hook against a temp SD_ROOT/APP_ROOT.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOOK = REPO / "container" / "astro" / "ondisk" / "polaris-astro-hook.sh"


def _run_hook(tmp: Path) -> Path:
    sd = tmp / "sd"
    app = tmp / "app"
    card = sd / "polaris-astro"
    card.mkdir(parents=True, exist_ok=True)
    app.mkdir(parents=True, exist_ok=True)
    boot = card / "polaris-astro-boot.sh"
    boot.write_text("#!/bin/sh\nexit 0\n")
    boot.chmod(0o755)
    env = dict(os.environ, SD_ROOT=str(sd), APP_ROOT=str(app), ASTRO_CARD_WAIT="1")
    subprocess.run(["sh", str(HOOK)], env=env, capture_output=True, timeout=60, check=False)
    return card / "boot-record.log"


def test_boot_record_written_with_uptime_and_wall(tmp_path):
    rec = _run_hook(tmp_path)
    assert rec.exists(), "boot-record.log was not written"
    lines = rec.read_text().strip().splitlines()
    assert len(lines) == 1
    line = lines[0]
    assert "boot uptime_s=" in line
    assert "wall=" in line
    assert "prev=[none]" in line


def test_boot_record_chains_previous_boot(tmp_path):
    rec = _run_hook(tmp_path)
    first = rec.read_text().strip()
    # second boot: prev must quote the first record
    env_sd = tmp_path / "sd"
    env = dict(os.environ, SD_ROOT=str(env_sd), APP_ROOT=str(tmp_path / "app"),
               ASTRO_CARD_WAIT="1")
    subprocess.run(["sh", str(HOOK)], env=env, capture_output=True, timeout=60, check=False)
    lines = rec.read_text().strip().splitlines()
    assert len(lines) == 2
    assert first.split("prev=")[0].strip() in lines[1], (
        "second boot record does not chain the first — predecessor attribution broken"
    )
