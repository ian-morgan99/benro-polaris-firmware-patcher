"""Offline #363 ARM replay. Run from the patcher root with the extracted v145 codec.

Private frames stay local. Only aggregate measurements go to stdout.
"""
import hashlib
import io
import json
from pathlib import Path
import runpy
import socket
import statistics
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageStat
from polaris_harness.preview import PreviewMode, PreviewOutcome, PreviewServer, read_preview_frame


audit = runpy.run_path("scripts/liveview-wire-audit.py")["audit_http"]
trial = Path("out/issue-363-ipad-crashes-20261231/preview")
codec = Path(sys.argv[1]).resolve(strict=True)
expected = "da58f3bd4e6a17dff2a9585b604ae378e9bc00a160804f8b207634d1bc750b0d"
if not __debug__ or hashlib.sha256(codec.read_bytes()).hexdigest() != expected:
    raise SystemExit("Require Python assertions and the v145 ARM libturbojpeg.so.0")
docker = ["docker", "run", "--rm", "--read-only", "--network", "none"]


def loopback(frame):
    # Harness envelopes are length-prefixed. HTTP was checked independently.
    server = PreviewServer(PreviewMode.DELAYED_JPEG, delay_ms=1, payload=frame)
    server.start()
    try:
        with socket.create_connection((server.host, server.port), timeout=2) as client:
            reply = read_preview_frame(client)
            assert reply.outcome == PreviewOutcome.VALID_JPEG and reply.payload == frame
    finally:
        server.stop()


def webkit(raw, count, directory):
    # Synthetic timing only. Repeat the first part at the end so WebKit can
    # advance past the final real frame without closing the connection.
    delimiter = b"\r\n--boundarydonotcross\r\n"
    parts = raw.split(delimiter)
    assert len(parts) == count + 2 and not parts[-1]
    wire = directory / "loopback.bin"
    with wire.open("wb") as f:
        for i, data in enumerate([*parts[:-1], parts[1]]):
            block = data + delimiter
            for pos in range(0, len(block), 997):
                chunk = block[pos:pos + 997]
                f.write(f"{i / 4} {len(chunk)}\n".encode() + chunk)
    output = subprocess.check_output(
        ["/usr/bin/python3", "-B", "scripts/liveview-webkit.py", "--wire", str(wire)],
        text=True, timeout=20)
    result = json.loads(output.splitlines()[-1])
    print(output.strip())
    assert result["seen"][:count] == list(range(count)) and not result["unmatched"]


