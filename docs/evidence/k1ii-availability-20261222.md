# K-1 II PC and head availability · 22 December 2026

Local driver be5485d372f106fe9a358039f51bfb8b7149a9b8, physical harness 067f257d17ac8ff3db2aee1f9d05d6a511778bed. No firmware change. Raw logs retained locally under out/availability-20261222.

## Physical inventory

The PC exposed only the K-1 II (25fb:0183, PTP 2.51). The v137 head exposed hub 1a40:0101 and root hubs only. The physical 286 probe at 02:57:23 UTC returned manufacturer:none, model:none, state:-5. Mlog at 02:57:25 confirmed this (log-state.txt line 22). Active Clog.txt was empty. pgphoto.stage2ondisk was running. The kernel log still contained invalid FAT chain errors at i_pos 5359266. No flash, format, recovery or SD writes attempted. Neither K-3 III nor K-01 appeared in either USB inventory.

## PC and ARM comparison

- base.txt and old.log, v137 driver 825d999b6. Mode 9, Tv locked, 20/1 timer. The public shutter selector offered writable 1/800 at index 44 of 56. The new locked-menu assertion failed.
- fixed.txt and new.log, changed driver. One read-only 00:20, with the separate diagnostic retaining the original descriptor. Five physical checks passed including detection and menu shape. ISO 1600 → 400 → 1600 and aperture f/1.6 → f/2 → f/1.6 independently confirmed on both builds. No format change, focus drive or shutter release.
- replay.py and arm-fixed.py used the local v137 ARM fixture with actual PC conditions and descriptor values in a simulated pgphoto reply. Both gave one read-only 00-20 and blocked indexes 44 and 0 before command 31. These are simulated inputs to packaged code. Neither live Benro Connect nor a K-1 II on Polaris was tested.
- driver.log 37 passed. harness.log 10 passed, five opt-in physical Bulb accuracy checks skipped. The harness now restores settings on failure and checks restoration. Format restoration was not exercised physically.

## Remaining work

The generic K-1 II shutter read now fetches conditions. Measure impact during preview and verify M → B → M. No physical evidence for other bodies in this run. Recheck USB before diagnosing downstream camera software. Resolve SD health before any supported installation.
