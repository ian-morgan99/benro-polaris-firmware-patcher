"""Direct native matcher must honour --cpulimit as a wall-clock deadline (#254).

polaris-solve-independent.c previously advanced past --cpulimit without
enforcing it, so a bad catalogue tile or expensive match could run unbounded
inside polaris-align.sh's SOLVE_TIMEOUT envelope. The matcher now:
  * parses --cpulimit into a monotonic deadline;
  * checks it in the catalogue-selection and triangle-matching loops;
  * emits valid JSON {"solved":false,"failure_reason":"timeout",...} rc=4.

Behavioural: compiles the real matcher, runs it against a synthetic
20k-star catalogue with a 1 ms budget (must time out immediately in
catalogue_selection) and a generous budget (must run to completion).
Offline-safe: host gcc only, no device.
"""
from __future__ import annotations

import shutil
import struct
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "container/astro/polaris-solve-independent.c"


@pytest.fixture(scope="module")
def matcher(tmp_path_factory):
    if not shutil.which("gcc"):
        pytest.skip("gcc unavailable")
    exe = tmp_path_factory.mktemp("matcher") / "polaris-solve-independent"
    r = subprocess.run(["gcc", "-O2", "-o", str(exe), str(SRC), "-lm"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    return exe


def _fixtures(tmp_path: Path) -> tuple[Path, Path]:
    import random
    random.seed(42)
    cat = tmp_path / "cat.bin"
    with open(cat, "wb") as f:
        f.write(b"POLCAT01")
        f.write(struct.pack("<II", 1, 20000))
        for i in range(20000):
            f.write(struct.pack("<Qddd", i,
                                180 + random.uniform(-2, 2),
                                random.uniform(-2, 2),
                                random.uniform(5, 12)))
    stars = tmp_path / "stars.txt"
    with open(stars, "w") as f:
        for i in range(30):
            f.write(f"{100 + i * 37} {200 + i * 29} {1000 + i}\n")
    return cat, stars


def _run(exe, cat, stars, limit):
    return subprocess.run(
        [str(exe), "--catalog", str(cat), "--stars", str(stars),
         "--width", "1000", "--height", "1000", "--focal-mm", "400",
         "--sensor-mm", "36", "--ra", "180", "--dec", "0",
         "--radius", "3", "--cpulimit", limit],
        capture_output=True, text=True, timeout=120)


def test_tiny_budget_times_out_immediately(matcher, tmp_path):
    cat, stars = _fixtures(tmp_path)
    t = time.time()
    r = _run(matcher, cat, stars, "0.001")
    elapsed = time.time() - t
    assert r.returncode == 4
    assert '"failure_reason":"timeout"' in r.stdout
    assert elapsed < 10, f"deadline not enforced promptly ({elapsed:.1f}s)"


def test_generous_budget_runs_to_completion(matcher, tmp_path):
    cat, stars = _fixtures(tmp_path)
    r = _run(matcher, cat, stars, "30")
    # Synthetic stars do not match the catalogue: completion means a normal
    # no_verified_candidate verdict, NOT a timeout.
    assert '"failure_reason":"timeout"' not in r.stdout
    assert "no_verified_candidate" in r.stdout
