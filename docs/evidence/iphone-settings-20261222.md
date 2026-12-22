# Benro Connect on iPhone, settings during live view, 22 December 2026

Operator reports a crash when changing some settings during live view within the last one or two versions. Neither a particular control nor an iOS exception has been identified. No firmware or device changes in this investigation.

## Recorded head traffic

Run scripts/audit-camera-menus.py with Python 3 on the following local Mlog inputs. Use the LF line numbers from the original files. Exclude rotation 1 in each group because the running release is uncertain. No separate v136 hardware trace was identified.

| Archive | Rotations | Full menus | Writes with in-range index |
|---|---|---:|---:|
| out/v137-work/logs-first/system/log, v135 | 2–7 | 246 | 37/37 |
| out/v137-work/k3/raw/system-log, v137 | 2–8 | 262 | 12/12 |

For ISO, WB, EV, shutter and aperture there were no empty choices, duplicate labels, invalid selected indexes or writes outside the last logged writable menu in these samples. A logged send cannot establish that the phone received or rendered it. These counts span clients and include traffic outside live view. The proxy names observed were iPad. No iPhone process log was available.

v137 rotation 4 Mlog 2415–2423 and Clog 6171–6175 show shutter index 44 (1/800) accepted. USB removal follows at Mlog 2430. After reattachment the reported shutter menu is one read-only 00-20 entry at Mlog 2536, matching Clog 7290. The previous writable menu had 55 entries. A retained client index is worth testing but the logs do not show an invalid write. Aperture index 1 returned success at Mlog 3053 and Clog 9463–9465.

## Next discriminating evidence

Record the exact control, value, phone time and whether Benro Connect exits or simply disconnects. Correlate a matching iOS crash report with the last full menu, write acknowledgement, live-view traffic and transport events. Compare a fresh app launch with a session retained across a dial change. Keep the K-1 II Bulb guard intact pending evidence. The new audit checks log structure only and cannot detect an iOS crash itself.
