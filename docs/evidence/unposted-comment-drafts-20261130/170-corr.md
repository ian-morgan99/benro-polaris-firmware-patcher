## Correction: the symptom I reported here is not what this body does today, and my proposed fix is currently unreachable

I titled this "silent exit-0 no-op". Re-testing on the K-1 II (`25fb:0183`, prefix at `089ae66c7`) today,
`--delete-file` does **not** return 0 — it errors, in two different ways depending on the argument:

```
$ gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=NOPE_DOES_NOT_EXIST.JPG
*** Error (-108: 'File not found') ***        exit 1

$ gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=K1II8837.DNG     # a real object
*** Error (-6: 'Unsupported operation') ***   exit 1

$ gphoto2 -f / --delete-file=ANY_NAME_I_MADE_UP.JPG
*** Error (-108: 'File not found') ***        exit 1
```

So the "silent success" claim needs a precondition I did not state, and which is not met in this build.

### What actually blocks the delete, measured

I instrumented `delete_file_func` temporarily and dumped the cached operations list at the moment of the
call:

```
delete_file_func [library.c]: DeleteObject NOT in cached ops list (len=39)
cached: 1001 1002 1003 1004 1005 1006 1007 1008 1009 100a 100c 100d 1014 1015 1016 101b
        9801 9802 9803 9805 9001 900f 9011 9012 9014 9003 9004 9006 9007 9008 9002 9013
        9009 900a 900b 900c 900d 900e 9016
```

`0x100b` is absent. But the camera's own `GetDeviceInfo` dumps both before and after vendor enable list it:

```
init dump 0: 66 ops; 0x100b present   (includes 0x100f, 0x4002-0x4005, 0x5001, 0x5011, 0xc101, 0xd303, 0xd406/7)
init dump 1: 33 ops; 0x100b present
runtime at delete: 39 ops; 0x100b absent, 0x100f absent
```

So `ptp_operation_issupported(params, PTP_OC_DeleteObject)` returns false and the function bails with
`GP_ERROR_NOT_SUPPORTED` **before** reaching `find_storage_and_handle_from_path()` or the
`handle == PTP_HANDLER_SPECIAL` branch. The cached list at delete time is neither of the two dumped lists —
39 entries, missing standard ops the dumps contain (`0x100b`, `0x100f`) while carrying vendor ops the dumps
don't. Something replaces or truncates `params->deviceinfo.Operations` between init and the delete; I have
not found where, and that is the real blocker on this body.

### Why my earlier "exit 0" observation is still plausible — but I cannot demonstrate it now

The silent-success path requires reaching `handle == PTP_HANDLER_SPECIAL`, which requires
`ptp_operation_issupported` to pass. On a build/session where the cached list still contains `0x100b`, a
real `/store_.../DCIM/...` name that `find_child()` cannot resolve returns `GP_OK` having sent no
`DeleteObject` — exactly the reported symptom. Today the `-6` short-circuit hides it.

I wrote a patch scoping that `GP_OK` to folder `/` only (the sole place publications are listed, and
`pentax_capture_publication_delete_virtual()` already claims `/` earlier in the function). **I reverted it.**
It is correct by reasoning but I could not exercise the branch on hardware, and shipping an unverifiable
"fix" for a delete path is precisely how silent data loss gets introduced. It should land only with a test
that reaches the branch.

### Control: stock deletes the same object fine, and it frees space

```
BEFORE: 75 files, free=64640 KB
$ env -i gphoto2 -f /store_00010001/DCIM/103_1126 --delete-file=K1II8836.DNG   # stock 2.5.28
AFTER:  74 files, free=106240 KB      exit 0
```

So the body supports `DeleteObject`; our prefix does not reach it. The card-space blocker is real, but its
cause is the operations-list discrepancy above, not the `PTP_HANDLER_SPECIAL` branch.

### Corrected title suggestion

`ptp2/pentax: DeleteObject missing from cached DeviceInfo after vendor mode, so --delete-file returns -6`
