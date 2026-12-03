# AF iteration sweep — 2026-12-03

Device: Pentax K-1 Mark II (`25fb:0183`), head `FwVer:6.0.0.54.124`,
`build_id=astro-v124-all-driver-fixes-20261202`,
shipped camlib `git_commit=a4d4ce0e433ed9d55cc743c515b69087ebc86a47`.

## What was run

`scripts/af-iteration-harness.py --iterations 40` (`af-iterations-20261203/`) and a
15-iteration variant with live preview switched on (`af-preview-active-20261203/`).

Each iteration opens a fresh 9090 session and issues three legs:

1. opcode 262 `mod:0;f:0;` — AF enable (the thing under test)
2. opcode 268 — shutter-list read, the control leg
3. opcode 262 `mod:0;f:0;` — a second AF attempt in the same session

Clog and Mlog are snapshotted whole before and after each iteration and diffed.

## Result

| | iterations | AF verdict | control read |
|---|---|---|---|
| idle | 40 | `ret:-1` on every attempt (59 attempts) | `ret:0`, 56 shutter options |
| preview active | 15 | `ret:-1` on every attempt | `ret:0` |

AF fails 100% of the time. The control read succeeds 100% of the time **in the same
session**, so the socket, pgphoto and the body are all healthy — the failure is
specific to the AF path.

AF attempt duration was `2.031s`–`2.093s` across all 59 attempts (n=59).

## Two corrections made to the harness while building it

**The control leg was originally opcode 262 `mod:1` (manual focus).** Reading
`updateCameraManualFocus_1032fc.c` shows that call issues
`ptp_pentax_focus_control` with a fixed amount and direction — one real lens
movement per call. Running that 40+ times unattended racks the lens hundreds of
times. Replaced with opcode 268, a pure property read that touches no optics.

**Log capture originally used byte offsets (`tail -c +N`).** `/app/Clog.txt` is
truncated by the daemon itself: size went from 151496 to 0 at 02:45:09 with no
rotated sibling left behind. A `tail -c +N` against a truncated file returns
nothing, so every AF line in the window is silently lost and the harness reports an
empty delta that reads like "the camera said nothing". Replaced with whole-file
snapshots plus explicit truncation detection
(`clog_truncated_during_iteration`).

**The first analyzer pass reported zero AF attempts on a bundle containing 59.**
Clog lines are colourised — `ESC[m[03:02:50:410 ESC[1;32mINFOESC[m-]:...` — so every
literal match string and the timestamp regex missed. `analyze-af-iterations.py`
strips ANSI escapes first. A scorer that finds nothing and reports a clean pass is
the worst possible failure mode for this kind of tool.

## What the logs cannot say, and why

No line naming any Pentax AF reason appears in any delta. That is not evidence AF
was never attempted — it is an observability gap:

- pgphoto installs a `gp_context_status` callback that feeds Clog and **never
  installs a `gp_context_error` callback**.
- Every diagnostic in `_put_Pentax_AutofocusDrive` used `gp_context_error`.
- The manual-focus path reports through `gp_context_status`, which is why it is
  visible: "Pentax manual focus drive" appears 170 times in
  `../k1ii-overnight-20261126/sanitized/Clog_000034.log`, 262 in `Clog_000035.log`,
  and 28 in `../benro-connect-crash-20261010/raw/Clog_000276.txt`. "Pentax autofocus
  drive" appears **zero** times in all three.

Fixed in libgphoto2 commit `94454959a`: AF failure points now mirror into
`gp_context_status`, and the conditions text widget carries `af-mode=%u` (the field
was already parsed at offset 196 but never surfaced). No return value or control
flow changed.

## Narrowing the cause from code, pending the new logs

`GP_ERROR` is `-1`. pgphoto's `updateCameraAutoFocus` returns
`gp_camera_set_config`'s value verbatim, and the ptp2 tree walk propagates a
putfunc error (`if (ret != GP_OK) return ret;`), so AF's own code does reach
pgphoto. Of AF's return paths, only two can produce exactly `-1`:

- `_pentax_readiness_preflight` → `translate_ptp_result` on a failed
  `GetAllConditions`
- `_put_Pentax_AutofocusDrive` → `translate_ptp_result` on a failed Pentax
  `InitiateCapture`

`translate_ptp_result` returns `GP_ERROR` for responses it does not map. The other
paths return distinct values that would have shown up as `-6`, `-10`, `-52` etc.,
not `-1`. So the failure is a PTP transaction returning an unmapped response code,
and the ~2.03s duration points at `InitiateCapture` rather than the af-mode gate
(returns immediately) or the settle loop (returns `-10`).

That last step is inference from timing plus elimination, not direct evidence. The
new status lines print the exact PTP response code and `af-mode`, which turns it
into a measurement. Next step: cross-build the instrumented camlib, deploy with a
backup, and re-run the harness.

## Not yet done

- Instrumented camlib is not on the device. The build path
  (`container/build_ptp2.sh`) needs the arm-linux-gnueabi toolchain container and a
  staged `ptp2.so` swap with rollback; that has not been run.
- The AF/MF switch position on the physical body is unknown, so `af-mode` has never
  been read on this head.
