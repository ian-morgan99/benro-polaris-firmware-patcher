#!/usr/bin/env python3
"""#393: release-fwpkt.sh must not abort before it can install the astro kit.

Offline. Runs the shipped verify-installed-build.sh under real bash with a stub
`ssh` on PATH, so the assertions are against the script we actually ship rather
than a copy of its logic. No device, no network.

The bug: release-fwpkt.sh verifies identity in phase 6 and installs the astro kit
in phase 7, under `set -euo pipefail`. The kit stamp lives on the SD card, which
survives a flash, so on a fresh flash of any kit-bearing candidate phase 6 compares
the new firmware against the *previous* candidate's kit, exits nonzero, and phase 7
is never reached. Observed on 2026-11-29 installing v121:

    Phase 6 identity check | FAILED -- kit build_id:
      expected='astro-v121-companion-reporting-complete-20261128'
      actual='astro-v119-build-20261127'

The fix adds --defer-kit-check, which suppresses only the kit comparison. These
tests pin both halves of what that must mean, because a flag that merely silences
the whole verifier would turn a hard gate into a no-op:

  * with the flag, a stale kit must NOT fail the run;
  * with the flag, a firmware/driver mismatch must STILL fail the run;
  * without the flag, a stale kit must still fail (the default stays strict);
  * without the flag, a matching kit passes.

Also pins that release-fwpkt.sh re-verifies after installing the kit, so deferring
cannot silently leave the kit unverified for the whole release.
"""

from pathlib import Path
import os
import stat
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "scripts" / "verify-installed-build.sh"
RELEASE = ROOT / "scripts" / "release" / "release-fwpkt.sh"

CAND_BUILD_ID = "astro-v121-companion-reporting-complete-20261128"
STALE_KIT_ID = "astro-v119-build-20261127"
GOOD_KIT_ID = CAND_BUILD_ID
FWVER = "6.0.0.54.121"


def _provenance(build_id: str, commit: str) -> str:
    return (f"build_id={build_id}\n"
            f"patcher_commit={commit}\n"
            f"git_commit={commit}\n"
            f"display_fwver={FWVER}\n")


def _make_candidate(root: Path, kit_build_id: str | None) -> Path:
    build = root / "candidate"
    (build / "FwPkt").mkdir(parents=True)
    (build / "build-source-provenance.txt").write_text(_provenance(CAND_BUILD_ID, "a" * 40))
    (build / "FwPkt" / "firmwareInfo").write_text("x\n")
    (build / "FwPkt" / "FwVer").write_text(f"FwVer:{FWVER};date:2026.11.29;\n")
    if kit_build_id is not None:
        kit = build / "astro-bundle" / "COPY-TO-SD-CARD-ROOT" / "polaris-astro"
        kit.mkdir(parents=True)
        (kit / "VERSION").write_text(f"build_id={kit_build_id}\n")
    return build


def _stub_ssh(root: Path, *, device_build_id: str, device_fwver: str,
              device_kit_id: str | None) -> Path:
    """Stand in for ssh by answering the three reads the wrapper performs."""
    bin_dir = root / "bin"
    bin_dir.mkdir()
    kit_block = (f'if [ "$1" = "test" ]; then exit 0; fi\n'
                 f'echo "build_id={device_kit_id}"\n') if device_kit_id else \
                'if [ "$1" = "test" ]; then exit 1; fi\n'
    script = f"""#!/usr/bin/env bash
case "$*" in
  *polestar_app*)            exit 0 ;;
  *openpolaris-libgphoto2*)  cat <<'EOF'
{_provenance(device_build_id, "a" * 40)}EOF
    ;;
  *FwVer*)                   echo "FwVer:{device_fwver};date:2026.11.29;" ;;
  *polaris-astro/VERSION*)   {kit_block} ;;
esac
exit 0
"""
    ssh = bin_dir / "ssh"
    ssh.write_text(script)
    ssh.chmod(ssh.stat().st_mode | stat.S_IEXEC)
    return bin_dir


