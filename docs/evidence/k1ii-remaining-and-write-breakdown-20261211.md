# K-1 II remaining work + write-cost breakdown (2026-12-11)

Follow-up to `write-cost-and-k3iii-hub-20261211.md`, using the K-1 II on the PC.

## Direct capture and download work — with one CLI defect found

* Direct capture on the PC: fired and wrote `K1II8900.JPG` to the card (16.5 s wall).
* Download with a bare path (`--get-file /K1II8900.JPG`) **crashes with a buffer overflow**
  in the gphoto2 CLI — reproduced identically with our v129-pin library **and** with the
  system library, and with both `/tmp/...` and plain output filenames. So it is neither our
  driver nor the filename format.
* Download with the full store path works: `--get-file /store_00010001/DCIM/101_1211/K1II8900.JPG`
  → 330758 bytes, valid SOI/EOI.

So the crash is in the CLI's handling of a root-relative file path against this body. It is
upstream gphoto2 behaviour, present in both libraries, and does not affect pgphoto (which
uses its own file handling and delivered 6/6 captures with `773` events on the head).
Recorded here so nobody re-diagnoses it as a driver regression; the workaround is the full
store path.

## Write cost, broken down (3 runs, `--debug` timestamps)

| phase | run1 | run2 | run3 |
| --- | --- | --- | --- |
| SET `0x1016` send → response | ~0 ms | ~0 ms | ~0 ms |
| SET response → verification (`_pentax_verify_rational_in_conditions`) | 325 ms | 206 ms | 250 ms |
| Verification → close session | 671 ms | 708 ms | 659 ms |
| **Write phase total** | **996 ms** | **914 ms** | **909 ms** |

Two things follow:

1. **The write itself is free.** All of the cost is post-write: a wait, a `GetAllConditions`
   poll, verification, and a further wait before close.
2. **The verify→close tail (~680 ms) is larger than the set→verify gap (~260 ms).** That tail
   is where most of the time is, and it is after verification has already succeeded — so it
   is not buying correctness. That makes it the safest thing to look at first: if that wait
   exists to let the body settle before the next operation, it may be removable or reducible
   without weakening the verification guarantee.

Through pgphoto the observed cost was ~530 ms rather than ~940 ms, because pgphoto's resident
session skips the per-invocation open/vendor-enable (~1.54 s) and apparently some of the
tail. The proportions differ; the structure is the same.

**Not changed.** Reducing either wait needs a driver-side experiment with a regression test
proving the value still lands (read-back after the write, on hardware), which belongs in
`ian-morgan99/libgphoto2` with a direct reproducer — exactly the ownership rule. The K-1 II
on the PC is the right bench for it.

## What is done on the K-1 II, and what is not

Done and hardware-verified:

* Capture (6/6 on head via pgphoto; direct on PC), AF, MF jogs
* EV/ISO/shutter/WB round-trips with restoration, on head and direct
* Preview cycling, liveview cadence (median 5.25 s), persistent reader (0 opens/60 polls)
* AF sweep end-to-end on head (first time it has ever run there)
* Write-cost attribution to post-write verification

Not done:

| item | why not |
| --- | --- |
| Reduce the ~680 ms verify→close tail | driver change; needs its own issue + hardware regression test in libgphoto2 |
| #410 restart readiness (`286 state:1` check) | needs a supervised wedge reproduction |
| Long soak (100+ captures, thermal/session drift) | battery/time; 6/6 is a smoke test, not a soak |
| Bulb / timed exposures | not exercised this session |
| Video record (`263`) | not exercised |
| K-3 III anything | blocked at L0 enumeration on the hub (#70) |

So: the K-1 II's *functional* surface that the patcher exposes has been exercised. What
remains is optimisation of a cost we deliberately pay for correctness, plus soak/bulb/video
coverage that needs longer bench time than this session had.
