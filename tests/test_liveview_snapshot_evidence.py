"""Replay the buffered Clog and mixed snapshot responses of K-1 II session 67."""
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def probe(monkeypatch):
    script = Path(__file__).resolve().parents[1] / "scripts/liveview-lag-probe.py"
    env = runpy.run_path(str(script))["main"].__globals__
    monkeypatch.setattr(env["sys"], "argv", [str(script), "--idle-seconds", "0", "--no-enable"])
    env["preview_state"] = lambda *_: 1
    env["set_preview"] = lambda *_: pytest.fail("unrequested preview change")
    env["newest_clog"] = lambda *_: ("Clog", 377980)
    return env


@pytest.mark.parametrize("statuses,expected", [
    ([200, 403, 200, 403, 200], 1),
    ([200, 200, 200], 2),
    ([200] * 5, 0),
    ([200] * 4 + [204], 1),
])
def test_snapshot_observations_with_unflushed_log(probe, statuses, expected, capsys):
    states = iter(statuses)
    received = []
    clock = [0]

    class Snapshot:
        def __init__(self, *args, **kwargs):
            self.status = next(states)

        def request(self, method, path):
            assert (method, path) == ("GET", "/?action=snapshot")

        def getresponse(self):
            return self

        def read(self):
            clock[0] += 6
            if self.status == 403:
                return b"x" * 35
            return b"\xff\xd8" + bytes([clock[0]]) + b"\xff\xd9"

        def close(self):
            received.append(self.status)

    probe["http"] = SimpleNamespace(client=SimpleNamespace(HTTPConnection=Snapshot))
    probe["stamp"] = lambda: "now"
    probe["time"] = SimpleNamespace(monotonic=lambda: clock[0], sleep=lambda _: None)
    probe["sys"].argv += ["--watch-seconds", str(len(statuses) * 6)]
    assert probe["main"]() == expected
    out = capsys.readouterr().out
    assert received == statuses
    assert "Clog coverage unknown" in out
    assert "NO-PRODUCTION" not in out
    assert out.count("elapsed_ms=6000") == len(statuses)
    if 403 in statuses:
        assert "fetches=3 bytes_changed=2 bytes_identical=0 errors=2" in out


def test_probe_restores_state_even_after_log_rotation(probe):
    calls = []
    probe["sys"].argv.remove("--no-enable")
    probe["preview_state"] = lambda *_: 0
    probe["set_preview"] = lambda *args: calls.append(args[-1]) or True
    times = iter([("Clog_67", 100), ("Clog_68", 200)])
    probe["newest_clog"] = lambda _: next(times)
    probe["sys"].argv.extend(["--idle-seconds", "0.001"])
    with pytest.raises(RuntimeError, match="rotated"):
        probe["main"]()
    assert calls == [1, 0]
