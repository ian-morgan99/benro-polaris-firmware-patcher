#!/usr/bin/env python3
"""Offline tests for scripts/k3iii-hub-l0-evidence.sh fail-closed behaviour.

Why this exists
---------------
The harness collects Layer-0 USB evidence from the Polaris head. Two failure modes
would produce a bundle that looks valid but is worthless:

1. Collecting from 192.168.0.1 when that address is the TP-Link router rather than
   the gimbal. Evidence from the router proves nothing about the rig.
2. Recording "no 25fb:0189" as a conclusion while the body was plugged into direct
   USB-C -- the port that has never enumerated a camera here. That is the exact
   error corrected in issue #70: not-enumerated-on-a-path is not unconnectable.

Both must fail CLOSED, with no evidence bundle written. Stubbed ssh means these run
with no rig, no network, no camera.
"""
import os
import re
import stat
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "k3iii-hub-l0-evidence.sh"

# A capability VERDICT is forbidden; an explicit negation of one is the corrected
# wording and must be allowed. "not unsupported" is fine, "is unsupported" is not.
# A bare substring ban cannot tell them apart -- it would either reject the correct
# text or accept a real verdict, so match only un-negated occurrences.
_CAPABILITY_VERDICT = re.compile(r"(?<!not )\b(unsupported|unconnectable|cannot connect)\b")


def _capability_verdicts(text: str):
    """Return capability verdicts, ignoring negations, across wrapped lines."""
    # Collapse whitespace: the script hard-wraps its messages, so "not\n  unsupported"
    # must be recognised as a negation rather than counted as a verdict.
    return _CAPABILITY_VERDICT.findall(_flat(text))


def _flat(text: str) -> str:
    """Collapse runs of whitespace.

    The harness hard-wraps its refusal messages at ~76 columns, so a literal
    multi-word assertion such as "Do NOT move it to direct USB-C" does not appear
    in the raw output -- only "Do NOT move\n  it to direct..." does. Comparing
    against raw text silently tests nothing.
    """
    return re.sub(r"\s+", " ", text)


def _stub_ssh(tmp_path: Path, behaviour: str) -> Path:
    """Fake ssh that prints canned output and exits like the real thing."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    ssh = bindir / "ssh"
    if behaviour == "refused":
        body = 'echo "ssh: connect to host 192.168.0.1 port 22: Connection refused" >&2; exit 255'
    elif behaviour == "router":
        # SSH itself works fine -- this is the dangerous case. The host answers, but
        # it has no /app/FwVer and no gimbal binaries, so the identity command must
        # fail on its own merits. An earlier stub exited 1 for every command, which
        # made it indistinguishable from "ssh refused", so neutering the identity
        # gate went undetected: the test passed for the wrong reason.
        body = r"""
while [ "$#" -gt 0 ]; do case "$1" in -o|-p) shift 2;; *) break;; esac; done
CMD="${*: -1}"
case "$CMD" in
  *FwVer*) echo "cat: can't open '/app/FwVer': No such file or directory" >&2; exit 1;;
  *) exit 0;;
esac
"""
    elif behaviour == "gimbal_no_hub":
        body = r"""
cat <<'OUT'
FwVer:6.0.0.54.121
/app/bin/polestar_app
/app/bin/pgphoto
OUT
exit 0
"""
    elif behaviour == "gimbal_hub_no_camera":
        # Identity OK; lsusb shows the hub but no Pentax body.
        body = r"""
if [ "$1" = "-o" ]; then shift; fi
while [ "$#" -gt 0 ]; do case "$1" in -o|-p) shift 2;; *) break;; esac; done
CMD="${*: -1}"
case "$CMD" in
  *FwVer*) printf 'FwVer:6.0.0.54.121\n/app/bin/polestar_app\n/app/bin/pgphoto\n'; exit 0;;
  *lsusb*) printf 'Bus 001 Device 002: ID 1a40:0101 Terminus Technology Inc. Hub\nBus 002 Device 001: ID 1d6b:0003 Linux Foundation 3.0 root hub\n'; exit 0;;
  *) exit 0;;
