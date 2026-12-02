#!/usr/bin/env python3
"""Which layer refuses shutter -2110? Fresh sessions, occurrence-counted trace correlation.

Findings that narrowed the problem (all on a healthy K-1 II, health proven by a real capture):
  * shutter DOES work -- the earlier "never returns ret:0" claim was wrong;
  * not value-specific: index 25 failed 5/5 in one session and succeeded 5/5 in another;
  * not preview-state dependent in the direction the 21 Nov handover claimed (interleaved sweep:
    preview ON 24/24 ok, preview OFF 22/24 ok);
  * the only reliable pattern is that failures cluster at the START of a fresh session.

So each attempt opens a NEW socket and writes immediately. The stage2 trace logs every call reaching
the pgphoto<->libgphoto2 boundary as `[stage2] setCameraConfig key=3 value="N" ret=R`. Those lines
repeat verbatim, so correlation must count occurrences: diffing sets of identical strings silently
reports "no new line" for a write that did reach the driver, which is exactly what an earlier version
of this script got wrong.

  * refusal with no corresponding trace occurrence -> pgphoto refused before entering the driver;
  * refusal with a corresponding trace occurrence  -> the refusal came from below pgphoto.
"""
import re
import socket
import subprocess
import time

HOST, PORT = "192.168.0.1", 9090
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "root@192.168.0.1"]
SESSIONS = 3
WRITES_PER_SESSION = 4


def trace_count() -> int:
    """Total traced SET calls across every Clog file.

    /app/Clog.txt rotates to 0 bytes and new lines land in /app/sd/system/log/Clog_NNNNNN.log, so
    counting only Clog.txt returns 0 and makes a write that DID reach the driver look like it never
    left pgphoto. Count occurrences across all files; a negative delta means rotation dropped files
    mid-measurement, which is unknown rather than zero.
    """
    out = subprocess.run(
        SSH + ["grep -rah -- 'setCameraConfig key=' /app/Clog.txt "
               "/app/sd/system/log/Clog_*.log 2>/dev/null | wc -l"],
        capture_output=True, text=True, timeout=45).stdout
    m = re.search(r"(\d+)", out)
    return int(m.group(1)) if m else 0


def trace_recent(n=3):
    """Most recent traced calls, across every Clog file.

    /app/Clog.txt rotates to 0 bytes while new lines land in /app/sd/system/log/Clog_NNNNNN.log, so
    grepping only Clog.txt returns nothing and looks like "no traced calls happened" when they did.
    Same trap as trace_count (docs/KNOWN-FALSE-ALARMS.md #12).

    Files are iterated OLDEST to NEWEST (ls -t reversed with tac -- BusyBox has no `tail -r`) so the
    final `tail` yields the genuinely newest lines. Iterating newest-first and then tailing returns the
    oldest file's tail: measured, that returned pre-reboot tid=20755 lines instead of the current ones.
    """
    cmd = ("strip() { tr -d '\033' | sed 's/\\[[0-9;]*m//g'; }; "
           'for f in $(ls -t /app/Clog.txt /app/sd/system/log/Clog_*.log 2>/dev/null | tac); do '
           '  grep -ahE "setCameraConfig key=" "$f" 2>/dev/null | strip; '
           'done | tail -' + str(n))
    out = subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=45).stdout
    return [ln.strip()[-70:] for ln in out.splitlines() if "setCameraConfig key=" in ln]


# The Pentax Conditions dump (print_widget[1712]) carries exposure-mode-raw and Tv-changeable, which is
# the most promising lead found so far: a dump 43 s before the 17:20 refusals read `exposure-mode=Bulb`
# with `Tv-changeable=no` -- literally "shutter speed cannot be changed". It is NOT per-operation (about
# two dumps per rotated log, none on demand; querying 268/267/275/286/292/258/257 each produced zero),
# so this returns the most recent dump and its age. Age is what matters: a dump minutes old brackets the
# write, a dump an hour old does not. Never treat "no dump nearby" as evidence about the dial.
DIAL_STALE_S = 900  # older than this does NOT bracket the write; report it, do not trust it


def dial_state():
    """Return (age_seconds, raw, mode, tv_changeable) of the newest available dump, or None.

    Files are walked newest-first by mtime and the last dump inside that file is used. Sorting dump
    clock-times across files would merge different days -- rotated logs here span Dec 1 and Dec 2, and
    that exact conflation produced two wrong published conclusions (docs/KNOWN-FALSE-ALARMS.md #13).
    BusyBox grep emits ANSI colour codes which corrupt downstream parsing, so they are stripped first.
    """
    cmd = ("strip() { tr -d '\033' | sed 's/\\[[0-9;]*m//g'; }; "
           'for f in $(ls -t /app/Clog.txt /app/sd/system/log/Clog_*.log 2>/dev/null); do '
           '  line=$(grep -ahE "exposure-mode-raw=[0-9]+;" "$f" 2>/dev/null | strip | tail -1); '
           '  if [ -n "$line" ]; then echo "$line"; break; fi; '
           "done")
    out = subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=45).stdout
    line = next((ln for ln in out.splitlines() if "exposure-mode-raw=" in ln), "")
    if not line:
        return None
    tmatch = re.search(r"(\d{2}):(\d{2}):(\d{2})", line)
    raw = re.search(r"exposure-mode-raw=(\d+)", line)
    mode = re.search(r"exposure-mode=([A-Za-z]+)", line)
    tv = re.search(r"Tv-changeable=([a-z]+)", line)
    if not tmatch or not raw:
        return None
    hh, mm, ss = (int(x) for x in tmatch.groups())
    now = time.localtime()
    age = (now.tm_hour - hh) * 3600 + (now.tm_min - mm) * 60 + (now.tm_sec - ss)
    if age < 0:
        # Either the dump predates midnight or the device clock differs from this host. Either way the
        # age is not trustworthy, so report unknown rather than wrapping it into a plausible number.
        return (None, raw.group(1), mode.group(1) if mode else "?", tv.group(1) if tv else "?")
    return (age, raw.group(1), mode.group(1) if mode else "?", tv.group(1) if tv else "?")


