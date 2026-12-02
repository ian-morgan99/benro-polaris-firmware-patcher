# K-3 III on Polaris — slow and flakey capture (2026-11-30)

Layer **B** investigation: exact packaged stack, Pentax K-3 Mark III attached to
the Polaris head, OpenPolaris absent.

- [FULL-TRAIL.md](FULL-TRAIL.md) — **start here for the history.** Every change
  from v90 to v122 in plain English, and every error along the way.
- [FINDINGS.md](FINDINGS.md) — what is slow with numbers, first divergence,
  ownership experiment, what is **not** proven, reproduction commands.
- [OFFLINE-ANALYSIS.md](OFFLINE-ANALYSIS.md) — what the evidence still proves
  with the body flat, the `key[1003]` correction, and the work that needs no
  hardware.
- [REGRESSION-ANALYSIS.md](REGRESSION-ANALYSIS.md) — **why v122 is far flakier
  than v94–v115**: the stage2 camera gate entered in `.115`, and v122 shows 248
  config-path refusals with `held_ms` p50 49.5 s.
- Raw device logs: **PrivateResearch only** (see below). Nothing bulky is kept
  in this public repository.

## Headline

**The flakiness is the stage2 camera admission gate, and it entered in `.115`.**
`.114` is the last clean build (`fbfa133a` added `native_claim_from`; `.114`
does not contain it, `.115`+ all do). The gate was made reentrant with a 120 s
lease in `.118` (`43147f14`), and v122 contains that fix — but v122 on the K-3
III produced **248 config-path refusals** (`site=0x100540 kind=2`, 237 of 248)
with `held_ms` **p50 49 504 ms, p95 112 671 ms, max 119 800 ms**, and **105
lease takeovers**. That is ~11× worse at the median than v118's 1276–4458 ms.

Those are exactly the `265/266/267/268/275` parameter reads, queued behind a
claim held for most of a minute — which is why clients timed out at 12 s and
45 s. See `REGRESSION-ANALYSIS.md` for the full chain.

**Correction:** the `key[1003]` send failure is a **symptom, not a broken
queue**. With no camera attached after the reboot, `SP_sendMsg[77] success;
key[1003]` was observed and `ipcs` showed `qnum=0`, `send_time` advancing. The
201 failures began at **21:36:47:833**, 22 s after the last good reply, while
the body still reported `state:1`; the body was later found to have a **flat
battery**, so a brown-out is the most economical reading (hypothesis).

Timeline correction: the K-3 III was **healthy from 21:36:28** (last good reply
`code[265],val[RD:0;V:2;R:100,200,…]`) until **22:15:17** (`ret -53`). The
"died at 20:08:29" line is in `Mlog_000054.log`, a previous generation.

Ownership: direct CLI (daemon stopped) failed with `OpenSession ... 0x02fa`
("refusing session close and USB reset"), which our camlib documents as a stale
appliance PTP session (`camlibs/ptp2/pentax-utils.c:25`). With a flat battery
this is equally explained by the body being unresponsive, so it is **not**
recorded as a driver defect. Not claimed fixed.

## Raw evidence location

Raw rotating logs are **not** in this repository. Per `.gitignore` ("Raw
hardware evidence is preserved in PrivateResearch") and
`docs/ARCHIVED-EVIDENCE.md`, they live at:

```
ian-morgan99/PrivateResearch
  polaris-evidence/patcher-repo-raw-evidence/
    docs/evidence/k3iii-polaris-slow-flakey-20261130/
```

The path **mirrors this public path**, so any quoted reference resolves by
appending the same suffix under that prefix. 87 files, 60 MB, with
`SHA256SUMS` (87 entries) verified after copy.

Contents: `meta.txt`, `dmesg.txt`, `Mlog-current.txt`, `Clog-current.txt`
(0 bytes — the active Clog had already rotated), `pgphoto-maps.txt`,
`sd-root-listing`, and `system-log/` (rotated `Mlog_*`/`Clog_*`/`access_*`/
`error_*`).

Credential redaction was applied before archiving: `password:` / `securityA:`
base64 values and the two known vendor literals were replaced with
`<REDACTED>`. Verified zero remaining matches. The archive contains one Benro
interface MAC, its derived `polaris_*` SSID, and RFC1918 addresses only — no
routable or secret material.

## Not claimed

`FAIL` at layer B. No fix was built, flashed or hot-swapped. `HARDWARE_QUALIFIED`
is not claimed for any camera on this build.