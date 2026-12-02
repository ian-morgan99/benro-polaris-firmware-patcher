# v123 installed on the rig — 2026-12-02

Candidate `astro-v123-pc-used-leak-fix-20261202`, display version `6.0.0.54.123`.
Head only. No camera was attached during this install, so this is an **identity**
result, not a hardware qualification result.

## Before

| field | value |
|---|---|
| head FwVer | `6.0.0.54.122` |
| `/app/lib/libgphoto2.so.6` | `e3f295b3124396e00d961e159be4f1ea` (v122) |
| uptime | 26509 s |

The pre-install read of `e3f295b3…` independently corroborates the v122 row added to
`docs/component-identity.json` earlier the same day.

## Step 0 — performed this time (v122 skipped it)

`docs/evidence/rig-install-v122-20261130/SUMMARY.md` carries a section headed
"Deviation recorded: checklist step 0 was not performed before flashing". Step 0 was
performed here before anything was written to NAND:

| check | value | source |
|---|---|---|
| local `firmware/FwPkt.zip` SHA-256 | `f980fe5245a1f85b58d0c2db523402d1af72ddfff782acba99a4eadfdca54d2f` | computed |
| approved stock row | `f980fe5245a1f85b` | `docs/FWPKT-PROVENANCE-CONTRACT.md:58` |
| stock recorded in candidate | same digest | `RELEASE-IDENTITY.md` |
| stock v122 was built from | same digest | v122 `astro-candidate-manifest.json`, `release-change-manifest.json` |

All four agree, so the build consumed the approved stock packet.

## Procedure actually used

1. `scripts/polaris-bt-keepalive.sh` armed first (`keepalive.log`). Reached
   `phase=control-up`; GATT hold then dropped and the script continued on the Wi-Fi
   keepalive alone — identical to the behaviour recorded for v122, and its documented
   fallback. `release-fwpkt.sh` refuses to touch a device without this (issue #339).
2. `scripts/release/install-astro-kit.sh … --reboot` was attempted first and **refused**
   (`install.log`): `kit built for 6.0.0.54.123 / head runs 6.0.0.54.122`. That gate is
   correct — the driver fix lives in `appfs`, so the firmware has to move first. No
   override was used.
3. `scripts/release/release-fwpkt.sh out/astro-v123-pc-used-leak-fix-20261202`
   (`pass1.log`). Staged MD5s verified on-device before triggering, including
   `appfs 14ca6fbc04cecd44700b2adf397882a7`, which matches `RELEASE-IDENTITY.md`.
   Reboot confirmed by uptime reset (26509 s → 23 s); device dark ~75 s.
   Its step 6 reported `INSTALLED BUILD IDENTITY: FAIL` naming only the **kit**
   build_id (`astro-v122-…`). That is expected two-pass behaviour: a flash replaces
   `appfs` and therefore deletes the kit and the boot hook. v122's evidence records the
   same outcome.
4. `scripts/release/install-astro-kit.sh … --reboot` (`kit.log`) — the supported way to
   put the kit on after a flash. Result `Kit status: installed-verified`, receipt
   appended to the candidate's `install-receipt.txt`. First confirmation
   `httpd=1 hook=1 port8090=0`; after the script's reboot, `8090 answering after 30s`,
   `http://192.168.0.1:8090/ is serving`.

## After (read live from the device)

`python3 scripts/device-identity.py --expect-release 6.0.0.54.123` →
**VERDICT: IDENTITY VERIFIED (exit 0)**.

| component | on head | v123 staged | vs v122 |
|---|---|---|---|
| `libgphoto2.so.6` | `7fe0c8eea5da4008c6c5f9a298921378` | same | **changed** (was `e3f295b3…`) |
| `libgphoto2/2.5.34/ptp2.so` | `0684682cd55eb0e1f4388b6c06f862f6` | same | **changed** (was `19dc0f34…`) |
| `libpolaris_stage2.so` | `5f6658cc40f62af16a1cdd9c603bb5c6` | same | **changed** (was `f3d14a35…`) |
| `pgphoto.stage2ondisk` | `79d4454fe2a674b32127698d0ee7aac1` | same | unchanged (v117) |
| `pentax.so`, `libgphoto2_port.so.12`, `usb1.so`, `usbscsi.so` | as v122 | same | unchanged |
| `FwVer` | `6.0.0.54.123;date:2026.12.02;` | — | advanced |

`ptp2.so` was checked in both trees on the head (`libgphoto2/2.5.27.1/` and
`libgphoto2/stage2/libgphoto2/2.5.34/`) and both carry the new digest.

Every one of the eight live hashes was cross-checked against the staged package before
being written into `docs/component-identity.json`; none were registered on trust.

## Registry state

`6.0.0.54.123` is registered with status
`INSTALLED-IDENTITY-VERIFIED-NOT-HW-QUALIFIED`, deliberately **not** `CERTIFIED`.
Identity is proven; the fix's behaviour is not. The three changed binaries are also
registered as artifacts labelled `shipped-astro-v123` with source commit `b60d0e0a5`.

## Not claimed

- No capture, delivery, or `-110` regression test was run: no camera on the bus at
  install time (`canary-probe.py --probe` → `model=none state:-2`).
- The `pc->used` leak fix is therefore **device-installed**, not hardware-qualified.
  Promote to `CERTIFIED` only after a round that takes several captures and confirms
  delivery succeeds without the wedge.
- No Benro Connect / Manual / Bulb physical regression pass has been run on v123.

## Files

| file | contents |
|---|---|
| `keepalive.log` | keepalive phases |
| `install.log` | the refused kit install (version gate) |
| `pass1.log` | firmware flash and on-device MD5 verification |
| `kit.log` | kit install, reboot, WebUI serving |
