"""Stage-2 installer safety invariants (#95/#96/#97/#98/#99).

install_stage2.sh / restore_stock.sh must:
  #95  record backup hashes in a manifest; restore verifies before trusting
  #96  restore the stock restart_gphoto too (patch.sh preserves it in-bundle)
  #97  validate supervisor PID via /proc/<pid>/cmdline before TERM
  #98  fail closed on ambiguous stock camlib/iolib revision (no head -1 guess)
  #99  preflight before first mutation + rollback to previous-good on failure

Offline-safe: text assertions on the shipped scripts (the on-device scripts
are exercised against fixtures by container/test_*.sh in the deterministic
suite; this pins the safety structure so it cannot silently regress).
"""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INSTALL = REPO / "container/ondisk/install_stage2.sh"
RESTORE = REPO / "container/ondisk/restore_stock.sh"
PATCH = REPO / "container/patch.sh"


def _read(p: Path) -> str:
    assert p.exists(), f"missing {p}"
    return p.read_text(errors="replace")


def test_backup_manifest_recorded_and_verified():
    inst = _read(INSTALL)
    assert "prestage2-backup-manifest.txt" in inst
    assert "record_backup" in inst
    rest = _read(RESTORE)
    assert "verify_backup" in rest
    assert "hash mismatch" in rest, "restore must refuse a mismatched backup (#95)"


def test_restore_validates_supervisor_pid():
    rest = _read(RESTORE)
    assert "/proc/$SUPERVISOR_PID/cmdline" in rest
    assert "camera_usb_supervisor" in rest
    assert "not signalling" in rest, "restore must refuse to TERM an unverified PID (#97)"


def test_restore_restores_stock_restart_helper():
    rest = _read(RESTORE)
    assert "restart_gphoto.stock" in rest
    assert "cleared Stage-2 runtime state" in rest
    patch = _read(PATCH)
    assert "restart_gphoto.stock" in patch, (
        "patch.sh must preserve the stock restart helper into the bundle (#96)"
    )


def test_installer_fails_closed_on_ambiguous_stock_path():
    inst = _read(INSTALL)
    assert "ambiguous stock camlib/iolib revision" in inst
    assert "head -1" not in inst.split("STOCK_PTP2_CANDS")[1].split("STOCK_USB1=")[0], (
        "installer still guesses the stock path with head -1 (#98)"
    )


def test_installer_preflight_and_rollback():
    inst = _read(INSTALL)
    assert "preflight" in inst
    assert "nothing mutated" in inst
    assert "rollback_install" in inst
    assert "trap rollback_install EXIT" in inst
    assert "previous-good" in inst
