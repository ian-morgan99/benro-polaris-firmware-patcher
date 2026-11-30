"""K-01 / K-3 III recognition regression -- what "not recognised" actually means.

Offline-safe: no camera, no rig, no network. Runs in ~1 s. Two tests consult the
libgphoto2 fork checkout and SKIP (never silently pass) when it is not present;
set POLARIS_LIBGPHOTO2_SRC to point at it explicitly.

Why this exists
---------------
In the 2026-11-29 v121 session the K-01 and the K-3 III were both plugged into
the Polaris and neither was recognised. Plugging them straight into the PC with
the same cable (plus a USB-C to USB-A converter) got both recognised, so the
cable was ruled out. Before today nothing encoded *where* the failure actually
is, which left two wrong conclusions available to whoever looked next:

  * "the rig can't see Pentax bodies" -- false. The supervisor's vendor
    allowlist includes 0x25fb and it fingerprints every Pentax product ID we
    tested, including the K-01's mass-storage ID. Measured here in
    test_supervisor_fingerprints_every_pentax_product_id_we_have.

  * "the driver doesn't know these bodies" -- also false for the PTP modes.
    library.c carries rows for 0x0183/0x0182 (K-1 II), 0x0189 (K-3 III) and
    0x0131 (K-01 PTP).

The real boundary is the USB mode the body enumerates. On the PC the K-01 came up
as class 08 / protocol 50 -- mass storage, one interface, no PTP interface at all
-- and is driven over SCSI by camlibs/pentax (usbscsi:/dev/sg1). pgphoto on the
rig talks PTP through libgphoto2's ptp2; a body presenting only MSC has nothing
for it to bind. That is a mode/camlib boundary, not a cable fault, and these
tests pin each half of that reasoning separately so it cannot be re-inferred
wrongly.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SUPERVISOR = REPO / "container" / "ondisk" / "camera_usb_supervisor.sh"
BUILD_SCRIPT = REPO / "container" / "build_ptp2.sh"
EVIDENCE = REPO / "docs/evidence/k3iii-k01-reattached-20261129/FINDINGS.md"

LIBGP_SRC = Path(
    os.environ.get("POLARIS_LIBGPHOTO2_SRC", "/home/ian/lgp-v117-src")
)
needs_fork = pytest.mark.skipif(
    not (LIBGP_SRC / "camlibs" / "ptp2" / "library.c").is_file(),
    reason=f"libgphoto2 fork checkout not present at {LIBGP_SRC}",
)

# Pentax vendor, and the product IDs that matter for these three bodies.
PENTAX = "25fb"
K1II_PTP = "0183"      # K-1 II, PTP mode  -> the body AF worked on
K1II_MSC = "0182"      # K-1 II, mass storage mode
K3III = "0189"         # K-3 III, MTP/PTP mode
K01_PTP = "0131"       # K-01, native PTP/MTP mode
K01_MSC = "0130"       # K-01, mass storage (SCSI camlib path)


def _run_supervisor(tmp_path: Path, devices, extra_env=None, polls=2):
    """Run the shipped supervisor against a stubbed sysfs tree.

    devices is a list of (name, vendor, product, busnum, devnum).
    Returns combined stdout+stderr.
    """
    sysfs = tmp_path / "sys"
    run = tmp_path / "run"
    proc = tmp_path / "proc"
    for d in (sysfs, run, proc):
        d.mkdir(parents=True, exist_ok=True)
    for name, vendor, product, bus, dev in devices:
        node = sysfs / name
        (node / "power").mkdir(parents=True, exist_ok=True)
        (node / "idVendor").write_text(f"{vendor}\n", encoding="utf-8")
        (node / "idProduct").write_text(f"{product}\n", encoding="utf-8")
        (node / "busnum").write_text(f"{bus}\n", encoding="utf-8")
        (node / "devnum").write_text(f"{dev}\n", encoding="utf-8")
        (node / "power" / "control").write_text("auto\n", encoding="utf-8")

    env = os.environ.copy()
    env.update(
        {
            "OPENPOLARIS_USB_SYSFS": str(sysfs),
            "OPENPOLARIS_RUN_DIR": str(run),
            "OPENPOLARIS_PROC_ROOT": str(proc),
            "OPENPOLARIS_RESTART_GPHOTO": str(tmp_path / "no-restart"),
            "OPENPOLARIS_USB_POLL_SECS": "0.05",
            "OPENPOLARIS_USB_MAX_POLLS": str(polls),
            # Zero so the state report is not swallowed by the startup-grace
            # branch, which `continue`s before report_camera_state's peers.
            "OPENPOLARIS_USB_STARTUP_GRACE_POLLS": "0",
        }
    )
    env.update(extra_env or {})
    res = subprocess.run(
        ["sh", str(SUPERVISOR)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=30,
    )
    return res.stdout + res.stderr


def _identity_line(out: str) -> str:
    """The full identity block from the 'supervisor ready' line.

    fingerprint() emits one line per camera and baseline holds them all, so with
    two bodies attached the value spans several physical lines. Returning only
    the first would silently hide a body -- which is exactly the failure mode
    test_two_pentax_bodies_are_both_reported exists to catch.
    """
    lines = out.splitlines()
    for i, line in enumerate(lines):
        if "supervisor ready; identity=" in line:
            block = [line.split("identity=", 1)[1].strip()]
            for nxt in lines[i + 1 :]:
                # Continuation lines are bare fingerprints: <port>|<vid>:<pid>|<b>:<d>
                if nxt.count("|") == 2 and ":" in nxt:
                    block.append(nxt.strip())
                else:
                    break
            return "\n".join(block)
    raise AssertionError(f"no 'supervisor ready' line in:\n{out}")


# --------------------------------------------------------------------------
# 1. The rig's USB supervisor does see Pentax bodies of every product ID we
#    have attached. "Not recognised on the rig" is therefore not a detection
#    failure at this layer, and must not be recorded as one.
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "product,label",
    [
        (K1II_PTP, "K-1 II PTP mode"),
        (K1II_MSC, "K-1 II MSC mode"),
        (K3III, "K-3 III MTP mode"),
        (K01_PTP, "K-01 native PTP/MTP mode"),
        (K01_MSC, "K-01 mass storage mode"),
    ],
)
def test_supervisor_fingerprints_every_pentax_product_id_we_have(
    tmp_path, product, label
):
    out = _run_supervisor(tmp_path, [("1-1.2", PENTAX, product, "1", "40")])
    ident = _identity_line(out)
    assert f"|{PENTAX}:{product}|" in ident, (
        f"{label} ({PENTAX}:{product}) must be fingerprinted by the supervisor; "
        f"got identity={ident!r}. camera_vendor() gates on vendor only, so a "
        f"narrower match here would silently make a body 'unrecognised'."
    )


def test_supervisor_state_report_marks_pentax_bodies_usb_present(tmp_path):
    """usb_present=1 is the supervisor's own statement that it sees the body."""
    out = _run_supervisor(tmp_path, [("1-1.2", PENTAX, K01_MSC, "1", "41")])
    assert "camera-state:" in out, out
    assert "usb_present=1" in out, out


