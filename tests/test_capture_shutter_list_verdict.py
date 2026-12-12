"""capture-shutter-list.py must not report a false EMPTY verdict (issue #217).

The script counted choices with `^\\s*\\d+:\\s`, but real `gphoto2 --get-config`
prints `Choice: 0 1/125`. A populated list therefore reported choices=0 and a
false EMPTY verdict — exactly the evidence #217 needs to distinguish. It also
treated any rc!=0 (camera busy, transport failure) as EMPTY.

These fixtures pin: populated list, genuine zero-choice list, busy/error rc,
and malformed output. Offline-safe: pure functions, no device.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "capture-shutter-list.py"


def _load():
    spec = importlib.util.spec_from_file_location("capture_shutter_list", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["capture_shutter_list"] = mod
    spec.loader.exec_module(mod)
    return mod


POPULATED = """Label: Shutter Speed
Readonly: 0
Type: RADIO
Current: 1/125
Choice: 0 1/8000
Choice: 1 1/4000
Choice: 2 1/125
Choice: 3 1/60
END
"""

GENUINE_EMPTY = """Label: Shutter Speed
Readonly: 0
Type: RADIO
Current:
END
"""

BUSY_ERROR = """*** Error (-53: 'Could not claim the USB device') ***
"""

MALFORMED = """some unrelated output
with no widget structure at all
"""


def test_populated_list_counts_choices():
    mod = _load()
    verdict, choices = mod.classify_shutter_list(0, POPULATED)
    assert verdict == "POPULATED"
    assert choices == 4


def test_genuine_empty_list():
    mod = _load()
    verdict, choices = mod.classify_shutter_list(0, GENUINE_EMPTY)
    assert verdict == "EMPTY"
    assert choices == 0


def test_busy_error_is_inconclusive_not_empty():
    mod = _load()
    verdict, choices = mod.classify_shutter_list(-53, BUSY_ERROR)
    assert verdict == "INCONCLUSIVE"
    assert choices == -1


def test_malformed_output_is_inconclusive():
    mod = _load()
    verdict, choices = mod.classify_shutter_list(0, MALFORMED)
    assert verdict == "INCONCLUSIVE"


def test_old_regex_would_have_missed_real_output():
    """Pin the original defect: the old pattern matches nothing in real output."""
    import re
    assert re.findall(r"^\s*\d+:\s", POPULATED, flags=re.MULTILINE) == []
    mod = _load()
    assert mod.count_choices(POPULATED) == 4
