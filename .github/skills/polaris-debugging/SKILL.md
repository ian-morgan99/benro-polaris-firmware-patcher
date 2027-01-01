---
name: polaris-debugging
description: "Debugging guide for junior agents working on the Benro Polaris gimbal camera stack. USE FOR: SSH access, device identity and routing checks, pgphoto/gphoto2 camera-path tests, log collection, Bluetooth wake and Wi-Fi connection, and defect ownership. DO NOT USE FOR: building or flashing FwPkt.zip, or editing libgphoto2 source."
---

# Polaris debugging guide (junior agents)

This is the operational playbook for debugging the Benro Polaris gimbal and its
camera stack. It distils what actually worked across the agent sessions (see
`docs/evidence/`, `OpenPolaris/docs/evidence/`, and the 2026-09-07 patcher#36–39
investigations). Read it top to bottom once; then use the quick reference at the
end.

## 0. Reporting to the operator (read this first)

The recurring argument on this project has not been about the code. It has been
about not being able to tell what an agent did, or what it changed. These are the
rules that came out of that.

**Lead with the delta, not the activity.** "Spent a day on this and I have no
idea what improvements you have made" is a reporting failure even when the work
was sound. Every status update answers, in this order:

1. What is now true that was not before (behaviour, artifact, evidence).
2. What is *not* proven yet, and what would prove it.
3. What you changed on the rig or in the tree that the operator can now see.

Verbs like "investigated", "analysed", "traced" are not deliverables. If a step
produced no artifact, no commit, and no decision, say so explicitly rather than
listing it as progress.

**Do not let a diagnostic become a candidate.** Hand-built binaries, runtime
`LD_PRELOAD` swaps and ad-hoc harnesses are diagnostics. A candidate is what
`scripts/build-release-candidate.sh` emits. Mixing the two makes a day of
diagnostics look like a day of releases, and it is the operator who discovers the
difference on the bench.

**Name the risk honestly before the operator asks.** If the new artifact differs
from the last known-good one in one file behind a default-off flag, say that in
one sentence. If it differs in the core libraries, say that too. The question
"what could this break?" should never be the first time the comparison gets made.

**Do not silently re-plan a manual test.** If a rig, cable, card, or camera has
to change for a test to run, that is the operator's decision, not an
implementation detail. State the requirement and the evidence for it and wait,
rather than substituting a different test and reporting its result as if it were
the one that was asked for. Concretely: the canaries assert
`--expected-files 1 --expected-sp-prefix /app/sd/normal/SP_`, i.e. they qualify
the **RAW-only** card. A card left in RAW+JPEG writes two files per frame and
fails the assertion with no defect behind it — and a manual bench test on that
card fails the same way while looking like a capture regression. Check the body's
capture mode before concluding anything from a missing file.

**A camera power cycle resets the body's menu settings to factory defaults**
(operator-confirmed on the K-3 III, 2026-10-07). Never assume a previously
requested state (NR, Pixel Shift, file format) survives a power cycle — re-read
what you can (`286 photoFormat`) and re-ask the operator for the rest before
trusting any scenario that depends on them. Related: the first capture issued
within ~2 minutes of a session re-establishment (power cycle, USB re-plug,
compatibility-mode toggle) can be accepted and silently lost — see issue #181;
wait for `286 state:1` **plus** a settle window before issuing captures.

**One failure, one owner.** Before filing or updating an issue, run the control
without your change in the path (§7a of
`docs/LIBGPHOTO2-UPGRADE-PROCESS.md`). Attributing a pre-existing rig fault to
the newest commit is what turns a 10-minute triage into a day of rework.

## 1. Getting the SSH connection

Constants (memorise these):

| | |
|---|---|
| Gimbal SSH | `root@192.168.0.1` (OpenSSH 7.8p1, `PermitRootLogin yes`) |
| Gimbal AP SSID | `polaris_d13e86` (2.4 GHz, open in known firmwares) |
| Gimbal Wi-Fi MAC | `48:E7:DA:D4:B5:73` (BT MAC is `...B5:72`, combo chip) |
| Gimbal control port | TCP `9090` (ASCII wire protocol `1&<code>&<subtype>&<payload>#`) |
| Gimbal lighttpd | TCP `80` |

How SSH access exists on the device:

- Stock firmware already runs sshd (`/etc/init.d/rcS` ends with
  `/usr/local/bin/sshd`). What it does **not** have is any key in
  `/root/.ssh`, so stock access is by root password.
- The patcher ships `container/gen_ssh_hook.py`, which generates an
  `/app/network_telnetd.sh` boot hook (a file the stock `bootapp` already
  sources) that installs your public key into `/root/.ssh/authorized_keys` at
  boot. That hook is part of a FwPkt build — it is **not** something you add by
  hand over SSH (see §6, no direct code changes).
- Accepted key types: `ssh-ed25519`, `ssh-rsa`, `rsa-sha2-*`, ecdsa, sk-*
  (no `ssh-dss` — sshd 7.8 rejects it).

Connection procedure:

```bash
# 0. Make sure the gimbal is awake and its AP is up (see §5 for BT wake).
# 1. Join the gimbal's own AP — NOT your home network:
nmcli -t -f BSSID,SSID device wifi list | grep -i '48:E7:DA'   # confirm AP visible
nmcli device wifi connect polaris_d13e86 --ask                # open SSID; --ask only confirms
# 2. Verify you are on the gimbal, not the router (see §2), then:
ssh root@192.168.0.1 'cat /app/FwVer'                          # must print FwVer:...
```

If association fails with a stored profile, the Polaris rotates its PSK on
reflash/factory-reset: `nmcli connection delete "polaris_d13e86"` and re-add.

## 2. Making sure you are looking at the Polaris, not the router

**This is the trap that has burned sessions.** The home cable router
(Hitron CGNV4-FX4) also answers on `192.168.0.1` on the wired side. When the
gimbal's AP drops, `ping 192.168.0.1` and even `nc 192.168.0.1 9090` can reach
the **router**, not the gimbal. Pingability is NOT proof of identity.

Do all three checks before trusting any result:

```bash
# (a) You must be associated with a real polaris_* AP, BSSID prefix 48:E7:DA:
nmcli -t -f BSSID,SSID device wifi list | grep -i '48:E7:DA'

# (b) The route to the gimbal must go out your wireless interface:
ip route get 192.168.0.1        # expect "dev wlp8s0" (or your wifi dev), NOT eth/br0

# (c) The host must be the gimbal itself — the router has no /app:
ssh root@192.168.0.1 'cat /app/FwVer; ls /app/bin/polestar_app /app/bin/pgphoto'
# expect: FwVer:4.0.0.32;date:... and both files present
```

`scripts/resilient-monitor.sh` implements this correctly (requires a real
`polaris_*` association, not just pingability). Copy that logic into any custom
monitoring you write. If (a)–(c) fail, you are talking to the router: every
log line, port probe, and "device state" you read is garbage — re-associate and
start over.

## 3. Testing the device with pgphoto / gphoto2 on-device

Background you need: `/app/bin/pgphoto` is Benro's camera-control daemon. In a
patched build it is a small `sh` wrapper that sets `CAMLIBS`/`IOLIBS`/
`LD_LIBRARY_PATH`, `LD_PRELOAD`s the Stage-2 loader, and execs
`/app/lib/stage2/pgphoto.stage2ondisk`. The running daemon **owns TCP 8080**
(preview) and holds the USB camera. If it is running while you test directly,
the two compete for the camera and results are meaningless.

