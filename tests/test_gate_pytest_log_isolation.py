"""Pre-release gate must not share its pytest log path between invocations.

The gate wrote the Python suite output to a fixed /tmp/prerelease-pytest.log.
A gate run concurrent with a candidate build's gate step overwrote the log
mid-read, producing a false RED ("no 'N passed' summary") on a green suite
(1288 passed, 2026-12-15). The gate now uses a per-invocation mktemp path.

Offline-safe: text assertions on the shipped gate script.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "tests/run_prerelease_gate.sh"


def test_gate_uses_per_invocation_pytest_log():
    s = GATE.read_text(errors="replace")
    assert "mktemp /tmp/prerelease-pytest.XXXXXX.log" in s, (
        "gate must allocate its pytest log per invocation (mktemp)"
    )
    assert 'PY_LOG=$(mktemp' in s
    # The fixed shared path must not be used as the log destination (the
    # race). It may still appear in comments documenting the defect.
    assert "> /tmp/prerelease-pytest.log" not in s, (
        "gate still redirects pytest output to the fixed shared log (race)"
    )
    assert "grep -oE '[0-9]+ passed' /tmp/prerelease-pytest.log" not in s
    # The summary count is read from the per-invocation log.
    assert 'grep -oE \'[0-9]+ passed\' "$PY_LOG"' in s
