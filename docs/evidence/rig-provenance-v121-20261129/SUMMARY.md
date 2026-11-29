# Rig provenance verification — v121 installed stack (2026-11-29)

Identity-first check performed on rig `d13e86` at `192.168.0.1`, per the requirement that installed
provenance be reconciled before any further flash. No camera was attached during this check; it inspects
the installed stack only. Nothing was written to the device.

## Verdict

**The installed stack is byte-for-byte the published v121 kit.** All four loaded component hashes match
`out/astro-v121-companion-reporting-complete-kit-20261128` exactly, and the project's own gate reports
`CANDIDATE IDENTITY: PASS (deployable)`.

## Firmware

```text
/app/FwVer -> FwVer:6.0.0.54.121;date:2026.11.28;
```

Registry binding (`docs/RELEASE-VERSION-STATE.md:168`):

```text
version_commit_binding=6.0.0.54.121|libgphoto2=089ae66c74f02f8b0305ffd5847ef18f56d880c4|patcher=9065600f1c764666ce75193d3a50b4...
```

This resolves the `.117 / .118 / .119` conflict noted in the review: those records are historical. The
live device is `.121`, and v119 does have its own registry row (`RELEASE-VERSION-STATE.md:166`).

## Camera service process

The binary is **not** named `pgphoto`. An exact-name `pgrep -x pgphoto` returns nothing — that is a false
negative, not an absent service. The real process is:

```text
pid 249  /app/lib/stage2/pgphoto.stage2ondisk
pid 278  /bin/sh /app/lib/stage2/camera_usb_supervisor.sh
```

Use `pgrep -f pgphoto.stage2ondisk` (or read the supervisor) rather than an exact-name match.

## Loaded libraries (`/proc/249/maps`)

```text
/app/lib/stage2/libgphoto2.so.6
/app/lib/stage2/libgphoto2_port.so.12
```

Only the Stage-2 copies are mapped. No system libgphoto2 is loaded into the process.

## Wrapper environment (`/proc/249/environ`)

```text
LD_LIBRARY_PATH=/app/lib/stage2:/app/lib
IOLIBS=/app/lib/stage2/libgphoto2_port/0.12.2
CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34
LD_PRELOAD=/app/lib/stage2/libpolaris_stage2.so
```

The Stage-2 gate shim is confirmed preloaded, and both search paths point at `/app/lib/stage2`.

## Dual-path hashes — kit vs live rig

| Component | Kit | Live rig | Match |
|---|---|---|---|
| `libgphoto2.so.6` | `e3f295b3124396e00d961e159be4f1ea` | `e3f295b3124396e00d961e159be4f1ea` | **YES** |
| `libgphoto2_port.so.12` | `230b6fbc8cfe9190022c49d93febac45` | `230b6fbc8cfe9190022c49d93febac45` | **YES** |
| `libpolaris_stage2.so` | `f3d14a35d69f673c9a8f775929e6869d` | `f3d14a35d69f673c9a8f775929e6869d` | **YES** |
| `libgphoto2/2.5.34/ptp2.so` | `84c724e23a447a688a445f6f18dd9a46` | `84c724e23a447a688a445f6f18dd9a46` | **YES** |

MD5 was used because the kit records no hashes in
`docs/release-summaries/astro-v121-companion-reporting-complete-kit-20261128.json` — that file contains
only `baseline`, `purpose`, `changes`, `known_limits`, `validation_focus`. **Gap worth fixing:** a release
summary with no component hashes cannot be used to verify an installed device; the kit directory has to be
kept around. Recommend adding per-file SHA-256 to future release summaries.

## Shadowing check

```text
/app/lib/stage2/libgphoto2/2.5.34/ptp2.so  -> present, md5 84c724e2...
/usr/lib/libgphoto2/2.5.34/ptp2.so         -> ABSENT
```

There is **no** system-path `ptp2.so`, so no stale camlib can shadow the Stage-2 copy. This matters because
`CAMLIBS` is set explicitly, but a stray `/usr/lib` camlib would still be reachable if anything reset the
environment.

## Kit completeness — six required archives

The release summary's own `validation_focus[0]` names six mandatory archives. All six are present:

```text
OK  FwPkt.zip                       -> FwPkt.zip
OK  polaris-astro.zip               -> astro-bundle/COPY-TO-SD-CARD-ROOT/polaris-astro.zip
OK  polaris-wifi.zip                -> astro-bundle/COPY-TO-SD-CARD-ROOT/polaris-wifi.zip
OK  astro-bundle.tar.gz             -> astro-bundle.tar.gz
OK  astrometry-indexes.zip          -> astro-bundle/COPY-TO-SD-CARD-ROOT/astrometry-indexes.zip
OK  polaris-sd-package.zip          -> polaris-sd-package.zip
```

**Method note:** an ad-hoc check against the kit root alone reports three of these as missing. They live
under `astro-bundle/COPY-TO-SD-CARD-ROOT/`. Anyone re-running this must search the whole kit tree, or use
the project gate — a root-level-only check produces false "incomplete kit" results.

## Gate result

```text
$ python3 scripts/verify-candidate-identity.py \
      out/astro-v121-companion-reporting-complete-kit-20261128 --require-deployable
CANDIDATE IDENTITY: PASS (deployable)
```

Note the script takes `candidate_dir` as a **positional** argument; `--kit <dir>` is not a valid flag.

## What this does and does not establish

**Establishes:** the rig is running exactly the published v121 bytes — firmware, libgphoto2, port library,
Stage-2 shim and ptp2 camlib — with the gate preloaded and no shadowing. Provenance is reconciled; no
flash is needed to reach a known-good state.