The reliable on-device test path (proven in the patcher#36 investigation —
"direct CLI works, packaged runtime doesn't" was exactly how the root cause was
found) is the **direct gphoto2 CLI with the Stage-2 library paths**:

```bash
ssh root@192.168.0.1 '
  # 1. Stop the daemon so it does not compete for the camera:
  PID=$(cat /var/run/openpolaris-pgphoto.pid 2>/dev/null)
  [ -n "$PID" ] && kill -TERM "$PID" 2>/dev/null
  i=0; while [ -n "$PID" ] && [ -d "/proc/$PID" ] && [ "$i" -lt 10 ]; do
    sleep 1; i=$((i+1))
  done

  # 2. Run the direct CLI against the same libgphoto2 stack the device ships:
  D=/app/lib/stage2
  LD_LIBRARY_PATH=$D:/app/lib \
  CAMLIBS=$D/libgphoto2/2.5.34 \
  IOLIBS=$D/libgphoto2_port/0.12.2 \
  /app/bin/gphoto2 --auto-detect 2>&1 | head

  # 3. Prove the camera actually works:
  LD_LIBRARY_PATH=$D:/app/lib \
  CAMLIBS=$D/libgphoto2/2.5.34 \
  IOLIBS=$D/libgphoto2_port/0.12.2 \
  /app/bin/gphoto2 --capture-preview --filename=/tmp/preview.jpg 2>&1 | tail -3

  # 4. Restart the daemon and confirm it comes back healthy:
  /app/restart_gphoto; sleep 5
  tail -20 /app/Clog.txt
'
```

`/app/stop_gphoto` does not exist on the tested 4.0.0.32 image family. Use the
PID-file + exact-process TERM sequence above; avoid broad `pkill` in a
qualification run. The watchdog may relaunch pgphoto after roughly 30 seconds,
so keep the direct test bounded and always restore service with the packaged
`/app/restart_gphoto` helper.

Interpreting results (the source/runtime ownership rule from `AGENTS.md`):

- **Direct CLI FAILS** with camera attached → candidate libgphoto2 defect
  (file in the libgphoto2 fork repo).
- **Direct CLI PASSES, packaged pgphoto/Stage-2 path FAILS** → patcher /
  pgphoto / Stage-2 / loader / path / session issue (patcher repo).
- **Both pass but OpenPolaris still fails** → OpenPolaris client/protocol issue.

Compare the first divergent lower-level PTP operation, not just final GP error
numbers. Do not "fix" a Polaris-only symptom by editing libgphoto2 without a
direct reproducer.

Useful daemon-side checks:

```bash
ssh root@192.168.0.1 '
  lsusb | grep 25fb                      # camera USB ID (Pentax = 25fb:xxxx)
  ps | grep -E "pgphoto|polestar"        # is the daemon alive? which binary?
  cat /proc/$(pgrep -f pgphoto.stage2ondisk)/maps | grep libgphoto2   # WHICH core is loaded (see §7)
  tr "\0" "\n" < /proc/$(pgrep -f pgphoto.stage2ondisk)/environ | grep -E "CAMLIBS|IOLIBS"
'
```

Known-good signatures: `sp_Gphoto_Init ret 0` in Clog (not `-2`), camera info
code `286` reporting `state:1`, and no `No iolibs found in
'../lib/libgphoto2_port/0.12.0'` line.

Common `sp_Gphoto_Init ret` failure codes seen on-device:

