# K-3 III Polaris qualification evidence — 2026-12-02

## Result

Not qualified. The bounded qualification run was interrupted before capture while
the operator changed back to the K-1 II. The readable logs are preserved and show
two independent blockers in the Polaris lane: a live-view frame timeout that poisons
the session generation, and a camera-admission owner held far beyond its 500 ms
budget. No K-3 III image capture was issued in this round.

This is evidence for investigation, not a claim that the K-3 III controls themselves
are unsupported. The operator observed ISO, white balance, aperture and shutter
setting successfully; exposure compensation had no values in its published list.

## Device and evidence identity

- Device firmware: `6.0.0.54.124;date:2026.12.02;`
- Camera USB identity: `25fb:0189`, bus path `1-1.2`, interface `1-1.2:1.0`
- Camera model reported by the runtime: `pentax k-3 mark iii`
- Layer report: `PASS=7 FAIL=0 UNKNOWN=1`, overall `incomplete` because no code-286 snapshot was published
- Full readable evidence archive: `/tmp/k3iii-polaris-qualification-20261202/k3iii-polaris-evidence-20261202.tar.gz`
- Archive SHA-256: `5161f4c4cdcb031c63cee8bc7a0ebddd280eb5d7b1da74e42cd2e97695cf6d17`

The first documented log pull hit an SD-card read error in
`/app/sd/system/log/Mlog_000026.log` (`tar: read error: Input/output error`).
That one file is excluded from the salvage archive; all other selected rotated
Mlog/Clog files, current Mlog, identity, process maps and the layer report were
captured. The current Clog was empty at collection time.

## Controls and published configuration

The runtime published non-empty writable lists for ISO, shutter, aperture and white
balance. Exposure compensation was different:

```text
267 exposure compensation: RD:1;V:0;R:;
```

Thus EV is published read-only with an empty enumeration. It should not be exposed
as a selectable writable control by a client. The empty list is confirmed in Clog,
not inferred from a failed automated write.

Operator observations during the same session:

- ISO: settable
- White balance: settable
- Aperture: settable
- Shutter: settable after live-view failure
- EV: list empty
- Live-view: crashed after a few seconds

The automated qualification script used placeholder probes and ran after the
session had degraded. Its ISO/EV failures are therefore not capability verdicts.

## Live-view and session evidence

The log contains two successful preview starts and frames followed by two terminal
frame failures:

```text
start-PC-LV returned 0x2001
get-frame returned 0x2001 (67951 bytes, 20 ms)
get-frame returned 0x02ff (0 bytes, 1 attempts, 20015 ms)
restore-after-frame returned 0x2001
[stage2] preview: I/O / no-device error (ret=-7) -- marking session generation unhealthy
```

The camera remained present and initialized in the recorded camera-state lines; no
USB removal was logged. The evidence supports a timed-out preview transaction that
poisons the session generation, not a proven physical USB disconnect.

## Admission/ownership evidence

Clog records 77 `camera admission refused` lines. The first owner held the camera
for over 12 seconds while the configured budget was 500 ms. During the qualification
run a later owner remained held for approximately 88 seconds, and subsequent
control/preview requests were refused with `-2110`.

This is sufficient to explain the automated control failures after live-view became
unhealthy. The owner-release path and the handling of the terminal preview error
need investigation together; changing control enumerations alone will not address
the observed refusal storm.

## Loaded stack

The process maps show Stage-2 core/port libraries loaded from `/app/lib/stage2`,
with the on-disk camlib and iolib resolution paths:

```text
/app/lib/stage2/libgphoto2.so.6
/app/lib/stage2/libgphoto2_port.so.12
/app/lib/libgphoto2/2.5.27.1/ptp2.so
/app/lib/libgphoto2_port/0.12.0/usb1.so
```

This records the active runtime paths; it does not by itself identify which layer
owns the admission or preview defect.

## Qualification procedure status

- The K-3 III native-round helper was not run: its preflight requires the older
  v114/no-Pentax-body setup and correctly refused this v124 device.
- The generic qualification round reached control probing but was stopped with
  Ctrl-C during WBS-04.4b readback when the operator needed to swap bodies.
- No capture step was reached; no shutter was issued by this qualification script.
- The pre-test layer report found the K-3 III enumerated, pgphoto running, one USB
  file descriptor, and one client connection to port 8080.

## Routing

- Preview timeout, session-generation poisoning and admission-owner lifetime:
  issue #147 (canonical preview/workload investigation).
- K-3 III control publication, including the empty EV/menu-array behavior:
  issue #388 (K-3 III direct-PC sweep and resolution plan).

The archive and this summary are local evidence until committed; the issue comments
record the evidence hash and conclusions because the repository index was read-only
when registration was attempted.

