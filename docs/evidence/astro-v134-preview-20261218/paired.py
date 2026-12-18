"""Check extracted PrivateResearch directory or the same remote tree via git archive."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile
import zipfile

root = Path(sys.argv[1])
sha = lambda data: hashlib.sha256(data).hexdigest()


def contents(name):
    with zipfile.ZipFile(root / name) as z:
        assert not z.testzip()
        assert len(z.namelist()) == len(set(z.namelist()))
        return {i.filename: sha(z.read(i)) for i in z.infolist() if not i.is_dir()}


packet = contents("FwPkt.zip")
astro = contents("polaris-astro.zip")
wifi = contents("polaris-wifi.zip")
indexes = contents("astrometry-indexes.zip")
combined = contents("polaris-sd-package.zip")
assert combined == packet | astro | wifi
print("PASS combined SD files",len(combined),"all byte-identical to standalone files")
with zipfile.ZipFile(root / "astrometry-indexes.zip") as z:
    rows = z.read("astrometry/indexes.sha256").decode().splitlines()
    expected = {"astrometry/"+name: digest for digest, name in map(str.split, rows)}
    assert len(expected) == 10
    assert expected == {p:d for p,d in indexes.items() if p.endswith(".fits")}
    print("PASS FITS index digests",len(expected))
with tarfile.open(root / "astro-bundle.tar.gz") as f:
    prefix = "./COPY-TO-SD-CARD-ROOT/"
    kit = {i.name[len(prefix):]:sha(f.extractfile(i).read()) for i in f if
           i.isfile() and i.name.startswith(prefix)}
    assert kit == astro | wifi | indexes
    print("PASS kit tar files",len(kit),"all byte-identical to standalone files")
with zipfile.ZipFile(root / "polaris-astro.zip") as z:
    version = dict(line.split("=",1) for line in z.read("polaris-astro/VERSION").decode().splitlines())
with zipfile.ZipFile(root / "FwPkt.zip") as z:
    fw = z.read("FwPkt/FwVer").decode().strip()
manifest = json.loads((root / "install-manifest.json").read_text())
assert version["build_id"] == manifest["candidate"] == "astro-v134-preview-20261218"
assert version["firmware_version"] == "6.0.0.54.134"
assert fw == manifest["fwver_content"] and fw.startswith("FwVer:6.0.0.54.134;")
assert version["patcher_commit"] == "e8a8b238a5d61822c9ca90e7d399113c75f21bf2"
print("PASS kit and firmware",fw,version["build_id"],version["patcher_commit"])
