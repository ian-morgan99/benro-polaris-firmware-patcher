# Polaris camera support runbook

Planned run: 2026-12-01, with the PC and Polaris physically available.

This is a controlled evidence run, not a release or firmware-install run. It
does not authorise flashing, direct writes under `/app`, source changes, or
cleanup of any workspace. The morning run must establish the exact camera,
exact source/package identities, and the first failing layer before any support
claim is made.

## Pass boundaries

Use the three evidence layers separately:

1. **Layer A — direct PC:** exact libgphoto2 source and a directly attached
   camera.
2. **Layer B — Polaris:** the currently installed, identified package and its
   live pgphoto/Stage-2 path.
3. **Layer C — OpenPolaris:** the consumer application using a passing Layer-B
   capability.

The first divergent operation owns the defect. A return code, a shutter event,
or a file appearing by itself is not a complete pass. A capture pass needs an
attributable lifecycle, an attributable output file, and a clean return to the
ready state. Autofocus needs visible lens movement or equivalent physical
confirmation; a successful command return alone is not an AF pass.

Do not build or flash from the dirty patcher checkout. Do not use the K-1 II
qualification round as a blanket K-3 III test. K-01 USB mass-storage/SCSI is a
separate path from PTP and must be reported separately.

## Evidence setup

Create one dated evidence directory before starting. Keep the raw command
transcripts, JSON results, camera model/PID, exact Git SHAs, installed firmware
identity, and filenames together. Suggested shell variables:

```sh
export RUN_ID="polaris-morning-$(date +%Y%m%d-%H%M%S)"
export EVIDENCE="/tmp/$RUN_ID"
mkdir -p "$EVIDENCE"/{identity,layer-a,layer-b,layer-c,logs}
```

At the end, copy the complete evidence directory into this run's evidence
folder, without replacing existing files:

```text
docs/evidence/polaris-morning-camera-run-20261201/<RUN_ID>/
```

## Phase 0 — identity and safety gate

Stop if any identity check is ambiguous.

1. Physically confirm the Polaris is powered and note camera, lens, battery,
   card, USB lead, and dial state. The operator must approve every shutter,
   focus, reset, and file-writing step.
2. Start the documented Polaris keepalive before the first device command. If
   the target is not advertising, record that a physical power cycle is needed;
   do not improvise a host-side wake.
3. Verify all three identity signals:

   ```sh
   nmcli -f IN-USE,SSID,BSSID,DEVICE dev wifi | grep -i '48:E7:DA'
   ip route get 192.168.0.1
   ssh root@192.168.0.1 'cat /app/FwVer'
   ```

   `192.168.0.1` may be the home router. A web response or ping is not
   sufficient.
4. Record `/app/FwVer`, device uptime, active process/listeners, and the
   installed release receipt. Resolve the v121 contradiction before testing:
   the registry says v121 is not installed, while uncommitted v121 notes report
   a rig run.
5. Confirm the exact restore packet for the actually installed release exists,
   and record its SHA-256 before considering any install. No install is
   planned for this run; this is a reversibility check.
6. Pull read-only `Mlog.txt` and `Clog.txt` before testing, then again after
   each layer that touches Polaris. Record the time window and camera state.

Also record, without changing the device:

```sh
ssh root@192.168.0.1 'ps | grep -E "[p]gphoto|[g]photo"; ss -ltnp; \
  md5sum /app/lib/stage2/libgphoto2.so.6 /app/lib/libgphoto2.so.6 \
  /app/lib/stage2/libgphoto2_port.so.12 /app/lib/libgphoto2_port.so.12'
```

Capture the pgphoto PID's `/proc/<pid>/maps` and `/proc/<pid>/environ` as
read-only evidence. The two core copies must match and the maps must show which
copy is actually loaded.

## Phase 1 — Layer A, direct PC tests

Use the clean canonical libgphoto2 `main` at `089ae66c7` unless a new exact
source SHA is deliberately selected and recorded. Use a fresh isolated build
prefix with `ptp2`, `pentax`, `directory`, `disk`, `libusb1`, and `usbscsi`.
Run the host-check script from the libgphoto2 runbook, kill any GVFS claimant,
and derive USB devices afresh for each camera. Do not reuse a stale device node
or stale session.

Run each camera as a separate session, saving the full command output.

### A0 — identification and read-only readiness

- **K-3 III:** expected USB ID `25fb:0189`; verify exact model, serial if
  exposed, firmware if exposed, and a non-mutating summary.
- **K-1 II:** expected PTP ID `25fb:0183`; verify exact model and summary. If
  `25fb:0182` appears, it is MSC and is a hard stop for the PTP test; record it
  as a transport/path result, not a driver recognition failure.
- **K-01:** expected `25fb:0130` for MSC/SCSI or `25fb:0131` for PTP. For
  `0130`, record `/dev/sgN`, exact `Pentax K01`, and the `usbscsi:/dev/sgN`
  transport. Do not classify an MSC-only K-01 as a ptp2 failure.

### A1 — safe preview and stability

Run one safe preview/read operation, then five only if the first is clean and
the operator confirms the camera remains responsive. Record preview size,
latency, errors, and whether the next summary still works. Skip for K-01 if the
active path has no preview operation.

### A2 — settings read/write/readback

For K-3 III and K-1 II, change one safe setting at a time, read it back, restore
the original value, and start a fresh session. Record the actual live readback,
not only the requested value. Do not infer shooting mode or Bulb from a choice
index; use the label/value returned by the camera.

