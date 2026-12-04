"""Behavioural tests for scripts/check-storefull-reporting-fix.py (#405).

Why this file exists: the checker guards the one diagnostic that makes a full body SD
card attributable. Without it PTP_RC_StoreFull arrives as GP -8 and pgphoto discards it,
which is precisely how the 2026-12-04 AF failure presented -- opcode 262 ret:-8 with
opcode 286 state:1 and nothing in Clog naming the cause.

The checker is only worth anything if it genuinely distinguishes wired from unwired. A
checker that merely greps for a symbol name would pass on a tree where the helper exists
but is never called, which leaves StoreFull exactly as invisible as a tree with no helper
at all -- and would have reported green on /home/ian/lgp-v117-src (276ef7437), the tree
docs/CURRENT-STATE.md names as "the only correct --libgphoto2-source". So these tests
assert both directions: it must pass on a complete tree and fail on each way of being
incomplete, including the subtle "defined but never called" case.

Trees are synthesised here rather than read from /home/ian/... so the test is hermetic;
the real-tree cross-check lives in docs/evidence and in the gate itself.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts" / "check-storefull-reporting-fix.py"

AF_WITH_CALL = '''
static void
_put_Pentax_AutofocusDrive (CONFIG_PUT_ARGS)
{
	ptpres = ptp_pentax_initiate_capture (params, release_mode, 1, 0, 0, 0);
	if (ptpres != PTP_RC_OK) {
		if (ptpres == PTP_RC_StoreFull)
			pentax_report_storage_info (params, "af-drive-storefull");
		gp_context_status (ptp_context_get (params->data), "failed");
	}
}
'''

AF_WITHOUT_CALL = '''
static void
_put_Pentax_AutofocusDrive (CONFIG_PUT_ARGS)
{
	ptpres = ptp_pentax_initiate_capture (params, release_mode, 1, 0, 0, 0);
	if (ptpres != PTP_RC_OK) {
		gp_context_status (ptp_context_get (params->data), "failed");
	}
}
'''

CAP_WITH_CALL = '''
static CameraEventType
camera_pentax_capture_internal (Camera *camera, CameraFilePath *path, GPContext *context)
{
	if (!bulb_action_finalize && ptpres != PTP_RC_OK) {
		ret = translate_ptp_result (ptpres);
		if (ptpres == PTP_RC_StoreFull)
			pentax_report_storage_info (params, "capture-storefull");
	}
}
'''

CAP_WITHOUT_CALL = '''
static CameraEventType
camera_pentax_capture_internal (Camera *camera, CameraFilePath *path, GPContext *context)
{
	if (!bulb_action_finalize && ptpres != PTP_RC_OK) {
		ret = translate_ptp_result (ptpres);
	}
}
'''

UTILS_WITH_HELPER = '''
/* Report the body's storage capacity. */
int
pentax_report_storage_info (PTPParams *params, const char *tag)
{
	uint32_t ids[8];
	int n = 0;
	if (ptp_getstorageids (params, ids, &n) != PTP_RC_OK)
		return 0;
	for (int i = 0; i < n; i++) {
		PTPStorageInfo info;
		if (ptp_getstorageinfo (params, ids[i], &info) != PTP_RC_OK)
			continue;
	}
	return 1;
}
'''

UTILS_WITHOUT_HELPER = '''
int pentax_reconcile_extra_candidates (const PentaxReconcileOps *ops) { return 0; }
'''

HEADER_WITH = "int pentax_report_storage_info (PTPParams *params, const char *tag);\n"
HEADER_WITHOUT = "int pentax_reconcile_extra_candidates (const PentaxReconcileOps *ops);\n"


def build_tree(tmp_path, *, af_body, cap_body, utils_body, header):
    d = tmp_path / "camlibs" / "ptp2"
    d.mkdir(parents=True)
    (d / "config.c").write_text("/* config */\n" + af_body)
    (d / "library.c").write_text("/* library */\n" + cap_body)
    (d / "pentax-utils.c").write_text("/* utils */\n" + utils_body)
    (d / "pentax-utils.h").write_text(header)
    return d / "config.c"


def run(cfg):
    return subprocess.run(
        [sys.executable, str(CHECKER), str(cfg)],
        text=True, capture_output=True, timeout=60,
    )


def test_complete_tree_passes(tmp_path):
    cfg = build_tree(tmp_path, af_body=AF_WITH_CALL, cap_body=CAP_WITH_CALL,
                     utils_body=UTILS_WITH_HELPER, header=HEADER_WITH)
    r = run(cfg)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "present and wired on both AF and capture paths" in r.stdout


def test_helper_absent_fails(tmp_path):
    """The 276ef7437 case: no helper at all -- the #405 commit is not in the tree."""
    cfg = build_tree(tmp_path, af_body=AF_WITH_CALL, cap_body=CAP_WITH_CALL,
                     utils_body=UTILS_WITHOUT_HELPER, header=HEADER_WITHOUT)
    r = run(cfg)
    assert r.returncode == 1
    assert "absent from pentax-utils.c" in r.stdout


