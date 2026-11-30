# v122 installed on the rig — 2026-11-30

Candidate: `astro-v122-config-name-fix-refusal-log-20261130` (`6.0.0.54.122`)
Target: Polaris head, `root@192.168.0.1`, AP `polaris_d13e86` (host joined on `wlp8s0`, host address `192.168.0.4`).

## Before

| | value |
|---|---|
| `/app/FwVer` | `FwVer:6.0.0.54.121;date:2026.11.28;` |
| uptime | 15586 s |
| kit `build_id` | `6.0.0.54.121-astro-v121-companion-reporting-complete-kit-20261128` |
| `/app/lib/stage2/libgphoto2.so.6` MD5 | `e3f295b3124396e00d961e159be4f1ea` |
| camera | none attached (no Pentax under `/sys/bus/usb/devices/*/product`) |
| `/app/sd` free | 55 504 064 KB |

## Procedure actually used

1. `scripts/polaris-bt-keepalive.sh` armed first. `release-fwpkt.sh` refuses to touch a device
   without it (issue #339, enforced not advised). Reached `phase=control-up`; GATT hold dropped
   and the script continued on the Wi-Fi keepalive alone, which is its documented behaviour.
2. `scripts/release/release-fwpkt.sh out/astro-v122-config-name-fix-refusal-log-20261130`
   (`pass1.log`). This is the only installer that stages the extracted `FwPkt/` tree, which is
   what the on-boot watcher consumes.
   - Gate passed: zip SHA-256 `a733d2bd728e8065…` matched `install-manifest.json`; device family
     check accepted `6.0.0.54.121`.
   - Staged, then **on-device MD5s verified**: rootfs `778b27bc…`, appfs `c85c26e1ca42e2e53e0fa8250a86e726`
     (matches the value recorded in the provenance row), polaris403, polaris413.
   - Reboot sent; device dark ~60 s; **uptime 16310 s → 17 s**, so the reboot is confirmed by
     uptime reset rather than by a ping.
   - `[6/6]` reported `INSTALLED BUILD IDENTITY: FAIL`: firmware flashed, kit build_id still v121.
     This is issue **#393** — phase 6 verifies the kit before phase 7 installs it, so a fresh
     flash needs a second pass. It is not an install failure.
3. Second `release-fwpkt.sh` run (`pass2.log`) short-circuited at preflight: device already
   reported `6.0.0.54.122` **and** identical provenance (`git=276ef7437 patcher=e572f7f6f`), so it
   printed "nothing to do" and exited before reaching the kit step. No override was used; the
   documented kit entry point was used instead.
4. `scripts/release/install-astro-kit.sh out/astro-v122-config-name-fix-refusal-log-20261130 --reboot`
   (`kit.log`) — THE supported way to put the kit on a device after a flash, because a flash
   replaces appfs and therefore deletes both the plate solver and the boot hook.
   - Result: `Kit status: installed-verified`, receipt appended to the candidate's
     `install-receipt.txt`.
   - First confirmation showed `httpd=1 hook=1 port8090=0`; the script rebooted and reported
     `8090 answering after 30s`, `http://192.168.0.1:8090/ is serving`.

## After (read live from the device)

| | value |
|---|---|
| `/app/FwVer` | `FwVer:6.0.0.54.122;date:2026.11.30;` |
| kit `build_id` | `astro-v122-config-name-fix-refusal-log-20261130` |
| kit `patcher_commit` | `e572f7f6fc0db32090c103a0cf9bcde4a57e7c60` |
| `/app/lib/stage2/libgphoto2/2.5.34/ptp2.so` | 1 207 164 bytes |
| `pentax-write: refusing write; body reports %s=no` | 1 occurrence |
| `unknown-bit` | 1 occurrence |
| `/app/astro/polaris-solve` | present |
| `http://192.168.0.1:8090/` | HTTP 200 |

Both driver fixes are therefore present in the bytes the head actually loaded, not merely in the
candidate. The config-name fix (#369/#389) has no observable string — its helpers are `static` —
so its proof remains the offline behavioural checker (11/11 truth-table rows, 11 wired call sites).

## Reachability note, because it nearly caused a false report twice

- Before the AP was joined, `192.168.0.1` answered ping with **TTL 63** and refused SSH: that is
  the home cable router one hop away, the exact false positive AGENTS.md warns about. After
  joining `polaris_d13e86`, the same address answers with **TTL 64** on `wlp8s0` (`192.168.0.0/24`
  link route) and SSH works. TTL and the owning interface, not reachability alone, distinguish
  the two.
- Immediately after the kit script's reboot, SSH returned `Connection refused` and 8090 returned
  nothing for ~60 s. Per the documented rule, unreachable is *unknown*, never failed. Both
  recovered by t=90 s. Nothing was re-run blind during that window.

## Deviation recorded: checklist step 0 was not performed before flashing

`docs/FIRMWARE-INSTALL-PROCESS.md` "Checklist for every install" step 0 requires a digest-verified
restore packet for the *currently installed* release **before** flashing, because `/app` is writable
UBIFS with no A/B slot and no automatic fallback -- a flash cannot be undone by rebooting. I armed
the keepalive (step 1) and confirmed the registry row (step 2), but went straight to staging without
verifying a v121 restore packet first. That is a process fault, recorded here rather than buried.

Rollback **is** available, verified after the fact:

- `out/astro-v121-companion-reporting-complete-kit-20261128/FwPkt.zip`, 68 416 992 bytes
- MD5 `46a293dce16de0f505ef47b91f8c374a` -- matches the v121 provenance row exactly
- SHA-256 `06287ab1576a0193…` -- matches the v121 provenance row's recorded prefix
- Also published upstream at `firmware-packets/6.0.0.54.121--astro-v121-companion-reporting-complete-kit-20261128/FwPkt.zip`,
  same size, so a second independent copy exists outside gitignored `out/`

One gap worth fixing in the process: v121's `install-receipt.txt` records kit fields only
(`build_id`, `kit_status`, `verified_at`) and has **no `zip_sha256`**, which is what step 0 asks you
to compare against. The digest could only be confirmed against the provenance row instead. Either
the kit receipt should carry `zip_sha256`, or step 0 should name the registry row as an acceptable
identity source.

## Open observation: one unexplained reboot ~19 min after install

At 20:12 the head reported `up 1 min`, having been verified installed at 19:52. The boot hook log
confirms a fresh boot (`Mon Nov 30 20:10:43 UTC 2026 polaris-astro boot hook`), so this was a real
second reboot, not a stale reading.

What was ruled out:
- Nothing on the workstation was still able to reboot it — no `release-fwpkt.sh`,
  `install-astro-kit.sh` or `reboot` process was running at that point. The kit script's own reboot
  happened at ~19:52 and had already been accounted for.
- The kit's watchers do not call `reboot`: `camera-death-watch.sh` and `wifi-watch.sh` each have zero
  top-level `reboot` invocations.
- No panic, watchdog or restart marker was found in `/app/sd/wifi-watch.log`.

It is **not** a boot loop: uptime advanced monotonically across four samples (184 s, 229 s, 275 s,
320 s) and again to 455 s, with `FwVer:6.0.0.54.122` and HTTP 200 on 8090 throughout. Cause is not
established; the most likely candidates are the head's own boot-time upgrade watcher re-running after
the staged tree, or an operator-side action. Recorded as unresolved rather than explained, because a
post-flash reboot with no identified cause is exactly the kind of thing that gets quietly rationalised
and then turns out to be real.

## Not claimed

No camera was attached at any point, so this records **DEVICE_INSTALLED only**. `HARDWARE_QUALIFIED`
is not claimed: no capture, no plate solve, no config-name write, and no refusal log line has been
observed on a body. The ARM Stage-2 emulation gate was skipped during the build (no harness src),
so these bytes had never executed anywhere before this boot.
