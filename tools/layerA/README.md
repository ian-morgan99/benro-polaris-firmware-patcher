# Layer-A probes for our patched libgphoto2

Small read-only (plus one explicit AF trigger) programs that drive **our** built libgphoto2 directly
against a physical camera. They exist because there is no `gphoto2` CLI at our commit, and stock
`gphoto2 2.5.28` cannot load a 2.5.34 camlib.

Results produced by these: `docs/evidence/test-results-2026-11-29-k3iii-k01-k1ii.md`.

## Build the driver at the AF-fix commit

```bash
git -C /home/ian/lgp-v117-src worktree add -f /tmp/lgp-af 089ae66c74f02f8b0305ffd5847ef18f56d880c4
cd /tmp/lgp-af && meson setup b-af --prefix /tmp/lgp-af-prefix -Dcamlibs=ptp2 && ninja -C b-af -j4
mkdir -p /tmp/claf/2.5.34 /tmp/ioaf/0.12.2
cp b-af/camlibs/ptp2/ptp2.so /tmp/claf/2.5.34/
cp b-af/libgphoto2_port/libusb1/usb1.so /tmp/ioaf/0.12.2/
```

`-Dcamlibs=ptp2` is a **reduced, diagnostic-only** build per `docs/LIBGPHOTO2-UPGRADE-PROCESS.md`.
It must not be shipped as production firmware.

## Compile and run a probe

```bash
gcc -o /tmp/probe tools/layerA/probe-config-tree.c \
  -I/tmp/lgp-af -I/tmp/lgp-af/gphoto2 \
  -L /tmp/lgp-af/b-af/libgphoto2 -L /tmp/lgp-af/b-af/libgphoto2_port/libgphoto2_port \
  -lgphoto2 -lgphoto2_port

LD_LIBRARY_PATH=/tmp/lgp-af/b-af/libgphoto2:/tmp/lgp-af/b-af/libgphoto2_port/libgphoto2_port \
  CAMLIBS=/tmp/claf/2.5.34 IOLIBS=/tmp/ioaf/0.12.2 /tmp/probe
```

## Gotchas that cost real time — read before debugging a "failure"

- **`CAMLIBS`/`IOLIBS` point AT the module directory**, not its version-dir parent. With
  `CAMLIBS=/tmp/claf` the loader tries `/tmp/claf/2.so`, truncating `2.5.34` at the first dot.
  Confirmed with `strace`. Symptom: `INIT FAILED: -4 (Error loading a library)`.
- **Check gcc's exit status directly.** `gcc ... | head` reports success even when gcc exited 1,
  because the pipe masks it. Symptom: "BUILD OK" then `No such file or directory`.
- **`gp_widget_set_value(w, v)` takes a pointer to the value.** Passing an int literal makes the
  library dereference a tiny address and core-dump. Use `int one = 1; gp_widget_set_value(w, &one);`.
- **`gp_camera_set_config()` is the whole-tree setter.** Passing a leaf widget returns
  `-2 (Bad parameters)` — that is API misuse, not a driver fault. For one widget use
  `gp_camera_set_single_config(cam, "autofocusdrive", w, c)`, which returns `GP_OK`.
- **Clear leaked env vars** before comparing against stock `gphoto2`: a previous `export` of
  `LD_LIBRARY_PATH`/`CAMLIBS`/`IOLIBS` persists in the shell and makes stock report
  "Could not detect any camera" — a false "camera gone". `unset` all three first.
- Take API signatures from `gphoto2/gphoto2-camera.h`, `gphoto2-widget.h`, `gphoto2-context.h`.
  There is no `GP_WIDGET_IMAGE`; the enum is SECTION/TEXT/RANGE/TOGGLE/RADIO/MENU/BUTTON/DATE.

## Probe inventory

| File | Effect on camera | Purpose |
|---|---|---|
| `probe-config-tree.c` | none (read-only) | init + walk config tree; prints total and Pentax-named widget counts |
| `probe-af-widget.c` | none (read-only) | reports whether `actions/autofocusdrive` exists, its type and label |
| `probe-af-trigger.c` | **one write** | sets the AF TOGGLE to 1 and pushes it; prints the return code |

`probe-af-trigger.c` is the only one that writes. On a K-1 II at `089ae66c7` it returned `GP_OK` and
provably created no still (newest DCIM file unchanged, count unchanged). It does **not** confirm the
lens physically moved.

## `GPContextErrorFunc` signature — a real trap that cost two core dumps

The typedef (`gphoto2/gphoto2-context.h:63`) is:

```c
typedef void (* GPContextErrorFunc) (GPContext *context, const char *text, void *data);
```

**Three arguments, no `va_list`.** `gp_context_error()` formats the message with `gpi_vsnprintf`
*before* calling the callback (`libgphoto2/gphoto2-context.c:238`). Writing a callback as
`(GPContext*, const char *fmt, va_list, void*)` and calling `vprintf(fmt, va)` is undefined behaviour
and segfaults inside `__printf_buffer` with `ap=0x0`. Symptom: the probe dumps core right after a
`[cam-error]` line would have printed — which looks like the *driver* crashed. It did not.

Every probe here now uses the correct three-argument form. Build with `-Wall` and treat any implicit
declaration as a blocker, not a warning.
