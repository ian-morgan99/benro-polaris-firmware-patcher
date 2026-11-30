# Morning run result ledger

Run ID: `____________________________`  
Operator: `___________________________`  
Start/end: `__________________________`  
Polaris SSID/BSSID: `_________________`  
Installed `FwVer`: `__________________`  
Installed packet registry ID: `________`  
Installed packet SHA-256: `____________`  
Patcher SHA: `_________________________`  
libgphoto2 SHA: `_____________________`  

Use one row per test. A row is not a PASS unless its evidence path is filled in
and the relevant identity is exact.

| ID | camera/path | operation | result | first divergence / reason | evidence path |
|---|---|---|---|---|---|
| A0 | K-3 III / direct PC | exact model, PID `0189`, summary |  |  |  |
| A1 | K-3 III / direct PC | preview and stability |  |  |  |
| A2 | K-3 III / direct PC | settings round-trip |  |  |  |
| A3 | K-3 III / direct PC | supervised AF/live view |  |  |  |
| A5 | K-3 III / direct PC | normal capture lifecycle |  |  |  |
| A0 | K-1 II / direct PC | exact model, PID `0183`, summary |  |  |  |
| A1 | K-1 II / direct PC | preview and stability |  |  |  |
| A2 | K-1 II / direct PC | settings round-trip |  |  |  |
| A3 | K-1 II / direct PC | supervised AF/live view |  |  |  |
| A5 | K-1 II / direct PC | normal capture lifecycle |  |  |  |
| A0 | K-01 / direct PC | `0130` MSC/SCSI or `0131` PTP identity |  |  |  |
| A4 | K-01 / direct PC | applicable SCSI/PTP controls |  |  |  |
| A5 | K-01 / direct PC | capture, only if supported |  |  |  |
| B0 | installed Polaris | runtime/package readiness |  |  |  |
| B1 | K-3 III / Polaris | probe, shutter list, canary |  |  |  |
| B1 | K-3 III / Polaris | supervised AF/live view |  |  |  |
| B2 | K-1 II / Polaris | bounded qualification round |  |  |  |
| B3 | K-01 / Polaris | transport decision/readiness |  |  |  |
| C1 | passing camera / OpenPolaris | consumer discovery/capture |  |  |  |

## Per-camera identity

| camera | USB ID | transport | serial | card/lens | dial/mode | source/package identity |
|---|---|---|---|---|---|---|
| K-3 III |  |  |  |  |  |  |
| K-1 II |  |  |  |  |  |  |
| K-01 |  |  |  |  |  |  |

## Failure record

For every FAIL, BLOCKED, NOT APPLICABLE, or UNVERIFIED row, complete this
record before retrying:

```text
Test ID:
Camera / USB ID / transport:
Layer:
Exact source SHA:
Exact package or installed FwVer:
Command:
Return code:
First lower-level operation that diverged:
Mlog/Clog lines or host trace:
New output filename/hash, if any:
Physical observation:
Recovery action:
Evidence path:
Issue/repository routing:
```

## End-of-run checklist

- [ ] Raw direct-PC transcripts and exact build/source SHA saved.
- [ ] Polaris identity triple-check and runtime maps/hashes saved.
- [ ] Mlog and Clog pre/post slices saved.
- [ ] Every capture has lifecycle, new attributable file, and ready-state proof.
- [ ] AF claims include physical movement or are marked unverified.
- [ ] K-01 MSC/SCSI and PTP results are not conflated.
- [ ] First divergence has been assigned to libgphoto2, patcher/runtime, or
      OpenPolaris.
- [ ] No firmware was flashed and no `/app` file was changed during this run.
- [ ] Only after review: update the canonical GitHub issue and qualification
      documents.
