"""One MJPEG frame can span multiple TCP reads, or share a read with another."""
import runpy
from pathlib import Path


def test_stream_counts_each_marker_pair_once(monkeypatch):
    probe = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                               "scripts/liveview-reliability.py"))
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
    total, frames, first, note = probe["open_stream"]("localhost", 8080, 10)
    assert total == sum(map(len, chunks))
    assert frames == 2
    assert first is not None
    assert note == "closed-by-peer"
