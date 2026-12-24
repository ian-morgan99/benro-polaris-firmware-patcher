#!/usr/bin/env python3
"""The post-reboot "cannot prove the flash ran" abort must say what it left behind.

Offline. Extracts the shipped abort block from release-fwpkt.sh with awk and runs
it under real bash, so the assertions are against the code we actually ship rather
than a copy of its logic. No device, no network.

Why this exists: on 2026-12-23 installing v138, release-fwpkt.sh staged the FwPkt/
tree, verified the firmwareInfo MD5s on the device, unmounted the SD cleanly and
rebooted. The device did not return inside --max-wait (default 900s), so the uptime
read failed and the script hit:

    ERROR: cannot read uptime after reboot - cannot prove the flash ran.
    exit 5

Failing closed there is correct. What was wrong is that it stopped talking. A reboot
had already been sent, so the flash may well have landed -- and if it did, appfs was
replaced, which deletes /app/astro and the boot hook at /app/network_telnetd.sh.
Because the script exits before phase [7/7], nothing restored them. The device then
serves :80 forever with no :8090 and no wifi autojoin: it looks like a hung device
rather than a half-finished install, and FwVer cannot be read to tell which it is
until ssh comes back. The rig sat in that state for ~19h until a physical power
cycle, and the log gave no hint of either the cause or the recovery.

These tests pin both halves, because a message that only satisfies one is not a fix:

  * it must still exit 5 -- the gate stays fail-closed;
  * it must name the consequence (astro kit + boot hook gone, :8090 never returns);
  * it must tell the operator to read FwVer rather than blindly re-flash;
  * with a kit-bearing candidate it must print the exact phase-[7/7] command that
    this abort skipped;
  * without a kit (or with --no-kit) it must NOT print that command, because telling
    someone to install a kit that is not in the candidate sends them down a dead end.
"""

from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "scripts" / "release" / "release-fwpkt.sh"

# The abort block, from its guard to the `fi` that closes THAT guard. Depth is
# counted rather than assumed, because the block contains a nested `if ... fi` for
# the kit check and stopping at the first `fi` yields unbalanced bash.
AWK_EXTRACT = r"""
/^ *if \[ -z "\$UPTIME_AFTER" \]; then$/ { grab = 1; depth = 0 }
grab {
  print
  if ($0 ~ /^[ 	]*(if|for|while|case)[ 	]/) depth++
  if ($0 ~ /^[ 	]*fi([ 	]|$)/)    depth--
  if (depth == 0) exit
}
"""


def extract_block() -> str:
    """Pull the shipped abort block out of release-fwpkt.sh verbatim."""
    src = RELEASE.read_text()
    proc = subprocess.run(["awk", AWK_EXTRACT], input=src, capture_output=True, text=True)
    assert proc.returncode == 0, f"awk failed: {proc.stderr}"
    block = proc.stdout
    if "cannot read uptime after reboot" not in block:
        raise AssertionError(
            "could not extract the post-reboot abort block from release-fwpkt.sh; "
            "the guard or its wording changed and this test must be updated to match"
        )
    if "exit 5" not in block:
        raise AssertionError(
            "extracted block does not contain 'exit 5'; extraction stopped early, "
            "so the assertions below would run against a truncated fragment"
        )
    return block


def run_block(block: str, *, install_kit: str, kit_dir_exists: bool) -> subprocess.CompletedProcess:
    """Run the extracted block under bash with the variables it reads already set."""
    with tempfile.TemporaryDirectory() as td:
        build = Path(td) / "candidate"
        if kit_dir_exists:
            (build / "astro-bundle" / "COPY-TO-SD-CARD-ROOT" / "polaris-astro").mkdir(parents=True)
        else:
            build.mkdir()
        script = f"""
set -euo pipefail
ROOT={td!r}
BUILD_DIR={str(build)!r}
HOST=192.168.0.1
SSH_USER=root
SSH_CONNECT_TIMEOUT=25
MAX_WAIT=900
INSTALL_KIT={install_kit}
UPTIME_BEFORE=51454
UPTIME_AFTER=""
{block}
"""
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True)


class AbortStillFailsClosed(unittest.TestCase):
    def test_exits_five(self):
        """The fix must not soften the gate: no uptime proof still means exit 5."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        self.assertEqual(proc.returncode, 5, proc.stdout + proc.stderr)

    def test_keeps_the_original_error_line(self):
        """Operators grep for this string; it must survive the fix."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        self.assertIn("cannot read uptime after reboot", proc.stderr)


