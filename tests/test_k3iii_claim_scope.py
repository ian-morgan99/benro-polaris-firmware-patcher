#!/usr/bin/env python3
"""Guard the corrected K-3 III wording against reverting to absolute claims.

Why this exists
---------------
On 2026-11-30 I wrote that the K-3 III "never enumerated" on the rig and that its
case was "below our code". That was too strong by a wide margin: the observation
was *not enumerated on one physical path at one time*, tested through direct
USB-C -- a port that has never enumerated any camera here. The body HAS enumerated
and worked on Polaris (o-v9p: 25fb:0189, preview frames, 10 captures correlated
264/773, SP_0051.dng, preview restored), and a rig-side Clog carries the ID
independently of any PC.

I also inferred "hardware power-delivery problem" from runtime-PM state. VBUS is
unobservable on this kernel (no port* dirs under 1-1:1.0, empty /sys/class/
regulator), so runtime_status=suspended and power/control=auto prove nothing about
port power.

These assertions pin the corrective language in place. They are deliberately about
presence of the qualified framing rather than absence of every absolute phrase --
the docs legitimately quote the old wording inside retractions, and a blanket ban
would force those quotes out and destroy the record of what was corrected.
"""
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CURRENT = REPO / "docs" / "CURRENT-STATE.md"
V121_FINDINGS = REPO / "docs/evidence/v121-k1ii-af-pass-and-buildtree-359-20261130/FINDINGS.md"
V118_FINDINGS = REPO / "docs/evidence/k3iii-v118-20261126/FINDINGS.md"
BISECT = REPO / "docs/K3III-REGRESSION-BISECT-v92-v115.md"

# Historical evidence that the K-3 III works on Polaris. If any is ever deleted,
# the corrected wording loses its basis and these tests should fail loudly.
#
# These paths MUST be tracked. An earlier version of this list pointed at
# docs/evidence/benro-connect-crash-20261010/raw/system-log/Clog_000274.log, which is matched by
# .gitignore's `docs/evidence/**/*.log`. The suite therefore passed on this workstation and failed
# on every fresh clone -- proven by extracting the tracked tree with `git archive` and running it
# there. test_every_evidence_path_is_tracked below exists so that class of bug cannot return.
POLARIS_EVIDENCE = [
    REPO / "docs/evidence/o-v9p-capture-isolation-2026-09-16/SUMMARY.md",
    REPO / "docs/evidence/k3iii-connect-failure-20261108/Clog.txt",
    REPO / "docs/evidence/issue-297-k3iii-stale-restart-lock/clog.txt",
]

# The hub path and product ID together. Bare 25fb:0189 is weaker than what the corrected wording
# actually rests on, which is this body appearing on hub port 1-1.2.
HUB_IDENTITY = "1-1.2|25fb:0189"


@pytest.mark.parametrize("p", POLARIS_EVIDENCE)
def test_polaris_k3iii_evidence_still_present(p):
    assert p.is_file(), f"K-3 III Polaris evidence removed: {p}"
    assert "25fb:0189" in p.read_text(errors="replace"), \
        f"{p} no longer records the K-3 III product ID"


@pytest.mark.parametrize("p", POLARIS_EVIDENCE[1:])
def test_polaris_k3iii_hub_identity_recorded(p):
    """The body is recorded on hub port 1-1.2, not merely present somewhere."""
    assert HUB_IDENTITY in p.read_text(errors="replace"), \
        f"{p} no longer records the K-3 III on hub path 1-1.2"


def test_every_evidence_path_is_tracked():
    """No guard may depend on a gitignored file.

    This session's worst defect: a grounding assertion pointing at an ignored .log, green locally
    and red on a fresh clone. Every path these tests read must be tracked in git.
    """
    paths = [CURRENT, V121_FINDINGS, V118_FINDINGS, BISECT, *POLARIS_EVIDENCE]

    def git(*args):
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)

    # Fail loudly rather than pass vacuously. `git check-ignore` exits non-zero both when a path is
    # not ignored and when there is no repository at all, so it cannot distinguish "tracked" from
    # "cannot tell" -- which is the exact failure mode this test exists to catch.
    inside = git("rev-parse", "--is-inside-work-tree")
    assert inside.returncode == 0 and inside.stdout.strip() == "true", (
        "cannot verify evidence is tracked: not inside a git work tree, so this guard would pass "
        "without checking anything")

    untracked = []
    for p in paths:
        rel = str(p.relative_to(REPO))
        listed = git("ls-files", "--", rel)
        if listed.returncode != 0 or not listed.stdout.strip():
            why = git("check-ignore", "-q", "--", rel).returncode == 0
            untracked.append(f"{rel} ({'gitignored' if why else 'not tracked'})")
    assert not untracked, (
        "K-3 III guard reads evidence that is absent from a fresh clone -- it passes here and "
        "fails everywhere else: " + ", ".join(untracked))


def test_o_v9p_records_preview_and_captures_on_polaris():
    """The claim 'the K-3 III cannot work on Polaris' is contradicted by this file."""
    t = POLARIS_EVIDENCE[0].read_text(errors="replace")
    assert re.search(r"25fb:0189", t)
    assert re.search(r"preview", t, re.I)
    assert re.search(r"SP_0051\.dng", t), "post-sequence ordinary capture no longer recorded"


