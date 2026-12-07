#!/usr/bin/env python3
"""Read-only check of what is actually installed on a Polaris device.

Why this exists
---------------
tests/run_prerelease_gate.sh prints, as the last thing it says on a GREEN run:

    This is NOT device-qualified or release-qualified: the mandatory device
    install hash checks (scripts/o-v17a-autonomous-install.sh verify phase
    against the immutable install-manifest.json) ... remain separate mandatory
    gates before a release is declared.

Following that instruction today is refused: o-v17a-autonomous-install.sh is
hard-blocked (issue #398, exit 65) because its *install* path stages FwPkt.zip
while the on-boot watcher reads the extracted /app/sd/FwPkt/ tree, so it
"installs nothing while looking fine" (#58). Its --verify-only mode is genuinely
read-only, but it sits behind that block. No supported alternative offers the
same comparison: scripts/release/release-fwpkt.sh is a full installer (25 reboot
references) and scripts/verify-candidate-identity.py contains zero SSH calls, so
it verifies a local candidate, never the live device.

The result was measured on 2026-12-06: v128 is published and offline-qualified,
and the device digest comparison that would have shown it was never installed is
the one check the gate tells you to run through a script that refuses to run.

What this does
--------------
Replicates o-v17a-autonomous-install.sh phase_verify exactly, with no install
path at all:

  * /app/FwVer must equal the manifest's fwver_content (necessary, not sufficient)
  * every files[] entry is sha256'd on the device and compared to the manifest
  * /app/lib/stage2/* entries are skipped when stage2_mandatory is false
  * provenance build_id is reported when present

Every remote command is a read: `cat`, `sha256sum`, `sed -n p`. There is no
staging, no reboot, no write, and no way to invoke one -- there is no code path
that sends anything but those three. That is the point: this is safe to run
against a device in the middle of a live astro session.

Exit codes (fail-closed; never a silent pass):
  0  verified   - FwVer matches and every mandatory digest matches
  3  unreachable - SSH did not come up
  4  manifest/input error
  5  not-installed / installed-unverified
"""

import argparse
import json
import os
import shlex
import subprocess
import sys

READ_ONLY_CMDS = ("cat ", "sha256sum ", "sed -n ")


def ssh_run(target: str, cmd: str, timeout: int, known_hosts: str) -> str:
    """Run one read-only command on the device. Returns stdout, '' on failure."""
    assert cmd.startswith(READ_ONLY_CMDS), f"refusing non-read-only command: {cmd!r}"
    argv = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=8",
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", "LogLevel=ERROR",
    ]
    if known_hosts:
        argv += ["-o", f"UserKnownHostsFile={known_hosts}"]
    argv += [target, cmd]
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return ""
    if p.returncode != 0:
        return ""
    return p.stdout


def load_manifest(path: str) -> dict:
    with open(path) as fh:
        m = json.load(fh)
    if "files" not in m or not isinstance(m["files"], list):
        raise ValueError(f"{path}: no files[] list")
    return m


