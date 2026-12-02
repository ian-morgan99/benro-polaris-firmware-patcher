# HANDOVER — K-1 II on v122, 2026-12-01 (research preserved; no fix shipped)

Status of this document: it is the authoritative record of what was **tried**, what
was **proved**, and what was **disproved** on 2026-12-01. It deliberately records
negative results at the same standard as positive ones.

Headline: **the clamp+retry approach is hardware-disproved.** The direct loader
experiments were useful research and their evidence is preserved below, but neither
delivered a file. No candidate fix exists. The Polaris is read-only from here until
a complete, registered, gated FwPkt candidate exists.

---

## 1. Canonical v122 restoration verdict

**Verdict: canonical v122 identity IS proven, byte-for-byte, against the published
build artifact — not against FwVer alone.**

Method: every mandatory runtime component was hashed on the live head and compared
to the bytes in the registered build output
`out/astro-v122-config-name-fix-refusal-log-20261130/stage2-ondisk/ondisk/`, which is
the tree that produced the installed package. The install receipt
(`docs/evidence/rig-install-v122-20261130/SUMMARY.md`) records the same values.

| Component | Live device MD5 | Published v122 MD5 | Match |
|---|---|---|---|
| `/app/bin/pgphoto` (wrapper) | `7014022c6bf10ff0dcd88c9fd4ebdac6` | `7014022c6bf10ff0dcd88c9fd4ebdac6` | YES |
| `/app/lib/stage2/pgphoto.stage2ondisk` | `79d4454fe2a674b32127698d0ee7aac1` | `79d4454fe2a674b32127698d0ee7aac1` | YES |
| `/app/lib/stage2/libpolaris_stage2.so` | `f3d14a35d69f673c9a8f775929e6869d` | `f3d14a35d69f673c9a8f775929e6869d` | YES |
| `/app/lib/stage2/libgphoto2.so.6` | `e3f295b3124396e00d961e159be4f1ea` | `e3f295b3124396e00d961e159be4f1ea` | YES |
| `/app/lib/stage2/libgphoto2_port.so.12` | `230b6fbc8cfe9190022c49d93febac45` | `230b6fbc8cfe9190022c49d93febac45` | YES |
| `/app/lib/stage2/libgphoto2/2.5.34/ptp2.so` | `19dc0f34062d95e2956dc3df337c4cf9` | `19dc0f34062d95e2956dc3df337c4cf9` | YES |
| `/app/lib/stage2/libgphoto2/2.5.34/pentax.so` | `88d9c00abdeb48ae5c67733c48487f9c` | `88d9c00abdeb48ae5c67733c48487f9c` | YES |
| `/app/lib/stage2/libgphoto2_port/0.12.2/usb1.so` | `18848f0a09841f83fabf296cb52f7173` | `18848f0a09841f83fabf296cb52f7173` | YES |
| `/app/lib/stage2/libgphoto2_port/0.12.2/usbscsi.so` | `5b1d68cfbdc4253bc0c879eeae728e86` | `5b1d68cfbdc4253bc0c879eeae728e86` | YES |

SHA-256 of the three components that were modified during today's experiments:

```
78781bf969efd905ae00b54c967acecc464d986459a0f2ab09b043cb9e1bb99d  /app/bin/pgphoto
2ffe4b57775991249d1ab23beb6c4de68e11ece179bf456fde17baf4b636d219  /app/lib/stage2/libpolaris_stage2.so
fcce947ff5525629f23552fd7ff3feb3e377512dd957522fc95191689bcc1bfb  /app/lib/stage2/pgphoto.stage2ondisk
```

All three equal the published bytes. **The direct restoration did return every
modified file, including `/app/bin/pgphoto` and
`/app/lib/stage2/libpolaris_stage2.so`, to the published bytes.**

Corroborating checks (all read-only):

- `/app/FwVer` = `FwVer:6.0.0.54.122;date:2026.11.30;` — recorded, **not** used as
  proof on its own.
- `/app/openpolaris-libgphoto2-provenance.txt`:
  `git_commit=276ef74378e812237d3cbbaae86088c7387781bc`,
  `patcher_commit=e572f7f6fc0db32090c103a0cf9bcde4a57e7c60`,
  `build_id=astro-v122-config-name-fix-refusal-log-20261130`,
  `dirty_diff_hash=` (empty), `patcher_dirty_diff_hash=` (empty).
- Launcher drift: `/app/bin/pgphoto` exports only the nine env vars already declared
  in `docs/component-identity.json` → `launcher_env_declared`. No experimental
  `STAGE2_*` variable was left behind.
- No residual files: no `.bak`, `.pre-hotswap`, `.orig` or dated copies under
  `/app/lib/stage2/`. `find /app -newer /app/FwVer` returns only runtime state
  (logs, pids, wifi/bluetooth config) plus `libpolaris_stage2.so`, whose mtime is the
  restoration itself while its bytes match the published artifact.
- No `/var/run/openpolaris-stage2.env` or `/tmp/openpolaris-stage2.env` override file
  exists, so no manual environment relaunch survived.

**Two caveats that must not be glossed over:**

1. `scripts/device-identity.py --expect-release 6.0.0.54.122` exits **4** with
   `FATAL: release 6.0.0.54.122 is not in the registry`. `docs/component-identity.json`
   has exactly one release row (`6.0.0.54.117`) and its component labels are
   `installed-with-astro-v117` / `OBSERVED-NOT-PUBLISHED`. So the supported identity
   tool **cannot** certify v122 by release id, even though the bytes match the
   published artifact exactly. Bytes are accounted for; the release id is not
   registered. This is a registry gap, not a device fault, and it must be closed
   before any candidate is declared.
2. The head was rebooted at ~18:02 UTC on 2026-12-01 (uptime 4 min at 18:06). The
   post-install unexplained reboot recorded in
   `docs/evidence/rig-install-v122-20261130/SUMMARY.md` remains unresolved.

---

## 2. Exact source state used for every experiment

Every direct loader experiment today was built from **one** source state:

- Patcher repo: `/home/ian/Documents/VSCodeProjects/BenroPolarisPatcher`, branch `main`
- Base commit for the experiments: `93a0b7df6174363e2838f223c7afb397323582ad`
  (`fix(stage2): retry capture download on CAMERA_BUSY so delivered files stop being lost`)
