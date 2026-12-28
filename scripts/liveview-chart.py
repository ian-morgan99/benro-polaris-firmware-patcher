#!/usr/bin/env python3
"""Opt-in workstation chart and bounded local replay. Only synthetic images are used."""

import argparse
import base64
import hashlib
import io
import itertools
import json
import multiprocessing
import resource
import socket
import struct
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZES = (16384, 65537, 24576, 65536, 30000, 65535, 32767, 49152, 32768, 40000, 32769)
CLOCK = time.monotonic
BOUND = b"--boundarydonotcross\r\n"


def chart(i):
    im = Image.new("RGB", (720, 480), "#333333")
    d = ImageDraw.Draw(im)
    for k, colour in enumerate(
        ("white", "yellow", "cyan", "lime", "magenta", "red", "blue", "black")
    ):
        d.rectangle((90 * k, 32, 90 * k + 89, 128), colour)
    step = 8 if i % 2 else 48
    for x in range(0, 720, step):
        d.line((x, 140, x, 448), "#606060")
    for y in range(140, 449, step):
        d.line((0, y, 719, y), "#606060")
    for k in range(10):
        d.text((6, 145 + k * 30), f"{k:02d}")
    d.ellipse((220, 148, 500, 428), outline="white", width=4)
    for x, y, label in ((3, 2, "TL"), (690, 2, "TR"), (3, 455, "BL"), (690, 455, "BR")):
        d.text((x, y), label)
    counter = Image.new("L", (42, 16))
    ImageDraw.Draw(counter).text(
        (1, 1), f"{i:05d}", fill=255, font=ImageFont.load_default()
    )
    im.paste(counter.resize((210, 80)), (255, 248))
    return im


def fixture(i):
    size = SIZES[i % len(SIZES)]
    im = chart(i)
    for q in (90, 70, 50, 30, 15, 5):
        fp = io.BytesIO()
        im.save(fp, "JPEG", quality=q, subsampling=i % 3, optimize=True)
        data = fp.getvalue()
        pad = size - len(data)
        if pad >= 4:
            # Length-bearing COM, never trailing filler. Include marker-like text.
            comment = b"\xff\xd9\xff\xd8".ljust(pad - 4, b"x")[: pad - 4]
            result = (
                data[:2] + b"\xff\xfe" + struct.pack(">H", pad - 2) + comment + data[2:]
            )
            assert pixels(result)[0] == pixels(data)[0] and len(result) == size
            return result, q
    raise ValueError(size)


def pixels(data):
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        assert im.size == (720, 480)
        return hashlib.sha256(im.tobytes()).hexdigest(), im.layer


def schedule(rate):
    if rate.isdigit() or rate == "0.5":
        return [i / float(rate) for i in range(30)]
    # Ideal admissions at the earliest permitted instant, not a device trace.
    gaps = [2, 1, 1, 0.5, 0.5] if rate == "v142" else [2, 2, 1, 1, 0.5, 0.5]
    starts = [0.0]
    for i in range(29):
        starts.append(starts[-1] + (gaps[i] if i < len(gaps) else 0.25))
    return [t + (1.632 if not i else 0.003) for i, t in enumerate(starts)]


def available():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1])