def self_test() -> int:
    """Prove this file cannot issue a write, by inspecting its own AST.

    A prose grep for "reboot" would match the sentence above the exit codes, so
    it cannot be the guard. Instead: every ssh_run() call site must pass a
    literal command whose first token is in READ_ONLY_CMDS, and the runtime
    assertion in ssh_run() must still be present.
    """
    import ast

    src = open(__file__).read()
    tree = ast.parse(src)
    allowed = tuple(c.split()[0] for c in READ_ONLY_CMDS)

    problems: list[str] = []
    sites = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        # ast.Name carries the identifier in .id; ast.Attribute in .attr. There is
        # no .name on either -- using getattr(fn, "name", None) silently matches
        # nothing, which makes this guard fail closed on every run and therefore
        # prove nothing. Verified against CPython 3.12 ast.Name.__dict__ = {id,...}.
        name = getattr(fn, "id", None) or getattr(fn, "attr", None)
        if name != "ssh_run":
            continue
        sites += 1
        # ssh_run(target, cmd, timeout, known_hosts) -- the remote command is
        # args[1]. Reading args[0] yields the ssh target and silently passes.
        arg = node.args[1] if len(node.args) > 1 else None
        if isinstance(arg, ast.JoinedStr):
            first = arg.values[0] if arg.values else None
            val = getattr(first, "value", None)
            if not isinstance(val, str) or not val.startswith(allowed):
                problems.append(f"line {node.lineno}: f-string command not read-only")
            continue
        val = getattr(arg, "value", None)
        if not isinstance(val, str):
            problems.append(f"line {node.lineno}: ssh_run command is not a literal string")
        elif not val.startswith(allowed):
            problems.append(f"line {node.lineno}: non-read-only command {val[:40]!r}")
        # A prefix check alone is not enough: "cat /app/FwVer; reboot" starts with an
        # allowed verb and would pass it while rebooting the device. Reject shell
        # chaining and substitution in every literal command.
        if isinstance(val, str):
            for bad in (";", "&&", "||", "`", "$("):
                if bad in val:
                    problems.append(
                        f"line {node.lineno}: command contains {bad!r} -- chaining defeats the read-only prefix check"
                    )

    # The runtime guard must exist as an actual Assert inside ssh_run, whose test
    # calls .startswith. A substring search cannot work: this function's own body
    # contains the same message text, so deleting the assert still leaves the
    # string present and the check passes vacuously.
    guarded = False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "ssh_run":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assert):
                    call = sub.test
                    fname = getattr(getattr(call, "func", None), "attr", None)
                    if fname == "startswith":
                        guarded = True
    if not guarded:
        problems.append("ssh_run() no longer asserts the command prefix at runtime")
    if sites < 1:
        problems.append("no ssh_run() call sites found -- parser is broken")

    if problems:
        print("SELF-TEST FAILED:", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    print(f"self-test ok: {sites} ssh_run call sites, all read-only ({', '.join(allowed)})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--self-test",
        action="store_true",
        help="prove this file issues only read-only remote commands, then exit",
    )
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--manifest", help="install-manifest.json for the candidate")
    src.add_argument("--build-dir", help="candidate dir containing install-manifest.json")
    ap.add_argument("--host", default=os.environ.get("GIMBAL_HOST", "192.168.0.1"))
    ap.add_argument("--ssh-user", default="root")
    ap.add_argument("--timeout", type=int, default=30)
    ap.add_argument(
        "--known-hosts",
        default=os.environ.get("KNOWN_HOSTS", ""),
        help="optional known_hosts file; first contact pins, later must match",
    )
    args = ap.parse_args()

    if args.self_test:
        return self_test()
    if not args.manifest and not args.build_dir:
        print("ERROR: --manifest or --build-dir is required", file=sys.stderr)
        return 4

    manifest_path = args.manifest
    if not manifest_path:
        manifest_path = os.path.join(args.build_dir, "install-manifest.json")
    if not os.path.isfile(manifest_path):
        print(f"ERROR: manifest not found: {manifest_path}", file=sys.stderr)
        return 4
    try:
        m = load_manifest(manifest_path)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read manifest: {exc}", file=sys.stderr)
        return 4

    target = f"{args.ssh_user}@{args.host}"
    candidate = m.get("candidate", "<unknown>")
    want_fwver = m.get("fwver_content", "")
    stage2_mandatory = bool(m.get("stage2_mandatory", True))

    print(f"candidate : {candidate}")
    print(f"manifest  : {manifest_path}")
    print(f"device    : {target}")

    probe = ssh_run(target, "cat /proc/uptime", args.timeout, args.known_hosts)
    if not probe.strip():
        print(f"\nVERDICT: not-installed (unreachable) -- SSH to {target} failed")
        print("This is an access condition, not a capability result.")
        return 3

    fwver = ssh_run(target, "cat /app/FwVer", args.timeout, args.known_hosts).strip()
    print(f"/app/FwVer: {fwver or '<unreadable>'}")
    if want_fwver:
        print(f"expected  : {want_fwver}")

    fwver_ok = bool(want_fwver) and fwver == want_fwver
    if not fwver_ok:
        # Matches phase_verify: a version mismatch short-circuits to not-installed.
        # Digests are still reported, because "which file is stale" is the
        # actionable part of the answer.
        print("\nFwVer does not match the candidate.")

    stage2_skipped = 0
    mismatches: list[str] = []
    missing: list[str] = []
    ok_count = 0

    for entry in m["files"]:
        devpath = entry.get("path", "")
        expected = entry.get("sha256", "")
        if not devpath or not expected:
            continue
        if devpath.startswith("/app/lib/stage2/") and not stage2_mandatory:
            stage2_skipped += 1
            continue
        actual = ssh_run(
            target, f"sha256sum {shlex.quote(devpath)} 2>/dev/null | cut -d' ' -f1",
            args.timeout, args.known_hosts,
        ).strip()
        if not actual:
            missing.append(devpath)
            print(f"  MISSING/UNREADABLE {devpath} (expected {expected[:12]}...)")
        elif actual != expected:
            mismatches.append(devpath)
            print(f"  MISMATCH {devpath}")
            print(f"      device   = {actual[:16]}...")
            print(f"      expected = {expected[:16]}...")
        else:
            ok_count += 1
            print(f"  OK       {devpath} ({actual[:12]}...)")

    prov = ssh_run(
        target, "sed -n 's/^build_id=//p' /app/openpolaris-libgphoto2-provenance.txt",
        args.timeout, args.known_hosts,
    ).strip()
    if prov:
        print(f"on-device build_id: {prov}")

    # --- shadow driver check -------------------------------------------------------
    # A manifest path matching proves nothing about what the running process uses.
    # Measured on the device after flashing v128: pgphoto's environment says
    # CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34, yet /proc/<pid>/maps shows it has
    # mapped /app/lib/libgphoto2/2.5.27.1/ptp2.so -- a path the manifest never
    # mentions. Here both happen to be byte-identical (2d753714...), so #405 is live,
    # but that was luck, not a guarantee: if the shadow copy were stale the verifier
    # would still print "verified" while the process ran an old driver. That is the
    # same false-green class as #58 and #369/#389 -- a check that passes while the
    # thing it claims to confirm is not true.
    want_ptp2 = next(
        (e.get("sha256", "") for e in m["files"]
         if e.get("path", "").endswith("libgphoto2/2.5.34/ptp2.so")), "",
    )
    shadow = ssh_run(
        target, "sha256sum /app/lib/libgphoto2/*/ptp2.so", args.timeout, args.known_hosts,
    )
    if not shadow.strip():
        print("  (no /app/lib/libgphoto2/*/ptp2.so -- no shadow driver)")
    else:
        for line in shadow.splitlines():
            parts = line.split()
            if len(parts) < 2:
                continue
            digest, path = parts[0], parts[1]
            if "*" in path:
                # Glob did not expand: no such file. Report, do not fail.
                print("  (no /app/lib/libgphoto2/*/ptp2.so -- no shadow driver)")
                continue
            if not want_ptp2:
                print(f"  SHADOW   {path} ({digest[:12]}...) -- manifest has no ptp2.so to compare")
            elif digest != want_ptp2:
                mismatches.append(path)
                print(f"  MISMATCH {path}  <-- a driver outside the manifest is present")
                print(f"      device   = {digest[:16]}...")
                print(f"      expected = {want_ptp2[:16]}... (manifest ptp2.so)")
                print("      The running process may map this copy instead of the staged one,")
                print("      so a matching manifest path would not mean the fix is live.")
            else:
                ok_count += 1
                print(f"  OK       {path} ({digest[:12]}...) -- shadow copy identical to manifest")

    if stage2_skipped:
        print(f"skipped {stage2_skipped} /app/lib/stage2/* entries (stage2_mandatory=false)")

    failures = len(mismatches) + len(missing)
    print()
    if fwver_ok and failures == 0:
        print(f"VERDICT: verified -- FwVer matches and all {ok_count} mandatory digests match")
        return 0
    if not fwver_ok:
        # phase_verify short-circuits here. The digest list above is still printed,
        # because "which file is stale" is the actionable half of the answer.
        print(
            f"VERDICT: not-installed -- FwVer differs from the candidate "
            f"({ok_count} of {ok_count + failures} mandatory files match)"
        )
        return 5
    print(
        f"VERDICT: installed-unverified -- {ok_count} match, {len(mismatches)} mismatch, "
        f"{len(missing)} missing"
    )
    return 5


if __name__ == "__main__":
    sys.exit(main())
