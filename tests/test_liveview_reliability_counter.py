"""One MJPEG frame can span multiple TCP reads, or share a read with another."""
import io
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/liveview-reliability.py"


def test_stream_counts_each_marker_pair_once(monkeypatch):
    probe = runpy.run_path(str(SCRIPT))
    chunks = [b"headers\xff", b"\xd8", b"\xffabc\xff", b"\xd9", b"headers",
              b"\xff\xd8\xffdef\xff\xd9\xff\xd8\xffunfinished", b""]

    class Stream:
        def __init__(self):
            self.chunks = iter(chunks)

        def recv(self, size):
            return next(self.chunks)

        def settimeout(self, timeout):
            pass

        def sendall(self, request):
            pass

        def close(self):
            pass

    monkeypatch.setattr(probe["socket"], "create_connection", lambda *a, **kw: Stream())
    trace = io.BytesIO()
    total, frames, first, note = probe["open_stream"]("localhost", 8080, 10, trace=trace)
    trace.seek(0)
    for chunk in chunks[:-1]:
        elapsed, size = trace.readline().split()
        assert 0 <= float(elapsed) <= 10
        assert trace.read(int(size)) == chunk
    assert not trace.read()
    assert total == sum(map(len, chunks))
    assert frames == 2
    assert first is not None
    assert note == "closed-by-peer"


def test_connect_refusal_is_a_missed_open(monkeypatch):
    probe = runpy.run_path(str(SCRIPT))

    def refuse(*args, **kwargs):
        raise ConnectionRefusedError()

    monkeypatch.setattr(probe["socket"], "create_connection", refuse)
    assert probe["open_stream"]("localhost", 8080, 8) == (
        0, 0, None, "oserror:ConnectionRefusedError")


def test_partial_read_does_not_restart_trial_deadline(monkeypatch):
    probe = runpy.run_path(str(SCRIPT))
    now = [0.0]
    timeouts = []

    def receive(size):
        if not now[0]:
            now[0] = 7.75
            return b"\xff\xd8\xff"
        now[0] = 8.01
        return b"\xff\xd9"

    stream = SimpleNamespace(recv=receive, settimeout=timeouts.append,
                             sendall=lambda req: None, close=lambda: None)
    monkeypatch.setattr(probe["socket"], "create_connection", lambda *a, **kw: stream)
    monkeypatch.setattr(probe["time"], "monotonic", lambda: now[0])
    assert probe["open_stream"]("localhost", 8080, 8) == (3, 0, None, "deadline")
    assert timeouts[-1] == 0.25


@pytest.mark.parametrize("initial,ack,first,final,passed", [
    ("0", "0", 1.16, "0", True),
    ("1", "0", 1.16, "1", True),
    ("0", "-1", 1.16, "0", False),
    ("0", "0", None, "0", False),
    ("0", "0", 1.16, "1", False),
    ("1", "0", 5.44, "1", False),
    ("1", "0", 2.001, "1", False),
])
def test_run_requires_accepted_preview_timely_delivery_and_restoration(
        monkeypatch, tmp_path, initial, ack, first, final, passed):
    main = runpy.run_path(str(SCRIPT))["main"]
    cp = main.__globals__["load_client"]()
    events = []
    replies = [(292, f"state:{initial};")]
    if initial == "0":
        replies.append((291, f"state:1;ret:{ack};"))
    if initial == "0" and ack == "0":
        replies.extend([(292, "state:1;"), (291, "state:0;ret:0;")])
    replies.append((292, f"state:{final};"))

    def wait(code, timeout):
        wanted, reply = replies.pop(0)
        assert code == wanted
        return reply

    def measure(*args):
        assert ack == "0"
        return (280, 0, None, "closed-by-peer") if first is None else (30000, 1, first, "")

    ctl = SimpleNamespace(send=lambda code, payload="": events.append((code, payload)),
                          wait_code=wait, close=lambda: events.append("closed"))
    cp.Polaris = lambda *a, **kw: ctl
    monkeypatch.setitem(main.__globals__, "load_client", lambda: cp)
    monkeypatch.setitem(main.__globals__, "open_stream", measure)
    path = tmp_path / "result.json"
    monkeypatch.setattr("sys.argv", ["liveview", "--trials", "1", "--settle", "0",
                                     "--max-first", "2", "--json", str(path)])
    assert main() == (0 if passed else 1)
    result = json.loads(path.read_text())
    assert result["passed"] is passed
    assert result["opens_with_frames"] == int(ack == "0" and first is not None)
    assert not replies and events[-1] == "closed"
    if initial == "1":
        assert (291, "state:0;") not in events


@pytest.mark.parametrize("status,body,expected", [
    (b"403", b"403: Forbidden!\nframe already sent", "http-403:frame-already-sent"),
    (b"403", b"Forbidden", "http-403"),
    (b"503", b"\xff\xd8\xfferror\xff\xd9", "http-503"),
])
def test_http_rejection_is_not_a_frame_or_silent_close(monkeypatch, status, body, expected):
    probe = runpy.run_path(str(SCRIPT))
    chunks = [b"HTTP/1.0 ", status + b" Error\r\n\r", b"\n" + body[:-3], body[-3:], b""]
    stream = SimpleNamespace(recv=lambda n, reads=iter(chunks): next(reads),
                             settimeout=lambda n: None, sendall=lambda b: None, close=lambda: None)
    monkeypatch.setattr(probe["socket"], "create_connection", lambda *a, **kw: stream)
    assert probe["open_stream"]("localhost", 8080, 8) == (
        sum(map(len, chunks)), 0, None, expected)


