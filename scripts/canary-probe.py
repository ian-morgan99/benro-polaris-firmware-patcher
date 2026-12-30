#!/usr/bin/env python3
"""o-v12n first-canary probe: authenticate on 9090, report camera state,
optionally fire exactly one capture (code 264) and watch the lifecycle.

Usage:
  canary-probe.py --probe            # handshake + camera state only
  canary-probe.py --shot            # handshake + preview off + ONE capture
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
import json
import math
import os
import posixpath
import shlex
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request


def stamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Polaris:
    def __init__(self, host: str, port: int, bind: str | None, timeout: float):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if bind:
            self.sock.bind((bind, 0))
        self.sock.settimeout(timeout)
        self.sock.connect((host, port))
        self.buffer = b""

    def close(self) -> None:
        self.sock.close()

    def send(self, code: int, subtype: int = 2, payload: str = "-100") -> None:
        frame = f"1&{code}&{subtype}&{payload}#"
        print(f"{stamp()} TX {frame}", flush=True)
        self.sock.sendall(frame.encode("ascii"))

    def frame(self, deadline: float) -> tuple[int, str]:
        while b"#" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("response deadline expired")
            self.sock.settimeout(remaining)
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("9090 socket closed")
            self.buffer += chunk
        raw, self.buffer = self.buffer.split(b"#", 1)
        text = raw.decode("ascii", errors="replace")
        if "@" in text:
            raw_code, payload = text.split("@", 1)
        else:
            parts = text.split("&", 3)
            if len(parts) != 4:
                print(f"{stamp()} RX_UNPARSED {text}#", flush=True)
                return -1, text
            raw_code, payload = parts[1], parts[3]
        try:
            code = int(raw_code)
        except ValueError:
            code = -1
        print(f"{stamp()} RX {text}#", flush=True)
        return code, payload

    def wait_code(self, wanted: int, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while True:
            code, payload = self.frame(deadline)
            if code == wanted:
                return payload


def field(payload: str, name: str) -> str | None:
    prefix = f"{name}:"
    for item in payload.split(";"):
        if item.startswith(prefix):
            return item[len(prefix):]
    return None


class DeviceFileCheck:
    """Compare file names around one shot without writing markers on-device."""

    def __init__(self, ssh_host: str | None, output_dir: str,
                 ssh_options: list[str] | None = None):
        self.ssh_host = ssh_host
        self.output_dir = output_dir
        self.ssh_options = ssh_options or ["ssh", "-o", "BatchMode=yes",
                                           "-o", "ConnectTimeout=5"]
        self.before_files: set[str] | None = None

    @property
    def enabled(self) -> bool:
        return bool(self.ssh_host)

    def _list_files(self, timeout: float = 30.0) -> list[str] | None:
        if not self.enabled:
            return None
        cmd = f"find {shlex.quote(self.output_dir)} -type f 2>/dev/null"
        try:
            proc = subprocess.run(self.ssh_options + [self.ssh_host, cmd],
                                  capture_output=True, text=True, timeout=timeout,
                                  check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"{stamp()} FILECHECK query failed ({type(exc).__name__})",
                  flush=True)
            return None
        if proc.returncode != 0:
            print(f"{stamp()} FILECHECK query rc={proc.returncode} "
                  f"{proc.stderr.strip()[:120]}", flush=True)
            return None
        return sorted(line for line in proc.stdout.splitlines() if line.strip())

    def arm(self) -> None:
        """Snapshot names before capture; a failed snapshot leaves the check unknown."""
        self.before_files = None
        if not self.enabled:
            return
        files = self._list_files(timeout=15.0)
        if files is None:
            print(f"{stamp()} FILECHECK baseline unavailable; timeout verdict will be unknown",
                  flush=True)
            return
        self.before_files = set(files)

    def new_files(self, timeout: float = 30.0) -> list[str] | None:
        """New files since arm, or None if either inventory is unknown."""
        if self.before_files is None:
            return None
        files = self._list_files(timeout=timeout)
        if files is None:
            return None
        return sorted(set(files) - self.before_files)

    def disarm(self) -> None:
        self.before_files = None


def expected_output_files(paths: list[str], expected_files: int) -> list[str] | None:
    """Return one complete SP_ output set, rejecting partial or mixed captures."""
    outputs = sorted(path for path in set(paths)
                     if posixpath.basename(path).startswith("SP_"))
    if len(outputs) != expected_files:
        return None
    if len({posixpath.splitext(path)[0] for path in outputs}) != 1:
        return None
    return outputs


def wait_for_expected_output_set(
    filecheck: DeviceFileCheck, expected_files: int, wait_seconds: float
) -> tuple[bool, list[str], list[str] | None]:
    """Return whether inventory worked, last new paths, and a complete set if found."""
    if filecheck.before_files is None:
        return False, [], None
    deadline = time.monotonic() + wait_seconds
    observed = False
    new_files: list[str] = []
    first_check = True
    while first_check or time.monotonic() < deadline:
        remaining = max(0.0, deadline - time.monotonic())
        query_timeout = min(30.0, max(1.0 if first_check else 0.1, remaining))
        first_check = False
        found = filecheck.new_files(timeout=query_timeout)
        if found is not None:
            observed = True
            new_files = found
            complete = expected_output_files(found, expected_files)
            if complete:
                return observed, new_files, complete
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return observed, new_files, None
        time.sleep(min(2.0, remaining))
    return observed, new_files, None


# The margin added to the exposure duration to allow for transfer and lifecycle
# notifications. Chosen from the observed completion path: a 90 s Bulb capture on
# `.68` reported `state:0` roughly 3-4 s after the shutter opened, but a RAW+JPEG
# card can take tens of seconds to write, and #191 records completion notifications
# arriving ~60 s late in ~7% of captures. 90 s covers that without hiding a genuine
# stall behind an enormous budget. Override with --transfer-margin.
DEFAULT_TRANSFER_MARGIN_S = 90.0


def effective_shot_timeout(base: float, bulb_seconds: int | None,
                           resolved_seconds: float | None = None,
                           margin: float = DEFAULT_TRANSFER_MARGIN_S,
                           timed_seconds: float | None = None) -> float:
    """Allow the exposure plus transfer/lifecycle time.

    #207: the budget must be derived from the duration the camera will *actually*
    hold for, not just the number typed on the command line. Two inputs are
    therefore considered and the larger wins:

    * ``bulb_seconds`` -- what was requested, which is what the 264 payload sends
      as ``bulb:N`` and therefore what an app-side hold will last.
    * ``resolved_seconds`` -- the duration of the shutter slot that
      `prepare_bulb_shutter` actually selected. In a timed mode this can be
      *longer* than the request (the list is discrete: asking for 35 s resolves to
      ``00-40``), and it is ``None`` in B mode, where the collapsed list carries
      no duration at all and the hold is driven purely by ``bulb:N``.

    Taking the maximum means this can never shorten a budget relative to the old
    behaviour, so it cannot introduce a new false timeout; it only extends budgets
    that were genuinely too short. The margin is documented above and configurable
    rather than hard-coded.
    """
    if base <= 0:
        raise ValueError("--shot-timeout must be positive")
    if margin < 0:
        raise ValueError("--transfer-margin must not be negative")
    if bulb_seconds is None and timed_seconds is None:
        return base
    effective = 0.0
    if bulb_seconds is not None:
        if bulb_seconds <= 0:
            raise ValueError("--bulb-seconds must be positive")
        effective = float(bulb_seconds)
    if timed_seconds is not None:
        if timed_seconds <= 0:
            raise ValueError("--timed-seconds must be positive")
        # A timed exposure is exactly the slot duration -- there is no app-side
        # hold to add -- so it stands on its own rather than taking a maximum.
        effective = max(effective, float(timed_seconds))
    if resolved_seconds is not None and resolved_seconds > effective:
        effective = float(resolved_seconds)
    return max(base, effective + margin)


# Ceiling on exposures this harness *requests during automated testing*. Long
# exposures generate heat on the sensor, and the K-3 III's command 268 list runs
# to `20-00` (57 entries, measured on .69 in out/bulb40s-20261023/Clog-live.txt),
# so a mistyped --bulb-seconds silently resolves to a 20-minute exposure via the
# longest-available fallthrough in resolve_shutter_index(). The ceiling applies
# only to requested durations. An operator deliberately choosing a long slot with
# --bulb-shutter-index is not restricted: that is an explicit human selection.
# Raise it for a deliberate long-exposure run, e.g.
#   OPENPOLARIS_MAX_TEST_EXPOSURE=300 scripts/canary-probe.py ...
MAX_TEST_EXPOSURE_SECONDS = 45.0


def max_test_exposure_seconds() -> float:
    raw = os.environ.get("OPENPOLARIS_MAX_TEST_EXPOSURE")
    if not raw:
        return MAX_TEST_EXPOSURE_SECONDS
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(
            f"OPENPOLARIS_MAX_TEST_EXPOSURE must be a number of seconds, got {raw!r}"
        ) from exc
    if not math.isfinite(value) or value <= 0:
        raise ValueError("OPENPOLARIS_MAX_TEST_EXPOSURE must be finite and positive")
    return value


def check_test_exposure_limit(seconds: float | None, which: str) -> None:
    """Refuse an automated request for an exposure longer than the test ceiling."""
    if seconds is None:
        return
    if not math.isfinite(float(seconds)) or float(seconds) <= 0:
        raise ValueError(f"{which} must be finite and positive")
    limit = max_test_exposure_seconds()
    if float(seconds) > limit:
        raise ValueError(
            f"{which}={seconds:g}s exceeds the {limit:g}s ceiling for automated "
            f"testing (long exposures heat the sensor). Raise "
            f"OPENPOLARIS_MAX_TEST_EXPOSURE=<seconds> for a deliberate "
            f"long-exposure run."
        )


def bulb_capture_payload(seconds: float | None) -> str:
    """Build the capture request; zero is deliberately not a Bulb test.

    The firmware scans this field with `%d` (see the `state:%d;bulb:%d;c:%d;`
    sscanf in the command-264 handler), so a fractional request is truncated to
    whole seconds rather than sent as a value the parser would truncate anyway.
    """
    if seconds is None:
        return "state:1;bulb:0;c:-1;"
    if seconds <= 0:
        raise ValueError("--bulb-seconds must be positive")
    check_test_exposure_limit(seconds, "--bulb-seconds")
    return f"state:1;bulb:{int(seconds)};c:-1;"


# Wire commands, established by disassembling the stock binaries and confirmed
# against the Benro Connect app's own traffic in /app/sd/system/log/Mlog_*.log.
#   261 -> setCameraConfig(3, ...)  shutter, payload "s:<index>;"
#   268 -> getCameraConfig(3)       shutter list,   reply  "RD:0;V:<index>;R:<list>;"
#   277 -> camera_set_aperture      aperture only -- it is NOT a shutter setter.
# See docs/evidence/bulb-root-cause-20261005/SUMMARY.md.
SHUTTER_SET_COMMAND = 261
SHUTTER_INFO_COMMAND = 268

# A precondition we could not satisfy is a different outcome from a capture that
# was refused: "we never knew which mode the camera was in" must not be recorded
# as "the camera rejected the command" (#203).
EXIT_PRECONDITION = 3
EV_SET_COMMAND = 260


def parse_shutter_seconds(label: str) -> float | None:
    """Convert a command-268 shutter label into seconds, or None if not numeric.

    The K-3 III list mixes two encodings: slash forms where a proper fraction
    is sub-second (``1/8000``) and an improper one is a real duration
    (``13/10`` == 1.3 s), and ``MM-SS`` for minute values (``00-30`` == 30 s,
    ``01-30`` == 90 s). Non-durations such as ``Bulb`` or ``Auto`` return None
    so callers skip them instead of guessing.
    """
    text = label.strip()
    if not text:
        return None
    if "-" in text:
        minutes, _, seconds = text.partition("-")
        try:
            return float(int(minutes) * 60 + int(seconds))
        except ValueError:
            return None
    if "/" in text:
        numerator, _, denominator = text.partition("/")
        try:
            top, bottom = int(numerator), int(denominator)
        except ValueError:
            return None
        if bottom == 0:
            return None
        return top / bottom
    try:
        return float(text)
    except ValueError:
        return None


def resolve_shutter_index(options: list[str], seconds: float) -> tuple[int, str, float]:
    """Choose the option index closest to a requested exposure in seconds.

    Prefers an exact match, then the shortest option that still covers the
    request, and finally the longest available. Never returns a non-numeric
    entry, so a list without a ``Bulb`` label is not an error.
    """
    scored = []
    for index, option in enumerate(options):
        duration = parse_shutter_seconds(option)
        if duration is None or duration <= 0:
            continue
        scored.append((index, option, duration))
    if not scored:
        raise RuntimeError("command 268 exposed no numeric shutter options")
    wanted = float(seconds)
    exact = [item for item in scored if abs(item[2] - wanted) < 1e-6]
    if exact:
        return exact[0]
    covers = [item for item in scored if item[2] >= wanted]
    if covers:
        return min(covers, key=lambda item: item[2])
    return max(scored, key=lambda item: item[2])


def exact_shutter_index(options: list[str], seconds: float) -> tuple[int, str, float]:
    """Resolve a requested exposure to the option that *is* that duration.

    Deliberately stricter than `resolve_shutter_index`, which will settle for the
    shortest slot that covers the request. That fallback is right for a Bulb hold
    (the app closes the shutter, so the slot only has to be long enough) and wrong
    for a timed qualification case: a run labelled `timed6s` that actually shot
    `00-08` cannot support a six-second claim, which is exactly the gap #203
    flagged. Here an absent slot is an error naming what was available.
    """
    wanted = float(seconds)
    for index, option in enumerate(options):
        duration = parse_shutter_seconds(option)
        if duration is not None and abs(duration - wanted) < 1e-6:
            return index, option, duration
    available = ", ".join(
        f"{o} ({d:g}s)"
        for o, d in ((o, parse_shutter_seconds(o)) for o in options)
        if d is not None and d > 0
    )
    raise RuntimeError(
        f"command 268 has no {wanted:g}s shutter slot, so a timed "
        f"{wanted:g}s capture cannot be claimed; available: {available or '<none>'}"
    )


def is_bulb_slot_list(options: list[str]) -> bool:
    """True when command 268 reports the collapsed single-entry list the K-3 III
    shows with the dial on ``B`` (measured: ``RD:0;V:0;R:00:00,;``).

    This is a *symptom* of B mode, not a definition of it, and it is now known to
    be unreliable in **both** directions (#206):

    * false positive — a body whose PTP property store is still initialising can
      report a single entry that is not B mode
      (docs/evidence/benro-connect-crash-20261010);
    * false negative — with the dial physically on ``B`` on ``6.0.0.54.67`` the
      body reported a full **56-entry** timed list, not a collapsed one, so this
      returned False and the probe took the timed path and was refused with
      ``state:-6`` (docs/evidence/o-v17b-physical-20261019/bulb-refusal-1.txt).

    It is therefore only a fallback, used when the direct exposure-mode query is
    unavailable; ``camera_exposure_mode`` is the primary signal.

    The B slot is a single entry that is not a usable timed shutter — either a
    non-duration label (``00:00`` parses to ``None``) or a zero duration
    (``00-00`` parses to ``0.0``). Handling both forms is deliberate: the entry
    has been observed in colon form and a future revision could use hyphen form,
    and neither may be mistaken for a real timed shutter or abort the canary the
    way ``resolve_shutter_index`` would (#206). A single *positive* duration
    (e.g. ``00-30``) is a genuine shutter, not the bulb slot, so it is excluded.
    """
    if len(options) != 1:
        return False
    seconds = parse_shutter_seconds(options[0])
    return seconds is None or seconds <= 0


# Exposure modes the K-3 III reports for a body that can perform a bulb
# exposure. These are the raw ``exposure-mode-raw`` values from the camera's own
# PTP_OC_PENTAX_GetAllConditions response, and they match the values upstream
# libgphoto2 uses for exactly this decision -- camlibs/ptp2/pentax-utils.h
# PENTAX_EXP_MODE_BULB=9, PENTAX_EXP_MODE_BULB_LENS=12,
# PENTAX_EXP_MODE_ASTROTRACER=20, consumed by
# pentax_bulb_action_mode_supported() in camlibs/ptp2/library.c. The pslr
# equivalents in camlibs/pentax/pslr.h (PSLR_EXPOSURE_MODE_B=9,
# B_OFFAUTO=12) agree numerically.
BULB_EXPOSURE_MODES = frozenset({9, 12, 20})


def parse_exposure_mode_raw(text: str) -> int | None:
    """Pull ``exposure-mode-raw`` out of a Pentax Conditions config value.

    The value is the space-separated ``key=value`` string libgphoto2 builds in
    ``_get_Pentax_Conditions`` (camlibs/ptp2/config.c), e.g.::

        state=0; astro-phase=none; exposure-mode-raw=9; astro-mode=off; ...

    Returns the raw mode, or None when the field is absent or unparseable, so a
    body that does not answer the query is reported as unknown rather than as
    "not B" (#206).
    """
    for item in text.replace("\n", " ").split(";"):
        key, sep, value = item.strip().partition("=")
        if not sep or key.strip() != "exposure-mode-raw":
            continue
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


# Bounded so a camera that is asleep, or a gphoto2 that cannot get the device,
# costs one short pause instead of stalling the canary. A conditions read is a
# single PTP transaction; anything slower than this is already not worth waiting
# for in front of a capture.
EXPOSURE_MODE_QUERY_TIMEOUT_S = 10.0

# Why the last query returned None, so a caller can say WHY instead of reporting
# a generic precondition failure. None means the previous call succeeded. Set by
# camera_exposure_mode(); read by the --require-exposure-mode precondition path.
# A module-level side channel rather than a changed return type because four call
# sites and existing tests assert `int | None`.
EXPOSURE_MODE_LAST_REASON: str | None = None

# Issue #420: base URL of the head's polaris-httpd (e.g. http://192.168.0.1:8090).
# When set, camera_exposure_mode() first reads the loader's cached exposure-mode dial
# from /api/exposure-mode -- a plain HTTP GET that claims no USB interface and issues
# no PTP request -- and only falls back to the gphoto2-over-SSH path (which loses at
# USB claim on a live body, #206) when the cache is unavailable. main() sets this from
# --exposure-http-base / POLARIS_HTTPD_BASE; it defaults to None so direct callers and
# existing tests keep the unchanged SSH behaviour.
EXPOSURE_MODE_HTTP_BASE: str | None = None
EXPOSURE_MODE_CACHE_TIMEOUT_S = 5.0


def cached_exposure_mode(http_base: str | None,
                         timeout: float = EXPOSURE_MODE_CACHE_TIMEOUT_S):
    """Read the loader's cached exposure-mode dial over HTTP (#420).

    Returns ``(mode, age_ms)`` on a usable cache hit, or ``(None, None)`` when there is
    no base URL, the endpoint is unreachable, or it reports no cache yet. This is the
    non-USB path the acceptance asks for: a GET against polaris-httpd, never a gphoto2
    session, so it works while pgphoto holds interface 0. The value is a CACHE -- the
    caller must treat age_ms/generation as a hint, not a live read, and must not turn
    it into an admission decision. Deliberately silent on failure: a diagnostic that
    cannot reach the cache falls through to the documented SSH/list-shape path.
    """
    if not http_base:
        return None, None
    url = http_base.rstrip("/") + "/api/exposure-mode"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "VSCode-LMStudio-Bridge"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, ValueError):
        return None, None
    if not isinstance(data, dict) or not data.get("available"):
        return None, None
    raw = data.get("exposure_mode_raw")
    if raw is None:
        return None, None
    try:
        mode = int(raw)
    except (TypeError, ValueError):
        return None, None
    age = data.get("age_ms")
    try:
        age = int(age) if age is not None else None
    except (TypeError, ValueError):
        age = None
    return mode, age


def classify_exposure_mode_failure(rc: int, stderr: str) -> str:
    """Name the reason a conditions read produced no mode, from gphoto2's stderr.

    Two branches are anchored in bytes captured from a live K-1 II on 2026-11-11,
    one per device state that was actually observed:

      * camera ON, pgphoto holding it -> "Could not claim interface 0 (Device or
        resource busy)" / "-53". The read dies at USB interface claim, before any
        PTP request is sent.
      * camera OFF -> "Could not detect any camera". Nothing to talk to at all.

    Reporting either as "no parsable exposure-mode-raw in the reply" sends the
    reader looking at the camera's behaviour when the real blocker is a local file
    descriptor, or at a camera that is simply switched off. Those need different
    responses, and before stderr was captured all three looked identical.
    """
    low = stderr.lower()
    if "could not claim interface" in low or "device or resource busy" in low:
        return ("usb-busy: pgphoto holds the camera, so gphoto2 could not claim "
                "interface 0 (-53); no PTP request was sent")
    if ("unable to find any ptp camera" in low
            or "could not detect any camera" in low
            or "no camera" in low):
        return ("no-camera: gphoto2 sees no PTP camera on the device; is it "
                "switched on?")
    if "unrecognized" in low and "pentaxconditions" in low:
        return "widget-absent: this camlib has no pentaxconditions widget"
    if rc == 124 or "timed out" in low:
        return "timeout: the query exceeded its bound"
    return f"rc={rc} with no recognised cause in stderr"


def camera_exposure_mode(ssh_host: str | None,
                         ssh_options: list[str] | None = None,
                         timeout: float = EXPOSURE_MODE_QUERY_TIMEOUT_S) -> int | None:
    """Query the camera's real exposure mode, or None when it cannot be known.

    This is the direct check #206 asks for. The K-3 III is served by the ptp2
    camlib, not the pslr one (``camlibs/pentax/library.c`` does not list
    ``25fb:0189``), so ``pslr_status.exposure_mode`` is not reachable here; the
    equivalent value is exposed as the ``pentaxconditions`` config widget, which
    reads ``PTP_OC_PENTAX_GetAllConditions`` and reports
    ``exposure-mode-raw=<n>``.

    The probe speaks the 9090 socket protocol, which has no command that reports
    exposure mode (``284 mode:`` is ``1`` in all 39 archived transcripts, in B
    mode and out of it alike), so the query goes to the device's own gphoto2 over
    the SSH channel the #192 file check already uses.

    Deliberately fail-open: with no SSH target, the kill switch set, no gphoto2,
    a camera that is asleep, or a reply we cannot parse, this returns None and
    the caller falls back to the list-shape heuristic. A diagnostic must never be
    able to break a capture that would otherwise have run.

    VERIFIED ON HARDWARE, AND IT FAILS THERE (2026-11-11, K-1 II 25fb:0183).
    This opens a second gphoto2 session against a camera the running ``pgphoto``
    already holds, and on a live body that loses: gphoto2 exits 1 with
    ``-53 'Could not claim the USB device'`` because pgphoto owns interface 0,
    so no PTP request is ever sent. The docstring previously said "the query is
    read-only and bounded" -- true of the PTP transaction, but irrelevant, since
    the failure happens at USB claim before any transaction starts. ``pgphoto``
    itself refuses a second instance outright ("pgphoto already owned by PID N;
    refusing duplicate launch"), so there is no in-process alternative either.
    This is why hardware qualification is currently blocked: see #206.

    Set ``POLARIS_EXPOSURE_MODE_QUERY=0`` to fall back to the pre-#206 behaviour
    entirely if a run shows any sign of disturbance.
    """
    global EXPOSURE_MODE_LAST_REASON
    if os.environ.get("POLARIS_EXPOSURE_MODE_QUERY", "1") == "0":
        EXPOSURE_MODE_LAST_REASON = "disabled-by-env"
        return None
    # #420 primary path: read the loader's cached dial over HTTP when a base URL is
    # configured. This claims no USB interface and issues no PTP request, so it works
    # while pgphoto holds the camera -- exactly what the SSH gphoto2 path below cannot
    # do on a live body. Only taken when EXPOSURE_MODE_HTTP_BASE is set (main() sets it
    # from --exposure-http-base / POLARIS_HTTPD_BASE); otherwise behaviour is unchanged.
    if EXPOSURE_MODE_HTTP_BASE:
        mode, age = cached_exposure_mode(EXPOSURE_MODE_HTTP_BASE)
        if mode is not None:
            EXPOSURE_MODE_LAST_REASON = None
            print(f"{stamp()} EXPOSURE_MODE raw={mode} age_ms={age} "
                  f"(loader cache via HTTP; no USB claim, #420)", flush=True)
            return mode
        print(f"{stamp()} EXPOSURE_MODE loader cache unavailable at "
              f"{EXPOSURE_MODE_HTTP_BASE}; falling back to SSH gphoto2 (#420)",
              flush=True)
    # The SSH guard belongs HERE, not at the top of the function. It used to be first,
    # which meant --no-file-check (ssh_host=None) reported "no-ssh-target" and never
    # attempted the HTTP read -- even though that read needs no SSH target at all, and
    # is precisely the path #420 exists to provide. Only the gphoto2 fallback below
    # actually requires an SSH target.
    if not ssh_host:
        EXPOSURE_MODE_LAST_REASON = (
            "cache-unavailable-and-no-ssh-target" if EXPOSURE_MODE_HTTP_BASE
            else "no-ssh-target")
        return None
    env = ("LD_LIBRARY_PATH=/app/lib/stage2:/app/lib "
           "CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34 "
           "IOLIBS=/app/lib/stage2/libgphoto2_port/0.12.2")
    # stderr is captured, not discarded. It used to be `2>/dev/null`, which made
    # every failure look identical: stdout empty, rc=1, log line "no parsable
    # exposure-mode-raw in the reply". Measured on a live K-1 II on 2026-11-11,
    # the truth was `-53 'Could not claim the USB device'` -- pgphoto PID 32149
    # holds interface 0, so gphoto2 never sent a PTP request at all. "The camera
    # did not answer" and "I never reached the camera" need different fixes, and
    # the only datum that tells them apart was being thrown away by design.
    cmd = f"{env} /app/bin/gphoto2 --get-config pentaxconditions"
    options = ssh_options or ["ssh", "-o", "BatchMode=yes",
                              "-o", "ConnectTimeout=5"]
    try:
        proc = subprocess.run(options + [ssh_host, cmd], capture_output=True,
                              text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        EXPOSURE_MODE_LAST_REASON = f"transport:{type(exc).__name__}"
        print(f"{stamp()} EXPOSURE_MODE query failed ({type(exc).__name__}); "
              f"falling back to list-shape heuristic (#206)", flush=True)
        return None
    mode = parse_exposure_mode_raw(proc.stdout)
    if mode is None:
        EXPOSURE_MODE_LAST_REASON = classify_exposure_mode_failure(
            proc.returncode, proc.stderr or "")
        print(f"{stamp()} EXPOSURE_MODE no parsable exposure-mode-raw in the "
              f"reply (rc={proc.returncode}, cause={EXPOSURE_MODE_LAST_REASON}); "
              f"falling back to list-shape heuristic (#206)", flush=True)
    else:
        EXPOSURE_MODE_LAST_REASON = None
    return mode


def is_k1ii(model):
    # Names returned by 286 and the PTP model strings.
    return (model or "").lower().split(" (")[0].strip() in {
        "pentax k-1 mark ii", "pentax k-1 ii", "k-1 mark ii", "k-1 ii"}


def timed_list_blocker(model, mode):
    """A 268 list alone cannot establish the K-1 II's active timer domain."""
    if not is_k1ii(model):
        return None
    if mode is None:
        return "K-1 II mode unknown, cannot verify the shutter list"
    if mode in BULB_EXPOSURE_MODES:
        return "K-1 II Bulb timer may override the reported shutter list"
    return None


# RD as last reported by command 268, for diagnostics that want to show it without
# changing this function's (current, options) contract. Same convention as
# EXPOSURE_MODE_LAST_REASON above.
SHUTTER_OPTIONS_LAST_RD: str | None = None


def shutter_options(
    p: Polaris,
    timeout: float = 10.0,
    quiet: bool = False,
    allow_readonly: bool = False,
):
    """Read the current shutter index and option list through command 268.

    RD is INVERTED: RD:0 means the control is available, RD:1 means read-only.
    With the dial on B the K-1 II legitimately answers RD:1 with a single collapsed
    entry (#412), so RD:1 is not an error for a pure read. It still blocks a WRITE,
    which is why the strict default is kept and only the diagnostic opts out.
    """
    global SHUTTER_OPTIONS_LAST_RD
    p.send(SHUTTER_INFO_COMMAND)
    response = p.wait_code(SHUTTER_INFO_COMMAND, timeout)
    raw_options = field(response, "R")
    SHUTTER_OPTIONS_LAST_RD = field(response, "RD")
    if raw_options is None:
        raise RuntimeError(f"shutter-info response has no R option list: {response}")
    # Remove only the protocol terminator. Filtering an interior blank
    # shifts every subsequent index and writes a different physical speed.
    options = [item.strip() for item in raw_options.strip().removesuffix(",").split(",")]
    if not any(options):
        raise RuntimeError(f"shutter-info response has an empty option list: {response}")
    if not all(options) or field(response, "ret") not in (None, "0"):
        raise RuntimeError(f"invalid indexed shutter list: {response}")
    if SHUTTER_OPTIONS_LAST_RD not in (None, "0", "1"):
        raise RuntimeError(f"invalid shutter RD flag: {response}")
    if SHUTTER_OPTIONS_LAST_RD == "1" and not allow_readonly:
        raise RuntimeError(f"shutter list is read-only: {response}")
    current_raw = field(response, "V") or field(response, "shutter")
    current = None
    if current_raw is not None:
        try:
            current = int(current_raw)
        except ValueError:
            matches = [index for index, option in enumerate(options)
                       if option.lower() == current_raw.lower()]
            if len(matches) == 1:
                current = matches[0]
            else:
                raise RuntimeError(
                    f"shutter-info response has an unresolvable current value: {response}"
                )
        if current < 0 or current >= len(options):
            raise RuntimeError(
                f"shutter-info response current index is outside option list: {response}"
            )
    if not quiet:
        print(f"{stamp()} SHUTTER_OPTIONS current={current} options={options}", flush=True)
    return current, options


def prepare_bulb_shutter(
    p: Polaris,
    bulb_seconds: float,
    explicit_index: int | None = None,
    timeout: float = 10.0,
    ssh_host: str | None = None,
    expected_mode: int | None = None,
) -> tuple[int, int, str, float | None, bool]:
    """Return (current index, chosen index, label, seconds, started_in_bulb_slot).

    ``started_in_bulb_slot`` tells the caller whether the dial was on ``B`` before
    any change, so a later restore can verify against the collapsed list rather
    than the timed list (#209).

    The K-3 III's command 268 list has no `Bulb` entry, so a long exposure is
    requested as the nearest available timed shutter.  Measured on `.69`, that
    list holds 57 entries running from `00-01` to `20-00`
    (out/bulb40s-20261023/Clog-live.txt) -- an earlier note here claimed it
    stopped at `00-30`, which is wrong.  An explicit `--bulb-shutter-index` still
    wins, which is how a device that does expose `Bulb` in its list stays testable,
    and how an operator can deliberately choose a long slot.

    **How B mode is decided (#206).** The camera's own exposure mode is the
    primary signal, read through `camera_exposure_mode`; the shape of the 268
    list is only a fallback when that query is unavailable. This matters because
    the shape heuristic is wrong in both directions, and the false negative is
    the one that breaks a run: with the dial physically on `B` on
    `6.0.0.54.67` the body reported a full 56-entry timed list, the heuristic
    said "not B", the probe wrote a timed index, and the capture was refused
    with `state:-6` (docs/evidence/o-v17b-physical-20261019/bulb-refusal-1.txt).
    When the camera says B and the list looks timed, the dial is now left alone
    instead of being written.

    ``ssh_host`` is the SSH target used for the direct query, normally the same
    one the #192 file check uses. `None` (the default) disables the query and
    leaves the list-shape heuristic in charge, which is what the unit tests and
    `--no-file-check` runs do. Every decision is logged with the signal that made
    it, so a transcript always says whether B mode came from the camera or from
    the fallback heuristic.

    When an explicit index is requested while the dial is on B (#208), the
    reported list is not a valid range to validate against: index 5 is a real
    timed shutter on the K-3 III, only unreachable while the dial sits on B. We
    therefore do not reject it against that list — we treat the request as "move
    off B to this timed index", return the current index so the session restores
    it, and let `set_shutter` verify against the post-write (timed) list (#209).
    """
    current, options = shutter_options(p, timeout)
    if current is None:
        raise RuntimeError("cannot run Bulb test without a readable current shutter index")
    # Primary signal: ask the camera. Fallback: infer from the list shape (#206).
    exposure_mode = camera_exposure_mode(ssh_host)
    if expected_mode is not None and exposure_mode != expected_mode:
        raise RuntimeError("exposure mode changed or became unavailable before Bulb selection")
    in_bulb_slot = exposure_mode in BULB_EXPOSURE_MODES
    if exposure_mode is not None:
        print(
            f"{stamp()} EXPOSURE_MODE raw={exposure_mode} "
            f"bulb_mode={in_bulb_slot} (direct query; list shape not consulted "
            f"for this decision)",
            flush=True,
        )
    else:
        in_bulb_slot = is_bulb_slot_list(options)
        if in_bulb_slot:
            print(
                f"{stamp()} NOTE: exposure mode unavailable; command 268 reported "
                f"a single-entry list ({options[0]!r}), treated as the B-mode "
                f"bulb slot. This is a heuristic — a body still initialising its "
                f"PTP store can look the same, and a body genuinely on B can "
                f"report a full timed list (#206).",
                flush=True,
            )
    if explicit_index is not None:
        if explicit_index < 0:
            raise ValueError(f"--bulb-shutter-index {explicit_index} is negative")
        if in_bulb_slot and explicit_index != current:
            # The dial is on B. The requested timed index is valid on the K-3 III
            # but may be absent from the list the body reports while on B (which
            # is either collapsed or, as measured on .67, a full timed list).
            # Do not range-check it against that list (#208). The session will
            # write it via 261 (which moves the body off B) and restore the
            # original index afterwards.
            print(
                f"{stamp()} NOTE: dial is on B; --bulb-shutter-index "
                f"{explicit_index} will be requested by moving the body off B, "
                f"then the original index restored.",
                flush=True,
            )
            return current, explicit_index, f"<timed index {explicit_index} requested from B mode>", None, True
        if explicit_index >= len(options):
            raise ValueError(f"--bulb-shutter-index {explicit_index} is outside option list")
        index = explicit_index
        label = options[index]
        seconds = parse_shutter_seconds(label)
        return current, index, label, seconds, in_bulb_slot
    if in_bulb_slot:
        # The camera says it is in B. If the list also collapsed, index 0 *is*
        # the bulb slot. If it did not collapse — the false negative measured on
        # .67 — the body is still on B, so the current index is the bulb slot in
        # the coordinate system the body is actually using. Writing a timed index
        # here is what produced `state:-6`, so leave the dial alone either way.
        collapsed = is_bulb_slot_list(options)
        if not collapsed:
            print(
                f"{stamp()} NOTE: camera reports exposure mode "
                f"{exposure_mode} (B-capable) while command 268 lists "
                f"{len(options)} timed entries; leaving the dial on B and using "
                f"the current index instead of writing a timed shutter (#206).",
                flush=True,
            )
        # Report the slot as the bulb slot rather than the timed label that
        # happens to sit at this index: nothing is written, and the exposure is
        # bulb-length, not the label's duration. `bulb_actual` stays None so no
        # caller mistakes it for a resolved timed shutter.
        label = options[0] if collapsed else f"<bulb slot, index {current}>"
        return current, current, label, None, True
    index, label, seconds = resolve_shutter_index(options, bulb_seconds)
    return current, index, label, seconds, False


# The K-3 III applies a 261 shutter write asynchronously. Measured on device
# (out/logs/device-20261005-late, Clog): `s:54` accepted with ret:0 at 18:49:41,
# command 268 still reporting V:33 at 18:49:42, and V:54 from 18:49:54 -- a
# ~13 s write-to-visible delay. A single immediate readback therefore reports a
# real, working write as "accepted but not applied", which is how #173 came to be
# recorded as a camera limitation. Verify by polling within a bounded budget.
SHUTTER_SETTLE_TIMEOUT_S = 30.0
SHUTTER_SETTLE_POLL_S = 1.0


def set_shutter(
    p: Polaris,
    index: int,
    timeout: float = 10.0,
    verify: bool = True,
    settle_timeout: float = SHUTTER_SETTLE_TIMEOUT_S,
    poll_interval: float = SHUTTER_SETTLE_POLL_S,
    expect_bulb_slot: bool = False,
    sleep=time.sleep,
    expected_options: list[str] | None = None,
) -> str:
    """Select the camera shutter through the proven 261 `s:<index>;` command.

    `ret:0` only means the request parsed, and the camera then takes seconds to
    honour it (see SHUTTER_SETTLE_TIMEOUT_S). The readback is therefore polled
    until it matches or the budget runs out; only then is the accepted-but-not-
    applied case raised as an error rather than reported as a success.

    The readback index is only meaningful within one option-list shape (#209).
    Writing a timed index while the dial is on `B` makes the body leave B mode,
    so the list changes from the single-entry bulb list to the full timed list
    mid-poll; index 0 means the B slot in one and `00-30` in the other. The
    caller therefore states which shape it expects via `expect_bulb_slot`, and a
    readback is only accepted when both the index *and* the list shape agree —
    otherwise a `V:0` in the wrong coordinate system reads as a false success.
    """
    if index < 0:
        raise ValueError("--bulb-shutter-index must be non-negative")
    if expected_options is not None and index >= len(expected_options):
        raise ValueError("shutter index outside current option list")
    p.send(SHUTTER_SET_COMMAND, payload=f"s:{index};")
    response = p.wait_code(SHUTTER_SET_COMMAND, timeout)
    ret = field(response, "ret")
    if ret != "0":
        raise RuntimeError(f"shutter selection lacked explicit ret:0: {response}")
    print(f"{stamp()} SHUTTER index={index} response={response}", flush=True)
    if verify:
        deadline = time.monotonic() + max(settle_timeout, 0.0)
        attempt = 0
        while True:
            attempt += 1
            readback, options = shutter_options(p, timeout, quiet=True)
            if expected_options is not None and options != expected_options:
                raise RuntimeError("shutter list changed after selection, index no longer reliable")
            shape_ok = is_bulb_slot_list(options) == expect_bulb_slot
            if readback == index and shape_ok:
                if attempt > 1:
                    print(
                        f"{stamp()} SHUTTER index={index} confirmed after {attempt} "
                        f"readbacks (the camera applies 261 writes asynchronously)",
                        flush=True,
                    )
                break
            if time.monotonic() >= deadline:
                label = (
                    options[readback]
                    if readback is not None and readback < len(options)
                    else "?"
                )
                shape_note = (
                    "the camera is still reporting the collapsed B-mode list"
                    if expect_bulb_slot is False and is_bulb_slot_list(options)
                    else "the camera is not reporting the B-mode list"
                    if expect_bulb_slot and not is_bulb_slot_list(options)
                    else "the requested index was not applied"
                )
                raise RuntimeError(
                    f"shutter index {index} was accepted (ret:0) but still is not "
                    f"reported after {settle_timeout:.0f}s ({attempt} readbacks); "
                    f"the camera reports V:{readback} ({label}) and {shape_note}"
                )
            print(
                f"{stamp()} SHUTTER index={index} not yet visible (V:{readback}, "
                f"list_shape={'bulb' if is_bulb_slot_list(options) else 'timed'}), "
                f"re-reading in {poll_interval}s",
                flush=True,
            )
            sleep(poll_interval)
    return response


def set_ev(p: Polaris, index: int, timeout: float = 10.0) -> str:
    """Set EV compensation through the app's own command 260 (`ev:<index>;`).

    The K-3 III exposes 31 entries (idx 0 = +5 … idx 30 = -5, 1/3-stop steps).
    `ret:0` is the camera's acceptance; unlike 261 shutter writes this one was
    observed to apply immediately (Mlog 14:09:01 ev:30 -> ret:0 in 66 ms).
    """
    if not 0 <= index <= 30:
        raise ValueError("--ev-index must be within the camera's 0..30 option list")
    p.send(EV_SET_COMMAND, payload=f"ev:{index};")
    response = p.wait_code(EV_SET_COMMAND, timeout)
    ret = field(response, "ret")
    if ret != "0":
        raise RuntimeError(f"EV index {index} lacked explicit ret:0: {response}")
    print(f"{stamp()} EV index={index} response={response}", flush=True)
    return response


@contextmanager
def bulb_shutter_session(
    p: Polaris,
    bulb_seconds: float,
    explicit_index: int | None = None,
    timeout: float = 10.0,
    ssh_host: str | None = None,
    expected_mode: int | None = None,
):
    """Select the long-exposure shutter for a capture and restore the prior index.

    ``ssh_host`` is forwarded to `prepare_bulb_shutter` so B mode can be decided
    from the camera's own exposure mode rather than the shape of the 268 list
    (#206).

    Yields ``(index, resolved_seconds)``. ``resolved_seconds`` is the duration of
    the shutter slot actually selected, or ``None`` in B mode where the collapsed
    list carries no duration; callers use it to size the capture timeout from what
    the camera will really do instead of what was typed (#207).
    """
    current, bulb_index, bulb_label, bulb_actual, started_in_bulb_slot = prepare_bulb_shutter(
        p, bulb_seconds, explicit_index, timeout, ssh_host, expected_mode
    )
    operation_error: BaseException | None = None
    # The body already reports the slot we want (dial on `B`, or a timed list
    # whose best index is the current index). Writing it anyway is not a no-op:
    # measured on device, `s:0;` over `V:0;R:00:00,;` answers `ret:-2`, which
    # this helper treats as a failure. Skip the write and the restore.
    already_selected = bulb_index == current
    try:
        if not already_selected:
            # We are writing a timed index; once applied the body reports the
            # timed list, so the readback must be checked in that coordinate
            # system (#209) — including the B -> timed transition from #208.
            set_shutter(p, bulb_index, timeout, expect_bulb_slot=False)
        print(
            f"{stamp()} BULB shutter_index={bulb_index} shutter_label={bulb_label!r} "
            f"shutter_seconds={bulb_actual} requested_seconds={bulb_seconds} "
            f"prior_index={current}"
            + (" (already selected, no write)" if already_selected else ""),
            flush=True,
        )
        yield bulb_index, bulb_actual
    except BaseException as exc:
        # Keep the capture/body/socket failure primary.  Restoration is
        # diagnostic cleanup and must never hide the event we are trying to
        # investigate.
        operation_error = exc
        raise
    finally:
        try:
            if not already_selected:
                # If we started on `B`, restoring the prior index moves the body
                # back onto the collapsed bulb list; verify in that coordinate
                # system so a `V:0` in the timed list is not mistaken for the B
                # slot (#209).
                set_shutter(p, current, timeout, expect_bulb_slot=started_in_bulb_slot)
                print(f"{stamp()} SHUTTER restored_index={current}", flush=True)
        except BaseException as restore_error:
            print(
                f"{stamp()} SHUTTER restore_failed secondary={type(restore_error).__name__}: "
                f"{restore_error}",
                file=sys.stderr,
                flush=True,
            )
            if operation_error is None:
                raise


def read_expected_sw(p: Polaris, expected: str, timeout: float = 10.0) -> str:
    """Read code 780 and require the exact app-visible firmware version."""
    p.send(780)
    response = p.wait_code(780, timeout)
    actual = field(response, "sw")
    if actual is None:
        raise RuntimeError(f"code 780 response has no sw field: {response}")
    print(f"{stamp()} FW_VERSION sw={actual} expected={expected}", flush=True)
    if actual != expected:
        raise RuntimeError(f"code 780 sw mismatch: expected {expected!r}, got {actual!r}")
    return actual


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.0.1")
    ap.add_argument("--port", type=int, default=9090)
    ap.add_argument("--bind", default="192.168.0.4")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--shot", action="store_true")
    ap.add_argument("--shot-timeout", type=float, default=180.0)
    ap.add_argument("--transfer-margin", type=float,
                    default=DEFAULT_TRANSFER_MARGIN_S,
                    help="seconds added to the exposure duration for transfer and "
                         "lifecycle notifications when deriving the capture timeout (#207)")
    ap.add_argument("--expected-files", type=int, choices=(1, 2),
                    help="authoritative output obligation required with --shot")
    ap.add_argument("--bulb-seconds", type=float,
                    help="requested long-exposure seconds; the shutter index is resolved from the "
                         "live command 268 list (K-3 III exposes no Bulb entry, max is 00-30)")
    ap.add_argument("--bulb-shutter-index", type=int,
                    help="optional override for the shutter index written through command 261")
    ap.add_argument("--expected-sw",
                    help="require this exact code-780 sw firmware version from the live device")
    ap.add_argument("--keep-preview", action="store_true",
                    help="app-path reproduction: leave live view running (start it if off) "
                         "instead of forcing preview off before the capture")
    ap.add_argument("--ev-index", type=int,
                    help="set the camera EV compensation to this option-list index via code 260 "
                         "before the capture (0=+5 .. 15=0 .. 30=-5 on the K-3 III)")
    ap.add_argument("--shutter-index", type=int,
                    help="set the camera shutter to this option-list index via code 261 before "
                         "the capture and LEAVE it set (app path); unlike --bulb-seconds this "
                         "does not wrap the shot in a bulb session")
    ap.add_argument("--timed-seconds", type=float, default=None,
                    help="select the shutter slot that IS this many seconds (resolved against "
                         "the live command 268 list, set through 261 and read back before the "
                         "capture). Fails if no slot matches exactly, so a timed case label is "
                         "backed by the shutter the camera actually reports (#203).")
    ap.add_argument("--require-exposure-mode", action="store_true",
                    help="qualification mode: refuse to capture unless the camera's own "
                         "exposure-mode-raw was read successfully. The default path stays "
                         "fail-open (a diagnostic must not break a capture), but a round that "
                         "cannot state which mode it shot in cannot claim that mode (#203).")
    ap.add_argument("--result-json", default=None,
                    help="write machine-readable facts about this run to PATH (written even "
                         "on failure) so a qualification runner can aggregate verdicts without "
                         "grepping prose (#203)")
    ap.add_argument("--list-shutters", action="store_true",
                    help="preflight: read the live command 268 shutter list and print it as "
                         "JSON, then exit without capturing. Lets a qualification runner "
                         "decide case applicability from what the camera actually offers "
                         "instead of silently skipping (#203)")
    ap.add_argument("--ssh-host", default=None,
                    help="SSH target used for the #192 file-exists check on a completion "
                         "timeout (default root@<host>)")
    ap.add_argument("--output-dir", default="/app/sd/normal",
                    help="device directory the SP captures are written to, for the file check")
    ap.add_argument("--file-check-wait", type=float, default=20.0,
                    help="after a completion timeout, poll for the expected new output set "
                         "up to this many seconds before reporting no-file (0 = check once)")
    ap.add_argument("--no-file-check", action="store_true",
                    help="report a completion timeout as FAIL without consulting the file "
                         "system (the pre-#192 behaviour)")
    ap.add_argument("--exposure-http-base", default=None,
                    help="base URL of the head's polaris-httpd for the #420 cached "
                         "exposure-mode read (default http://<host>:8090; pass 'off' to "
                         "disable and use only the SSH gphoto2 path)")
    args = ap.parse_args()
    if args.ssh_host is None and not args.no_file_check:
        args.ssh_host = f"root@{args.host}"
    # #420: point camera_exposure_mode at the head's HTTP cache by default so the B-mode
    # guard reads the loader's own dial without claiming USB. --exposure-http-base off (or
    # POLARIS_HTTPD_BASE=off) opts back into the SSH-only path.
    global EXPOSURE_MODE_HTTP_BASE
    base = args.exposure_http_base or os.environ.get("POLARIS_HTTPD_BASE")
    if base is None:
        base = f"http://{args.host}:8090"
    EXPOSURE_MODE_HTTP_BASE = None if base.lower() == "off" else base
    if not args.probe and not args.shot and not args.list_shutters:
        ap.error("choose --probe, --shot or --list-shutters")
    if args.shot and args.expected_files is None:
        ap.error("--shot requires --expected-files 1 or 2; photoFormat is not authoritative")
    if not math.isfinite(args.shot_timeout) or args.shot_timeout <= 0:
        ap.error("--shot-timeout must be finite and positive")
    if not math.isfinite(args.transfer_margin) or args.transfer_margin < 0:
        ap.error("--transfer-margin must be finite and non-negative")
    if not math.isfinite(args.file_check_wait) or args.file_check_wait < 0:
        ap.error("--file-check-wait must be finite and non-negative")
    if (args.bulb_seconds is not None and
            (not math.isfinite(args.bulb_seconds) or args.bulb_seconds <= 0)):
        ap.error("--bulb-seconds must be finite and positive")
    if args.bulb_seconds is not None and not args.shot:
        ap.error("--bulb-seconds requires --shot")
    if args.bulb_shutter_index is not None and args.bulb_seconds is None:
        ap.error("--bulb-shutter-index requires --bulb-seconds")
    if args.shutter_index is not None and args.bulb_seconds is not None:
        ap.error("--shutter-index (app path) conflicts with --bulb-seconds (canary path)")
    if args.timed_seconds is not None and not args.shot:
        ap.error("--timed-seconds requires --shot")
    if args.timed_seconds is not None and args.bulb_seconds is not None:
        ap.error("--timed-seconds (timed exposure) conflicts with --bulb-seconds (Bulb hold)")
    if args.timed_seconds is not None and args.shutter_index is not None:
        ap.error("--timed-seconds resolves the index itself; use one of the two")
    if (args.timed_seconds is not None and
            (not math.isfinite(args.timed_seconds) or args.timed_seconds <= 0)):
        ap.error("--timed-seconds must be finite and positive")
    # Automated testing is capped so a mistyped request cannot silently select a
    # very long slot: resolve_shutter_index() falls through to the longest entry
    # when nothing matches, and --bulb-seconds 1200 would otherwise reach the
    # camera as `20-00`. Enforced here, before any socket is opened, so a bad
    # request fails without touching the camera. Deliberate long-exposure runs
    # raise OPENPOLARIS_MAX_TEST_EXPOSURE instead.
    for which, value in (("--bulb-seconds", args.bulb_seconds),
                         ("--timed-seconds", args.timed_seconds)):
        try:
            check_test_exposure_limit(value, which)
        except ValueError as exc:
            ap.error(str(exc))
    if (args.ev_index is not None or args.keep_preview) and not args.shot:
        ap.error("--ev-index/--keep-preview require --shot")
    if args.expected_sw is not None and not (args.probe or args.shot):
        ap.error("--expected-sw requires --probe or --shot")

    p = Polaris(args.host, args.port, args.bind or None, timeout=10)
    # Defined before the try so the finally can always reach it.
    filecheck = DeviceFileCheck(
        None if args.no_file_check else args.ssh_host, args.output_dir)
    # Structured facts for a qualification runner. Populated as the run proceeds
    # and written in the finally block, so an aborted case still produces a record
    # -- a missing record must read as "did not run", never as "passed".
    result = {
        "status": "error",
        "rc": None,
        "verdict": None,
        "reason": "run did not complete",
        "expected_files": args.expected_files,
        "files": [],
        "mode_before": None,
        "mode_after": None,
        "expected_exposure_s": args.timed_seconds,
        "requested_bulb_s": args.bulb_seconds,
        "resolved_shutter_label": None,
        "resolved_shutter_s": None,
    }

    def write_result() -> None:
        if not args.result_json:
            return
        try:
            with open(args.result_json, "w") as handle:
                json.dump(result, handle, indent=2, sort_keys=True)
                handle.write("\n")
        except OSError as exc:
            print(f"{stamp()} RESULT-WRITE-FAILED {args.result_json}: {exc}", flush=True)

    try:
        # authenticate
        p.send(284)
        p.wait_code(284, 5)
        p.send(820)
        auth = p.wait_code(820, 12)
        if field(auth, "needed") == "1":
            raise RuntimeError("device requires a password")
        p.send(823, payload="app:openpolaris-canary-probe;ver:1;")

        # camera state (code 286 = camera info)
        p.send(286)
        cam = p.wait_code(286, 10)
        print(f"{stamp()} CAMERA {cam}", flush=True)
        state = field(cam, "state")
        photo_format = field(cam, "photoFormat")
        model = field(cam, "model")
        print(f"{stamp()} SUMMARY model={model} state={state} photoFormat={photo_format}", flush=True)

        if args.expected_sw is not None:
            read_expected_sw(p, args.expected_sw)

        # This connection may be talking to a different pgphoto instance
        # from the gate's earlier probe. Do not touch preview or shutter
        # until this session sees the camera ready.
        if args.shot and state != "1":
            reason = f"camera not ready (286 state={state})"
            print(f"{stamp()} PRECONDITION {reason}", flush=True)
            result.update(status="error", rc=EXIT_PRECONDITION,
                          verdict="camera-not-ready", reason=reason)
            return EXIT_PRECONDITION

        if args.probe:
            # Report the dial in a pure health check too. --probe never called
            # camera_exposure_mode() at all -- only --shot did -- so a run that printed
            # PROBE-DONE proved nothing about the mode the body is in, which is exactly
            # the datum #412 and the B-mode timed-shot guard need. Fail-open: an
            # unreadable dial stays None and the probe still passes.
            result["exposure_mode_raw"] = camera_exposure_mode(args.ssh_host)
            print(f"{stamp()} PROBE-DONE", flush=True)
            result["status"] = "pass"
            result["rc"] = 0
            result["reason"] = "preflight ok"
            return 0

        if args.list_shutters:
            # Applicability must be decided from what the camera reports, not from
            # a hard-coded table: the K-3 III tops out at 00-30 while other bodies
            # expose longer slots, and a case that silently SKIPs because a slot is
            # missing is indistinguishable from one that was never attempted (#203).
            # RD:1 is the CORRECT answer with the dial on B (#412): the collapsed
            # bulb list is read-only by design. Refusing it here left the one
            # diagnostic that correlates dial to shutter list unable to run in
            # exactly the state it must be observed in. Allowed for this read and
            # reported in the payload; write paths keep the strict default.
            current, options = shutter_options(p, allow_readonly=True)
            mode = camera_exposure_mode(args.ssh_host)
            blocker = timed_list_blocker(model, mode)
            slots = []
            for index, option in enumerate(options):
                duration = parse_shutter_seconds(option)
                slots.append({"index": index, "label": option,
                              "seconds": duration})
            payload = {
                "model": model,
                "current_index": current,
                "exposure_mode_raw": mode,
                "shutter_list_readonly": SHUTTER_OPTIONS_LAST_RD,
                "timed_list_blocker": blocker,
                "bulb_slot_list": is_bulb_slot_list(options),
                "options": options,
                # Preserve raw options for diagnosis, only advertise usable
                # timed candidates to run-qualification-round.sh.
                "slots": [] if blocker else slots,
            }
            print("SHUTTERS_JSON " + json.dumps(payload, sort_keys=True), flush=True)
            result["status"] = "pass"
            result["rc"] = 0
            result["reason"] = "shutter list read"
            return 0

        # #203: a qualification case must be able to state the mode it shot in.
        # The capture path stays fail-open by default; --require-exposure-mode
        # makes an unreadable mode a precondition failure with its own exit code,
        # so the runner can distinguish "the camera refused" from "we never knew
        # what the camera was doing".
        if args.shot:
            result["mode_before"] = camera_exposure_mode(args.ssh_host)
            if args.require_exposure_mode and result["mode_before"] is None:
                # Name the cause. "exposure-mode-raw could not be read" was true
                # but useless: on the live rig the real reason is that pgphoto owns
                # interface 0 and gphoto2 never reached the camera, which is a
                # different bug from a camera that answers with no such field.
                # qualification-verdict.py prints this string straight into its
                # PROBLEM line, so the round verdict now says why it is blocked.
                cause = EXPOSURE_MODE_LAST_REASON or "unknown"
                print(f"{stamp()} PRECONDITION exposure-mode-raw unavailable "
                      f"(cause={cause}); refusing to capture, because a case that "
                      f"cannot state its mode cannot claim it", flush=True)
                result["status"] = "error"
                result["rc"] = EXIT_PRECONDITION
                result["verdict"] = "mode-unavailable"
                result["reason"] = f"exposure-mode-raw could not be read: {cause}"
                return EXIT_PRECONDITION

            # On v134 a K-1 II returned a normal 56-slot list (1/4 s)
            # in B. The body exposed for 20 s even with bulb:0. Refuse
            # before touching preview, settings or the shutter. An explicit
            # Bulb trial still goes through the separate Bulb session.
            selecting = (args.shutter_index is not None or args.timed_seconds is not None
                         or args.bulb_shutter_index is not None)
            blocker = timed_list_blocker(model, result["mode_before"])
            if blocker and (selecting or (args.bulb_seconds is not None
                                          and result["mode_before"] is None)):
                print(f"{stamp()} PRECONDITION {blocker}", flush=True)
                result.update(status="error", rc=EXIT_PRECONDITION,
                              verdict="unverified-shutter-list", reason=blocker)
                return EXIT_PRECONDITION
            if args.bulb_seconds is None and result["mode_before"] in (9, 12):
                reason = ("body is in Bulb mode, where the 268 shutter list "
                          "may differ from the actual exposure. Select M for a timed shot.")
                print(f"{stamp()} PRECONDITION {reason}", flush=True)
                result.update(status="error", rc=EXIT_PRECONDITION,
                              verdict="bulb-mode-conflict", reason=reason)
                return EXIT_PRECONDITION

        if args.shot:
            # preview: app-path reproduction keeps live view running; the
            # default canary path forces it off (unchanged behaviour).
            p.send(292)
            preview = p.wait_code(292, 10)
            pv_state = field(preview, "state")
            print(f"{stamp()} PREVIEW initial_state={pv_state}", flush=True)
            if args.keep_preview:
                if pv_state != "1":
                    p.send(291, payload="state:1;")
                    started = p.wait_code(291, 15)
                    print(f"{stamp()} PREVIEW start_ack={started}", flush=True)
            elif pv_state != "0":
                p.send(291, payload="state:0;")
                stopped = p.wait_code(291, 15)
                print(f"{stamp()} PREVIEW stop_ack={stopped}", flush=True)
                p.send(292)
                confirmed = p.wait_code(292, 10)
                print(f"{stamp()} PREVIEW confirmed={confirmed}", flush=True)

            # app-path settings: camera-side EV/shutter via the app's own
            # commands, left in place (no bulb session, no restore).
            if args.ev_index is not None:
                set_ev(p, args.ev_index)
            if args.shutter_index is not None:
                _, options = shutter_options(p)
                set_shutter(p, args.shutter_index, expected_options=options)

            # A timed case must be shot on the shutter it claims. Resolve against
            # the live list (indices differ between bodies and between B/timed
            # shapes), write it, and let set_shutter's polled readback prove the
            # camera applied it before any capture is attempted (#203).
            timed_index = timed_label = None
            if args.timed_seconds is not None:
                _, options = shutter_options(p)
                timed_index, timed_label, _ = exact_shutter_index(
                    options, args.timed_seconds)
                print(f"{stamp()} TIMED requested={args.timed_seconds:g}s "
                      f"slot='{timed_label}' index={timed_index}", flush=True)
                set_shutter(p, timed_index, expect_bulb_slot=False, expected_options=options)
                result["resolved_shutter_label"] = timed_label

            # ONE capture
            shutter_context = (bulb_shutter_session(p, args.bulb_seconds, args.bulb_shutter_index,
                                                    ssh_host=args.ssh_host,
                                                    expected_mode=result["mode_before"] if is_k1ii(model) else None)
                               if args.bulb_seconds is not None else nullcontext())
            with shutter_context as ctx:
                # The session yields (index, resolved_seconds); nullcontext yields
                # None. Size the budget from the resolved duration when known (#207).
                resolved = ctx[1] if isinstance(ctx, tuple) else None
                if isinstance(ctx, tuple):
                    # bulb_shutter_session yields (index, resolved_seconds).
                    result["resolved_shutter_s"] = ctx[1]
                shot_timeout = effective_shot_timeout(
                    args.shot_timeout, args.bulb_seconds, resolved,
                    margin=args.transfer_margin,
                    timed_seconds=args.timed_seconds)
                if args.bulb_seconds is not None:
                    print(f"{stamp()} BULB requested_seconds={args.bulb_seconds} "
                          f"resolved_shutter_seconds={resolved} "
                          f"shot_timeout={shot_timeout}s", flush=True)
                else:
                    print(f"{stamp()} SHOT shot_timeout={shot_timeout}s", flush=True)
                # Snapshot before the shutter so new filenames can be compared
                # after a notification timeout. Caveat kept honest: a late
                # orphan write from a *previous* shot (#175/#176) landing in
                # this window is indistinguishable here from this shot's file;
                # the STALE-CANDIDATE logic in canary-two-shot covers that.
                filecheck.arm()
                p.send(264, subtype=4, payload=bulb_capture_payload(args.bulb_seconds))
                deadline = time.monotonic() + shot_timeout
                states: list[int] = []
                files: list[str] = []
                timed_out = False
                while True:
                    try:
                        code, payload = p.frame(deadline)
                    except (TimeoutError, socket.timeout):
                        timed_out = True
                        break
                    if code == 773:
                        path = field(payload, "path")
                        if path:
                            if path not in files:
                                files.append(path)
                                print(f"{stamp()} FILE {path}", flush=True)
                            if len(files) > args.expected_files:
                                print(f"{stamp()} EXCESS outputs={files}", flush=True)
                                break
                    elif code == 264:
                        value = field(payload, "state")
                        if value is None:
                            continue
                        try:
                            st = int(value)
                        except ValueError:
                            print(f"{stamp()} BAD-STATE {value!r}", flush=True)
                            break
                        states.append(st)
                        print(f"{stamp()} CAPTURE state={st} lifecycle={states}", flush=True)
                        if st < 0:
                            print(f"{stamp()} TERMINAL-FAILURE state={st}", flush=True)
                            break
                    if len(files) == args.expected_files:
                        stems = {posixpath.splitext(path)[0] for path in files}
                        if len(stems) != 1:
                            print(f"{stamp()} MISMATCHED output stems files={files}", flush=True)
                            break
                    if 4 in states and 0 in states and len(files) == args.expected_files:
                        print(f"{stamp()} PASS lifecycle={states} files={files}", flush=True)
                        break
                    # ignore other codes
                if timed_out:
                    # #192: a missing notification does not prove the capture
                    # produced no file. Require the complete expected SP_ set;
                    # a partial RAW+JPEG pair or unrelated new file is not PASS.
                    check_observed, new_files, on_disk = wait_for_expected_output_set(
                        filecheck, args.expected_files, args.file_check_wait
                    )
                    if on_disk and not any(state < 0 for state in states):
                        print(f"{stamp()} LATE-NOTIFICATION-BUT-FILE-PRESENT "
                              f"states={states} files={on_disk} "
                              "notification=absent verdict=success", flush=True)
                        print(f"{stamp()} PASS lifecycle={states} files={on_disk} "
                              "via=file-check", flush=True)
                        result.update(status="pass", rc=0, verdict="success",
                                      reason="file present, notification late",
                                      files=list(on_disk))
                        return 0
                    if any(state < 0 for state in states):
                        verdict = "terminal-state"
                    elif not check_observed:
                        verdict = "unknown"
                    elif new_files:
                        verdict = "partial-files"
                    else:
                        verdict = "no-file"
                    print(f"{stamp()} TIMEOUT verdict={verdict} states={states} "
                          f"notified_files={files} disk_files={new_files} "
                          "note=no 773/state:4 before deadline", flush=True)
                    result.update(status="fail", rc=1, verdict=verdict,
                                  reason=f"no completion before deadline ({verdict})",
                                  files=list(new_files or []))
                    return 1
                valid_stem = len({posixpath.splitext(path)[0] for path in files}) == 1
                ok = (4 in states and 0 in states and len(files) == args.expected_files
                      and valid_stem and not any(s < 0 for s in states))
                print(f"{stamp()} DONE states={states} files={files}", flush=True)
                if ok:
                    result.update(status="pass", rc=0, verdict="success",
                                  reason="lifecycle complete", files=list(files))
                else:
                    bad = [s for s in states if s < 0]
                    result.update(
                        status="fail", rc=1,
                        verdict=f"terminal-state:{bad[0]}" if bad else "incomplete-lifecycle",
                        reason=f"states={states} files={files}",
                        files=list(files))
                return 0 if ok else 1
    finally:
        filecheck.disarm()
        p.close()
        try:
            after = (camera_exposure_mode(args.ssh_host)
                     if args.shot and result.get("verdict") != "camera-not-ready" else None)
            if after is not None:
                result["mode_after"] = after
        except Exception:  # noqa: BLE001 - a diagnostic cannot fail the run
            pass
        write_result()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"{stamp()} FAIL {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
