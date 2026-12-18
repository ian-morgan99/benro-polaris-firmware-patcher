"""Re-evaluate the three recorded v133 responses with no connection to the head."""
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import patch


wire, report = map(Path, sys.argv[1:])
env = runpy.run_path("scripts/liveview-reliability.py")["main"].__globals__
cp = env["load_client"]()
clock = 0.0
captures = iter(sorted(wire.glob("open-*.bin")))


def connect(*args, **kwargs):
    start = clock
    f = next(captures).open("rb")

    def recv(n):
        global clock
        line = f.readline()
        if not line:
            clock = start + 8
            raise TimeoutError()
        elapsed, size = line.split()
        clock = start + float(elapsed)
        data = f.read(int(size))
        assert len(data) == int(size)
        return data

    return SimpleNamespace(sendall=lambda b: None, recv=recv, close=f.close,
                           settimeout=lambda s: None)


cp.Polaris = lambda *a, **kw: SimpleNamespace(send=lambda code: None,
    wait_code=lambda code, timeout: "state:1;", close=lambda: None)
env["load_client"] = lambda: cp
args = ["liveview", "--trials", "3", "--per-trial", "8", "--max-first", "6",
        "--max-frame-gap", "4", "--settle", "0", "--json", str(report)]
with patch.object(sys, "argv", args), patch.object(env["time"], "monotonic", lambda: clock), \
        patch.object(env["socket"], "create_connection", connect):
    assert env["main"]() == 1
rows = json.loads(report.read_text())["rows"]
assert [r["frames"] for r in rows] == [1, 0, 1]
assert all(not r["ok"] for r in rows)
assert rows[1]["note"] == "http-403:frame-already-sent"
print("PASS both single-frame opens fail the continuity check, HTTP refusal identified")