esac
"""
    elif behaviour == "gimbal_with_camera":
        # Full happy path up to Layer 0: identity, hub AND the K-3 III present, and a
        # kernel that exposes no port status and no regulators -- so the harness must
        # report power as unobservable rather than inventing a verdict.
        body = r"""
if [ "$1" = "-o" ]; then shift; fi
while [ "$#" -gt 0 ]; do case "$1" in -o|-p) shift 2;; *) break;; esac; done
CMD="${*: -1}"
case "$CMD" in
  *FwVer*) printf 'FwVer:6.0.0.54.121\n/app/bin/polestar_app\n/app/bin/pgphoto\n'; exit 0;;
  *lsusb*) printf 'Bus 001 Device 003: ID 25fb:0189
Bus 001 Device 002: ID 1a40:0101 Terminus Technology Inc. Hub\n'; exit 0;;
  *provenance*) printf 'requested_version=2.5.34 actual_version=2.5.34\ngit_commit=276ef7437\n'; exit 0;;
  *ps*pgphoto*) printf '412\n'; exit 0;;
  *maps*) printf '/app/lib/stage2/pgphoto.stage2ondisk\n/app/lib/stage2/libgphoto2.so.6\n'; exit 0;;
  *runtime_status*) printf 'usb1 control=auto runtime_status=suspended\n1-1 control=auto runtime_status=suspended\n'; exit 0;;
  *port*) printf '(none)\n'; exit 0;;
  *regulator*) printf '(empty)\n'; exit 0;;
  *) exit 0;;
esac
"""
    else:
        raise ValueError(behaviour)
    ssh.write_text(f"#!/usr/bin/env bash\n{body}\n")
    ssh.chmod(ssh.stat().st_mode | stat.S_IEXEC)
    return bindir


def _run(tmp_path: Path, behaviour: str):
    bindir = _stub_ssh(tmp_path, behaviour)
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}")
    outdir = tmp_path / "out"
    r = subprocess.run(
        [str(SCRIPT), "root@192.168.0.1", str(outdir)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    return r, outdir


def _run_named(tmp_path: Path, behaviour: str):
    """_run in a per-behaviour subdir, so four stubs don't clobber each other."""
    sub = tmp_path / behaviour
    sub.mkdir(parents=True, exist_ok=True)
    return _run(sub, behaviour)


def test_script_exists_and_is_executable():
    assert SCRIPT.is_file(), "k3iii-hub-l0-evidence.sh is missing"
    assert SCRIPT.stat().st_mode & stat.S_IEXEC, "harness must be executable"


def test_refuses_when_ssh_is_refused(tmp_path):
    """Unreachable head => access condition, nonzero exit, no bundle."""
    r, outdir = _run(tmp_path, "refused")
    assert r.returncode != 0, "must fail closed when the head is unreachable"
    assert "REFUSE_REASON=host_not_gimbal" in r.stderr, \
        "refusal must carry a machine-readable reason code"
    combined = r.stdout + r.stderr
    assert "not answering like a Polaris gimbal" in combined
    # The corrected framing: an access condition, not a capability failure.
    assert "ACCESS condition" in combined and "not a firmware or camera-support failure" in combined


def test_refuses_the_router(tmp_path):
    """192.168.0.1 may be the TP-Link router; collecting from it is worthless."""
    r, outdir = _run(tmp_path, "router")
    assert r.returncode != 0, "must fail closed on a non-gimbal host"
    assert "REFUSE_REASON=host_not_gimbal" in r.stderr
    assert not any(outdir.iterdir()) if outdir.exists() else True, \
        "no evidence files may be written from a host that failed the identity gate"


def test_refuses_when_no_hub_and_no_camera(tmp_path):
    """No hub and no body means the wrong port was used -- refuse, don't conclude."""
    r, _ = _run(tmp_path, "gimbal_no_hub")
    assert r.returncode != 0
    assert "REFUSE_REASON=wrong_port_no_hub" in r.stderr
    combined = r.stdout + r.stderr
    assert "1-1.2" in combined, "must name the hub path as the route to use"
    # Must not be phrased as a capability verdict (negations are allowed and expected).
    assert not _capability_verdicts(combined), \
        f"refusal asserted a capability: {_capability_verdicts(combined)}"


