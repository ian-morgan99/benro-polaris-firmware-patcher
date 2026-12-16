"""Replay the v131 K-1 II wire replies together with the Clog window."""
from pathlib import Path
import runpy
import subprocess
import sys

import pytest


PROBE = Path(__file__).resolve().parents[1] / "scripts/probe-config-gate.py"
ISO = "RD:0;V:0;R:100,200,400,800,1600,3200,6400,12800,25600,51200,102400,204800,;"
REFUSAL = ("[stage2] camera admission refused: site=100540 kind=2 owner_site=100540 "
           "last_owner_kind=2 generation=1 camera_present=1 budget=500 tid=762 "
           "owner_tid=1059 depth=1 held_ms=3378 stolen=0 t=19:10:46\n")
LOCAL = "[19:10:46:163 INFO-]:getCameraConfig[724]:----getCameraConfig from local configType 0  ret 0\n"


@pytest.mark.parametrize(("scenario", "rc"), [
    ("healthy", 0), ("fallback", 1), ("empty", 1), ("sentinel", 1),
    ("unready", 1), ("rotation", 2), ("buffered", 2), ("no-log", 2),
])
def test_probe_requires_both_wire_and_log_evidence(tmp_path, monkeypatch, capsys, scenario, rc):
    main = runpy.run_path(str(PROBE))["main"]
    ns = main.__globals__
    log = tmp_path / "Clog_000062.log"
    log.write_text(REFUSAL * 40 + LOCAL)
    sent = []

    def local_ssh(host, command):
        assert host == "test"
        if scenario == "no-log":
            return ""
        return subprocess.check_output(
            ["sh", "-c", command.replace("/app/sd/system/log", str(tmp_path))], text=True)

    class Replay:
        def __init__(self, *args, **kwargs):
            pass

        def send(self, code, **kwargs):
            sent.append(code)

        def wait_code(self, code, timeout):
            if code == 286:
                return "model:none;state:-2;" if scenario == "unready" else "model:pentax k-1 mark ii;state:1;"
            if code not in ns["CONFIG_CODES"]:
                return "needed:0;"
            payload = ISO if code == 265 else "RD:0;V:0;R:auto,;"
            if code == 265 and scenario == "empty":
                payload = "RD:0;V:;R:;"
            if code == 265 and scenario == "sentinel":
                payload = "RD:0;V:-1;R:100,200,;"
            with log.open("a") as f:
                if scenario == "fallback" and code == 265:
                    f.write(REFUSAL + LOCAL)
                if scenario != "buffered":
                    f.write(f"SP_sendMsg success; id[98307] type[1],code[{code}],val[{payload}]\n")
            return payload

        def close(self):
            if scenario == "rotation":
                log.rename(tmp_path / "Clog_000063.log")

    monkeypatch.setitem(ns, "ssh", local_ssh)
    monkeypatch.setattr(ns["cp"], "Polaris", Replay)
    monkeypatch.setattr(ns["time"], "sleep", lambda _: None)
    monkeypatch.setattr(sys, "argv", [str(PROBE), "--rounds", "1", "--bind", "127.0.0.1",
                                      "--ssh-host", "test"])
    assert main() == rc
    report = capsys.readouterr().out
    if scenario in ("unready", "no-log"):
        assert not set(sent).intersection(ns["CONFIG_CODES"])
    if scenario == "fallback":
        assert "wire V=0 options=12" in report
        assert "1 refusals, 1 local reads" in report
    if scenario == "healthy":
        assert "0 refusals, 0 local reads" in report
