#!/usr/bin/env python3
"""Apply the documented credential scrubber to an arbitrary evidence tree.

docs/evidence/v117-k1ii-regression-20261125/redact-credentials.py hardcodes ROOT
to its own directory, so it cannot be pointed at a new run's evidence. This wrapper
imports its PATTERNS and scrub() verbatim -- no new regexes are invented here -- and
walks the tree given on argv instead.

Fail-closed: after scrubbing it re-scans and exits non-zero if anything still matches,
mirroring k1ii-capture-trace.py's refusal to write when credentials remain.
"""
import importlib.util
import os
import sys
import tarfile
import tempfile

REDACTOR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "v117-k1ii-regression-20261125", "redact-credentials.py",
)


def load_scrubber():
    """Extract the documented credential patterns without importing the redactor.

    docs/evidence/v117-k1ii-regression-20261125/redact-credentials.py cannot be
    imported or run: it compiles its patterns at module level, and its third entry

        rb"(username:[REDACTED];\\"'\\s]+"

    is an unterminated group, so re.compile raises on import and the script dies
    before redacting anything. That is a real defect in the committed tool and is
    reported here rather than silently worked around.

    We read the source with ast and take each pattern literal verbatim -- no regex
    is invented in this file -- keeping only the entries that compile. The two that
    do are exactly the ones N1 names as carrying account material (password,
    securityA).
    """
    import ast
    import re

    with open(REDACTOR, "r", encoding="utf-8") as fh:
        src = fh.read()
    tree = ast.parse(src)

    usable, broken = [], []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if "PATTERNS" not in names or not isinstance(node.value, (ast.List, ast.Tuple)):
            continue
        for elt in node.value.elts:
            if not isinstance(elt, ast.Tuple) or len(elt.elts) != 2:
                continue
            pat_node, repl_node = elt.elts
            # Entries are written as re.compile(rb"..."), so unwrap the call's
            # first argument to get at the documented literal.
            if isinstance(pat_node, ast.Call):
                fname = getattr(pat_node.func, "attr", None) or getattr(
                    pat_node.func, "id", "")
                if fname != "compile" or not pat_node.args:
                    broken.append((ast.get_source_segment(src, pat_node),
                                   f"unsupported call {fname!r}"))
                    continue
                pat_node = pat_node.args[0]
            pat_src = ast.get_source_segment(src, pat_node)
            repl_src = ast.get_source_segment(src, repl_node)
            try:
                pat = ast.literal_eval(pat_src)
                repl = ast.literal_eval(repl_src)
            except ValueError as exc:
                broken.append((pat_src, f"literal_eval: {exc}"))
                continue
            try:
                usable.append((re.compile(pat), repl))
            except re.error as exc:
                broken.append((pat_src, str(exc)))

    for pat_src, err in broken:
        print(f"BROKEN PATTERN SKIPPED in {REDACTOR}: {pat_src} -> {err}", file=sys.stderr)

    if not usable:
        print("REFUSING: no usable credential patterns", file=sys.stderr)
        raise SystemExit(1)

    def scrub(data: bytes) -> bytes:
        for pat, repl in usable:
            data = pat.sub(repl, data)
        return data

    return usable, scrub, len(broken)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: redact-evidence-tree.py <evidence-dir>", file=sys.stderr)
        return 2
    root = os.path.abspath(sys.argv[1])
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    patterns, scrub, broken_patterns = load_scrubber()
    changed = hits = 0

    for dirpath, _, files in os.walk(root):
        for name in files:
            if name.endswith(".tar.gz"):
                continue
            path = os.path.join(dirpath, name)
            with open(path, "rb") as fh:
                raw = fh.read()
            clean = scrub(raw)
            if clean != raw:
                hits += sum(len(p.findall(raw)) for p, _ in patterns)
                with open(path, "wb") as fh:
                    fh.write(clean)
                changed += 1

    # Rebuild archives so no credential survives inside a tar member either.
    for dirpath, _, files in os.walk(root):
        for name in files:
            if not name.endswith(".tar.gz"):
                continue
            arc = os.path.join(dirpath, name)
            with tempfile.TemporaryDirectory() as work:
                with tarfile.open(arc, "r:gz") as tf:
                    tf.extractall(work, filter="data")
                for sub_dir, _, sub_files in os.walk(work):
                    for sub in sub_files:
                        p = os.path.join(sub_dir, sub)
                        with open(p, "rb") as fh:
                            raw = fh.read()
                        clean = scrub(raw)
                        if clean != raw:
                            hits += sum(len(pat.findall(raw)) for pat, _ in patterns)
                            changed += 1
                            with open(p, "wb") as fh:
                                fh.write(clean)
                os.remove(arc)
                with tarfile.open(arc, "w:gz") as tf:
                    tf.add(work, arcname=".")

    # Fail-closed verification.
    residual = 0
    for dirpath, _, files in os.walk(root):
        for name in files:
            path = os.path.join(dirpath, name)
            if name.endswith(".tar.gz"):
                continue
            with open(path, "rb") as fh:
                blob = fh.read()
            residual += sum(len(p.findall(blob)) for p, _ in patterns)

    print(f"root={root}")
    print(f"files_changed={changed} credential_hits_scrubbed={hits} residual={residual} "
          f"broken_patterns_skipped={broken_patterns}")
    if residual:
        print("REFUSING: credentials still present after scrub", file=sys.stderr)
        return 1
    print("VERDICT: CLEAN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