| ret | Meaning | First thing to check |
|---|---|---|
| `-105` | "Could not detect any camera" / `list count = 0` — camera present on USB but not enumerated by the camlib (K-1 II under o-v5b, patcher #50) | Is the camera actually on the bus (`lsusb \| grep 25fb`)? Which mode is it in? Does a direct CLI at this SHA detect it? |
| `-53` | "Could not claim the USB device" — another process (usually pgphoto) holds the interface | Stop the daemon first (§3); check `fuser /dev/bus/usb/*` |
| `-2` | iolibs lookup failed (`No iolibs found in '../lib/libgphoto2_port/0.12.0'`) — #38 dual-path defect class | §7 checks: do the two core MD5s match? Which core is loaded? |
| `-5` | init error (seen once on K-1 II; also reported as `state:-5` after a physical disconnect) | Re-check USB attach + retry; if persistent, compare against direct CLI |

### §3a. Gotchas that cost real time (learned 2026-09-09, K-3 III sweep)

**The CLI can fail at *load* with a port-lib relocation error — this is #51,
not your bug.** If the direct CLI dies before doing anything:

```
/app/bin/gphoto2: relocation error: /app/lib/libgphoto2.so.6: symbol
gp_port_init_localedir, version LIBGPHOTO2_5_0 not defined in file
libgphoto2_port.so.12 with link time reference
```

Cause: the #38 fix replaced the stock **core** but (as of o-v5b) not the stock
**port**, so the CLI's `RPATH=/app/lib` pairs a fresh 2.5.34 core with the old
2.5.27 port. Workaround — force the matched stage2 port:

```bash
LD_PRELOAD=/app/lib/stage2/libgphoto2_port.so.12 \
CAMLIBS=/app/lib/stage2/libgphoto2/2.5.34 \
IOLIBS=/app/lib/stage2/libgphoto2_port/0.12.2 \
/app/bin/gphoto2 --auto-detect
```

Scope `LD_PRELOAD` to the `gphoto2` invocation only (e.g. `env LD_PRELOAD=…
gphoto2 … >> log 2>&1`) — if it leaks into `tee`/`grep` in a pipeline they fail
with `libltdl.so.7: cannot open shared object file`. Track the permanent fix in
patcher issue **#51**. The fix is present from `o-v6-lockfix`: both stock and
Stage-2 core/port pairs must have matching hashes.

**The watchdog restarts pgphoto every ~30 s.** After you stop it for a direct-CLI
test, you have a short window before `polestar_app` relaunches it and reclaims
the USB camera (symptom: your CLI suddenly gets "Could not claim the USB
device" / `-53`). Do the whole test in one SSH session right after the stop,
or expect to repeat. The ~30 s cadence is also what users see as the camera
"trying to connect but failing" when init keeps erroring.

**`scp` from this device often fails with `Connection closed`** (no SFTP
subsystem). Prefer a single tar-stream:
`ssh … 'cd dir && tar czf - files' | tar xzf -`. For many files,
stream them with `===FILE:name===` markers in one connection and split locally —
faster than N separate SSH sessions. This has never worked here; do not retry it.
Pushing a file is `cat file | ssh … 'cat > path.new && sync && md5sum path.new'`,
which is what `scripts/stage2-hotswap.sh` already implements — use that script.

**A hot-swapped loader does NOT change the reported FwVer, so "v117" can mean any
bytes you like (cost a misattributed session, 2026-11-26).** `libpolaris_stage2.so`
is `LD_PRELOAD`ed by `/app/bin/pgphoto`; replacing it changes behaviour while the
device keeps reporting the flashed package's version. Release records carry no
component hashes, so nothing in the repo stated what `.117` should run. Before
attributing any result to a build:

```bash
python3 scripts/device-identity.py --expect-release 6.0.0.54.117   # exit 0 or stop
```

Exit 1 = unregistered bytes, 2 = wrong build for that release, 3 = an env var was
added to `/app/bin/pgphoto` outside any release, 4 = unreachable (never treat as
healthy). `stage2-hotswap.sh push` refuses unregistered artifacts and appends every
install to `docs/component-deploys.jsonl`, so "what was running when this evidence
was collected" is answerable after the fact. Diagnostic builds must be removed the
same session — a leftover `export STAGE2_*` in the launcher changes behaviour of an
otherwise-registered binary.

**Check the actual transaction before diagnosing a failed setting.** On the
K-1 II, read ISO options with 265, write an offered index with 258
(`iso:<index>;`), then request 265 again. Shutter uses 268 and 261
(`s:<index>;`). A WebUI queue receipt proves only submission. Match the
SET reply and the subsequent GET in the same numbered Mlog/Clog pair.
`getCameraConfig from local` after a refused camera claim is cached data.
Record it separately from fresh body conditions and from restoration. See
[`scripts/k1ii-native-round.py`](../../../scripts/k1ii-native-round.py)
for the command pairs, not for the installed version.

**Check the probe before diagnosing a wedge (#410).** The v131 head runs
BusyBox 1.26.2. On that head `timeout 4 true` exits 127 and `timeout -t 4 true`
works. A silent 286 query and an explicit `state:-2` are different outcomes.
Join both logs by time and PID when the watchdog reports a stale lock
during camera init. The local regression scripts are
`container/test_restart_gphoto_readiness.sh` and
`container/test_restart_gphoto_restart_lock.sh`. See the
[v131 evidence](../../../docs/evidence/k1ii-v131-restart-review-20261215/SUMMARY.md).

**Never infer camera mode from the shape of the command-268 shutter list (#206).**
With the dial physically on `B` the body can report a full 56-entry *timed* list, so
the collapsed-list heuristic says "not B", a timed index gets written, and the write
is refused (`ret:-1`, or `-6` on the bulb path). I did exactly this on 2026-11-26 and
wrote off a real failure as "dial not on B" — the operator then confirmed it was on B.
The direct reading is unavailable on a live rig: `camera_exposure_mode` opens a second
gphoto2 session and loses to pgphoto holding interface 0 (`-53 usb-busy`). So mode must
come from the operator or be stated as unknown — never derived from list shape, in
either direction.

**Do not grep `/app/Clog.txt` alone for an event you just caused.** It rotates; line 1
may *be* your event with nothing before it. The camlib markers for a bulb attempt were
only recoverable from the archived `Clog_000027.log`. Use `scripts/pull-mlog-clog.sh`,
which collects up to 25 recent logs per stream. If a previous session gives an SD
read error, use `ls -1t /app/sd/system/log/` to identify the incident and run
`scripts/pull-mlog-clog.sh --session 000064` with its six-digit suffix. This requests
only that Mlog/Clog pair and its sidecars. Keep the failed read in the record.
Avoid recursive grep under `/app` — `/app/sd` hangs it.

For 286 state -2 with USB still present, check the matching launch in Clog for
`No iolibs found`. On v131 a restart inherited `/root`. The daemon could not
resolve `../lib/libgphoto2_port/0.12.0` there even with correct Stage-2 paths.
Check the process working directory and mappings in
`scripts/diagnostic/camera-layer-report.sh` before attributing the error to PTP.

**A hand-compiled `libpolaris_stage2.so` segfaults on-device and that is not a
code bug (cost a full day, 2026-10-06).** A loader built by invoking
`arm-linux-gnueabi-gcc` directly dies immediately after its own banner:

```
[stage2] mmap slot page @0x30000000 ok (fresh RW anon page, 4096 B)
Segmentation fault
```

Two independent causes, both silent:

1. **The slot table.** `container/testdata/stage2_ondisk_table.h` is a
   *compile-only fixture* — it defines 2 of the 64 slots. Production builds
   generate the real table from the device's actual `pgphoto`/core/port via
   `stage2_patch.py`. Compiling with `-I container/testdata` produces a loader
   whose other 62 slots are zero, so the first boundary call jumps to NULL.
2. **The image.** `patch-polaris.sh` rebuilds `polaris-patcher:latest` from the
   working tree (`COPY container/ /opt/patcher/`). Older tags such as
   `polaris-patcher-fixed:latest` are stale — that one carried a loader 142
   lines behind `main` and produced binaries that fault on the device.

There is no supported shortcut. `scripts/build-release-candidate.sh` is the only
entry point (AGENTS.md says so); it rebuilds the image from the tree and
generates the real table. A hand-built `.so` is a diagnostic, never evidence.

**Before calling something a new candidate, diff it against the last known-good
(cost a full day, 2026-10-06).** Compare the packaged artifacts, not the build
names:

```bash
for f in stage2-ondisk/ondisk/libpolaris_stage2.so \
         stage2-ondisk/ondisk/pgphoto.stage2ondisk \
         stage2-ondisk/libgphoto2.so.6 \
         stage2-ondisk/libgphoto2_port.so.12; do
  x=$(md5sum "$A/$f"|cut -c1-12); y=$(md5sum "$B/$f"|cut -c1-12)
  [ "$x" = "$y" ] && echo "SAME $f" || echo "DIFF $f"
done
```

`o-v16a` vs `o-v15v` differed in exactly one file, and the flag gating it
defaulted off — i.e. the "new candidate" was the working build plus a dark
shim. Say that plainly rather than presenting it as a new risk surface.

**Run the control before blaming your own change (cost a full day,
2026-10-06).** When a capture fails after you install something, run the same
command with your code absent:

```bash
# shim absent — this is the control
/app/bin/gphoto2 --port usb:001,007 --capture-image
# shim present, feature flag off
LD_PRELOAD=/app/lib/stage2/libpolaris_stage2.so STAGE2_MY_FLAG=0 \
  /app/bin/gphoto2 --port usb:001,007 --capture-image
```

On 2026-10-06 the *no-shim* control failed identically, which is what proved the
new code was not implicated. Without it the failure gets attributed to whatever
was added last.

**The body holds one PTP session and a pgphoto restart does not release it
(2026-10-06).** Symptom chain: camera still enumerated (`25fb:0189`), no
disconnect in `dmesg`, but `code[286]` reports `manufacturer:none;model:none;
state:-2` and capture returns `-1002`. A fresh CLI process prints:

```
Pentax session already open from a previous connection; observing camera state.
```

The camera-side session is stale, so the new client lands in an observe-only
path. `restart_gphoto` does not clear it, and neither does
`echo 0/1 > /sys/bus/usb/devices/<dev>/authorized` — soft de-authorisation
re-enumerates with the **same `devnum`**, so the supervisor's identity
fingerprint (bus+devnum) sees no change and takes no action. A reboot does reset
the bus and is the remote equivalent of the power cycle a physical operative
would do. Note `/app` is persistent UBIFS, so a reboot keeps the installed
build.

**Network identity after the host moves networks (2026-10-06).** The canary
scripts default to `--bind 192.168.0.4`. Off the gimbal's own AP that fails with
`OSError: [Errno 99] Cannot assign requested address` — that is the *bind*
address, not the device. Check `ip -4 addr` and pass the host's current address.
And per §2: `ping 192.168.0.1` answering while `ssh` gives *Connection refused*
means you are talking to the cable router, not the gimbal.

**Camera state codes you will see in Mlog/Clog:** `code[286]` = camera info
(`manufacturer:…;model:…;state:N;storage:N;photoFormat:N`; `state:1` healthy,
`-5`/`0` gone), `code[284]` = mode/state heartbeat, `code[279]` = SD event,
`val[-100]` on 266/284/286 = keepalive/no-data. A clean camera death shows a
kernel uevent (`NetlinkUeventTask … remove@…usb1/1-1.x`) + `usb_disconnect`
followed by 286 flipping to `manufacturer:none;model:none`. That ordering proves the USB removal preceded the application state change. Cable, power, firmware and motion-related causes require separate evidence.

## §3b. Direct-on-PC baseline test (the decisive ownership experiment)

Before changing the driver for a Polaris symptom, follow the driver repository’s AGENTS.md and its camera-window operative cards. Use an isolated exact-SHA build, verify its loaded libraries and start with the read-only initialization card. The example below shows the in-tree preview harness once that gate passes:

```bash
cd "${LIBGPHOTO2_ROOT:?set the path to the libgphoto2 source checkout}"
git log --oneline -1          # MUST equal the device's git_commit (provenance file)
ninja -C _build examples/pentax-safe-preview   # builds in seconds if libs are current

export LD_LIBRARY_PATH="$PWD/_build/libgphoto2:$PWD/_build/libgphoto2_port/libgphoto2_port" \
       CAMLIBS="$PWD/_build/camlibs/ptp2" \
       IOLIBS="$PWD/_build/libgphoto2_port/libusb1:$PWD/_build/libgphoto2_port/usbscsi"
lsusb | grep 25fb            # get the bus,device (e.g. usb:001,039)

./_build/examples/pentax-safe-preview "Pentax K-1 Mark II (PTP mode)" usb:BUS,DEV 5
# or: "Pentax K-3 Mark III (MTP mode)" for the K-3 III
```

Use the public ability names printed by `gphoto2 --list-cameras`: they contain
`Pentax K-...`, not the internal table spelling `Pentax:K-...`. With multiple
bodies attached, a failed exact-model lookup is fatal; never fall back to
autodetection. Confirm the harness prints the expected model, VID:PID and port.

For a final control qualification, build and run the constrained harnesses one
at a time:

```bash
ninja -C _build examples/pentax-safe-preview \
  examples/pentax-safe-focus examples/pentax-safe-shutter-roundtrip
./_build/examples/pentax-safe-focus "$MODEL" "$PORT" near-lv
./_build/examples/pentax-safe-focus "$MODEL" "$PORT" far-lv
./_build/examples/pentax-safe-shutter-roundtrip "$MODEL" "$PORT"
```

Focus is PASS only when PC-LV yields a valid JPEG before the one bounded drive,
the model-specific opcode is accepted, another valid JPEG arrives afterwards,
and cleanup succeeds. Record physical lens direction separately; protocol
acceptance cannot prove visible motion. Shutter is PASS only when the harness
derives the live baseline, selects a non-Bulb exposure no longer than 1/30 s,
verifies it through `pentaxconditions`, and restores the exact baseline. Do not
use a harness that assumes a particular starting shutter value.

Interpretation (this is what decides repo ownership):

| Result | Ownership |
|---|---|
| Harness fails before a proven PTP transaction | Check USB ownership, mode, permissions and exact loaded modules first |
| Exact direct driver reproduces the same lower-layer failure independently | Candidate **libgphoto2** defect. Capture the first failing PTP transition |
| Harness PASSES but Polaris fails | **Polaris-local** (pgphoto/Stage-2/session/loader) → this repo |
| Both pass, app still misbehaves | **OpenPolaris** client/protocol issue |

Known-good baseline (2026-09-10, K-1 II @ 990281d72): init OK, then ~9
NoUpdateImage warmup attempts, then `get-frame returned 0x2001 (8023 bytes)` and
`frame=1..5 valid_jpeg=yes`. Remember: **in this fork `PTP_RC_OK == 0x2001`** —
a "0x2001" in a log line is *success*, not an error.

Preview-specific gotcha (see #36/#55): the camera needs several seconds after
start-PC-LV before its first frame. At deployed libgphoto2 `990281d72`, a
terminal/cancelled preview failure (including exhausted `0xa008` retries) calls
`pentax_restore_live_view(params, 0)` unconditionally. The
**`pentaxpclvkeep`** widget preserves PC-LV across successful preview calls only;
it does not preserve PC-LV on this failure path. Therefore setting the widget in
pgphoto cannot by itself fix the observed `0xa008` churn. Preserving PC-LV while
NoUpdateImage is transient requires an explicit, bounded libgphoto2 error-path
change plus direct and Polaris hardware qualification. Independently, the
Polaris outer request loop must back off/cancel after repeated failed requests
so it cannot starve the Wi-Fi radio.

## 4. Reading and downloading log files

Where logs live on the device:

| Path | What it is |
|---|---|
| `/app/Clog.txt` | gphoto/camera-stack log (the one `restart_gphoto` appends to) |
| `/app/Mlog.txt` | main polestar_app log |
| `/app/yocto/run/customer/Mlog/Mlog_<n>.log` | rotating Mlog history (NOT in `/var/log`) |
| **`/app/sd/system/log/Clog_*.log`, `Mlog_*`, `error_*`, `access_*`** | the SD card mounted at `/app/sd` — the persistent record. This is where the numbered Clog/Mlog files actually live on a running device (verified 2026-09-09). If you pull the SD to the PC it appears as `/system/log/`. |

Notes: Mlog/Clog can contain binary bytes — use `grep -a` when grepping them.
The numbered logs rotate per boot/session; identify today's by mtime (`ls -lt
/app/sd/system/log | head`).

Reading:

```bash
ssh root@192.168.0.1 'tail -50 /app/Clog.txt'
ssh root@192.168.0.1 'tail -50 /app/Mlog.txt'
# grep the rotating history for a symptom:
ssh root@192.168.0.1 "grep -l 'No iolibs' /app/yocto/run/customer/Mlog/Mlog_* | tail -3"
```

Downloading (always archive into `docs/evidence/<topic>-<date>/` in the repo
you are working in, with an INDEX or timestamped filenames). **Prefer the SD log
dir** — it is the persistent record and survives reboots:

```bash
mkdir -p docs/evidence/polaris-logs-$(date +%F)
# scp often fails on this device (no SFTP); use cat or a tar stream instead:
ssh root@192.168.0.1 'cat /app/Clog.txt' > docs/evidence/polaris-logs-$(date +%F)/Clog.txt
ssh root@192.168.0.1 'cd /app/sd/system/log && tar czf - Clog_*.log Mlog_*.log error_*.log' \
  | tar xzf - -C docs/evidence/polaris-logs-$(date +%F)/
```

If the device is wedged (no SSH, no AP), pull the SD card and read
`/system/log/` from the PC — that is how the 2026-09-07 brick was diagnosed.
Capture it **before** re-staging anything: it is the only record of what the
wedged boot was doing.

## 5. Starting the device with Bluetooth, connecting wirelessly (incl. sandbox)

### Recovery when BlueZ reports “Device not available” (1 January 2027)

On the lab PC a separate 15 s scan saw the head, but a later connect lost
the device again. **Keep scanning and connect in the same bluetoothctl
process. Leave time for connection before quitting.** Run on the workstation
with Bluetooth on. These addresses and the saved profile belong to the lab rig.

```bash
{
  echo 'scan on'
  sleep 12
  echo 'connect 48:E7:DA:D4:B5:72'
  sleep 14
  echo 'quit'
} | timeout 32 bluetoothctl
nmcli -t -f ACTIVE,BSSID,SSID device wifi list --rescan yes | grep -i polaris
```

We saw `Connected: yes`, then `ServicesResolved: yes`, then
`br-connection-profile-unavailable` and a disconnect. **Check Wi-Fi even
after that error.** The previously absent AP appeared. This observation
does not establish which Bluetooth transport or event woke the radio.
No pairing or characteristic write was issued.

**Limit observed on this run.** NetworkManager joined at 01:44 UTC and the
keepalive reported `phase=control-up` at 01:45:25. By 01:46 the route had
fallen back to Ethernet. A second join timed out and the AP disappeared.
The identity guard stopped SSH. This proves temporary recovery only.
The earlier v145 to v146 upload timed out in phase 2 before MD5 checks or
reboot. Last verified firmware was v145.

Only continue if the AP is `polaris_d13e86` at `48:E7:DA:D4:B5:73`
(Wi-Fi ends in 73, Bluetooth in 72). Join promptly.

```bash
nmcli --wait 18 connection up 'polaris_d13e86 1' ifname wlp8s0
nmcli -t -f ACTIVE,BSSID,SSID device wifi list --rescan no | grep '^yes:'
ip route get 192.168.0.1
```

Require that exact active BSSID and a route via `wlp8s0`. Ethernet may
reach the home router. Arm the [standard keepalive](../../../docs/FIRMWARE-INSTALL-PROCESS.md)
before SSH and read `cat /app/FwVer` to confirm identity. If the head
remains invisible, arrange physical wake. Bluetooth cannot power on a
switched-off head.

After an interrupted transfer, assume a partial SD tree. Never trigger a
reboot to finish it. Repeat preflight and use the supported installer from
the beginning after verifying the current release and restore ZIP.

### Hold Wi-Fi after a successful wake

Act promptly. On this unaligned v145 head the radio shut down about a
minute **from Wi-Fi power on**, including the time spent scanning and joining.
Keep the workstation keepalive running. A successful 9090 ping proves
reachability only. To diagnose the head's own keepalive, use the verified
Wi-Fi route above, check `/app/FwVer` and then read the Web UI setting.

```bash
curl --noproxy '*' --max-time 6 -fsS http://192.168.0.1:8090/api/keepwifi
```

With `enabled=true`, `running=true`, `aligned=false` and `forced=false`,
the helper can be waiting for alignment. Check `/tmp/wifi-keepalive.log`
for `mount not aligned -- holding off`. Do not align the mount just to keep
the network up.

**With operator approval for an unaligned session**, select **Force Awake**
on `/legacy` or use its exact POST below. This setting persists on the SD
card, costs battery and can trigger a compass prompt in Benro Connect.
Recheck the BSSID, route and identity immediately before the POST. This
example targets the lab rig on v145.

```bash
(
  set -e
  nmcli -t -f ACTIVE,BSSID,SSID device wifi list --rescan no |
    tr -d '\\' | grep -Fix 'yes:48:E7:DA:D4:B5:73:polaris_d13e86'
  ip route get 192.168.0.1 | grep 'dev wlp8s0'
  kill -0 "$(cat /tmp/polaris-bt-keepalive.pid)"
  test "$(ssh -o BatchMode=yes -o ConnectTimeout=6 root@192.168.0.1 'cat /app/FwVer' | tr -d '\r')" = 'FwVer:6.0.0.54.145;date:2026.12.30;'
  api=http://192.168.0.1:8090/api/keepwifi
  curl --noproxy '*' --max-time 7 -fsS -X POST "$api?on=force"
  curl --noproxy '*' --max-time 6 -fsS "$api"
)
```

Verify `enabled`, `running` and `forced` are true. Allow up to 20 seconds
for the waiting helper. Look for opcode 808 with `type:0`, a
`SP_ClientCtxAdd` with a positive `WifiCount` and the matching `ret:0` in
Mlog. Recheck the Wi-Fi route, SSH and Web UI after at least 90 seconds.
If the API reports success but the AP disappears, check
`/app/sd/wifi-watch.log` for `wifi auto off`.

To return to alignment-gated operation choose **Keep Awake**. To end
the active hold immediately choose **Allow Sleep**, which can drop Wi-Fi.
Do this only when no transfer or verification is in progress. Never edit
the SD flags over SSH.

**1 January 2027 repeat test, v145.** The head's Wi-Fi log showed power-on
at 01:47:55, 01:49:46 and 01:52:41, followed by automatic shutdown at
01:48:58, 01:50:48 and 01:53:42 respectively. With operator approval we
selected Force Awake at 01:54:46. Mlog showed client 97 registered at
01:54:47 with `WifiCount[1]` and opcode 808 acknowledged. Client 99 took
the count to two at 01:54:55. At 01:56:19, 93 seconds after the POST,
the same AP, SSH, 9090 and the API still answered. We checked both SD
flags without rebooting.

Two local sockets were expected here. Matching `/proc/net/tcp` inodes
for destination `0100007F:2382` against `/proc/<pid>/fd` identified
`polaris-httpd` and the single Wi-Fi helper's `nc` child. The
[HTTP link](../../../container/astro/polaris-httpd.c#L4506-L4524)
and the helper both honour the force flag. The helper logged
`mount is aligned -- connecting` when the flag ended its wait.
**That log line does not prove alignment.** Track remained 3 and the API
reported `aligned=false`. See the [API handler](../../../container/astro/polaris-httpd.c#L6348-L6417),
[boot hook](../../../container/astro/ondisk/polaris-astro-boot.sh#L300-L308)
and [registration and alignment check](../../../container/astro/ondisk/wifi-keepalive.sh#L83-L112).

### Normal wake pulse

The SoC, Wi-Fi AP, and BLE radio sleep together. A **bare GATT connect is the
wake pulse**. The normal connection handoff starts Wi-Fi association after the
GATT connection succeeds, then immediately closes/disconnects GATT. It does not
pair, discover the vendor service, write a characteristic, or retain BLE.
BT cannot wake a hard-off SoC: confirm at least one LED first (blue = idle-wake;
no LEDs = charge or power-button it).

Canonical wake pulse, single piped `bluetoothctl` session:

```bash
POLARIS_BT="48:E7:DA:D4:B5:72"
timeout 30 bluetoothctl <<EOF
power on
connect ${POLARIS_BT}
disconnect ${POLARIS_BT}
quit
EOF
```

The `connect` itself is the wake. Start the saved Wi-Fi-profile association
immediately after the pulse; do not wait for BLE service discovery. Then:

1. The `polaris_d13e86` AP appears on 2.4 GHz (poll
   `nmcli -t -f BSSID,SSID device wifi list | grep -i 48:E7:DA`).
2. SSH `22`, lighttpd `80`, and `polestar_app` `9090` come up within seconds.

If direct connect fails because BlueZ has no cached device, run
`bluetoothctl --timeout 15 scan on` once and retry. Pair/trust may be used only
as a cache-recovery fallback; it is not part of the normal wake. If the AP is
not visible within ~60 s, re-run the direct connect/disconnect pulse; after a
reflash use `WAIT_AP_SECS=300`.

One-shot wake + AP wait + join + SSH poll + first-look probe:

```bash
sudo "${OPENPOLARIS_ROOT:?set the path to OpenPolaris}/docs/evidence/gimbal-ssh-2026-08-31/wake-and-probe.sh"
# tunables: WAIT_AP_SECS=300, POST_UPDATE=1 (chains post-fw-update-probe.sh)
```

**Keepalive ownership.** Record the established phone or PC wake owner before a test. Reuse it and leave operator apps connected when needed. Ask connected clients to leave camera controls untouched during a single-writer test. For a read-only job with no owner, a route-verified 9090 pulse can keep the mount awake. This pulse opens another session. Keep it outside measured capture windows and stop only your own loop.

```bash
while :; do printf '1&266&0&#' | timeout 4 nc -q1 192.168.0.1 9090 >/dev/null 2>&1; sleep 30; done &
```

Fallback (debugging the daemon itself, can't open 9090): hold the BT link open
(`timeout 25 bluetoothctl connect $POLARIS_BT` in a loop). Note "in range"
means *any* paired host — if your phone is docked nearby, the gimbal won't
sleep even when the PC's BT link drops.

**Sandbox use:** run the agent/PC side in a VM or container that has access to
a Bluetooth adapter and a 2.4 GHz Wi-Fi radio (or USB-BT dongle passed
through). The whole flow above is host-side; nothing about it requires the
physical bench except the camera USB cable. Inside the sandbox:

1. `bluetoothctl` wake pulse (§5) → wait for AP.
2. `nmcli device wifi connect polaris_d13e86 --ask`.
3. Verify identity with §2 checks (a router on the same L2 will fool you).
4. `ssh root@192.168.0.1` and proceed with §3/§4.
5. Keep the established wake path. Identify any agent-owned poller in the transcript and pause it before a timed test or reboot receipt if it changes the session under test.

## 6. No direct code changes on the device — everything via GitHub issues + firmware

**Rule (from `AGENTS.md`):** do not replace camera-stack binaries directly under
`/app` over SSH as a supported fix. SSH is **read-only diagnostic by default**.
A temporary, explicitly authorised experiment invalidates all qualification
evidence until a canonical FwPkt is reinstalled.

The only sanctioned change path:

```text
GitHub issue (repro + evidence)
 -> source change in the owning repo (see §7 routing)
 -> clean patcher build (container/)
 -> architecture/ABI/provenance gates
 -> immutable FwPkt.zip + manifest (registry row in docs/FWPKT-PROVENANCE-CONTRACT.md)
 -> SD-card install via on-boot watcher (fwpkt-update-flow skill)
 -> cold reboot
 -> runtime-loader proof
 -> physical camera regression matrix
```

Why: the 2026-09-07 incident — an agent session edited `/app/bin/` and
`/app/lib/` over SSH, tried to revert, and left the device wedged
(`pgphoto` gone, `FATAL early call to gp_port_new @slot=...`, watchdog crash
loop starving the radios). Only the SD-card Mlog survived. The recovery was the
sanctioned flow; the bypass itself was the cause.

Practical consequences for you:

- Over SSH: read (`cat`, `ls`, `stat`, `tail`, `ps`, `/proc/...`), run the
  direct CLI tests of §3, pull logs. That's it.
- Want to change a binary, env file, or script on the device? File an issue in
  the owning repo, fix it there, rebuild the FwPkt, flash via SD card.
- If you *must* do a one-off on-device experiment (explicitly authorised),
  record exactly what you changed and when; the next canonical FwPkt install
  resets the evidence baseline.

### Proven remote SD staging flow (2026-09-09)

When the Polaris is reachable but its camera daemon is wedged, the complete
pre-extracted package can be staged remotely to the mounted SD card without
touching NAND directly. This successfully installed registry artifact
`o-v6-lockfix` and was substantially faster and smoother than moving the card.

Use it only when all of these preconditions pass:

1. Device identity is proven by Polaris BSSID, `wlp8s0` route, and `/app/FwVer`.
2. The exact ZIP already has a provenance-registry row and its local hashes have
   just been recomputed.
3. `find /app/sd -maxdepth 3 -type f` proves there is no old/partial `FwPkt`
   tree. Never merge two packages.
4. The gimbal has stable power. Use the install skill to coordinate the wake owner and pause any redundant agent-owned poller.

Stage the whole extracted tree and verify the bytes on the card:

```bash
BUILD=/absolute/path/to/registered-build
tar czf - -C "$BUILD" FwPkt |
  ssh root@192.168.0.1 'tar xzf - -C /app/sd && sync'

ssh root@192.168.0.1 '
  cd /app/sd/FwPkt &&
  md5sum camera/config camera/uImage camera/rootfs.ubifs camera/appfs.ubifs \
    gimbal/polaris403_*.bin gimbal/polaris413_*.bin &&
  cat firmwareInfo
'
```

Every printed MD5 must match `firmwareInfo` and the registry appfs MD5. Abort
before reboot on any mismatch. With no physical card reseat available, the
verified 2026-09-09 trigger was:

```bash
ssh root@192.168.0.1 'sync; /sbin/reboot'
```

This invokes the normal boot-time watcher against `/app/sd/FwPkt/`; it is not a
direct NAND write. The `812` TCP helper did not reboot this unit in that session,
so verify an actual SSH drop and uptime reset rather than trusting a sent frame.

During the install the wired router may answer at the same address. Accept the
device only after the real `48:E7:DA:D4:B5:73` AP returns and
`ip route get 192.168.0.1` again names `wlp8s0`. Then prove installation using
embedded source provenance, component hashes, one pgphoto owner, one 8080
listener, `/proc/<pid>/maps`, and a physical camera operation. On the successful
v6 run, the full outage was about one minute and live view returned a valid JPEG.

**Second successful run (2026-09-10): `o-v7-preview-shims`.** Same flow, end to
end: staged via `tar czf - | ssh … 'tar xzf - -C /app/sd && sync'`, all six
on-card MD5s matched `firmwareInfo` + the registry row (zip `9e2addfc…`, appfs
`66cb2604…`), triggered with `sync; /sbin/reboot`. Back in ~5 min. Post-boot
proof: `/app/openpolaris-libgphoto2-provenance.txt` = `git_commit=38780d88b`,
single pgphoto owner, and the **#38/#51 dual-path check passed on this build** —
`md5sum /app/lib/stage2/libgphoto2.so.6 /app/lib/libgphoto2.so.6` matched
(`6ae6c633…`) with `/proc/<pgphoto>/maps` showing the stage-2 core loaded (the
o-v6 mismatch is gone). OpenPolaris issue #73 documents this route for adoption
by the app's firmware-upload process.

**Field-test caveat from that run (K-3 III, o-v7):** first capture after a
preview session succeeded; the *second* was refused by the camlib's stale
transfer-candidate guard (`A previous capture's transfer candidate (1) is still
pending` → `GP_ERROR_CAMERA_BUSY`, 9090 state `-110`) — see patcher #37. Also:
the Stage-2 loader logged **no** `[stage2] keep-lv:` line for the K-3 III, so
Shim #4's model gate needs verification (suspect: `gp_camera_get_abilities` at
init time returns a different/empty model string than expected). Do not assume
the preview shims are active on-device until that log line appears.

**Do not misdiagnose the v7 live-view/control failure (2026-09-10 K-1 II).** A
12-second HTTP 8080 capture contained two `Content-Length` parts and two complete
JPEG SOI/EOI pairs (25,930 bytes total), so this is not an empty-boundary
failure. It is an unusably slow/interfering stream: Clog showed successful
12--13 KB Pentax frames (~9 attempts, ~275 ms) interleaved with
`waitCameraIdle busy` and failed config/control calls. Shortly afterward the
Polaris AP, SSH, 9090, and Bluetooth connection all disappeared together. The
AP later recovered without a reboot: uptime continued and the original
polestar/pgphoto PIDs were still alive. Persistent monitor snapshots contained
Broadcom driver failures `No more free tdata_psh_info!!` and
`Out of tdata_disc_grp`, establishing Wi-Fi transmit bookkeeping/pool exhaustion
as the immediate outage mechanism, not an OS or camera crash. Live view is a
load trigger; do not claim it is the sole cause without a one-client A/B run.
Preserve the SD and monitor logs before rebooting.

The unstripped stock `pgphoto` makes the busy message precise. Function
`waitCameraIdle` is at `0x000fd32c` (`gpManager.c:2087`). It polls
`gp_params.status` at struct offset `0xab0` every 2 ms; DWARF names the enum
values `CAMSTATUSIDLE=0` and `CAMSTATUSBUSY=1`. It does **not** read Pentax
GetAllConditions state directly. Therefore `waitCameraIdle busy` proves Benro's
application-global scheduler is occupied; it does not prove that Pentax
condition `state=3` was classified as camera busy. Correlate the status holder,
concurrent 8080/9090 clients, and the first process/radio failure before choosing
a fix. Run qualification with one deliberate preview client: close other app,
desktop, emulator, and ad-hoc HTTP clients or record them explicitly.

**K-3 III focus prerequisite (direct HW, exact v7 source SHA).** Image
Transmitter 2 only enables Near/Far inside PC live view. At libgphoto2
`38780d88`, off-LV minimum Near/Far returned `0xa00c`; in a same-session harness
that first obtained a valid JPEG and retained PC-LV, minimum Near (`+23`) and Far
(`-23`) each returned `0x2001` on the first `0x9017`, with zero retries and
successful d035/keep cleanup. Four surrounding preview frames remained valid.
Do not alter the opcode, direction sign, displacement, or retry count to fix an
off-LV failure. The downstream sequence must be: start and prove PC-LV -> issue
one bounded focus command -> prove another frame -> explicitly stop/restore LV.
Protocol acceptance is not physical direction observation; record those as
separate gates.

## 7. Which GitHub repo owns which defect (logging logic)

**Before writing "not our code", "vendor limitation" or "report upstream", run
`scripts/find-authoritative-source.py <symbol>` and read
`.github/skills/polaris-evidence-discipline/SKILL.md`.** A symbol being absent
from our two repos does not mean it is absent from the vendor binary — the
pgphoto Ghidra decompilation, the Image Transmitter 2 sources and the Benro
Connect APK are all on this workstation and have repeatedly been assumed
missing. Issue #359 (K-1 II AF) was routed upstream on exactly that reasoning
and is wrong: the vendor's `updateCameraAutoFocus()` is a generic libgphoto2
widget call into a widget our own camlib owns.

Route every issue to the layer that **first diverges** — never to the layer
where the symptom is most visible:

| Repo | Owns | File issues here when… |
|---|---|---|
| `ian-morgan99/libgphoto2` (fork) | core / port / camlib / iolib source | The **direct** CLI at the exact libgphoto2 SHA fails with a directly-attached camera. A Polaris-only symptom is NOT enough — you need a direct reproducer first. |
| `ian-morgan99/benro-polaris-firmware-patcher` (this repo) | Stage-2 / pgphoto wrapper / loader (`libpolaris_stage2.so`) / firmware packaging / FwPkt build & provenance | Direct CLI passes but the packaged pgphoto/Stage-2 path fails; iolibs/camlib lookup problems; `/app/bin/` content; wrapper env; FwPkt layout/MD5 issues. |
| `ian-morgan99/OpenPolaris` | client / 9090 protocol / UI / state / BT wake orchestration | Both device paths pass but the app misbehaves; protocol framing, liveview, capture commands (264/286/291), wake logic. |
| `BenroHardwareValidator/benro-polaris-test-harness` | deterministic regression fixtures only | Once a defect is evidenced, it may be modelled here — but the harness never owns the underlying defect and a harness PASS is never proof of physical camera support. |

Evidence discipline: keep direct-libgphoto2 evidence separate from Polaris
runtime evidence and OpenPolaris E2E evidence. See
`polaris-evidence-discipline` for the full rules — in particular that an empty
grep means *nothing looked at*, not *nothing wrong*, and that a host-side test
is `logic-tested`, never `hardware-qualified`. Every FwPkt zip gets a registry
row (zip MD5+SHA-256, appfs MD5, libgphoto2 commit SHA, patcher commit) in
`docs/FWPKT-PROVENANCE-CONTRACT.md` **before** handoff; a zip without a row is
unprovenanced and must not be staged.

### The #38 dual-path issue — what it was and how to avoid it

Patcher issue #38 was the
**two-libgphoto2-paths** defect:

- **Path a (trampolined):** `pgphoto.stage2ondisk` loads
  `/app/lib/stage2/libgphoto2.so.6` by absolute path → worked.
- **Path b (stock):** a child process loaded the **stock**
  `/app/lib/libgphoto2.so.6` (2.5.27) via relative lookup, which searched for
  iolibs at `../lib/libgphoto2_port/0.12.0/iolibs/iolibs/` relative to CWD
  `/root` → `No iolibs found`, `sp_Gphoto_Init ret -2`, `state:-2`.

The early misdiagnosis (a "stripped stub" port lib) cost a session; the real
fix was making **both paths load the same fresh 2.5.34 core**: `container/patch.sh`
now also replaces the stock `/app/lib/libgphoto2.so.6` with the freshly built
core, so path b resolves iolibs correctly too.

Avoiding it in future builds — check all of these:

1. **Build gate:** the patcher build must include the stock-core replacement
   step (search `container/patch.sh` for `STOCK_CORE`). A build that only
   populates `/app/lib/stage2/` reproduces #38.
2. **Post-flash check on device** — both cores must be byte-identical:

   ```bash
   ssh root@192.168.0.1 'md5sum /app/lib/stage2/libgphoto2.so.6 /app/lib/libgphoto2.so.6'
   # the two hashes MUST match; a mismatch = dual-path defect present
   ```

3. **Runtime check** — see which core the live daemon actually loaded:

   ```bash
   ssh root@192.168.0.1 'grep libgphoto2 /proc/$(pgrep -f pgphoto.stage2ondisk)/maps'
   # expect only /app/lib/stage2/libgphoto2.so.6; if /app/lib/libgphoto2.so.6
   # appears, the stock path is active — verify its iolibs resolve (or the
   # cores match per check 2).
   ```

4. **Symptom signature:** `No iolibs found in '../lib/libgphoto2_port/0.12.0'`
   + `sp_Gphoto_Init ret -2` + `manufacturer:none;model:none;state:-2` in
   Clog = this defect class until proven otherwise.
5. **Companion gate (#39):** the post-repack content assertion in
   `container/patch.sh` (re-extracts the finished appfs and asserts
   `/app/bin/pgphoto` exists, is executable, contains the wrapper markers, and
   the Stage-2 set is present) must have run — a zip that passes MD5 checks
   but is missing `/app/bin/pgphoto` is the #39 failure mode.

### Persistent launch-lock failure (issue #34, fixed in v6)

The original mkdir launch lock had no owner metadata. If the wrapper was killed
after acquiring it, the directory remained; on this firmware `/var/run`
persists across an OS reboot. Every watchdog launch then exited successfully
without starting pgphoto. The identifying state is: camera present in `lsusb`,
polestar/9090 alive, no pgphoto process, no 8080 listener, and Clog repeating
`another pgphoto launch is already in progress`.

Do not delete the lock by hand and treat that as qualification. Archive the
lock/PID/backoff state, install registered `o-v6-lockfix` or later, and prove
one pgphoto owner plus one 8080 listener. The v6 wrapper records its PID inside
the lock, preserves live-owner locks, and reclaims dead/unknown-owner locks.

### Preview proof (avoid the HTTP-200 false positive)

`291@state:1;ret:0`, `292@state:1`, and HTTP 200 prove only control and HTTP
setup. A passing preview needs a positive multipart `Content-Length`, JPEG SOI
bytes `ff d8`, a complete decodable JPEG, and repeated frames/cadence. A bare
`--boundarydonotcross\r\n` remains a FAIL.

Without curl, inspect the first part using:

```bash
printf 'GET /?action=stream HTTP/1.1\r\nHost: 192.168.0.1:8080\r\nConnection: close\r\n\r\n' |
  timeout 8 nc 192.168.0.1 8080 | head -c 4096 | xxd
```

The first successful post-v6 K-3 III probe returned `Content-Length: 78417`
followed by `ff d8`. That proves a real frame, but a longer capture is still
required for cadence/performance qualification.

For raw 9090 qualification, use the command's real subtype and keep one socket
open long enough to receive asynchronous pushes. Proven examples are camera
info `1&286&4&#`, live-view get `1&292&2&#`, live-view set
`1&291&2&state:1;#`, focus adjust `1&311&1&mode:1;adj:-1;#`, and capture
`1&264&4&state:1;bulb:0;c:-1;#`. A frame sent with the wrong subtype can be
silently ignored; an empty short-lived `nc` result is therefore NOT TESTED,
not a failure.

Do not qualify focus from `311@ret:0` alone. The 2026-09-11 v9d K-3 III run
returned success for both directions while the operator observed no lens
movement and Clog contained no model-aware `0x9017` dispatch line. Focus needs
physical movement/direction or an equivalent lower-level dispatch trace plus
post-command JPEG proof. Likewise, do not suggest a longer client wait when
capture has already emitted terminal `state:-1005`: inspect Clog for the
underlying result. In that run it was `GP_ERROR_CAMERA_BUSY (-110)` because a
previous transfer candidate was still pending; waiting in the UI cannot clear
that camera-side lifecycle state.

## Quick reference

| Task | Command / rule |
|---|---|
| SSH in | join `polaris_d13e86` → `ssh root@192.168.0.1` (key via patcher boot hook, or root password) |
| Prove it's the gimbal | `nmcli … \| grep 48:E7:DA` + `ip route get 192.168.0.1` → wifi dev + `cat /app/FwVer`; use embedded provenance/hashes, not FwVer, to identify the patcher build |
| Test camera on-device | stop daemon → direct `gphoto2` with `CAMLIBS/IOLIBS/LD_LIBRARY_PATH` from `/app/lib/stage2` → restart daemon, tail Clog. Watchdog reclaims USB in ~30 s — do it in one session |
| Direct-on-PC baseline (ownership) | Fork repo: build the constrained harnesses; pin core, `CAMLIBS=_build/camlibs/ptp2`, and both USB I/O module paths exactly as in §3b; use the public exact-model name and explicit port. PASS means Polaris-local; FAIL means candidate libgphoto2 defect. |
| CLI dies at load (`relocation error … LIBGPHOTO2_5_0`) | #51: `LD_PRELOAD=/app/lib/stage2/libgphoto2_port.so.12` (scope to the gphoto2 call only) until the port replacement ships |
| Read logs | `/app/Clog.txt`, `/app/Mlog.txt`; **persistent numbered logs at `/app/sd/system/log/`** (`grep -a` — they can be binary); wedged device → pull SD, read `/system/log/` on PC |
| Download logs | `scp` often fails (no SFTP) → prefer `ssh 'tar czf - …' \| tar xzf -`; archive into `docs/evidence/<topic>-<date>/` |
| Wake device | `bluetoothctl connect 48:E7:DA:D4:B5:72` (gimbal powered on, LED lit) → AP appears → join → SSH |
| Keep awake | 9090 ping loop (`1&266&0&#` every 30 s); BT-keepalive as fallback |
| Change the device | GitHub issue in owning repo → FwPkt build → SD-card install. Never edit `/app` over SSH as a fix |
| Pre-release gate (mandatory) | `./tests/run_prerelease_gate.sh [--build out/<cand>/FwPkt] [--canary [--two-shot]]` — fail-closed; RED = do not stage/install; SKIPs are prerequisite gaps, record them. Every verified-working behaviour must have a coded test wired into this gate (see AGENTS.md "Pre-release gate") |
| Canary after install | Camera ON: `--canary` (probe + one shot, lifecycle completion + 773 file event) or `--two-shot` for the two-distinct-files standard. Camera OFF at deployment: live gates SKIP — candidate is "installed, canary pending", never qualified; run the canary as soon as the camera is attached |
| Dual-path (#38/#51) check | Stage-2 and stock hashes must match for both `libgphoto2.so.6` and `libgphoto2_port.so.12`; grep `/proc/PID/maps` for active paths |

## 7. K-1 II deployment hazards (learned 2026-09-11/12, o-v9f → o-v9h)

**Boot-with-preview-ON radio starvation (#55/#64).** With a Pentax camera
attached and the app's preview ON at power-on, pgphoto hammers PTP back-to-back;
the sustained traffic starves the Broadcom Wi-Fi driver and SSH/Wi-Fi drop while
BT keeps advertising (flapping every ~40 s). The device often recovers on its
own within minutes — poll `uptime` rather than assuming a hard wedge. o-v9h
(`6.0.0.54.1`) bounds the *preview* loop (any non-zero `gp_camera_capture_preview`
result now counts toward the 3-failure/30 s cooldown). **Known residual gap:**
the K-1 II's 5 s `get_single_config failed: -2` config-poll loop (#59) is a
second unbounded PTP source not yet bounded — expect flapping until that is fixed.

**Verify the backoff actually engaged before trusting it.** Grep Clog for
`[stage2] preview-backoff: N consecutive failures (last ret=...)`. Only the
init-time `slot -> shim` line means the wrapper is installed, NOT that it fired.

**Camera must be on the USB bus before any camera-path test.** `lsusb | grep
25fb` empty = "no camera" — check power + cable seat first; a fitted-but-off or
loose K-1 II produces a pgphoto restart loop (repeated `[stage2] init` blocks in
Clog) with no PTP traffic at all.

**Provenance now carries `build_id`.** Since o-v9h,
`/app/openpolaris-libgphoto2-provenance.txt` ends with `build_id=6.0.0.54.N`.
Always verify BOTH `git_commit=` and `build_id=` against the registry row before
qualification — patcher-only builds share a libgphoto2 commit (o-v9g vs o-v9h
both `90736a1ac`), which is how 5 h of K-1 II testing ran on the wrong build
(2026-09-11, issue #58).

**Reboot trigger reliability.** `scripts/reboot-via-812.sh` (the app's "Reboot"
wire command) is flaky — it can send the frame without rebooting (observed
2026-09-12: uptime kept counting). Use `ssh root@192.168.0.1 'sync; /sbin/reboot'`
as the reliable trigger; if using 812, require a real SSH drop + uptime reset
within 30 s or fall back.

## Cross-references

- Patcher issue **#51** — #38 core-only replacement leaves the stock port stale,
  breaking the CLI path (`LIBGPHOTO2_5_0` relocation error); workaround in §3a.
- `.github/skills/fwpkt-update-flow/SKILL.md` — the only sanctioned firmware
  install path + BT wake/keepalive detail.
- `AGENTS.md` — ownership rules, no-runtime-mutation rule, provenance contract.
- `scripts/diagnostic/camera-layer-report.sh` and `scripts/pull-mlog-clog.sh` — current identity observations and complete log collection.
- `OpenPolaris/docs/evidence/2026-09-07/patcher-36-investigation/FINDINGS.md` —
  the 12-step direct-CLI-vs-runtime reproduction method used here in §3.
- `OpenPolaris/docs/evidence/gimbal-ssh-2026-08-31/wake-and-probe.sh` — one-shot
  wake + probe script.
- `scripts/resilient-monitor.sh`, `scripts/reboot-via-812.sh` — gimbal-vs-router
  monitor and clean reboot.
- `docs/FWPKT-PROVENANCE-CONTRACT.md` — the zip registry every handoff must hit.
- `tests/run_prerelease_gate.sh` + AGENTS.md "Pre-release gate" — the mandatory coded regression gate (offline harness, pytest invariants, FwPkt structural + firmwareInfo manifest gates, live canary/two-shot). Fail-closed; its output is the release evidence.
