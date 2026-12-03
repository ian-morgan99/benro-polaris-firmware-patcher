"""Issue #398: the supported install path must be emitted by every builder and the
deprecated zip-only installers must refuse to run.

On 2026-12-03, deploying astro-v126-af-attribution-20261203, the install was
improvised by hand instead of going through scripts/release/release-fwpkt.sh. The
deploy succeeded in the end, but only after time was wasted investigating SD-card
staging and a nested-zip layout that the supported path already handles.

docs/FIRMWARE-INSTALL-PROCESS.md declares release-fwpkt.sh "binding for every agent
and every release" and claims "every build now prints the exact install command for
the candidate it just produced". That was true of build-release-candidate.sh and
false of build-astro-candidate.sh, which had zero references to the installer. The
one builder used for astro candidates was the one place the rule was not enforced,
so an operator reading its output had nothing pointing at the supported path.

The same document already exists because #58 -- zip-only staging that installs
nothing while the device boots normally and looks fine -- had bitten repeatedly.
"Deprecated" written in a comment did not stop attempt-fwpkt-install.sh and
o-v17a-autonomous-install.sh from being executable, and both stage the zip only.

These tests are offline-safe: they read script text and run the deprecated
installers with no device present. The refusal must happen before any network or
device side effect, which is exactly what makes running them safe here.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
INSTALLER = "scripts/release/release-fwpkt.sh"


def _builders() -> list[Path]:
    """Every script that produces an installable candidate."""
    return sorted(SCRIPTS.glob("build-*candidate*.sh"))


@pytest.mark.parametrize("builder", _builders(), ids=lambda p: p.name)
def test_builder_emits_canonical_install_command(builder: Path) -> None:
    """A builder that does not name the installer lets install become tribal knowledge.

    Asserting on both the printed command and the machine-readable install-status.txt
    field: the prose alone was what build-release-candidate.sh had, and prose is what
    an operator skims past under time pressure.
    """
    text = builder.read_text()
    assert INSTALLER in text, (
        f"{builder.name} never references {INSTALLER}. "
        "docs/FIRMWARE-INSTALL-PROCESS.md makes it the only supported install path; "
        "a builder that omits it invites a hand-assembled deploy (#398)."
    )
    assert re.search(r"install_command=\S*release-fwpkt\.sh", text), (
        f"{builder.name} must write install_command=<...release-fwpkt.sh ...> into "
        "install-status.txt so the next step is machine-readable, not prose."
    )


@pytest.mark.parametrize(
    "script",
    [
        SCRIPTS / "attempt-fwpkt-install.sh",
        SCRIPTS / "o-v17a-autonomous-install.sh",
    ],
    ids=lambda p: p.name,
)
def test_deprecated_zip_only_installer_refuses(script: Path) -> None:
    """The deprecated installers stage FwPkt.zip only, which the watcher ignores (#58).

    They must exit non-zero before touching Bluetooth/SSH/the device. If this starts
    passing by returning 0, someone removed the guard and re-opened the #58 failure
    mode: a device that looks installed and is not.
    """
    if not script.exists():
        pytest.skip(f"{script.name} has been deleted -- guard no longer needed")
    proc = subprocess.run(
        [str(script)],
        capture_output=True,
        text=True,
        timeout=30,
        env={"PATH": "/usr/bin:/bin", "HOME": str(REPO)},
    )
    assert proc.returncode != 0, (
        f"{script.name} ran without refusing. It stages FwPkt.zip only; the on-boot "
        "watcher consumes the extracted /app/sd/FwPkt/ tree, so it installs nothing "
        "while reporting success (#58)."
    )
    assert "release-fwpkt.sh" in proc.stderr, (
        f"{script.name} must point the operator at {INSTALLER} when refusing."
    )


def test_deprecated_guard_runs_before_side_effects() -> None:
    """The refusal must precede any variable that implies device work.

    A guard placed after GIMBAL_HOST/GIMBAL_PORT assignment would still be fine, but
    one placed after a tcp_open()/ssh call would have already contacted the device by
    the time it complained. Pin the ordering structurally rather than by line number.
    """
    for script in (
        SCRIPTS / "attempt-fwpkt-install.sh",
        SCRIPTS / "o-v17a-autonomous-install.sh",
    ):
        if not script.exists():
            continue
        lines = script.read_text().splitlines()
        guard = next(
            (i for i, ln in enumerate(lines) if "ALLOW_DEPRECATED_INSTALLER" in ln),
            None,
        )
        assert guard is not None, f"{script.name} lost its ALLOW_DEPRECATED_INSTALLER guard"
        first_action = next(
            (
                i
                for i, ln in enumerate(lines)
                if re.match(r"\s*(ssh|tcp_open|nc|curl)\b", ln)
            ),
            None,
        )
        assert first_action is None or guard < first_action, (
            f"{script.name}: guard at line {guard + 1} runs after the first network "
            f"call at line {first_action + 1}; the refusal must precede device contact."
        )