def test_defined_but_never_called_fails(tmp_path):
    """The dangerous case a symbol grep would wave through.

    A helper that exists but is never invoked leaves StoreFull just as invisible as no
    helper at all, yet any name-based check reports green. This is the reason the checker
    inspects call sites inside the two rejection paths rather than the tree for a symbol.
    """
    cfg = build_tree(tmp_path, af_body=AF_WITHOUT_CALL, cap_body=CAP_WITHOUT_CALL,
                     utils_body=UTILS_WITH_HELPER, header=HEADER_WITH)
    r = run(cfg)
    assert r.returncode == 1
    assert "does not call pentax_report_storage_info" in r.stdout
    # Both paths must be reported: fixing only AF would leave captures opaque.
    assert "AF path" in r.stdout and "capture path" in r.stdout


def test_one_path_fixed_still_fails(tmp_path):
    """AF wired but capture not: a partial fix must not read as complete."""
    cfg = build_tree(tmp_path, af_body=AF_WITH_CALL, cap_body=CAP_WITHOUT_CALL,
                     utils_body=UTILS_WITH_HELPER, header=HEADER_WITH)
    r = run(cfg)
    assert r.returncode == 1
    assert "capture path" in r.stdout
    assert "AF path" not in r.stdout


def test_comment_mention_does_not_satisfy(tmp_path):
    """A prose mention of the helper cannot stand in for a call.

    Without comment stripping, adding /* pentax_report_storage_info */ to config.c would
    satisfy a naive check while shipping no diagnostic at all.

    The capture path is deliberately left COMPLETE here. An earlier version of this test
    also left it broken, so the run failed for the wrong reason and a checker that had
    lost comment stripping still passed -- mutation-testing the checker against itself
    exposed that. With captures wired, the AF comment mention is the only defect, so a
    checker that reads comments as code reports green and this test fails.
    """
    af = AF_WITHOUT_CALL.replace(
        'gp_context_status (ptp_context_get (params->data), "failed");',
        '/* TODO call pentax_report_storage_info here for PTP_RC_StoreFull */\n'
        '\tif (ptpres == PTP_RC_StoreFull)\n'
        '\t\t/* pentax_report_storage_info (params, "af-drive-storefull"); */\n'
        '\tgp_context_status (ptp_context_get (params->data), "failed");')
    cfg = build_tree(tmp_path, af_body=af, cap_body=CAP_WITH_CALL,
                     utils_body=UTILS_WITH_HELPER, header=HEADER_WITH)
    r = run(cfg)
    assert r.returncode == 1, (
        "checker accepted a comment-only mention of pentax_report_storage_info; "
        "comment stripping has regressed and a prose TODO can now pass the gate")
    assert "AF path" in r.stdout, (
        "the commented-out AF call was not reported as missing")


def test_helper_defined_but_not_declared_fails(tmp_path):
    """A helper defined in pentax-utils.c but not declared in the header cannot be called.

    config.c and library.c include pentax-utils.h, so a missing declaration is a compile
    failure -- or, under older C rules, a silently mis-typed implicit declaration. Either
    way the diagnostic does not ship correctly, so an undeclared helper must not pass.
    """
    cfg = build_tree(tmp_path, af_body=AF_WITH_CALL, cap_body=CAP_WITH_CALL,
                     utils_body=UTILS_WITH_HELPER, header=HEADER_WITHOUT)
    r = run(cfg)
    assert r.returncode == 1, (
        "checker accepted pentax_report_storage_info with no declaration in "
        "pentax-utils.h; the callers cannot compile against it")
    assert "not declared in pentax-utils.h" in r.stdout


