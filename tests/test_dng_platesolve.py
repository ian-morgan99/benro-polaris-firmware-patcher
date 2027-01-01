"""The same sky in a camera JPEG and its DNG preview must give identical stars."""
import io
import shutil
import subprocess
from pathlib import Path

import pytest

from dng_fixture import wrap_preview

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def extractor(tmp_path_factory):
    cc = shutil.which("cc")
    if not cc:
        pytest.skip("C compiler unavailable")
    executable = tmp_path_factory.mktemp("extract") / "polaris-extract"
    subprocess.run([cc, "-O2", str(ROOT / "container/astro/polaris-extract.c"),
                    "-ljpeg", "-lm", "-o", str(executable)], check=True)
    return executable


@pytest.fixture()
def sky():
    Image = pytest.importorskip("PIL.Image")
    from PIL import ImageDraw
    image = Image.new("L", (720, 480), 8)
    draw = ImageDraw.Draw(image)
    for x, y in [(120, 86), (200, 280), (502, 180), (252, 193), (402, 301)]:
        draw.ellipse((x-2, y-2, x+2, y+2), fill=220)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


@pytest.mark.parametrize(("endian", "raw_format"), [
    ("<", "dng"), (">", "dng"), (">", "pef"), (">", "nef"), ("<", "arw"), ("<", "cr2")
])
def test_same_pixels_and_stars(extractor, sky, tmp_path, endian, raw_format):
    jpg = tmp_path / "field.jpg"
    dng = tmp_path / ("field." + raw_format)
    jpg.write_bytes(sky)
    dng.write_bytes(wrap_preview(sky, endian, raw_format=raw_format))

    def run(path, *args):
        return subprocess.check_output([extractor, "--jpeg", path, *args])

    assert run(jpg, "--thumb", "160") == run(dng, "--thumb", "160")
    def stars(path):
        return [line for line in run(path, "--downsample", "1", "--max-stars", "5").splitlines()
                if line and not line.startswith(b"#")]
    assert len(stars(jpg)) == 5
    assert stars(jpg) == stars(dng)


def test_refuse_raw_and_incomplete_preview(extractor, sky, tmp_path):
    path = tmp_path / "image.dng"
    from PIL import Image
    thumbnail = io.BytesIO()
    Image.new("RGB", (160, 120)).save(thumbnail, "JPEG")
    for data in (wrap_preview(sky, raw_format="tif"), wrap_preview(thumbnail.getvalue()), wrap_preview(sky, raw_only=True), wrap_preview(sky[:-2]),
                 wrap_preview(sky, declared_size=2**32-1)):
        path.write_bytes(data)
        proc = subprocess.run([extractor, "--jpeg", path], capture_output=True)
        assert proc.returncode == 1
        assert not proc.stdout


def test_reference_solves_same_field(extractor, tmp_path):
    """Run the repository's paired sky benchmark when its native build is present."""
    import json
    fixture = ROOT / "out/dual-solver-test-tuned2"
    solver = ROOT / "out/mission-native-final6/polaris-solve"
    index = ROOT / "out/.astro-src-cache/astrometry.net-0.98/bench/index-4215.fits"
    jpg = fixture / "scene.jpg"
    if not all(path.is_file() for path in (jpg, solver, index)):
        pytest.skip("native solver and indexed sky benchmark unavailable")
    dng = tmp_path / "reference-field.DNG"
    dng.write_bytes(wrap_preview(jpg.read_bytes()))
    solutions = []
    for image in (jpg, dng):
        stars = tmp_path / "field.stars"
        with stars.open("wb") as output:
            subprocess.run([extractor, "--jpeg", image, "--downsample", "1",
                            "--max-stars", "30"], stdout=output, check=True)
        result = json.loads(subprocess.check_output([
            solver, "--index", index, "--stars", stars, "--width", "4096", "--height", "3072",
            "--focal-mm", "250", "--sensor-mm", "36", "--ra", "84.5", "--dec", "-2.7",
            "--radius", "15", "--cpulimit", "10"], timeout=20))
        assert result["solved"] and result["nmatch"] >= 4
        assert abs(result["ra_deg"] - 84.5) < 0.01 and abs(result["dec_deg"] + 2.7) < 0.01
        solutions.append([result[k] for k in ("ra_deg", "dec_deg", "roll_deg", "pixscale_arcsec",
                                              "parity", "cd", "nmatch")])
    assert solutions[0] == solutions[1]