def measure(name, inputs, outputs):
    ratios, luma, bottom = [], [], []
    for src, dst in zip(inputs, outputs, strict=True):
        ratios.append(len(dst) / len(src))
        with Image.open(io.BytesIO(src)) as a, Image.open(io.BytesIO(dst)) as b:
            diff = ImageChops.difference(a.convert("YCbCr"), b.convert("YCbCr"))
            luma.append(ImageStat.Stat(diff).rms[0])
            bottom.append(ImageStat.Stat(diff.crop((0, 460, 720, 480))).rms[0])
    print(f"{name} {len(inputs)} frames, payload bytes {sum(map(len, inputs))} -> "
          f"{sum(map(len, outputs))}, largest size ratio {max(ratios):.3f}, "
          f"luma RMS mean {statistics.mean(luma):.3f} max {max(luma):.3f}, "
          f"last 20 rows max {max(bottom):.3f}")


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    build = docker + [
        "--tmpfs", "/tmp:rw,exec,size=96m", "--entrypoint", "/bin/sh",
        "-v", f"{Path('container').resolve()}:/src:ro", "polaris-patcher", "-ec",
        "cd /src && arm-linux-gnueabi-gcc -O2 -mfloat-abi=soft -std=gnu11 "
        "-Wall -Wextra -Werror -Wno-unused-variable -Wno-unused-function "
        "-DREAL_CODEC -Itestdata test_stage2_mjpeg.c stage2_policy.c "
        "-o /tmp/mjpeg-arm -pthread -ldl && cat /tmp/mjpeg-arm",
    ]
    binary = root / "mjpeg-arm"
    binary.write_bytes(subprocess.check_output(build))
    binary.chmod(0o700)
    command = docker + [
        "--entrypoint", "/usr/bin/qemu-arm-static",
        "-v", f"{codec}:/app/lib/libturbojpeg.so.0:ro", "-v", f"{root}:/replay:ro",
        "polaris-patcher", "-L", "/usr/arm-linux-gnueabi", "/replay/mjpeg-arm",
    ]

    def replay(mode, frames, size=(720, 480)):
        paths = []
        for i, data in enumerate(frames):
            (root / str(i)).write_bytes(data)
            paths.append(f"/replay/{i}")
        raw = subprocess.check_output(command + [mode, *paths])
        if mode == "reject":
            assert len(frames) == 1 and not raw
            return
        payloads = []
        res = audit(raw, payloads=payloads)
        assert not res["partial_tail"] and len(payloads) == len(frames)
        assert raw.count(b"X-Timestamp: 0.000000\r\n\r\n") == len(frames)
        for part in res["frames"]:
            assert part["size"] == size
            assert part["sampling"] == (1 if mode == "convert" else 2)
        if mode == "bypass":
            assert payloads == frames
        # Independently require libav to produce the expected native format,
        # then convert to a common planar display format and count whole frames.
        fmt = "Y42B" if mode == "convert" else "I420"
        w, h = size
        pixels = subprocess.check_output([
            "gst-launch-1.0", "-q", "fdsrc", "fd=0", "!",
            "multipart/x-mixed-replace,boundary=boundarydonotcross", "!",
            "multipartdemux", "!", "jpegparse", "!", "avdec_mjpeg", "!",
            f"video/x-raw,format={fmt},width={w},height={h}", "!",
            "videoconvert", "!", "video/x-raw,format=I420", "!", "fdsink", "fd=1",
        ], input=raw.split(b"\r\n\r\n", 1)[1], timeout=20)
        assert len(pixels) == len(frames) * w * h * 3 // 2
        if frames is fresh and "--webkit" in sys.argv[2:]:
            webkit(raw, len(frames), root)
        return payloads

    fresh = [(trial / "direct" / f"frame-{i:03}.jpg").read_bytes() for i in range(1, 11)]
    for name, frames in [
        ("direct", fresh),
        ("v144-work", [Path(f"out/v144-work/frame-{i}.jpg").read_bytes() for i in range(12)]),
        ("v142-work", [Path(f"out/v142-work/frame-{i}.jpg").read_bytes() for i in range(6)]),
    ]:
        replay("bypass", frames)
        converted = replay("convert", frames)
        measure(name, frames, converted)
        if name == "direct":
            for frame in converted:
                loopback(frame)
            print("Harness loopback passed for all ten converted previews")
            if "--repeat" in sys.argv[2:]:
                # The same worker handles the entire sequence. Compare every
                # JPEG to its first-pass counterpart without retaining pixels.
                cycles = 30
                batch = command + ["convert"] + [f"/replay/{i}" for i in range(10)] * cycles
                stream = subprocess.check_output(batch, timeout=120)
                payloads = []
                res = audit(stream, payloads=payloads)
                assert not res["partial_tail"] and payloads == converted * cycles
                print(f"PASS {len(payloads)} consecutive ARM frames, no JPEG drift")
    k3 = [Path(f"out/k3-pc-20261227/endjpeg/frame-{i:03}.jpg").read_bytes() for i in range(1, 6)]
    replay("bypass", k3, size=(1080, 720))
    for invalid in (k3[0], fresh[0][:-2], fresh[0][:len(fresh[0]) // 2] + b"\xff\xd9"):
        replay("reject", [invalid])
    print("PASS five K-3 III bypasses, wrong geometry, missing EOI and truncated scan")
