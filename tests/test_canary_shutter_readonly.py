"""Tests for command-268 RD handling in scripts/canary-probe.py (#412).

RD is INVERTED: RD:0 means the control is available, RD:1 means read-only. With the
dial physically on B the K-1 II answers
``RD:1;V:0;R:00-20,;`` -- one entry, read-only -- which is the CORRECT collapsed
list for Bulb, measured live on 6.0.0.54.139 on 2026-12-24.

Before this change shutter_options() refused RD:1 unconditionally, so --list-shutters
exited 1 with "shutter list is read-only" in exactly the state #412 must be observed
in. The diagnostic that correlates dial position to shutter list could not run while
the dial was on B, and could therefore never show the transition #412 is about.

The fix is scoped: only the pure-read --list-shutters path opts out via allow_readonly.
Every write/capture caller keeps the strict default, because RD:1 genuinely blocks a
WRITE and silently proceeding there would set a shutter the camera refuses.

Offline-safe: no device, no network. The 9090 socket is faked at the Polaris boundary.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def load_probe():
    path = REPO / "scripts" / "canary-probe.py"
    spec = importlib.util.spec_from_file_location("canary_probe_rd", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakePolaris:
    """Stands in for the 9090 socket: returns one canned reply to any command."""

    def __init__(self, response: str):
        self._response = response
        self.sent: list[int] = []

    def send(self, cmd: int) -> None:
        self.sent.append(cmd)

    def wait_code(self, cmd: int, timeout: float) -> str:
        return self._response


# Measured live on the K-1 II (25fb:0183) at 6.0.0.54.139, dial physically on B.
BULB_REPLY = "RD:1;V:0;R:00-20,;"
# Measured live on the same body with the dial off B (timed list, control available).
TIMED_REPLY = "RD:0;V:5;R:00-01,00-02,00-04,00-08,00-15,00-30,;"


class ReadonlyIsReadableForDiagnostics(unittest.TestCase):
    def test_list_shutters_reads_the_collapsed_bulb_list(self):
        mod = load_probe()
        current, options = mod.shutter_options(
            FakePolaris(BULB_REPLY), allow_readonly=True
        )
        assert options == ["00-20"]
        assert current == 0

    def test_rd_is_recorded_for_the_payload(self):
        """SHUTTERS_JSON must carry RD, otherwise a reader cannot tell a collapsed
        Bulb list from a timed list that merely happens to be short."""
        mod = load_probe()
        mod.shutter_options(FakePolaris(BULB_REPLY), allow_readonly=True)
        assert mod.SHUTTER_OPTIONS_LAST_RD == "1"
        mod.shutter_options(FakePolaris(TIMED_REPLY))
        assert mod.SHUTTER_OPTIONS_LAST_RD == "0"


class WritesStayStrict(unittest.TestCase):
    def test_default_still_refuses_a_readonly_list(self):
        """RD:1 blocks a WRITE. The capture path must keep refusing it, or a shutter
        change would be sent to a camera that cannot accept one."""
        mod = load_probe()
        try:
            mod.shutter_options(FakePolaris(BULB_REPLY))
        except RuntimeError as exc:
            assert "read-only" in str(exc)
        else:
            raise AssertionError("default call accepted a read-only shutter list")

    def test_quiet_default_still_refuses(self):
        """quiet=True is used by write-path read-backs, not by diagnostics."""
        mod = load_probe()
        try:
            mod.shutter_options(FakePolaris(BULB_REPLY), quiet=True)
        except RuntimeError as exc:
            assert "read-only" in str(exc)
        else:
            raise AssertionError("quiet default accepted a read-only shutter list")


class UnchangedBehaviour(unittest.TestCase):
    def test_timed_list_reads_normally(self):
        mod = load_probe()
        current, options = mod.shutter_options(FakePolaris(TIMED_REPLY))
        assert len(options) == 6
        assert current == 5

    def test_missing_r_field_still_fails(self):
        mod = load_probe()
        try:
            mod.shutter_options(FakePolaris("RD:1;V:0;"), allow_readonly=True)
        except RuntimeError as exc:
            assert "no R option list" in str(exc)
        else:
            raise AssertionError("missing R field was accepted")

    def test_empty_option_list_still_fails(self):
        mod = load_probe()
        try:
            mod.shutter_options(FakePolaris("RD:1;V:0;R:,;"), allow_readonly=True)
        except RuntimeError as exc:
            assert "empty option list" in str(exc)
        else:
            raise AssertionError("empty option list was accepted")

    def test_nonzero_ret_still_fails(self):
        """A refused read must not be reported as a usable list, even with RD
        tolerated -- ret and RD are independent failure signals."""
        mod = load_probe()
        try:
            mod.shutter_options(
                FakePolaris("RD:1;V:0;R:00-20,;ret:-6;"), allow_readonly=True
            )
        except RuntimeError as exc:
            assert "invalid indexed shutter list" in str(exc)
        else:
            raise AssertionError("non-zero ret was accepted")
