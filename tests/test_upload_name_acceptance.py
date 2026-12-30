#!/usr/bin/env python3
"""#396: Gallery upload must accept real JPEG filenames and report why it refused.

Builds and runs the shipped polaris-httpd on 127.0.0.1, so the assertions are
against the binary we ship rather than a re-implementation of its checks. Skips
with a stated reason if gcc or webui generation is unavailable, so the gate says
why rather than going quiet.

Two defects, both reported by the issue and both pinned here:

1. test_upload_name_ok() allowed only [A-Za-z0-9._-]. "IMG_20261129 (1).jpg" --
   what a browser saves when you download the same file twice -- came back 400, so
   upload was broken for most real filenames.

2. Every refusal was text/plain while the client parsed JSON, so d.error was
   undefined and the user saw only "Upload failed." A broken feature that was also
   undiagnosable from the browser.

The allowlist widening is deliberately bounded, and the second half of these tests
pins what must STILL be refused. The name is concatenated into a filesystem path:
  - param() URL-decodes before validation, so %2F reaches the check as a literal
    '/' -- that ordering is load-bearing, hence the percent-encoded traversal case.
  - /app/sd is vfat (codepage=437, shortname=mixed) and rejects ? * < > : | at the
    syscall level; verified on the rig, where "q?.jpg" failed at touch(). Letting
    those through would move the failure to open() and report it as a 507.
  - non-ASCII is allowed because a UTF-8 name written to /app/sd was verified on
    the rig to read back byte-for-byte, so it round-trips rather than mangling.
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ASTRO = REPO / "container" / "astro"
EMBED = ASTRO / "embed_webui.py"
WEBUI = ASTRO / "webui"
SOURCES = [
    ASTRO / "polaris-httpd.c",
    ASTRO / "polaris-link.c",
    ASTRO / "polaris-jog.c",
    ASTRO / "polaris-prog.c",
    ASTRO / "polaris-astro.c",
]

# Structurally complete JPEG: SOI ... EOI. handle_test_upload() validates the
# first two and last two bytes, so a truncated or non-JPEG body must be refused.
FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"\x00\x10JFIF\x00\x01\x01\x00\x00\x01" \
    + b"\x00\x01\x00\x00" + b"\x11" * 64 + b"\xff\xd9"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _build(work: Path):
    """Return (binary, skip_reason). Never raises; caller turns a reason into a skip."""
    if shutil.which("gcc") is None:
        return None, "gcc unavailable"
    embed = subprocess.run([sys.executable, str(EMBED), str(WEBUI), str(work / "webui.h")],
                           capture_output=True, text=True)
    if embed.returncode != 0 or not (work / "webui.h").exists():
        return None, "could not generate webui.h: " + \
            (embed.stderr or embed.stdout).strip()[-200:]
    binary = work / "polaris-httpd"
    build = subprocess.run(["gcc", "-O0", "-I", str(work), "-o", str(binary)]
                           + [str(p) for p in SOURCES] + ["-lm"],
                           capture_output=True, text=True)
    if build.returncode != 0:
        return None, "polaris-httpd does not build on this host: " + \
            (build.stderr.strip().splitlines()[-1][:200] if build.stderr else "")
    return binary, None


class UploadName(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        work = Path(cls._tmp.name)
        cls.media = work / "media"
        cls.media.mkdir()
        cls.jpeg = work / "fixture.jpg"
        cls.jpeg.write_bytes(FAKE_JPEG)

        binary, reason = _build(work)
        if binary is None:
            cls._tmp.cleanup()
            raise unittest.SkipTest(reason)

        cls.port = _free_port()
        cls.proc = subprocess.Popen([str(binary), "--port", str(cls.port),
                                     "--media-root", str(cls.media)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", cls.port), timeout=0.5):
                    break
            except OSError:
                if cls.proc.poll() is not None:
                    raise unittest.SkipTest("polaris-httpd exited during startup")
                time.sleep(0.1)
        else:
            raise unittest.SkipTest("polaris-httpd never accepted a connection")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "proc", None):
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
        cls._tmp.cleanup()

    def post(self, name, body=FAKE_JPEG):
        url = f"http://127.0.0.1:{self.port}/api/test/upload?name=" + \
              urllib.parse.quote(name, safe="")
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "image/jpeg"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    # ---- the bug: real filenames must upload -------------------------------

    def test_space_and_parentheses_accepted(self):
        """The exact #396 case. Browsers produce this on every repeat download."""
        code, body = self.post("IMG_20261129 (1).jpg")
        self.assertEqual(code, 200, body)
        self.assertIn('"ok":true', body)

    def test_non_ascii_accepted_and_round_trips(self):
        """Verified on the rig that vfat here preserves UTF-8 bytes."""
        code, body = self.post("café.jpg")
        self.assertEqual(code, 200, body)
        self.assertIn("café.jpg", body)

    def test_mixed_realworld_names_accepted(self):
        for name in ["photo#3.jpg", "a,b.jpg", "shot[1].jpg", "it's here.jpg",
                     "final+v2@2x.jpg", "snap~1.jpg", "hey!.jpg"]:
            code, body = self.post(name)
            self.assertEqual(code, 200, f"{name} -> {code} {body}")

    # ---- what must STILL be refused ---------------------------------------

    def test_percent_encoded_traversal_refused(self):
        """param() decodes first, so %2F arrives as a literal '/' and is caught."""
        code, body = self.post("..%2F..%2Fetc%2Fpasswd.jpg")
        self.assertEqual(code, 400, body)
        self.assertIn('"ok":false', body)

    def test_literal_slash_and_backslash_refused(self):
        for name in ["a/b.jpg", "a\\b.jpg"]:
            code, body = self.post(name)
            self.assertEqual(code, 400, f"{name} -> {code} {body}")

    def test_dotdot_refused_even_without_separators(self):
        code, body = self.post("..hidden.jpg")
        self.assertEqual(code, 400, body)

    def test_hidden_name_refused(self):
        """A leading '.' would drop a dotfile into the media root."""
        code, body = self.post(".secret.jpg")
        self.assertEqual(code, 400, body)

    def test_control_bytes_refused(self):
        code, body = self.post("bad\nname.jpg")
        self.assertEqual(code, 400, body)

    def test_vfat_illegal_chars_refused(self):
        """vfat rejects these at the syscall; refusing here gives a real reason."""
        for name in ["q?.jpg", "star*.jpg", "lt<.jpg", "gt>.jpg", "col:on.jpg",
                     "pipe|.jpg"]:
            code, body = self.post(name)
            self.assertEqual(code, 400, f"{name} -> {code} {body}")

    def test_non_jpeg_extension_refused(self):
        code, body = self.post("notes.txt")
        self.assertEqual(code, 400, body)

    def test_name_without_alnum_refused(self):
        """'( ).jpg' would land as an effectively anonymous gallery entry."""
        for name in ["( ).jpg", " .jpg", "...jpg"]:
            code, body = self.post(name)
            self.assertEqual(code, 400, f"{name} -> {code} {body}")

    def test_overlong_name_refused(self):
        code, body = self.post("a" * 200 + ".jpg")
        self.assertEqual(code, 400, body)

    # ---- the second defect: refusals must be machine-readable -------------

    def test_refusal_is_json_with_a_reason(self):
        """The client parses JSON; text/plain meant d.error was undefined and the
        user saw only 'Upload failed.'"""
        code, body = self.post("q?.jpg")
        self.assertEqual(code, 400)
        import json
        parsed = json.loads(body)          # must parse, not merely contain a word
        self.assertFalse(parsed["ok"])
        self.assertIn("error", parsed)
        self.assertTrue(len(parsed["error"]) > 0)

    def test_empty_body_is_json(self):
        """content_length <= 0 is refused on the same branch as an oversized body,
        and still as JSON. Chosen over a real 32 MB POST: same code path, no wait."""
        code, body = self.post("empty.jpg", body=b"")
        self.assertEqual(code, 413, body)
        import json
        self.assertFalse(json.loads(body)["ok"])

    def test_incomplete_jpeg_is_json(self):
        code, body = self.post("trunc.jpg", body=FAKE_JPEG[:-2])
        self.assertEqual(code, 400, body)
        import json
        self.assertFalse(json.loads(body)["ok"])

    def test_dng_upload_and_gallery_preview(self):
        import json
        from dng_fixture import wrap_preview
        import io
        from PIL import Image
        encoded = io.BytesIO()
        Image.new("RGB", (720, 480)).save(encoded, "JPEG")
        preview = encoded.getvalue()
        dng = wrap_preview(preview)
        code, body = self.post("it's Orion (2).DNG", body=dng)
        self.assertEqual(code, 200, body)
        rel = json.loads(body)["path"]
        self.assertEqual((self.media / rel).read_bytes(), dng)
        query = urllib.parse.urlencode({"path": rel})
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/media/full?{query}") as r:
            self.assertEqual(r.headers.get_content_type(), "image/jpeg")
            self.assertEqual(r.read(), preview)
        for suffix in ("pef", "nef", "arw", "cr2"):
            raw = wrap_preview(preview, raw_format=suffix)
            code, body = self.post("field." + suffix, body=raw)
            self.assertEqual(code, 200, body)
            query = urllib.parse.urlencode({"path": json.loads(body)["path"]})
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/media/full?{query}") as r:
                self.assertEqual(r.read(), preview)
            code, _ = self.post("mislabeled.dng", body=raw)
            self.assertEqual(code, 400)
        code, _ = self.post("raw-only.dng", body=wrap_preview(preview, raw_only=True))
        self.assertEqual(code, 400)
        self.assertFalse(list(self.media.rglob("*raw-only.dng")))

    # ---- containment -------------------------------------------------------

    def test_files_land_only_under_test_input(self):
        self.post("contained (1).jpg")
        listing = sorted(p.relative_to(self.media).as_posix()
                         for p in self.media.rglob("*") if p.is_file())
        self.assertTrue(listing, "nothing was written at all")
        for rel in listing:
            self.assertTrue(rel.startswith("test-input/"), rel)
            self.assertNotIn("..", Path(rel).parts)


if __name__ == "__main__":
    unittest.main()