- Working tree on top of it: **dirty** (uncommitted). The complete dirty diff and every
  untracked file involved are archived verbatim in this directory under
  `experiment-source/`:

```
719207aa7e05a219e3ae3820c42deb7562aa2ccfca4f014dd3f7e8a8bfe2bafa  93a0b7d+dirty.diff
56a221aa2dcd13abbdb5d55a242138772733d486fbc33a52498f405d9b9f565a  stage2_ondisk_table_diag.h
921f5eb657236bcfef39946695b22c41e0e1564e573bf9ddee2923e2dc9d0f3e  recover_stage2_slot_table.py
145a39c0b7aad0bac83fd257a6c2a5171f5412509ad7faeef69cfad7e514ccfd  liveview-off.py
629814683519f02515286f807c8846dd3c8929d1a84e65ea248508768ca77033  source-commit.txt
```

Dirty diff stat at the time (`git diff --stat` against `93a0b7d`):

```
container/stage2_loader.c                      | 118 ++++++++++++++++++++++---
container/test_stage2_capture_composition.c    |  34 ++++++-
container/test_stage2_capture_delivery_retry.c |  17 ++++
docs/CURRENT-STATE.md                          |  57 ++++++++++++
docs/FWPKT-PROVENANCE-CONTRACT.md              |   1 +
5 files changed, 212 insertions(+), 15 deletions(-)
```

The dirty diff added three things on top of `93a0b7d`:

1. `STAGE2_NATIVE_GATE=0` — a kill-switch for our own admission gate
   (`native_wait_camera_idle`).
2. `STAGE2_CAPTURE_WAIT_CLAMP_MS` — clamping the blocking
   `gp_camera_wait_for_event()` timeout.
3. tid + `used_ms` on the wait-event trace line, and tid on the
   `folder_list_files` / `file_get` trace lines.

**None of these were ever built into a registered FwPkt.** They were hot-swapped
directly onto the head. That is precisely the practice this handover closes out.

### Experimental loader hashes

The experimental loaders were built locally and copied directly to
`/app/lib/stage2/libpolaris_stage2.so`. **No copy of those bytes survives** — they
were overwritten by the restoration, and no artifact was retained under `out/` or
`/tmp`. Their behaviour is therefore reproducible only from
`experiment-source/93a0b7d+dirty.diff`, not from a hash. This is recorded as a gap,
not smoothed over: per `docs/FWPKT-PROVENANCE-CONTRACT.md`, an unregistered binary
that ran on the head is exactly what the identity registry exists to prevent, and
today's experiments produced two of them.

The only loader bytes that exist now are the published v122 ones
(`f3d14a35d69f673c9a8f775929e6869d`), confirmed on the live head.

### Environment settings used on the head

Set in the process environment of a manually relaunched pgphoto (never written into
`/app/bin/pgphoto`, which is why the launcher hash still matches):

| Variable | Value used | Purpose |
|---|---|---|
| `STAGE2_CAPTURE_TRACE` | `1` | enable wait-event / delivery tracing |
| `STAGE2_NATIVE_GATE` | `0` | disable our admission gate (attribution probe) |
| `STAGE2_CAPTURE_WAIT_CLAMP_MS` | `100` | clamp the blocking event wait |
| `STAGE2_CAPTURE_DELIVERY_RETRY` | `1` | force the download retry on |
| `STAGE2_CAPTURE_DELIVERY_RETRY_ATTEMPTS` | `120` (later runs up to 200) | widen the retry budget |
| `STAGE2_CAPTURE_DELIVERY_RETRY_MS` | `100` (later runs ~5) | spacing between attempts |

---

## 3. Exact commands used

All device access was over SSH to `root@192.168.0.1`. The direct-modification
commands are recorded here **as the things that must not be repeated**, not as a
recipe:

```sh
# identity / state (read-only, still supported)
python3 scripts/device-identity.py --ssh root@192.168.0.1 --expect-release 6.0.0.54.122
timeout 90 ssh root@192.168.0.1 'md5sum /app/bin/pgphoto /app/lib/stage2/*.so ...'

# NOT SUPPORTED — direct /app modification, done during research, now prohibited:
scp out/experimental/libpolaris_stage2.so root@192.168.0.1/app/lib/stage2/libpolaris_stage2.so
ssh root@192.168.0.1 'kill $(cat /var/run/openpolaris-pgphoto.pid)'
ssh root@192.168.0.1 'STAGE2_CAPTURE_TRACE=1 STAGE2_NATIVE_GATE=0 \
  STAGE2_CAPTURE_WAIT_CLAMP_MS=100 STAGE2_CAPTURE_DELIVERY_RETRY=1 \
  STAGE2_CAPTURE_DELIVERY_RETRY_ATTEMPTS=120 STAGE2_CAPTURE_DELIVERY_RETRY_MS=100 \
  /app/bin/pgphoto &'
ssh root@192.168.0.1 'for t in /proc/$(cat /var/run/openpolaris-pgphoto.pid)/task/*; do
    echo "$(basename $t) $(cat $t/stat | awk "{print \$3}") $(cat $t/wchan)"; done'
```

Restoration afterwards was a byte-copy back to the published loader, followed by a
cold reboot. Verified in §1.

---

## 4. The four-capture result on v122

Persisted evidence: `logs/87-files-on-camera.txt`, `logs/89-download-timings.txt`,
`logs/90-delivery-window.txt`, `logs/88-refusal-rate.txt`.

| # | time | outcome | camera-side file | delivered to head |
|---|---|---|---|---|
| 1 | 14:06:45 | `captureImage ret -115` (store full) | none | no |
| 2 | 14:23:56 | exposure OK → `captureImage ret -110` | `K1II8859.JPG` (+ extra `K1II8859.DNG`) | **no** |
| 3 | 14:35:19 | `ARG_CAPTURE_IMAGE -110` | none | no |
| 4 | (clamp/retry run) | `-110` after full retry budget | — | **no** |

The decisive window, verbatim from `logs/90-delivery-window.txt`:

