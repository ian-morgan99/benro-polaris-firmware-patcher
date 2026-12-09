# PC-side driver test of the v129 pin on a physical K-3 III (2026-12-09)

Answers the question "did you test the K-3 III and K-01 on the PC with the latest codebase and
test harness?" — previously the answer was no. It is now yes for the K-3 III, and still no for
the K-01 (see the last section for why).

## What was tested, and against what

| component | identity |
| --- | --- |
| driver pin | `866eca27c328bdca70d0d1e2376ccdf17be59793` — the exact pin v129 ships |
| host build | `out/v129-host-driver-prefix`, built by `scripts/build-host-driver-prefix.sh` |
| build proof | `pin=866eca27c  ptp2=344a633867dfaa5e  research-capture=verified` |
| body | Pentax K-3 Mark III, fw **2.20**, serial 8093033, `25fb:0189`, usb:001,013 |
| harness | `benro-polaris-test-harness` @ `ef4fc69` (2026-11-29), clean tree, v0.1.0 |

The build is the canonical one — same flag contract as shipping firmware, including
`-Dpentax_research_capture=true`, and the script fails loudly if the Pentax capture path did not
actually compile in. It did.

**That the CLI really loaded the new driver, not the system copy:** the system `gphoto2` is 2.5.28
and would otherwise be used silently. Verified by resolution, not assumption:

```
$ LD_LIBRARY_PATH=$P/lib ldd $(which gphoto2) | grep gphoto
  libgphoto2.so.6      => .../out/v129-host-driver-prefix/lib/libgphoto2.so.6
  libgphoto2_port.so.12 => .../out/v129-host-driver-prefix/lib/libgphoto2_port.so.12
$ strings $P/lib/libgphoto2.so.6.4.0 | grep 'libgphoto2/2\.5\.34$'
  .../out/v129-host-driver-prefix/lib/libgphoto2/2.5.34     # camlibs resolve to the new prefix
```

## Results — the K-3 III camera path is alive on the PC

| test | result |
| --- | --- |
| `--auto-detect` | `Pentax K-3 Mark III (MTP mode)  usb:001,013` |
| init / vendor enable | `Pentax init stage vendor enable succeeded; function flags 0x00000000` |
| `--summary` | fw 2.20, SD1 60874 MB, full capability block |
| `--list-all-config` | **1365 entries in 1.17 s, rc=0, zero errors** |
| `--capture-preview` | **76446-byte valid JPEG (1080x720 baseline) in 24 ms**, `get-frame returned 0x2001` |
| `--capture-image` | **PASS — `/IMGP4119.DNG` created on the camera**, 32.7 s |

The capture boundary trace shows the Pentax path executing end to end:

```
[pentax] capture=1 boundary=preconditions-enter
[pentax] capture=1 boundary=preconditions-return ptp=0x2001 size=576
[pentax] capture=1 boundary=initiate-enter focus=2 companions=0
[pentax] capture=1 boundary=initiate-return ptp=0x2001
New file is in location /IMGP4119.DNG on the camera
```

### Why this matters against the record

`docs/CURRENT-STATE.md` records the K-3 III camera path as **DEAD** on v122, with **248 config-path
failures**. On the PC, with the exact pin v129 ships, the same body returns 1365 config entries in
1.17 s with zero errors and completes a real capture. So the driver code at this pin is not the
cause of what was seen on the head.

Two caveats that must not be glossed over:

- **This is a PC, not the head.** The ARM build, the stage2 loader, `LD_LIBRARY_PATH` mapping and
  the hub topology are all different. A working PC path does not qualify the head.
- **The K-3 III has previously worked on the head**, so v122's failure is a regression against a
  known-good baseline rather than an untested body. `docs/CURRENT-STATE.md` records
  `o-v13c-boundary-trace-20260925` as *INSTALLED, RUNTIME-VERIFIED, K-3 III TWO-SHOT CANARY PASS*
  embedding libgphoto2 `4868d3649` and patcher build `8b075f5`, and a qualification run of ordinary
  capture plus five unique Astro-equivalent DNG captures with preview restoration at 15/15 complete
  JPEGs. That baseline is the thing to bisect against, and it is ~100 driver commits older than
  `866eca27c`.

So this result says the v129 pin is functionally sound on x86 and points the v122 head failure at
the head environment or at a driver change between `4868d3649` and `866eca27c`. It does not close
issue #70's Layer-0 item, and it does not qualify the head.

`--capture-image` taking **32.7 s** is also worth noting: it succeeded, but that is far outside any
AF sweep budget and matches the "BUSY/UNKNOWN for 63 seconds" shape recorded in `library.c`. Not a
v129 regression (this release changes no capture code), but it is a real latency observation on
this body.

## Harness run

`./.venv/bin/python -m pytest tests/ -q` → **468 passed, 36 skipped, 2 failed**.

Both failures are environmental and unrelated to v129:

```
FAILED tests/test_smoke.py::TestSmokeFunctionality::test_cli_help
FAILED tests/test_integration.py::TestOpenPolarisIntegration::test_harness_cli_integration
  args=['polaris-harness','--help'] returncode=1
  stderr= ModuleNotFoundError: No module named 'flask'
```

The installed console script's shebang is `#!/usr/bin/python3`, which does not exist on this
machine, so it runs under a system interpreter that lacks flask. Running the suite through
`./.venv/bin/python` — which has flask 3.1.3 — passes everything except those two subprocess-based
tests that invoke the broken entry point. Nothing here touches firmware or the driver.

**The harness cannot test what this release changed.** `src/polaris_harness/cli.py:686` states it
plainly: *"dry-run only — the harness never contacts or mutates a physical Polaris."* It replays
recorded traces and emulates ARM. Its K-3 III coverage is two scenarios
(`k3iii-async-capture-accepted-not-complete-v1`, `k3iii-async-capture-timeout-v1`) plus
`pentax-k3iii-settings-v1`. None of them exercise `/api/snapshot`, the freshness handshake, or
`autofocus.sh`. The ARM emulation I ran earlier covers load/relocation/bounded execution only.

## K-01: still not tested — and it cannot be, as things stand

Three separate blockers, all verified today:

1. **Not attached.** `lsusb` shows only `25fb:0189`. No `25fb:0131` (PTP mode) and no Pentax SCSI
   device (`lsscsi | grep -i pentax` is empty), so neither USB mode is reachable.
2. **No harness personality.** `personalities/` contains only `pentax-k1ii-settings-v1` and
   `pentax-k3iii-settings-v1`. There is no K-01 personality, so the harness has no model of it.
3. **The K-01 lane was already open before this release.** Last evidence is
   `docs/evidence/k01-polaris-scsi-absent-20261128/`, and an existing workspace todo — "Test K-01
   on PC (SCSI visibility first)" — is still not started.

The K-01 is also the one body with a *different* preview cadence, which is exactly the risk in
shipping `g_snap_fresh_sec=18` and `AF_FRESH_WAIT=12` derived from K-1 II measurements alone. That
risk remains unmeasured.

## What this does and does not establish

Established: the v129 driver pin initialises, enumerates a deep config tree fast, delivers live-view
frames and completes a still capture on a physical K-3 III on a PC.

Not established: anything about the head's K-3 III behaviour; anything at all about the K-01; and
anything about the AF freshness handshake, which cannot run on a head at all until
`autofocus.sh` has an HTTP client (see `v129-af-sweep-inert-no-curl-20261209.md`).