@pytest.mark.parametrize("doc", [CURRENT, V121_FINDINGS])
def test_doc_separates_layers_and_scopes_enumeration(doc):
    text = doc.read_text(errors="replace")
    assert re.search(r"L0|Layer 0|L0 USB enumeration", text), \
        f"{doc.name} no longer separates the USB layer from the layers above it"
    # Enumeration must be scoped to a path and a time, not stated as absolute.
    assert re.search(r"not enumerated on (this|that|one) physical path", text, re.I), \
        f"{doc.name} lost the 'path + time' scoping of the enumeration observation"


@pytest.mark.parametrize("doc", [CURRENT, V121_FINDINGS])
def test_doc_reports_power_as_unobservable_not_absent(doc):
    """Scoped to power specifically.

    Mutation-tested: an earlier version asserted only that the word "unobservable"
    appeared somewhere in the file. Replacing "Power is unobservable, not absent"
    with "No USB power on that port" still passed, because "unobservable" occurs
    elsewhere in the same document about an unrelated subject. A presence check on a
    common word in a large file is not a check.
    """
    text = doc.read_text(errors="replace")
    # \s+ not ' ': these docs are hard-wrapped at 88 columns, so the bold marker can
    # land on the following line ("Power is\n**unobservable**").
    assert re.search(r"[Pp]ower (is|as)\s+\*{0,2}unobservable", text), \
        f"{doc.name} must state that USB port power is specifically unobservable"
    # The false inference must be named and rejected, not just the correct word used.
    # Proximity-scoped with re.S: the two docs phrase it differently ("runtime-PM
    # states, not VBUS" / "runtime-PM states and prove nothing about\nVBUS") and both
    # are hard-wrapped.
    assert re.search(r"runtime-PM states.{0,60}VBUS", text, re.S), \
        f"{doc.name} must state that runtime_status/power/control are not VBUS evidence"


def test_current_state_records_the_retraction():
    """The over-strong claim must stay visibly corrected, not be silently deleted."""
    t = CURRENT.read_text(errors="replace")
    assert re.search(r"Retraction of my K-3 III wording", t), \
        "CURRENT-STATE.md no longer records that the K-3 III wording was corrected"


def test_current_state_keeps_the_two_lanes_separate():
    t = CURRENT.read_text(errors="replace")
    assert re.search(r"does \*\*not\*\* qualify the Polaris lane|does not qualify the Polaris lane",
                     t), "PC-vs-Polaris lane separation is missing from CURRENT-STATE.md"


def test_hub_path_is_named_as_the_route_to_test():
    """Direct USB-C has never enumerated a camera; the hub path is the only valid route.

    Mutation-tested: asserting merely that "1-1.2" occurs was satisfied by unrelated
    mentions after the directive itself was rewritten to "any port". The path must be
    tied to a routing directive, not just present.
    """
    for doc in (CURRENT, BISECT):
        t = doc.read_text(errors="replace")
        assert re.search(r"(hub path|hub, port|hub at)\s*`?1-1\.2", t, re.I), \
            f"{doc.name} no longer names hub path 1-1.2 as the route to test"
        assert re.search(r"do not test.{0,60}direct USB-C|not direct USB-C", t, re.I | re.S), \
            f"{doc.name} no longer forbids testing this body through direct USB-C"


def test_v118_string_absence_inference_is_corrected():
    """Absence of a 'k-3' string in a log rotation cannot support 'never enumerated'."""
    t = V118_FINDINGS.read_text(errors="replace")
    assert re.search(r"inference is invalid|retracted", t, re.I), \
        "k3iii-v118 FINDINGS no longer corrects the string-absence inference"
    # And the contradicting counts must be recorded, so the correction is checkable.
    assert re.search(r"25fb:0189.{0,40}15", t, re.S), \
        "the correction should cite the rig Clog's 25fb:0189 count"


def test_no_unqualified_below_our_code_claim_remains():
    """The specific sentence I wrote is gone; qualified successors are allowed."""
    t = CURRENT.read_text(errors="replace")
    assert not re.search(
        r"it never enumerated \(hub `MxCh=4`, zero children;\s*runtime suspend tested and ruled out\),\s*which is below our code",
        t), "the original unqualified 'never enumerated ... below our code' sentence is still present"


def test_blocker_is_recorded_as_access_not_capability():
    """An unreachable rig must be logged as an access condition, not a support failure."""
    t = CURRENT.read_text(errors="replace")
    assert re.search(r"Polaris physical access/wake blocked", t), \
        "CURRENT-STATE.md must name the blocker as physical access/wake"
    assert re.search(r"remains \*\*untested\*\*, not failed|untested.{0,20}not failed", t, re.S), \
        "the hub-path L0 result must be recorded as untested, not failed"


def test_qualification_procedure_is_pointed_to():
    """The ordered hub-path procedure must be discoverable from the canonical doc."""
    t = CURRENT.read_text(errors="replace")
    assert re.search(r"issue \*\*#70\*\*|#70", t), \
        "CURRENT-STATE.md should point at the issue carrying the procedure"
    # The close-out bar: no support issue closes without these five recorded.
    for token in ("build identity", "USB identity", "Mlog/Clog", "qualification gaps"):
        assert token in t, f"close-out requirement missing from CURRENT-STATE.md: {token}"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
