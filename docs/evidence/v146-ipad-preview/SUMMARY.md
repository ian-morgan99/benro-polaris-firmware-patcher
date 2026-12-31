# Astro v146 · Benro Connect K-1 II preview trial

**[Privately published and verified](https://github.com/ian-morgan99/PrivateResearch/tree/88a298b19fef4a72bfdc7410690faaaad993d6d1/firmware-packets/6.0.0.54.146--astro-v146-ipad-preview-20261231), physical test pending.** This build offers a way to
compare the K-1 II native stream with and without 4:2:2 conversion for one
receiver. A clean iPad run has yet to be demonstrated. See the
[crash evidence and replay](../issue-363-ipad-crashes-20261231/SUMMARY.md)
and [redacted report](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/issues/363#issuecomment-8259811221).

## Exact inputs and outputs

- Firmware and Astro kit `astro-v146-ipad-preview-20261231`, display version `6.0.0.54.146`.
  [Change summary](../../release-change-summary-v146-astro.json).
- Clean [patcher](https://github.com/ian-morgan99/benro-polaris-firmware-patcher/commit/6b2c76031775f845829586e7e75d6d37b0222d6b)
  and [v145 driver pin](https://github.com/ian-morgan99/libgphoto2/commit/bb692aaf1c8be280c4ed03e41a76f3c3f6664c22).
  The build used an isolated clone of main to exclude unrelated workstation changes.
- Stock packet SHA-256 `f980fe5245a1f85b58d0c2db523402d1af72ddfff782acba99a4eadfdca54d2f`.
  The initial doctor refused the dirty checkout. The isolated doctor passed
  26 checks, warned about an absent historical v90 fixture and skipped
  measuring the kit before it existed. The completed kit passed archive checks.
- Firmware ZIP SHA-256 `07132b1d2542310a6116c419d19c954df26870d663f9885b963d74e46acc8eab`,
  MD5 `16e02e59c6d307f03d3724c01440a4f1`.
  Appfs MD5 `737f8dc6113e66b4327076995b046f73`.
- The install manifest differential against v145 reports FwVer, source
  provenance and the Stage-2 loader. The launcher also changed and is
  outside that differential. Verified the actual launcher and loader from
  the built appfs. Check these SHA-256 values again after installation.

| Runtime path | SHA-256 |
|---|---|
| `/app/bin/pgphoto` | `76da95d29599fb9f2a66ca3614bdebd31a9549dea8c1480b022045c1105ddbb5` |
| `/app/lib/stage2/libpolaris_stage2.so` | `8435dfb2f6fdbb22c9d582613847e3288fff77dd3155fcf415a41e06d05de718` |
| `/app/lib/libturbojpeg.so.0` | `da58f3bd4e6a17dff2a9585b604ae378e9bc00a160804f8b207634d1bc750b0d` |

## Results

PrivateResearch main was verified at `88a298b19fef4a72bfdc7410690faaaad993d6d1`.
All 17 files fetched from this exact commit matched the publication
directory. All six download SHA-256 checks passed. The downloaded firmware
tree matched the local build and all six firmwareInfo entries passed.
The archive audit returned 21 passes, no failures and no unknowns.
Local transcripts and private readback are under `out/v146-work/`.

The workstation identity check previously read the new variable as
`STAGE2_K` because its grep expression omitted digits. The updated
[identity checker](../../../scripts/device-identity.py) reads the complete
name and fails closed on a missing launcher read. All six focused identity
tests passed. Running its remote commands against the extracted v145 and
v146 application filesystems yielded no unknown components or undeclared
settings. This tool change does not modify either release.

All 12 extracted manifest entries and eight registered component digests
matched the package. The v146 codec matches the ARM replay codec. The
v146 BusyBox head applet read a complete test address with the launcher's
18-byte limit under QEMU. All six firmwareInfo entries and all 21 local
archive checks passed. Release checks passed with the source on main.

The [full package gate](gate.txt) then passed **38 checks, zero failures,
zero skips** on this exact ZIP. It checked the stock firmwareInfo, v145
differential, registry hashes for 36 packets, the shipped loader under ARM
emulation and the driver at the pinned commit. The canonical workspace also
contains independent host-side tests outside the release source. Its Python
suite reported 1,521 passes, 13 skips and 19 passing subtests. The separate
six-test identity check above includes the subsequent host-only fix.

The [isolated builder](build-gate.txt) reported 35 passes, zero failures and three skips.
It passed ARM loader emulation, 41 deterministic checks, 1,470 Python
tests and 36 driver tests. The Astro suite reported 78 passes and six skips.
The isolated build lacked stock, previous-version and registry inputs at
the gate's default paths. All three were checked with canonical inputs.
The deterministic sub-suite skipped the explicit-source and package
construction scripts requiring arguments. The separate source preflight
passed. The official builder produced the packet.

## Recovery and handset trial

The lab head reported v145 on 31 December at the first preflight.
The device identity check passed and all 13 mandatory installation digests
matched. The receipt at `out/astro-v145-raw-preview-20261230/install-receipt.txt`
matches [the recovery set](https://github.com/ian-morgan99/PrivateResearch/tree/c106a8e7ea4577224a8d7831596b2814d399adda/firmware-packets/6.0.0.54.145--astro-v145-raw-preview-20261230).
Verified `out/astro-v145-raw-preview-20261230/FwPkt.zip` SHA-256
`2b72581d1b2680b0a1eadf126d449819875a550da3526f99f2df0b545b12d774`,
MD5 `bee0ebd90a5ddde270a8a61adac7a21e`, appfs MD5
`bc410139e1f012bd1ba19eec6ccb9ec5`.

After the pause the workstation route was through Ethernet, with no Polaris
AP association. No staging through that route. Reconfirm target identity,
power, card health, restore match, camera idle and index coverage before
the [supported install](../../FIRMWARE-INSTALL-PROCESS.md). Record the
firmware and kit receipt, loaded components and camera canary separately.

**The default remains off.** To select a receiver, put only its verified
Polaris-network IPv4 address as ASCII in `polaris-k1ii-422.txt` at the SD
root using a reader with the head shut down. Start the head and confirm
the address still matches. Require the Stage-2 `K-1 II 422 preview fd=`
message in Clog on opening Live View. Compare off, on, off, recording
overlay settings, orientation, reconnects, exits and full-frame integrity.
Removing the marker on a powered-down card restores the default on restart.
The launcher reads the selector at process start. Verify the card is
mounted and the variable is present in the running process. If application
startup preceded mounting the card, bring the K-1 II online after boot
so the [USB supervisor](../../../container/ondisk/camera_usb_supervisor.sh)
can handle normal camera arrival. Never relaunch pgphoto by hand.
The iPad, iPhone, K-3 III, Android, Canon and WebUI checks remain open.
