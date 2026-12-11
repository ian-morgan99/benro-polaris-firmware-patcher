# Write-cost attribution + K-3 III hub state (2026-12-11)

Two questions were open from `performance-where-time-goes-20261211.md`:

1. Is the ~530 ms per-write cost in pgphoto, in our camlib, or in the camera?
2. Why does the K-3 III not enumerate on the head?

## 1. The 530 ms is ours — specifically, a conditions poll after every write

Direct `gphoto2 --set-config exposurecompensation=0` against a K-1 II on the PC (host driver
at the v129 pin, `ldd` verified), with `--debug` timestamps:

```
1.810027  Sending PTP_OC 0x1016 (Set device property value) (0x5010) request...
1.810102  Reading PTP_OC 0x1016 response...          <- SET itself: ~0.1 ms
2.040779  Sending PTP_OC 0x900f (GetAllConditions)   <- verification poll starts 230 ms later
2.134227  Reading PTP_OC 0x900f response...          <- conditions read: ~93 ms
2.134265  _pentax_verify_rational_in_conditions: attempt 1: expected=0/10, conditions=0/10
2.134676  Sending PTP_OC 0x9001 (vendor enable)      <- then a ~690 ms gap before close
2.821540  Sending PTP_OC 0x1003 (Close session)
```

So the SET operation itself is sub-millisecond. The cost is the **post-write verification**:
our camlib polls `GetAllConditions` (0x900f) to confirm the value landed, and that poll plus
the surrounding waits account for the ~530 ms seen through pgphoto. The 230 ms gap between
the SET response and the conditions poll, and the ~690 ms after it, are waits in our code —
not camera time.

This is the IT2-faithful verification the Pentax work deliberately implements (a `0x2001`
response proves acknowledgement, not application; see `AGENTS.md` in the driver repo). So it
is **correctness we chose**, not an accident — but it is ours, it is per-write, and it is
serialised. That is the answer to "how about value setting": reads are 3–57 ms, writes are
~530 ms because we verify each one.

Options, in order of safety:

| option | effect | risk |
| --- | --- | --- |
| Keep as-is | correct, ~530 ms/write | none |
| Reduce the post-write wait before polling conditions | saves most of the 230 ms gap | verification may read a stale conditions value and report failure spuriously — the exact failure IT2's polling exists to avoid |
| Skip verification for writes where the caller will read back anyway | saves ~300 ms/write | loses the "did it actually apply" guarantee for fire-and-forget callers |
| Batch: one conditions poll after N writes | amortises | changes semantics for callers that need per-write confirmation |

None of these should be taken without measuring how much of the 230 ms gap is load-bearing.
The gap is the next thing to instrument, in the driver repo, with the K-1 II on the PC.

Note the full direct-CLI write took 2.84 s wall clock, of which ~1.54 s is session open +
vendor enable (`0x9001` at 0.023 s → response at 1.558 s). That is per-invocation overhead
and does not apply through pgphoto's resident session, which is why the head sees 530 ms
rather than 2.8 s.

## 2. K-3 III on the head: not enumerating, and this is a known lane (#70)

State observed 2026-12-11: hub `1a40:0101` present at `1-1`, **no device at `1-1.2`**, all
four hub ports report `connect=unknown`, hub runtime-suspended, no `0189` anywhere in sysfs,
`286` returns `manufacturer:none;state:0`.

Against the record, this is **not new**:

* The K-3 III **has** enumerated and captured on Polaris historically — `o-v9p` (2026-09-16):
  `25fb:0189`, preview delivered, 10 captures correlated 264/773, `SP_0051.dng` published.
* It has **always** appeared on Bus 001 behind the hub at `1-1.2` (`25fb:0189` ×41 in the
  collected evidence). Direct USB-C has never enumerated any camera in this project's evidence.
* Issue **#70** tracks exactly this: "hub (2109:2211) flapping at xHCI level; L0 enumeration on
  hub path 1-1.2 unproven under v121". The 2026-12-07 evidence
  (`k3iii-hub-l0-pre-v128-20261207-010217`) shows the K-1 II at `1-1.2` under v127 — so the hub
  path itself works; the K-3 III specifically is not presenting on it right now.
* Runtime PM was already ruled out as the hiding mechanism (forcing `power/control=on`
  produced zero new devices), and port power is **unobservable** on this kernel — no `port*`
  directories, empty `/sys/class/regulator`. So "no VBUS" must not be claimed.

What changed today: the operator tried a different cable, with no enumeration. That rules out
that one cable. It does not distinguish between hub port, hub power, camera USB mode, or
camera-side state — and per `CURRENT-STATE.md`, the ordered procedure in #70 (verify identity →
camera-ready detection → full config tree → one write/read-back/restore → AF → preview →
two captures → only then hotplug) is the agreed path once it enumerates.

**Not done:** re-litigating L0 from scratch. The next useful step is the #70 procedure with the
camera on hub path `1-1.2`, powered, in PTP mode — and if it still does not enumerate, that is
a hub/power hardware finding to record against #70, not a firmware regression.

## What this means for the reader default

The persistent reader is default-on and hardware-qualified on the **K-1 II only**. The K-3 III
remains unqualified on the head at this pin, for the L0 reason above — not because of the
reader. That distinction matters and is recorded here so the reader is not blamed for a hub
enumeration problem that predates it.
