"""Tests for the #420 probe-side cached exposure-mode reader in scripts/canary-probe.py.

The acceptance criterion is that a probe on a live K-1 II, with pgphoto holding USB
interface 0, can determine exposure mode WITHOUT any USB claim and reports the cache age.
The mechanism is an HTTP GET to polaris-httpd's /api/exposure-mode (see
tests/test_exposure_mode_endpoint.py for the server side). These tests cover the probe
half: the reader parses the JSON, and camera_exposure_mode() prefers it over the SSH
gphoto2 path -- while the default (no base URL) keeps the old behaviour so existing
tests and callers are unaffected.

Offline-safe: no device, no network. The HTTP layer is faked at the urlopen boundary.
"""
from __future__ import annotations

import importlib.util
import io
import json
import urllib.error
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def load_probe():
    path = REPO / "scripts" / "canary-probe.py"
    spec = importlib.util.spec_from_file_location("canary_probe_http", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
        return False


def _patch_urlopen(monkeypatch, mod, payload=None, raise_exc=None):
    """Replace urllib.request.urlopen in the probe module with a canned response."""
    def fake_open(req, timeout=None):
        if raise_exc is not None:
            raise raise_exc
        body = json.dumps(payload).encode("utf-8")
        return _FakeResp(body)
    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_open)


def test_cached_reader_parses_available_cache(monkeypatch):
    mod = load_probe()
    _patch_urlopen(monkeypatch, mod, {
        "ok": True, "source": "cache", "available": True,
        "exposure_mode_raw": 9, "step": 3, "seconds": 0, "timer": 1,
        "changeable": 1, "software": 0, "readonly": 0, "generation": 42,
        "cached_at_epoch_ms": 1700000000000, "age_ms": 2500,
    })
    mode, age = mod.cached_exposure_mode("http://192.168.0.1:8090")
    assert mode == 9
    assert age == 2500


def test_cached_reader_no_base_returns_none():
    mod = load_probe()
    assert mod.cached_exposure_mode(None) == (None, None)
    assert mod.cached_exposure_mode("") == (None, None)


def test_cached_reader_reports_unavailable_as_none(monkeypatch):
    """available:false must not be mistaken for a usable mode; the caller falls back."""
    mod = load_probe()
    _patch_urlopen(monkeypatch, mod, {
        "ok": False, "source": "cache", "available": False,
        "reason": "no cached exposure mode; loader has not published one",
    })
    assert mod.cached_exposure_mode("http://192.168.0.1:8090") == (None, None)


def test_cached_reader_swallows_transport_errors(monkeypatch):
    """A diagnostic must never break a capture: unreachable endpoint -> (None, None)."""
    mod = load_probe()
    _patch_urlopen(monkeypatch, mod, raise_exc=urllib.error.URLError("refused"))
    assert mod.cached_exposure_mode("http://192.168.0.1:8090") == (None, None)


def test_cached_reader_rejects_malformed_body(monkeypatch):
    mod = load_probe()

    def fake_open(req, timeout=None):
        return _FakeResp(b"not json at all")
    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_open)
    assert mod.cached_exposure_mode("http://192.168.0.1:8090") == (None, None)


def test_camera_exposure_mode_prefers_cache_over_ssh(monkeypatch):
    """With a base URL set, the cache wins and NO gphoto2/SSH subprocess is launched --
    that is the whole point of #420 (no USB claim on a live body)."""
    mod = load_probe()
    monkeypatch.delenv("POLARIS_EXPOSURE_MODE_QUERY", raising=False)
    _patch_urlopen(monkeypatch, mod, {
        "ok": True, "available": True, "exposure_mode_raw": 9, "age_ms": 100,
    })

    def boom(*a, **k):
        raise AssertionError("SSH gphoto2 path must not run when the cache answers")
    monkeypatch.setattr(mod.subprocess, "run", boom)

    mod.EXPOSURE_MODE_HTTP_BASE = "http://192.168.0.1:8090"
    try:
        assert mod.camera_exposure_mode("root@192.168.0.1") == 9
        assert mod.EXPOSURE_MODE_LAST_REASON is None
    finally:
        mod.EXPOSURE_MODE_HTTP_BASE = None


