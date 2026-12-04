"""install_astro.sh must refresh VERSION when re-installing over an existing /app/astro.

Discovered while deploying a kit-only build onto a device that already had a kit: the
install staged cleanly (699 files verified byte-for-byte) and then died with

    [astro] VERIFY FAILED: VERSION (installed hash does not match the bundle)
    [astro] install NOT verified: 1 file(s) differ -- refusing to claim success

The cause is in the manifest-driven copy loop. The two loops above it copy a hardcoded
binary list plus *.sh, so VERSION is only ever placed by the manifest loop -- and that
loop skipped any destination that already existed. On a device with a previously
installed kit, /app/astro/VERSION therefore never changed again, while the manifest
described the new bundle. Verification compared the stale file against the new hash and
failed, on every re-install, for every release.

The consequence is not cosmetic. /app/astro/VERSION is what the device reports as its
build_id, so a re-installed device permanently claims the identity of whichever kit was
installed first -- exactly the #169 failure this repo's registry exists to prevent, and
the reason "which build is on the rig?" cannot be answered from the rig itself.

The fix compares bytes instead of merely testing existence, mirroring what
polaris-astro-sync.sh already does; that asymmetry between the two paths is called out
in install_astro.sh's own comment as the root cause of this bug class, and this loop was
the remaining half of it.

These tests drive the REAL installer (not a stub) against a temp DEST, twice, so they
execute the copy and verification paths verbatim.
"""

from pathlib import Path
import hashlib
import os
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "container/astro/ondisk/install_astro.sh"


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# install_astro.sh refuses to run if any of these is absent, so the fixture has to
# carry them or the test never reaches the copy/verify paths it exists to cover.
MANDATORY_BINARIES = (
    "polaris-solve", "polaris-solve-independent",
    "polaris-solve-independent-search", "polaris-exif-solve",
    "polaris-skysim-independent", "polaris-extract", "polaris-mount",
    "polaris-httpd", "polaris-logwatch", "polaris-match",
)


def build_kit(kit: Path, build_id: str, httpd_bytes: bytes) -> None:
    """Lay out a bundle the way build-astro-bundle.sh does, then hash it.

    VERSION is written BEFORE the manifest is generated, matching real build order:
    a stamp added after hashing would not be covered by the manifest at all.
    """
    kit.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(INSTALLER, kit / "install_astro.sh")
    (kit / "polaris-astro-boot.sh").write_text("#!/bin/sh\necho boot\n")
    for name in MANDATORY_BINARIES:
        if name == "polaris-httpd":
            continue
        (kit / name).write_bytes(f"{name}-bytes\n".encode())
    (kit / "polaris-httpd").write_bytes(httpd_bytes)
    (kit / "VERSION").write_text(
        f"build_id={build_id}\n"
        f"firmware_version=6.0.0.54.127\n"
        f"firmware_version_source=explicit\n"
        f"patcher_commit={'a' * 40}\n"
    )
    lines = []
    for path in sorted(kit.rglob("*")):
        if not path.is_file():
            continue
        lines.append(f"{sha256_of(path)}  {path.relative_to(kit)}")
    (kit / "polaris-astro.manifest").write_text("\n".join(lines) + "\n")


def run_install(kit: Path, dest: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update({
        "SRC": str(kit),
        "DEST": str(dest),
        "INDEXES": str(tmp_path / "indexes"),
        "HOOK": str(tmp_path / "network_telnetd.sh"),
        "CONF": str(tmp_path / "site.conf"),
        "PROFILE_DIR": str(tmp_path / "profiles"),
    })
    return subprocess.run(
        ["sh", str(INSTALLER)],
        text=True, capture_output=True, timeout=60, env=env, cwd=str(ROOT),
    )


def test_reinstall_over_existing_install_refreshes_version(tmp_path):
    """The regression: a second install over the same DEST must update VERSION."""
    kit_v1 = tmp_path / "kit-v1"
    build_kit(kit_v1, "astro-v1-old", b"httpd-v1\n")
    dest = tmp_path / "app-astro"

    first = run_install(kit_v1, dest, tmp_path)
    assert first.returncode == 0, f"first install failed: {first.stdout}\n{first.stderr}"
    assert "VERIFY FAILED" not in first.stderr
    assert "astro-v1-old" in (dest / "VERSION").read_text()

    # A new kit, different build_id AND different httpd bytes, staged over the same DEST.
    kit_v2 = tmp_path / "kit-v2"
    build_kit(kit_v2, "astro-v2-new", b"httpd-v2\n")

    second = run_install(kit_v2, dest, tmp_path)
    assert second.returncode == 0, (
        "re-install over an existing /app/astro must not fail verification: "
        f"{second.stdout}\n{second.stderr}"
    )
    assert "VERIFY FAILED" not in second.stderr, (
        "VERSION was left stale by the manifest copy loop -- the device would keep "
        f"reporting the previous build_id:\n{second.stderr}"
    )

    installed = (dest / "VERSION").read_text()
    assert "astro-v2-new" in installed, f"VERSION not refreshed; still says: {installed!r}"
    assert "astro-v1-old" not in installed

    # The binary has to move too, or the version stamp would describe bytes that are
    # not there -- which is precisely the mismatch this whole class of bug produces.
    assert (dest / "polaris-httpd").read_bytes() == b"httpd-v2\n"


def test_reinstall_is_idempotent_when_nothing_changed(tmp_path):
    """Re-installing an identical kit must still verify, and must not churn files."""
    kit = tmp_path / "kit"
    build_kit(kit, "astro-v1-old", b"httpd-v1\n")
    dest = tmp_path / "app-astro"

    first = run_install(kit, dest, tmp_path)
    assert first.returncode == 0, f"{first.stdout}\n{first.stderr}"
    version_mtime = (dest / "VERSION").stat().st_mtime_ns

    second = run_install(kit, dest, tmp_path)
    assert second.returncode == 0, f"{second.stdout}\n{second.stderr}"
    assert "VERIFY FAILED" not in second.stderr
    # VERSION is placed only by the manifest loop, and that loop now compares bytes
    # before copying, so an unchanged bundle leaves it untouched. (polaris-httpd is
    # NOT asserted on here: the earlier hardcoded binary loop re-copies binaries on
    # every install, which is correct -- a binary must never be left stale.)
    assert (dest / "VERSION").stat().st_mtime_ns == version_mtime, (
        "the manifest loop is rewriting byte-identical files instead of skipping them"
    )


def test_manifest_loop_preserves_exec_bits_on_refresh(tmp_path):
    """A refreshed binary must stay executable; VERSION must not become executable."""
    kit = tmp_path / "kit-v1"
    build_kit(kit, "astro-v1-old", b"httpd-v1\n")
    dest = tmp_path / "app-astro"
    assert run_install(kit, dest, tmp_path).returncode == 0

    kit_v2 = tmp_path / "kit-v2"
    build_kit(kit_v2, "astro-v2-new", b"httpd-v2\n")
    assert run_install(kit_v2, dest, tmp_path).returncode == 0

    httpd_mode = (dest / "polaris-httpd").stat().st_mode
    version_mode = (dest / "VERSION").stat().st_mode
    assert httpd_mode & 0o111, "refreshed polaris-httpd lost its executable bit"
    assert not version_mode & 0o111, "VERSION must not be made executable"