**Does not establish:** that any camera operation works. `ptp2.so` is dlopened only on camera attach, so
its hash matching does not imply it has ever executed successfully on this device. Every AF, shutter,
preview, capture and publication row remains UNRUN on the rig (Layer-B). Layer-A results from the PC are
recorded separately in `docs/evidence/test-results-2026-11-29-k3iii-k01-k1ii.md`.

## Full install-manifest verification — 12/12 SHA-256 match on device

`install-manifest.json` lists **device** paths (not kit-relative), so verifying it means hashing the files
on the rig, not in the kit directory. An earlier ad-hoc check reported all 12 as "missing" purely because
it looked for `/app/...` paths inside the kit tree — that is a false negative, recorded here so nobody
re-derives it.

```text
$ ssh root@192.168.0.1 'sha256sum <each manifest path>'   vs  install-manifest.json "sha256"

/app/FwVer                                        d7b6d4e853a37074  MATCH
/app/bin/polestar_app                             a5e58ffd76670cf9  MATCH
/app/lib/stage2/pgphoto.stage2ondisk              fcce947ff5525629  MATCH
/app/lib/stage2/libpolaris_stage2.so              2ffe4b5777599124  MATCH
/app/lib/stage2/libgphoto2.so.6                   cefa7b399b8c25ad  MATCH
/app/lib/stage2/libgphoto2_port.so.12             7ed60624da858b07  MATCH
/app/lib/stage2/libgphoto2/2.5.34/ptp2.so         5fe7f78fe7471900  MATCH
/app/lib/stage2/libgphoto2/2.5.34/pentax.so       06c03311b4abfbc2  MATCH
/app/lib/stage2/libgphoto2_port/0.12.2/usb1.so    421c50cc47cec730  MATCH
/app/lib/stage2/libgphoto2_port/0.12.2/usbscsi.so c60fc14ed14c6a92  MATCH
/app/lib/stage2/camera_usb_supervisor.sh          65ce4e29998adb1a  MATCH
/app/openpolaris-libgphoto2-provenance.txt        6c5d4d3f07d7675e  MATCH

verified OK=12 mismatch=0 missing=0
fwver_content: FwVer:6.0.0.54.121;date:2026.11.28;
```

`FwPkt.zip` also matches its recorded SHA-256:
`06287ab1576a0193d9d839a18120c8071f3665f2f60e6e1a968a58cf141f1d68`.

### This satisfies the pre-flash gate

The review required: *"Do not flash until the exact currently installed packet has a registered,
SHA-verified restore copy."* That condition is now met. The installed device matches the v121
`install-manifest.json` byte-for-byte across all 12 files, and `FwPkt.zip` in the kit matches its recorded
hash — so **the v121 kit itself is a SHA-verified restore packet for the current state**. Re-installing it
returns the rig to exactly what is running now.

Source provenance recorded in `build-source-provenance.txt`:

```text
requested_version=2.5.34   actual_version=2.5.34
git_commit=089ae66c74f02f8b0305ffd5847ef18f56d880c4
patcher_commit=9065600f1c764666ce75193d3a50b4e664700d86
dirty_diff_hash=            (clean tree)
```

Note `input_sha256=` is empty and `vanilla_source_explicit=0` — the build did not pin a vanilla upstream
tarball hash. Not blocking, but worth tightening in the release process.

### Three-way confirmation under one algorithm

The MD5 table above compares kit to device; the manifest uses SHA-256. Hashing the kit's own files with
SHA-256 closes the loop so kit, manifest and device are all confirmed under the *same* algorithm rather
than transitively:

| Component | kit SHA-256 | manifest / device SHA-256 | Match |
|---|---|---|---|
| `libgphoto2.so.6` | `cefa7b399b8c25ad8801…` | `cefa7b399b8c25ad…` | **YES** |
| `libgphoto2_port.so.12` | `7ed60624da858b0755ab…` | `7ed60624da858b07…` | **YES** |
| `libpolaris_stage2.so` | `2ffe4b57775991249d1a…` | `2ffe4b5777599124…` | **YES** |
| `ptp2.so` | `5fe7f78fe747190021e3…` | `5fe7f78fe7471900…` | **YES** |
| `ondisk/pgphoto.stage2ondisk` | `fcce947ff5525629f235…` | `fcce947ff5525629…` | **YES** |

Kit layout note: the Stage-2 payload lives under `stage2-ondisk/ondisk/` (scripts, shim,
`pgphoto.stage2ondisk`) while the libraries sit directly in `stage2-ondisk/`. Hashing
`stage2-ondisk/pgphoto.stage2ondisk` finds nothing — it is at `stage2-ondisk/ondisk/pgphoto.stage2ondisk`.

## Reproduce

```bash
ssh root@192.168.0.1 'cat /app/FwVer'
ssh root@192.168.0.1 'P=$(pgrep -f pgphoto.stage2ondisk | head -1); \
  grep -oE "/[^ ]*(libgphoto2[^ ]*|ptp2\.so)" /proc/$P/maps | sort -u; \
  tr "\0" "\n" < /proc/$P/environ | grep -E "^(CAMLIBS|IOLIBS|LD_PRELOAD|LD_LIBRARY_PATH)="'
ssh root@192.168.0.1 'md5sum /app/lib/stage2/libgphoto2.so.6 \
  /app/lib/stage2/libgphoto2_port.so.12 /app/lib/stage2/libpolaris_stage2.so \
  /app/lib/stage2/libgphoto2/2.5.34/ptp2.so'
find out/astro-v121-companion-reporting-complete-kit-20261128 -name "ptp2.so" -exec md5sum {} \;
python3 scripts/verify-candidate-identity.py out/astro-v121-companion-reporting-complete-kit-20261128 --require-deployable
```
