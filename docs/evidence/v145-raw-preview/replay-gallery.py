"""Replay one known-position sky fixture as JPEG and DNG through a packaged ARM Gallery."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dng_fixture import wrap_preview


def request(route, data=None):
    with urlopen(Request("http://127.0.0.1:18097" + route, data=data), timeout=30) as reply:
        return reply.read()


def request_json(route, data=None):
    return json.loads(request(route, data).decode("utf-8"))


def solve(name, payload, solver, ra, dec):
    uploaded = request_json("/api/test/upload?" + urlencode({"name": name}), payload)
    assert uploaded["ok"], uploaded
    path = uploaded["path"]
    query = urlencode({"path": path})
    served = request("/api/media/full?" + query)
    thumb = request("/api/media/thumb?" + query)
    assert thumb.startswith(b"\xff\xd8") and thumb.endswith(b"\xff\xd9")
    fields = dict(path=path, solver=solver, ra=ra, dec=dec, radius=15, sensor=36, focal=250)
    started = request_json("/api/test/solve", urlencode(fields).encode())
    assert started.get("started"), started
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        state = request_json("/api/test/state")
        if state["status"] in ("done", "failed"):
            break
        time.sleep(0.25)
    else:
        raise RuntimeError("Gallery job exceeded the 150 s observation window")
    result = state["result"]
    if isinstance(result, str):
        result = json.loads(result)
    print(name, solver, json.dumps(result, sort_keys=True), flush=True)
    return served, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solver", choices=["reference", "native"])
    parser.add_argument("ra", type=float)
    parser.add_argument("dec", type=float)
    parser.add_argument("--paired-catalogue", action="store_true",
                        help="use the 19-star regression catalogue mounted at /fixture")
    args = parser.parse_args()
    kit = Path("/sd/polaris-astro")
    tmp = Path("/tmp")
    astro, media, tiles = tmp / "astro", tmp / "media", tmp / "tiles"
    astro.mkdir()
    media.mkdir()
    for name in ("polaris-extract", "polaris-solve", "polaris-solve-independent",
                 "polaris-solve-independent-search"):
        wrapper = astro / name
        wrapper.write_text('#!/bin/sh\nexec /usr/bin/qemu-arm-static -L /arm ' +
                           shlex.quote(str(kit / name)) + ' "$@"\n')
        wrapper.chmod(0o755)
    (astro / "polaris-align.sh").symlink_to(kit / "polaris-align.sh")
    # readdir on the ARM emulator can return an empty directory for a host bind mount.
    source = Path("/fixture") if args.paired_catalogue else kit
    indexes = "/fixture/astrometry" if args.paired_catalogue else "/sd/astrometry"
    shutil.copytree(str(source / "catalogue-tiles"), str(tiles))
    names = sorted(tiles.glob("*.pcat"))
    assert len(names) == (2 if args.paired_catalogue else 648)
    for tile in names:
        assert tile.read_bytes() == (source / "catalogue-tiles" / tile.name).read_bytes()
    env = dict(os.environ, ASTRO=str(astro), INDEXES=indexes, DOWNSAMPLE="1",
               INDEPENDENT_CATALOG_DIR=str(tiles),
               INDEPENDENT_CATALOG_MANIFEST=str(source / "catalogue-tiles.manifest.json"),
               INDEPENDENT_TRIANGLE_INDEX=str(source / "catalogue-tiles.ptri"))
    server = subprocess.Popen(["qemu-arm-static", "-L", "/arm", str(kit / "polaris-httpd"),
                               "--port", "18097", "--astro", str(astro), "--media-root",
                               str(media)], env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                request("/api/version")
                break
            except OSError:
                if server.poll() is not None:
                    raise RuntimeError("packaged ARM Gallery exited during startup")
                time.sleep(0.1)
        jpeg = Path("/data/scene.jpg").read_bytes()
        print("source JPEG SHA-256", hashlib.sha256(jpeg).hexdigest(), flush=True)
        results = []
        for name, payload in (("scene.jpg", jpeg), ("scene.dng", wrap_preview(jpeg))):
            served, result = solve(name, payload, args.solver, args.ra, args.dec)
            assert served == jpeg, name
            results.append(result)
        keys = ("ra_deg", "dec_deg", "roll_deg", "pixscale_arcsec", "parity", "nmatch")
        if args.solver == "native":
            keys = ("ra_deg", "dec_deg", "rotation_deg", "scale_arcsec_per_px", "parity",
                    "matched_count")
        for result in results:
            assert result.get("solved"), result
            assert abs(result["ra_deg"] - args.ra) < 0.02
            assert abs(result["dec_deg"] - args.dec) < 0.02
        assert all(results[0][k] == results[1][k] for k in keys), results
        print("PASS: JPEG and DNG gave identical preview bytes, WCS, parity and match count")
    finally:
        server.terminate()
        server.wait(timeout=5)


if __name__ == "__main__":
    main()
