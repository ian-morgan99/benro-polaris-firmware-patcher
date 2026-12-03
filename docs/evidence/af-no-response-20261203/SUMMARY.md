# AF reported "no response" from the astro WebUI — 2026-12-03 21:32Z

Rig `d13e86`, v127 (`6.0.0.54.127`), K-1 II. Two independent defects, one causing the failure and
one hiding it. Filed as #407 (reporting) on top of #405 (the failure itself).

## The AF request did reach libgphoto2 and the head did answer

```
[21:31:54:240] recv_ipc_msg ... type[1],code[262],val[mod:0;f:0;]      <- AF click
[21:31:54:240] camera_autoFocus_enable  1
Pentax autofocus drive: af-mode=1 release_mode=0 focus_mode=1.         <- camlib reached
Pentax autofocus drive InitiateCapture failed with response 0x200c.    <- body refused
[21:31:57:324] updateCameraAutoFocus enable:1  ret:-8
[21:32:03:333] SP_sendMsg success; code[262],val[mod:0;f:0;ret:-8;]    <- reply SENT, 9.1 s after click
[21:32:03:334] recv_ipc_msg ... code[262],val[mod:1;f:0;]              <- MF request, 1 ms later
[21:32:03:338] updateCameraManualFocus end focus:2  ret:0              <- its reply
```

`0x200c` is `PTP_RC_StoreFull`. The gate did not refuse this request — there is no
`camera admission refused` line for it. #399's fix is holding.

## Why the UI said "no response"

`container/astro/polaris-link.c` caches one frame per opcode:

```c
static plink_slot_t *slot_for(int cmd) {
    for (i = 0; i < g_nslots; i++)
        if (g_slots[i].cmd == cmd) return &g_slots[i];
```

262 carries both AF (`mod:0`) and MF (`mod:1`), so the `mod:1;f:0;ret:0` reply overwrote the
AF reply 5 ms after it was sent. The WebUI polls `/api/link` every 500 ms and replaces its view
wholesale (`app.js:95` `S.ops = d.opcodes`). `reconcileFocus()` requires the cached frame's echoed
`mod:` to match what it asked for, so the mismatched frame is ignored and after 20 s it reports
"no reply".

## The ~6 s tail is pgphoto's own, not a v127 regression

This was the obvious suspicion after the gate change, so it was measured rather than assumed.

| build | AF result | ret at | reply sent | tail |
|---|---|---|---|---|
| v126 (`Clog_000034`) | **succeeded**, `ret:0` | 14:54:50.030 | 14:54:56.041 | **6.011 s** |
| v127 (`Clog_000036`) | StoreFull, `ret:-8` | 21:31:57.324 | 21:32:03.333 | **6.009 s** |

Identical to within 2 ms. pgphoto always runs `updateCameraAutoFocus enable:0` before replying, and
that costs ~6 s regardless of outcome. The gate change added no latency.

What changed is the *gap between replies*. In v126 the AF reply sat alone for ~6 s before the next
262 request (14:54:56 → 14:55:02), comfortably inside a 500 ms poll window. Today the MF request was
already queued behind the 9 s AF operation, so both replies emerged back-to-back and the window
collapsed to ~1 ms. The clobber is timing-dependent; a slow camera response makes it deterministic.

## Not proven

Who sent the `mod:1` at 21:32:03.334. `grep -rln "262" container/astro/` returns only `app.js` and
`polaris-httpd.c`, and the WebUI sends 262 only from the focus toggle — so it was either a click
queued behind the slow AF or an auto-restore in a component not yet located. The clobber mechanism
does not depend on the answer: it triggers whenever two 262 replies land within one poll interval.

The exact string "no response" does not appear in the WebUI; the closest is `markControl(..., 'no
reply')` at `app.js:935`. `scripts/camera-qualification-round.py:185` returns the literal
"no response", so if the operator was driving a script rather than the browser that path would be
the one they saw. Both are the same underlying class of bug — a reply that is not correlated to its
request.

## Not verified

Whether the ring-buffer fix proposed in #407 actually removes the race; it has not been written.
