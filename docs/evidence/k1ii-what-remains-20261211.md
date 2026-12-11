# What else can be done with the K-1 II? (2026-12-11)

Assessment against the exposed opcode surface (`container/astro/polaris-httpd.c` OPCODES),
with the untested items exercised directly on the PC while the body was attached there.

## Tested this session (new)

| surface | result |
| --- | --- |
| Aperture (`275`/`276`, widget `aperture`) | **works** — 22 choices f/1.4–f/16; round-trip f/1.4 → f/8 → f/1.4 verified |
| Bulb (`264 bulb:1`) | **works** — `initiate-return ptp=0x2001`, file written, toggle restored |
| Direct capture + download (PC) | works via full store path; bare-path download crashes in the upstream CLI (both libraries) |

## Not implemented anywhere — video (`263`)

Opcode `263 record` is in our table, but there is **no path behind it**:

* No Pentax movie widgets in the config tree (`--list-config` shows only capturetarget,
  aperture, exposurecompensation, shutterspeed matching "capture").
* No Pentax movie implementation in our camlib — every `moviequality` table in `config.c`
  is Nikon.
* No record/movie functions in pgphoto's decompilation.

So `263` is currently a dead opcode: sending it can only fail. Implementing Pentax movie
capture would be a libgphoto2 feature (new vendor opcodes, IT2 trace first per the driver
repo's rules), not a patcher fix. It should either be implemented properly in the driver or
removed/marked unsupported in our table so clients do not offer a control that cannot work.
**Recommendation: mark it unsupported in the opcode table now** (honest capability statement),
and treat real movie support as a separate driver issue if it is ever wanted. Astro use does
not need video.

## Performance: one real optimisation, already attributed

The write cost breakdown (`k1ii-remaining-and-write-breakdown-20261211.md`):

| phase | cost |
| --- | --- |
| SET itself | ~0 ms |
| SET → verification poll | 206–325 ms |
| Verification → close | **659–708 ms** |

The verify→close tail is the largest component and runs *after* verification has succeeded,
so it is not buying correctness. That is the one clear performance item left on the K-1 II,
and it is a driver change: reduce/remove that wait, gated by a hardware read-back regression
test proving values still land. Expected saving: most of ~680 ms per write through pgphoto's
~530 ms observed cost — i.e. writes could plausibly drop to ~100–200 ms. That is the only
remaining K-1 II performance item with a measured, attributable cause.

Everything else is body-bound and measured as such: liveview cadence 5.25 s median, AF drive
~7 s, capture ~15 s to file event. No software change alters those.

## Functional richness: what is actually left

| item | status | owner |
| --- | --- | --- |
| Aperture | works (verified today) | — |
| Bulb | works (verified today) | — |
| Video (`263`) | **not implemented in any layer** | libgphoto2 feature, or mark unsupported |
| Write-tail optimisation (~680 ms) | attributed, not taken | libgphoto2, needs gated issue |
| #410 restart readiness | real, needs supervised wedge | patcher |
| Long soak (100+ captures) | not done; 6/6 is a smoke test | bench time |
| K-3 III on head | blocked at hub L0 (#70) | hardware/hub |

## Bottom line

For the K-1 II specifically: the exposed functional surface is now exercised end to end
except video, which does not exist in any layer. The remaining wins are (1) the write-tail
optimisation in the driver, worth ~400 ms per setting change, and (2) soak coverage. Neither
needs the Polaris head — both are PC-bench work with the body where it is now.
