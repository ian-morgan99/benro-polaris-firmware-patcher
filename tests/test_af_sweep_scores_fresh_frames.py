"""#402 -- the autofocus sweep must score a frame taken AFTER its focus nudge.

Why this exists (measured, not assumed)
---------------------------------------
autofocus.sh drove the focuser (opcode 311), slept AF_SETTLE (0.8 s) and then GET
/api/snapshot. That GET is answered from polaris-httpd's cache while the cached frame
is inside its freshness window, and the K-1 II delivers one preview frame every ~15.1 s
(measured on 192.168.0.1 with preview held open; scripts/liveview-cadence.py -- the
~5.25 s figure in older notes is first-frame latency after the stream opens, not the
steady-state gap). So on most steps the poll returned the SAME frame as the step
before it -- a frame fetched BEFORE the nudge landed.

Consequence: every sample was attributed to the wrong focus position, the V-curve was
noise, and the "best step" the sweep settled on was wherever the stale frames happened
to score highest. Nothing reported this, because every response was 200 with a valid
JPEG. This is the AF analogue of #368 (a frozen frame indistinguishable from a live
one) -- same defect, and here it silently corrupted a measurement instead of a preview.

The fix is a handshake in milliseconds: /api/snapshot/meta reports the cached frame's
mtime, /api/snapshot?need_after=<ms> refuses anything not strictly newer, and the sweep
only counts a sample as fresh if the frame it scored post-dates the pre-nudge frame.

Milliseconds, not seconds: one frame per ~15 s inside an 18 s window means
second-granularity cannot tell two frames apart at all -- a whole-second check passes
for fifteen consecutive polls.

These tests run the REAL polaris-httpd and the REAL autofocus.sh against a fake MJPEG
source that serves a distinct frame per connection, with polaris-extract stubbed to
score frames by their payload. That makes "did the sweep score different frames" directly
observable. The last test is non-vacuity: it proves this suite can still detect the old
behaviour, so a passing fresh assertion means something.

Offline-safe: 127.0.0.1 only, no camera, no rig. Skips loudly without gcc or curl.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SWEEP = REPO / "container" / "astro" / "ondisk" / "autofocus.sh"
HTTPD = REPO / "container" / "astro" / "polaris-httpd.c"

# Reuse the harness from the snapshot-blocking suite rather than re-deriving it: same
# fake MJPEG source, same build/start helpers. Importing it is safe -- that module only
# defines constants and fixtures at import time.
_harness_path = REPO / "tests" / "test_snapshot_grab_does_not_block_httpd.py"
_spec = importlib.util.spec_from_file_location("snap_harness", _harness_path)
assert _spec and _spec.loader
H = importlib.util.module_from_spec(_spec)
sys.modules["snap_harness"] = H
_spec.loader.exec_module(H)


def _stub_extract(path: Path) -> Path:
    """A stand-in for `polaris-extract --jpeg F --focus-metric` that scores by payload.

    The fake source's frames differ only in a 3-byte payload derived from the connection
    number, so scoring that byte makes each distinct frame produce a distinct score. If
    the sweep re-scores one frame it produces a repeated score, which is exactly what we
    then assert against.
    """
    path.write_text(
        "#!/bin/sh\n"
        "# args: --jpeg FILE --downsample N --sigma N --focus-metric\n"
        'f="$2"\n'
        '[ -s "$f" ] || exit 1\n'
        # Offset 8 is the LOW byte of the 3-byte payload _frame() writes at offsets 6-8.
        # Offsets 6 and 7 are zero for the small connection numbers used here, which made
        # every score read 0 and the sweep look like it measured nothing.
        "b=$(od -An -tu1 -j8 -N1 \"$f\" 2>/dev/null | tr -d ' ')\n"
        '[ -n "$b" ] || exit 1\n'
        'printf "focus score=%s hfr=2.0 stars=5 sharp=9\\n" "$b"\n',
    )
    path.chmod(0o755)
    return path


def _run_sweep(tmp_path: Path, port: int, snap: Path, *, steps: int, fresh_mode: int,
               fresh_wait: float, frame: Path, settle: float = 0.0) -> dict:
    """Run the real autofocus.sh against the running server and return its final JSON."""
    if shutil.which("curl") is None:
        pytest.skip("curl unavailable, so the sweep cannot be executed here")
    if shutil.which("awk") is None:
        pytest.skip("awk unavailable; autofocus.sh uses it for sub-second arithmetic")
    stub = _stub_extract(tmp_path / "fake-extract")
    json_out = tmp_path / "af.json"
    if json_out.exists():
        json_out.unlink()
    env = dict(os.environ)
    env.update({
        "HTTP_PORT": str(port),
        "ASTRO": str(tmp_path),
        "AF_STEPS": str(steps),
        "AF_ADJ": "1",
        # Settling is normally 0.8 s of focuser mechanics; it is not what most of these
        # tests are measuring, so they zero it to stay fast.
        "AF_SETTLE": str(settle),
        "AF_BACKLASH": "0",
        "AF_FRESH_WAIT": str(fresh_wait),
        "AF_RETRY_S": "0.2",
        "AF_FRESH_MODE": str(fresh_mode),
        "AF_JSON": str(json_out),
        "AF_FRAME": str(frame),
        "AF_CURL": "curl",
        "AF_EXTRACT": str(stub),
    })
    r = subprocess.run(["/bin/sh", str(SWEEP)], env=env, capture_output=True, text=True,
                       timeout=120)
    assert json_out.exists(), (
        f"the sweep wrote no progress JSON (rc={r.returncode})\n"
        f"stdout: {r.stdout[-500:]}\nstderr: {r.stderr[-500:]}"
    )
    data = json.loads(json_out.read_text())
    data["_rc"] = r.returncode
    return data


def _serve_frames(tmp_path: Path, env_extra: dict | None = None):
    """Start polaris-httpd against a source that serves a distinct frame per connection."""
    src = H.MjpegSource("frames", H._free_port())
    if src.error:
        pytest.skip(f"cannot run the fake MJPEG source: {src.error}")
    binary, reason = H._build(tmp_path)
    if reason:
        src.close()
        pytest.skip(f"cannot execute polaris-httpd here: {reason}")
    snap = tmp_path / "snap.jpg"
    port = H._free_port()
    env = {"POLARIS_SNAP_FRESH_SEC": "1", "POLARIS_SNAP_RETRY_SEC": "0"}
    if env_extra:
        env.update(env_extra)
    proc = H._start(binary, port, tmp_path, snap, env=env, mjpeg_port=src.port)
    return src, proc, snap, port


def _stop(proc, src):
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    src.close()


def test_sweep_scores_distinct_frames_when_handshake_available(tmp_path):
    """The core regression. Each step must score a frame newer than the one before it.

    Pre-fix this is where the defect lived: with the freshness window covering a full
    source cadence, consecutive polls returned the same bytes, so the scores repeated and the
    V-curve measured nothing. Here the fake source answers instantly, so a correct sweep
    gets one distinct frame per step.
    """
    src, proc, snap, port = _serve_frames(tmp_path)
    try:
        data = _run_sweep(tmp_path, port, snap, steps=4, fresh_mode=1,
                          fresh_wait=6.0, frame=tmp_path / "af.jpg")
        samples = data.get("samples", [])
        assert len(samples) == 4, f"expected 4 samples, got {len(samples)}: {data}"
        scored = [s["score"] for s in samples if s["score"]]
        distinct = set(scored)
        assert len(distinct) >= 3, (
            f"the sweep scored only {len(distinct)} distinct frame(s) across "
            f"{len(scored)} measured step(s): {scored}. Each step must score a frame "
            f"taken AFTER its nudge; repeated scores mean it re-scored the same cached "
            f"frame, which is the defect this file exists to prevent."
        )
        assert data.get("fresh_frames", 0) >= 3, (
            f"the sweep reported fresh_frames={data.get('fresh_frames')} of 4 steps "
            f"against a source that answers immediately. need_after is not being honoured."
        )
        assert all(s.get("fresh") == 1 for s in samples if s["score"]), (
            f"a sample was scored without a fresh frame: {samples}"
        )
    finally:
        _stop(proc, src)


def test_need_after_refuses_the_frame_the_caller_already_holds(tmp_path):
    """need_after must be a real gate, not an ignored query parameter.

    An older httpd ignores unknown query parameters and answers 200 with the cached
    frame. That is why the sweep re-reads meta after every grab instead of trusting the
    status code -- and this asserts the server side actually refuses, so the handshake is
    a contract and not decoration.
    """
    src, proc, snap, port = _serve_frames(tmp_path)
    try:
        # Get one frame onto disk through the normal path.
        deadline = time.time() + 15
        code = 0
        while time.time() < deadline:
            code, _body, _ms = H._get(port, "/api/snapshot", timeout=10)
            if code == 200:
                break
            time.sleep(0.3)
        assert code == 200, "no frame was ever served from a source that is answering"

        meta = json.loads(H._get(port, "/api/snapshot/meta", timeout=5)[1])
        assert "mtime_ms" in meta, f"/api/snapshot/meta returned no mtime_ms: {meta}"
        mt = meta["mtime_ms"]
        assert isinstance(mt, int) and mt > 0, f"mtime_ms is not a positive int: {meta}"

        # The invariant, asserted against the frame that is actually on disk: a
        # need_after request is NEVER answered with a frame whose mtime is not strictly
        # greater. A 200 here is legitimate only if a genuinely newer frame landed in
        # between -- this fixture refreshes fast enough that it often does, so the check
        # is on the returned mtime rather than on the status code. Either way the caller
        # can never be handed the frame it already scored.
        req2 = H.urllib.request.Request(f"http://127.0.0.1:{port}/api/snapshot?need_after={mt}")
        try:
            with H.urllib.request.urlopen(req2, timeout=10) as r2:
                c2, got = r2.status, int(r2.headers.get("X-Polaris-Frame-Mtime-Ms") or "-1")
        except H.urllib.error.HTTPError as e:
            c2, got = e.code, -1
        if c2 == 200:
            assert got > mt, (
                f"need_after={mt} was answered 200 with a frame whose mtime is {got}. "
                f"Re-serving the caller's own frame is exactly how the sweep scored the "
                f"pre-nudge image on every step."
            )
        else:
            assert c2 == 503, (
                f"need_after={mt} was answered {c2}, not 200 or 503"
            )

        # A guaranteed-unsatisfiable request must be refused, not served. This is the
        # deterministic half of the gate: no refresh can produce a frame from an hour
        # from now.
        future = mt + 3_600_000
        c3, body3, _ms3 = H._get(port, f"/api/snapshot?need_after={future}", timeout=10)
        assert c3 == 503, (
            f"need_after={future} (one hour ahead) was answered {c3} with {len(body3)} "
            f"bytes. It must be refused: answering 200 is how a sweep scores the frame "
            f"it already scored."
        )
        assert b"retry_after_ms" in body3, (
            f"the refusal carries no retry hint: {body3[:200]}. Without it a caller "
            f"polls as fast as it can and hammers pgphoto's loader gate."
        )

        # And the header path agrees: a served frame carries its mtime for the caller
        # to hand back.
        req = H.urllib.request.Request(f"http://127.0.0.1:{port}/api/snapshot")
        with H.urllib.request.urlopen(req, timeout=10) as r:
            hdr = r.headers.get("X-Polaris-Frame-Mtime-Ms")
        assert hdr and hdr.isdigit(), (
            f"X-Polaris-Frame-Mtime-Ms missing or not numeric ({hdr!r}); a browser-side "
            f"caller cannot participate in the handshake without it"
        )
    finally:
        _stop(proc, src)


def test_sweep_polling_does_not_delay_an_order(tmp_path):
    """The sweep waits for fresh frames by polling; that must not cost a shutter press.

    Waiting for a post-nudge frame means polling /api/snapshot every AF_RETRY_S while
    the source catches up. #370 moved grabs into a child precisely because a grab on the
    accept thread delayed POST /api/link/send by the full 6 s SO_RCVTIMEO -- measured at
    6140 ms on 192.168.0.1 -- and /api/link/send is how shutter release (264) and AF/MF
    drive (262) leave this process. If need_after re-introduced any blocking, the sweep
    would make the shutter feel slow again, which is the symptom that started #370.
    """
    # Checked here, not inside _run_sweep: pytest.skip raises inside the worker thread,
    # which would surface as a failure instead of a skip.
    if shutil.which("curl") is None or shutil.which("awk") is None:
        pytest.skip("curl and awk are required to run autofocus.sh here")

    # A source that CANNOT produce new frames, deliberately. Against the instant source
    # every need_after is satisfied on the first poll and the refusal path -- the only
    # place a wait could be introduced -- is never reached: an earlier version of this
    # test passed against a server mutated to sleep 3 s in that branch, which made it
    # measure nothing. With no new frames ever arriving, every step runs the full
    # fresh_wait polling loop and the refusal path is hammered for the whole sweep.
    src = H.MjpegSource("stall", H._free_port())
    if src.error:
        pytest.skip(f"cannot run the fake MJPEG source: {src.error}")
    binary, reason = H._build(tmp_path)
    if reason:
        src.close()
        pytest.skip(f"cannot execute polaris-httpd here: {reason}")
    snap = tmp_path / "snap.jpg"
    snap.write_bytes(H._frame(1))          # one frame exists, so need_after is refused
    port = H._free_port()
    proc = H._start(binary, port, tmp_path, snap,
                    env={"POLARIS_SNAP_FRESH_SEC": "30",
                         "POLARIS_SNAP_RETRY_SEC": "0",
                         "POLARIS_SNAP_BG_MAX_MS": "2000"},
                    mjpeg_port=src.port)

    try:
        sweep: dict = {}

        def run():
            try:
                # 12 steps x (0.3 s settle + polling up to 1.5 s for a frame that never
                # comes) is ~20 s of continuous need_after traffic -- long enough that
                # the probe loop below overlaps it many times over.
                sweep["d"] = _run_sweep(tmp_path, port, snap, steps=12, fresh_mode=1,
                                        fresh_wait=1.5, frame=tmp_path / "af-c.jpg",
                                        settle=0.3)
            except BaseException as exc:          # noqa: BLE001 - reported below
                sweep["err"] = repr(exc)

        t = threading.Thread(target=run, daemon=True)
        t.start()

        # Confirm the refusal path is actually being exercised before measuring anything,
        # otherwise this test would again be asserting a property of an idle server.
        _c0, _b0, _ms0 = H._get(port, "/api/snapshot?need_after=9999999999999", timeout=10)
        assert _c0 == 503, f"fixture is not producing refusals (got {_c0})"

        worst = 0.0
        worst_path = ""
        deadline = time.time() + 25.0
        probes = 0
        while time.time() < deadline and ("d" not in sweep and "err" not in sweep):
            for path in ("/api/link/send", "/api/state"):
                if path == "/api/link/send":
                    _c, _b, ms = H._post(port, path, b"cmd=292&args=", timeout=15)
                else:
                    _c, _b, ms = H._get(port, path, timeout=15)
                probes += 1
                if ms > worst:
                    worst, worst_path = ms, path
            time.sleep(0.2)
        t.join(timeout=60)

        assert "err" not in sweep, f"the sweep crashed while being probed: {sweep['err']}"
        assert probes >= 4, f"only {probes} probes ran, which proves nothing"
        assert worst < 1500.0, (
            f"{worst_path} took {worst:.0f} ms while an autofocus sweep was polling for "
            f"fresh frames. /api/link/send is the path every order takes -- shutter "
            f"release (264) and AF/MF drive (262) included -- so a value near 6000 ms "
            f"means need_after put a grab back on the accept thread, which is #370."
        )
    finally:
        _stop(proc, src)


def test_sweep_gives_up_instead_of_waiting_on_every_step(tmp_path):
    """Asking for a fresh frame must not multiply the sweep's wall clock.

    Waiting is only useful while it can succeed. With live view off -- or a body whose
    cadence exceeds AF_FRESH_WAIT -- every step would otherwise sit through the full
    AF_FRESH_WAIT: 12 steps x 12 s is ~144 s of polling that can never produce anything,
    on top of the sweep's own work. That is a wall-clock regression THIS change introduces,
    so it needs its own guard rather than being folded into the staleness test.

    (AF_FRESH_WAIT=12 is shorter than the ~15.1 s delivered cadence and that is deliberate:
    refresh-ahead means the fetch is already underway when the sweep asks, so a newer frame
    lands in ~9 s -- measured -- rather than a full cadence later.)

    The sweep must abandon the wait after AF_FRESH_GIVEUP consecutive timeouts, finish on
    cached frames, and say it gave up.
    """
    src = H.MjpegSource("stall", H._free_port())
    if src.error:
        pytest.skip(f"cannot run the fake MJPEG source: {src.error}")
    binary, reason = H._build(tmp_path)
    if reason:
        src.close()
        pytest.skip(f"cannot execute polaris-httpd here: {reason}")
    snap = tmp_path / "snap.jpg"
    snap.write_bytes(H._frame(9))            # a frame exists, so need_after is refused
    port = H._free_port()
    proc = H._start(binary, port, tmp_path, snap,
                    env={"POLARIS_SNAP_FRESH_SEC": "30",
                         "POLARIS_SNAP_RETRY_SEC": "0",
                         "POLARIS_SNAP_BG_MAX_MS": "2000"},
                    mjpeg_port=src.port)
    try:
        steps, wait = 10, 2.0
        t0 = time.monotonic()
        data = _run_sweep(tmp_path, port, snap, steps=steps, fresh_mode=1,
                          fresh_wait=wait, frame=tmp_path / "af-g.jpg")
        elapsed = time.monotonic() - t0

        assert data.get("gave_up") == 1, (
            f"no new frame ever arrived across {steps} steps and the sweep never gave up "
            f"waiting (gave_up={data.get('gave_up')}). It would then poll for "
            f"{steps} x AF_FRESH_WAIT on every future run with live view off."
        )
        assert data.get("state") in ("done", "failed"), f"sweep did not finish: {data}"

        # 3 steps pay the wait, the rest must not. Generous margin for process startup.
        ceiling = 3 * wait + 6.0
        assert elapsed < ceiling, (
            f"the sweep took {elapsed:.1f} s for {steps} steps with a 2 s fresh-frame "
            f"wait and give-up after 3 misses. Expected under {ceiling:.1f} s; a value "
            f"near {steps * wait:.0f} s means the wait is still paid on every step, which "
            f"is the wall-clock regression AF_FRESH_GIVEUP exists to prevent."
        )
    finally:
        _stop(proc, src)


def test_sweep_fails_fast_when_no_http_client_exists(tmp_path):
    """No curl, no wget, no polaris-mount -> fail naming the cause, do not run blind.

    This is the defect that shipped: autofocus.sh shelled out to ${AF_CURL:-curl} on a head
    that has no curl at all, so every call returned 127 with empty output, the focuser never
    moved, and the sweep reported handshake:0 -- which reads as "older kit" but actually
    meant "no client". The host tests above stub AF_CURL=curl and run on a machine that HAS
    curl, which is precisely why they could not catch it.

    The sweep must now refuse to start and say why.
    """
    json_out = tmp_path / "af.json"
    env = dict(os.environ)
    env.update({
        "HTTP_PORT": "1",                       # nothing listening; must not matter
        "ASTRO": str(tmp_path),
        "AF_STEPS": "2",
        "AF_JSON": str(json_out),
        "AF_FRAME": str(tmp_path / "af.jpg"),
        "AF_CURL": "",
        "AF_MOUNT": str(tmp_path / "no-such-mount"),
        "PATH": "/nonexistent",                 # no curl on PATH either
    })
    r = subprocess.run(["/bin/sh", str(SWEEP)], env=env, capture_output=True, text=True,
                       timeout=60)
    assert r.returncode != 0, (
        f"sweep exited 0 with no HTTP client available; it would have reported a "
        f"completed run that never moved the lens. stdout={r.stdout[-300:]!r}"
    )
    assert json_out.exists(), "sweep wrote no JSON, so the WebUI would show nothing"
    data = json.loads(json_out.read_text())
    assert data.get("state") == "failed", f"expected a failed state, got {data}"
    err = data.get("error", "")
    assert "no HTTP client" in err, (
        f"error does not name the cause: {err!r}. A missing client must not be reported "
        f"as handshake:0 / 'turn preview on', which sends the operator after the wrong thing."
    )


def test_sweep_gives_up_when_no_frame_exists_at_all(tmp_path):
    """Giveup must fire when the pre-nudge probe returns NOTHING (prev empty).

    This is the exact on-head failure, and it is NOT the same as "no frame on disk":

    * No frame on disk -> meta still answers, mtime_ms is -1, so prev="-1" (non-empty)
      and even the OLD code counted misses. A gate built on that scenario passes with the
      bug present -- which is what my first version of this test did, and why its negative
      control passed.
    * Meta returns nothing (no client, dead httpd, empty reply) -> prev="" and the old
      code's `if [ -n "$prev" ]` gate meant miss NEVER incremented, gave_up stayed 0
      forever, and every step burned the full AF_FRESH_WAIT. Measured on the head:
      wait_ms climbed 12390/24790/37180/49590/61990/74380 with gave_up=0.

    So this drives the sweep with a stub client whose meta replies are empty, which is
    the condition that actually occurred. The discriminating assertion is gave_up==1.
    """
    # Stub client: meta -> empty (prev stays ""), snapshot -> 503, POST -> ok.
    stub = tmp_path / "fake-client"
    stub.write_text(
        "#!/bin/sh\n"
        "# AF_CURL stub: $1.. = curl-ish args; we only need to be empty for meta.\n"
        "for a in \"$@\"; do case \"$a\" in *snapshot/meta*) exit 0;; esac; done\n"
        "for a in \"$@\"; do case \"$a\" in *need_after*) printf '503'; exit 0;; esac; done\n"
        "exit 0\n",
    )
    stub.chmod(0o755)
    extract = _stub_extract(tmp_path / "fake-extract")
    json_out = tmp_path / "af.json"
    env = dict(os.environ)
    env.update({
        "HTTP_PORT": "1",
        "ASTRO": str(tmp_path),
        "AF_STEPS": "6",
        "AF_ADJ": "1",
        "AF_SETTLE": "0",
        "AF_BACKLASH": "0",
        "AF_FRESH_WAIT": "1",
        "AF_RETRY_S": "0.2",
        "AF_FRESH_MODE": "1",
        "AF_JSON": str(json_out),
        "AF_FRAME": str(tmp_path / "af.jpg"),
        "AF_CURL": str(stub),
        "AF_EXTRACT": str(extract),
    })
    t0 = time.monotonic()
    r = subprocess.run(["/bin/sh", str(SWEEP)], env=env, capture_output=True, text=True,
                       timeout=120)
    elapsed = time.monotonic() - t0
    assert json_out.exists(), f"sweep wrote no JSON (rc={r.returncode}) stderr={r.stderr[-400:]!r}"
    data = json.loads(json_out.read_text())
    assert data.get("gave_up") == 1, (
        f"with meta returning nothing (prev empty) the sweep never gave up: "
        f"gave_up={data.get('gave_up')} wait_ms={data.get('wait_ms')}. The miss counter "
        f"must not be gated on having obtained a pre-nudge mtime -- that is exactly the "
        f"no-frame case, and it is what made every step burn the full wait on the head."
    )
    # 6 steps x 1s wait = 6s if giveup never fires; with giveup after 3 it is ~3s + overhead.
    assert elapsed < 12.0, f"sweep took {elapsed:.1f}s; giveup is not bounding the waits"


def test_stale_source_is_reported_as_stale_not_as_best_focus(tmp_path):
    """Non-vacuity. When no newer frame can arrive, the sweep must say so.

    This is the assertion that keeps the fresh-frame test above honest: it proves this
    suite can detect a sweep scoring the same cached frame repeatedly. If the handshake
    were removed from autofocus.sh, fresh_frames would drop to 0 here AND the distinct
    score assertion above would fail -- the suite cannot go quietly green.
    """
    # A source that accepts and never answers: no new frame can ever land.
    src = H.MjpegSource("stall", H._free_port())
    if src.error:
        pytest.skip(f"cannot run the fake MJPEG source: {src.error}")
    binary, reason = H._build(tmp_path)
    if reason:
        src.close()
        pytest.skip(f"cannot execute polaris-httpd here: {reason}")
    snap = tmp_path / "snap.jpg"
    snap.write_bytes(H._frame(7))
    old = time.time() - 30
    os.utime(snap, (old, old))
    port = H._free_port()
    proc = H._start(binary, port, tmp_path, snap,
                    env={"POLARIS_SNAP_FRESH_SEC": "1",
                         "POLARIS_SNAP_RETRY_SEC": "0",
                         "POLARIS_SNAP_BG_MAX_MS": "2000"},
                    mjpeg_port=src.port)
    try:
        data = _run_sweep(tmp_path, port, snap, steps=3, fresh_mode=1,
                          fresh_wait=1.0, frame=tmp_path / "af-stale.jpg")
        assert data.get("stale_frames", 0) >= 1, (
            f"nothing newer was ever available, yet the sweep reported "
            f"stale_frames={data.get('stale_frames')}. It must record that it scored "
            f"stale frames rather than presenting them as a valid V-curve."
        )
        assert data.get("state") in ("done", "failed"), f"unexpected state: {data}"
        # The sweep still completes -- a stale sample beats no sample.
        assert data["_rc"] in (0, 1), f"sweep crashed: rc={data['_rc']}"
    finally:
        _stop(proc, src)


def test_sweep_degrades_loudly_against_a_kit_without_the_handshake(tmp_path):
    """AF_FRESH_MODE=0 must reproduce the old behaviour and still complete.

    A site running an older polaris-httpd (no /api/snapshot/meta) must keep getting a
    sweep, not a failure -- and must be able to see that it ran blind. The JSON carries
    "handshake" for exactly that.
    """
    src, proc, snap, port = _serve_frames(tmp_path)
    try:
        data = _run_sweep(tmp_path, port, snap, steps=3, fresh_mode=0,
                          fresh_wait=2.0, frame=tmp_path / "af-old.jpg")
        assert data.get("handshake") == 0, (
            f"AF_FRESH_MODE=0 still probed for the handshake: {data.get('handshake')}"
        )
        assert data.get("fresh_frames", 0) == 0, (
            f"a sweep with the handshake disabled cannot legitimately claim fresh "
            f"frames: {data.get('fresh_frames')}"
        )
        assert data["_rc"] in (0, 1), f"sweep crashed with the handshake off: rc={data['_rc']}"
    finally:
        _stop(proc, src)


# ---------------------------------------------------------------------------
# Source-level guards. These run even when gcc or curl is missing and the executed
# tests above skip -- an unexecuted gate test is the #292/#299 failure mode this repo
# has been bitten by twice.

def test_sweep_uses_the_freshness_handshake():
    s = SWEEP.read_text()
    assert "need_after" in s, (
        "autofocus.sh no longer asks for a frame newer than the pre-nudge one; it is "
        "back to scoring whatever the cache holds, which is the #402 defect"
    )
    assert "/api/snapshot/meta" in s, (
        "autofocus.sh no longer reads the cached frame's mtime, so it cannot tell two "
        "frames apart"
    )
    loop = s[s.index("while [ \"$step\" -lt \"$STEPS\" ]"):]
    assert "grab_newer" in loop, (
        "the sweep loop is calling snap() directly again -- the exact line that scored "
        "stale frames"
    )
    assert '"fresh_frames"' in s and '"handshake"' in s, (
        "the sweep no longer reports how many samples were actually fresh; a sweep that "
        "ran blind would still claim best focus"
    )
    assert "AF_FRESH_GIVEUP" in s and '"gave_up"' in s, (
        "the sweep no longer abandons the fresh-frame wait after repeated timeouts; with "
        "live view off it would pay AF_FRESH_WAIT on every step -- 12 x 12 s of polling "
        "that can never succeed"
    )


def test_httpd_exposes_the_handshake():
    s = HTTPD.read_text()
    assert "need_after" in s, "serve_snapshot() no longer honours need_after"
    assert "X-Polaris-Frame-Mtime-Ms" in s, (
        "the served frame no longer carries its mtime; callers cannot ask for a newer one"
    )
    assert "static void serve_snapshot(int fd, const char *qs)" in s, (
        "serve_snapshot() lost the query string, so need_after can never be read"
    )
    assert '"/api/snapshot/meta"' in s, "the meta route is gone"
    # The refusal must not block: it is how a sweep waits for a frame, and the accept
    # thread also carries shutter release (264) and AF/MF drive (262).
    region = s[s.index("static void serve_snapshot(int fd, const char *qs)"):]
    region = region[:region.index("static void serve_snapshot_meta")]
    assert "snap_start_background()" in region, (
        "the need_after refusal no longer kicks a background refresh; a caller waiting "
        "for a newer frame would never get one"
    )
    assert "usleep" not in region and "nanosleep" not in region, (
        "serve_snapshot() now sleeps on the accept thread. That is the #370 regression: "
        "every order -- shutter release and AF/MF drive included -- queues behind it."
    )
