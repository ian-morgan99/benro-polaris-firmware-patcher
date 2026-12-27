#!/usr/bin/env python3
"""Verify both immutable packets for the one supported stock comparison."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
STOCK = "benro-stock-4.0.0.32"
V141 = "astro-v141-k1ii-timing-20261227"
# Pinned manifest digests bind the ZIP, version and every mandatory file.
PINS = {
    STOCK: "494139da5440ca69e00b5a76518cbef17ea38be08cc420bcdc849d885e4fbecb",
    V141: "0530cf247756da93e25ed10a350450a4a1c2462bd35667e3de060829364f551d",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_tree(folder, packet):
    tree = folder / "FwPkt"
    require(tree.is_dir() and not tree.is_symlink(), "missing or linked tree")
    paths = list(tree.rglob("*"))
    require(all(not p.is_symlink() and (p.is_file() or p.is_dir()) for p in paths),
            "unexpected link or special file")
    with zipfile.ZipFile(packet) as archive:
        entries = {i.filename.rstrip("/") for i in archive.infolist()} - {"FwPkt"}
        require(entries == {p.relative_to(folder).as_posix() for p in paths},
                "unexpected extracted layout")
        for path in paths:
            if path.is_file():
                require(path.read_bytes() == archive.read(path.relative_to(folder).as_posix()),
                        f"extracted file differs: {path}")


def check(folder):
    require(folder.name in PINS, "unrecognised comparison packet")
    raw = (folder / "install-manifest.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PINS[folder.name], "unrecognised manifest")
    m = json.loads(raw)
    packet = folder / "FwPkt.zip"
    require(hashlib.sha256(packet.read_bytes()).hexdigest() == m["zip"]["sha256"],
            "ZIP digest mismatch")
    verify_tree(folder, packet)
    if folder.name == V141:
        subprocess.run([sys.executable, ROOT / "scripts/verify-candidate-identity.py",
                        folder, "--require-deployable"], check=True, stdout=sys.stderr)
        require((folder / "astro-bundle/COPY-TO-SD-CARD-ROOT/polaris-astro").is_dir(),
                "return kit missing")
    else:
        require(not (folder / "astro-bundle").exists(), "stock cannot install a kit")
    return m


def check_receipt(source, manifest):
    receipt = (source / "install-receipt.txt").read_text().splitlines()
    for key, value in (("build_id", source.name), ("zip_sha256", manifest["zip"]["sha256"]),
                       ("install_status", "installed-verified")):
        require({line for line in receipt if line.startswith(key+"=")} == {key+"="+value},
                "missing or conflicting receipt field " + key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    require({args.target.name, args.source.name} == set(PINS), "wrong packet pair")
    target = check(args.target)
    source = check(args.source)
    check_receipt(args.source, source)
    print(target["fwver_content"])


if __name__ == "__main__":
    main()