```
[14:23:56:787 INFO-]:captureImageEvent[1339]:----captureImageEvent:0  Path:K1II8859.JPG
[14:23:56:787 INFO-]:send_ipc_msg_retry[80]:------SP_sendMsg success; id[98307] type[1],code[264],val[state:4;K1II8859.JPG]
[14:23:56:787 INFO-]:capture_image[3096]:----ARG_CAPTURE_IMAGE  0
[14:23:56:887 INFO-]:capture_image[3164]:----capture end   -39162 ms
[14:23:56:887 INFO-]:capture_image[3171]:----get file to buffer   0 ms
[14:23:56:888 INFO-]:capture_image[3176]:----capture out
[14:23:56:889 INFO-]:captureImage[1579]:----captureImage ret -110  p:   ;
[14:23:56:889 INFO-]:send_ipc_msg_retry[80]:------SP_sendMsg success; id[98307] type[1],code[264],val[state:-110;/app/sd/normal/SP_0002.j
```

`get file to buffer 0 ms` is the signature of an instant refusal, not a transfer.
`logs/89-download-timings.txt` confirms exactly one such line and its `0 ms` value.

**No file was delivered.** `logs/87-files-on-camera.txt` shows the camera created
`K1II8859.JPG` and an extra `K1II8859.DNG`; the head received neither. The `-110` is
collapsed to `state:-110` on IPC code 264 and surfaces to the app as `-1005`.

### requested_ms=3000 / used_ms=100

The clamp experiment's purpose was to prove that pgphoto asks for a 3000 ms wait and
that our shim actually passed 100 ms down. The trace format carrying both fields is
in `experiment-source/93a0b7d+dirty.diff`:

```
[stage2-trace] wait-event pid=%ld tid=%d camera=%p start_ms=%lld end_ms=%lld requested_ms=%d used_ms=%d ret=%d
```

**Evidence gap — stated plainly:** the raw `used_ms=100` trace lines were emitted to
stderr during the run but **were never persisted**. `/app/Clog.txt` rotated on the
18:02 reboot and is now empty; a repo-wide and PrivateResearch-wide search for
`used_ms=100` returns nothing. The only surviving record of that observation is the
comment written into `container/stage2_loader.c` at the time. Treat the specific
`requested_ms=3000 → used_ms=100` line as **reported but unpersisted**, and re-capture
it from a registered build if it is needed again.

### 200 CAMERA_BUSY refusals over ~1010 ms

Reported during the widened-budget run: with `ATTEMPTS=200` and spacing ~5 ms, every
attempt returned `-110` and the whole budget elapsed in roughly one second, with no
delivery.

**This figure conflicts with the persisted record.** The comment committed in the
dirty diff records a different measurement: **120 attempts / 11911 ms**, each refused
in under 1 ms. Both describe the same qualitative result — the retry never finds a
gap — but they are not the same numbers, and neither raw transcript survives. Do not
quote either as a precise measurement without re-running it against a registered
build. What is solid is the conclusion drawn from both: sleeping does not help,
because no gap opens.

### Task-state observation

A `/proc/<pid>/task/*` dump taken mid-starvation showed pgphoto's `ipc_msg_loop`
(tid 1164) at `state=R`, `wchan=0`, and no thread blocked in USB I/O.

**Interpretation limit:** `R` with `wchan=0` means only that the task was running in
userspace at the instant of sampling. It is **not** evidence that `ipc_msg_loop` owns
`camera->pc->used`. See §6.

---

## 5. Known-working controls — provenance and delivery proof

Three captures are known to have worked on this rig. All three were located, and all
three show the **same** delivery path. This is the strongest evidence in the whole
investigation, because it contradicts the mechanism our retry was built around.

### Control 1 — `K1II8712.JPG` (v94 era)

- Evidence: `PrivateResearch/polaris-evidence/liveview-crash-duplicate-fileevent-20261103/`
- Firmware identity: `FwVer:6.0.0.54.94;date:2026.11.03;` (`BRIEF.md:20`)
- pgphoto Stage-2 head SHA-256:
  `157880b7475406537cfb93c3ce4077dece77b2bcecde95558720239c613b75d4`
  (`source-binary.sha256`, cross-confirmed in `pgphoto-re/ANALYSIS.md:127`)
- Log files: `Clog_000356.log`, `Mlog_000356.log` (SHA-256 in `SHA256SUMS`)

Delivery sequence, verbatim from `Clog_000356.log`:

```
6034: New file is in location /K1II8712.JPG on the camera
6035: --- new file name K1II8712.JPG
6036: [16:00:05:757 captureImageEvent[1339]:----captureImageEvent:0  Path:K1II8712.JPG
6037: [16:00:05:757 send_ipc_msg_retry[80]:------SP_sendMsg success; ... code[264],val[state:4;K1II8712.JPG]
6044: [16:00:11:891 getImageToBuffer[2912]:----gp_filesystem_get_file /K1II8712.JPG ret = 0
6045: [16:00:11:904 getImageToBuffer[2940]:----gp_file_get_data_and_size K1II8712.JPG ret = 0
6046: [16:00:11:905 getImageToBuffer[2944]:----gp_camera_file_delete K1II8712.JPG ret = 0
6049: [16:00:11:908 captureImage[1579]:----captureImage ret 0  p:  ./K1II8712.JPG ;
6051: [16:00:11:909 saveCaptureImage[1300]:----will saveCaptureImage  sPath:./K1II8712.JPG
```

### Control 2 — `IMGP4086.DNG` (v104)

- Evidence: `docs/evidence/v104-k1ii-android-20261110/Clog-k1ii-android-retest.txt`
  (mirrored in `PrivateResearch/polaris-evidence/`)
- Delivery sequence, verbatim:

```
3:  New file is in location /IMGP4086.DNG on the camera
5:  [10:31:48:281 captureImageEvent[1339]:----captureImageEvent:0  Path:IMGP4086.DNG
6:  [10:31:48:281 send_ipc_msg_retry[80]:------SP_sendMsg success; ... code[264],val[state:4;IMGP4086.DNG]
11: [10:31:48:688 getImageToBuffer[2912]:----gp_filesystem_get_file /IMGP4086.DNG ret = 0
12: [10:31:48:794 getImageToBuffer[2940]:----gp_file_get_data_and_size IMGP4086.DNG ret = 0
13: [10:31:48:803 getImageToBuffer[2944]:----gp_camera_file_delete IMGP4086.DNG ret = 0
17: ----captureImage ret 0  p:  ./IMGP4086.DNG ;
```

### Control 3 — `K1II8737.JPG` (v110)

