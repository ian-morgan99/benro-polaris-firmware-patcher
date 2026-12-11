"""Opcode 263 (video record) must not be offered as a working control.

Why this exists
---------------
The WebUI had a record button that toggled local state and sent opcode 263. There is no
Pentax movie path in any layer:

* no movie widgets in the K-1 II config tree (`--list-config` shows none),
* no Pentax movie implementation in our camlib (every `moviequality` table in
  `camlibs/ptp2/config.c` is Nikon),
* no record/movie handler in pgphoto's decompilation.

So the button reported "recording" for a camera doing nothing. That is the same class of
dishonest capability statement this repo has been bitten by repeatedly (#257 HDMI, #309).

This gate pins three things so the button cannot quietly become live again without the
driver support landing first:

1. the button is disabled in the served markup,
2. the click handler refuses to toggle state while disabled,
3. the opcode table note says UNSUPPORTED rather than describing a working feature.

Re-enabling all three together is the signal that movie support actually landed.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WEBUI = REPO / "container" / "astro" / "webui"
HTTPD = REPO / "container" / "astro" / "polaris-httpd.c"


def _read(p: Path) -> str:
    assert p.exists(), f"missing {p}"
    return p.read_text(errors="replace")


def test_record_button_is_disabled_in_markup():
    html = _read(WEBUI / "index.html")
    m = re.search(r'<button id="rec"[^>]*>', html)
    assert m, "no #rec button in index.html -- if it was removed, remove this gate too"
    tag = m.group(0)
    assert "disabled" in tag, (
        f"record button is enabled: {tag!r}. Opcode 263 has no implementation in any "
        f"layer, so an enabled button offers a control that can only fail. Re-enable it "
        f"only together with driver movie support."
    )


def test_record_handler_refuses_to_toggle_while_disabled():
    js = _read(WEBUI / "app.js")
    m = re.search(r"\$\('#rec'\)\.addEventListener\('click'.*?\n  \}\);", js, re.S)
    assert m, "record click handler not found in app.js"
    body = m.group(0)
    assert ".disabled" in body, (
        "record handler does not check the disabled state, so it would toggle "
        "S.recording and send opcode 263 even with the button disabled in markup"
    )


def test_opcode_table_marks_263_unsupported():
    src = _read(HTTPD)
    m = re.search(r'\{\s*263,\s*"record".*?\}', src, re.S)
    assert m, "opcode 263 not found in the OPCODES table"
    note = m.group(0)
    assert "UNSUPPORTED" in note, (
        f"opcode 263 note does not say UNSUPPORTED: {note!r}. The table is what clients "
        f"read to learn what works; describing 263 as a working record control is a false "
        f"capability claim."
    )