def test_supervisor_ignores_a_non_camera_vendor(tmp_path):
    """The allowlist must stay a allowlist. If it ever matched everything, the
    'the supervisor sees it' evidence above would stop meaning anything."""
    out = _run_supervisor(tmp_path, [("1-1.2", "1234", "5678", "1", "42")])
    assert _identity_line(out) == "none", out


def test_two_pentax_bodies_are_both_reported(tmp_path):
    """The v121 session had the K-3 III and the K-01 attached together. Both must
    appear; a fingerprint that collapses them would hide one body."""
    out = _run_supervisor(
        tmp_path,
        [
            ("1-4", PENTAX, K3III, "1", "5"),
            ("1-5", PENTAX, K01_MSC, "1", "6"),
        ],
    )
    ident = _identity_line(out)
    assert f"{PENTAX}:{K3III}" in ident, ident
    assert f"{PENTAX}:{K01_MSC}" in ident, ident


# --------------------------------------------------------------------------
# 2. The rig driver ships the camlibs that these bodies need. Dropping pentax
#    from the build would silently kill the only control path the K-01 has.
# --------------------------------------------------------------------------

def test_rig_build_ships_ptp2_and_pentax_camlibs():
    """POLARIS_CAMLIBS defaults to ptp2,pentax. camlibs/pentax is the SCSI path
    the K-01 is driven over; without it the K-01 has no control channel on the
    rig at all, and nothing would fail at build time to say so."""
    text = BUILD_SCRIPT.read_text(encoding="utf-8")
    default = None
    for line in text.splitlines():
        if line.startswith("POLARIS_CAMLIBS="):
            default = line
            break
    assert default, "POLARIS_CAMLIBS default assignment not found in build_ptp2.sh"
    assert "ptp2" in default and "pentax" in default, default


