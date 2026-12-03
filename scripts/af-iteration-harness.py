#!/usr/bin/env python3
"""Repeat AF enable/disable iterations against a live Polaris head, capturing the
Clog and Mlog bytes that each iteration produced.

Why this exists (measured, not assumed):

  * pgphoto's updateCameraAutoFocus() returns ret:-1 for enable:1 on every attempt
    observed in docs/evidence/webui-af-test-20261202 (4/4), while enable:0 returns
    ret:0 every time (5/5). The asymmetry is the whole defect and no prior harness
    recorded the log bytes around it.

  * The decompiled function (pr-publish/pgphoto-re/decompiled/per-function/
    updateCameraAutoFocus_102fa0.c) has exactly four ways to produce a return value:
      waitCameraIdle(500) == -1        -> ret = -1, and it puts("--- waitCameraIdle busy  ")
      _find_widget_by_name != 0        -> ret = that code
      gp_widget_get_readonly -> ro==1  -> ret = -1
      gp_camera_set_config(...)        -> ret = whatever libgphoto2 returns
    The widget name on the non-Sony branch is .rodata 0x29c7ec, which was extracted
    from pgphoto.stage2ondisk and is literally "autofocusdrive". The live widget dump
    in that same Clog shows /main/actions/autofocusdrive Readonly:0 Type:TOGGLE, so
    the lookup and the readonly gate are both ruled out. That leaves waitCameraIdle
    and gp_camera_set_config, and "--- waitCameraIdle busy" appears 0 times in either
    log -- so the idle gate is ruled out too by absence of its own print.

  * What cannot be resolved from those logs is WHICH libgphoto2 return value became
    -1, because pgphoto wires gp_context_status into Clog but not gp_context_error:
    "Pentax manual focus drive (old): value=..." appears 319 times while every
    gp_context_error string ("failed with response 0x", "was not set (0x",
    "currently read-only") appears 0 times. AF's own gate messages are gp_context_error,
    so AF is silent in Clog by construction. This harness therefore records the raw
    deltas rather than trusting markers that cannot be emitted.

What it does per iteration:
  1. record byte length of /app/Clog.txt and /app/Mlog.txt (offsets, not copies)
  2. send opcode 262 with mod:0 (AF) and wait for the code-262 reply; record ret
  3. send opcode 262 with mod:1 (MF) and wait; record ret
  4. pull only the appended bytes of both logs into the bundle
  5. score: af_ret, mf_ret, whether "waitCameraIdle busy" appeared in THIS delta,
     whether any admission refusal landed inside the AF window

Every iteration needs a control that proves the session is alive while AF fails, but
that control must not move anything: this runs unattended. Opcode 262 mod:1 (MF) was
the obvious choice because it returns ret:0 on the same session where AF returns -1,
but reading updateCameraManualFocus_1032fc.c shows it issues ptp_pentax_focus_control
with a fixed amount and direction -- one real lens movement per call. Racking a lens
hundreds of times unattended is not acceptable, so the control leg is opcode 268, a
shutter-list read: it returns ret:0 on a healthy session and touches no optics.

Safety: opcode 262 mod:0 issues one Pentax InitiateCapture with focus_mode=1, which
is an AF drive, not a shutter release -- it does not create a file. No exposure is
requested and no Bulb path is touched.

Usage:
    af-iteration-harness.py --iterations 10
    af-iteration-harness.py --iterations 3 --outdir /tmp/af-iters
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shlex
import socket
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
import importlib.util  # noqa: E402

# canary-probe.py has a hyphen so it is not importable by name; load it by path.
_spec = importlib.util.spec_from_file_location(
    "canary_probe", os.path.join(REPO, "scripts", "canary-probe.py"))
cp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cp)

DEFAULT_HOST = "192.168.0.1"
SSH_HOST = "root@192.168.0.1"
PORT = 9090
OP_SET_FOCUS = 262          # SP_SET_FOCUS, mod:0 AF / mod:1 MF
OP_SHUTTER_LIST = 268       # pure read, moves nothing -- the control leg
DEVICE_CLOG = "/app/Clog.txt"
DEVICE_MLOG = "/app/Mlog.txt"

# Strings that must be searched in the per-iteration delta, never the whole file.
AF_ENABLE_LINE = "updateCameraAutoFocus 1"
AF_RESULT_LINE = "updateCameraAutoFocus enable:1"
# The line ptp2.so prints from inside libgphoto2's Pentax drive path. This is the
# only marker that proves AF left pgphoto and reached the camera driver at all.
# Added after real-world testing on v126 (#400): an iteration can return ret:0 and
# log nothing here, because a gate refusal returns -1 to waitCameraIdle before
# libgphoto2 is entered -- and in that same session pgphoto still answered, so
# acceptance proved nothing. See docs/evidence/rig-install-v126-20261203/logs-realworld.
AF_DRIVE_LINE = "Pentax autofocus drive"
SHUTTER_LIST_LINE = "get_current_shutter"
IDLE_BUSY_LINE = "--- waitCameraIdle busy"
ADMISSION_LINE = "camera admission refused"
AF_GATE_MESSAGE = "requires the body to be in an AF mode"

# Decoded from container/stage2_ondisk_table_diag.h and pr-publish/pgphoto-re/
# decompiled/gpmanager-addrs.txt, then confirmed against a live refusal line:
#   site=102ff0 kind=0 owner_site=100540 last_owner_kind=2
# 0x102ff0 = updateCameraAutoFocus (gpManager.c:3635, CONTROL)
# 0x100540 = STAGE2_CONFIG_WAIT_RETURN (getCameraConfig's waitCameraIdle return)
# kind / last_owner_kind index enum stage2_camera_operation:
#   0=CONTROL 1=PREVIEW 2=CONFIG 3=SET
# So the observed line reads: AF's own claim was refused because a CONFIG lease was
# held. A refusal returns -1 to pgphoto's waitCameraIdle, and updateCameraAutoFocus
# turns exactly that into ret:-1 without ever reaching libgphoto2.
AF_REFUSE_SITE = "site=102ff0"
CONFIG_OWNER_SITE = "owner_site=100540"


def verdict_exit_code(tally: dict[str, int], total: int,
                      drives: list[int] | None = None) -> tuple[int, str]:
    """Exit status for a whole run (#400).

    This used to return 0 unconditionally, so a run in which every iteration failed still
    exited 0 and any caller checking $? saw success -- the same class of bug the prerelease
    gate already records for the python suite. Only PASS counts as success. BLOCKED is
    inconclusive, not a pass, and must not read as one to a script looking only at the exit
    status.

    drives is the per-iteration camlib drive-line count. It is needed because the tally
    alone cannot say which half of the path failed: FAIL_AF_ONLY covers both "the gate
    refused the claim so libgphoto2 was never called" and "libgphoto2 drove the camera and
    the body rejected the command", and those need entirely different fixes. Reporting the
    former when the latter happened sends the reader to the admission gate. Measured on
    v127: 5 of 6 iterations logged 'Pentax autofocus drive' with zero gate refusals, and
    all six still failed because the body answered PTP_RC_StoreFull (#405). The old text
    described that run as never reaching the camlib.
    """
    passed = tally.get("PASS", 0)
    if passed == 0:
        if drives is None:
            # FAIL_AF_NOT_DRIVEN is only returned when af_ret==0 and drives==0, so for that
            # status the tally alone does establish that libgphoto2 was never reached. Any
            # other status without counts cannot be attributed either way, and guessing
            # would repeat the mistake this branch exists to fix.
            if tally.get("FAIL_AF_NOT_DRIVEN") == total - tally.get("BLOCKED", 0):
                return 1, "FAIL (no iteration reached the camlib)"
            return 1, "FAIL (no iteration completed; camlib reach unknown -- pass drive counts)"
        reached = sum(1 for d in drives if d > 0)
        if reached:
            return 1, (f"FAIL (AF reached the camlib in {reached}/{total} iteration(s), "
                       f"{sum(drives)} marker line(s) total, but no iteration completed; "
                       f"check af_ret and the Clog delta -- this is downstream of the "
                       f"admission gate, not a gate failure)")
        return 1, "FAIL (no iteration reached the camlib)"
    if passed < total:
        return 1, f"PARTIAL ({passed}/{total} driven)"
    return 0, f"PASS ({passed}/{total} accepted and driven)"


def classify_iteration(af_ret: str | None, ctl_ret: str | None, drives: int,
                       refusals: int = 0, af_site_refusals: int = 0,
                       config_owner_refusals: int = 0) -> tuple[str, str]:
    """Decide one iteration's status. Pure, so it is testable without a camera (#400).

    drives is the number of AF_DRIVE_LINE occurrences in the iteration's Clog delta --
    the only evidence that AF left pgphoto and reached libgphoto2's Pentax drive path.
    ret:0 on its own means pgphoto accepted the request, which it does even when our
    gate refuses the claim and the camera is never touched. Real-world testing on v126
    produced ret:0 with drives=0 while AF was completely dead, and the previous inline
    logic reported PASS for it.
    """
    if af_ret is None or ctl_ret is None:
        return "BLOCKED", "no reply frame for AF or control leg"
    if af_ret == "0" and drives == 0:
        return "FAIL_AF_NOT_DRIVEN", (
            f"AF accepted (ret=0) but libgphoto2 logged no '{AF_DRIVE_LINE}' line in the "
            f"delta -- pgphoto answered without driving the camera. "
            f"gate_refusals={refusals} af_site_refusals={af_site_refusals} "
            f"config_owner_refusals={config_owner_refusals}"
        )
    if af_ret == "0":
        return "PASS", (f"AF accepted and driven this iteration "
                        f"(ret=0, {drives} camlib drive line(s), control ret={ctl_ret})")
    if ctl_ret == "0":
        return "FAIL_AF_ONLY", (f"AF ret={af_ret} while shutter-list control ret=0 on the "
                                "same session -- session is healthy, failure is AF-specific")
    return "FAIL_BOTH", f"AF ret={af_ret} and control ret={ctl_ret}; control failed too"


def stamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def ssh_run(cmd: str, timeout: int = 30) -> tuple[int, str]:
    full = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", SSH_HOST, cmd]
    try:
        p = subprocess.run(full, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "ssh timed out"


def log_snapshot(path: str, timeout: int = 60) -> tuple[int, str]:
    """Return (size_bytes, full_text) for a device log.

    Byte-offset deltas were the first attempt here and they are wrong: /app/Clog.txt
    is truncated by the daemon itself. Observed directly -- size was 151496 at the
    start of an iteration and 0 at 02:45:09 shortly afterwards, with no rotated
    sibling left behind. A tail -c +N against a file that has been truncated returns
    nothing, so every AF line in the window is silently lost and the harness reports
    an empty delta that reads like "the camera said nothing". Snapshotting the whole
    file costs a few kilobytes and cannot lose the window.
    """
    rc, out = ssh_run(f"cat {shlex.quote(path)} 2>/dev/null", timeout=timeout)
    size_rc, size_out = ssh_run(
        f"stat -c %s {shlex.quote(path)} 2>/dev/null || echo -1", timeout=20)
    try:
        size = int(size_out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        size = -1
    return size, out


def log_delta(before: tuple[int, str], after: tuple[int, str]) -> tuple[str, bool]:
    """Return (delta_text, truncated).

    If the file shrank, it was truncated mid-iteration: the whole post-snapshot is
    then new content and the pre-truncation tail is gone. Report that rather than
    pretending the delta is complete.
    """
    b_size, b_text = before
    a_size, a_text = after
    if a_size < b_size:
        return a_text, True
    if a_text.startswith(b_text):
        return a_text[len(b_text):], False
    # Lines were dropped from the front without the size shrinking (in-place trim).
    blines = b_text.splitlines()
    alines = a_text.splitlines()
    if blines and alines:
        try:
            idx = alines.index(blines[-1])
            return "\n".join(alines[idx + 1:]), False
        except ValueError:
            pass
    return a_text, True


def connect(host: str, port: int, timeout: float = 10.0) -> cp.Polaris:
    return cp.Polaris(host, port, None, timeout)


def focus_roundtrip(p: cp.Polaris, mod: int, timeout: float = 12.0) -> dict:
    """Send SP_SET_FOCUS and return the reply fields. mod:0 AF, mod:1 MF."""
    payload = f"mod:{mod};f:0;"
    sent = time.time()
    p.send(OP_SET_FOCUS, subtype=2, payload=payload)
    deadline = time.monotonic() + timeout
    try:
        while True:
            code, body = p.frame(deadline)
            if code == OP_SET_FOCUS:
                return {"mod": mod, "sent": sent, "elapsed_s": round(time.time() - sent, 3),
                        "ret": cp.field(body, "ret"), "raw": body}
    except (TimeoutError, ConnectionError) as exc:
        return {"mod": mod, "sent": sent, "elapsed_s": round(time.time() - sent, 3),
                "ret": None, "raw": None, "error": str(exc)}


def read_control(p: cp.Polaris, timeout: float = 12.0) -> dict:
    """Non-physical health probe: opcode 268 reads the shutter list.

    This is the control leg. It must prove the socket, pgphoto and the body are all
    alive without moving optics or taking a picture, because this harness runs
    unattended. Opcode 262 mod:1 (MF) would have been the natural control -- it
    returns ret:0 on the very sessions where AF returns -1 -- but reading
    updateCameraManualFocus_1032fc.c shows it calls ptp_pentax_focus_control with a
    fixed amount and direction, i.e. one real lens movement per call. 268 is a pure
    property read.

    ret is not part of the 268 reply (it carries R/V option fields instead), so
    health here is 'a well-formed option list came back', which is what matters.
    """
    sent = time.time()
    try:
        p.send(OP_SHUTTER_LIST, subtype=2, payload="-100")
        body = p.wait_code(OP_SHUTTER_LIST, timeout)
        opts = cp.field(body, "R") or ""
        count = len([x for x in opts.split(",") if x.strip()])
        return {"ok": count > 0, "options": count,
                "elapsed_s": round(time.time() - sent, 3),
                "ret": "0" if count > 0 else None, "raw": body[:200]}
    except (TimeoutError, ConnectionError, RuntimeError) as exc:
        return {"ok": False, "options": 0,
                "elapsed_s": round(time.time() - sent, 3),
                "ret": None, "error": str(exc)}


def device_reachable() -> tuple[bool, str]:
    rc, out = ssh_run("echo ok", timeout=15)
    return (rc == 0 and "ok" in out), out.strip()


def camera_present() -> bool:
    rc, out = ssh_run("lsusb 2>/dev/null | grep -c '25fb:' || true", timeout=20)
    try:
        return int(out.strip().splitlines()[-1]) > 0
    except (ValueError, IndexError):
        return False


def conditions_snapshot() -> str:
    """Read the Pentax conditions text widget over 9090 if a read opcode exists.

    Opcode 267 is the conditions/status push used by the app; there is no
    request-style read for it, so this returns whatever the last frame carried.
    Kept best-effort and never fatal: af-mode is not in that string today (that is
    issue #278's observability gap), so a failure here changes nothing about the
    verdict.
    """
    return ""


def _clog_seconds(line: str) -> float | None:
    """Parse Clog's [HH:MM:SS:mmm] prefix into seconds-of-day."""
    if not line.startswith("["):
        return None
    parts = line[1:14].split(":")
    if len(parts) < 4:
        return None
    try:
        return (int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
                + int(parts[3]) / 1000)
    except ValueError:
        return None


def correlate_af_window(clog_delta: str) -> dict:
    """Attribute each AF enable:1 result to a layer using only this iteration's bytes.

    The candidate producers of ret:-1 in updateCameraAutoFocus are separated by what
    must appear between the enable line and the result line:
      our gate   -> "[stage2] camera admission refused: site=102ff0 ..."
      libgphoto2 -> a camlib status/error line (AF's own gate text)
      neither    -> ret:-1 with no refusal and no driver line

    Counting inside that window rather than across the whole file is what turns this
    into an attribution instead of a coincidence: preview traffic emits refusals
    constantly, so a file-wide count would match every attempt whether or not it
    caused the failure.
    """
    lines = clog_delta.splitlines()
    out = {"attempts": 0, "refused_by_stage2_gate": 0, "driver_line_present": 0,
           "unattributed": 0, "elapsed_s": []}
    for i, line in enumerate(lines):
        if AF_RESULT_LINE not in line:
            continue
        out["attempts"] += 1
        t_start = None
        refusals = 0
        driver_lines = 0
        for j in range(i - 1, max(-1, i - 40), -1):
            if AF_ENABLE_LINE in lines[j]:
                t_start = _clog_seconds(lines[j])
                for k in range(j + 1, i):
                    if ADMISSION_LINE in lines[k] and AF_REFUSE_SITE in lines[k]:
                        refusals += 1
                    elif lines[k].startswith("Pentax") or "[cam-" in lines[k]:
                        driver_lines += 1
                break
        t_end = _clog_seconds(line)
        if t_start is not None and t_end is not None:
            out["elapsed_s"].append(round(t_end - t_start, 3))
        if refusals:
            out["refused_by_stage2_gate"] += 1
        elif driver_lines:
            out["driver_line_present"] += 1
        else:
            out["unattributed"] += 1
    return out


def run_iteration(idx: int, host: str) -> dict:
    rec = {"iteration": idx, "utc": stamp()}
    clog_before = log_snapshot(DEVICE_CLOG)
    mlog_before = log_snapshot(DEVICE_MLOG)
    rec["clog_size_before"] = clog_before[0]
    rec["mlog_size_before"] = mlog_before[0]

    try:
        p = connect(host, PORT)
    except (OSError, socket.timeout) as exc:
        rec.update(status="BLOCKED", reason=f"9090 unreachable: {exc}")
        return rec

    try:
        af = focus_roundtrip(p, 0)
        time.sleep(1.0)          # let the body settle before the control leg
        ctl = read_control(p)
        time.sleep(1.0)
        af_again = focus_roundtrip(p, 0)  # second AF attempt in the same session
    finally:
        p.close()

    rec["af_attempt_1"] = af
    rec["control_read"] = ctl
    rec["af_attempt_2"] = af_again

    time.sleep(1.5)              # flush window for the daemon's own writes
    clog_after = log_snapshot(DEVICE_CLOG)
    mlog_after = log_snapshot(DEVICE_MLOG)
    clog_delta, clog_trunc = log_delta(clog_before, clog_after)
    mlog_delta, mlog_trunc = log_delta(mlog_before, mlog_after)
    rec["clog_size_after"] = clog_after[0]
    rec["mlog_size_after"] = mlog_after[0]
    # Truncation is itself a finding: it destroys the evidence window. Record it on
    # the record instead of letting an empty delta look like camera silence.
    rec["clog_truncated_during_iteration"] = clog_trunc
    rec["mlog_truncated_during_iteration"] = mlog_trunc
    rec["clog_delta_bytes"] = len(clog_delta.encode("utf-8", errors="replace"))
    rec["mlog_delta_bytes"] = len(mlog_delta.encode("utf-8", errors="replace"))

    rec["idle_busy_in_delta"] = IDLE_BUSY_LINE in clog_delta
    rec["admission_refusals_in_delta"] = clog_delta.count(ADMISSION_LINE)
    rec["af_gate_message_in_delta"] = AF_GATE_MESSAGE in clog_delta
    rec["af_enable_line_in_delta"] = AF_ENABLE_LINE in clog_delta
    rec["af_attempt_count_in_clog"] = clog_delta.count(AF_RESULT_LINE)
    # Count of lines ptp2.so printed from inside the Pentax drive path. Distinct from
    # af_attempt_count_in_clog, which only proves pgphoto reached its own enable result.
    # A gate refusal produces the latter without the former (#400).
    rec["af_drive_count_in_clog"] = clog_delta.count(AF_DRIVE_LINE)
    rec["stage2_af_refusals_in_delta"] = sum(
        1 for ln in clog_delta.splitlines()
        if ADMISSION_LINE in ln and AF_REFUSE_SITE in ln)
    rec["config_owner_refusals_in_delta"] = sum(
        1 for ln in clog_delta.splitlines()
        if ADMISSION_LINE in ln and CONFIG_OWNER_SITE in ln)
    rec["attribution"] = correlate_af_window(clog_delta)

    af_ret = af.get("ret")
    af2_ret = af_again.get("ret")
    ctl_ret = ctl.get("ret")
    rec["status"], rec["reason"] = classify_iteration(
        af_ret, ctl_ret, rec["af_drive_count_in_clog"],
        refusals=rec["admission_refusals_in_delta"],
        af_site_refusals=rec["stage2_af_refusals_in_delta"],
        config_owner_refusals=rec["config_owner_refusals_in_delta"])
    rec["af_second_attempt_ret"] = af2_ret

    rec["_clog_delta"] = clog_delta
    rec["_mlog_delta"] = mlog_delta
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--iterations", type=int, default=5)
    ap.add_argument("--outdir", default="/tmp/polaris-af-iterations")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    reachable, detail = device_reachable()
    if not reachable:
        print(f"{stamp()} BLOCKED: head unreachable via ssh: {detail}")
        return 2
    if not camera_present():
        print(f"{stamp()} BLOCKED: no Pentax body on USB (lsusb has no 25fb:)")
        return 2

    summary = []
    for i in range(1, args.iterations + 1):
        print(f"{stamp()} iteration {i}/{args.iterations} ...", flush=True)
        rec = run_iteration(i, args.host)
        tag = f"iter{i:02d}"
        with open(os.path.join(args.outdir, f"{tag}-Clog.delta.txt"), "w",
                  encoding="utf-8", errors="replace") as fh:
            fh.write(rec.pop("_clog_delta", ""))
        with open(os.path.join(args.outdir, f"{tag}-Mlog.delta.txt"), "w",
                  encoding="utf-8", errors="replace") as fh:
            fh.write(rec.pop("_mlog_delta", ""))
        summary.append(rec)
        print(f"{stamp()}   {rec.get('status')}: {rec.get('reason')}", flush=True)
        with open(os.path.join(args.outdir, "summary.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2)
        time.sleep(2.0)

    tally = {}
    for r in summary:
        tally[r.get("status")] = tally.get(r.get("status"), 0) + 1
    print(f"{stamp()} tally: {tally}")
    print(f"{stamp()} bundle: {args.outdir}")

    code, verdict = verdict_exit_code(
        tally, len(summary),
        [int(r.get("af_drive_count_in_clog") or 0) for r in summary])
    print(f"{stamp()} verdict: {verdict}")
    return code


if __name__ == "__main__":
    sys.exit(main())