def test_helper_that_never_queries_storage_fails(tmp_path):
    """A stub that exists but issues no GetStorageIDs/GetStorageInfo reports nothing.

    The whole point of #405 is that free space becomes visible; a helper that logs a
    constant or returns early satisfies a name check while leaving the operator blind.
    """
    stub = '''
int
pentax_report_storage_info (PTPParams *params, const char *tag)
{
	gp_log (GP_LOG_DEBUG, "ptp", "%s: storage unavailable", tag);
	return 0;
}
'''
    cfg = build_tree(tmp_path, af_body=AF_WITH_CALL, cap_body=CAP_WITH_CALL,
                     utils_body=stub, header=HEADER_WITH)
    r = run(cfg)
    assert r.returncode == 1
    assert "does not call GetStorageIDs" in r.stdout and \
           "does not call GetStorageInfo" in r.stdout


def test_helper_missing_getstorageids_call_fails(tmp_path):
    """Each storage query is required independently.

    The helper must enumerate storages before it can describe them: GetStorageIDs yields
    the IDs, GetStorageInfo yields capacity and free space per ID. A helper that skips
    enumeration has nothing to ask about.

    An earlier version of this test used a stub missing BOTH queries and asserted only
    that either message appeared. Removing just one assertion from the checker then still
    failed on the other, so the test passed against a weakened checker -- mutation-testing
    the checker against its own suite exposed that. Each query therefore gets its own tree
    in which exactly one call is absent.
    """
    only_info = '''
int
pentax_report_storage_info (PTPParams *params, const char *tag)
{
	PTPStorageInfo info;
	if (ptp_getstorageinfo (params, 1, &info) != PTP_RC_OK)
		return 0;
	return 1;
}
'''
    cfg = build_tree(tmp_path, af_body=AF_WITH_CALL, cap_body=CAP_WITH_CALL,
                     utils_body=only_info, header=HEADER_WITH)
    r = run(cfg)
    assert r.returncode == 1, (
        "checker accepted a helper that never calls GetStorageIDs; it cannot know which "
        "storages exist")
    assert "does not call GetStorageIDs" in r.stdout
    assert "does not call GetStorageInfo" not in r.stdout


def test_helper_missing_getstorageinfo_call_fails(tmp_path):
    """Symmetric to the above: enumerating IDs without querying them yields no free space."""
    only_ids = '''
int
pentax_report_storage_info (PTPParams *params, const char *tag)
{
	uint32_t ids[8];
	int n = 0;
	if (ptp_getstorageids (params, ids, &n) != PTP_RC_OK)
		return 0;
	return n;
}
'''
    cfg = build_tree(tmp_path, af_body=AF_WITH_CALL, cap_body=CAP_WITH_CALL,
                     utils_body=only_ids, header=HEADER_WITH)
    r = run(cfg)
    assert r.returncode == 1, (
        "checker accepted a helper that never calls GetStorageInfo; it reports no "
        "capacity or free space, which is the number the operator needs")
    assert "does not call GetStorageInfo" in r.stdout
    assert "does not call GetStorageIDs" not in r.stdout


def test_missing_sibling_files_fail_loudly(tmp_path):
    """Silently skipping unreadable inputs is how check-af-fix.py first passed on nothing."""
    d = tmp_path / "camlibs" / "ptp2"
    d.mkdir(parents=True)
    cfg = d / "config.c"
    cfg.write_text(AF_WITH_CALL)
    r = run(cfg)
    assert r.returncode == 1
    assert "cannot read" in r.stdout


def test_checker_is_registered_in_the_gate():
    """A guard that is never executed protects nothing (the #301/#359 lesson)."""
    gate = (ROOT / "tests" / "run_prerelease_gate.sh").read_text()
    assert "check_libgphoto2_storefull_reporting()" in gate
    assert "\ncheck_libgphoto2_storefull_reporting\n" in gate, (
        "the function is defined but never invoked -- the check would never run")
