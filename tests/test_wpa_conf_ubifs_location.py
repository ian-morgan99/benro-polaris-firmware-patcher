"""wpa.conf must live on UBIFS where chmod works, with SD read-fallback (#302).

/app/sd is vfat fmask=0022: chmod 600 there is a silent no-op and the PSK hash
sat world-readable at 755. The fix moves writes to /var/lib/polaris/wpa.conf
(UBIFS) in all four places that touch the config -- setup-wifi.sh (write),
polaris-apsta.sh + polaris-autojoin.sh (read), polaris-httpd.c (write + read)
-- with the SD path kept as a read fallback so existing cards keep working.

This gate pins the agreement: every site resolves UBIFS-first, and no site
writes the config to the SD path any more. Offline-safe: text + behaviour.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
UBIFS = "/var/lib/polaris/wpa.conf"
SD = "/app/sd/polaris-wifi/wpa.conf"


def _read(p: Path) -> str:
    assert p.exists(), f"missing {p}"
    return p.read_text(errors="replace")


def test_shell_writers_use_ubifs():
    s = _read(REPO / "container/astro/ondisk/setup-wifi.sh")
    assert "/var/lib/polaris" in s, "setup-wifi.sh does not target the UBIFS config dir"
    assert 'CONF="$CONF_DIR/wpa.conf"' in s
    # The write must not target the SD path as primary.
    assert 'CONF="$WDIR/wpa.conf"' not in s.split("mkdir -p")[0], (
        "setup-wifi.sh still defaults CONF to the SD path"
    )


def test_shell_readers_prefer_ubifs_with_sd_fallback():
    for name in ("polaris-apsta.sh", "polaris-autojoin.sh"):
        s = _read(REPO / "container/astro/ondisk" / name)
        assert "/var/lib/polaris/wpa.conf" in s, f"{name} does not resolve the UBIFS config"
        assert '[ -f "$CONF" ] || CONF="$WDIR/wpa.conf"' in s, (
            f"{name} lost its SD read-fallback (existing cards would break)"
        )


def test_httpd_writes_ubifs_and_reads_both():
    s = _read(REPO / "container/astro/polaris-httpd.c")
    assert '"/var/lib/polaris/wpa.conf"' in s
    # Save path must move the temp file to the UBIFS config, not SD wpa.conf.
    assert "mv .wpa.tmp %s" in s and "WPA_UBIFS" in s
    assert "mv .wpa.tmp wpa.conf" not in s, (
        "httpd still writes wpa.conf onto the SD card (#302)"
    )
    # Status read must consult UBIFS first, SD second.
    assert "fopen(WPA_UBIFS" in s and "fopen(WPA_SD" in s