- Evidence: `PrivateResearch/investigations/v110-k1ii-20261117/Clog_000040-after.log`
  (`README.md:34` records firmware identity as PASS against the registered v110
  artifact, with `installed-sha256.txt`)
- Local build artifact for cross-check:
  `out/astro-v110-camera-usb-evidence-20261117/stage2-ondisk/ondisk/`
  (pgphoto head MD5 `8789c3bbc9fabd20cb0b645c89c8111a`, loader MD5
  `2aabaa13b990bbeedb94a80f7e9f799c`)
- Delivery sequence, verbatim:

```
16717: New file is in location /K1II8737.JPG on the camera
16719: [12:19:38:105 captureImageEvent[1339]:----captureImageEvent:0  Path:K1II8737.JPG
16720: [12:19:38:105 send_ipc_msg_retry[80]:------SP_sendMsg success; ... code[264],val[state:4;K1II8737.JPG]
16729: [12:19:44:223 getImageToBuffer[2912]:----gp_filesystem_get_file /K1II8737.JPG ret = 0
16730: [12:19:44:226 getImageToBuffer[2940]:----gp_file_get_data_and_size K1II8737.JPG ret = 0
16731: [12:19:44:227 getImageToBuffer[2944]:----gp_camera_file_delete K1II8737.JPG ret = 0
16734: [12:19:44:229 captureImage[1579]:----captureImage ret 0  p:  ./K1II8737.JPG ;
```

### What the controls prove

In **all three** working captures, `getImageToBuffer` logs at lines 2912 / 2940 /
2944 — that is, it reached the point where it has a file and is pulling bytes. In the
v122 failure, **none of those lines appear at all**. Combined with the decompiled
producer (§6), that pins the failure to a single place: `getImageToBuffer` returns
before its first log statement.

The controls also establish the working baseline for the component differential in §6.

---

## 6. Authoritative-source proof of the failing producer

Authoritative source: `PrivateResearch/pgphoto-re/decompiled/` (Ghidra output of the
vendor ARM binary). Per `scripts/find-authoritative-source.py`, vendor hits are
**decompiler output — reference for behaviour, never upstream source**. The decompiled
binary is pinned: head SHA-256 `157880b74754…` = the same bytes as Control 1's
`pgphoto.stage2ondisk` (`pgphoto-re/ANALYSIS.md:127`).

Producer: `getImageToBuffer`, vaddr `0x100748`, in `gpManager.decompiled.c:4365`.
Called from `capture_image` (`0x101350`) and `capture_image_with_Bulb` (`0x101aac`).

The decisive branch, verbatim from `per-function/getImageToBuffer_100748.c`:

```c
__r = gp_list_new(&list);
if (-1 < __r) {
    r = __r;
    __r = gp_camera_folder_list_files(p->camera,p->folder,list,p->context);
    if (__r < 0) {
      gp_list_free(list);            /* <-- NO HI_LOG_Print on this path at all */
    }
    else { ... /* everything that logs, and every gp_camera_file_get */ }
}
...
return __r;
```

**So when `gp_camera_folder_list_files()` returns negative, `getImageToBuffer` emits
zero log lines and returns that negative value.** That is exactly the v122 signature:
`captureImageEvent:0 Path:K1II8859.JPG` appears, then `get file to buffer 0 ms`, then
`captureImage ret -110`, with **no** `getImageToBuffer[...]` line anywhere.

### Correction to a long-standing misreading of the working logs

The working controls log this text:

```
getImageToBuffer[2912]:----gp_filesystem_get_file /K1II8712.JPG ret = 0
```

`gp_filesystem_get_file` is **never called** by `getImageToBuffer` — it does not appear
anywhere in the decompiled producer. The number in brackets is the vendor's own source
line passed to `HI_LOG_Print`, and it maps exactly onto the decompiled calls:

| log line | hex | decompiled call it follows | log text says |
|---|---|---|---|
| 2889 | `0xb49` | after `gp_list_count` | file count |
| **2912** | `0xb60` | after **`gp_camera_file_get`** | "gp_filesystem_get_file" ← vendor mislabel |
| 2940 | `0xb7c` | after `gp_file_get_data_and_size` | correct |
| 2944 | `0xb80` | after `gp_camera_file_delete` | correct |

Consequence, and it matters: a working capture's line 2912 proves that
`gp_camera_folder_list_files` **succeeded** (execution reached the `count >= 1` loop)
and that `gp_camera_file_get` returned 0. It never proved anything about
`gp_filesystem_get_file`. Every prior reading of those logs that treated line 2912 as
"the download used gp_filesystem_get_file" was wrong, and any fix designed around that
reading was designed against a fiction.

### Where -110 comes from

`libgphoto2/gphoto2-camera.c:195-200` in our own fork at the shipped commit
`276ef74378e812237d3cbbaae86088c7387781bc`, verbatim:

```c
#define CHECK_INIT(c,ctx)                                               \
{                                                                       \
        if ((c)->pc->used)                                              \
                return (GP_ERROR_CAMERA_BUSY);                          \
        (c)->pc->used++;                                                \
        if (!(c)->pc->lh)                                               \
                CR((c), gp_camera_init (c, ctx), ctx);                  \
}
```

`GP_ERROR_CAMERA_BUSY` is `-110`. The guard is non-blocking: it returns immediately.
Verified present on 25 entry points, including the three that matter here:

- `gp_camera_wait_for_event` — line 1477
- `gp_camera_folder_list_files` — line 1507
- `gp_camera_file_get` — line 1712

So the delivery thread's first call is refused in microseconds without any PTP
traffic, which is what `get file to buffer 0 ms` measures. **This half of the original
theory is correct and independently confirmed.**

What is *not* confirmed is the other half — see §7.

### Loader interception differential (measured, not assumed)

The slot table was recovered verbatim from the live v122 loader with
`scripts/recover_stage2_slot_table.py` (68 slots, `STAGE2_SLOT_BASE 0x30000000`). It is
**identical** to the v94-era table in `experiment-source/stage2_ondisk_table_diag.h`.
So slot *presence* is not the differential. What differs is what the loader *fills*:

