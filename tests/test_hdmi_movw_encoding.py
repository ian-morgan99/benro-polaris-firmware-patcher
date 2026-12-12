"""enc_movw must be a correct A32 MOVW encoder over the full imm16 range (#106).

The previous implementation used the modified-immediate i:imm3:imm8 split
(bit 11 at instruction bit 26) instead of MOVW's imm4:imm12. The two coincide
only for imm < 0x800, which is why the 720/1080 geometry checks passed while
the helper was wrong for most of its advertised range.

Oracle: an independent decoder written from the ARM A32 MOVW A1 encoding
(cond | 00110000 | imm4 | Rd | imm12), round-tripped over all 65536 immediates
for several Rd values. Offline-safe: pure functions.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "container" / "hdmi_geometry_patch.py"


def _load():
    spec = importlib.util.spec_from_file_location("hdmi_geometry_patch", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _decode_movw(word: int) -> tuple[int, int]:
    assert (word >> 20) & 0xFF == 0b00110000, f"not MOVW A1: {word:#x}"
    imm4 = (word >> 16) & 0xF
    rd = (word >> 12) & 0xF
    imm12 = word & 0xFFF
    return rd, (imm4 << 12) | imm12


def test_movw_roundtrip_exhaustive():
    m = _load()
    for rd in (0, 1, 7, 15):
        for imm in range(0x10000):
            w = m.enc_movw(rd, imm)
            assert _decode_movw(w) == (rd, imm), f"rd={rd} imm={imm:#x} word={w:#x}"


def test_movw_known_values():
    m = _load()
    # Values the geometry patcher actually emits.
    assert m.enc_movw(0, 1080) == 0xE3000438
    assert m.enc_movw(0, 720) == 0xE30002D0
    # Bit 11 must land in imm12 bit 11 (instruction bit 11), NOT bit 26.
    assert m.enc_movw(0, 0x800) == 0xE3000800
    assert m.enc_movw(0, 0xFFFF) == 0xE30F0FFF


def test_movw_rejects_out_of_range():
    m = _load()
    for bad in (-1, 0x10000):
        try:
            m.enc_movw(0, bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"enc_movw accepted out-of-range imm {bad}")
