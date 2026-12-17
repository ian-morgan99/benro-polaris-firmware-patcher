"""No hardware. Run the actual writer and a sandboxed installer shutdown."""
from pathlib import Path
import subprocess
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
ASTRO = ROOT / "container/astro"
RELEASE = ROOT / "scripts/release"


@pytest.fixture
def writer(tmp_path):
    exe = tmp_path / "polaris-logwatch"
    subprocess.run(["cc", "-O2", "-Wall", "-Werror", ASTRO / "polaris-logwatch.c",
                    "-o", exe], check=True)
    return exe


def until(predicate):
    for _ in range(150):
        if predicate():
            return
        time.sleep(.02)
    pytest.fail("recorder did not reach expected state")


def test_live_rotation_and_restart(writer, tmp_path):
    src, roll = tmp_path / "input", tmp_path / "camera-roll.log"
    src.write_text("".join(f"before {i}\n" for i in range(8001)))
    args = [writer, "--file", src, "--out", roll, "--keep-lines", "4000", "--from-start"]
    with subprocess.Popen(args) as proc:
        try:
            until(lambda: roll.exists() and roll.read_bytes().startswith(b"before 4001\n"))
            assert len(roll.read_bytes().splitlines()) == 4000
            assert subprocess.run(args, timeout=2).returncode != 0
            with src.open("a") as f:
                f.write("after rotation\n")
            until(lambda: roll.read_bytes().endswith(b"after rotation\n"))
            with src.open("a") as f:
                f.write("more\n" * 4000 + "after second rotation\n")
            until(lambda: roll.read_bytes().endswith(b"after second rotation\n"))
            assert len(roll.read_bytes().splitlines()) == 4001
        finally:
            proc.terminate()
            assert proc.wait(timeout=3) == 0
    src.write_text("restart\n")
    subprocess.run(args + ["--once"], timeout=2, check=True)
    assert roll.read_bytes().endswith(b"after second rotation\nrestart\n")


def test_output_failure_is_terminal(writer, tmp_path):
    src = tmp_path / "input"
    src.write_text("one\ntwo\n")
    args = [writer, "--file", src, "--from-start", "--once", "--out"]
    assert subprocess.run(args + ["/dev/full"], timeout=2).returncode == 1
    for n in ["0", "-1", "4000x", "99999999999999"]:
        assert subprocess.run(args + [tmp_path / "roll", "--keep-lines", n],
                              timeout=2).returncode == 2


def test_busy_and_failed_shutdown(tmp_path):
    # Substitute a fake proc tree and every side-effecting command before
    # starting a shell with a private command search path.
    proc = tmp_path / "proc"
    proc.mkdir()
    mounts = proc / "mounts"
    for pid, cmd in [(71, "/bin/sh /app/astro/camera-death-watch.sh"),
                     (72, "/app/astro/polaris-logwatch --out /app/sd/polaris-astro/camera-roll.log --keep-lines 4000"),
                     (73, "/app/astro/polaris-logwatch --match track:"),
                     (74, "/bin/sh /app/astro/wifi-watch.sh")]:
        d = proc / str(pid)
        d.mkdir()
        (d / "cmdline").write_bytes(cmd.replace(" ", "\0").encode() + b"\0")
    source = (RELEASE / "clean-sd-reboot.sh").read_text()
    source = source.replace("/proc/", "./proc/").replace("/sbin/reboot", "echo reboot")
    source = source.replace("kill -TERM", "stop_log")
    assert "/sbin/" not in source and "kill " not in source
    stub = """
stop_log() { echo "stop $1"; : > "./proc/$1/cmdline"; }
sync() { echo sync; test "$MODE" != sync_fail; }
umount() {
    echo unmount
    case "$MODE" in
        busy) return 1;;
        stuck) return 0;;
        *) : > ./proc/mounts;;
    esac
}
"""
    for cmd in ("awk", "tr"):
        (tmp_path / cmd).symlink_to("/usr/bin/" + cmd)
    for mode in ("wrong", "busy", "stuck", "sync_fail", "ok"):
        dev = "other" if mode == "wrong" else "mmcblk0p1"
        mounts.write_text(f"/dev/{dev} /app/sd vfat rw 0 0\n")
        run = subprocess.run(["/bin/sh", "-s"], input=stub + source, text=True,
                             capture_output=True, cwd=tmp_path, timeout=3,
                             env={"PATH": str(tmp_path), "MODE": mode})
        assert "stop 73" not in run.stdout
        if mode == "busy":
            assert all(f"stop {i}" in run.stdout for i in [71, 72, 74])
        if mode == "ok":
            assert run.returncode == 0, run.stderr
            assert run.stdout.endswith("sync\nunmount\nPOLARIS_SD_UNMOUNTED\nreboot\n")
        else:
            assert run.returncode != 0 and "reboot" not in run.stdout
    for installer in ("release-fwpkt.sh", "install-astro-kit.sh"):
        text = (RELEASE / installer).read_text()
        assert "clean-sd-reboot.sh" in text and "POLARIS_SD_UNMOUNTED" in text
        assert "sync; /sbin/reboot" not in text


def test_wifi_recorder_stops_on_full_disk():
    run = subprocess.run(["sh", ASTRO / "ondisk/wifi-watch.sh"],
                         env={"WIFI_WATCH_LOG": "/dev/full", "PATH": "/usr/bin:/bin"},
                         timeout=3)
    assert run.returncode != 0


def test_wifi_kernel_repeat_summary():
    script = (ASTRO / "ondisk/wifi-watch.sh").read_text()
    record = script.split('tail -n $((NOW_DMESG - PREV_DMESG)) | ', 1)[1].split(
        '        PREV_DMESG=', 1)[0]
    run = subprocess.run(["sh", "-c", 'say() { echo "$*"; }\n' + record],
                         input="FAT warning\n" * 1000 + "link lost\n", text=True,
                         capture_output=True, check=True)
    assert run.stdout.splitlines() == [
        "  dmesg: FAT warning", "  repeated 999 times", "  dmesg: link lost"]
