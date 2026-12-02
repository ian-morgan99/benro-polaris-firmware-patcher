#!/usr/bin/env python3
"""Derive the v125 change summary from v124's, correcting only what measurement
disproved. Everything not contradicted by evidence is carried over verbatim."""
import json, sys

SRC = "docs/release-change-summary-v124-astro.json"
DST = "docs/release-change-summary-v125-hardware-qualified-astro.json"

d = json.load(open(SRC, encoding="utf-8"))

# --- baseline: v124 is now the installed release -----------------------------
b = d["baseline"]
b["candidate_id"] = "astro-v124-all-driver-fixes-20261202"
b["libgphoto2_commit"] = "a4d4ce0e433ed9d55cc743c515b69087ebc86a47"
b["libgphoto2_ref"] = ("main. This is v124's shipped pin and is UNCHANGED in this build. "
                       "v125 is a rebuild of the same driver pin, not a pin advance.")
# create-release-change-manifest.py:152 requires a full 40-char lower-case SHA here, and
# commit_inventory() then requires it to be an ancestor of the patcher HEAD the build runs from.
b["patcher_commit"] = "e532b4ae3dc74d32ca2d923d331e8a7fde5e2031"
b["patcher_ref"] = ("main. This is v124's shipped patcher pin. No shipped behaviour change is "
                    "part of this build; the delta is documentation and qualification evidence "
                    "recorded after v124 was flashed.")
b["previous_candidate_pins"]["astro-v124-all-driver-fixes-20261202"] = (
    "libgphoto2=a4d4ce0e433ed9d55cc743c515b69087ebc86a47 patcher=e532b4ae3dc74d32ca2d923d331e8a7fde5e2031")
b["why_this_is_a_cut_and_not_another_increment"] = (
    "This is NOT a cut. The driver pin is identical to v124 (a4d4ce0e4) and the shipped "
    "ptp2.so and pentax.so are expected to be byte-identical. It exists because v124's own "
    "change summary asserted two things that measurement has since disproved, and that file "
    "is hash-bound into the artifact (artifact.change_summary_sha256, compared against "
    "provenance by verify-candidate-identity.py:91), so it cannot be edited after the fact "
    "without making the shipped kit disagree with its own provenance. v125 ships corrected "
    "text for the same binaries.")
b["this_build_pins"]["libgphoto2"] = "a4d4ce0e433ed9d55cc743c515b69087ebc86a47"
b["this_build_pins"]["note"] = (
    "baseline{} describes v124, which is currently installed on rig d13e86 and "
    "identity-verified (display_fwver=6.0.0.54.124). The libgphoto2 pin is unchanged from "
    "v124 and is the only pin asserted by this document.")

d["purpose"] = (
    "Rebuild v124's driver pin (a4d4ce0e4) with a change summary that matches what has "
    "actually been observed on hardware. The six driver fixes described in changes[] are "
    "the same ones v124 carries; nothing here adds or removes code from the shipped .so "
    "files. What changed is the qualification record: v124 was flashed to rig d13e86 on "
    "2026-12-02, its capture/delivery path passed three consecutive captures, and the #170 "
    "delete premise WAS confirmed on a live K-1 II -- see the #170 change entry. An earlier "
    "revision of this summary said it 'did NOT reproduce'; that was wrong and is corrected "
    "here. v124's summary also claimed no exposure could complete because the camera's card "
    "was full; that was false -- see known_limits.")

# --- correct the #170 change entry -------------------------------------------
for c in d["changes"]:
    if "#170" in c["summary"]:
        c["summary"] += (
            " HARDWARE STATUS, measured 2026-12-02: premise CONFIRMED on a live K-1 II, and the "
            "fix demonstrably works at the gate. Rig d13e86, 25fb:0183, firmware 6.0.0.54.124. "
            "The decisive test deletes REAL objects captured minutes earlier with --capture-image "
            "(exit 0), so the path resolves and delete_file_func is definitely entered: "
            "CONTROL_v123 (CAMLIBS=/tmp/camlibs-v123, ptp2.so 62ce7140cd2b0cfc, no fix) deleting "
            "/store_00010001/DCIM/101_1202/K1II8874.JPG returned exit=1 with \"*** Error (-6: "
            "'Unsupported operation') ***\", vendor_mode_enabled_logged=1, and "
            "DeleteObject_0x100b_sent_after_vendor=0. CANDIDATE_v124 (CAMLIBS="
            "/app/lib/stage2/libgphoto2/2.5.34, ptp2.so 9ea52fc9072d0a3a, has fix) deleting "
            "/store_00010001/DCIM/101_1202/K1II8874.DNG returned exit=1 with \"*** Error (-7: "
            "'I/O problem') ***\", vendor_mode_enabled_logged=1, and "
            "DeleteObject_0x100b_sent_after_vendor=3. GP_ERROR_NOT_SUPPORTED is -6 "
            "(gphoto2-port-result.h:61). Three conclusions, deliberately kept separate: (1) the "
            "premise is true -- v123's gate rejects with -6 and never sends PTP_OC_DeleteObject; "
            "(2) the fix works at exactly the layer it targets -- v124 passes the gate and sends "
            "DeleteObject three times; (3) deletion still does NOT succeed end-to-end -- v124 "
            "fails downstream with -7 I/O problem, consistent with PTP 0x200f. So this is not a "
            "claim that delete works on Pentax; it is proof the gate no longer blocks the attempt. "
            "An earlier revision of this entry reported 'did NOT reproduce' from an A/B that used a "
            "bare filename (ZZZ_NO_SUCH_FILE.jpg): both drivers returned -108 File not found, which "
            "gphoto2's filesystem layer emits while resolving the path, BEFORE delete_file_func is "
            "called. DeleteObject was sent 0 times by both drivers in that run, so it could not "
            "distinguish the fix from its absence -- a negative recorded from a test that never "
            "exercised the code under test. See docs/evidence/issue170-delete-hardware-confirmed-"
            "20261202.md, which supersedes section 3 of v124-flash-and-qualification-20261202.md.")
        c["issues"].append("k1ii-delete-premise-confirmed-2026-12-02")