@pytest.fixture
def solve_server(tmp_path):
    """Compile the real server. Keep its jobs, target and media inside the fixture."""
    import json
    import os
    import sys
    import time
    import urllib.parse
    import urllib.request
    from test_upload_name_acceptance import ASTRO, EMBED, WEBUI, SOURCES, _free_port

    if not shutil.which("gcc"):
        pytest.skip("gcc unavailable")
    subprocess.run([sys.executable, EMBED, WEBUI, tmp_path / "webui.h"], check=True)
    sd = tmp_path / "sd"
    (sd / "normal").mkdir(parents=True)
    (sd / "polaris-astro").mkdir()
    for source in [SOURCES[0], ASTRO / "ondisk/solve-now.sh"]:
        text = source.read_text().replace("/tmp/polaris-", str(tmp_path / "polaris-"))
        (tmp_path / source.name).write_text(text.replace("/app/sd", str(sd)))
    binary = tmp_path / "httpd"
    subprocess.run(["gcc", "-I", tmp_path, "-I", ASTRO, "-o", binary,
                    tmp_path / SOURCES[0].name, *SOURCES[1:], "-lm"], check=True)
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    work = ROOT / "out/v145-work"
    env = dict(os.environ, ASTRO=str(tmp_path), DOWNSAMPLE="1",
               INDEXES=str(ROOT / "out/.astro-src-cache/astrometry.net-0.98/bench"),
               INDEPENDENT_CATALOG_DIR=str(work / "paired-tiles"),
               INDEPENDENT_CATALOG_MANIFEST=str(work / "paired-tiles.json"),
               INDEPENDENT_TRIANGLE_INDEX=str(work / "paired.ptri"),
               EXIF_WRITEBACK="0", FOCAL_CACHE=str(tmp_path / "last-focal"),
               FOCAL_OVERRIDE_FILE=str(tmp_path / "override"))
    proc = subprocess.Popen([binary, "--port", str(port), "--astro", tmp_path,
                             "--media-root", sd], env=env, cwd=tmp_path,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def request(path, data=None):
        if isinstance(data, dict):
            data = urllib.parse.urlencode(data).encode()
        with urllib.request.urlopen(base + path, data=data, timeout=10) as r:
            return json.load(r)

    def finish(path):
        deadline = time.monotonic() + 55
        while time.monotonic() < deadline:
            state = request(path)
            if state["status"] != "running":
                assert state["status"] == "done", state
                return state
            time.sleep(.05)
        pytest.fail("solve did not finish")

    try:
        for _ in range(100):
            try:
                request("/api/state")
                break
            except OSError:
                assert proc.poll() is None
                time.sleep(.05)
        yield request, finish, sd / "normal", base
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_gallery_live_options_and_native_isolation(solve_server, tmp_path):
    import urllib.error
    request, finish, normal, base = solve_server
    (normal / "field.DNG").touch()
    align = tmp_path / "polaris-align.sh"
    align.write_text("""#!/bin/sh
echo "$SOLVER_BIN $MOUNT_HINT $SOLVE_TIMEOUT $RANGE_TIMEOUT $SENSOR_MM $2 $3 $4 $5" >&2
sleep 0.2
echo '{"solved":true,"ra_deg":1,"dec_deg":2}'
""")
    opts = dict(solver="native", sensor=36, focal=250, ra=84, dec=-2, radius=15)
    for bad in [dict(solver="unknown"), dict(focal="nan"), dict(ra="1"), opts]:
        with pytest.raises(urllib.error.HTTPError) as exc:
            request("/api/solve?mode=latest&apply=1", bad)
        assert exc.value.code == 400
    with pytest.raises(urllib.error.HTTPError) as exc:
        request("/api/solve", dict(mode="typo"))
    assert exc.value.code == 400
    assert request("/api/state")["status"] == "idle"
    job = request("/api/solve?mode=latest", opts)
    assert job["started"]
    assert not request("/api/solve?mode=latest", {})["started"]
    st = finish("/api/state")
    assert st["solver"] == "native" and st["job"] == job["job"]
    assert "polaris-solve-independent-search 0 45 90 36 250 84 -2 15" in st["log"]
    assert st["solution"]["solved"]
    assert not (tmp_path / "polaris-job.result").exists()  # guide --from-solve
    assert not request("/api/apply", {})["ok"]
    assert not (normal.parent / "polaris-astro/target.json").exists()
    assert request("/api/solve?mode=latest", {})["started"]
    st = finish("/api/state")
    assert st["solver"] == "reference" and st["job"] != job["job"]
    assert (normal.parent / "polaris-astro/target.json").exists()


def test_gallery_and_live_real_solvers(solve_server, tmp_path, extractor):
    """Same pixels, backend and geometry must agree on both sides of #353."""
    import json
    request, finish, normal, base = solve_server
    source = ROOT / "out/dual-solver-test-tuned2/scene.jpg"
    native = ROOT / "out/mission-native-final6"
    work = ROOT / "out/v145-work"
    bins = ["polaris-solve-independent", "polaris-solve-independent-search"]
    if not all(p.exists() for p in [source, work/"paired.ptri", work/"paired-tiles.json",
                                     work/"paired-tiles", native/"polaris-solve",
                                     ROOT/"out/.astro-src-cache/astrometry.net-0.98/bench/index-4215.fits"]):
        pytest.skip("paired astrometry and catalogue fixtures unavailable")
    (tmp_path / "polaris-solve").symlink_to(native / "polaris-solve")
    for name in bins:
        subprocess.run(["gcc", "-O2", ROOT / "container/astro" / (name + ".c"),
                        "-lm", "-o", tmp_path / name], check=True)
    (tmp_path / "polaris-extract").symlink_to(extractor)
    (tmp_path / "polaris-align.sh").symlink_to(ROOT / "container/astro/ondisk/polaris-align.sh")
    jpg = source.read_bytes()
    for ext, data in [("jpg", jpg), ("DNG", wrap_preview(jpg))]:
        frame = normal / ("field." + ext)
        frame.write_bytes(data)
        for solver in ("reference", "native"):
            opts = dict(solver=solver, sensor=36, focal=250, ra=84.5, dec=-2.7, radius=15)
            assert request("/api/test/solve", dict(opts, path="normal/" + frame.name))["started"]
            gallery = json.loads(finish("/api/test/state")["result"])
            assert request("/api/solve?mode=latest", opts)["started"]
            live = finish("/api/state")
            assert live["solver"] == solver
            assert gallery["solved"] and abs(gallery["ra_deg"] - 84.5) < .02
            assert abs(gallery["dec_deg"] + 2.7) < .02
            keys = ("ra_deg", "dec_deg", "roll_deg", "pixscale_arcsec", "nmatch") if solver == "reference" else (
                "ra_deg", "dec_deg", "rotation_deg", "scale_arcsec_per_px", "matched_count")
            assert [live["solution"][k] for k in keys] == [gallery[k] for k in keys]
            print(ext, solver, [gallery[k] for k in keys])
        frame.unlink()


def test_live_dng_tie_prefers_only_its_same_time_jpeg(tmp_path):
    """SP_0030 on the K-1 II had equal FAT timestamps and distinct previews."""
    import os
    normal = tmp_path / "normal"
    normal.mkdir()
    dng, jpg = normal / "SP_0030.dng", normal / "SP_0030.jpg"
    script = ROOT / "container/astro/ondisk/solve-now.sh"
    select = script.read_text().split("newest_frame() {", 1)[1].split("\n}", 1)[0]
    select = select.replace("/app/sd", str(tmp_path))

    def latest():
        return subprocess.check_output(["sh", "-c", select], text=True).strip()

    dng.write_bytes(b"raw")
    os.utime(dng, (100, 100))
    assert latest() == str(dng)
    jpg.write_bytes(b"jpeg")
    os.utime(jpg, (90, 90))
    assert latest() == str(dng)
    os.utime(jpg, (100, 100))
    assert latest() == str(jpg)
    jpg.write_bytes(b"")
    os.utime(jpg, (100, 100))
    assert latest() == str(dng)
    jpg.write_bytes(b"newer")
    os.utime(jpg, (110, 110))
    assert latest() == str(jpg)
