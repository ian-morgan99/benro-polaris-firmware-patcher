# AF soak — 60 iterations, 2026-12-03

Follow-up to `../af-iterations-20261203/` with a longer run, to test whether the AF
failure is intermittent. It is not.

Device: Pentax K-1 Mark II (`25fb:0183`), head `FwVer:6.0.0.54.124`,
`build_id=astro-v124-all-driver-fixes-20261202`.

## Result

```
iterations: 60   socket verdicts: {'FAIL_AF_ONLY': 60}
AF enable:1 attempts found in Clog: 88
AF attempt duration: min=2.028s max=2.080s n=88
'--- waitCameraIdle busy' prints anywhere: 0
attempts with any camlib driver line in window: 0
```

60/60 iterations failed. 88 AF attempts, every one `ret:-1`. The control leg (opcode
268, shutter-list read) returned `ret:0` on every iteration — including inside sessions
where AF had just failed twice.

Duration spread is 52 ms across 88 samples. That tightness matters: a failure caused by
contention or a timeout would vary with load. A constant ~2.03 s looks like a fixed
internal bound, not a race.

## Combined with the other two bundles

Across `af-iterations-20261203`, `af-soak-20261203` and `af-preview-active-20261203`:

| | count |
|---|---|
| Clog deltas | 115 |
| `updateCameraAutoFocus enable:1` results | 180 |
| …returning `ret:-1` | 180 (100%) |
| admission refusals | **0** |
| `-2110` lines | **0** |

So AF's failure has no involvement from the stage2 admission gate at all. That separates
it cleanly from the `-2110` problem, which is gate-related — see
`docs/KNOWN-FALSE-ALARMS.md` §14 and issue #235.

## Still unattributed

The camlib produced no line in any window. That is an observability gap, not evidence:
pgphoto installs a `gp_context_status` callback feeding Clog and no `gp_context_error`
callback, and every AF diagnostic used `gp_context_error`. Fixed in libgphoto2
`94454959a`, which is **not yet deployed** — the shipped `ptp2.so` at
`/app/lib/stage2/libgphoto2/2.5.34/ptp2.so` predates it, verified on device against four
exact new markers, all zero:

```
gps-state=%u; af-mode=%u                  -> 0
autofocus drive refused: body reports     -> 0
drive still busy after %u attempts        -> 0
drive: af-mode=%u release_mode            -> 0
```

A shorter probe is a trap here. `strings ptp2.so | grep -cF "still busy after"` returns
**1** on the un-instrumented build, because of an unrelated pre-existing string —
`camera still busy after abort (activity flags 0x%08x); flagging recovery-required`.
A substring check would have reported the instrumentation as present. Match on markers
unique to the new code, not on a phrase that happens to be a substring of something else.

## Caveat: pgphoto can return -1 without ever reaching the camlib

Reading `updateCameraAutoFocus` (`gpManager.decompiled.c:5432`, address `0x102fa0`) shows
`-1` producers **before** any AF putfunc runs:

```c
iVar2 = waitCameraIdle(500);
if (iVar2 == -1) { ret = -1; }              /* lease not acquired */
...
ret = _find_widget_by_name(p,name,&child,&rootconfig);
if (ret == 0) {
  ret = gp_widget_get_readonly(child,&ro);
  if (ret == 0) {
    if (ro == 1) { ret = -1; gp_context_error(context,format,name); }   /* readonly */
    else { ... gp_camera_set_config(...) }                              /* only here */
  }
}
...
return ret;                                  /* returned verbatim */
```

So `ret:-1` is ambiguous between "the camlib refused" and "pgphoto never called it". Two
consequences:

1. The new camlib status lines only fire if execution reaches `_put_Pentax_AutofocusDrive`.
   If AF is failing at the readonly or widget-lookup stage, the instrumented build still
   prints nothing — and *that* is itself the answer. A silent run after deployment must be
   read as "not reached", not "logging failed".
2. The readonly branch reports through `gp_context_error`, which pgphoto does not wire up,
   so it is invisible today for the same reason AF's own diagnostics are.

Ruling some out by timing: the `waitCameraIdle` and readonly branches return immediately.
The observed duration is 2.028–2.080 s over 88 samples, a 52 ms spread. A lease timeout
would vary with load and a readonly rejection would be near-instant, so the tight ~2.03 s
cluster points at work inside the camlib — most likely `ptp_pentax_initiate_capture` plus
the two-sample preflight (10 × 10 ms) rather than the settle loop, which returns
`GP_ERROR_TIMEOUT` = `-10`, not `-1`. That is still inference from timing.

One thing this cannot rule out: `_find_widget_by_name`'s body is **not** in our decompile
(no definition in `gpManager.decompiled.c`, no entry in the address table), so if it fails
and returns non-zero we do not know what it costs. If it walks the config tree via
`gp_camera_get_config`, it could itself account for seconds. Deployment settles it.

Layer A (camera attached directly to a PC at the exact libgphoto2 SHA) would separate these
without touching the head, but no Pentax/Ricoh device is attached to this workstation —
`lsusb | grep -iE "25fb|pentax|ricoh"` returns nothing. That path is operator-blocked.