def run(job):
    output, rate, delay = job
    rows = []
    times = schedule(rate)
    tx, rx = socket.socketpair()
    tx.settimeout(3)
    rx.settimeout(3)
    tx.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
    # Independent reader, one bounded socket buffer. A delay models processing only.
    import threading

    sent = []
    start = CLOCK()
    cpu = time.process_time()

    def writer():
        with tx:
            for i, (data, quality) in enumerate(FRAMES):
                time.sleep(max(0, start + times[i] - CLOCK()))
                wire = (
                    BOUND
                    + b"Content-Type: image/jpeg\r\nContent-Length: %d\r\nX-Timestamp: 0.000000\r\n\r\n"
                    % len(data)
                    + data
                    + b"\r\n"
                )
                view = memoryview(wire)
                count = 0
                begin = CLOCK()
                while view:
                    n = tx.send(view)
                    if not n:
                        raise ConnectionError()
                    view = view[n:]
                    count += 1
                sent.append((begin, CLOCK(), count - 1))

    thread = threading.Thread(target=writer)
    thread.start()
    with rx, rx.makefile("rb", buffering=997) as f:
        for i, (data, quality) in enumerate(FRAMES):
            if f.readline() != BOUND:
                raise ValueError("lost boundary")
            if f.readline() != b"Content-Type: image/jpeg\r\n":
                raise ValueError("type")
            length = int(f.readline().split()[1])
            if f.readline() != b"X-Timestamp: 0.000000\r\n" or f.readline() != b"\r\n":
                raise ValueError("header")
            got = f.read(length)
            received = CLOCK()
            if f.read(2) != b"\r\n":
                raise ValueError("truncated frame")
            digest, factors = pixels(got)
            time.sleep(delay / 1000)
            rows.append(
                {
                    "frame": i + 1,
                    "generation": 1,
                    "client": "Pillow",
                    "target": start + times[i],
                    "received": received,
                    "finished": CLOCK(),
                    "expected": len(data),
                    "actual": len(got),
                    "soi": got.find(b"\xff\xd8"),
                    "eoi": got.rfind(b"\xff\xd9"),
                    "geometry": [720, 480],
                    "sampling": factors,
                    "quality": quality,
                    "same": got == data,
                    "decoded": digest,
                    "sha256": hashlib.sha256(got).hexdigest(),
                    "available_kib": available(),
                    "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                }
            )
        if f.read(1):
            raise ValueError("unexpected data")
    thread.join()
    elapsed = CLOCK() - start
    if len(sent) != 30 or len(rows) != 30:
        raise RuntimeError("incomplete replay")
    for row, (begin, end, partial) in zip(rows, sent):
        row.update(
            send=begin,
            sent=end,
            partial=partial,
            pending=sum(b <= row["received"] < e for b, e, _ in sent),
        )
    errors = [r for r in rows if not r["same"]]
    jitter = [
        abs((b["received"] - a["received"]) - (b["target"] - a["target"]))
        for a, b in itertools.pairwise(rows)
    ]
    (output / f"{rate}-{delay}.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows)
    )
    return {
        "rate": rate,
        "delay_ms": delay,
        "received": len(rows),
        "mismatch": len(errors),
        "first_bad": errors[:1],
        "max_jitter_ms": round(max(jitter) * 1000, 2),
        "cpu_pct": round(100 * (time.process_time() - cpu) / elapsed, 2),
        "peak_kib": max(r["rss_kib"] for r in rows),
        "min_available_kib": min(r["available_kib"] for r in rows),
        "partial": sum(r["partial"] for r in rows),
        "incomplete": sum(r["expected"] != r["actual"] for r in rows),
        "dropped": len(FRAMES) - len(rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--probe", type=Path, help="Optional host liveview-driver-probe executable"
    )
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    FRAMES = [fixture(i) for i in range(30)]
    # Standalone target for photographing a changing chart during client tests.
    images = []
    for i, (data, _) in enumerate(FRAMES):
        if args.probe:
            subprocess.run([args.probe.resolve()], input=data, check=True, timeout=3)
        images.append("data:image/jpeg;base64," + base64.b64encode(data).decode())
    (args.output / "chart.html").write_text(
        """<!doctype html><style>
    body{margin:0;background:black}img{width:100vw;height:100vh;object-fit:contain}
    time{position:absolute;bottom:6%;left:37%;font:3vw monospace;color:white;background:black}
    </style><img><time></time><script>
    const images="""
        + json.dumps(images)
        + """; let n=0;
    function draw(){
      document.querySelector('img').src=images[n%images.length];
      document.querySelector('time').textContent=String(n++).padStart(6,'0');
    } draw(); setInterval(draw,100);
    </script>"""
    )
    jobs = [
        (args.output, rate, delay)
        for rate in ("v141", "v142", "0.5", "1", "2", "5", "10", "15")
        for delay in (0, 85)
    ]
    with multiprocessing.get_context("fork").Pool(8) as pool:
        results = pool.map(run, jobs)
    (args.output / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    if any(r["mismatch"] for r in results):
        raise SystemExit(1)
