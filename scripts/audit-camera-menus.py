"""Audit LF-numbered Mlog replies and writes without inferring iOS client state.

Each input starts with unknown menus. Last published means the head's output,
which may differ from what a specific client received or cached.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

SET = {258: 265, 259: 266, 260: 267, 261: 268, 276: 275}
ANSI = re.compile(r"\x1b\[[0-9;]*m")
SEND = re.compile(r"SP_SendMsgToApp success;type\[\d+\],code\[(\d+)\],val\[(.*)")
WRITE = re.compile(r"rcv msg from App\[\d+\]:type:(?P<kind>\d+);code:(\d+);val:(.*)")


def audit(lines):
    counts = Counter()
    latest = {}
    events = []
    for number, raw in enumerate(lines, 1):
        line = ANSI.sub("", raw).strip()
        if "usb_disconnect" in line or "FwVer:" in line:
            latest.clear()
        sent = SEND.search(line)
        if sent:
            code = int(sent[1])
            if code not in SET.values():
                continue
            payload = sent[2]
            old = latest.pop(code, None)
            match = re.fullmatch(r"RD:([01]);V:(-?\d+);R:([^;]*);\]", payload)
            if not match:
                counts["unparsed"] += 1
                events.append((number, code, "non-menu or incomplete"))
                continue
            counts["menus"] += 1
            choices = match[3].removesuffix(",").split(",")
            index = int(match[2])
            if "" in choices or not 0 <= index < len(choices):
                counts["invalid"] += 1
                events.append((number, code, "invalid menu", index, len(choices)))
                continue
            if len(set(choices)) != len(choices):
                counts["duplicates"] += 1
                events.append((number, code, "duplicate choices"))
            if old and old[0] != choices:
                events.append((number, code, "changed choices", len(old[0]), len(choices)))
            latest[code] = choices, match[1] == "1", number
            continue
        request = WRITE.search(line)
        if not request or int(request[2]) not in SET:
            continue
        code = int(request[2])
        if request["kind"] == "2" and request[3] == "-100":
            counts["probes"] += 1
            continue
        counts["writes"] += 1
        value = re.fullmatch(r"[a-zA-Z]+:(-?\d+);?", request[3])
        if not value:
            counts["unparsed_writes"] += 1
            events.append((number, code, "unparsed write"))
            continue
        idx = int(value[1])
        menu = latest.get(SET[code])
        if not menu:
            counts["unknown"] += 1
            events.append((number, code, "no prior menu", idx))
        elif menu[1] or not 0 <= idx < len(menu[0]):
            counts["conflicts"] += 1
            events.append((number, code, "locked or out of range", idx, menu[2]))
        else:
            counts["in_range"] += 1
    return dict(counts=counts, events=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    for path in parser.parse_args().logs:
        print(json.dumps(dict(file=path.name, **audit(
            path.read_bytes().decode(errors="replace").split("\n")))))