| loader | `folder_list_files` / `file_get` redirected? | evidence |
|---|---|---|
| v110 (working control 3) | **no** — symbol present as a slot name only | `strings` shows `gp_camera_folder_list_files`, no `delivery-retry` string |
| v122 published (broken) | **no** — commit `93a0b7d` is not in it | `strings` shows `admission refused` and `wait-event` trace, but **no** `delivery-retry` string |
| `93a0b7d`+dirty (experiment) | yes, when `STAGE2_CAPTURE_DELIVERY_RETRY=1` | `container/stage2_loader.c` slot wiring |

Therefore on the *published* v122 the loader does not touch the download calls at all.
The `-110` on v122 is produced entirely by the core's `CHECK_INIT`, with no loader
interference — which is why the loader-side retry could never have been the answer.

### pgphoto binary differential across versions

All Stage-2 pgphoto heads are the same size (7,801,576 bytes); only our patch sites
differ:

| pair | differing bytes | interpretation |
|---|---|---|
| v94 → v122 | **107** | all inside our own reliability/stage2 patch regions |
| v110 → v122 | **33** | same regions |

No vendor code in pgphoto changed between the working and broken builds. The producer
is byte-identical in behaviour. **pgphoto is not the regression.**

### Core / camlib differential (v110 working → v122 broken)

| component | size v110 | size v122 | bytes differing |
|---|---|---|---|
| `libgphoto2.so.6` | 199,356 | 199,356 | **0** — identical |
| `libgphoto2_port.so.12` | 57,384 | 57,384 | **0** — identical |
| `pentax.so` | 133,192 | 133,192 | **0** — identical |
| `ptp2.so` | 1,207,164 | 1,207,164 | **758,969** — rebuilt, heavily changed |
| `usb1.so` | 34,360 | 34,360 | **9,402** — rebuilt |
| `libpolaris_stage2.so` | 48,760 | 59,696 | 44,058 (grew ~11 KB; gate + tracing added) |

The core that owns `CHECK_INIT` is **byte-identical** between working and broken. The
substantial driver changes are in `ptp2.so`, attributable to commits between v110 and
v122 including `be9da156f` ("map unmapped standard PTP result codes to specific GP
errors"), `ed958942f`, `9877ed72b`/`5e98b9d46` (section-qualified config names) and
`276ef7437`. `be9da156f` is the one that can turn a previously-unmapped PTP code into
a specific GP error, so it is the first thing to examine — but note it maps
`PTP_RC_DeviceBusy → GP_ERROR_CAMERA_BUSY`, and that mapping already existed at line 95
of `camlibs/ptp2/library.c`. **No causal link from these commits to the delivery
failure has been established. It is a lead, not a finding.**

---

## 7. What is NOT proven — the owner of camera->pc->used

> **Read §10 before acting on this section.** §10 establishes that `pc->used` carries no
> thread identity, so **no tid-only evidence can name the holder** — including the same-tid
> observation cited below, which I initially over-read as self-reentrancy. That inference is
> retracted in §10. The question "who holds it" is still open; what §10 adds is that the
> two obvious enclosing guarded calls are provably closed at delivery time.

**We do not know which thread holds `camera->pc->used` when delivery is refused.**

The claim that "pgphoto's `ipc_msg_loop` holds it" is **not established**. The only
supporting observation was a single `/proc` sample showing tid 1164 at `state=R`,
`wchan=0`. That means the task was running in userspace at that instant. It does not
identify a lease holder, and `pc->used` is a plain `unsigned char` in the core with no
owner field — nothing in libgphoto2 records *who* set it.

Two observations argue against the simple cross-thread story:

1. `wait_for_event` and `folder_list_files` were traced on the **same tid (1176)**. This
   was originally read as proof of self-reentrancy; that reading is **invalid** (§10) —
   trace tid is the caller's, and pgphoto calls these sequentially on one thread anyway.
   What it *does* rule out is the retry's premise: there is no second thread parking in
   the event loop while a different thread downloads.
2. With `STAGE2_NATIVE_GATE=0` there were reported to be **zero** `admission refused`
   lines and delivery still failed instantly, which would mean our own gate is not the
   holder. **This observation is unpersisted** (§10 evidence-basis list) and sits awkwardly
   beside the persisted refusal correlation in `FINDINGS.md` §15, so treat it as
   unconfirmed rather than settled.

Open question that must be answered before any fix is designed: **what sets
`pc->used` and leaves it non-zero?** Candidate mechanisms:

- a vendor thread inside a long guarded call that is not the event loop;
- an unbalanced increment somewhere in pgphoto's own use of the core (incremented more
  often than decremented), leaving the counter stuck for the life of the process;
- two `Camera` objects where one is assumed.

The init-failure-leak idea that was listed here originally has been **checked and
rejected** — see the static checks below. The remaining candidates need enter/exit
pairing on a registered build; none can be settled from the data collected so far.

### Static checks already performed on the leak hypothesis (2026-12-01)

Checked in our own fork at `276ef7437`, so this is not re-doable work:

- `CR()` (`gphoto2-camera.c:56-68`) **does** call `CAMERA_UNUSED` on failure, and
  `CHECK_INIT`'s init-failure path goes through `CR`. So an init failure does **not**
  leak `used`. Candidate 1 above is **rejected**.
- `gp_camera_wait_for_event` (`:1471-1490`) is balanced on every exit: the
  not-supported branch calls `CAMERA_UNUSED`, `CHECK_RESULT_OPEN_CLOSE` calls it on
  error, and the success path calls it explicitly. No leak here either.

So those two specific paths do not leak. **This clears two call sites, not the core** —
25 entry points use `CHECK_INIT`, and only these two were read. The unexplained thing is
simply how `pc->used` is non-zero at delivery time, and the remaining candidates are an
unbalanced increment elsewhere in pgphoto's use of the core, a vendor thread inside a long
guarded call, or two `Camera` objects where one is assumed. None can be distinguished from
the data collected so far; that needs enter/exit pairing on a registered build, not another
direct edit.

---

## 8. Reconciliation of the working tree (what was kept, what was reverted)

The experiments left `93a0b7d` plus a dirty diff in the tree. That state is **not**
release behaviour, and it contained one mechanism built on a premise hardware disproved.
Reconciliation:

### Removed

- **`STAGE2_CAPTURE_WAIT_CLAMP_MS` and `stage2_shim_wait_event`.** The clamp altered
  pgphoto's blocking wait to shorten how long the core holds `pc->used`. On hardware it
  delivered nothing, and shipping it would change pacing for an unproven benefit. Gone
  entirely; the reason is recorded in the source comment where it used to be.

