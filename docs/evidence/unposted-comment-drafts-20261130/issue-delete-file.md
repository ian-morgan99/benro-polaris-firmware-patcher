# Observed

`gphoto2 --delete-file` against a live Pentax K-1 II is a **silent no-op when using our driver
prefix**, and works with the stock system stack on the same body, same folder, same index. The CLI
exits 0 and prints nothing but the vendor-enable banner; only `--debug` shows the failure.

Reproduced on `beast`, 2026-11-29, K-1 II (`25fb:0183`) directly attached.

**A - our prefix** (libgphoto2 `089ae66c74f02f8b0305ffd5847ef18f56d880c4`, `ptp2.so` SHA-256
`c43b8b296380e72393861b30735c071a891648e55ca9a79c9b6a6d80ab093225`, `-Dpentax_research_capture=true`):

```
$ LD_LIBRARY_PATH=.../lib CAMLIBS=.../lib/libgphoto2/2.5.34 IOLIBS=.../lib/libgphoto2_port/0.12.2 \
    gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=62
Observing Pentax camera state.
Pentax init stage vendor enable succeeded; function flags 0x00000003.
$ echo $?
0
# folder listing afterwards: unchanged - nothing deleted
```

**B - stock system stack** (`/usr/bin/gphoto2` 2.5.28 against `/lib/x86_64-linux-gnu/libgphoto2.so.6`,
clean `env -i PATH=/usr/bin:/bin`), same camera, same index:

```
$ env -i PATH=/usr/bin:/bin HOME=/home/ian gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=62
# no output
# folder listing afterwards: 62 -> 61, the targeted pair is gone
```

So this is a **fork regression**, not an upstream or camera limitation.

## The body does advertise DeleteObject

From `--debug` deviceinfo under our prefix:

```
0.022531 print_debug_deviceinfo      (2):   0x100b (Delete object)
```

and the gate in `camlibs/ptp2/library.c` should therefore pass:

```c
if (!ptp_operation_issupported(params, PTP_OC_DeleteObject))
        return GP_ERROR_NOT_SUPPORTED;
```

The debug log shows the failure and that **no PTP operation was ever sent**:

```
11.157137 gp_camera_file_delete       (2): Deleting file 'K1II8837.JPG' in folder '/store_00010001/DCIM/103_1126'...
11.157142 gp_filesystem_delete_file   (2): Deleting 'K1II8837.JPG' from folder '/store_00010001/DCIM/103_1126'...
11.157149 gp_camera_file_delete [gphoto2-camera.c:1794](0): 'gp_filesystem_delete_file ( camera->fs, folder, file, context)' failed: -6
```

There is no `Send operation` line for `0x100b` anywhere in the log. The `-6` is produced driver-side
before any transaction, which is why the body never sees the request.

## Suspected site - needs instrumentation to confirm

Ruled out: `pentax_capture_publication_delete_virtual` (`camlibs/ptp2/pentax-publication.c:113`) cannot
be it - it only claims `folder == "/"`:

```c
*handled = 0;
if (!params->pentax.vendor_mode_enabled || strcmp (folder, "/"))
        return GP_OK;
*handled = 1;
```

A `/store_00010001/DCIM/...` path returns `GP_OK` with `handled = 0`, so control reaches the opcode gate.

Prime suspect is the Pentax init stage replacing `params->deviceinfo` after vendor enable
(`camlibs/ptp2/library.c` ~12320-12325):

```c
} else {
        ptp_free_deviceinfo (&params->deviceinfo);
        params->deviceinfo = refreshed;
        ret = fixup_cached_deviceinfo (camera, &params->deviceinfo);
```

If the post-enable `ptp_getdeviceinfo` response omits `0x100b`, then
`ptp_operation_issupported()` becomes false for every subsequent delete, and the failure is exactly as
observed. The two `print_debug_deviceinfo` blocks in the log both occur at `t=0.0225 s`, i.e. **before**
the vendor enable at `t=1.5545 s`, so the refreshed list is never printed and cannot be inspected from
existing logs - that is why this is not yet confirmed.

Suggested confirmation: log `ptp_operation_issupported(params, PTP_OC_DeleteObject)` and
`params->deviceinfo.OperationCodes` immediately before the gate, once pre-enable and once post-enable.

## Why it matters

1. **Silent exit-0 no-op.** Anything scripting capture-and-cleanup believes deletion succeeded while the
   card fills. On a long unattended session that ends in a full-card failure reading like a capture
   defect.
2. **No card-space recovery from Linux.** With `free=63872 KB` on the test card and ~41 MB per DNG from
   this body, an operator cannot reclaim space over PTP at all - only via the camera UI or by pulling
   the card.

## Workaround found (and preferable for tests anyway)

`/main/settings/capturetarget` offers `Internal RAM` and is currently set to it:

```
Label: Capture Target
Readonly: 0
Type: RADIO
Current: Internal RAM
Choice: 0 Internal RAM
Choice: 1 Memory card
```

With that setting timed-Bulb captures never touch the card - verified after three runs: file count and
`free=63872 KB` were unchanged. So the K-1 II bulb gate does not need deletion; this issue matters for
ordinary card-target workflows.

## Separate observation, worth its own look

Folder listing counts were inconsistent across these runs (`64 -> 62 -> 63 -> 61`), and `K1II8837.DNG`
reappeared in the listing after having been deleted by the stock stack. I did not chase this and am not
drawing a conclusion from one sequence - flagging it because a listing that can resurrect a deleted
object would matter for the retention ledger.

## Notes

Not blocking current work: the K-1 II timed-Bulb accuracy gate passes with `capturetarget=Internal RAM`
(3/3, including the cached-tree-vs-uncached-tree differential). Filed because the silent no-op is a trap
for scripted capture-and-cleanup and because it is a fork regression against a working stock path.

Evidence: `BenroPolarisPatcher/docs/evidence/k1ii-arm-harness-ceiling-20261129/FINDINGS.md`.
