"""The audited stream writes and menu compare must keep their call ABI."""
import importlib.util
from pathlib import Path
import struct

import pytest

spec = importlib.util.spec_from_file_location(
    "stage2_patch", Path(__file__).resolve().parents[1] / "container/stage2_patch.py")
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)


class Image:
    def __init__(self):
        self.d = bytearray(0x110000)
        for _, target, original, _, _ in patch.CALL_REDIRECTS:
            struct.pack_into("<III", self.d, target, *original)
        for site, word in [(0x105854, 0xebfc3ef9), (0x105adc, 0xebfc3e57),
                           (0x105b00, 0xebfc3e4e), (0x105b68, 0xebfc3e34),
                           (0x1e0cc, 0xebfff0bd), (0x1d5e8, 0xebffdfb8), (0x1d4d4, 0xebffdffd)]:
            struct.pack_into("<I", self.d, site, word)

    def va_to_off(self, address):
        return address, {"flags": 1}


def test_call_destinations():
    calls = patch.checked_redirects(Image(), {"gp_camera_get_single_config": (0x2a600, 48)}, [])
    assert len(calls) == 7
    for _, site, arm in calls:
        assert arm >> 24 == 0xeb
        offset = (arm & 0xffffff) - ((arm & 0x800000) << 1)
        assert site + 8 + offset * 4 == {0x1d4d4: 0x2a618, 0x1d5e8: 0x2a618, 0x1e0cc: 0x2a624}.get(site, 0x2a60c)


@pytest.mark.parametrize("bad", [0x105854, 0x105adc, 0x105b00, 0x105b68, 0x1d5e8, 0x1d4d4,
                                 0x2a60c, 0x2a618, 0x2a624, 0x1e0cc, "protected", "size"])
def test_reject_unaudited_call(bad):
    image = Image()
    if isinstance(bad, int):
        image.d[bad] ^= 1
    with pytest.raises(SystemExit):
        patch.checked_redirects(image, {"gp_camera_get_single_config": (0x2a600, 47 if bad == "size" else 48)},
                                [(0x105b03, 1)] if bad == "protected" else [])