def test_refuses_when_hub_present_but_body_absent(tmp_path):
    """Hub on the bus but no 25fb:0189 => check cable/mode/awake, do not conclude."""
    r, _ = _run(tmp_path, "gimbal_hub_no_camera")
    assert r.returncode != 0
    assert "REFUSE_REASON=hub_present_body_absent" in r.stderr
    combined = _flat(r.stdout + r.stderr)
    assert "25fb:0189" in combined
    assert "PTP mode" in combined, "should ask the operator to confirm PTP mode"
    # The specific trap being guarded: moving the body to direct USB-C.
    assert "Do NOT move it to direct USB-C" in combined, \
        "refusal must forbid switching to the port that never enumerates cameras"
    # And the refusal must scope itself to path+time, not capability.
    assert "not enumerated on this path at this time" in combined.lower()
    assert not _capability_verdicts(combined), _capability_verdicts(combined)


def test_capability_words_never_appear_in_any_refusal(tmp_path):
    """Asserted per-refusal, and only against un-negated occurrences.

    Two earlier versions were both wrong: a file-wide grep passed while a real
    verdict in one refusal went unnoticed, and a bare substring ban rejected the
    corrective text itself ("not unsupported, not unconnectable"). Checking each
    refusal's own output for an un-negated verdict is the only form that catches
    the regression without rejecting the fix.
    """
    for behaviour in ("refused", "router", "gimbal_no_hub", "gimbal_hub_no_camera"):
        r, _ = _run_named(tmp_path, behaviour)
        assert "REFUSE_REASON=" in r.stderr, f"{behaviour} must emit a reason code"
        combined = r.stdout + r.stderr
        verdicts = _capability_verdicts(combined)
        assert not verdicts, f"{behaviour} asserted a capability: {verdicts}"
        assert "no usb power" not in _flat(combined).lower(), \
            f"{behaviour} asserted absent power"


def test_power_reported_unobservable_behaviourally(tmp_path):
    """With a camera present and no port/regulator data, the harness must emit the
    unobservable marker -- checked on real output, not by grepping the source."""
    r, outdir = _run(tmp_path, "gimbal_with_camera")
    assert r.returncode == 0, f"happy path should succeed: {r.stdout}{r.stderr}"
    assert "POWER_VBUS=unobservable" in r.stdout, \
        "harness must report power as unobservable when the kernel exposes no port status"
    power = (outdir / "power-observability.txt").read_text()
    assert "(none)" in power or "(empty)" in power
    # runtime-PM fields are captured but never presented as a VBUS verdict.
    assert "runtime_status" in power


def test_harness_records_power_as_unobservable_not_absent():
    """Source-level companion to the behavioural test above: the wording rule itself
    must stay in the script, so a future edit cannot swap in 'no power'."""
    src = SCRIPT.read_text()
    assert "POWER_VBUS=unobservable" in src, \
        "harness must emit an explicit unobservable marker when VBUS cannot be read"
    assert "never as absent" in src or "not absent" in src, \
        "harness must state that unobservable is not the same as absent"
    assert "runtime_status" in src and "power/control" in src, \
        "harness should capture the runtime-PM fields it is NOT treating as VBUS proof"


def test_harness_does_not_run_higher_layer_operations():
    """L0 only. Capture/AF/preview must not be attempted against an absent device."""
    src = SCRIPT.read_text()
    for op in ("--capture-image", "autofocusdrive", "start-preview", "set-preview"):
        assert op not in src, f"harness must stay Layer-0 only; found {op}"


def test_harness_requires_provenance_not_just_fwver():
    """/app/FwVer is a packet display stamp; provenance + maps are the real proof."""
    src = SCRIPT.read_text()
    assert "openpolaris-libgphoto2-provenance.txt" in src
    assert "/proc/" in src and "maps" in src, "must hash what is actually mapped"


if __name__ == "__main__":
    raise SystemExit(subprocess.run(
        ["python3", "-m", "pytest", __file__, "-v"], cwd=REPO).returncode)