def test_camera_exposure_mode_falls_back_when_cache_unavailable(monkeypatch):
    """Cache unreachable -> the documented SSH gphoto2 path still runs (fail-open)."""
    mod = load_probe()
    monkeypatch.delenv("POLARIS_EXPOSURE_MODE_QUERY", raising=False)
    _patch_urlopen(monkeypatch, mod, raise_exc=urllib.error.URLError("refused"))

    class Proc:
        returncode = 0
        stdout = "Label: pentaxconditions\nValue: state=0; exposure-mode-raw=1;\n"
        stderr = ""
    called = {}

    def fake_run(cmd, **kwargs):
        called["cmd"] = " ".join(cmd)
        return Proc()
    monkeypatch.setattr(mod.subprocess, "run", fake_run)

    mod.EXPOSURE_MODE_HTTP_BASE = "http://192.168.0.1:8090"
    try:
        assert mod.camera_exposure_mode("root@192.168.0.1") == 1
        assert "pentaxconditions" in called["cmd"], "SSH gphoto2 fallback must run"
    finally:
        mod.EXPOSURE_MODE_HTTP_BASE = None


def test_default_base_is_none_keeps_old_behaviour(monkeypatch):
    """The module default is no base URL, so direct callers/tests are unchanged."""
    mod = load_probe()
    assert mod.EXPOSURE_MODE_HTTP_BASE is None


def test_http_cache_works_with_no_ssh_target(monkeypatch):
    """--no-file-check leaves ssh_host=None. The cache read needs no SSH target at all,
    so it must still succeed. The ssh_host guard used to sit above the HTTP attempt,
    which made --no-file-check report 'no-ssh-target' and never try the cache -- the
    exact path #420 exists to provide."""
    mod = load_probe()
    monkeypatch.delenv("POLARIS_EXPOSURE_MODE_QUERY", raising=False)
    _patch_urlopen(monkeypatch, mod, {
        "ok": True, "available": True, "exposure_mode_raw": 9, "age_ms": 120,
    })

    def boom(*a, **k):
        raise AssertionError("no SSH may be attempted when the cache answers")
    monkeypatch.setattr(mod.subprocess, "run", boom)

    mod.EXPOSURE_MODE_HTTP_BASE = "http://192.168.0.1:8090"
    try:
        assert mod.camera_exposure_mode(None) == 9
        assert mod.EXPOSURE_MODE_LAST_REASON is None
    finally:
        mod.EXPOSURE_MODE_HTTP_BASE = None


def test_cache_unavailable_and_no_ssh_target_names_both_causes(monkeypatch):
    """With no cache and no SSH target the read fails open, but the reason must say
    the cache was unreachable too -- 'no-ssh-target' alone would send a reader looking
    for a missing --ssh-host instead of a head that is not serving /api/exposure-mode."""
    mod = load_probe()
    monkeypatch.delenv("POLARIS_EXPOSURE_MODE_QUERY", raising=False)
    _patch_urlopen(monkeypatch, mod, raise_exc=urllib.error.URLError("refused"))

    mod.EXPOSURE_MODE_HTTP_BASE = "http://192.168.0.1:8090"
    try:
        assert mod.camera_exposure_mode(None) is None
        assert mod.EXPOSURE_MODE_LAST_REASON == "cache-unavailable-and-no-ssh-target"
    finally:
        mod.EXPOSURE_MODE_HTTP_BASE = None


def test_no_base_and_no_ssh_target_keeps_reason_unchanged(monkeypatch):
    """With no base URL configured nothing changed for existing callers: the reason
    stays exactly 'no-ssh-target', which tests/test_canary_bulb.py asserts."""
    mod = load_probe()
    monkeypatch.delenv("POLARIS_EXPOSURE_MODE_QUERY", raising=False)
    assert mod.EXPOSURE_MODE_HTTP_BASE is None
    assert mod.camera_exposure_mode(None) is None
    assert mod.EXPOSURE_MODE_LAST_REASON == "no-ssh-target"
