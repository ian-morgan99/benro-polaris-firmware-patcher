# K-01 direct PC test on the v122 driver pin — 2026-12-01

Bounded, non-destructive test of the physical Pentax K-01 attached to the host PC,
using the **v122 driver pin** and the **latest Benro harness `main`**.

## Identity (verified, not assumed)

| item | value |
|---|---|
| Camera | `Bus 001 Device 010: ID 25fb:0130 Pentax Ricoh Imaging Co., Ltd K-01` |
| USB mode | MSC (`bDeviceClass 00`, one interface `08/06/50` → `usb-storage`) |
| SCSI node | `/dev/sg1`, vendor `PENTAX `, model `DSC_K-01` |
| Driver pin | `276ef74378e812237d3cbbaae86088c7387781bc` — the exact v122 `libgphoto2=` pin from `docs/RELEASE-VERSION-STATE.md:170` |
| Driver build | meson, `/tmp/k3iii-v122-pc-3tvuaD` (2026-11-30 21:25), re-laid-out as an install prefix at `/tmp/v122prefix` |
| camlib | `libgphoto2/2.5.34/pentax.so` md5 `1e60538f0d055fdd7e4a76549c3b09e5` |
| iolib | `libgphoto2_port/0.12/usbscsi.so` md5 `f28a612fec74335ce5cd986f52fae802` |
| core | `libgphoto2.so.6.4.0` |
| Harness | `main` @ `a81b88d` (canonical, clean tree) |
| Host `gphoto2` | 2.5.28, loading the v122 modules via `LD_LIBRARY_PATH`/`CAMLIBS`/`IOLIBS` — confirmed in the debug trace, not assumed |

Host udev rule `99-pentax-mtp-ignore.rules` was in place; `fuser /dev/sg1` showed no
competing owner and no GVFS camera mount existed.

## Results

### 1. Harness K-01 PC-transport gate — PASS

```
POLARIS_K01_DRIVER_PREFIX=/tmp/v122prefix \
  .venv/bin/python -m pytest tests/test_k01_pc_transport.py -q
1 passed in 1.97s
```

The gate asserts exactly the v122 contract: `--auto-detect` yields **one** row,
`Pentax K01  usbscsi:/dev/sg1`, and **no** plain `usb:001,010` row (the shadowed
645D/PTP row is correctly absent — `dd676defb`, `9669e360e`), then reads shutter,
aperture and ISO in one session and proves both the camlib and the usbscsi iolib
appear in the trace.

### 2. Read matrix — PASS

Fresh session per widget, v122 modules:

| widget | value |
|---|---|
| `shutterspeed` | `1/200` |
| `aperture` | `5.6` |
| `iso` | `800` |

`--summary` additionally reports `fixed iso 800`, `auto iso 100-25600`,
`lens min aperture 4.0`, `lens max aperture 22.0`. ISO is `Type: RADIO`,
`Readonly: 0`, with 25 advertised one-stop choices `100…25600`.

This reproduces the 2026-11-22 hardware-log baseline exactly.

### 3. ISO write — still FAILS (known defect, new data point)

Bounded single-variable test, restore attempted on every branch:

```
baseline (fresh session)      iso = 800
write advertised 640          *** Error *** Failed to set new configuration value 640 for configuration entry iso.
verify (fresh session)        iso = 800        → not applied
restore                       not needed (unchanged)
post-restore (fresh session)  iso = 800
```

Producing code, `camlibs/pentax/library.c:979-989`:

```c
result = pslr_set_iso (&camera->pl->pslr, iso, 0, 0);
if (result != PSLR_OK) return pslr_result_to_gp (result);
result = pslr_get_status (&camera->pl->pslr, &status);
if (status.current_iso != (uint32_t) iso) {
        gp_log (GP_LOG_ERROR, "pentax", "ISO did not apply: requested %d, got %u",
                iso, status.current_iso);
        return GP_ERROR;
}
```

Trace line: `pentax (0): ISO did not apply: requested 640, got 800`. The SCSI
command completed (`scsi cmd result: 0`) and the body answered a full status
buffer; the camera simply did not change ISO. So the failure is **body-side
refusal, not a transport error** — the driver's fail-closed verification is
behaving correctly.

`640` is a **new data point**: the 2026-11-22 record covers `400` on both builds
and mentions `640` only as also refused on `dd676defb`. This run confirms `640`
still fails on the newer `276ef7437` pin, i.e. the intervening driver work
(`2924c001a`, `27934ed2e`, `2b8551fb2`, `dd676defb`) did not change it. The body
reports one-stop steps, so fractional-step selection is ruled out as the sole
explanation, consistent with the earlier finding.

Owner: **libgphoto2 #117** (canonical K-01 model-specific capability
verification). Related: patcher **#379** (K-01 SCSI controls do not reach
Polaris).

## Harness suite baseline (main @ a81b88d)

```
468 passed, 36 skipped, 2 failed in 10.61s
FAILED tests/test_smoke.py::TestSmokeFunctionality::test_cli_help
FAILED tests/test_integration.py::TestOpenPolarisIntegration::test_harness_cli_integration
```

Both failures are the same root cause and are **environmental, not a harness
defect**: the venv has no `flask` installed while `pyproject.toml:28` declares
`Flask>=3.0`, so the `polaris-harness` console script dies on import. The
`fix/arm-emulator-flask-coupling` branch (`ef4fc69`, "stop forcing Flask on every
polaris_harness import") is the in-flight fix and is **not** on `main`; the same
two tests fail identically on that branch. Recorded, not filed as new.

## Not tested / not claimed

- **PTP mode (`25fb:0131`) not exercised.** The body is physically in MSC mode;
  switching USB mode requires a camera-menu action, which was not performed. The
  ptp2 gate (`tests/test_pentax_ptp_pc_transport.py`) covers `k1ii`/`k3iii` only
  and has no K-01 parameter, so there is no PTP-mode K-01 coverage to run.
- No capture, no shutter release, no card write, no delete, no firmware change.
- No Polaris appliance or OpenPolaris participation — this is direct-PC evidence
  only and does not qualify any release.
- `jpegquality` / `jpegresolution` returned no `Current:` line in the batch run;
  not investigated, and not claimed either way.

## Reproduction

`out/k01-probe.sh` (read-only; add `--write-iso` for the bounded write test).
Raw traces: `iso-write-640.debug`, `unknown-model-callerbug.debug`.

### Caller trap worth recording

`--camera "Pentax:K01"` returns `-105 Unknown model` on this pin. That is the
*config-key* form; `--camera` needs the **abilities display name**
`Pentax K01`. Word-splitting the name in a shell variable produces the identical
`-105`, which reads exactly like a driver regression but is a caller bug. The
harness gate uses the correct form, which is why it passes.