For K-01, record the read-only SCSI control surface separately. The existing
K-01 surface is small and must not be compared to the K-3 III PTP widget set.

### A3 — supervised focus/live-view test

Only for K-3 III and K-1 II, with the operator watching the lens and live view:

1. establish live view and record a fresh frame;
2. issue one focus-direction command;
3. record visible lens movement or a clearly attributable focus result;
4. stop live view and prove the camera returns to ready;
5. save the command trace and any AF-specific log lines.

If there is no physical movement, mark AF **not proven** even when the command
returns zero. Do not repeat focus commands blindly.

### A4 — K-01 transport test

For `0130`, run only the documented SCSI/MSC summary and safe control checks.
Record whether this is a usable K-01 path and exactly which operations are
unsupported. Do not use K-1 II or K-3 III PTP acceptance criteria for this card.

### A5 — supervised normal capture

Capture is last, and only after the camera has passed its read-only checks. The
operator must confirm card, destination, shutter safety, and permission to
write. Record:

- pre-capture identity and settings;
- command and return code;
- camera lifecycle/state events;
- exact output path, size, timestamp, and hash;
- whether the output is attributable to this shot rather than a stale file;
- post-capture summary and a fresh-session check.

Use no Bulb or long exposure in the first pass. Bulb is a separate, explicitly
supervised test and must include cancellation/recovery evidence.

### A6 — direct-PC recovery

End each camera session by closing the client, reconnecting once, and proving a
read-only summary still works. Record any USB claim, stale session, or recovery
requirement before moving to Polaris.

## Phase 2 — Layer B, Polaris tests

Do not run a Polaris camera test until Phase 0 has a verified installed identity
and the PC test has established the relevant camera transport.

### B0 — Polaris runtime readiness

Run the probe/config gate and record the exact installed software identity,
pgphoto PID, maps, environment, loaded core/port hashes, camera PID, and current
Mlog/Clog tail. Use one camera owner and one listener only. Stop if a second
gphoto2 client or a stale listener is present.

### B1 — K-3 III canary and focus

Use the generic canary tools, not the K-1-specific qualification round:

```sh
python3 scripts/canary-probe.py --host 192.168.0.1 --probe \
  --result-json "$EVIDENCE/layer-b/k3-probe.json"
python3 scripts/canary-probe.py --host 192.168.0.1 --list-shutters \
  --result-json "$EVIDENCE/layer-b/k3-shutters.json"
```

After operator approval, run one bounded normal shot with the expected-file
count and installed software identity supplied. Save the result JSON and the
full log. The expected file must be new, attributable, and followed by a
ready-state check. Do not treat a capturetarget readback as authoritative until
the actual output path and lifecycle agree.

For AF, establish live view, issue one bounded command, obtain a fresh frame,
and stop live view. The operator records whether the physical lens moved. A
zero return without that observation is **not proven**.

### B2 — K-1 II qualification

Run the existing bounded qualification round for the K-1 II, first without
Bulb. Use the documented operator-presence gate before any capture. Run Bulb
only as a separate supervised phase. Preserve the tool's result classification:
`PASS`, `BLOCKED`, `UNKNOWN`, and
`CODE_COMPLETE_UNVERIFIED` must not be collapsed into one another.

The K-1 II AF result needs the same physical movement evidence as the K-3 III;
the recent operator-reported v121 AF pass is useful but is not independently
verified until the installed identity and logs are captured.

### B3 — K-01 transport decision

If the Polaris sees K-01 as `0130` MSC/SCSI, record that pgphoto's PTP path is
not the applicable support path. Do not keep retrying PTP commands or label
this a generic Pentax recognition failure. If `0131` PTP is present, run the
generic recognition/readiness probe and document the exact divergence from the
direct PC result. No K-01 Polaris capture is a pass until the output path and
full lifecycle are demonstrated.

## Phase 3 — Layer C, consumer check

Run OpenPolaris only after the relevant Layer-B test passes. Use one short,
read-only discovery/settings check, then one operator-approved capture if the
camera's Layer-B capture already passed. Record the first consumer operation
that diverges and route the issue to OpenPolaris only when Layers A and B pass.

## Stop and recovery rules

Stop the run and preserve evidence if any of these occur:

- the Wi-Fi identity is the home router or the installed firmware identity is
  unavailable;
- a firmware install or direct `/app` mutation appears necessary;
- a second gphoto2 owner, stale listener, or unknown process is present;
- the camera becomes unresponsive, the lens does not stop, or a shot does not
  return to ready;
- a file appears without a matching lifecycle event;
- the same operation is about to be retried without saving the first failure.

If the Polaris radio disappears, record the terminal keepalive phase and stop.
Physical power-cycle or reconnect actions are operator actions, not remote
workarounds. Do not reboot the device merely to make a test look clean.

## Final disposition

For each camera, issue, and layer, record one of:

```text
PASS — exact source/package/runtime identity and complete evidence attached
FAIL — operation and first divergence captured
BLOCKED — required physical or environmental prerequisite unavailable
NOT APPLICABLE — transport/path does not support this operation
UNVERIFIED — partial evidence only; not a support claim
```

Copy the result ledger, raw transcripts, Mlog/Clog slices, JSON results, and
hashes into this run's evidence directory. Only then update issue records or
qualification documents.
