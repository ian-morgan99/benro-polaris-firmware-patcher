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