def run_wrapper(build: Path, bin_dir: Path, extra: list[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}")
    return subprocess.run(
        ["bash", str(WRAPPER), str(build), "--host", "192.0.2.1", "--ssh-user", "root", *extra],
        capture_output=True, text=True, env=env, timeout=60)


class DeferKitCheck(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_stale_kit_fails_by_default(self):
        """The default path must stay strict -- the flag may not weaken it."""
        build = _make_candidate(self.root, STALE_KIT_ID)
        bin_dir = _stub_ssh(self.root, device_build_id=CAND_BUILD_ID,
                            device_fwver=FWVER, device_kit_id="astro-v999-old")
        res = run_wrapper(build, bin_dir, [])
        self.assertNotEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("kit build_id", res.stdout + res.stderr)

    def test_matching_kit_passes_by_default(self):
        build = _make_candidate(self.root, GOOD_KIT_ID)
        bin_dir = _stub_ssh(self.root, device_build_id=CAND_BUILD_ID,
                            device_fwver=FWVER, device_kit_id=GOOD_KIT_ID)
        res = run_wrapper(build, bin_dir, [])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_defer_ignores_a_stale_kit(self):
        """This is the #393 abort: new firmware, previous candidate's kit."""
        build = _make_candidate(self.root, GOOD_KIT_ID)
        bin_dir = _stub_ssh(self.root, device_build_id=CAND_BUILD_ID,
                            device_fwver=FWVER, device_kit_id=STALE_KIT_ID)
        res = run_wrapper(build, bin_dir, ["--defer-kit-check"])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("--defer-kit-check", res.stdout)

    def test_defer_does_not_disable_firmware_checks(self):
        """The narrower half: deferring the kit must not silence identity."""
        build = _make_candidate(self.root, GOOD_KIT_ID)
        bin_dir = _stub_ssh(self.root, device_build_id="astro-v999-other",
                            device_fwver="6.0.0.54.999", device_kit_id=STALE_KIT_ID)
        res = run_wrapper(build, bin_dir, ["--defer-kit-check"])
        self.assertNotEqual(res.returncode, 0, res.stdout + res.stderr)
        out = res.stdout + res.stderr
        # Identity failures are reported as indented "  <key>: expected=... actual=..."
        # lines. Assert on those, not on bare substrings: the wrapper's own NOTE
        # mentions the kit build_id while explaining what it skipped.
        error_lines = [ln.strip() for ln in out.splitlines()
                       if ln.startswith("  ") and "expected=" in ln]
        self.assertTrue(any(ln.startswith("build_id:") for ln in error_lines), out)
        self.assertTrue(any(ln.startswith("display_fwver:") for ln in error_lines), out)
        self.assertFalse(any(ln.startswith("kit build_id:") for ln in error_lines),
                         "deferral must skip only the kit comparison")

    def test_defer_tolerates_absent_device_kit(self):
        """Right after a flash the kit may be gone entirely; phase 6 must proceed."""
        build = _make_candidate(self.root, GOOD_KIT_ID)
        bin_dir = _stub_ssh(self.root, device_build_id=CAND_BUILD_ID,
                            device_fwver=FWVER, device_kit_id=None)
        res = run_wrapper(build, bin_dir, ["--defer-kit-check"])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


class ReleaseScriptOrdering(unittest.TestCase):
    """The deferral is only safe if the kit is verified again after install."""

    def test_phase6_defers_and_phase7_reverifies(self):
        text = RELEASE.read_text()
        phase6 = text.index("[6/6] Confirming install")
        phase7 = text.index("[7/7] Installing the astro kit")
        self.assertIn("--defer-kit-check", text[phase6:phase7])

        after_install = text[phase7:]
        self.assertIn("Re-verifying identity now that the kit is installed", after_install)
        # The close-out must be a full verify: no deferral flag on it.
        closeout = after_install.index("Re-verifying identity")
        self.assertNotIn("--defer-kit-check", after_install[closeout:])

    def test_scripts_parse(self):
        for script in (WRAPPER, RELEASE):
            subprocess.run(["bash", "-n", str(script)], check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