### Kept, default-off, observation-only

- **`STAGE2_CAPTURE_DELIVERY_RETRY`** — retained as an opt-in diagnostic, default off.
  Its header comment now states the disproof explicitly and says it must never be
  described as a fix. The false premise ("the event thread releases `pc->used` between
  polls") was deleted from the comment rather than left in place with a caveat.
- **`STAGE2_NATIVE_GATE=0`** — retained as an attribution kill-switch, default on. Its
  comment now records what it proved (our gate is not the holder) instead of the
  pre-experiment expectation that claimed it *was*.
- **wait-event tracing** — the slot is restored to pure tracing (`stage2_trace_wait_event`).
  It passes the caller's `timeout_ms` through unmodified and emits nothing unless
  `STAGE2_CAPTURE_TRACE` is set. The `tid` field is kept because same-tid tracing is what
  ruled out the event-loop theory; `used_ms` was dropped since with no clamp it is just a
  duplicate of `requested_ms`.

### Test corrections (false premises removed, not just re-labelled)

- `container/test_stage2_capture_composition.c`: the assertions that *required* the clamp
  to shorten the wait (`last_wait_timeout == 100`) were replaced with the opposite
  invariant — tracing must pass `3000` through untouched, and a `-110` on a short poll
  must still be traced. The test now guards against re-introducing a behaviour change in
  a slot that is meant to be observation-only.
- `container/test_stage2_capture_delivery_retry.c`: already asserts default-off; kept.
- `container/test_stage2_native_admission.c`: **new** coverage added for the kill-switch —
  default-on, only the literal `"0"` disables it, disabling claims nothing, and releasing
  with nothing claimed is a no-op rather than state corruption.

### Verified release-safety

`grep` across `container/`, `scripts/` (excluding `container/test_*`) for
`STAGE2_CAPTURE_DELIVERY_RETRY`, `STAGE2_CAPTURE_WAIT_CLAMP_MS`, `STAGE2_NATIVE_GATE`,
`STAGE2_CAPTURE_TRACE` returns **nothing**. No build script, packaging step or launcher
enables any of them. A release build therefore runs with the gate on, no retry, no clamp,
and no tracing — identical behaviour to published v122 for these paths.

### Gate

Run recorded in `gate-transcript.txt` in this directory. See §9 for the result.

---

## 9. Final pre-build report

**Verdict: NOT READY TO BUILD.** No fix exists, and two prerequisites are unmet.

### What is settled

1. **Device state is clean.** Canonical v122 restored byte-for-byte (§1). No residual
   experimental binaries, no launcher drift, no env override files.
2. **The producer is identified and pinned.** `getImageToBuffer` at `0x100748`; it fails
   silently on the `gp_camera_folder_list_files` error branch (§6). pgphoto is not the
   regression — 33 bytes differ from v110, all in our own patch regions.
3. **The `-110` source is confirmed.** Core `CHECK_INIT`, non-blocking, present on
   `wait_for_event` / `folder_list_files` / `file_get`. Byte-identical core between
   working and broken builds.
4. **Our loader is not involved on published v122.** Slot table identical; no
   `delivery-retry` string in the shipped binary (§6).
5. **Vendor `waitCameraIdle` cannot be the holder.** It makes no core call at all — it
   polls a pgphoto-internal flag with `usleep(2000)` (§10). This is a static reading of
   the pinned decompilation, not a hardware result.
6. **The controls are located and their logs re-read correctly.** The working path never
   used `gp_filesystem_get_file`; that label is a vendor mislabel for
   `gp_camera_file_get` (§5, §6).
7. **`-110` persisted on an unrelated guarded call ~9 minutes after the failure.**
   `updateCameraViewFinder` returned `-110` at 14:32:42 (`logs/90-delivery-window.txt`). Our
   gate refuses with `-1` and its refusals never reach a gphoto caller; the only shim that
   synthesizes `-110` wraps preview, which was off — so this is a core `CHECK_INIT` refusal
   (§10). This is the strongest evidence for the stuck-counter reading and the weakest case
   for any transient-holder theory.

### What is NOT settled — the blocking unknown

**What leaves `camera->pc->used` non-zero at delivery time.** Without this there is no fix
to build. The retry and the clamp were both aimed at "the event loop releases it between
polls", which the vendor's own control flow refutes (§10). Two specific leak paths were
checked statically and cleared (`CR()`, `gp_camera_wait_for_event`) — that is two of 25
`CHECK_INIT` entry points, not the core (§7). The remaining candidates need a probe, not a
guess.

Also **not** settled: what leaves `pc->used` non-zero, and which guarded call the 14:35
`command 29` reads actually reached. Note that whether our admission gate is involved **is** now
settled — statically, in both settings of `STAGE2_NATIVE_GATE` — because the gate never calls into
libgphoto2 and `pc->used++` exists only inside `CHECK_INIT` (§10).

### Evidence gaps that must be closed before a candidate

1. **Clamp/retry raw transcripts were never persisted.** `/app/Clog.txt` rotated on the
   18:02 reboot. The `used_ms=100` line and the "200 refusals in ~1010 ms" figure exist
   only as prose in source comments; the committed comment records a *different*
   measurement (120 attempts / 11911 ms). Do not quote either number precisely.
2. **Experimental loader binaries are unrecoverable.** No hash, no artifact. Reproducible
   only from `experiment-source/93a0b7d+dirty.diff`.
3. **v122 is not in the identity registry.** `device-identity.py` exits 4 for
   `6.0.0.54.122`; `docs/component-identity.json` has one row (`6.0.0.54.117`, labelled
   `OBSERVED-NOT-PUBLISHED`). Per `docs/FWPKT-PROVENANCE-CONTRACT.md` this must be fixed
   before any candidate is declared ready.
4. **The post-install reboot on 2026-11-30 is unexplained**
   (`docs/evidence/rig-install-v122-20261130/SUMMARY.md`).

### Ordered next steps (no device writes)

1. Register v122 in `docs/component-identity.json` from the published artifact, so
   `device-identity.py` can certify it. Gate prerequisite.
2. Static: enumerate every call site into the core inside pgphoto (`gpmanager-addrs.txt`)
   to find guarded callers other than the event loop. This is offline and cheap. Start
   with `_find_widget_by_name` and the `command 29` helpers — both are already known to
   be missing from the decompiled set, and both sit on paths that returned `-110`.
3. Design a probe that finds the **unbalanced increment**, not "the holder": per-tid
   enter/exit counters on every `CHECK_INIT` entry point, so an increment with no
   matching decrement is visible at the moment it happens. Must ship as default-off
   tracing in a **registered FwPkt**, never hot-swapped again. The 14:32:42 viewfinder
   refusal is the control case — it is already known statically to be a core refusal,
   so the probe must show that call reaching libgphoto2 and being refused.
4. Re-capture one failing attempt with an **unfiltered** log window. The `boundary=`
   question (did the camlib get entered?) is currently unanswerable because every
   relevant log was grep-filtered and `logs/86-third-shot-window.txt` is empty.
5. Only then design a fix, add a regression test that would have caught it, and run
   `./tests/run_prerelease_gate.sh --build out/<candidate>/FwPkt` plus the live canary
   with the camera attached.

### Standing rule this handover enforces

Direct modification of `/app` on the head is research, not delivery. It produced no fix
today and left two unregistered binaries running on the device. Every future experiment
that changes runtime behaviour ships as a complete, registered, gated FwPkt candidate.

### Gate result (recorded)

`gate-transcript.txt` in this directory. `./tests/run_prerelease_gate.sh`:

```
=== Pre-release gate summary: 20 passed, 0 failed, 4 skipped ===
GATE: GREEN — OFFLINE-QUALIFIED only (no package/device gates ran).
```

Skips are prerequisite-driven and recorded, not silent: three libgphoto2 suites need
`--libgphoto2-src`, ARM emulation needs a candidate build directory. `git diff --check`
is clean. **GREEN here means the package invariants hold; it does not mean the device
was tested — no candidate was built and no live gate ran.**

---

## 10. CHECK_INIT is not owner-aware — and what the tid trace does NOT prove

Re-reading our own shipped core establishes one solid structural fact, and it also
forces a correction to an inference I recorded earlier in this same file. Both are
recorded here so neither is repeated as settled.

### Established: the guard has no thread identity

`CHECK_INIT` (`libgphoto2/gphoto2-camera.c:195-200`) guards on a plain counter:

```c
if ((c)->pc->used)
        return (GP_ERROR_CAMERA_BUSY);
(c)->pc->used++;
```

`pc->used` is an `unsigned char` with no owner field. Nothing in libgphoto2 records
*which* thread incremented it. Therefore **no trace that reports only the caller's tid
can identify the holder.** This is a property of the core, verified by reading it.

### Correction: the "same tid ⇒ self-reentrancy" inference was wrong

Earlier in this file (§7 discussion) and in `docs/issue-capture-delivery-camera-busy.md`
the observation "`wait_for_event` and `folder_list_files` were traced on the same tid
(1176)" was used to conclude self-reentrancy, on the reasoning that "a cross-thread
holder cannot produce a same-tid refusal." **That reasoning is invalid.** The tid in a
trace line is the tid of the thread making the *refused* call — the caller. It is not
the holder's tid. A holder on any other thread produces exactly the same log line, with
exactly the same caller tid. So same-tid tells us nothing about who holds `used`.

Worse, same-tid is the *expected* result anyway. From the pinned decompilation, the
event-loop thread calls `wait_and_handle_event` → on `GP_EVENT_FILE_ADDED` calls
`save_captured_file` → `getImageToBuffer` → `folder_list_files`. Those are sequential
calls on one thread; seeing one tid across them is normal control flow, not evidence of
reentrancy.

And the decompilation actively argues *against* self-reentrancy via the two obvious
outer calls: `gp_camera_wait_for_event` returns (running `CAMERA_UNUSED`) before
`save_captured_file` runs, and in `capture_generic` `gp_camera_capture` (`:1769`) also
returns before `save_captured_file` (`:1808`). So on both paths the outer guard is
closed by the time delivery happens. There is no open outer guarded call to re-enter.

### What the evidence actually supports

Persisted, quotable facts (these are in `logs/` or `FINDINGS.md`):

- one capture produced `get file to buffer 0 ms` and `captureImage ret -110`, with no
  `getImageToBuffer[...]` line at all (`logs/89-download-timings.txt`,
  `logs/90-delivery-window.txt`, `logs/87-files-on-camera.txt`);
- the camera did create the file (`captureImageEvent:0 Path:K1II8859.JPG`) and nothing
  reached the head;
- preview was already off when `-110` occurred, so preview contention is excluded
  (`FINDINGS.md` §15);
- admission-gate refusals correlate in time with both capture attempts (2 at `t=14:23`,
  2 at `t=14:35`) (`FINDINGS.md` §15, `logs/88-refusal-rate.txt`).

Prose-only claims from the direct experiments — **no persisted transcript**, recorded
here so they are not mistaken for measured evidence:

- "120 attempts / 11911 ms, every attempt refused in <1 ms" — exists only as a comment
  written during the session; the raw trace was never saved and `/app/Clog.txt` rotated.
- "with `STAGE2_NATIVE_GATE=0` there were zero `admission refused` lines and delivery
  still failed" — likewise unpersisted. **This claim is no longer load-bearing:** the gate is now
  shown statically incapable of producing a gphoto `-110` (see §10 "strongest persisted evidence").
  Keep it as colour, not as an attribution result.
- tid 1176 appearing on both traces — unpersisted, and as shown above it carries no
  information about the holder regardless.

What the persisted facts support: something held `pc->used` non-zero at delivery time,
and the refusal was instant. The leading hypothesis is a counter that never decremented,
after which every guarded entry point returns `-110` instantly for the life of the
process. That is also why both mitigations were doomed: neither sleeping nor shortening a
wait can decrement a counter someone else failed to decrement.

### The strongest persisted evidence (found while re-reading `logs/90-delivery-window.txt`)

That log spans 14:23:56 → 14:35:19 and contains `-110` on operations unrelated to capture
or download:

```text
[14:23:56:889] captureImage[1579]:              captureImage ret -110
[14:32:42:640] updateCameraViewFinder[3625]:    updateViewFinder enable:0 ret:-110   <- 8m46s later
[14:35:19:446] current_shutter[1724]:           get_current_shutter 22 -110
[14:35:19:446] deal_camera_control_handler[2856]: command 29 info shutterspeed ret -110
[14:35:19:447] deal_camera_control_handler[2856]: command 29 info imageformat  ret -110
[14:35:19:447] deal_camera_control_handler[2856]: command 29 info imagequality ret -110
```

The viewfinder line is attributable, and the attribution is **static** — it does not rest on any
unpersisted run:

- `pc->used++` appears exactly once in libgphoto2 (`libgphoto2/gphoto2-camera.c:199`, inside
  `CHECK_INIT`); the matching decrement appears exactly once (`:47`, `CAMERA_UNUSED`). Nothing
  outside the core's guarded entry points can set the counter.
- our gate never calls the core: `container/stage2_policy.c` has no `gp_*` call, and
  `native_wait_camera_idle` → `native_claim_from` → `stage2_camera_claim` touches only shim
  atomics and the legacy busy word. Its refusals return `-1` to pgphoto's native `waitCameraIdle`,
  never a gphoto code — so **the gate cannot produce a `-110` in either setting of
  `STAGE2_NATIVE_GATE`.**
- that is *not* the same as "no shim can". Three shims synthesize `-110` themselves:
  `stage2_shim_gp_camera_capture_preview` (`:771`), `stage2_shim_gp_camera_init` (`:1158`), and
  `stage2_shim_gp_camera_get_single_config` via `stage2_reject_empty_choice_widget` (`:1646`,
  called at `:1742`). Attribution must therefore be done per call site, not globally.
- for this path it still resolves cleanly: `updateCameraViewFinder` reaches the core through
  `gp_camera_get_config` (via `_find_widget_by_name`), `gp_camera_set_single_config`, or
  `gp_camera_set_config`. None of those three is wrapped by a shim that can synthesize `-110`
  (`set_config`'s wrapper passes the core's code through), and it never calls preview or init
  (occurrences of `gp_camera_capture_preview` in its decompiled body: **0**).

`updateCameraViewFinder` (`per-function/updateCameraViewFinder_102c8c.c`) makes guarded
config calls at `:79,82` (`gp_camera_set_single_config` / `gp_camera_set_config`) and logs its
own `ret` at `:94`; `_find_widget_by_name` at `:60` is not in the decompiled set and may add
`gp_camera_get_config`. Which one refused cannot be pinned, but every candidate is a
`CHECK_INIT` entry point and none routes through the preview shim — so it is a core refusal
either way. The attribution does not depend on preview state at all: `updateCameraViewFinder`
never calls `gp_camera_capture_preview` (occurrences in its decompiled body: **0**), so the
preview shim cannot be its source under any setting. An unrelated config operation, nine
minutes later, refused instantly by the same guard. A transient holder would have released
by then.

The three `command 29` lines are **not** attributed: `deal_camera_control_handler`
(`per-function/deal_camera_control_handler_1004e0.c`) makes no direct `gp_camera_*` call in its
own body and dispatches to helpers that are not in the decompiled set. Suggestive, unproven.

**Withdrawn claim:** an earlier draft of `docs/issue-capture-delivery-camera-busy.md` asserted
that the third attempt showed "no `boundary=` lines at all" and therefore never entered our
camlib. That is a **capture artifact**: `logs/86-third-shot-window.txt` is empty (111 bytes,
header only) and `logs/87-files-on-camera.txt` / `logs/90-delivery-window.txt` were captured
through grep filters that exclude `[pentax]` lines. Absence there proves nothing. Settling it
requires an unfiltered window around a failing attempt.

This does not require a leak in the two paths §7 statically cleared (`CR()` and
`gp_camera_wait_for_event`, both balanced). It requires an unbalanced increment somewhere,
and no instrumentation has yet located it. The tid data collected so far cannot answer
that question; only enter/exit pairing can.

### Vendor call graph (unchanged, from the pinned decompilation)

| function | vaddr | guarded core calls it makes |
|---|---|---|
| `wait_and_handle_event` | `0xfa60c` | `gp_camera_wait_for_event` (`:1491`) |
| `save_captured_file` | `0xfa1c0` | called from `wait_and_handle_event` on `GP_EVENT_FILE_ADDED` (`:1514`) and from `capture_generic` (`:1808`) |
| `captureNewFile` | `0xfa008` | invokes the app callback at offset `0xaac` — this is what logs `captureImageEvent[1339]` and sends IPC code 264 |
| `getImageToBuffer` | `0x100748` | `gp_camera_folder_list_files`, then `gp_camera_file_get` |
| vendor `waitCameraIdle` | `0xfd32c` | **no core calls at all** — it polls a struct field at offset `0xab0` with `usleep(2000)` |

Two consequences worth stating explicitly:

1. **Vendor `waitCameraIdle` is not a gphoto call.** It spins on a pgphoto-internal flag
   (`+0xab0`) every 2 ms (`per-function/waitCameraIdle_fd32c.c`). Our loader's
   `native_wait_camera_idle` gate wraps the *concept*, but the vendor function itself
   never touches the core, so it cannot be the holder of `pc->used`. This is a static
   reading of the decompilation, not a hardware result.
2. **Both obvious outer guards are closed before delivery runs.** `gp_camera_wait_for_event`
   returns (running `CAMERA_UNUSED`) before `save_captured_file`; in `capture_generic`,
   `gp_camera_capture` returns before `save_captured_file`. So the straightforward
   "the event loop holds it while the download runs" story is refuted by the vendor's own
   control flow, and so is self-reentrancy through those two calls.

**Proven:** the guard cannot attribute a refusal to any thread, so no tid-only evidence
can name the holder; and the two candidate outer guarded calls are provably closed at
delivery time.

**Not proven — still the blocking unknown:** why `pc->used` is non-zero when delivery
runs. Leading hypothesis is an unbalanced increment leaving it stuck, which would make
every guarded call fail instantly for the life of the process. Locating it needs
enter/exit pairing on the guarded symbols (increment/decrement counts per tid, not just
the caller's tid), shipped default-off in a registered build. One probe answers it.

**Consequence for fix design:** sleeping and retrying cannot help, because the problem is
a counter that never decrements — not a timing gap. That is the real reason both
experiments failed, and it is independent of the reentrancy question. Any fix must either
find and correct the unbalanced increment, or make the guard owner-aware. The latter is a
core change and must be argued on its own merits, not assumed safe.
