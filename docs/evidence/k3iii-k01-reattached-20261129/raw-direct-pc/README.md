# K-3 III v121 direct-PC raw logs — PC lane only

Preserved 2026-11-30 from /tmp, which was their only copy. Nothing here qualifies the
Polaris lane: every file below was produced with the body attached **directly to this PC**
(`25fb:0189`, MTP mode, driver pin `089ae66c7`). Per issue #70's lane rule, these prove the
K-3 III and driver can connect and capture on a PC; they say nothing about enumeration or
capture on Polaris, and a failed Polaris enumeration does not invalidate them.

| File | What it is |
|---|---|
| `k3iii-v121-sweep.tsv` | v121 setting sweep: baseline `list-config count=94`, then per-widget write/read-back results |
| `k3iii-f-sweep.tsv` | #388 F-series re-qualification sweep (F1-F10) against the same body |
| `k3iii-v121-configs.txt` | the 94-node configuration tree, in order |
| `k3iii-cap.txt`, `k3iii-cap2.txt` | `gphoto2 --debug` capture attempts; source of the `0x201e` / `pentax_reconcile_reused_session` evidence in #395 |
| `k3iii-di.txt` | `gphoto2 --debug` diagnostic session |
| `k3iii-f-sweep.sh`, `k3iii-f-sweep2.sh` | the sweep drivers that produced the two `.tsv` files |

## Reading rules carried over from issue #70
- `--capture-image` returning 0 with no file on disk is a real defect (#395); the exit code
  does not indicate success here.
- `GP_ERROR_NOT_SUPPORTED` is `-6`, which is also our own refusal code, so a bare `-6` cannot
  be attributed without the driver logging added in `276ef7437`.
- Absence of a string in a log window does not support "never". Rotated logs cover a window.