# --------------------------------------------------------------------------
# 3. The driver knows these bodies by USB ID. Asserted against the fork
#    checkout; SKIP (not pass) when it is absent.
# --------------------------------------------------------------------------

@needs_fork
def test_driver_table_names_each_pentax_body_we_tested():
    """Whitespace-tolerant: library.c aligns this table with tabs, and a
    re-indent must not read as 'the driver forgot this body'."""
    import re

    text = (LIBGP_SRC / "camlibs" / "ptp2" / "library.c").read_text(
        encoding="utf-8", errors="replace"
    )

    def row(name, pid):
        pat = re.escape(name) + r'"\s*,\s*0x25fb,\s*0x' + re.escape(pid)
        return re.search(pat, text) is not None

    for name, pid, label in (
        ("Pentax:K-1 Mark II (PTP mode)", "0183", "K-1 II PTP"),
        ("Pentax:K-1 Mark II (MSC mode, USB id 0182)", "0182", "K-1 II MSC (#179)"),
        ("Pentax:K-3 Mark III (MTP mode)", "0189", "K-3 III"),
        ("Pentax:K-01 (PTP Mode)", "0131", "K-01 PTP"),
    ):
        assert row(name, pid), f"driver table lost the {label} entry: {name} 0x{pid}"


@needs_fork
def test_k01_msc_id_is_documented_as_the_scsi_path():
    """0x0130 is shared with the 645D and is the ID camlibs/pentax claims for
    MSC/SCSI. If that comment is deleted, the next reader will 'fix' the K-01 by
    adding a ptp2 row for it -- which cannot work, because an MSC-only body
    exposes no PTP interface."""
    text = (LIBGP_SRC / "camlibs" / "ptp2" / "library.c").read_text(
        encoding="utf-8", errors="replace"
    )
    assert "0x0130/0x0131" in text, "the K-01 MSC/PTP PID pair must stay documented"
    assert "SCSI camlib" in text or "usbscsi" in text


@needs_fork
def test_k1ii_resolves_from_both_ptp_and_msc_ids():
    """Issue #179: a K-1 II presenting 0x0182 matched nothing and the host fell
    back to hardcoded K-3 III abilities -- the wrong model with no diagnostic."""
    text = (LIBGP_SRC / "camlibs" / "ptp2" / "pentax-utils.c").read_text(
        encoding="utf-8", errors="replace"
    )
    assert "(usb_product == 0x0183) || (usb_product == 0x0182)" in text, (
        "pentax_lookup_model must accept both K-1 II product IDs (#179)"
    )


# --------------------------------------------------------------------------
# 4. The session record itself: cable ruled out, PC-side recognition proven.
# --------------------------------------------------------------------------

def test_cable_is_recorded_as_ruled_out():
    """The same cable recognised both bodies on the PC immediately after the rig
    failed to recognise them. That is the single most useful negative result in
    this investigation and it must not be lost."""
    assert EVIDENCE.is_file(), f"evidence file missing: {EVIDENCE}"
    text = EVIDENCE.read_text(encoding="utf-8", errors="replace")
    assert "25fb:0189" in text and "25fb:0130" in text, (
        "the PC-side lsusb record for both bodies must stay in the evidence"
    )


def test_k01_scsi_channel_is_recorded_as_working_on_pc():
    """The K-01 is reachable on the PC over usbscsi:/dev/sg1. This is what makes
    'not recognised on the rig' a layer problem rather than a device fault."""
    text = EVIDENCE.read_text(encoding="utf-8", errors="replace")
    assert "usbscsi:/dev/sg1" in text, text[:400]
    assert "Pentax K01" in text