@pytest.mark.parametrize("times,end,ok,worst", [
    ([1, 4, 7], "timeout", True, 3),
    ([1, 4, 7], "closed-by-peer", False, 3),
    ([1, 4, 7], "reset", False, 3),
    ([1, 4, 7], "early-timeout", False, 3),
    ([1, 2], "timeout", False, 6),
    ([1, 6, 7], "timeout", False, 5),
    ([5], "timeout", False, 3),
    ([5, 5], "timeout", False, 3),
])
def test_sustained_delivery_checks_stalls_and_peer_exit(monkeypatch, tmp_path, times, end, ok, worst):
    main = runpy.run_path(str(SCRIPT))["main"]
    cp = main.__globals__["load_client"]()
    cp.Polaris = lambda *a, **kw: SimpleNamespace(
        send=lambda code: None, wait_code=lambda code, timeout: "state:1;", close=lambda: None)
    monkeypatch.setitem(main.__globals__, "load_client", lambda: cp)
    clock = [0.0]
    events = iter(times)

    def receive(size):
        instant = next(events, None)
        if instant is not None:
            clock[0] = instant
            return b"\xff\xd8\xffok\xff\xd9"
        if end == "early-timeout":
            raise TimeoutError()
        if end == "timeout":
            clock[0] = 8.0
            raise TimeoutError()
        if end == "reset":
            raise ConnectionResetError()
        return b""

    stream = SimpleNamespace(recv=receive, settimeout=lambda n: None,
                             sendall=lambda b: None, close=lambda: None)
    monkeypatch.setattr(main.__globals__["socket"], "create_connection", lambda *a, **kw: stream)
    monkeypatch.setattr(main.__globals__["time"], "monotonic", lambda: clock[0])
    path = tmp_path / "result.json"
    monkeypatch.setattr("sys.argv", ["liveview", "--trials", "1", "--per-trial", "8",
                                     "--settle", "0", "--max-first", "6", "--max-frame-gap", "3",
                                     "--wire-dir", str(tmp_path / "wire"), "--json", str(path)])
    assert main() == (0 if ok else 1)
    row = json.loads(path.read_text())["rows"][0]
    assert row["frame_times_s"] == times
    assert row["continuous"] is ok
    assert row["max_silence_s"] == worst


def test_saved_wire_audit_decodes_each_multipart_payload():
    image = pytest.importorskip("PIL.Image")
    audit = runpy.run_path(str(SCRIPT.with_name("liveview-wire-audit.py")))["audit"]
    buf = io.BytesIO()
    image.new("RGB", (72, 48)).save(buf, "JPEG")
    jpg = buf.getvalue()
    head = (b'HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace;'
            b'boundary="abc"\r\n\r\n--abc\r\n')

    def part(data):
        return (b"Content-Type: image/jpeg\r\nContent-Length: " + str(len(data)).encode()
                + b"\r\n\r\n" + data + b"\r\n--abc\r\n")

    def saved(data):
        return io.BytesIO(b"0.1 1\n" + data[:1] + f"0.5 {len(data)-1}\n".encode() + data[1:])

    assert not audit(saved(head))["frames"]
    result = audit(saved(head + part(jpg) * 2))
    assert not result["partial_tail"]
    assert [f["size"] for f in result["frames"]] == [(72, 48)] * 2
    assert audit(saved(head + part(jpg) + part(jpg)[:-10]))["partial_tail"]
    with pytest.raises(ValueError, match="length"):
        audit(saved(head + part(jpg).replace(b"Length: ", b"Length: 9")))
    with pytest.raises(OSError):
        audit(saved(head + part(b"\xff\xd8\xffbad\xff\xd9")))
    with pytest.raises(ValueError, match="truncated"):
        audit(io.BytesIO(b"0.5 3\n12"))


def test_saved_client_tcp_stream(tmp_path):
    """Full receiver-side TCP reassembly through tshark, including a split JPEG."""
    import hashlib
    import shutil
    import subprocess

    if not all(shutil.which(tool) for tool in ("tshark", "text2pcap")):
        pytest.skip("Wireshark command line tools unavailable")
    image = pytest.importorskip("PIL.Image")
    buf = io.BytesIO()
    image.new("RGB", (72, 48), color="green").save(buf, "JPEG")
    jpeg = buf.getvalue()
    head = (b"HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace;"
            b"boundary=abc\r\n\r\n--abc\r\n")
    part = b"Content-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpeg)
    messages = [("I", b"GET /preview HTTP/1.0\r\n\r\n"),
                ("O", head + part + jpeg[:23]), ("O", jpeg[23:] + b"\r\n--abc--\r\n")]
    rows = []
    for direction, packet in messages:
        rows.append(direction)
        for pos in range(0, len(packet), 16):
            rows.append(f"{pos:06x} " + packet[pos:pos+16].hex(" "))
        rows.append("")
    capture = tmp_path / "receiver.pcapng"
    subprocess.run(["text2pcap", "-q", "-D", "-4", "192.0.2.1,192.0.2.2",
                    "-T", "55001,8080", "-", str(capture)],
                   input="\n".join(rows), text=True, capture_output=True, check=True)
    audit_tcp = runpy.run_path(str(SCRIPT.with_name("liveview-wire-audit.py")))["audit_tcp"]
    report = audit_tcp(capture, 0)
    assert not report["partial_tail"]
    assert [f["sha256"] for f in report["frames"]] == [hashlib.sha256(jpeg).hexdigest()]
    assert report["frames"][0]["complete_s"] is None
    with pytest.raises(ValueError, match="initial HTTP"):
        audit_tcp(capture, 1)
