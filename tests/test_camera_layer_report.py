import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "scripts" / "diagnostic" / "camera-layer-report.sh"


def test_camera_state_zero_is_not_classified_as_disconnected():
    source = REPORT.read_text(encoding="utf-8")

    assert "0=Idle; not a camera-presence signal" in source
    assert 'record "layer5-camera-state" PASS' in source
    assert 'record "layer5-published" FAIL "CameraState=Disconnected' not in source
    assert "code-286 published camera identity" in source


def run_report(tmp_path, frame, drivers):
    # Replay only read-only observations. Never contact a real head in the gate.
    ssh = tmp_path / "ssh"
    ssh.write_text(r"""#!/bin/bash
case "${!#}" in
  *idVendor*) echo "1-1.2 25fb:0183 PENTAX K-1 Mark II" ;;
  *lock_pid*) printf 'pid=4852\nNo such file\n' ;;
  *"remaining degraded"*) echo 0 ;;
  *"mapped camlibs"*) echo "$DRIVERS" ;;
  *established_to_8080*) echo established_to_8080=0 ;;
  *olaris-httpd*) echo 'polaris-httpd --port 8090' ;;
esac
""")
    curl = tmp_path / "curl"
    curl.write_text(r"""#!/bin/bash
case "${!#}" in
  */api/link) echo "$LINK" ;;
  *camerastate*) echo '{"Value":0}' ;;
esac
""")
    ssh.chmod(0o755)
    curl.chmod(0o755)
    link = json.dumps({"opcodes": {"286": {"args": frame}, "292": {"args": "state:0;"}},
                       "recent": [{"cmd": 286, "args": "model:old;state:1;"}]}, separators=(",", ":"))
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", LINK=link, DRIVERS=drivers)
    return subprocess.run(["bash", str(REPORT), "--expect", "25fb:0183"], env=env,
                          capture_output=True, text=True, timeout=10)


def test_v131_mlog64_ready_identity_includes_manufacturer_comma(tmp_path):
    frame = "manufacturer:ricoh imaging company, ltd.;model:pentax k-1 mark ii;state:1;storage:2;photoFormat:2;"
    result = run_report(tmp_path, frame, """cwd=/app/bin
--- mapped camlibs/port drivers ---
/app/lib/libgphoto2/2.5.27.1/ptp2.so
--- usb fds ---
1""")
    assert "[PASS] layer3-camlib" in result.stdout
    assert f"[PASS] layer5-published -- code-286 published camera identity: {frame}" in result.stdout


def test_v131_clog64_driver_lookup_failure_is_not_idle(tmp_path):
    frame = "manufacturer:none;model:none;state:-2;storage:0;photoFormat:0;"
    result = run_report(tmp_path, frame, """cwd=/root
unreachable=../lib/libgphoto2_port/0.12.0/usb1.so
--- mapped camlibs/port drivers ---
--- usb fds ---
0""")
    assert result.returncode == 1
    assert "[FAIL] layer3-camlib" in result.stdout
    assert "No iolibs found" in result.stdout
    assert "[FAIL] layer5-published" in result.stdout


def test_usb_port_driver_alone_is_not_a_mapped_camera(tmp_path):
    result = run_report(tmp_path, "state:-2;", """cwd=/app/bin
--- mapped camlibs/port drivers ---
/app/lib/libgphoto2_port/0.12.0/usb1.so
--- usb fds ---
0""")
    assert "[UNKNOWN] layer3-camlib" in result.stdout
    assert "[UNKNOWN] layer5-published" in result.stdout
