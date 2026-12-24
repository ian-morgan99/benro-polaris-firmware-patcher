# K-1 II dial off-B transition watch — #412 (v139, 2026-12-24)

Head: `astro-v139-exposure-cache-20261223` / `FwVer:6.0.0.54.139;date:2026.12.23;`
Camera: Pentax K-1 Mark II (25fb:0183), dial physically on **B** for the whole run.
Script: `scripts/head-dial-transition-watch.sh` (read-only: polls `/api/exposure-mode` and
sends opcode 268, exactly what the webui issues each poll; no camera write, no shutter fired).

Raw log is `dial-transition.log` in this directory — not committed, because `.gitignore:118`
excludes `docs/evidence/**/*.log`. This file is the durable record.

## Result: the dial never left B, so the transition is still uncaptured

362 samples over ~30 min (12:38:31Z → 13:08:50Z), one `CHANGE` line — the baseline. Every
subsequent sample was identical:

```
raw=9 changeable=0 nvals=2 268=RD:1;V:0;R:00-20,;
```

`raw 9` is `PENTAX_EXP_MODE_BULB` (`camlibs/ptp2/pentax-utils.h:214`). `RD` is inverted, so
`RD:1` means read-only. One entry + disabled is therefore the **correct** answer while the dial
sits on B, and it agrees independently with `changeable:0` / `readonly:1` from the loader's own
conditions read. `timer:1 seconds:20` is a 20 s bulb timer, which is what the lone `00-20` slot
represents.

So the operator report "shutter speed shows one value" is expected in this state. What #412
actually needs — the list returning to the full timed set **after** leaving B — was not observed,
because nobody moved the dial during the window.

## What this run did prove

- **Our tooling could not have measured it before today.** `--list-shutters` exited 1 with
  `shutter list is read-only: RD:1;V:0;R:00-20,;` because `shutter_options()` refused `RD:1`
  unconditionally. Fixed in `a1ca388`; one read now returns dial and list together.
- **httpd is not caching the list.** Each 268 send produced a fresh reply (`count` advanced
  3→4→5→6, `age_ms` reset to ~6 s), so the webui's poll genuinely re-queries every cycle.
- **The list is answered by `polestar_app`, not pgphoto.** `:9090` is PID 250, whose `/proc/250/maps`
  contains no libgphoto2 and no `libpolaris_stage2.so`; our loader is injected into pgphoto (PID 1131)
  only. Traced in code: `/api/link/send` → `plink_send()` → `plink_open(127.0.0.1, 9090)`
  (`container/astro/polaris-httpd.c:131-132`, `:4429`). #412's stated layer ("pgphoto 261 publish
  path") is therefore wrong — see the issue comments.

## To close #412

Move the dial off B, then either let this script capture it or run:

```
python3 scripts/canary-probe.py --host 192.168.0.1 --list-shutters
```

Expect `exposure_mode_raw` to leave 9/12/20 and `options` to return to the full timed list with
`shutter_list_readonly:"0"`. If it stays collapsed after leaving B, the stale value originates
inside polestar_app, and the realistic options are a proxy-side refresh in `polaris-httpd` (it
already has a live dial read via `/api/exposure-mode`) or documenting it vendor-side with an
explicit refresh affordance. Patching polestar_app directly is not free:
`scripts/build-release-candidate.sh:261-262` retires the previous polestar_app Bulb patch because
it "zeroed bulb_ms and forced the plain-capture branch".
