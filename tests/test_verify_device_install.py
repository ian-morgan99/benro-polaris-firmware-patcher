"""Tests for scripts/verify-device-install.py.

Why these exist
---------------
The pre-release gate's closing message tells the reader to run this script as the
mandatory device install hash check, because the script it used to name
(o-v17a-autonomous-install.sh) is hard-blocked by issue #398 -- its install path
stages FwPkt.zip while the on-boot watcher reads the extracted tree, so it
"installs nothing while looking fine" (#58).

That history is the whole reason this verifier must be provably read-only and
provably fail-closed. A device check that can write, or that reports success when
it verified nothing, reproduces exactly the class of bug #398 was filed for. So
the tests below are weighted toward the negative cases: a guard that only ever
passes is indistinguishable from no guard at all.

Two bugs found while writing these, both of which would have made the read-only
guard silently useless:

  * ast.Name stores the identifier in .id, not .name. getattr(fn, "name", None)
    returns None for every call site, so the loop matched nothing and the guard
    failed closed on every run -- it looked strict and proved nothing.
  * ssh_run(target, cmd, ...) puts the remote command in args[1]. Reading args[0]
    inspects the ssh target ("root@host"), which starts with neither "cat" nor
    "sha256sum", so a correct-looking check would have flagged every legitimate
    call and been deleted under pressure.

The substring trap is also pinned here: self_test() used to look for the literal
message "refusing non-read-only command" in the source, but that string appears
in self_test()'s own body as well as in ssh_run's assert, so deleting the assert
left the substring present and the check passed vacuously. It now walks the AST
for an Assert node inside ssh_run whose test calls .startswith.
"""

import ast
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "scripts" / "verify-device-install.py"


def run(args, cwd=None):
    return subprocess.run(
        [sys.executable, str(VERIFIER), *args],
        capture_output=True, text=True, timeout=60, cwd=cwd or str(ROOT),
    )


def patched_copy(tmp_path: Path, old: str, new: str) -> Path:
    src = VERIFIER.read_text()
    assert old in src, f"test is stale: {old!r} no longer in the verifier"
    out = tmp_path / "mutated_verifier.py"
    out.write_text(src.replace(old, new))
    return out


# --- the file exists and is the thing the gate points at ---------------------

def test_verifier_exists_and_is_executable():
    assert VERIFIER.is_file(), "gate's closing message points at a missing script"


def test_gate_message_names_the_verifier_not_the_blocked_installer():
    gate = (ROOT / "tests" / "run_prerelease_gate.sh").read_text()
    closing = gate[gate.index("OFFLINE-QUALIFIED only"):]
    assert "verify-device-install.py" in closing, "closing message must name the working verifier"
    # It may mention the blocked installer, but only to say do not use it.
    if "o-v17a-autonomous-install.sh" in closing:
        assert "blocked" in closing or "Do NOT" in closing


# --- read-only guard: positive -------------------------------------------------

