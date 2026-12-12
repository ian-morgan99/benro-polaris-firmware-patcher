"""Focus jog/rack must send 262 mod:1;f:<0..6> (Benro Connect values), not 311.

Why this exists
---------------
The WebUI jog buttons sent `311 mode:1;adj:±1/±4`. Measured on the head, `311 adj:0`
costs 6989 ms (the ~7 s AF path) while `262 mod:1` jogs cost 11-17 ms. Benro Connect's
six buttons (ParameterItemLayout: left/right × fast/middle/slow, 300 ms repeat) send
`262 mod:1;f:` with far = 0/1/2 and near = 4/5/6 — steps 1/2/3, not 1/10/100.

`311` remains correct where it belongs: the AF sweep's relative adjust
(`autofocus.sh`) and the focus-stack programme (opcode 270). This gate covers only the
manual jog/rack buttons.

Terminology pinned here too: these buttons are **electronic focus drive** (motor-driven,
body in an AF mode), not true manual focus (hand-turning the ring, body switch in MF).
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WEBUI = REPO / "container" / "astro" / "webui"


def _read(p: Path) -> str:
    assert p.exists(), f"missing {p}"
    return p.read_text(errors="replace")


def test_jog_sends_262_not_311():
    js = _read(WEBUI / "app.js")
    m = re.search(r"function wireFocusRack\(\) \{.*?\n  \$\$\('\.rack, \.mf'\)\.forEach.*?\n  \}\);", js, re.S)
    assert m, "wireFocusRack jog wiring not found in app.js"
    body = m.group(0)
    assert "send(262" in body and "mod:1;f:" in body, (
        "focus jog does not send 262 mod:1;f: — it must match Benro Connect's buttons"
    )
    assert "send(311" not in body, (
        "focus jog still sends 311 (the ~7 s AF path). 311 belongs to the AF sweep's "
        "relative adjust, not to a manual jog that should answer in ~15 ms."
    )


def test_jog_coalesces_while_in_flight():
    """#403: identical jog repeats must not queue behind a slow link.

    Benro Connect polls MF at ~9 Hz (162 sends/18 s, median gap 0 s), which
    contends for the camera gate. Our hold-repeat is 300 ms by design, but
    while a send is in flight further ticks must be skipped, not queued.
    """
    js = _read(WEBUI / "app.js")
    m = re.search(r"function wireFocusRack\(\) \{.*?\n  \$\$\('\.rack, \.mf'\)\.forEach.*?\n  \}\);", js, re.S)
    assert m, "wireFocusRack jog wiring not found in app.js"
    body = m.group(0)
    assert "jogInFlight" in body, (
        "jog tick has no in-flight coalescing (#403): identical repeats queue "
        "behind a slow link and congest the camera gate"
    )
    assert "if (jogInFlight) return;" in body, (
        "jog tick does not skip while a send is in flight"
    )


def test_six_buttons_with_benro_connect_values():
    html = _read(WEBUI / "index.html")
    for cls in ("mf", "rack"):
        vals = re.findall(rf'class="ghost sm {cls}" data-f="(\d)"', html)
        assert sorted(vals) == ["0", "1", "2", "4", "5", "6"], (
            f".{cls} buttons carry data-f={vals}; Benro Connect uses far 0/1/2 and "
            f"near 4/5/6 (steps 1/2/3, 3 unused). Got {vals}."
        )
        adj = re.findall(rf'class="ghost sm {cls}" data-adj=', html)
        assert not adj, f".{cls} buttons still use data-adj (the old 311 wiring)"


def test_labels_say_electronic_focus_drive():
    html = _read(WEBUI / "index.html")
    assert "electronic" in html.lower() and "focus drive" in html.lower(), (
        "WebUI does not label the jog as electronic focus drive"
    )
    # The two instructional sites that previously said "manual focus" as an instruction
    # to the operator must now say AF mode / electronic drive.
    for stale in ("Set the camera to <b>manual focus</b>",
                  "Put the camera on <b>manual focus</b>"):
        assert stale not in html, (
            f"stale instruction still present: {stale!r}. Electronic focus drive needs "
            f"the body in an AF mode; telling the operator to set manual focus would "
            f"make every drive fail."
        )