class NamesTheConsequence(unittest.TestCase):
    def test_says_the_boot_hook_is_gone(self):
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        err = proc.stderr
        self.assertIn("/app/astro", err)
        self.assertIn("network_telnetd.sh", err)

    def test_says_8090_will_not_come_back(self):
        """The visible symptom is :8090 never coming up; the message must say so."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        self.assertIn("8090", proc.stderr)

    def test_does_not_claim_the_device_serves_80(self):
        """docs/ISSUE-WBS-2026-11-14.md section 1.1 records that with the AP down,
        192.168.0.1:80 can be answered by an entirely different device -- a Hitron
        router admin page, on this very host's subnet. Nothing in this repo treats :80
        as head evidence; install-astro-kit.sh gates on :8090 alone. An earlier version
        of this message asserted 'the device will serve :80', which is both unverified
        and exactly the misdiagnosis that section warns about."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        self.assertNotIn("serve :80", proc.stderr)
        self.assertNotIn("serves :80", proc.stderr)

    def test_warns_against_reading_80_as_head_evidence(self):
        """The operator must be told the collision exists, not just left to find it."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        err = proc.stderr
        self.assertIn(":80", err)
        self.assertIn("ISSUE-WBS-2026-11-14", err)

    def test_does_not_claim_the_flash_failed(self):
        """We cannot prove either outcome. Asserting failure would send the operator
        to re-flash a device that may already be correctly flashed."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        self.assertIn("may have succeeded", proc.stderr)


class GivesRecovery(unittest.TestCase):
    def test_tells_operator_to_read_fwver_first(self):
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        err = proc.stderr
        self.assertIn("/app/FwVer", err)
        self.assertIn("do not re-flash first", err)

    def test_prints_the_skipped_phase_7_command(self):
        """The kit install this abort skipped has to be handed over ready to paste."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        err = proc.stderr
        self.assertIn("install-astro-kit.sh", err)
        self.assertIn("--no-indexes --reboot", err)

    def test_mentions_the_wait_budget_that_caused_it(self):
        """The default 900s is what timed out; the operator needs to know it can be
        raised, or the next attempt lands in the same half-installed state."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=True)
        self.assertIn("--max-wait", proc.stderr)


class NoKitCandidate(unittest.TestCase):
    def test_does_not_invent_a_kit_install(self):
        """With --no-kit the operator must not be told to install a kit the run was
        explicitly asked to skip."""
        proc = run_block(extract_block(), install_kit="0", kit_dir_exists=True)
        self.assertEqual(proc.returncode, 5, proc.stdout + proc.stderr)
        self.assertNotIn("install-astro-kit.sh", proc.stderr)

    def test_does_not_invent_a_path_that_is_not_there(self):
        """A firmware-only candidate has no astro-bundle; printing a command pointing
        at it would fail confusingly when pasted."""
        proc = run_block(extract_block(), install_kit="1", kit_dir_exists=False)
        self.assertEqual(proc.returncode, 5, proc.stdout + proc.stderr)
        self.assertNotIn("install-astro-kit.sh", proc.stderr)


class BlockIsWellFormed(unittest.TestCase):
    def test_redirects_to_stderr(self):
        """Every added line must go to stderr like the original, or a caller that
        captures stdout cleanly will lose the recovery instructions."""
        block = extract_block()
        echoes = [ln for ln in block.splitlines() if ln.strip().startswith("echo ")]
        self.assertGreater(len(echoes), 1, "expected the fix to add guidance lines")
        missing = [ln for ln in echoes if ">&2" not in ln]
        self.assertEqual([], missing, "these echo lines are not redirected to stderr")

    def test_script_still_parses(self):
        proc = subprocess.run(["bash", "-n", str(RELEASE)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_extracted_block_is_balanced_bash(self):
        """Guards the extractor itself. A fragment that does not parse would make
        every other assertion here test nothing but a bash syntax error."""
        with tempfile.NamedTemporaryFile("w", suffix=".sh") as fh:
            fh.write("set -euo pipefail\n")
            fh.write(extract_block())
            fh.flush()
            proc = subprocess.run(["bash", "-n", fh.name], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
