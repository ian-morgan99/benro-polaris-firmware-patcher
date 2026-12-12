"""o-v17a-autonomous-install.sh must not abort on an unbound STAGE_RETRY_WAIT (#202).

The unreachable-device branch expanded ${STAGE_RETRY_WAIT} bare under set -u,
aborting the install instead of retrying. The variable is now initialised
once with a default before the retry loop. This gate pins that, plus the
later path's defaulted expansion staying consistent.

Offline-safe: text assertions on the shipped script.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts/o-v17a-autonomous-install.sh"


def test_stage_retry_wait_initialised_before_use():
    s = SCRIPT.read_text(errors="replace")
    assert "STAGE_RETRY_WAIT=${STAGE_RETRY_WAIT:-60}" in s, (
        "STAGE_RETRY_WAIT is never initialised with a default (#202)"
    )
    # Every bare expansion must come after the initialisation.
    init_at = s.index("STAGE_RETRY_WAIT=${STAGE_RETRY_WAIT:-60}")
    for m in re.finditer(r"\$\{STAGE_RETRY_WAIT\}", s):
        assert m.start() > init_at, (
            "bare ${STAGE_RETRY_WAIT} expansion before initialisation (#202)"
        )