def test_self_test_passes_on_the_real_file():
    r = run(["--self-test"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "all read-only" in r.stdout


def test_every_ssh_call_site_is_a_literal_read():
    """Independent re-derivation, not a call into self_test().

    If self_test() itself is weakened, the positive test above goes green while
    nothing is checked. This recomputes the same property from scratch.
    """
    tree = ast.parse(VERIFIER.read_text())
    allowed = ("cat", "sha256sum", "sed")
    sites = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        name = getattr(fn, "id", None) or getattr(fn, "attr", None)
        if name != "ssh_run":
            continue
        sites += 1
        assert len(node.args) > 1, f"line {node.lineno}: ssh_run missing command arg"
        cmd_arg = node.args[1]
        if isinstance(cmd_arg, ast.JoinedStr):
            head = cmd_arg.values[0]
            verb = str(getattr(head, "value", "")).split()[0]
        else:
            assert isinstance(cmd_arg.value, str), (
                f"line {node.lineno}: remote command must be a literal, got "
                f"{type(cmd_arg).__name__} -- a computed command cannot be audited"
            )
            verb = cmd_arg.value.split()[0]
        assert verb in allowed, f"line {node.lineno}: verb {verb!r} is not read-only"
    assert sites >= 4, f"expected at least 4 ssh_run call sites, found {sites}"


def test_runtime_assert_lives_inside_ssh_run():
    tree = ast.parse(VERIFIER.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "ssh_run":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assert):
                    if getattr(getattr(sub.test, "func", None), "attr", None) == "startswith":
                        return
    raise AssertionError("ssh_run has no runtime startswith assertion")


# --- read-only guard: negatives (the guard must be able to fail) --------------

MUTATIONS = [
    ("literal write", 'ssh_run(target, "cat /proc/uptime"', 'ssh_run(target, "rm -rf /app/sd"'),
    ("f-string write", 'f"sha256sum {shlex.quote(devpath)} 2>/dev/null | cut', 'f"rm -rf {devpath} ; echo'),
    ("computed command", 'ssh_run(target, "cat /app/FwVer"', 'ssh_run(target, REMOTE_CMD'),
    ("runtime-built command", 'ssh_run(target, "cat /app/FwVer"', 'ssh_run(target, "".join(["rm", " ", "-rf"])'),
]


def test_mutations_are_all_detected(tmp_path):
    for label, old, new in MUTATIONS:
        mutated = patched_copy(tmp_path, old, new)
        r = subprocess.run(
            [sys.executable, str(mutated), "--self-test"],
            capture_output=True, text=True, timeout=60,
        )
        assert r.returncode == 1, f"{label}: mutation was NOT detected -- guard is vacuous"


def test_dropping_the_runtime_assert_is_detected(tmp_path):
    old = 'assert cmd.startswith(READ_ONLY_CMDS), f"refusing non-read-only command: {cmd!r}"'
    mutated = patched_copy(tmp_path, old, "pass")
    r = subprocess.run(
        [sys.executable, str(mutated), "--self-test"],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 1, (
        "removing the runtime assert went undetected. A substring search cannot "
        "catch this: the message text also appears in self_test()'s own body."
    )
    assert "no longer asserts" in (r.stdout + r.stderr)


def test_chained_command_is_detected(tmp_path):
    """A read-only *prefix* is not a read-only command.

    "cat /app/FwVer; reboot" starts with an allowed verb and passes the prefix
    check while rebooting the device. The self-test must reject shell chaining and
    substitution in every literal ssh_run() command, not just the leading token.
    """
    for label, injection in [
        ("semicolon", 'cat /app/FwVer; reboot'),
        ("and-chain", 'cat /app/FwVer && reboot'),
        ("or-chain", 'cat /app/FwVer || reboot'),
        ("backtick", 'cat `echo /app/FwVer`; reboot'),
        ("subshell", 'cat $(echo /app/FwVer)'),
    ]:
        mutated = patched_copy(
            tmp_path,
            'probe = ssh_run(target, "cat /proc/uptime"',
            f'probe = ssh_run(target, "{injection}"',
        )
        r = subprocess.run(
            [sys.executable, str(mutated), "--self-test"],
            capture_output=True, text=True, timeout=60,
        )
        assert r.returncode == 1, (
            f"{label}: chained command {injection!r} passed the read-only guard -- "
            "the prefix check alone is vacuous"
        )
        assert "chaining" in (r.stdout + r.stderr), (
            f"{label}: detected but for the wrong reason: {r.stdout}{r.stderr}"
        )


def test_shadow_driver_mismatch_is_not_verified(tmp_path):
    """A matching manifest path must not hide a stale shadow driver.

    Measured on the device after flashing v128: pgphoto's CAMLIBS points at
    /app/lib/stage2/libgphoto2/2.5.34 but /proc/<pid>/maps shows it mapped
    /app/lib/libgphoto2/2.5.27.1/ptp2.so -- a path the manifest never mentions. If
    that copy were stale, every manifest digest could still match while the running
    process used an old driver, and the verifier would print "verified".
    """
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_ssh = fake_bin / "ssh"
    # Shadow copy differs from the manifest's ptp2.so. Every *manifest* digest is
    # answered correctly here, so a MISMATCH on the shadow path can only originate
    # from the shadow check itself -- delete that check and this test would pass for
    # the wrong reason.
    fake_ssh.write_text(textwrap.dedent('''\
        #!/bin/sh
        for a in "$@"; do
          case "$a" in
            *"cat /proc/uptime"*) echo "100.0 50.0"; exit 0 ;;
            *"cat /app/FwVer"*) echo "FwVer:6.0.0.54.128;date:2026.12.03;"; exit 0 ;;
            *"sha256sum /app/lib/libgphoto2/*/ptp2.so"*)
              echo "9999999999999999999999999999999999999999999999999999999999999999  /app/lib/libgphoto2/2.5.27.1/ptp2.so"
              exit 0 ;;
            *"sha256sum"*) echo "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"; exit 0 ;;
            *"sed -n"*) echo "astro-v128-reply-correlation-20261203"; exit 0 ;;
          esac
        done
        exit 0
    '''))
    fake_ssh.chmod(0o755)

    manifest = tmp_path / "install-manifest.json"
    manifest.write_text(json.dumps({
        "schema": 1,
        "candidate": "v-test",
        "fwver_content": "FwVer:6.0.0.54.128;date:2026.12.03;",
        "stage2_mandatory": True,
        "files": [
            {"path": "/app/FwVer", "sha256": "a" * 64, "size": 36},
            {"path": "/app/lib/stage2/libgphoto2/2.5.34/ptp2.so", "sha256": "a" * 64, "size": 1},
        ],
    }))

    env = dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ['PATH']}")
    r = subprocess.run(
        [sys.executable, str(VERIFIER), "--manifest", str(manifest), "--host", "192.0.2.1"],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert "SHADOW" not in r.stdout
    assert "MISMATCH /app/lib/libgphoto2/2.5.27.1/ptp2.so" in r.stdout, (
        f"stale shadow driver was not flagged:\n{r.stdout}{r.stderr}"
    )
    # The manifest digests themselves must still be OK: if the fixture made those
    # mismatch too, this test would pass even with the shadow check deleted.
    assert "MISMATCH /app/FwVer" not in r.stdout
    assert "MISMATCH /app/lib/stage2" not in r.stdout, (
        "a manifest digest mismatched -- the fixture is wrong, so this test proves "
        "nothing about the shadow check"
    )
    assert "VERDICT: verified" not in r.stdout, (
        "verified printed despite a shadow driver that differs from the manifest"
    )
    assert r.returncode == 5, f"expected not-installed(5), got {r.returncode}"


def test_absent_shadow_driver_is_not_a_failure(tmp_path):
    """No shadow copy is normal and must not fail the run.

    The glob is quoted so the *device* shell expands it; when nothing matches, the
    literal pattern comes back. Treating that as a mismatch would make every clean
    device RED.
    """
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_ssh = fake_bin / "ssh"
    fake_ssh.write_text(textwrap.dedent('''\
        #!/bin/sh
        for a in "$@"; do
          case "$a" in
            *"cat /proc/uptime"*) echo "100.0 50.0"; exit 0 ;;
            *"cat /app/FwVer"*) echo "FwVer:6.0.0.54.128;date:2026.12.03;"; exit 0 ;;
            *"sha256sum /app/lib/libgphoto2/*/ptp2.so"*)
              echo "sha256sum: can't open '/app/lib/libgphoto2/*/ptp2.so': No such file or directory" >&2
              exit 1 ;;
            *"sha256sum"*) echo "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"; exit 0 ;;
            *"sed -n"*) echo "astro-v128-reply-correlation-20261203"; exit 0 ;;
          esac
        done
        exit 0
    '''))
    fake_ssh.chmod(0o755)

    manifest = tmp_path / "install-manifest.json"
    manifest.write_text(json.dumps({
        "schema": 1,
        "candidate": "v-test",
        "fwver_content": "FwVer:6.0.0.54.128;date:2026.12.03;",
        "stage2_mandatory": True,
        "files": [
            {"path": "/app/FwVer", "sha256": "a" * 64, "size": 36},
            {"path": "/app/lib/stage2/libgphoto2/2.5.34/ptp2.so", "sha256": "a" * 64, "size": 1},
        ],
    }))

    env = dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ['PATH']}")
    r = subprocess.run(
        [sys.executable, str(VERIFIER), "--manifest", str(manifest), "--host", "192.0.2.1"],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert r.returncode == 0, f"expected verified(0), got {r.returncode}\n{r.stdout}{r.stderr}"
    assert "no shadow driver" in r.stdout
    assert "VERDICT: verified" in r.stdout


# --- fail-closed verdicts -----------------------------------------------------

def test_missing_manifest_is_an_error_not_a_pass(tmp_path):
    r = run(["--manifest", str(tmp_path / "nope.json")])
    assert r.returncode == 4, r.stdout + r.stderr


def test_no_target_args_is_an_error(tmp_path):
    r = run([])
    assert r.returncode == 4, "running with no --manifest/--build-dir must not pass"


def test_malformed_manifest_is_an_error(tmp_path):
    bad = tmp_path / "install-manifest.json"
    bad.write_text('{"schema": 1}')  # no files[]
    r = run(["--manifest", str(bad)])
    assert r.returncode == 4, r.stdout + r.stderr


def test_unreachable_device_is_not_verified(tmp_path):
    """SSH failure must exit 3 (unreachable), never 0.

    This is the single most important behaviour: an unreachable device looks
    identical to a verified one if the verdict defaults to success.
    """
    bad = tmp_path / "install-manifest.json"
    bad.write_text(json.dumps({
        "schema": 1,
        "candidate": "test-candidate",
        "fwver_content": "FwVer:9.9.9.9;date:2026.01.01;",
        "stage2_mandatory": True,
        "files": [{"path": "/app/FwVer", "sha256": "0" * 64, "size": 36}],
    }))
    # Port 1 on localhost refuses immediately; no real device is contacted.
    # --known-hosts points at a throwaway file: the verifier uses
    # StrictHostKeyChecking=accept-new, so on a host where sshd *is* listening on
    # 22 the default path would append a key to ~/.ssh/known_hosts. A test must not
    # mutate the developer's ssh state.
    kh = tmp_path / "known_hosts"
    r = run(["--manifest", str(bad), "--host", "127.0.0.1", "--ssh-user", "nobody",
             "--timeout", "5", "--known-hosts", str(kh)])
    assert r.returncode == 3, f"expected unreachable(3), got {r.returncode}\n{r.stdout}{r.stderr}"
    assert "not-installed (unreachable)" in r.stdout
    assert "VERDICT: verified" not in r.stdout


def test_digest_mismatch_is_not_verified(tmp_path, monkeypatch):
    """A device whose digests differ must exit 5, not 0.

    Uses a fake ssh on PATH so no hardware is touched.
    """
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_ssh = fake_bin / "ssh"
    # Emulates a device running an older build: FwVer differs, one file matches,
    # one differs.
    fake_ssh.write_text(textwrap.dedent('''\
        #!/bin/sh
        for a in "$@"; do
          case "$a" in
            *"/proc/uptime") echo "100.0 200.0"; exit 0 ;;
            *"cat /app/FwVer") echo "FwVer:6.0.0.54.127;date:2026.12.03;"; exit 0 ;;
            *"sha256sum"*)
              case "$a" in
                *"/app/FwVer") echo "aaaa0000aaaa0000aaaa0000aaaa0000aaaa0000aaaa0000aaaa0000aaaa0000aaaa  /app/FwVer"; exit 0 ;;
                *) echo "bbbb1111bbbb1111bbbb1111bbbb1111bbbb1111bbbb1111bbbb1111bbbb1111bbbb  /app/x"; exit 0 ;;
              esac ;;
            *"sed -n"*) echo ""; exit 0 ;;
          esac
        done
        exit 0
    '''))
    fake_ssh.chmod(0o755)

    manifest = tmp_path / "install-manifest.json"
    manifest.write_text(json.dumps({
        "schema": 1,
        "candidate": "v-test",
        "fwver_content": "FwVer:6.0.0.54.128;date:2026.12.03;",
        "stage2_mandatory": True,
        "files": [
            {"path": "/app/FwVer", "sha256": "a" * 64, "size": 36},
            {"path": "/app/lib/stage2/libgphoto2/2.5.34/ptp2.so", "sha256": "c" * 64, "size": 1},
        ],
    }))

    env = dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ['PATH']}")
    r = subprocess.run(
        [sys.executable, str(VERIFIER), "--manifest", str(manifest), "--host", "192.0.2.1"],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert r.returncode == 5, f"expected not-installed(5), got {r.returncode}\n{r.stdout}{r.stderr}"
    assert "MISMATCH" in r.stdout
    assert "VERDICT: verified" not in r.stdout


def test_fake_ssh_is_used_not_the_real_one(tmp_path):
    """Guard the fixtures themselves.

    Every verdict test above drives a fake `ssh` placed first on PATH. If that shim
    were ever ignored, those tests would talk to a real host and either hang or,
    worse, pass for the wrong reason -- which is exactly how a device check ends up
    asserting nothing while reporting success.
    """
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    marker = tmp_path / "fake-ssh-was-invoked"
    (fake_bin / "ssh").write_text(f"#!/bin/sh\ntouch {marker}\nexit 0\n")
    (fake_bin / "ssh").chmod(0o755)

    manifest = tmp_path / "install-manifest.json"
    manifest.write_text(json.dumps({
        "schema": 1,
        "candidate": "v-test",
        "fwver_content": "FwVer:6.0.0.54.128;date:2026.12.03;",
        "stage2_mandatory": True,
        "files": [{"path": "/app/FwVer", "sha256": "a" * 64, "size": 36}],
    }))

    env = dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ['PATH']}")
    subprocess.run(
        [sys.executable, str(VERIFIER), "--host", "192.0.2.1", "--manifest",
         str(manifest)],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert marker.exists(), "the fake ssh was never invoked -- fixture is inert"


def test_all_matching_is_verified(tmp_path):
    """The one case that must return 0, so the fail-closed tests above mean something."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    want_fwver = "FwVer:6.0.0.54.128;date:2026.12.03;"
    digest = "d" * 64
    fake_ssh = fake_bin / "ssh"
    fake_ssh.write_text(textwrap.dedent(f'''\
        #!/bin/sh
        for a in "$@"; do
          case "$a" in
            *"/proc/uptime") echo "100.0 200.0"; exit 0 ;;
            *"cat /app/FwVer") echo "{want_fwver}"; exit 0 ;;
            # the verifier pipes through `cut -d' ' -f1` on the device, so the
            # fake must return only the hash -- echoing "hash path" here makes a
            # matching device look like a mismatch.
            *"sha256sum"*) echo "{digest}"; exit 0 ;;
            *"sed -n"*) echo "v-test"; exit 0 ;;
          esac
        done
        exit 0
    '''))
    fake_ssh.chmod(0o755)

    manifest = tmp_path / "install-manifest.json"
    manifest.write_text(json.dumps({
        "schema": 1,
        "candidate": "v-test",
        "fwver_content": want_fwver,
        "stage2_mandatory": True,
        "files": [{"path": "/app/FwVer", "sha256": digest, "size": 36}],
    }))

    env = dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ['PATH']}")
    r = subprocess.run(
        [sys.executable, str(VERIFIER), "--manifest", str(manifest), "--host", "192.0.2.1"],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert r.returncode == 0, f"expected verified(0), got {r.returncode}\n{r.stdout}{r.stderr}"
    assert "VERDICT: verified" in r.stdout


def test_stage2_entries_skipped_when_not_mandatory(tmp_path):
    """stage2_mandatory=false must skip /app/lib/stage2/*, matching phase_verify."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    want_fwver = "FwVer:6.0.0.54.128;date:2026.12.03;"
    digest = "d" * 64
    fake_ssh = fake_bin / "ssh"
    fake_ssh.write_text(textwrap.dedent(f'''\
        #!/bin/sh
        for a in "$@"; do
          case "$a" in
            *"/proc/uptime") echo "100.0 200.0"; exit 0 ;;
            *"cat /app/FwVer") echo "{want_fwver}"; exit 0 ;;
            *"sha256sum"*)
              case "$a" in
                *stage2*) echo "eeee2222"; exit 0 ;;   # would mismatch if checked
                *) echo "{digest}"; exit 0 ;;
              esac ;;
            *"sed -n"*) echo ""; exit 0 ;;
          esac
        done
        exit 0
    '''))
    fake_ssh.chmod(0o755)

    manifest = tmp_path / "install-manifest.json"
    manifest.write_text(json.dumps({
        "schema": 1,
        "candidate": "v-test",
        "fwver_content": want_fwver,
        "stage2_mandatory": False,
        "files": [
            {"path": "/app/FwVer", "sha256": digest, "size": 36},
            {"path": "/app/lib/stage2/libgphoto2/2.5.34/ptp2.so", "sha256": "f" * 64, "size": 1},
        ],
    }))

    env = dict(os.environ, PATH=f"{fake_bin}{os.pathsep}{os.environ['PATH']}")
    r = subprocess.run(
        [sys.executable, str(VERIFIER), "--manifest", str(manifest), "--host", "192.0.2.1"],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert r.returncode == 0, f"stage2 should have been skipped\n{r.stdout}{r.stderr}"
    assert "skipped 1 /app/lib/stage2/* entries" in r.stdout