def dial_note(state) -> str:
    if state is None:
        return "dial=unknown(no dump in any Clog)"
    age, raw, mode, tv = state
    if age is None:
        return (f"dial={mode}(raw={raw}) Tv-changeable={tv} dump_age=unknown"
                "  [cross-midnight or clock skew; cannot bracket this write]")
    tag = f"  [STALE >{DIAL_STALE_S}s: does NOT bracket this write]" if age > DIAL_STALE_S else ""
    return f"dial={mode}(raw={raw}) Tv-changeable={tv} dump_age~{age}s{tag}"


def main() -> int:
    refusals = []
    ok = 0
    for sess in range(SESSIONS):
        s = socket.create_connection((HOST, PORT), timeout=10)
        s.settimeout(5.0)

        def send(code, payload="-100", sub=2):
            s.sendall(f"1&{code}&{sub}&{payload}#".encode("ascii"))

        def want(code, sec=7.0):
            # Wait out the whole deadline; the daemon idles between pushes.
            end = time.time() + sec
            while time.time() < end:
                try:
                    raw = s.recv(8192)
                except socket.timeout:
                    continue
                if not raw:
                    return None
                for line in raw.decode("ascii", "replace").split("#"):
                    if line.startswith(f"{code}@"):
                        return line
            return None

        def ret(line):
            m = re.search(r"ret:(-?\d+)", line or "")
            return m.group(1) if line and m else ("TIMEOUT" if not line else "no-ret")

        t0 = time.monotonic()
        send(820); want(820)
        send(823, "app:openpolaris-agent;ver:1;"); time.sleep(0.4)
        cam = ""
        for _ in range(3):
            send(286)
            cam = want(286, 5) or ""
            if "state:1" in cam:
                break
        if "state:1" not in cam:
            print(f"session {sess}: camera not ready ({cam[:60]}); stopping")
            s.close()
            break

        send(268)
        lst = want(268, 8) or ""
        m = re.search(r"R:([^;]*)", lst)
        opts = [x for x in (m.group(1).split(",") if m else []) if x]
        cur = re.search(r"V:([^;]*)", lst)
        cur_i = int(cur.group(1)) if cur and cur.group(1).isdigit() else 0
        alts = [i for i in range(len(opts)) if i != cur_i][:2] or [cur_i]
        print(f"\n--- session {sess}: V={cur_i} targets={alts} | {dial_note(dial_state())} ---",
              flush=True)

        for k in range(WRITES_PER_SESSION):
            v = alts[k % len(alts)]
            before = trace_count()
            send(261, f"s:{v};")
            r = ret(want(261))
            el = round(time.monotonic() - t0, 2)
            time.sleep(0.5)
            delta = trace_count() - before
            if delta < 0:
                # Rotation dropped files between the two counts: unknown, not "no driver call".
                delta = max(delta, 0)
                print("  note: Clog rotated during measurement; driver_calls is unreliable here",
                      flush=True)
            dial = dial_state()
            print(f"  t={el:5.2f}s s:{v} -> ret={r:<7} driver_calls={delta} | {dial_note(dial)}",
                  flush=True)
            if r == "0":
                ok += 1
            else:
                refusals.append((sess, k, v, r, el, delta, dial))
            time.sleep(0.6)

        send(261, f"s:{cur_i};"); want(261)
        s.close()
        time.sleep(2)

    print(f"\n=== {ok} ok / {len(refusals)} refused ===")
    if not refusals:
        print("  no refusal reproduced across these sessions; layer still unattributed")
    for sess, k, v, r, el, delta, dial in refusals:
        layer = ("BEFORE the driver (no setCameraConfig call)" if delta == 0
                 else "reached the driver; refusal came from below pgphoto")
        print(f"  session{sess} write#{k} s:{v} ret={r} t={el}s driver_calls={delta} -> {layer}")
        print(f"      {dial_note(dial)}")
    if refusals:
        print("\n  dial readings are the NEAREST dump, not a per-write sample: check dump_age before "
              "using them.\n  A refusal near Bulb/Tv-changeable=no is a lead to test by moving the dial "
              "to M and re-running,\n  not proof -- refusals were also observed minutes after a dump "
              "showing Manual/Tv=yes.")
    print("recent traced calls:", trace_recent(3))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
