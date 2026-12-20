#!/usr/bin/env python3
"""Audit a private liveview-reliability.py --wire-dir open-N.bin offline.

Report complete MJPEG parts only. A timeout can cut a part short, so a
trailing fragment is inconclusive. No images or HTTP header values exported.
"""
import argparse
import hashlib
import io
import json
import math
import re
from email.parser import BytesHeaderParser
from pathlib import Path


def unpack(trace):
    stream = bytearray()
    ends = []
    while header := trace.readline(80):
        ts, size = header.split()
        ts, size = float(ts), int(size)
        if not math.isfinite(ts) or ts < (ends[-1][1] if ends else 0) or not 0 < size <= 65536:
            raise ValueError("invalid read record")
        data = trace.read(size)
        if len(data) != size:
            raise ValueError("truncated read record")
        stream.extend(data)
        ends.append((len(stream), ts))
    return bytes(stream), ends


def audit(trace):
    from PIL import Image, JpegImagePlugin

    stream, ends = unpack(trace)
    response, sep, body = stream.partition(b"\r\n\r\n")
    status, _, headers = response.partition(b"\r\n")
    msg = BytesHeaderParser().parsebytes(headers)
    boundary = msg.get_boundary()
    if (not sep or not re.match(rb"HTTP/1\.[01] 200\b", status)
            or msg.get_content_type() != "multipart/x-mixed-replace" or not boundary):
        raise ValueError("missing HTTP 200 multipart response")
    token = b"--" + boundary.encode("ascii")
    if not body.startswith(token + b"\r\n"):
        raise ValueError("missing first boundary")
    parts = body[len(token):].split(b"\r\n" + token)
    offset = len(stream) - len(body) + len(token)
    frames = []
    for part in parts[:-1]:
        head, sep, data = part[2:].partition(b"\r\n\r\n")
        msg = BytesHeaderParser().parsebytes(head)
        if (not part.startswith(b"\r\n") or not sep or msg.get_content_type() != "image/jpeg"
                or msg.get_all("Content-Length") != [str(len(data))]):
            raise ValueError(f"part {len(frames)+1} invalid headers or length")
        if not data.startswith(b"\xff\xd8\xff") or not data.endswith(b"\xff\xd9"):
            raise ValueError("bad JPEG framing")
        with Image.open(io.BytesIO(data), formats=["JPEG"]) as im:
            im.load()
            frames.append(dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                               size=im.size, sampling=JpegImagePlugin.get_sampling(im),
                               complete_s=next(t for n, t in ends if n >= offset + len(part))))
        offset += len(part) + 2 + len(token)
    return dict(frames=frames, partial_tail=parts[-1] not in (b"\r\n", b"--\r\n"))


def main():
    from PIL.Image import DecompressionBombError as ImageError
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    failed = False
    for path in parser.parse_args().files:
        try:
            with path.open("rb") as f:
                result = audit(f)
            failed |= not result["frames"] or result["partial_tail"]
        except (ValueError, OSError, ImageError) as e:
            result = {"error": str(e)}
            failed = True
        print(json.dumps(dict(trace=path.name, **result)))
    return int(failed)


if __name__ == "__main__":

    raise SystemExit(main())
