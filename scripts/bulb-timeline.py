#!/usr/bin/env python3
"""Report events for one Bulb request in paired, same-boot Mlog and Clog.

Supply the Mlog line number of the inbound 264 start. Use a single dated
log pair without a midnight crossing or clock reset. Never issues commands.
Times on untimestamped Clog rows are deliberately left unknown.
"""
import argparse
import json
import re
from pathlib import Path

CLOCK = re.compile(r'^\[?(\d\d):(\d\d):(\d\d)(?::(\d{3}))?\s')
REQUEST = re.compile(r'rcv msg from App\[\d+\]:type:2;code:264;val:state:([01]);')
IMAGE = re.compile(r'/(SP_\d+)\.(jpg|dng|pef)\b', re.I)
ANSI = re.compile(r'\x1b\[[0-9;]*m')


def rows(lines):
    last = None
    for number, line in enumerate(lines, 1):
        line = ANSI.sub('', line)
        match = CLOCK.match(line)
        if match:
            h, m, s, ms = map(int, match.groups('0'))
            last = ((h * 60 + m) * 60 + s) * 1000 + ms
        yield number, last, bool(match and match[4]), line


def timeline(mlog, clog, first, seconds=90):
    events = []
    start = stem = None
    files = set()
    for number, time, timed, line in rows(mlog):
        if number < first:
            continue
        request = REQUEST.search(line)
        if number == first:
            if not timed or not request or request[1] != '1' or 'bulb:' not in line:
                raise ValueError('expected a timestamped Bulb start from the app')
            start = time
            end = start + seconds * 1000
            events.append(('M', number, 0, 'request'))
            continue
        if time >= end or time < start:
            break
        if request and request[1] == '1':
            end = time
            break
        image = IMAGE.search(line)
        if request:
            label = 'stop-request'
        elif 'SP_sendMsg success;' in line and 'code[264],val[state:1;' in line and image:
            stem = image[1].upper()
            label = 'forwarded'
        elif 'SP_SendMsgToApp success;' in line:
            state = re.search(r'code\[264\],val\[state:(-?\d+)', line)
            if state:
                label = 'app-state-' + state[1]
            elif 'code[773]' in line and image and image[1].upper() == stem:
                files.add(image[0][1:].lower())
                label = 'matching-773'
            else:
                continue
        else:
            continue
        events.append(('M', number, time - start if timed else None, label))
    if start is None:
        raise ValueError('request outside supplied Mlog')
    markers = {
        '----bulb time start': 'bulb-start',
        '----bulb time end': 'bulb-end',
        'boundary=initiate-return ptp=0x2001': 'initiate-accepted',
        'recv_ipc_msg success;': 'ipc-stop',
        '----capture bulb get photo': 'get-photo',
        'PTP No Device': 'ptp-no-device',
        'getCameraConfig from local': 'local-config',
    }
    for number, time, timed, line in rows(clog):
        if time is None or time < start or time >= end:
            continue
        if 'camera-state: usb_present=0' in line:
            events.append(('C', number, time - start if timed else None, 'usb-absent'))
            break
        for marker, label in markers.items():
            if marker not in line:
                continue
            if label == 'ipc-stop' and 'code[264],val[state:0;' not in line:
                continue
            events.append(('C', number, time - start if timed else None, label))
            break
    return dict(events=events, matching_publications=sorted(files))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mlog', type=Path)
    parser.add_argument('clog', type=Path)
    parser.add_argument('first', type=int)
    args = parser.parse_args()
    with args.mlog.open(errors='replace', newline='\n') as m, args.clog.open(errors='replace', newline='\n') as c:
        print(json.dumps(timeline(m, c, args.first)))