# --- known_limits: replace the two disproved claims --------------------------
kl = d["known_limits"]
kl[0] = (
    "CORRECTION to v124's summary, which opened by claiming no exposure completes because the "
    "K-1 II's card is full. That was false. The operator freed space on 2026-12-01, and the "
    "store-full case (ptp=0x200c) is intermittent, not permanent: it returned 0x200c at "
    "00:49/09:46/10:19/10:22 on 2026-12-02 and 0x2001 at 14:20/14:25/15:16. v124's summary was "
    "written from the 'before' column of an existing A/B table in "
    "docs/issue-capture-delivery-camera-busy.md read as current state.")
kl[2] = (
    "The #170 delete premise IS now demonstrated on hardware (see the HARDWARE STATUS note on that "
    "change entry): v123's gate returns -6 Not supported and sends DeleteObject 0 times, while v124 "
    "sends it 3 times. What is NOT demonstrated is a successful delete -- v124 still fails with -7 "
    "I/O problem (PTP 0x200f), so the fix removes the gate but does not make Pentax deletion work. "
    "Do not describe #170 as 'delete works on Pentax'.")
kl[3] = (
    "The pc->used leak fix shipped in v123 (b60d0e0a5) IS qualified on hardware, on both v123's "
    "and v124's binaries. Proof structure: consecutive captures on one Camera object with no "
    "gp_camera_init between them (grep over the log span returns 0), all captureImage ret 0, and "
    "stage2_report_extra_capture_files -- the call that leaked the counter -- running after each. "
    "CHECK_INIT has no owner field and no reset path short of re-init, so a further success on the "
    "same object is only possible if the previous one released it. See "
    "docs/evidence/v123-capture-qualification-20261202.md and "
    "docs/evidence/v124-flash-and-qualification-20261202.md.")
kl.insert(4, (
    "v124 was flashed to rig d13e86 on 2026-12-02 and is identity-verified end to end: "
    "display_fwver=6.0.0.54.124, build_id and kit_build_id both "
    "astro-v124-all-driver-fixes-20261202, reboot confirmed by uptime reset, all six firmwareInfo "
    "MD5s verified on-device, zero ERROR lines. Its capture path passed MULTI-SHOT PASS shots=3 "
    "with zero -110 in the newest Clog. So this driver pin is no longer unflashed."))
kl.insert(5, (
    "Running gphoto2 directly against the head wedges the camera body. --auto-detect succeeds while "
    "pgphoto holds interface 0 but every real operation returns -53 Could not claim the USB device; "
    "stopping pgphoto lets a CLI client in, and after two such sessions the K-1 II sat at state:-2 "
    "with capture returning -1002, while lsusb still listed 25fb:0183 and authorized was 1. Three "
    "/app/restart_gphoto calls, a device-level unbind/rebind and a full rig reboot did not recover "
    "it; it needs a physical power cycle. One recovery attempt made things worse -- echo 1 > "
    ".../remove on the hub took the parent off the bus and only a host-controller unbind/rebind "
    "restored enumeration. Do not do that."))

# --- validation_focus: reflect what is now done ------------------------------
vf = d["validation_focus"]
vf[0] = (
    "Check boundary=initiate-return before trusting any capture result. Store-full is intermittent "
    "on this body, so neither assume the card is clear nor assume it is full. Code 775 reports the "
    "head's card, not the camera's -- do not read a healthy freespace there as the camera having room.")
vf[1] = (
    "DONE on both v123 and v124: delivery lands real files (SP_0005..SP_0009, 351914-367770 bytes, "
    "ff d8 ff magic) and no later guarded call returns -110. Re-run per new pin rather than "
    "assuming it carries.")
vf[2] = (
    "Still outstanding: exercise delete on a live K-1 II after vendor mode using a REAL disposable "
    "object, so the driver is definitely entered -- capture one frame then delete that exact path, "
    "comparing -2 on v123 against success on v124. The 2026-12-02 attempt used a bare nonexistent "
    "filename and was inconclusive. Requires pgphoto stopped and a power cycle available, per the "
    "wedge guardrail in known_limits.")
vf[6] = (
    "DONE for v124: flashed and identity-verified before any qualification claim, and recorded as "
    "qualified (capture path) or not qualified (#170) separately rather than as one verdict. Keep "
    "that split -- a green capture path does not qualify an unrelated fix in the same build.")

json.dump(d, open(DST, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wrote", DST)
# validate immediately: the builder parses this before spending a build
json.load(open(DST, encoding="utf-8"))
print("JSON parses OK")
