"""Device panel must show the secondary-network IP, labelled separately (#352).

/api/wifi already reports sta_ip (station/live address) and ap_ip separately.
The Device panel (780/781 + /api/version) showed neither, so the home-LAN
address was undiscoverable from the page. deviceRefresh() now fetches
/api/wifi as a third slot and renders:
  * 'Access point IP' from ap_ip
  * 'Secondary network IP' from sta_ip, or 'Not connected' when absent
    (never a stale/cached address).

Offline-safe: text assertions on the shipped app.js.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
APPJS = REPO / "container/astro/webui/app.js"


def _device_refresh_body() -> str:
    s = APPJS.read_text(errors="replace")
    m = re.search(r"function deviceRefresh\(\) \{.*?\n\}", s, re.S)
    assert m, "deviceRefresh() not found in app.js"
    return m.group(0)


def test_device_panel_fetches_wifi_status():
    body = _device_refresh_body()
    assert "fetch('/api/wifi'" in body, (
        "deviceRefresh does not fetch /api/wifi — secondary IP cannot be shown"
    )
    assert "netRows" in body, "deviceRefresh has no network slot in its render"


def test_secondary_ip_labelled_separately_from_ap():
    body = _device_refresh_body()
    assert "Secondary network IP" in body
    assert "Access point IP" in body
    assert "d.sta_ip" in body and "d.ap_ip" in body


def test_not_connected_not_stale_address():
    body = _device_refresh_body()
    assert "Not connected" in body, (
        "missing the disconnected state — a stale address must never be shown"
    )
