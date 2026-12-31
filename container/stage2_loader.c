/*
 * stage2_ondisk_loader.c -- Benro Polaris pgphoto "Stage 2" full-core swap,
 *                           ON-DISK trampoline loader (ZERO runtime .text mprotect).
 *
 * Distributable (generic; no Benro/reconstructed source). Built into
 * libpolaris_stage2.so and LD_PRELOAD'd (or DT_NEEDED) into the ON-DISK-PATCHED
 * pgphoto produced by stage2_ondisk_patch.py.
 *
 * WHY THIS EXISTS -----------------------------------------------------------
 * The earlier loaders rewrote pgphoto's `.text` at RUNTIME (mprotect the code
 * page RW/RWX, patch an 8-byte absolute jump, restore).  Three variants (span
 * RWX, per-unique-page RWX, W^X two-step) each crashed or were REFUSED by the
 * device's Hi3559V200 kernel (mprotect ENOMEM on the dense high-cluster pages;
 * /proc/self/mem segfaulted), and NONE of those failures reproduce under
 * qemu-user.  Runtime `.text` self-modification is fundamentally hostile on this
 * kernel.
 *
 * The on-disk design moves ALL `.text` editing to PATCH TIME (in the file).  At
 * runtime this loader NEVER touches `.text` and NEVER calls mprotect.  Each
 * boundary entry was rewritten in the file to an absolute INDIRECT jump through a
 * per-entry pointer SLOT:
 *     entry+0: ldr r12,[pc,#0]   ; r12 = &slot_i   (the .word at entry+8)
 *     entry+4: ldr pc,[r12]      ; pc = *slot_i    (target, filled below)
 *     entry+8: .word &slot_i
 *
 * SESSION 18 -- SLOTS IN A LOADER-MMAP'd PAGE (not an extended `.bss`) ---------
 * The 64 slots used to live in the patched pgphoto's EXTENDED `.bss` (the patcher
 * bumped the RW PT_LOAD p_memsz + `.bss` sh_size).  On the Hi3559V200 kernel that
 * extended-.bss region was NOT reliably mapped writable: the loader's very first
 * slot write nondeterministically faulted (device crash handler caught SIGSEGV
 * si_addr=0x0037ceb0, the old FIRST slot -- one run's writes succeeded, another's
 * did not).  So the slots now live at a FIXED base (STAGE2_SLOT_BASE, chosen in
 * the wide free gap between pgphoto's image+heap and the shared libs), and THIS
 * loader creates the page itself: as its first action it mmaps a fresh anonymous
 * PROT_READ|PROT_WRITE page MAP_FIXED at STAGE2_SLOT_BASE (after confirming via
 * /proc/self/maps that nothing already occupies it -- if something does it refuses
 * rather than clobbering).  The slot writes then land in a guaranteed-fresh RW
 * anon page.  Still NO mprotect, NO .text write, NO /proc/self/mem -- and no
 * dependence on the kernel's handling of an extended `.bss`.
 *
 * SESSION 17 -- STARTUP-RACE HARDENING & CRASH PINPOINTING -------------------
 * On device the mechanism WORKS but was nondeterministic: some runs reached
 * `[stage2] slots filled 64/64` and drove the new core; others died with a
 * Segmentation fault (exit 139) BEFORE that line.  Leading cause: pgphoto is
 * multi-threaded and re-execs itself; a thread (spCamera IPC / httpd) can call a
 * redirected gp_* while its slot is still 0 (unfilled) -> `ldr pc,[r12]` with
 * *slot==0 -> jump to null -> SIGSEGV.  It is timing/ASLR-dependent (some runs
 * crash, some don't).  This revision:
 *
 *   (1) SLOTS-SAFE-INIT FIRST.  The VERY FIRST action of the constructor (before
 *       dlopen, before symbol resolution, before the CAMLIBS log) writes the
 *       address of `stage2_abort_stub` into ALL 64 slots, with a store barrier so
 *       other threads see it immediately.  THEN dlopen/resolve overwrite each slot
 *       with its real target.  Any boundary call in the pre-fill window now lands
 *       in `stage2_abort_stub` -- which logs `[stage2] FATAL early call to <slot>
 *       before fill` and exits CLEANLY (97) -- never a null jump / segfault.  The
 *       slots are plain writable data in the executable's own .bss, so this early
 *       write needs no mprotect.  If the two-pass re-exec runs the loader twice,
 *       each pass slots-safe-inits first; the operation is idempotent.
 *
 *   (2) CRASH-PINPOINT HANDLER.  A sigaction(SIGSEGV/SIGILL/SIGBUS, SA_SIGINFO)
 *       handler is installed at the very top of the constructor.  On any fault it
 *       logs si_addr, the PC (arm_pc), whether the fault/PC is inside the slot
 *       region or equals a slot's target, and the last checkpoint reached; then it
 *       restores the default handler and re-raises, so the exit code stays visible.
 *
 *   (3) FINE CHECKPOINTS on unbuffered stderr so a crash never hides the last
 *       point reached: `init: stubbed 64 slots`, `dlopen core ok`, `dlopen port
 *       ok`, `resolved N/64`, `slots filled 64/64`.
 */
#define _GNU_SOURCE
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <dlfcn.h>
#include <unistd.h>
#include <stdlib.h>
#include <signal.h>
#include <stdatomic.h>
#include <ucontext.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/syscall.h>

#include "stage2_policy.h"

/* Generated slot table: {symbol name, absolute slot vaddr in extended .bss},
 * plus STAGE2_SLOT_BASE (the fixed slot-region base for THIS binary). */
#include "stage2_ondisk_table.h"

#ifndef STAGE2_CORE_SONAME
#define STAGE2_CORE_SONAME "libgphoto2.so.6"
#endif
#ifndef STAGE2_PORT_SONAME
#define STAGE2_PORT_SONAME "libgphoto2_port.so.12"
#endif
/* SESSION 19 -- absolute default paths so the loader resolves the core/port with
 * ZERO environment (no LD_LIBRARY_PATH, no LD_PRELOAD -- the single-file
 * patchelf'd path).  dlopen order: env override -> absolute default -> bare
 * soname (rpath / LD_LIBRARY_PATH).  On device the absolute default is the real
 * install path; the wrapper's LD_LIBRARY_PATH still works via the soname fallback. */
#ifndef STAGE2_CORE_PATH
#define STAGE2_CORE_PATH "/app/lib/stage2/libgphoto2.so.6"
#endif
#ifndef STAGE2_PORT_PATH
#define STAGE2_PORT_PATH "/app/lib/stage2/libgphoto2_port.so.12"
#endif
#ifndef STAGE2_CAMLIBS_DIR
#define STAGE2_CAMLIBS_DIR "/app/lib/stage2/libgphoto2/2.5.34"
#endif
#ifndef STAGE2_IOLIBS_DIR
#define STAGE2_IOLIBS_DIR  "/app/lib/stage2/libgphoto2_port/0.12.2"
#endif

/* Slot region [BASE, BASE + N*4).  BASE is compiled in from the generated table
 * (Session 18: device & qemu harness both 0x30000000 -- the loader mmaps a fresh
 * RW anon page here; it is no longer the executable's .bss). */
#define STAGE2_SLOT_LO ((uintptr_t)STAGE2_SLOT_BASE)
#define STAGE2_SLOT_HI ((uintptr_t)STAGE2_SLOT_BASE + STAGE2_SLOTS_LEN * 4u)
#define STAGE2_SLOT_PAGE 4096u   /* one page holds the (<=1024)*4 slot region */

/* ---------------------------------------------------------------------------
 * Last-checkpoint breadcrumb + async-signal-safe stderr writers.  The crash
 * handler and the abort stub run in contexts where fprintf/snprintf are not
 * guaranteed safe, so they use only write(2) and these tiny helpers.
 * ------------------------------------------------------------------------- */
static volatile const char *g_last_ckpt = "(constructor entry)";

static void s_write(const char *s)
{
    size_t n = 0;
    while (s[n]) n++;
    ssize_t rc = write(2, s, n);
    (void)rc;
}

static void s_write_hex(uintptr_t v)
{
    char buf[11];
    buf[0] = '0'; buf[1] = 'x';
    for (int i = 0; i < 8; i++) {
        unsigned nyb = (v >> ((7 - i) * 4)) & 0xf;
        buf[2 + i] = (char)(nyb < 10 ? '0' + nyb : 'a' + nyb - 10);
    }
    ssize_t rc = write(2, buf, 10);
    (void)rc;
}

static void s_write_dec(int v)
{
    char buf[12];
    int i = 12;
    unsigned u = (v < 0) ? (unsigned)(-v) : (unsigned)v;
    if (u == 0) buf[--i] = '0';
    while (u) { buf[--i] = (char)('0' + (u % 10)); u /= 10; }
    if (v < 0) buf[--i] = '-';
    ssize_t rc = write(2, buf + i, (size_t)(12 - i));
    (void)rc;
}

/* A bad return/callback address is not attributable from PC alone on the
 * Polaris: shared objects are ASLR-mapped and the watchdog replaces pgphoto
 * quickly. Dump /proc/self/maps directly with signal-safe syscalls so the
 * saved PC/LR can be resolved against the exact packaged ELF after restart.
 * Keep the diagnostic bounded and avoid stdio/heap use in the signal path. */
static void s_dump_process_maps(void)
{
    char buf[1024];
    size_t total = 0;
    int fd = open("/proc/self/maps", O_RDONLY);

    if (fd < 0) {
        s_write("[stage2] maps: unavailable\n");
        return;
    }
    s_write("[stage2] process maps begin\n");
    while (total < 32768) {
        ssize_t n = read(fd, buf, sizeof(buf));
        if (n <= 0)
            break;
        ssize_t off = 0;
        while (off < n) {
            ssize_t written = write(2, buf + off, (size_t)(n - off));
            if (written <= 0) {
                close(fd);
                s_write("\n[stage2] maps: write failed\n");
                return;
            }
            off += written;
        }
        total += (size_t)n;
    }
    close(fd);
    s_write("[stage2] process maps end\n");
}

/* Look up a slot's symbol name by its slot vaddr (for the fail-closed message). */
static const char *slot_name(uintptr_t slot)
{
    for (size_t i = 0; i < STAGE2_SLOTS_LEN; i++)
        if (STAGE2_SLOTS[i].slot == slot) return STAGE2_SLOTS[i].name;
    return "(unknown-slot)";
}

/* ---------------------------------------------------------------------------
 * Fail-closed landing pad.  A boundary entry whose slot still holds the stub
 * (never resolved, or called during the pre-fill window) jumps HERE via
 * `ldr pc,[r12]` with r12 == &slot (the trampoline leaves &slot in r12 and does
 * not touch it before branching to the target).  We recover &slot from r12,
 * name the symbol, log loudly, and _exit(97) -- a clean, greppable message
 * instead of a jump to address 0 / a segfault.  (In a correct run no slot points
 * here once fill completes.)
 * ------------------------------------------------------------------------- */
__attribute__((used, noinline, visibility("hidden")))
void stage2_abort_report(uintptr_t slot)
{
    s_write("[stage2] FATAL early call to ");
    s_write(slot_name(slot));
    s_write(" @slot=");
    s_write_hex(slot);
    s_write(" before fill (slot unresolved / called in pre-fill window). "
            "Aborting cleanly.\n");
    s_write("[stage2]   last checkpoint reached: ");
    s_write((const char *)g_last_ckpt);
    s_write("\n");
    _exit(97);
}

/* Naked entry: preserve r12 (=&slot, set by the in-file trampoline) into r0 and
 * tail-call the C reporter.  Must be naked so the prologue cannot clobber r12
 * before we read it. */
#ifdef STAGE2_NO_CONSTRUCTOR
/* The offline shim unit test builds this ARM-targeted loader natively.  It
 * never enters the abort stub, so provide a portable fail-closed body instead
 * of assembling the production ARM trampoline. */
__attribute__((used, noinline))
static void stage2_abort_stub(void)
{
    stage2_abort_report(0);
}
#else
__attribute__((used, naked, noinline))
static void stage2_abort_stub(void)
{
    __asm__ volatile(
        "mov r0, r12\n\t"
        "b   stage2_abort_report\n\t"
    );
}
#endif

#ifdef STAGE2_NATIVE_CAMERA_WORD
static struct stage2_camera_gate native_gate;
static _Thread_local int native_setting;
/* Record the successful init, never dereference an unclaimed camera in wait. */
static _Atomic uintptr_t k1ii_preview_camera;

static void native_poll_pause(void)
{
    usleep(2000);
}

/* On the audited pgphoto, updateCameraAutoFocus calls waitCameraIdle
 * at 102fec. While capture_image_with_Bulb (101b08) owns the K-1 II,
 * retain the stock AF budget. v135 C5:4236-4247 shows two extended
 * waits blocking the IPC thread with a stop already queued. Never
 * shorten a shutter, setter, or AF wait behind a normal config read. */
static int keep_stock_af_wait(unsigned site)
{
    if (site != 0x102ff0 || atomic_load(&native_gate.owner_site) != 0x101b0c)
        return 0;
    uintptr_t k1 = atomic_load(&k1ii_preview_camera);
    return k1 && k1 == __atomic_load_n((uintptr_t *)STAGE2_NATIVE_CAMERA_WORD,
                                       __ATOMIC_ACQUIRE);
}

static int native_claim_from(unsigned site, int budget)
{
    /* v131 session 67: this caller looks up "viewfinder", then enumerates the
     * whole tree on failure. K-1 II has no such widget. It held the camera
     * against three config requests and returned -1 on each stream start.
     * Use the audited caller's existing -1 exit before it claims the camera.
     * Its independent updateLivePreView path still owns the real PC-LV start,
     * frame fetch and all the usual admission and error checks. */
    if (site == STAGE2_VIEWFINDER_WAIT_RETURN) {
        uintptr_t known = atomic_load(&k1ii_preview_camera);
        if (known && known == __atomic_load_n((uintptr_t *)STAGE2_NATIVE_CAMERA_WORD,
                                               __ATOMIC_ACQUIRE)) {
            fprintf(stderr, "[stage2] K-1 II: skipping unsupported viewfinder widget scan\n");
            return -1;
        }
    }
    enum stage2_camera_operation op = STAGE2_CAMERA_CONTROL;
    if (site == STAGE2_PREVIEW_WAIT_RETURN)
        op = STAGE2_CAMERA_PREVIEW;
    else if (site == STAGE2_CONFIG_WAIT_RETURN)
        op = native_setting ? STAGE2_CAMERA_SET : STAGE2_CAMERA_CONFIG;

    /* budget is a poll count, not milliseconds: the loop sleeps pause_poll() once per
     * poll and pause_poll() is 2 ms. pgphoto passes 500 for AF, which is ~1 s -- while a
     * single config read was measured holding the gate for 2838 ms median / 4693 ms max on
     * the K-1 II (2026-12-03). So even with CONFIG now yielding to queued controls, AF can
     * still give up before the read in progress releases. Give CONTROL and SET a floor that
     * outlasts the longest observed legitimate config read; pgphoto's own larger budgets are
     * never reduced. STAGE2_GATE_WAIT_FLOOR_POLLS overrides it for diagnostics only.
     *
     * This does not weaken mutual exclusion: no claim is stolen here, the waiter simply
     * keeps polling instead of returning -1. The cost of a wrong guess is a slower failure,
     * never two threads driving the camera at once. */
    if ((op == STAGE2_CAMERA_CONTROL || op == STAGE2_CAMERA_SET) &&
        !keep_stock_af_wait(site)) {
        static atomic_int floor_polls = -1;
        if (floor_polls < 0) {
            const char *e = getenv("STAGE2_GATE_WAIT_FLOOR_POLLS");
            long v = e ? strtol(e, NULL, 10) : 0;
            floor_polls = (v > 0) ? (int)v : 2500;   /* 2500 * 2 ms = 5 s */
        }
        if (budget < floor_polls)
            budget = floor_polls;
    }

    int ret = stage2_camera_claim(&native_gate, (uintptr_t *)STAGE2_NATIVE_CAMERA_WORD,
                                  (unsigned *)STAGE2_NATIVE_BUSY_WORD, syscall(SYS_gettid),
                                  site, op, budget, native_poll_pause);
    if (ret < 0 && op != STAGE2_CAMERA_PREVIEW) {
        /* held_ms is meaningless with no owner: lease_started_ms is 0, so the
         * subtraction yields the whole uptime and reads like a 6-hour hold.
         * Report it only when a claim is actually live. */
        unsigned owner = atomic_load(&native_gate.owner_tid);
        unsigned held = owner ? stage2_camera_now_ms() - atomic_load(&native_gate.lease_started_ms) : 0;
        /* Wall clock on the refusal line only, appended at the end. Every timing
         * decision in this shim is monotonic (#125) and must stay that way -- but
         * Clog carries no timestamps at all, so a refusal cannot be placed next to
         * the Mlog camera traffic that caused it. That is what blocks defect A: we
         * know a config claim was held 4818 ms, not by whom. Mlog stamps with the
         * device's own clock reading (UTC here), so gmtime_r lines up with it
         * without a TZ dependency.
         *
         * Position matters. scripts/probe-config-gate.py and
         * scripts/stress-config-gate.py both match the literal
         * "admission refused: site=... kind=..." prefix. Inserting a field before
         * site= makes both regexes match nothing, and a gate probe that finds zero
         * refusals reports a clean pass -- a silent false negative, which is worse
         * than the missing timestamp it was meant to fix. So the new field goes
         * last, where neither parser looks. */
        char stamp[24];
        struct timespec wall;
        struct tm tm_utc;
        if (clock_gettime(CLOCK_REALTIME, &wall) == 0 && gmtime_r(&wall.tv_sec, &tm_utc))
            strftime(stamp, sizeof stamp, "%H:%M:%S", &tm_utc);
        else
            stamp[0] = '\0';
        fprintf(stderr, "[stage2] camera admission refused: site=%x kind=%u owner_site=%x "
                "last_owner_kind=%u generation=%u camera_present=%u budget=%d "
                "tid=%d owner_tid=%d depth=%u held_ms=%u stolen=%u t=%s\n", site, (unsigned)op,
                atomic_load(&native_gate.owner_site), atomic_load(&native_gate.owner_kind),
                atomic_load(&native_gate.generation),
                __atomic_load_n((uintptr_t *)STAGE2_NATIVE_CAMERA_WORD, __ATOMIC_ACQUIRE) != 0,
                budget, (int)syscall(SYS_gettid), owner,
                atomic_load(&native_gate.owner_depth), held,
                atomic_load(&native_gate.leases_stolen), stamp);
    }
    return ret;
}

/* Diagnostic kill-switch (STAGE2_NATIVE_GATE=0).  Default ON: with the variable
 * unset or anything other than "0" the gate behaves exactly as it always has, so
 * a release build is unchanged.  Setting it to 0 admits unconditionally and is
 * purely a means of attributing a failure to our gate versus the camera.
 *
 * Why THIS GATE cannot be the source of a delivery -110 (static, verifiable):
 * stage2_camera_claim() manipulates only this shim's own atomics and the legacy
 * busy word -- container/stage2_policy.c contains no gp_* call at all.  A refusal
 * here returns -1 to pgphoto's native waitCameraIdle, never a gphoto error code.
 * So toggling this switch cannot change whether a given -110 belongs to the core.
 *
 * Do not over-generalize that into "no shim can synthesize -110": three of them
 * can -- capture_preview (:771), gp_camera_init (:1158) and get_single_config via
 * stage2_reject_empty_choice_widget (:1646).  Attribution must be done per call
 * site.  For the viewfinder refusal cited below, none of those three is on the
 * path; see docs/evidence/k1ii-v122-full-round-plan-20261201/.../HANDOVER.md §10.
 *
 * A run with STAGE2_NATIVE_GATE=0 on the K-1 II (2026-12-01) was also observed to
 * log zero "admission refused" lines while delivery still failed instantly with
 * -110.  That observation was never persisted (Clog rotated), so it is supporting
 * colour only -- the argument above does not depend on it.  See
 * docs/evidence/k1ii-v122-full-round-plan-20261201/.../HANDOVER.md §10.
 *
 * This switch is an attribution aid, not a fix, and must never be shipped
 * disabled: disabling the gate removes a real safety property (it exists so two
 * threads cannot drive the native camera at once).
 *
 * Safe to toggle at runtime: when nothing was claimed, the release path in
 * native_set_camera_status is a no-op, so skipping the claim cannot corrupt gate
 * state.
 */
static int native_gate_enabled(void)
{
    const char *e = getenv("STAGE2_NATIVE_GATE");
    return !e || strcmp(e, "0") != 0;
}

static int native_wait_camera_idle(int budget)
{
    if (!native_gate_enabled())
        return 0;
    return native_claim_from((uintptr_t)__builtin_return_address(0), budget);
}

static void native_set_camera_status(int busy)
{
    /* The stock BUSY call confirms an already acquired claim. Only the
     * acquiring thread may publish IDLE, even if the session reinitializes. */
    if (!busy)
        stage2_camera_release(&native_gate, (unsigned *)STAGE2_NATIVE_BUSY_WORD,
                              syscall(SYS_gettid));
}

static int native_set_camera_config(int key, char *value)
{
    /* Stock calls this exact operation with command 31. Arbitration now
     * suppresses competing previews without modifying client preview demand. */
    typedef int (*config_fn)(int, char *, int);
    native_setting++;
    int ret = ((config_fn)(uintptr_t)STAGE2_CONFIG_COMMAND)(key, value, 31);
    native_setting--;

    /* Opt-in SET tracing (STAGE2_SET_TRACE=1).
     *
     * An earlier version of this comment claimed pgphoto rejects K-1 II writes with -2110 because
     * getLocalCameraParamInfo accepts only configType <= 3, 7 and 8. That is refuted by measurement:
     * the traced keys are EV=2, shutter=3 and aperture=7 AND 8 -- every one inside that accepted set,
     * so that gate rejects none of them. Do not re-derive it; see docs/KNOWN-FALSE-ALARMS.md.
     *
     * What this shim does answer is whether a request reached the core at all: the fprintf sits AFTER
     * the call, so a refusal with no corresponding line was rejected by pgphoto before entering
     * libgphoto2, and a refusal WITH a line came from below. Trace lines repeat verbatim, so correlate
     * by counting occurrences -- diffing sets of identical strings silently reports "no new line" for
     * a write that did reach the driver.
     *
     * Measured on a healthy K-1 II (health proven by a real capture, not --probe): shutter writes do
     * succeed. They are not value-specific (index 25 failed 5/5 in one session and succeeded 5/5 in
     * another) and not preview-state dependent in the direction the 21 Nov handover claimed (interleaved
     * sweep: preview ON 24/24 ok, preview OFF 22/24 ok). The one reliable pattern is that failures
     * cluster at the start of a fresh session, and after a device reboot three consecutive fresh
     * sessions ran 12/12 with every write traced. So -2110 is transient, not a permanent refusal.
     *
     * Off by default: it prints once per SET, and a SET is a real camera write. */
    if (getenv("STAGE2_SET_TRACE"))
        fprintf(stderr, "[stage2] setCameraConfig key=%d value=\"%s\" ret=%d tid=%d\n",
                key, value ? value : "(null)", ret, (int)syscall(SYS_gettid));

    return ret;
}
#endif

/* Network workers and queued controls can only request a slower cadence.
 * Only the camera owner changes the actual interval. */
static atomic_uint preview_pressure;
#ifdef STAGE2_PREVIEW_REFRESH_RETURN
/* These entry stubs replay only the three verified ARM stack instructions
 * displaced by stage2_patch.py. All vendor work still runs in pgphoto. */
extern int stock_deal_camera_control_handler(int, char *, void **);
extern int stock_getCameraConfigInfoAndUpdate(int, void **, int);
extern int stock_check_client_status(void *);

static _Atomic uintptr_t paced_camera;
static atomic_uint last_preview_poll;
static atomic_uint iso_retry_generation;
static atomic_uint stream_recheck;
/* dealCameraConfig at fd5d0, fd85c, fd878 and fd8dc. This is a private
 * copy of pgphoto's reply, never the driver's widget or the shared buffer. */
struct shutter_reply {
    int readonly;
    char name[64], index[64], value[64], choices[2048];
    int type, reserved[3];
};
_Static_assert(sizeof(struct shutter_reply) == STAGE2_CONFIG_BYTES, "pgphoto config ABI");
static _Thread_local union {
    max_align_t align;
    struct shutter_reply shutter;
    unsigned char bytes[STAGE2_CONFIG_BYTES];
} config_reply;

static int paced_session(void)
{
    uintptr_t camera = atomic_load(&paced_camera);
    return camera && camera == __atomic_load_n((uintptr_t *)STAGE2_NATIVE_CAMERA_WORD,
                                               __ATOMIC_ACQUIRE) && native_gate_enabled();
}

/* Only updateCaptureInfo's call to myAtol. The native ABI returns a
 * soft-float value in r0. Keep the descriptor, menu indices and every
 * other caller untouched, including the stock parser for ratios. */
#ifdef STAGE2_STOCK_SHUTTER_SECONDS
static float shutter_seconds(const char *text)
{
    if (paced_session() && *text && strlen(text) <= 4 &&
        strspn(text, "0123456789") == strlen(text))
        return (float)atoi(text);
    if (paced_session() && strspn(text, "0123456789") == 2 &&
        (text[2] == ':' || text[2] == '-') &&
        text[3] >= '0' && text[3] <= '5' &&
        text[4] >= '0' && text[4] <= '9' && !text[5]) {
        unsigned minutes = (text[0] - '0') * 10 + text[1] - '0';
        return (float)(minutes * 60 + (text[3] - '0') * 10 + (text[4] - '0'));
    }
    return ((float (*)(const char *))STAGE2_STOCK_SHUTTER_SECONDS)(text);
}
#endif

struct shutter_mode {
    unsigned dial, step, seconds;
    int timer, changeable, software;
};

static int shutter_conditions(void *camera, struct shutter_mode *mode);

static int parse_shutter_mode(const char *s, struct shutter_mode *m)
{
    const char *dial = strstr(s, "; exposure-mode-raw=");
    const char *step = strstr(s, "; exposure-step=");
    const char *timer = strstr(s, "; bulb-seconds=");
    unsigned den;
    char end;
    if (!dial || !step || !timer ||
        sscanf(dial, "; exposure-mode-raw=%u%c", &m->dial, &end) != 2 || end != ';' ||
        sscanf(step, "; exposure-step=%u%c", &m->step, &end) != 2 || end != ';' ||
        sscanf(timer, "; bulb-seconds=%u/%u%c", &m->seconds, &den, &end) != 3 || end != ';' ||
        !strstr(s, "; task-changing=no;"))
        return -110;
    m->timer = strstr(s, "; bulb-timer=yes;") != NULL;
    m->software = strstr(s, "; software-bulb=yes;") != NULL;
    if (m->software && (m->timer || (m->dial != 9 && m->dial != 12)))
        return -110;
    m->changeable = strstr(s, "; Tv-changeable=yes;") != NULL;
    if ((!m->timer && !strstr(s, "; bulb-timer=no;")) ||
        (!m->changeable && !strstr(s, "; Tv-changeable=no;")) ||
        (m->timer && (den != 1 || !m->seconds || m->seconds > 5999)))
        return -110;
    return 0;
}

/* Preserve camera indices. A mixed M descriptor in timed B is not a
 * timer menu. Only accept a genuine list of positive MM-SS entries
 * containing the active timer. No invented durations or KP-only speeds. */
static int timer_index(const char *choices, const char *current)
{
    int found = -1;
    for (int i = 0; *choices; i++, choices += 6) {
        if (strspn(choices, "0123456789") != 2 || choices[2] != '-' ||
            strspn(choices + 3, "0123456789") != 2 || choices[3] > '5' ||
            choices[5] != ',' || !strncmp(choices, "00-00", 5))
            return -1;
        if (!strncmp(choices, current, 5)) {
            if (found >= 0)
                return -1;
            found = i;
        }
    }
    return found;
}

/* Never publish a stale index after a mode change or removal of a
 * sentinel. Only an unambiguous exact label can repair the selection. */
static int selected_choice(struct shutter_reply *r)
{
    int found = -1;
    size_t length = strlen(r->value);
    const char *item = r->choices;
    for (int i = 0; *item; i++) {
        const char *end = strchr(item, ',');
        if (!end || end == item || ((end - item) == 5 && !strncmp(item, "00-00", 5)))
            return -110;
        if ((size_t)(end - item) == length && !memcmp(item, r->value, length)) {
            if (found >= 0)
                return -110;
            found = i;
        }
        item = end + 1;
    }
    if (found < 0)
        return -110;
    snprintf(r->index, sizeof(r->index), "%d", found);
    return 0;
}

/* SP_GetCameraShutter parses 00-20 as zero. Convert only validated
 * duration tokens, in place (always shorter), after matching driver indices. */
static void wire_seconds(char *list)
{
    char *dst = list;
    const char *src = list;
    while (*src) {
        size_t n = strcspn(src, ",");
        int comma = src[n] == ',';
        if (n == 5 && strspn(src, "0123456789") == 2 && src[2] == '-' &&
            src[3] <= '5' && strspn(src+3, "0123456789") == 2) {
            unsigned seconds = 60 * atoi(src) + atoi(src+3);
            dst += snprintf(dst, 6, "%u", seconds);
        } else {
            memmove(dst, src, n);
            dst += n;
        }
        src += n + comma;
        if (comma)
            *dst++ = ',';
    }
    *dst = 0;
}

static int project_shutter(struct shutter_reply *r, const struct shutter_mode *m)
{
    if (r->type != 5 && r->type != 6)
        return -6;
    if (!memchr(r->choices, 0, sizeof(r->choices)) || !r->choices[0] ||
        !memchr(r->value, 0, sizeof(r->value)) || !memchr(r->index, 0, sizeof(r->index)))
        return -110;
    /* gpManager copies current before checkParamInfo converts ':' to
     * '-' in the individual choices. Match against the wire spelling. */
    if (strlen(r->value) == 5 && r->value[2] == ':')
        r->value[2] = '-';
    /* Only a final zero sentinel can be removed without shifting command 31. */
    size_t len = strlen(r->choices);
    if (len > 6 && r->choices[len-7] == ',' && !strcmp(r->choices+len-6, "00-00,") &&
        strcmp(r->value, "00-00"))
        r->choices[len-6] = 0;
    if (m->software) {
        /* Only the matched driver exposes these local presets. Never
         * turn a raw M list into a duration or send its index to Tv. */
        if (strlen(r->value) != 5 || timer_index(r->choices, r->value) < 0)
            return -110;
        return selected_choice(r);
    }
    if (m->timer || m->dial == 9 || m->dial == 12) {
        char current[24] = "Bulb";
        if (m->timer)
            snprintf(current, sizeof(current), "%02u-%02u", m->seconds / 60, m->seconds % 60);
        int index = m->timer && m->changeable ? timer_index(r->choices, current) : -1;
        if (index < 0) {
            r->readonly = 1;
            snprintf(r->choices, sizeof(r->choices), "%s,", current);
            index = 0;
        }
        snprintf(r->index, sizeof(r->index), "%d", index);
        strcpy(r->value, current);
    } else if (!m->changeable) {
        r->readonly = 1;
    }
    return selected_choice(r);
}

/* The stock 1d5e8 comparison only checks the selected text and then
 * index. A dial or shutter-type change can preserve both. Compare the
 * complete published menu too, on the periodic producer thread only. */
static int compare_shutter(const char *current, const char *old)
{
    struct menu_snapshot { char choices[2048]; unsigned generation; int readonly; };
    static _Thread_local struct menu_snapshot previous[2];
    const struct shutter_reply *r = &config_reply.shutter;
    /* 1d4d4 is the key 0 (ISO) comparison. Keep independent state
     * when the same producer alternates between ISO and shutter. */
    if (current == r->value && paced_session() && memchr(r->choices, 0, sizeof(r->choices))) {
        struct menu_snapshot *last = &previous[!memcmp(r->name, "iso", 4)];
        unsigned now = atomic_load(&native_gate.generation);
        if (last->generation != now || last->readonly != r->readonly || strcmp(last->choices, r->choices)) {
            last->generation = now;
            last->readonly = r->readonly;
            strcpy(last->choices, r->choices);
            return 1;
        }
    }
    return strcmp(current, old);
}

#include "stage2_mjpeg.h"

/* Return PCs of the four verified send_stream calls in CALL_REDIRECTS.
 * Each worker starts with the HTTP response, even on fd reuse. Count
 * completed multipart writes, never infer what the client decoded. */
struct stream_stats {
    unsigned opened, last, frames, short_writes, slow, payload;
    int selected, fd;
    unsigned generation;
    size_t pending;
    char part[128];
};
static _Thread_local struct stream_stats stream;

static void stream_progress(uintptr_t pc, int fd, size_t size, unsigned start,
                            unsigned end, int partial)
{
    if (pc == 0x105858)
        stream = (struct stream_stats){.opened = start};
    if (partial)
        ++stream.short_writes;
    unsigned elapsed = end - start;
    if (elapsed >= 250) {
        atomic_store(&preview_pressure, 1);
        ++stream.slow;
    }
    if (pc == 0x105b04)
        stream.payload = size;
    if (pc == 0x105b6c && stream.payload) {
        unsigned gap = end - (stream.frames ? stream.last : stream.opened);
        ++stream.frames;
        if (stream.frames == 1 || stream.frames % 30 == 0)
            fprintf(stderr, "[stage2] stream fd=%d frames=%u bytes=%u gap_ms=%u age_ms=%u short=%u slow=%u\n",
                    fd, stream.frames, stream.payload, gap, end - stream.opened,
                    stream.short_writes, stream.slow);
        stream.last = end;
        stream.payload = 0;
    }
}

/* Each client owns its buffer. Stock send_stream tests only for <0
 * after each write, so a short payload otherwise eats the next boundary.
 * No waiting for EAGAIN, no retries on a closed peer, no SIGPIPE. */
static ssize_t stream_send(uintptr_t pc, int fd, const void *data, size_t size)
{
    unsigned start = stage2_camera_now_ms();
    size_t done = 0;
    unsigned interrupted = 0;
    int partial = 0;
    while (done < size) {
        ssize_t n = send(fd, (const char *)data + done, size - done, MSG_NOSIGNAL);
        if (n < 0 && errno == EINTR && interrupted++ < 4)
            continue;
        if (n <= 0) {
            int error = n < 0 ? errno : EPIPE;
            /* Closed peers cannot consume more frames. Only a stalled
             * write on that socket is evidence of transport pressure. */
            if ((error != EPIPE && error != ECONNRESET) ||
                stage2_camera_now_ms() - start >= 250)
                atomic_store(&preview_pressure, 1);
            fprintf(stderr, "[stage2] stream fd=%d sent=%zu/%zu errno=%d site=%lx frames=%u write_ms=%u\n",
                    fd, done, size, error, (unsigned long)pc, pc == 0x105858 ? 0 : stream.frames,
                    stage2_camera_now_ms() - start);
            errno = error;
            return -1;
        }
        done += n;
        if (done < size)
            partial = 1;
    }
    stream_progress(pc, fd, size, start, stage2_camera_now_ms(), partial);
    return (ssize_t)done;
}

static int stream_k1ii_session(void)
{
    uintptr_t k1 = atomic_load(&k1ii_preview_camera);
    return k1 && k1 == atomic_load(&paced_camera) && paced_session();
}

/* Only the worker for the selected test handset defers the part header.
 * Stock send_stream checks each return for <0. A failed conversion closes
 * that connection before any part header is committed. Never mix formats
 * across a camera change or fall back to sending a rejected JPEG. */
static ssize_t stream_part(uintptr_t pc, int fd, const void *data, size_t size)
{
    if (pc == 0x105858) {
        ssize_t n = stream_send(pc, fd, data, size);
        if (n >= 0) {
            stream.fd = fd;
            stream.selected = k1_mjpeg_peer(fd);
        }
        return n;
    }
    if (!stream.selected)
        return stream_send(pc, fd, data, size);
    unsigned generation = atomic_load(&native_gate.generation);
    if (pc == 0x105ae0 && !stream.frames && !stream.pending && !stream.payload) {
        /* The HTTP response may precede camera initialisation. */
        stream.generation = generation;
        stream.selected = stream_k1ii_session();
    }
    if (!stream.selected)
        return stream_send(pc, fd, data, size);
    if (fd != stream.fd || generation != stream.generation || !stream_k1ii_session())
        goto invalid;
    if (pc == 0x105ae0) {
        if (stream.pending || stream.payload || !size || size >= sizeof(stream.part))
            goto invalid;
        memcpy(stream.part, data, size);
        stream.pending = size;
        return (ssize_t)size;
    }
    if (pc == 0x105b6c && !stream.pending && stream.payload)
        return stream_send(pc, fd, data, size);
    if (pc != 0x105b04 || !stream.pending)
        goto invalid;

    /* Keep the timestamp and exact CRLF framing. Check the original length
     * before rewriting only its decimal digits. */
    static const char prefix[] = "Content-Type: image/jpeg\r\nContent-Length: ";
    char part[sizeof(stream.part)];
    int before = snprintf(part, sizeof(part), "%s%zu\r\nX-Timestamp: ", prefix, size);
    size_t saved = stream.pending;
    stream.pending = 0;
    if (before < 0 || (size_t)before + 4 >= saved ||
        memcmp(part, stream.part, before) || memcmp(stream.part + saved - 4, "\r\n\r\n", 4) ||
        memchr(stream.part + before, '\r', saved - before - 4) ||
        memchr(stream.part + before, '\n', saved - before - 4))
        goto invalid;

    /* Bound concurrent codec memory even on repeated connects. */
    static atomic_flag converting = ATOMIC_FLAG_INIT;
    if (atomic_flag_test_and_set(&converting)) {
        errno = EBUSY;
        return -1;
    }
    size_t length;
    unsigned char *jpeg = k1_mjpeg_422(data, size, &length);
    atomic_flag_clear(&converting);
    if (!jpeg) {
        fprintf(stderr, "[stage2] K-1 II 422 preview rejected before part header\n");
        goto invalid;
    }
    int after = snprintf(part, sizeof(part), "%s%zu\r\nX-Timestamp: ", prefix, length);
    size_t suffix = saved - before;
    if (after < 0 || (size_t)after + suffix > sizeof(part) ||
        generation != atomic_load(&native_gate.generation) || !stream_k1ii_session()) {
        free(jpeg);
        goto invalid;
    }
    memcpy(part + after, stream.part + before, suffix);
    int ok = stream_send(0x105ae0, fd, part, after + suffix) >= 0 &&
             stream_send(pc, fd, jpeg, length) >= 0;
    int error = errno;
    free(jpeg);
    if (!ok) {
        errno = error;
        return -1;
    }
    if (!stream.frames)
        fprintf(stderr, "[stage2] K-1 II 422 preview fd=%d 720x480 input=%zu output=%zu\n",
                fd, size, length);
    return (ssize_t)size;
invalid:
    errno = EPROTO;
    return -1;
}

static ssize_t stream_write(int fd, const void *data, size_t size)
{
    return stream_part((uintptr_t)__builtin_return_address(0), fd, data, size);
}


/* Only the native camera owner touches this snapshot. Reject a queued
 * index if the dial/step or advertised choices changed since the read. */
struct shutter_menu {
    unsigned generation, dial, step;
    int readonly, software, timer;
    char choices[2048];
};
static struct shutter_menu shutter_menu;

/* Issue #420: publish the cached exposure-mode dial so a diagnostic can read the
 * same number the loader used without claiming the USB interface. The loader is an
 * in-process shim with no socket of its own, and pgphoto refuses a second instance,
 * so scripts/canary-probe.py's only prior path was a fresh gphoto2 session over SSH
 * -- which loses at USB claim on a live body (-53) before any PTP transaction starts.
 * The value is written to STAGE2_USB_BINDING_DIR (the same run dir pgphoto.wrapper.in
 * exports and the binding marker already lives in, /var/run on the head), atomically
 * via tmp+rename so polaris-httpd never reads a half-written file. It is labelled a
 * cache with its generation and wall-clock stamp; it is a timing hint only and must
 * never become an admission decision, exactly like the owner snapshot above. */
static void publish_exposure_cache(const struct shutter_mode *mode, unsigned generation,
                                   int readonly)
{
    const char *run_dir = getenv("STAGE2_USB_BINDING_DIR");
    if (!run_dir || !mode)
        return;

    struct timespec wall;
    unsigned long long epoch_ms = 0;
    if (clock_gettime(CLOCK_REALTIME, &wall) == 0)
        epoch_ms = (unsigned long long)wall.tv_sec * 1000ULL + (unsigned long long)(wall.tv_nsec / 1000000);

    char body[512];
    int length = snprintf(body, sizeof(body),
                          "exposure_mode_raw=%u\nstep=%u\nseconds=%u\ntimer=%d\n"
                          "changeable=%d\nsoftware=%d\nreadonly=%d\ngeneration=%u\n"
                          "cached_at_epoch_ms=%llu\n",
                          mode->dial, mode->step, mode->seconds, mode->timer,
                          mode->changeable, mode->software, readonly, generation, epoch_ms);
    if (length <= 0 || (size_t)length >= sizeof(body))
        return;

    char tmp[512], final[512];
    int n = snprintf(final, sizeof(final), "%s/exposure-mode-cache", run_dir);
    if (n <= 0 || (size_t)n >= sizeof(final))
        return;
    n = snprintf(tmp, sizeof(tmp), "%s/exposure-mode-cache.tmp.%d", run_dir, (int)getpid());
    if (n <= 0 || (size_t)n >= sizeof(tmp))
        return;

    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
        return;
    size_t off = 0;
    while (off < (size_t)length) {
        ssize_t w = write(fd, body + off, (size_t)length - off);
        if (w <= 0) { close(fd); unlink(tmp); return; }
        off += (size_t)w;
    }
    if (fsync(fd) != 0) { /* best effort: a lost fsync only delays the next refresh */ }
    close(fd);
    if (rename(tmp, final) != 0)
        unlink(tmp);
}

static int shutter_command(int command, char *name, void **out, unsigned generation)
{
    char key[] = "shutterspeed";
    void *raw = NULL;
    struct shutter_mode mode;
    struct shutter_reply reply;
    if (command == 29)
        *out = NULL;
    int ret = stock_deal_camera_control_handler(29, key, &raw);
    if (ret || !raw)
        return ret ? ret : -110;
    memcpy(&reply, raw, sizeof(reply));
    if (!paced_session() || generation != atomic_load(&native_gate.generation))
        return -110;
    ret = shutter_conditions((void *)atomic_load(&paced_camera), &mode);
    if (!ret)
        ret = project_shutter(&reply, &mode);
    if (!ret) {
        wire_seconds(reply.value);
        wire_seconds(reply.choices);
        ret = selected_choice(&reply);
    }
    if (ret || generation != atomic_load(&native_gate.generation) || !paced_session() ||
        atomic_load(&native_gate.owner_tid) != (unsigned)syscall(SYS_gettid))
        return ret ? ret : -110;
    int changed = generation != shutter_menu.generation || mode.dial != shutter_menu.dial ||
        mode.step != shutter_menu.step || mode.software != shutter_menu.software ||
        mode.timer != shutter_menu.timer || reply.readonly != shutter_menu.readonly ||
        strcmp(reply.choices, shutter_menu.choices);
    if (changed || command == 31)
        fprintf(stderr, "[stage2] shutter dial=%u step=%u tv=%d timer=%d rd=%d current=%s command=%d changed=%d\n",
                mode.dial, mode.step, mode.changeable, mode.timer, reply.readonly, reply.value, command, changed);
    if (command == 31) {
        const char *index = name + sizeof(key);
        if (changed || reply.readonly || !*index || strspn(index, "0123456789") != strlen(index))
            return -6;
        unsigned count = 0;
        for (const char *c = reply.choices; *c; c++)
            count += *c == ',';
        if (strtoul(index, NULL, 10) >= count)
            return -6;
        return stock_deal_camera_control_handler(command, name, out);
    }
    shutter_menu.generation = generation;
    shutter_menu.dial = mode.dial;
    shutter_menu.step = mode.step;
    shutter_menu.readonly = reply.readonly;
    shutter_menu.software = mode.software;
    shutter_menu.timer = mode.timer;
    strcpy(shutter_menu.choices, reply.choices);
    /* #420: mirror the just-updated cache to disk for a non-USB reader. Only the
     * native owner reaches here (owner_tid was verified above), so this is the
     * authoritative value, not a stale copy. */
    publish_exposure_cache(&mode, generation, reply.readonly);
    config_reply.shutter = reply;
    *out = config_reply.bytes;
    return 0;
}

/* v134 C5:1306 and C7:5678: preview startup took 1472/1660 ms.
 * The explicit shutter list gave up after ~1 s and pgphoto sent an
 * empty local list as success. Allow one 2 s interval only for that
 * overlap. The owner snapshot is a timing hint, never an admission. */
static int config_wait_polls(int read, const char *name)
{
    if (read && name) {
        if (!strcmp(name, "imageformat"))
            return 2500;
        /* v135 C5:5452-5456: ISO falls back to a local value after a
         * one-second preview collision. Apply the same bound as Tv. */
        if ((!strcmp(name, "shutterspeed") || !strcmp(name, "iso") ||
             !strcmp(name, "whitebalance")) &&
            atomic_load(&native_gate.owner_site) == STAGE2_PREVIEW_WAIT_RETURN) {
            uintptr_t k1 = atomic_load(&k1ii_preview_camera);
            if (k1 && k1 == atomic_load(&paced_camera))
                return 1000;
        }
    }
    return 500;
}

static int handle_camera_command(uintptr_t caller, int command, char *name, void **out)
{
    if (!paced_session())
        return stock_deal_camera_control_handler(command, name, out);

    /* Stock clears the 2260-byte global result at 100534 BEFORE its wait,
     * releases at 100658 and returns the pointer only at 1006e0. Hold an
     * outer claim around that entire operation, including the copy. */
    unsigned generation = atomic_load(&native_gate.generation);
    int read = caller == STAGE2_CONFIG_READ_RETURN && command == 29;
    int format = read && name && !strcmp(name, "imageformat");
    unsigned start = stage2_camera_now_ms();
    if (native_claim_from(STAGE2_CONFIG_WAIT_RETURN, config_wait_polls(read, name)) < 0) {
        atomic_store(&preview_pressure, 1);
        if (read && name && !strcmp(name, "iso"))
            atomic_store(&iso_retry_generation, generation);
        if (read)
            fprintf(stderr, "[stage2] read refused key=%s generation=%u fresh=0 wait_ms=%u\n",
                    name ? name : "?", generation, stage2_camera_now_ms() - start);
        return -2110; /* Same as the stock handler's failed wait. */
    }
    unsigned admitted = stage2_camera_now_ms();
    int ret = -2110;
    if (generation == atomic_load(&native_gate.generation) && paced_session()) {
        int shutter = name && ((read && out && !strcmp(name, "shutterspeed")) ||
            (command == 31 && !strncmp(name, "shutterspeed=", sizeof("shutterspeed"))));
        if (shutter)
            ret = shutter_command(command, name, out, generation);
        else
            ret = stock_deal_camera_control_handler(command, name, out);
        if (!shutter && read && ret == 0 && out) {
            if (!*out || generation != atomic_load(&native_gate.generation) ||
                !paced_session() || atomic_load(&native_gate.owner_tid) != (unsigned)syscall(SYS_gettid)) {
                *out = NULL;
                ret = -2110;
            } else {
                memcpy(config_reply.bytes, *out, sizeof(config_reply.bytes));
                *out = config_reply.bytes;
            }
        }
    }
    if (read && name && !strcmp(name, "iso") && !ret && out && *out) {
        unsigned pending = generation;
        if (atomic_compare_exchange_strong(&iso_retry_generation, &pending, 0))
            fprintf(stderr, "[stage2] read recovered key=iso generation=%u fresh=1\n", generation);
    }
    native_set_camera_status(0);
    unsigned elapsed = stage2_camera_now_ms() - admitted;
    if (admitted - start >= 500 || elapsed >= 500)
        atomic_store(&preview_pressure, 1);
    if (read && (format || elapsed >= 500 || admitted - start >= 500 ||
                 (name && !strcmp(name, "shutterspeed") && ret)))
        fprintf(stderr, "[stage2] read key=%s generation=%u wait_ms=%u call_ms=%u ret=%d\n",
                name ? name : "?", generation, admitted - start, elapsed, ret);
    return ret;
}

static int native_camera_command(int command, char *name, void **out)
{
    return handle_camera_command((uintptr_t)__builtin_return_address(0), command, name, out);
}

/* updateCameraInfos runs on the frame producer itself. At 1d48c it reads
 * ISO, WB, shutter, EV and aperture in series. A non-zero result takes
 * 1d4ac -> 1d744, skipping just that publication. Keep all five in rotation,
 * with at least one normal preview interval between background reads.
 * Never suppress an explicit list read, a write, or the separate format poll. */
struct refresh_cursor {
    unsigned generation, next, last;
    int pacing, priority_used;
};
static _Thread_local struct refresh_cursor refresh;

static int read_camera_info(uintptr_t caller, int key, void **out, int update)
{
    if (caller != STAGE2_PREVIEW_REFRESH_RETURN || update || !paced_session())
        return stock_getCameraConfigInfoAndUpdate(key, out, update);
    unsigned now = stage2_camera_now_ms();
    unsigned poll = atomic_load(&last_preview_poll);
    unsigned generation = atomic_load(&native_gate.generation);
    if (refresh.generation != generation)
        refresh = (struct refresh_cursor){ .generation = generation };
    /* Key 0 opens every sweep. A single long read must not age out the
     * preview marker midway through it and admit the four remaining reads. */
    if (key == 0) {
        int active = now && poll && now - poll <= 3000;
        if (active && !refresh.pacing)
            refresh.last = now;
        refresh.pacing = active;
    }
    /* K-1 II, v134 session 3: periodic key 8 ("f-number") spends
     * 4.3-5.4 s failing on the frame producer. The same body advertises
     * "aperture" (7) and serves it on 275. Stock compares both keys at
     * 1d624/1d630 and updates the same field at 1e1b8. Change only this
     * lookup, including the sweep before the first preview poll. */
    if (key == 8) {
        uintptr_t k1 = atomic_load(&k1ii_preview_camera);
        if (k1 && k1 == atomic_load(&paced_camera))
            key = 7;
    }
    if (!refresh.pacing)
        return stock_getCameraConfigInfoAndUpdate(key, out, update);
    static const int keys[] = {0, 1, 3, 2, 8};
    /* Spend the next available slot on a refused ISO read, at most
     * every other slot. Resume rotation even if ISO keeps failing. */
    int priority = key == 0 && refresh.next && !refresh.priority_used &&
        generation && atomic_load(&iso_retry_generation) == generation;
    if (now - refresh.last < 2000 || (!priority && keys[refresh.next] != (key == 7 ? 8 : key)) ||
        atomic_load(&native_gate.waiting_controls) || atomic_load(&native_gate.owner_tid))
        return -2110;
    int ret = stock_getCameraConfigInfoAndUpdate(key, out, update);
    refresh.last = stage2_camera_now_ms();
    refresh.priority_used = priority;
    if (!priority)
        refresh.next = (refresh.next + 1) % (sizeof(keys) / sizeof(keys[0]));
    return ret;
}

static int native_camera_info(int key, void **out, int update)
{
    return read_camera_info((uintptr_t)__builtin_return_address(0), key, out, update);
}

static void wait_stream_window(void)
{
    const struct timespec delay = { .tv_sec = 1, .tv_nsec = 10000000 };
    nanosleep(&delay, NULL);
}

/* The original same-client check rejects ages 1..999 ms. Give one
 * reconnect a chance to age out, without holding any camera or socket
 * mutex. A still-active sender can refresh its timestamp and still win. */
static int stream_status(uintptr_t caller, void *client, void (*wait_window)(void))
{
    unsigned generation = atomic_load(&native_gate.generation);
    int refused = stock_check_client_status(client);
    if (refused != 1 || caller != STAGE2_STREAM_CHECK_RETURN || !paced_session() ||
        atomic_exchange(&stream_recheck, 1))
        return refused;
    wait_window();
    if (generation == atomic_load(&native_gate.generation) && paced_session())
        refused = stock_check_client_status(client);
    atomic_store(&stream_recheck, 0);
    fprintf(stderr, "[stage2] stream recheck generation=%u refused=%d\n", generation, refused);
    return refused;
}

static int native_client_status(void *client)
{
    return stream_status((uintptr_t)__builtin_return_address(0), client, wait_stream_window);
}
#endif

static void slot_store(uintptr_t slot_vaddr, void *val)
{
    *(volatile uintptr_t *)slot_vaddr = (uintptr_t)val;   /* plain RW data store */
}

/* ===========================================================================
 * SHIM #1 -- Benro storageType@+0x1c populator (interop; MIT).
 * ---------------------------------------------------------------------------
 * Root cause of the full-stack `storage:0 -> capture fail` regression:
 * Benro's proprietary `struct _Camera` tail carries an `int storageType` at
 * byte offset +0x1c that Benro's IN-FIRMWARE modified libgphoto2 driver wrote
 * (2 == card present) but NO upstream libgphoto2 build of ANY version writes.
 * With the full 2.5.34 core the field stays calloc-0, so Benro's app
 * `getCameraStorageStatus()` -- which reads `*(int*)((char*)camera + 0x1c)`
 * DIRECTLY (not through any gp_* call, so the read cannot be hooked) -- sees 0,
 * reports `storage:0`, calls `enableCaptureTarget(0,0)`, and Canon/Nikon
 * capture then has no card target and fails.  Single field, whole failure.
 *
 * Fix: wrap `gp_camera_init` (already in the trampolined boundary set).  After a
 * successful init we ask the core's own StorageInfo enumeration whether the
 * camera reports >=1 storage; if so we write storageType=2 into the tail field,
 * exactly what the in-firmware driver used to do.  The `_Camera` struct is
 * padded to 4140 B by the recipe, so +0x1c is safely in-bounds.  Default is
 * gated on get_storageinfo so a genuinely card-less camera is not misreported;
 * STAGE2_STORAGE_FORCE is an escape hatch that writes 2 after any successful
 * init (for the case where 2.5.34's own EOS StorageInfo returns 0 on-device).
 *
 * This ships NO proprietary content: it is one interop offset (0x1c), one
 * constant (2), and the standard public libgphoto2 API gp_camera_get_storageinfo.
 * ------------------------------------------------------------------------- */
#define STAGE2_BENRO_STORAGETYPE_OFF  0x1c   /* byte offset of int storageType */
#define STAGE2_BENRO_STORAGETYPE_CARD 2      /* Benro's "card present" value    */

/* The core handle the loader dlopen'd to fill slots -- the shim resolves the
 * REAL gp_camera_init / gp_camera_get_storageinfo from it (cached). */
static void *g_stage2_core = NULL;
typedef int (*stage2_gp_camera_init_fn)(void *camera, void *context);
typedef int (*stage2_gp_camera_get_storageinfo_fn)(void *camera, void **sifs_out,
                                                   int *count_out, void *context);
typedef int (*stage2_gp_camera_get_abilities_fn)(void *camera, void *abilities);
static stage2_gp_camera_init_fn            g_real_gp_camera_init = NULL;
static stage2_gp_camera_get_storageinfo_fn g_real_gp_camera_get_storageinfo = NULL;
static stage2_gp_camera_get_abilities_fn   g_real_gp_camera_get_abilities = NULL;

/* SHIM #4 (Pentax keep-live-view, issues #36/#55) -- extra core fns.  After a
 * successful gp_camera_init on a Pentax model we push the camlib's
 * `pentaxpclvkeep` toggle ON so camera_capture_preview() skips its per-frame
 * d035 teardown (pentax_restore_live_view) and PC live view stays running
 * across preview requests.  Without it, every failed Polaris preview request
 * tears down + restarts live view and re-enters the NoUpdateImage warmup
 * window -- the churn that starves the Wi-Fi radio (#55). */
typedef int (*stage2_gp_camera_get_single_config_fn)(void *camera, const char *name,
                                                     void **widget_out, void *context);
typedef int (*stage2_gp_widget_set_value_int_fn)(void *widget, const void *value);
static stage2_gp_camera_get_single_config_fn g_real_gp_camera_get_single_config = NULL;
static stage2_gp_widget_set_value_int_fn     g_real_gp_widget_set_value_int    = NULL;
/* Forward-declare the generic widget value getter (defined further down in the
 * SHIM #3 block) so the #121 preview-settle arming below can read the live-view
 * mode widget. The later definition carries the `= NULL` initializer. */
typedef int (*stage2_gp_widget_get_value_fn)(void *widget, void *value);
static stage2_gp_widget_get_value_fn g_real_gp_widget_get_value;
/* Reuses Shim #3's `g_real_gp_camera_set_single_config` (defined further down,
 * in the SHIM #3 block) as the put-handler entry that copies the toggle into
 * params->pentax.keep_live_view.  Forward-declare here so this file compiles
 * top-to-bottom; the later definition carries the `= NULL` initializer. */
typedef int (*stage2_gp_camera_set_single_config_fwd_fn)(void *camera,
                                                        const char *name,
                                                        void *widget,
                                                        void *context);
static stage2_gp_camera_set_single_config_fwd_fn
    g_real_gp_camera_set_single_config;

/* CameraAbilities starts with char model[128] in libgphoto2 2.5.34.  The
 * patcher pins and validates that source version.  Use an over-sized, aligned
 * buffer so this loader does not acquire a compile-time dependency on target
 * libgphoto2 headers while still letting the public getter write its full
 * structure safely. */
static int stage2_camera_uses_r5_shims(void *camera)
{
    union {
        max_align_t alignment;
        unsigned char bytes[4096];
    } abilities;

    if (!g_real_gp_camera_get_abilities && g_stage2_core)
        g_real_gp_camera_get_abilities = (stage2_gp_camera_get_abilities_fn)
            dlsym(g_stage2_core, "gp_camera_get_abilities");
    if (!g_real_gp_camera_get_abilities || !camera)
        return 0;

    memset(&abilities, 0, sizeof(abilities));
    if (g_real_gp_camera_get_abilities(camera, &abilities) != 0)
        return 0;
    abilities.bytes[127] = '\0';
    return stage2_model_uses_r5_shims((const char *)abilities.bytes);
}

/* SHIM #4 model gate: any Pentax/Ricoh body (the keep-live-view widget only
 * exists for vendor-mode Pentax models).  Reuses the abilities read from the
 * same core handle. */
static int stage2_camera_uses_pentax_keep_lv(void *camera)
{
    union {
        max_align_t alignment;
        unsigned char bytes[4096];
    } abilities;

    if (!g_real_gp_camera_get_abilities && g_stage2_core)
        g_real_gp_camera_get_abilities = (stage2_gp_camera_get_abilities_fn)
            dlsym(g_stage2_core, "gp_camera_get_abilities");
    if (!g_real_gp_camera_get_abilities || !camera)
        return 0;

    memset(&abilities, 0, sizeof(abilities));
    if (g_real_gp_camera_get_abilities(camera, &abilities) != 0)
        return 0;
    abilities.bytes[127] = '\0';
    return stage2_model_uses_pentax_keep_lv((const char *)abilities.bytes);
}

/* Select the model-specific preview governor using the reported camera model. */
static int stage2_preview_model(void *camera)
{
    union {
        max_align_t alignment;
        unsigned char bytes[4096];
    } abilities;

    if (!g_real_gp_camera_get_abilities && g_stage2_core)
        g_real_gp_camera_get_abilities = (stage2_gp_camera_get_abilities_fn)
            dlsym(g_stage2_core, "gp_camera_get_abilities");
    if (!g_real_gp_camera_get_abilities || !camera)
        return 0;

    memset(&abilities, 0, sizeof(abilities));
    if (g_real_gp_camera_get_abilities(camera, &abilities) != 0)
        return 0;
    abilities.bytes[127] = '\0';
    const char *model = (const char *)abilities.bytes;
    if (stage2_model_is_k1_mark_ii(model))
        return 1;
    return stage2_model_is_k3_mark_iii(model) ? 3 : 0;
}

/* Issue #121: bounded per-session preview-settle window. When the camera is
 * already powered ON at app launch, the PTP session is in "SessionAlreadyOpened"
 * state (a previous process left it open) and PC live view may be active. The
 * app's immediate burst of concurrent preview + config traffic then hits that
 * unsafe transition and crashes (v10 retest: camera ON at start -> crash with no
 * user interaction; OFF->ON works because the camera appears after the runtime is
 * up). We arm a short settle window only when the session was ALREADY open at init
 * (live view active before we enabled keep-lv), so a fresh OFF->ON connection is
 * unaffected. While inside the window, preview fetches return GP_ERROR_CAMERA_BUSY
 * (non-terminal; the app renders it as "camera busy"/pending and retries) instead
 * of generating PTP traffic, giving the session time to settle before the next
 * real frame fetch. Bounded, not an arbitrary sleep: after the window the normal
 * on-demand gate resumes unchanged. */
/* Issue #125: all Pentax preview/capture timing state is an elapsed-duration /
 * readiness gate, so it must use a MONOTONIC clock, not wall clock.  Polaris can
 * acquire/correct time after boot (NTP); a backwards correction would make
 * `now - last_fetch` negative and satisfy `< min_interval` for far longer than
 * intended (or extend a cooldown), while a forwards correction would expire a
 * safety window immediately.  clock_gettime(CLOCK_MONOTONIC) is immune to both.
 * Wall clock is kept only for human-readable timestamps. */
static long long stage2_monotonic_ms(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        return 0;
    return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static long long stage2_monotonic_secs(void)
{
    return stage2_monotonic_ms() / 1000;
}

static int     g_pentax_session_was_open = 0;
static long long g_pentax_preview_settle_until = 0;
/* Issue #121: settle window length (seconds) after a session that was already
 * open at init. Default 5 s; set STAGE2_PENTAX_PREVIEW_SETTLE_SECS=0 to disable. */
#define STAGE2_PENTAX_PREVIEW_SETTLE_SECS_DEFAULT   5

/* SHIM #4 -- push `pentaxpclvkeep` ON for a Pentax session.  Best-effort: the
 * widget only exists once vendor mode is enabled, so a GP_ERROR_NOT_SUPPORTED
 * (or any non-OK) result is logged and swallowed; it never fails init. */
static void stage2_pentax_enable_keep_live_view(void *camera, void *context)
{
    if (!g_real_gp_camera_get_single_config && g_stage2_core)
        g_real_gp_camera_get_single_config =
            (stage2_gp_camera_get_single_config_fn)
                dlsym(g_stage2_core, "gp_camera_get_single_config");
    if (!g_real_gp_camera_set_single_config && g_stage2_core)
        g_real_gp_camera_set_single_config =
            (stage2_gp_camera_set_single_config_fwd_fn)
                dlsym(g_stage2_core, "gp_camera_set_single_config");
    if (!g_real_gp_widget_set_value_int && g_stage2_core)
        g_real_gp_widget_set_value_int = (stage2_gp_widget_set_value_int_fn)
            dlsym(g_stage2_core, "gp_widget_set_value");
    /* Issue #124: resolve gp_widget_get_value before the #121 settle probe uses
     * it. Without this, the forward-declared pointer is still NULL at camera-init
     * time (the later SHIM #3/#5 dlsym sites have not run yet), and the probe
     * calls a NULL function pointer -> crash -> pgphoto exit -> checkGphotoTask
     * restart loop (844 cycles observed on K-3 III / K-1 II). */
    if (!g_real_gp_widget_get_value && g_stage2_core)
        g_real_gp_widget_get_value = (stage2_gp_widget_get_value_fn)
            dlsym(g_stage2_core, "gp_widget_get_value");
    if (!g_real_gp_camera_get_single_config || !g_real_gp_camera_set_single_config ||
        !g_real_gp_widget_set_value_int) {
        fprintf(stderr, "[stage2] keep-lv: FATAL real get/set_single_config/"
                        "widget_set_value unresolved (core handle %p)\n",
                g_stage2_core);
        return;
    }

    void *widget = NULL;
    int ret = g_real_gp_camera_get_single_config(camera, "pentaxpclvkeep",
                                                 &widget, context);
    if (ret != 0) {                                  /* GP_OK == 0 */
        fprintf(stderr, "[stage2] keep-lv: pentaxpclvkeep widget unavailable "
                        "(ret=%d) -- leaving default per-frame teardown\n", ret);
        return;
    }

    /* Issue #121: if PC live view is ALREADY active (the camera was powered on
     * before this process, so the PTP session was already open), arm a bounded
     * preview-settle window. The app's immediate preview+config burst would
     * otherwise hit the SessionAlreadyOpened / live-view-active transition and
     * crash; returning "camera busy" for a few seconds lets it settle. A fresh
     * OFF->ON connection has d035=0 here, so it is unaffected. */
    {
        void *lvwidget = NULL;
        if (g_real_gp_camera_get_single_config(camera, "pentaxpclvmode",
                                               &lvwidget, context) == 0 &&
            lvwidget) {
            int lvval = 0;
            /* Issue #124: guard the NULL case -- if gp_widget_get_value could not
             * be resolved (helper unavailable), skip the optional settle probe
             * instead of calling a NULL pointer. Camera init must not become
             * fatal just because this best-effort probe cannot run. */
            if (g_real_gp_widget_get_value &&
                g_real_gp_widget_get_value(lvwidget, &lvval) == 0 && lvval == 1) {
                const char *settle_s = getenv("STAGE2_PENTAX_PREVIEW_SETTLE_SECS");
                int settle = STAGE2_PENTAX_PREVIEW_SETTLE_SECS_DEFAULT;
                if (settle_s && atoi(settle_s) >= 0)
                    settle = atoi(settle_s);
                if (settle > 0) {
                    g_pentax_session_was_open = 1;
                    g_pentax_preview_settle_until = stage2_monotonic_secs() + settle;
                    fprintf(stderr, "[stage2] keep-lv: PC live view already active "
                                    "(session was open before this process); arming "
                                    "%ds preview-settle window (issue #121)\n", settle);
                }
            }
        }
    }
    int on = 1;
    if (g_real_gp_widget_set_value_int(widget, &on) != 0) {
        fprintf(stderr, "[stage2] keep-lv: widget value set failed\n");
        return;
    }
    /* Route through the camlib's put handler (_put_Pentax_KeepLiveView), which
     * copies the toggle into params->pentax.keep_live_view -- that is the flag
     * camera_capture_preview() checks to skip its per-frame d035 teardown. */
    ret = g_real_gp_camera_set_single_config(camera, "pentaxpclvkeep", widget,
                                             context);
    if (ret != 0) {
        fprintf(stderr, "[stage2] keep-lv: set_single_config failed (ret=%d) -- "
                        "leaving default per-frame teardown\n", ret);
        return;
    }
    fprintf(stderr, "[stage2] keep-lv: pentaxpclvkeep ON for this session "
                    "(PC-LV stays running across preview requests)\n");
}

/* ===========================================================================
 * SHIM #5 -- Pentax preview backoff (issue #55).  Gated on STAGE2_PENTAX_PREVIEW_BACKOFF
 * (default ON; set =0 to A/B against the legacy unbounded loop).
 *
 * The camlib's per-frame retry is bounded (30 attempts / 1.5 s), but pgphoto's
 * OUTER preview-request loop is not: when PC-LV never yields a frame it calls
 * gp_camera_capture_preview back-to-back for hours, and that sustained PTP
 * traffic starves the Wi-Fi radio (#55).  This wrapper counts consecutive
 * GP_ERROR_TIMEOUT (-10) results (the exhausted-0xa008 terminal branch) and,
 * after STAGE2_PENTAX_PREVIEW_BACKOFF_MAX consecutive failures (default 3),
 * opens a cooldown window (STAGE2_PENTAX_PREVIEW_BACKOFF_SECS, default 30 s).
 * While inside the window the call returns GP_ERROR_CAMERA_BUSY immediately --
 * NON-BLOCKING by design (TA review of 446fbfd): no sleep is held inside the
 * intercepted camera call, so stop/cancel/restart never wait out a cooldown and
 * the session worker is not pinned.  Any non-timeout result resets the counter.
 *
 * On-demand gate (design principle: capture preview panes only when specifically
 * needed): at most one REAL frame fetch per STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS
 * (default 2 s); calls inside the window return GP_ERROR_CAMERA_BUSY (-110, a
 * non-terminal "camera busy" state) instead of generating PTP traffic.  This is
 * what makes preview OFF/low-traffic actually leave processing headroom for the
 * unit itself, and it sets up future on-demand uses (e.g. platesolving: grab a
 * frame when needed, then release). */
typedef int (*stage2_gp_camera_capture_preview_fn)(void *camera, void *file,
                                                  void *context);
static stage2_gp_camera_capture_preview_fn g_real_gp_camera_capture_preview = NULL;
static int  g_pentax_preview_timeouts = 0;
static long long g_pentax_preview_backoff_until = 0;
/* Issue #213: the cooldown branch below is entered once per preview poll, so a
 * single 30 s window produced hundreds of identical lines and buried every other
 * diagnostic in Clog (measured: 617 of 621 lines on one session).  Log each
 * window once and count the repeats instead -- the window, its length and how
 * many polls it suppressed are all still reported. */
static long long g_pentax_preview_cooldown_logged_until = 0;
static unsigned long g_pentax_preview_cooldown_suppressed = 0;
/* Issue #127: capability-disable for a permanent NOT_SUPPORTED preview result.
 * Once the body/mode reports preview unsupported, stop generating PTP traffic
 * (return the error directly) instead of retrying forever across cooldowns. */
static int g_pentax_preview_disabled = 0;
/* Issue #127 (TA follow-up): transport/session failure state, kept SEPARATE from
 * the transient preview backoff.  A NO_DEVICE / USB / I/O error means the current
 * session generation is unhealthy and needs a lifecycle rebind -- it must NOT be
 * folded into the transient "camera busy" cooldown, which would relabel the
 * terminal transport failure as GP_ERROR_CAMERA_BUSY and delay the rebind path.
 * While set, preview calls return the original terminal class (not CAMERA_BUSY)
 * without generating PTP traffic; a fresh/revalidated session generation (init)
 * clears it so real preview traffic can resume. */
static int  g_pentax_preview_session_unhealthy = 0;
static int  g_pentax_preview_last_terminal = 0;   /* the I/O / no-device code to surface */

/* Issue #269: defined with the empty-choice guard further down; forward-declared
 * so a successful init can clear per-control terminal disables. */
static void stage2_reset_empty_choice_state(void);

/* On-demand gate (design principle: capture preview panes only when specifically
 * needed, not as a side effect of periodic polling).  Live Clog analysis showed
 * ~4-5 frame fetches per app poll while PC-LV is active (~13k blocks / boot),
 * which starves the unit's own processing + radios.  This minimum-interval gate
 * caps real camera traffic at one frame per N seconds; calls inside the window
 * return GP_ERROR_CAMERA_BUSY (-110, "camera busy" -- a non-terminal state the
 * app already renders as pending) instead of hitting PTP.  Set =0 to disable. */
static long long g_pentax_preview_last_fetch = 0;
/* Only a successful, prompt fetch in this session earns the standard Pentax
 * interval. The slower K-1 II retry cadence still applies after a failure or
 * slow fetch. The v114 camera log measured two 31 KB frames at 4 ms each. */
static int g_k1ii_preview_prompt;
static unsigned preview_level, preview_quick;

static void preview_reset_rate(void)
{
    preview_level = preview_quick = 0;
}

/* Reserve at least half the fastest interval for controls and delivery.
 * Require two consecutive quick calls at each step, including after idle. */
static void preview_sample(int ret, long long elapsed)
{
    if (ret || elapsed < 0 || elapsed >= 125) {
        preview_reset_rate();
    } else if (preview_level < 3 && ++preview_quick == 2) {
        ++preview_level;
        preview_quick = 0;
    }
}

/* Issue #121: bounded per-session preview-settle window. When the camera is
 * already powered ON at app launch, the PTP session is in "SessionAlreadyOpened"
 * state (a previous process left it open) and PC live view may be active. The
 * app's immediate burst of concurrent preview + config traffic then hits that
 * unsafe transition and crashes (v10 retest: camera ON at start -> crash with no
 * user interaction; OFF->ON works because the camera appears after the runtime is
 * up). We arm a short settle window only when the session was ALREADY open at init
 * (live view active before we enabled keep-lv), so a fresh OFF->ON connection is
 * unaffected. While inside the window, preview fetches return GP_ERROR_CAMERA_BUSY
 * (non-terminal; the app renders it as "camera busy"/pending and retries) instead
 * of generating PTP traffic, giving the session time to settle before the next
 * real frame fetch. Bounded, not an arbitrary sleep: after the window the normal
 * on-demand gate resumes unchanged.  The state + default are declared above in
 * the SHIM #4 block (before stage2_pentax_enable_keep_live_view arms them). */

#define STAGE2_PENTAX_PREVIEW_BACKOFF_MAX_DEFAULT   3
#define STAGE2_PENTAX_PREVIEW_BACKOFF_SECS_DEFAULT  30
#define STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS_DEFAULT 2
/* Conservative retry interval following slow or failed K-1 II fetches. */
#define STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_K1II_SECS 8

/* GP result codes in this libgphoto2 (port-result.h / gphoto2-result.h). */
#define STAGE2_GP_ERROR_TIMEOUT (-10)   /* GP_ERROR_TIMEOUT */
#define STAGE2_GP_ERROR_CANCEL (-112)   /* GP_ERROR_CANCEL */
#define STAGE2_GP_ERROR_CAMERA_BUSY (-110) /* GP_ERROR_CAMERA_BUSY */
#define STAGE2_GP_ERROR_CAMERA_ERROR (-113) /* GP_ERROR_CAMERA_ERROR */
/* Issue #181 follow-up: PTP_RC_StoreFull (0x200c) translates to
 * GP_ERROR_FIXED_LIMIT_EXCEEDED (-8).  pgphoto's capture_generic() propagates
 * only an explicit allowlist of error codes -- -6, -3, -112, -115, -53, -60,
 * -110, -114 -- and -8 is not on it, so a full camera card falls through to
 * the download path and is reported to the client as a successful capture with
 * no file.  GP_ERROR_NO_SPACE (-115) IS on that list and is the semantically
 * correct code for a full card, so the wrapper can remap -8 onto it. */
#define STAGE2_GP_ERROR_FIXED_LIMIT_EXCEEDED (-8)   /* PTP_RC_StoreFull */
#define STAGE2_GP_ERROR_NO_SPACE (-115)             /* GP_ERROR_NO_SPACE */
/* CameraCaptureType from gphoto2-camera.h.  Only still-image capture is
 * subject to the shutter failure budget; movie/sound/preview-like extensions
 * must remain exact pass-through calls. */
#define STAGE2_GP_CAPTURE_IMAGE 0
/* GP_CAPTURE_VIDEO, mirrored so the companion guard's type check is testable
 * without pulling in libgphoto2 headers. */
#define STAGE2_GP_CAPTURE_VIDEO 1

/* Issue #128: the preview-settle window (armed only when the PTP session was
 * ALREADY open at init -- camera pre-powered, PC live view active) gates
 * PREVIEW traffic only.  CONFIG writes (set_config / set_single_config) are
 * deliberately NOT gated by the settle window: a state-changing write cannot
 * safely be discarded on the assumption that the caller will retry it.
 * Preview remains protected by the inline settle check in
 * stage2_shim_gp_camera_capture_preview below. */

static int stage2_shim_gp_camera_capture_preview(void *camera, void *file,
                                                void *context)
{
    if (!g_real_gp_camera_capture_preview && g_stage2_core)
        g_real_gp_camera_capture_preview =
            (stage2_gp_camera_capture_preview_fn)
                dlsym(g_stage2_core, "gp_camera_capture_preview");
    if (!g_real_gp_camera_capture_preview) {
        fprintf(stderr, "[stage2] preview-backoff: FATAL real "
                        "gp_camera_capture_preview unresolved (core handle %p)\n",
                g_stage2_core);
        return -1;                                   /* GP_ERROR */
    }

    const char *gate = getenv("STAGE2_PENTAX_PREVIEW_BACKOFF");
    if ((gate && strcmp(gate, "0") == 0) ||
        !stage2_camera_uses_pentax_keep_lv(camera))
        return g_real_gp_camera_capture_preview(camera, file, context);

    /* Issue #127: capability-disable.  A permanent GP_ERROR_NOT_SUPPORTED means
     * this body/mode cannot do PC live view; stop generating PTP traffic and
     * surface the error directly instead of retrying forever across cooldowns.
     * (A fresh session / restart re-arms it, since the flag is per-process.) */
    if (g_pentax_preview_disabled) {
        fprintf(stderr, "[stage2] preview: disabled after NOT_SUPPORTED -- "
                        "returning GP_ERROR_NOT_SUPPORTED without PTP traffic (issue #127)\n");
        return -6;                                   /* GP_ERROR_NOT_SUPPORTED */
    }

    /* Issue #127 (TA follow-up): transport/session failure state.  A NO_DEVICE /
     * USB / I/O error marked the current session generation unhealthy.  Until a
     * fresh/revalidated session generation exists (a successful init clears it),
     * keep returning the ORIGINAL terminal class -- never GP_ERROR_CAMERA_BUSY --
     * so the lifecycle/rebind path is not obscured and real preview traffic does
     * not resume against a dead port. */
    if (g_pentax_preview_session_unhealthy) {
        fprintf(stderr, "[stage2] preview: session unhealthy after I/O / no-device "
                        "(last ret=%d) -- returning the terminal class without PTP "
                        "traffic until a fresh/revalidated session generation (issue #127)\n",
                        g_pentax_preview_last_terminal);
        return g_pentax_preview_last_terminal;
    }

    /* Cooldown (NON-BLOCKING, per TA review of 446fbfd): a previous burst
     * exhausted the failure budget.  While inside the cooldown window we return
     * GP_ERROR_CAMERA_BUSY immediately instead of sleeping -- a blocking sleep
     * inside the intercepted call would make stop/cancel/restart wait up to the
     * full cooldown and hold the camera/session worker unnecessarily.  The
     * caller's next poll (or an explicit restart) simply finds the window over;
     * no thread is held, so lifecycle operations stay responsive. */
    if (g_pentax_preview_backoff_until) {
        long long now = stage2_monotonic_secs();
        if (now < g_pentax_preview_backoff_until) {
            int remain_s = (int)(g_pentax_preview_backoff_until - now);
            if (g_pentax_preview_cooldown_logged_until !=
                    g_pentax_preview_backoff_until) {
                g_pentax_preview_cooldown_logged_until =
                    g_pentax_preview_backoff_until;
                fprintf(stderr, "[stage2] preview-backoff: in cooldown (%ds left)"
                                " -- returning busy without blocking (repeat "
                                "logs for this window suppressed, issue #213)\n",
                        remain_s);
            } else {
                g_pentax_preview_cooldown_suppressed++;
            }
            return STAGE2_GP_ERROR_CAMERA_BUSY;
        }
        /* Window elapsed: report what it cost, once.  Keyed on the same value so
         * a summary can never be emitted for a window we did not log. */
        if (g_pentax_preview_cooldown_logged_until ==
                g_pentax_preview_backoff_until &&
                g_pentax_preview_cooldown_suppressed) {
            fprintf(stderr, "[stage2] preview-backoff: cooldown window elapsed "
                            "after %lu suppressed repeat poll(s) (issue #213)\n",
                    g_pentax_preview_cooldown_suppressed);
        }
        g_pentax_preview_cooldown_suppressed = 0;
        g_pentax_preview_cooldown_logged_until = 0;
    }

    /* Issue #121: bounded preview-settle window. Armed only when the PTP session
     * was ALREADY open at init (camera pre-powered, PC live view active). While
     * inside it, return "camera busy" instead of generating PTP traffic so the
     * app's startup preview+config burst does not hit the SessionAlreadyOpened /
     * live-view-active transition. Non-blocking: the next poll simply finds the
     * window over and proceeds through the normal on-demand gate. */
    if (g_pentax_session_was_open && g_pentax_preview_settle_until) {
        long long now = stage2_monotonic_secs();
        if (now < g_pentax_preview_settle_until) {
            int remain_s = (int)(g_pentax_preview_settle_until - now);
            fprintf(stderr, "[stage2] preview-settle: session was open at init; "
                            "%ds left before the first real frame fetch (issue #121)\n",
                            remain_s);
            return STAGE2_GP_ERROR_CAMERA_BUSY;
        }
        g_pentax_session_was_open = 0;
        g_pentax_preview_settle_until = 0;
    }

    /* Explicit intervals, including zero, retain their original meaning. */
#ifdef STAGE2_PREVIEW_REFRESH_RETURN
    if ((uintptr_t)camera == atomic_load(&paced_camera))
        atomic_store(&last_preview_poll, stage2_camera_now_ms());
#endif
    long long fetch_started = stage2_monotonic_ms();
    const char *mins = getenv("STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS");
    int fixed = mins && atoi(mins) >= 0;
    int model = fixed ? 0 : stage2_preview_model(camera);
    long long normal = 1000LL * STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS_DEFAULT;
    long long conservative = 1000LL * STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_K1II_SECS;
    long long interval = fixed ? 1000LL * atoi(mins) : normal;
    if (model) {
        if (atomic_exchange(&preview_pressure, 0) ||
            fetch_started - g_pentax_preview_last_fetch > 10000)
            preview_reset_rate();
        interval = model == 1 && !g_k1ii_preview_prompt ? conservative : normal >> preview_level;
    }
    if (interval && g_pentax_preview_last_fetch &&
        fetch_started - g_pentax_preview_last_fetch < interval)
        return STAGE2_GP_ERROR_CAMERA_BUSY;
    int k1ii_start = model == 1 && !g_pentax_preview_last_fetch;
    g_pentax_preview_last_fetch = fetch_started;

    int ret = g_real_gp_camera_capture_preview(camera, file, context);
    if (model) {
        long long completed = stage2_monotonic_ms();
        long long elapsed = fetch_started > 0 ? completed - fetch_started : -1;
        preview_sample(ret, elapsed);
        /* v141: starting PC-LV cost 1632 ms, subsequent frames 2–3 ms.
         * A successful first frame within the normal interval can start
         * the streak. Only a quick second fetch raises the rate. Pressure
         * or idle clears the streak before the next fetch. */
        if (k1ii_start && !ret && elapsed >= 125 && elapsed < normal)
            preview_quick = 1;
        long long next = normal >> preview_level;
        if (model == 1) {
            g_k1ii_preview_prompt = !ret && elapsed >= 0 && elapsed < normal;
            if (!g_k1ii_preview_prompt) {
                next = conservative;
                if (completed > fetch_started)
                    g_pentax_preview_last_fetch = completed;
            }
        }
        if (next != interval)
            fprintf(stderr, "[stage2] preview model=%d ret=%d elapsed_ms=%lld next_interval_ms=%lld\n",
                    model, ret, elapsed, next);
    }
    if (ret != 0) {
        /* Issue #127: classify the result BEFORE applying policy.  Collapsing
         * every non-zero result into one transient backoff is unsafe: a permanent
         * NOT_SUPPORTED must disable the operation (no endless retry), an I/O /
         * no-device / USB error signals a dead session that needs lifecycle
         * rebind (not a 30 s "camera busy" window), and only genuine transient
         * failures (timeout / camera-busy) belong in the bounded backoff. */
        int is_not_supported = (ret == -6);            /* GP_ERROR_NOT_SUPPORTED */
        int is_io_or_device  = (ret == -7) ||          /* GP_ERROR_IO */
                               ((ret <= -20) && (ret >= -70)); /* IO_* / USB / lock */

        if (is_not_supported) {
            g_pentax_preview_disabled = 1;
            fprintf(stderr, "[stage2] preview: NOT_SUPPORTED -- disabling PC live "
                            "view for this session/body (no further PTP traffic, issue #127)\n");
            return ret;
        }

        if (is_io_or_device) {
            /* Issue #127 (TA follow-up): a NO_DEVICE / USB / I/O error is a
             * TRANSPORT/SESSION failure, not a transient "camera busy".  Mark the
             * current session generation unhealthy and remember the terminal class
             * so subsequent calls keep surfacing it (never CAMERA_BUSY) until a
             * fresh/revalidated session generation exists.  Do NOT increment or arm
             * the transient preview backoff -- that would relabel the terminal
             * failure as busy and delay the lifecycle rebind path this issue was
             * opened for. */
            g_pentax_preview_session_unhealthy = 1;
            g_pentax_preview_last_terminal = ret;
            fprintf(stderr, "[stage2] preview: I/O / no-device error (ret=%d) -- "
                            "marking session generation unhealthy; will keep returning "
                            "the terminal class (not CAMERA_BUSY) until a fresh/revalidated "
                            "session generation (issue #127)\n", ret);
            return ret;
        }

        /* Issue #127 (TA follow-up): only GENUINELY transient results belong in the
         * bounded backoff.  A timeout (-10) or camera-busy (-110) is a known
         * transient "try again" state; anything else that is not NOT_SUPPORTED and
         * not an I/O / no-device transport failure is an UNKNOWN error class.  The
         * issue's invariant for unknown errors is: SURFACE the original code -- do
         * NOT silently relabel it as GP_ERROR_CAMERA_BUSY, which would hide a real
         * (possibly terminal) failure behind a "camera busy" retry and delay the
         * recovery path.  So: known transient -> bounded backoff; unknown -> surface
         * the original code without arming the BUSY cooldown.
         *
         * GP_ERROR_CANCEL (-112) belongs with the known transients, not the unknown
         * ones.  It means the host's cancel callback declined this one operation, so
         * no frame was produced -- it is not a transport failure and not terminal.
         * The ptp2 Pentax preview path returns it before the first frame attempt when
         * the context is already cancelled on entry (observed on v107 K-3 III and
         * v104 K-1 II, always immediately after a capture attempt).  pgphoto has no
         * branch for -112, so surfacing it leaves the pane rendering a code it cannot
         * interpret.  CAMERA_BUSY is the state pgphoto already handles by showing
         * pending and polling again, which is the correct outcome for "no frame this
         * time".  Translating a genuinely transient result does not conflict with the
         * invariant above, which forbids relabelling TERMINAL failures. */
        int is_known_transient = (ret == STAGE2_GP_ERROR_TIMEOUT) ||
                                 (ret == STAGE2_GP_ERROR_CAMERA_BUSY) ||
                                 (ret == STAGE2_GP_ERROR_CANCEL);

        if (!is_known_transient) {
            fprintf(stderr, "[stage2] preview: unknown error class (ret=%d) -- "
                            "surfacing the original code without relabelling as "
                            "CAMERA_BUSY and without arming the transient backoff "
                            "(issue #127)\n", ret);
            return ret;
        }

        /* Known transient failure (timeout -10, camera-busy -110): bounded backoff.
         * The K-1 II in PTP mode returns transient errors and the outer pgphoto loop
         * hammers gp_camera_capture_preview back-to-back; if only -10 counted, the
         * cooldown never triggered and the sustained PTP traffic starved the Wi-Fi
         * radio (#55).  Any known-transient result contributes to the budget. */
        const char *maxs = getenv("STAGE2_PENTAX_PREVIEW_BACKOFF_MAX");
        const char *secs = getenv("STAGE2_PENTAX_PREVIEW_BACKOFF_SECS");
        int max_failures = STAGE2_PENTAX_PREVIEW_BACKOFF_MAX_DEFAULT;
        int cooldown_s   = STAGE2_PENTAX_PREVIEW_BACKOFF_SECS_DEFAULT;
        if (maxs && atoi(maxs) > 0)
            max_failures = atoi(maxs);
        if (secs && atoi(secs) > 0)
            cooldown_s = atoi(secs);

        g_pentax_preview_timeouts++;
        if (g_pentax_preview_timeouts >= max_failures) {
            g_pentax_preview_backoff_until = stage2_monotonic_secs() + cooldown_s;
            fprintf(stderr, "[stage2] preview-backoff: %d consecutive transient failures "
                            "(last ret=%d) -- backing off %ds (issues #36/#55/#127)\n",
                    g_pentax_preview_timeouts, ret, cooldown_s);
        }
        if (ret == STAGE2_GP_ERROR_CANCEL) {
            fprintf(stderr, "[stage2] preview: cancelled by host (-112) -- reporting "
                            "CAMERA_BUSY so the pane shows pending and polls again\n");
            return STAGE2_GP_ERROR_CAMERA_BUSY;
        }
    } else {
        if (g_pentax_preview_timeouts)
            fprintf(stderr, "[stage2] preview-backoff: recovered after %d "
                            "consecutive failures\n", g_pentax_preview_timeouts);
        g_pentax_preview_timeouts = 0;
        g_pentax_preview_backoff_until = 0;
    }
    return ret;
}

/* Loader-internal wrapper installed in gp_camera_init's slot (see the fill loop).
 * Runs in NORMAL context (not a signal handler), so plain fprintf/getenv/free are
 * fine; stderr stays unbuffered like the rest of the loader. */
/* Defined below, called from the gp_camera_init shim above: the shim is the
 * earliest point that necessarily runs after the host application has installed
 * its own signal handlers. */
static void stage2_reassert_crash_handler(void);

/* Issue #176: the resolved crash record puts the fatal instruction in the
 * vendor libusb's sync_transfer_cb (sync.c:40, `str r1,[r2]` with
 * transfer->user_data == NULL) with the return address in the camlib's init
 * path.  A synchronous transfer completing onto a recycled transfer object is
 * the only way that field reads NULL, and the sequence that produces it is a
 * camera re-init while a capture's transfer is still in flight.  Mark the
 * capture window so the init shim can refuse to re-enter inside it.
 *
 * Default OFF: like STAGE2_REASSERT_CRASH_HANDLER, the shipped capture boundary
 * stays exactly direct-to-core unless a run explicitly asks for this. */
static _Atomic int g_capture_in_flight = 0;

static int stage2_capture_guard_enabled(void)
{
    const char *e = getenv("STAGE2_CAPTURE_GUARD");
    return e && strcmp(e, "0") != 0;
}

/* Issue #297: one-shot entry trace for gp_camera_init.
 *
 * pgphoto answers GET /?action=stream with the MJPEG boundary and then no frame, while
 * preview-state is already 1 -- yet nothing libgphoto2 dlopens at runtime is mapped: neither a
 * camlib (pentax.so/ptp2.so) nor an io backend (usb1.so/usbscsi.so). In gp_camera_init's
 * auto-detect path those two loads are adjacent (gphoto2-camera.c:707 then :709), so their joint
 * absence points at the abilities-list load itself rather than a later USB step. What is still
 * unknown is whether that function is entered at all on this path.
 *
 * It cannot be answered from libgphoto2: our shipped build has logging compiled out (no GP_DEBUG
 * string anywhere in the .so, and nm -D lists 195 exports with zero gp_log* symbols), so setting
 * GP_DEBUG yields silence indistinguishable from "never called". The loader is ours and already
 * wraps this call, so it is the only place this can be observed.
 *
 * Opt-in and fires at most once per site: unset costs nothing, set costs a few lines per process,
 * and it changes no control flow or return value. One flag PER SITE -- a single shared flag would
 * let the first trace suppress the rest, which is precisely the distinction being measured. */
#define STAGE2_INIT_TRACE_SITES 3
static int g_init_entry_traced[STAGE2_INIT_TRACE_SITES] = { 0, 0, 0 };
enum { STAGE2_TR_ENTER = 0, STAGE2_TR_CORE = 1, STAGE2_TR_RESULT = 2 };

static void stage2_trace_init_entry(int site, const char *fmt, int arg)
{
    const char *e;
    if (site < 0 || site >= STAGE2_INIT_TRACE_SITES || g_init_entry_traced[site])
        return;
    e = getenv("STAGE2_TRACE_INIT_ENTRY");
    if (!e || strcmp(e, "0") == 0)
        return;
    g_init_entry_traced[site] = 1;
    fprintf(stderr, "[stage2] init: ");
    fprintf(stderr, fmt, arg);
    fprintf(stderr, " (issue #297)\n");
    fflush(stderr);
}

/* A deleted, open marker is visible only through its owning process's fds.
 * The supervisor additionally verifies that this process holds the current
 * usbfs node. A PID file alone would survive exit or PID reuse. */
static atomic_int binding_fd = -1;
static int (*binding_real_exit)(void *, void *);

static void clear_usb_binding(void)
{
#ifdef STAGE2_NATIVE_CAMERA_WORD
    atomic_store(&k1ii_preview_camera, 0);
#ifdef STAGE2_PREVIEW_REFRESH_RETURN
    atomic_store(&paced_camera, 0);
    atomic_store(&last_preview_poll, 0);
#endif
#endif
    int fd = atomic_exchange(&binding_fd, -1);
    if (fd >= 0)
        close(fd);
}

static int binding_camera_exit(void *camera, void *context)
{
    clear_usb_binding();
    return binding_real_exit(camera, context);
}

static void publish_usb_binding(void *camera)
{
    const char *run_dir = getenv("STAGE2_USB_BINDING_DIR");
    if (!run_dir || !g_stage2_core)
        return;

    int (*get_info)(void *, void **) = dlsym(g_stage2_core, "gp_camera_get_port_info");
    int (*get_path)(void *, char **) = dlsym(g_stage2_core, "gp_port_info_get_path");
    void *info = NULL;
    char *path = NULL;
    unsigned bus, device;
    char extra;
    if (!get_info || !get_path || get_info(camera, &info) || get_path(info, &path) ||
        !path || sscanf(path, "usb:%3u,%3u%c", &bus, &device, &extra) != 2)
        return;

    char node[64], marker[512];
    struct stat identity;
    snprintf(node, sizeof(node), "/dev/bus/usb/%03u/%03u", bus, device);
    if (stat(node, &identity))
        return;
    int length = snprintf(marker, sizeof(marker), "%s/pgphoto-bound-%u-%u-%llu-XXXXXX",
                          run_dir, bus, device, (unsigned long long)identity.st_ino);
    if (length < 0 || (size_t)length >= sizeof(marker))
        return;
    int fd = mkstemp(marker);
    if (fd < 0)
        return;
    if (unlink(marker) || fcntl(fd, F_SETFD, FD_CLOEXEC) < 0) {
        close(fd);
        return;
    }
    int previous = atomic_exchange(&binding_fd, fd);
    if (previous >= 0)
        close(previous);
}

static int stage2_shim_gp_camera_init(void *camera, void *context)
{
    /* Issue #297: recorded before anything else can return early -- the capture guard below and
     * an unresolved real init both bail without reaching libgphoto2, and distinguishing "pgphoto
     * never called us" from "we refused" is the whole point of this trace. */
    stage2_trace_init_entry(STAGE2_TR_ENTER, "ENTER gp_camera_init", 0);

    /* This shim runs after the host application has finished its own setup, so
     * it is the earliest point at which our crash handler can be re-asserted
     * over the application's (see stage2_reassert_crash_handler). */
    stage2_reassert_crash_handler();

    /* Issue #176: a re-init inside a live capture window is what recycles the
     * transfer object under a completing synchronous USB transfer.  Busy is
     * non-terminal and the caller retries; the fault it prevents is terminal for
     * the shot and orphans the file. */
    if (stage2_capture_guard_enabled() && atomic_load(&g_capture_in_flight)) {
        fprintf(stderr, "[stage2] capture-guard: gp_camera_init refused while a "
                        "capture is in flight -- returning busy without re-init "
                        "(issue #176)\n");
        return STAGE2_GP_ERROR_CAMERA_BUSY;
    }

    /* Resolve + cache the REAL core fns on first use, from the SAME core handle
     * the loader used to fill the other 63 slots. */
    if (!g_real_gp_camera_init && g_stage2_core)
        g_real_gp_camera_init =
            (stage2_gp_camera_init_fn)dlsym(g_stage2_core, "gp_camera_init");
    if (!g_real_gp_camera_get_storageinfo && g_stage2_core)
        g_real_gp_camera_get_storageinfo =
            (stage2_gp_camera_get_storageinfo_fn)
                dlsym(g_stage2_core, "gp_camera_get_storageinfo");

    if (!g_real_gp_camera_init) {
        fprintf(stderr, "[stage2] storage: FATAL real gp_camera_init unresolved "
                        "(core handle %p) -- cannot init\n", g_stage2_core);
        return -1;                                   /* GP_ERROR */
    }

    /* Issue #297: reached only when the real core symbol resolved. The three one-shot lines
     * separate outcomes that look identical from outside: never entered, refused by the capture
     * guard, or actually handed to libgphoto2 -- and the last one now carries the return code, so
     * a GP_ERROR_* value is visible without libgphoto2 logging (which our build lacks). */
    stage2_trace_init_entry(STAGE2_TR_CORE, "gp_camera_init -> real core", 0);

    clear_usb_binding();
#ifdef STAGE2_NATIVE_CAMERA_WORD
    /* A new session ends every operation that could still hold a claim: the
     * camera the previous one was taken against is gone. Bumping the generation
     * alone left owner_tid and the busy word in place, so the fresh session
     * inherited a dead session's claim and refused everything forever -- the
     * v115..v117 fault, visible in the field as every refusal reading
     * generation=1. Clear the claim too. */
    stage2_camera_gate_reset(&native_gate,
                             (unsigned *)STAGE2_NATIVE_BUSY_WORD);
#endif
    int ret = g_real_gp_camera_init(camera, context);
    stage2_trace_init_entry(STAGE2_TR_RESULT, "gp_camera_init returned %d", ret);
    if (ret != 0)                                    /* GP_OK == 0 */
        return ret;                                  /* init failed: pass through */

    publish_usb_binding(camera);
#ifdef STAGE2_NATIVE_CAMERA_WORD
    int preview_model = stage2_preview_model(camera);
    if (preview_model == 1)
        atomic_store(&k1ii_preview_camera, (uintptr_t)camera);
#ifdef STAGE2_PREVIEW_REFRESH_RETURN
    if (preview_model)
        atomic_store(&paced_camera, (uintptr_t)camera);
#endif
#endif

    /* Issue #127: a fresh session re-arms the preview capability.  A previous
     * session's NOT_SUPPORTED disable must not leak into this one, so clear it
     * (and any stale backoff) on every successful init.  A successful init is also
     * a FRESH/REVALIDATED session generation: clear the transport/session-unhealthy
     * mark (set by an I/O / no-device failure in the previous generation) so real
     * preview traffic can resume against the new session. */
    g_pentax_preview_disabled = 0;
    g_pentax_preview_timeouts = 0;
    g_pentax_preview_backoff_until = 0;
    g_pentax_preview_session_unhealthy = 0;
    g_pentax_preview_last_terminal = 0;
    g_pentax_preview_last_fetch = 0;
    g_k1ii_preview_prompt = 0;
    preview_reset_rate();
    atomic_store(&preview_pressure, 0);
    g_pentax_session_was_open = 0;
    g_pentax_preview_settle_until = 0;
    g_pentax_preview_cooldown_logged_until = 0;
    g_pentax_preview_cooldown_suppressed = 0;

    /* Issue #269: a fresh session re-arms every control's empty-choice state, so
     * a previous generation's terminal NOT_SUPPORTED disable (e.g. a body that
     * transiently published no EV list) does not leak into this one. */
    stage2_reset_empty_choice_state();

    /* SHIM #4 -- Pentax keep-live-view (issues #36/#55).  After a successful
     * init on a Pentax model, push `pentaxpclvkeep` ON so camera_capture_preview()
     * keeps PC live view running across preview requests instead of tearing it
     * down + restarting per request (which re-enters the NoUpdateImage warmup
     * window and drives the radio-starvation churn).  Vendor mode is already
     * enabled by init, so the widget is available.  Default ON; set
     * STAGE2_PENTAX_KEEP_LV=0 to A/B against the legacy per-frame teardown. */
    {
        const char *klv = getenv("STAGE2_PENTAX_KEEP_LV");
        if ((!klv || strcmp(klv, "0") != 0) && stage2_camera_uses_pentax_keep_lv(camera))
            stage2_pentax_enable_keep_live_view(camera, context);
    }

    /* These tail/config workarounds are supported only by R5 II device traces.
     * Fail closed for Pentax, other cameras, and an unreadable ability record. */
    if (!stage2_camera_uses_r5_shims(camera)) {
        fprintf(stderr, "[stage2] compatibility shims: bypassed for non-R5-II camera\n");
        return ret;
    }

    /* SESSION 20 -- ENV GATE for the storageType write (STAGE2_STORAGE_SHIM).
     * The storage shim writes storageType@+0x1c=2 so Benro's getCameraStorageStatus()
     * returns nonzero -> the app selects enableCaptureTarget(1,1) = Memory-card.
     * On the R5 II that path (device trace) ends at CAPTURE_COMPLETE with an EMPTY
     * event queue: no ObjectAdded / RequestObjectTransfer -> no GP_EVENT_FILE_ADDED
     * -> timeout.  Setting STAGE2_STORAGE_SHIM=0 SKIPS the storage write entirely so
     * storageType stays calloc-0, getCameraStorageStatus()==0, and the app selects
     * enableCaptureTarget(0,0) = Internal-RAM (tethered) target, which streams the
     * image to the host via RequestObjectTransfer instead of waiting on a card-object
     * notification.  Default (unset or != "0") keeps the shim ON (write as today). */
    {
        const char *shim_env = getenv("STAGE2_STORAGE_SHIM");
        if (shim_env && strcmp(shim_env, "0") == 0) {
            fprintf(stderr,
                    "[stage2] storage: shim DISABLED via STAGE2_STORAGE_SHIM=0\n");
            return ret;                              /* leave storageType@+0x1c = 0 */
        }
    }

    int forced = (getenv("STAGE2_STORAGE_FORCE") != NULL);

    if (g_real_gp_camera_get_storageinfo) {
        void *sifs = NULL;
        int   n    = 0;
        int   sret = g_real_gp_camera_get_storageinfo(camera, &sifs, &n, context);
        fprintf(stderr, "[stage2] storage: get_storageinfo ret=%d n=%d\n",
                sret, n);
        if (sret == 0 && n >= 1) {
            *(int *)((char *)camera + STAGE2_BENRO_STORAGETYPE_OFF) =
                STAGE2_BENRO_STORAGETYPE_CARD;
            fprintf(stderr,
                    "[stage2] storage: storageType@+0x1c set to 2 (card)\n");
            free(sifs);
            return ret;
        }
        free(sifs);                                  /* free even on 0/err return */
    } else {
        fprintf(stderr, "[stage2] storage: get_storageinfo unavailable "
                        "(dlsym miss)\n");
    }

    /* Default (un-forced): a 0/err enumeration means we do NOT write, so a truly
     * card-less camera is never misreported as having a card.  The FORCE path is
     * the escape hatch if 2.5.34's own EOS StorageInfo returns 0 on-device. */
    if (forced) {
        *(int *)((char *)camera + STAGE2_BENRO_STORAGETYPE_OFF) =
            STAGE2_BENRO_STORAGETYPE_CARD;
        fprintf(stderr, "[stage2] storage: FORCED storageType=2 "
                        "(STAGE2_STORAGE_FORCE)\n");
    }
    return ret;
}

/* ===========================================================================
 * SHIM #2 -- capturetarget config shim (interop; MIT).  Gated on
 * STAGE2_TETHER_CAPTURE (default OFF).
 * ---------------------------------------------------------------------------
 * DECOUPLE app-display from camera-mode.  With Shim #1 ON the app sees a card
 * (storageType@+0x1c=2 -> no cosmetic "no memory card" warning), which also
 * makes the app request the Memory-card capturetarget.  But on the R5 II the
 * Memory-card target dead-ends at CAPTURE_COMPLETE with an empty event queue
 * (no ObjectTransfer -> no file).  The reliable path is the Internal-RAM
 * (tethered) capturetarget, which streams the image to the host.
 *
 * So when the app pushes a capturetarget config down through gp_camera_set_config
 * we intercept it: if the widget being set is (or contains) `capturetarget` and
 * its value is anything other than "Internal RAM" (e.g. the app selected
 * "Memory card"), we rewrite it to "Internal RAM" before handing the config to
 * the real core.  Net: app shows a card (Shim #1) AND capture streams to host
 * (Shim #2) -- the two are independent.
 *
 * Every OTHER set_config (ISO, shutterspeed, aperture, ...) passes through
 * unchanged.  When STAGE2_TETHER_CAPTURE is unset or "0" the shim is a pure
 * pass-through (real gp_camera_set_config, no inspection).
 *
 * Ships NO proprietary content: the public libgphoto2 widget API plus one
 * capturetarget string constant.
 * ------------------------------------------------------------------------- */
#define STAGE2_CAPTURETARGET_NAME  "capturetarget"
#define STAGE2_CAPTURETARGET_RAM   "Internal RAM"

typedef int (*stage2_gp_camera_set_config_fn)(void *camera, void *widget,
                                              void *context);
typedef int (*stage2_gp_widget_get_child_by_name_fn)(void *widget,
                                                     const char *name,
                                                     void **child);
typedef int (*stage2_gp_widget_get_name_fn)(void *widget, const char **name);
typedef int (*stage2_gp_widget_get_value_fn)(void *widget, void *value);
typedef int (*stage2_gp_widget_set_value_fn)(void *widget, const void *value);

static stage2_gp_camera_set_config_fn        g_real_gp_camera_set_config       = NULL;
static stage2_gp_widget_get_child_by_name_fn g_real_gp_widget_get_child_by_name = NULL;
static stage2_gp_widget_get_name_fn          g_real_gp_widget_get_name         = NULL;
static stage2_gp_widget_get_value_fn         g_real_gp_widget_get_value        = NULL;
static stage2_gp_widget_set_value_fn         g_real_gp_widget_set_value        = NULL;

/* SHIM #3 -- gp_camera_set_single_config wrapper (shares Shim #2's widget helpers
 * and capturetarget constants).  Benro's app sets INDIVIDUAL configs via
 * gp_camera_set_single_config (confirmed: gpManager_update.c calls
 * gp_camera_set_single_config(camera,name,child,context) as the PRIMARY path,
 * falling back to gp_camera_set_config).  Shim #2 only wrapped the
 * gp_camera_set_config tree-walk, so on device the app's capturetarget=Memory-card
 * single-config write slipped past unshimmed -> capture stayed in card mode ->
 * timeout.  This wraps the single-config entry too.  Here the widget passed IS the
 * leaf being set and its name arrives as the `name` ARGUMENT, so no tree walk /
 * get_child_by_name is needed. */
typedef int (*stage2_gp_camera_set_single_config_fn)(void *camera,
                                                     const char *name,
                                                     void *widget, void *context);
static stage2_gp_camera_set_single_config_fn
    g_real_gp_camera_set_single_config = NULL;

/* Loader-internal wrapper installed in gp_camera_set_config's slot (see the fill
 * loop).  Normal (non-signal) context, so fprintf/getenv/dlsym are fine. */
static int stage2_shim_gp_camera_set_config(void *camera, void *widget,
                                            void *context)
{
    /* The real core set_config is needed on EVERY call (it is the pass-through
     * target), so resolve + cache it first. */
    if (!g_real_gp_camera_set_config && g_stage2_core)
        g_real_gp_camera_set_config = (stage2_gp_camera_set_config_fn)
            dlsym(g_stage2_core, "gp_camera_set_config");
    if (!g_real_gp_camera_set_config) {
        fprintf(stderr, "[stage2] capturetarget: FATAL real gp_camera_set_config "
                        "unresolved (core handle %p)\n", g_stage2_core);
        return -1;                                   /* GP_ERROR */
    }

    /* Issue #128 diagnostic: CONFIG writes are deliberately NOT gated by the
     * preview-settle window. A state-changing write cannot safely be discarded
     * on the assumption that the caller will retry it. Preview traffic remains
     * protected by the existing settle gate; config setters pass through. */

    /* Gate: default OFF (unset or "0").  When OFF, pure pass-through. */
    {
        const char *tether = getenv("STAGE2_TETHER_CAPTURE");
        if (!tether || strcmp(tether, "0") == 0)
            return g_real_gp_camera_set_config(camera, widget, context);
    }
    if (!stage2_camera_uses_r5_shims(camera))
        return g_real_gp_camera_set_config(camera, widget, context);

    /* Tether ON: resolve the widget helpers we need (lazy, cached). */
    if (!g_real_gp_widget_get_child_by_name && g_stage2_core)
        g_real_gp_widget_get_child_by_name =
            (stage2_gp_widget_get_child_by_name_fn)
                dlsym(g_stage2_core, "gp_widget_get_child_by_name");
    if (!g_real_gp_widget_get_name && g_stage2_core)
        g_real_gp_widget_get_name = (stage2_gp_widget_get_name_fn)
            dlsym(g_stage2_core, "gp_widget_get_name");
    if (!g_real_gp_widget_get_value && g_stage2_core)
        g_real_gp_widget_get_value = (stage2_gp_widget_get_value_fn)
            dlsym(g_stage2_core, "gp_widget_get_value");
    if (!g_real_gp_widget_set_value && g_stage2_core)
        g_real_gp_widget_set_value = (stage2_gp_widget_set_value_fn)
            dlsym(g_stage2_core, "gp_widget_set_value");

    /* Locate a capturetarget widget: check BOTH the passed widget's own name and
     * a child named "capturetarget" (the app may set the leaf directly or push a
     * config-tree whose child is capturetarget). */
    void *ct = NULL;
    if (g_real_gp_widget_get_name) {
        const char *wname = NULL;
        if (g_real_gp_widget_get_name(widget, &wname) == 0 && wname &&
            strcmp(wname, STAGE2_CAPTURETARGET_NAME) == 0)
            ct = widget;
    }
    if (!ct && g_real_gp_widget_get_child_by_name) {
        void *child = NULL;
        if (g_real_gp_widget_get_child_by_name(widget,
                STAGE2_CAPTURETARGET_NAME, &child) == 0 && child)
            ct = child;
    }

    /* If found and not already Internal RAM, force it. */
    if (ct && g_real_gp_widget_get_value && g_real_gp_widget_set_value) {
        const char *cur = NULL;
        if (g_real_gp_widget_get_value(ct, &cur) == 0 && cur &&
            strcmp(cur, STAGE2_CAPTURETARGET_RAM) != 0) {
            fprintf(stderr, "POLARIS_TRACE: capturetarget shim: forced Internal "
                            "RAM (was %s)\n", cur);
            g_real_gp_widget_set_value(ct, STAGE2_CAPTURETARGET_RAM);
        }
    }

    /* Hand the (possibly rewritten) config to the real core and return its
     * result -- unchanged for ISO/shutter/etc. */
    return g_real_gp_camera_set_config(camera, widget, context);
}

/* Loader-internal wrapper installed in gp_camera_set_single_config's slot (see the
 * fill loop).  Normal (non-signal) context, so fprintf/getenv/dlsym are fine.
 * This is the entry Benro's app actually uses to push individual configs (incl.
 * capturetarget), so it -- not the tree-walk gp_camera_set_config -- is what has
 * to force Internal RAM on device.  Same STAGE2_TETHER_CAPTURE gate as Shim #2. */
static int stage2_shim_gp_camera_set_single_config(void *camera, const char *name,
                                                   void *widget, void *context)
{
    /* The real core single-config is the pass-through target on EVERY call, so
     * resolve + cache it first. */
    if (!g_real_gp_camera_set_single_config && g_stage2_core)
        g_real_gp_camera_set_single_config =
            (stage2_gp_camera_set_single_config_fn)
                dlsym(g_stage2_core, "gp_camera_set_single_config");
    if (!g_real_gp_camera_set_single_config) {
        fprintf(stderr, "[stage2] capturetarget(single): FATAL real "
                        "gp_camera_set_single_config unresolved (core handle %p)\n",
                g_stage2_core);
        return -1;                                   /* GP_ERROR */
    }

    /* Issue #128 diagnostic: CONFIG writes are deliberately NOT gated by the
     * preview-settle window. A state-changing write cannot safely be discarded
     * on the assumption that the caller will retry it. Preview traffic remains
     * protected by the existing settle gate; config setters pass through. */

    /* Gate: default OFF (unset or "0").  When OFF, pure pass-through. */
    {
        const char *tether = getenv("STAGE2_TETHER_CAPTURE");
        if (!tether || strcmp(tether, "0") == 0)
            return g_real_gp_camera_set_single_config(camera, name, widget,
                                                      context);
    }
    if (!stage2_camera_uses_r5_shims(camera))
        return g_real_gp_camera_set_single_config(camera, name, widget, context);

    /* Tether ON: only capturetarget is rewritten; every other name (iso,
     * shutterspeed, aperture, ...) passes straight through.  The name is given
     * directly, and `widget` is the leaf being set -- no tree to walk. */
    if (name && strcmp(name, STAGE2_CAPTURETARGET_NAME) == 0) {
        if (!g_real_gp_widget_get_value && g_stage2_core)
            g_real_gp_widget_get_value = (stage2_gp_widget_get_value_fn)
                dlsym(g_stage2_core, "gp_widget_get_value");
        if (!g_real_gp_widget_set_value && g_stage2_core)
            g_real_gp_widget_set_value = (stage2_gp_widget_set_value_fn)
                dlsym(g_stage2_core, "gp_widget_set_value");

        if (g_real_gp_widget_get_value && g_real_gp_widget_set_value) {
            const char *cur = NULL;
            if (g_real_gp_widget_get_value(widget, &cur) == 0 && cur &&
                strcmp(cur, STAGE2_CAPTURETARGET_RAM) != 0) {
                fprintf(stderr, "POLARIS_TRACE: capturetarget(single) shim: forced "
                                "Internal RAM (was %s)\n", cur);
                g_real_gp_widget_set_value(widget, STAGE2_CAPTURETARGET_RAM);
            }
        }
    }

    /* Hand the (possibly rewritten) config to the real core and return its
     * result -- unchanged for ISO/shutter/etc. */
    return g_real_gp_camera_set_single_config(camera, name, widget, context);
}

/* ---------------------------------------------------------------------------
 * SHIM #6 (Issue #187) -- gp_camera_get_single_config wrapper.  When the pentax
 * driver's get_config fails (PTP session degraded after app disconnect, or bulb
 * mode where the shutter-speed widget is a TEXT with value "0/1"), pgphoto's
 * updateCameraViewFinder sees ret:-1 and triggers a restart loop.  This shim
 * passes through normally; on failure for "shutterspeed" it synthesizes a
 * minimal TEXT widget so the viewfinder update succeeds without a restart.
 * Gated by STAGE2_SHUTTER_FALLBACK (default OFF -- fail-closed per the #187
 * review: a synthetic widget must not mask genuine camera/session errors until
 * the A/B test and K-1 II regression check are complete; set "1" to enable). */
typedef int (*stage2_gp_widget_new_fn)(int type, const char *label, void **widget);
typedef int (*stage2_gp_widget_set_name_fn)(void *widget, const char *name);
typedef void (*stage2_gp_widget_free_fn)(void *widget);
typedef int (*stage2_gp_widget_get_type_fn)(void *widget, int *type);
typedef int (*stage2_gp_widget_count_choices_fn)(void *widget);
static stage2_gp_widget_new_fn      g_real_gp_widget_new     = NULL;
static stage2_gp_widget_set_name_fn g_real_gp_widget_set_name = NULL;
static stage2_gp_widget_free_fn     g_real_gp_widget_free    = NULL;
static stage2_gp_widget_get_type_fn g_real_gp_widget_get_type = NULL;
static stage2_gp_widget_count_choices_fn g_real_gp_widget_count_choices = NULL;

#ifdef STAGE2_PREVIEW_REFRESH_RETURN
/* Use the same core and camera as the just-completed command 29, while
 * still holding its outer claim. One GetAllConditions, no second session. */
static int shutter_conditions(void *camera, struct shutter_mode *mode)
{
    if (!g_stage2_core)
        return -110;
    stage2_gp_camera_get_single_config_fn get = dlsym(g_stage2_core, "gp_camera_get_single_config");
    stage2_gp_widget_get_value_fn value = dlsym(g_stage2_core, "gp_widget_get_value");
    int (*release)(void *) = dlsym(g_stage2_core, "gp_widget_free");
    void *widget = NULL;
    const char *text = NULL;
    if (!get || !value || !release)
        return -6;
    int ret = get(camera, "pentaxconditions", &widget, NULL);
    if (ret)
        return ret;
    if (!widget)
        return -110;
    ret = value(widget, &text);
    if (!ret)
        ret = text ? parse_shutter_mode(text, mode) : -110;
    release(widget);
    return ret;
}
#endif

/* GP_WIDGET_TEXT == 2 (libgphoto2 2.5.34 enum: WINDOW=0, SECTION=1, TEXT=2). */
#define STAGE2_GP_WIDGET_TEXT 2
/* These values are part of the pinned libgphoto2 public enum.  A RADIO or MENU
 * widget with no choices is not a usable control for the Benro wire protocol:
 * the proprietary parser assumes at least one choice and indexes the list. */
#define STAGE2_GP_WIDGET_RADIO 5
#define STAGE2_GP_WIDGET_MENU  6
/* GP_ERROR_CAMERA_BUSY from gphoto2-result.h.  Keep this loader independent of
 * the target headers while returning the standard transient error. */
#define STAGE2_GP_ERROR_CAMERA_BUSY (-110)
/* GP_ERROR_NOT_SUPPORTED from gphoto2-result.h.  Terminal: unlike CAMERA_BUSY it
 * tells the caller the operation will not succeed on this body, so it must stop
 * retrying (the same contract #127 established for a permanent preview failure). */
#define STAGE2_GP_ERROR_NOT_SUPPORTED (-6)

/* Issue #269: an empty choice list is usually transient -- a reconnect leaves the
 * stock/adapter path returning GP_OK with a RADIO widget that has no choices yet,
 * and CAMERA_BUSY lets the caller retry once the session recovers.  But on the
 * K-3 III `exposurecompensation` publishes an empty allowed-values list
 * deterministically (3/3 runs, value reads back fine), so treating it as transient
 * makes the app poll a permanently-empty control forever: 92 CAMERA_BUSY results
 * in one archived session (liveview-crash-camera-offbus-20261103).  Escalate a
 * control that stays empty across STAGE2_EMPTY_CHOICE_MAX consecutive reads to a
 * terminal NOT_SUPPORTED, so polling stops.  This is per-control: a transient blip
 * on one control never disables another, and any populated read clears the
 * counter.  The widget is still never published -- only the error code changes.
 * STAGE2_EMPTY_CHOICE_TERMINAL=0 restores the legacy always-busy behaviour. */
#define STAGE2_EMPTY_CHOICE_TRACK_MAX 16
static struct {
    const char *name;
    int empty_streak;
} g_empty_choice_state[STAGE2_EMPTY_CHOICE_TRACK_MAX];

static int stage2_empty_choice_terminal_enabled(void)
{
    const char *e = getenv("STAGE2_EMPTY_CHOICE_TERMINAL");
    return !(e && strcmp(e, "0") == 0);
}

static int stage2_empty_choice_max(void)
{
    const char *e = getenv("STAGE2_EMPTY_CHOICE_MAX");
    if (e) {
        int n = atoi(e);
        if (n > 0)
            return n;
    }
    return 3;
}

/* Return the per-control empty streak after recording one more empty read, and
 * whether it has now reached the terminal threshold. */
static int stage2_note_empty_choice(const char *name, int *reached_max)
{
    int i, max = stage2_empty_choice_max();
    *reached_max = 0;
    if (!name)
        return 1;
    for (i = 0; i < STAGE2_EMPTY_CHOICE_TRACK_MAX; i++) {
        if (g_empty_choice_state[i].name &&
            strcmp(g_empty_choice_state[i].name, name) == 0) {
            g_empty_choice_state[i].empty_streak++;
            *reached_max = g_empty_choice_state[i].empty_streak >= max;
            return g_empty_choice_state[i].empty_streak;
        }
    }
    for (i = 0; i < STAGE2_EMPTY_CHOICE_TRACK_MAX; i++) {
        if (!g_empty_choice_state[i].name) {
            g_empty_choice_state[i].name = name;
            g_empty_choice_state[i].empty_streak = 1;
            *reached_max = 1 >= max;
            return 1;
        }
    }
    /* Table full: fall back to counting the first slot so we still escalate
     * eventually rather than busy-looping forever on an unknown control. */
    g_empty_choice_state[0].empty_streak++;
    *reached_max = g_empty_choice_state[0].empty_streak >= max;
    return g_empty_choice_state[0].empty_streak;
}

/* A populated read for a control clears its empty streak, so a transient reconnect
 * that later succeeds never escalates to NOT_SUPPORTED. */
static void stage2_clear_empty_choice(const char *name)
{
    int i;
    if (!name)
        return;
    for (i = 0; i < STAGE2_EMPTY_CHOICE_TRACK_MAX; i++) {
        if (g_empty_choice_state[i].name &&
            strcmp(g_empty_choice_state[i].name, name) == 0) {
            g_empty_choice_state[i].name = NULL;
            g_empty_choice_state[i].empty_streak = 0;
            return;
        }
    }
}

/* A fresh session re-arms every control: a previous generation's terminal disable
 * must not leak across init (mirrors the #127 preview capability reset). */
static void stage2_reset_empty_choice_state(void)
{
    int i;
    for (i = 0; i < STAGE2_EMPTY_CHOICE_TRACK_MAX; i++) {
        g_empty_choice_state[i].name = NULL;
        g_empty_choice_state[i].empty_streak = 0;
    }
}

/* A successful get_single_config call is not enough to publish a control.  The
 * stock/adapter path has been observed returning GP_OK with a RADIO widget whose
 * choice list is empty during camera reconnect/initialisation.  Benro's
 * polestar_app then serialises that as `RD:0;V:;R:;` and its parser indexes an
 * empty array, which can take down BenroConnect.  Keep this check generic: it
 * applies to every model and every RADIO/MENU control, while leaving TEXT,
 * RANGE, TOGGLE and valid single-choice widgets untouched. */
static int
stage2_reject_empty_choice_widget(void **widget_out, const char *name)
{
    int type;
    int choices;
    void *widget;

    if (!widget_out || !*widget_out) {
        fprintf(stderr, "[stage2] config-safety: GP_OK without widget for %s; "
                        "returning CAMERA_BUSY\n", name ? name : "<unnamed>");
        if (widget_out)
            *widget_out = NULL;
        return STAGE2_GP_ERROR_CAMERA_BUSY;
    }

    if (!g_real_gp_widget_get_type || !g_real_gp_widget_count_choices ||
        !g_real_gp_widget_free) {
        fprintf(stderr, "[stage2] config-safety: widget inspection helpers "
                        "unresolved for %s; refusing unvalidated GP_OK\n",
                name ? name : "<unnamed>");
        if (g_real_gp_widget_free)
            g_real_gp_widget_free(*widget_out);
        *widget_out = NULL;
        return STAGE2_GP_ERROR_CAMERA_BUSY;
    }

    widget = *widget_out;
    if (g_real_gp_widget_get_type(widget, &type) != 0) {
        fprintf(stderr, "[stage2] config-safety: cannot read widget type for "
                        "%s; returning CAMERA_BUSY\n", name ? name : "<unnamed>");
        g_real_gp_widget_free(widget);
        *widget_out = NULL;
        return STAGE2_GP_ERROR_CAMERA_BUSY;
    }

    if (type != STAGE2_GP_WIDGET_RADIO && type != STAGE2_GP_WIDGET_MENU)
        return 0;

    choices = g_real_gp_widget_count_choices(widget);
    if (choices > 0) {
        /* Populated: the control is healthy, so any earlier empty streak was a
         * transient reconnect and must not escalate. */
        stage2_clear_empty_choice(name);
        return 0;
    }

    /* Empty choice list. Never publish it either way -- only decide whether this
     * reads as transient (retry) or terminal (stop polling). */
    {
        int reached_max, streak;
        streak = stage2_note_empty_choice(name, &reached_max);
        g_real_gp_widget_free(widget);
        *widget_out = NULL;
        if (reached_max && stage2_empty_choice_terminal_enabled()) {
            fprintf(stderr, "[stage2] config-safety: %s widget empty for %d "
                            "consecutive reads; returning NOT_SUPPORTED -- the "
                            "body publishes no allowed-values list for this "
                            "control, stop polling it (issue #269)\n",
                    name ? name : "<unnamed>", streak);
            return STAGE2_GP_ERROR_NOT_SUPPORTED;
        }
        fprintf(stderr, "[stage2] config-safety: %s widget has %d choices "
                        "(read #%d); returning CAMERA_BUSY\n",
                name ? name : "<unnamed>", choices, streak);
        return STAGE2_GP_ERROR_CAMERA_BUSY;
    }
}

static int stage2_shim_gp_camera_get_single_config(void *camera, const char *name,
                                                   void **widget_out, void *context)
{
    /* Resolve the real core fn (pass-through target on every call). */
    if (!g_real_gp_camera_get_single_config && g_stage2_core)
        g_real_gp_camera_get_single_config =
            (stage2_gp_camera_get_single_config_fn)
                dlsym(g_stage2_core, "gp_camera_get_single_config");
    if (!g_real_gp_camera_get_single_config) {
        fprintf(stderr, "[stage2] shutter-fallback: FATAL real "
                        "gp_camera_get_single_config unresolved (core %p)\n",
                g_stage2_core);
        return -1;
    }

    int ret = g_real_gp_camera_get_single_config(camera, name, widget_out, context);
    if (ret == 0) {
        /* A choice widget is only successful if it contains choices.  This is
         * deliberately model-independent; the camera/app may transiently be
         * reconnecting, and the caller can retry CAMERA_BUSY safely. */
        if (!g_real_gp_widget_get_type && g_stage2_core)
            g_real_gp_widget_get_type = (stage2_gp_widget_get_type_fn)
                dlsym(g_stage2_core, "gp_widget_get_type");
        if (!g_real_gp_widget_count_choices && g_stage2_core)
            g_real_gp_widget_count_choices = (stage2_gp_widget_count_choices_fn)
                dlsym(g_stage2_core, "gp_widget_count_choices");
        if (!g_real_gp_widget_free && g_stage2_core)
            g_real_gp_widget_free = (stage2_gp_widget_free_fn)
                dlsym(g_stage2_core, "gp_widget_free");
        return stage2_reject_empty_choice_widget(widget_out, name);
    }

    /* Gate: default OFF (fail-closed, #187 review).  STAGE2_SHUTTER_FALLBACK=1
     * enables the synthetic-widget fallback. */
    {
        const char *gate = getenv("STAGE2_SHUTTER_FALLBACK");
        if (!gate || strcmp(gate, "1") != 0)
            return ret;
    }

    /* Only synthesize for the shutter-speed widget -- the one that fails in
     * bulb mode and triggers the pgphoto restart loop (#187). */
    if (!name || strcmp(name, "shutterspeed") != 0)
        return ret;

    /* Resolve ALL widget helpers this path uses (lazy, cached).  set_value is
     * declared in the SHIM #3 block but only resolved there, so resolve it here
     * too -- a synthesized widget must not be returned with an unresolved value
     * helper (the #187 review: "g_real_gp_widget_set_value is not resolved in
     * this wrapper").  gp_widget_free lets us release the widget on any failure,
     * and propagate the original camera error unless a complete value-bearing
     * widget is verified. */
    if (!g_real_gp_widget_new && g_stage2_core)
        g_real_gp_widget_new = (stage2_gp_widget_new_fn)
            dlsym(g_stage2_core, "gp_widget_new");
    if (!g_real_gp_widget_set_name && g_stage2_core)
        g_real_gp_widget_set_name = (stage2_gp_widget_set_name_fn)
            dlsym(g_stage2_core, "gp_widget_set_name");
    if (!g_real_gp_widget_set_value && g_stage2_core)
        g_real_gp_widget_set_value = (stage2_gp_widget_set_value_fn)
            dlsym(g_stage2_core, "gp_widget_set_value");
    if (!g_real_gp_widget_free && g_stage2_core)
        g_real_gp_widget_free = (stage2_gp_widget_free_fn)
            dlsym(g_stage2_core, "gp_widget_free");
    if (!g_real_gp_widget_new || !g_real_gp_widget_set_name ||
        !g_real_gp_widget_set_value || !g_real_gp_widget_free) {
        fprintf(stderr, "[stage2] shutter-fallback: widget helpers unresolved "
                        "-- returning original error %d\n", ret);
        return ret;
    }

    /* Synthesize a minimal TEXT widget: name="shutterspeed", value="0/1"
     * (bulb mode: 0 seconds / 1 = indeterminate duration).  The caller
     * (pgphoto updateCameraViewFinder) only needs a non-NULL widget with a
     * readable string value; it does not mutate or free it before the next
     * poll cycle.  Every helper's result is checked: on any failure we free
     * the widget and propagate the ORIGINAL camera error, so a synthetic
     * widget never masks a genuine fault (fail-closed, #187 review). */
    void *w = NULL;
    if (g_real_gp_widget_new(STAGE2_GP_WIDGET_TEXT, "Shutter Speed", &w) != 0 || !w) {
        fprintf(stderr, "[stage2] shutter-fallback: gp_widget_new failed\n");
        return ret;
    }
    if (g_real_gp_widget_set_name(w, "shutterspeed") != 0) {
        fprintf(stderr, "[stage2] shutter-fallback: gp_widget_set_name failed\n");
        g_real_gp_widget_free(w);
        return ret;
    }
    if (g_real_gp_widget_set_value(w, "0/1") != 0) {
        /* Value helper failed -> the widget has no readable value; do not
         * return success with a NULL-valued widget. */
        fprintf(stderr, "[stage2] shutter-fallback: gp_widget_set_value failed\n");
        g_real_gp_widget_free(w);
        return ret;
    }
    *widget_out = w;
    fprintf(stderr, "[stage2] shutter-fallback: synthesized shutterspeed widget "
                    "(core ret=%d) -- issue #187\n", ret);
    return 0;
}

/* ---------------------------------------------------------------------------
 * Session 19: env-less-capable dlopen.  Try, in order:
 *   (1) an env override (STAGE2_CORE_PATH / STAGE2_PORT_PATH) -- for tests;
 *   (2) the compiled-in ABSOLUTE default path -- resolves with NO environment
 *       (the single-file patchelf'd path: no LD_LIBRARY_PATH needed);
 *   (3) the bare soname -- resolves via the exe's rpath or LD_LIBRARY_PATH
 *       (the wrapper path, and the qemu harness path).
 * Absolute-first means the self-driving in-firmware binary needs no env vars at
 * all, while the wrapper's explicit LD_LIBRARY_PATH still works via the fallback.
 * ------------------------------------------------------------------------- */
static void *dlopen_pref(const char *env_name, const char *abs_path,
                         const char *soname, const char *label)
{
    const char *ov = env_name ? getenv(env_name) : NULL;
    if (ov && *ov) {
        void *h = dlopen(ov, RTLD_NOW | RTLD_GLOBAL);
        if (h) { fprintf(stderr, "[stage2] dlopen %s via $%s=%s\n",
                         label, env_name, ov); return h; }
        fprintf(stderr, "[stage2] dlopen %s via $%s=%s failed (%s); trying "
                        "defaults\n", label, env_name, ov, dlerror());
    }
    if (abs_path && *abs_path) {
        void *h = dlopen(abs_path, RTLD_NOW | RTLD_GLOBAL);
        if (h) { fprintf(stderr, "[stage2] dlopen %s via abs %s\n",
                         label, abs_path); return h; }
        /* absolute miss is normal under the qemu harness / wrapper -- fall back */
    }
    void *h = dlopen(soname, RTLD_NOW | RTLD_GLOBAL);
    if (h) fprintf(stderr, "[stage2] dlopen %s via soname %s (rpath/"
                           "LD_LIBRARY_PATH)\n", label, soname);
    return h;
}

/* ---------------------------------------------------------------------------
 * Crash-pinpoint handler.  If ANYTHING still faults (dlopen, a slot write, or a
 * jump to a bad target), log exactly where before dying.
 * ------------------------------------------------------------------------- */
static void stage2_crash_handler(int sig, siginfo_t *si, void *uc)
{
    uintptr_t fault = (uintptr_t)(si ? si->si_addr : 0);
    uintptr_t pc = 0;
    uintptr_t lr = 0, sp = 0, r0 = 0, r1 = 0, r2 = 0, r3 = 0, r12 = 0;
#ifndef STAGE2_NO_CONSTRUCTOR
    if (uc) {
        ucontext_t *u = (ucontext_t *)uc;
        pc = (uintptr_t)u->uc_mcontext.arm_pc;   /* ARM EABI */
        lr = (uintptr_t)u->uc_mcontext.arm_lr;
        sp = (uintptr_t)u->uc_mcontext.arm_sp;
        r0 = (uintptr_t)u->uc_mcontext.arm_r0;
        r1 = (uintptr_t)u->uc_mcontext.arm_r1;
        r2 = (uintptr_t)u->uc_mcontext.arm_r2;
        r3 = (uintptr_t)u->uc_mcontext.arm_r3;
        r12 = (uintptr_t)u->uc_mcontext.arm_ip;
    }
#else
    (void)uc; /* Native offline shim test: ARM program counter is unavailable. */
#endif

#ifndef STAGE2_NO_CONSTRUCTOR
    /* The stock launcher truncates /app/Clog.txt when its watchdog replaces a
     * dead pgphoto process.  Preserve the crash boundary independently before
     * re-raising: open/dup2/write/close are async-signal-safe, and this changes
     * no recovery or capture policy.  The next process appends rather than
     * erasing the previous owner's final fault record. */
    {
        int trace_fd = open("/app/stage2-crash.log",
                            O_WRONLY | O_CREAT | O_APPEND, 0644);
        if (trace_fd >= 0) {
            (void)dup2(trace_fd, 2);
            if (trace_fd != 2)
                (void)close(trace_fd);
        }
    }
#endif

    s_write("\n[stage2] *** CRASH sig=");
    s_write_dec(sig);
    s_write(" (");
    s_write(sig == SIGSEGV ? "SIGSEGV" : sig == SIGBUS ? "SIGBUS" :
            sig == SIGILL ? "SIGILL" : "?");
    s_write(") si_addr=");
    s_write_hex(fault);
    s_write(" pc=");
    s_write_hex(pc);
    s_write("\n");

#ifndef STAGE2_NO_CONSTRUCTOR
    s_write("[stage2]   arm lr="); s_write_hex(lr);
    s_write(" sp="); s_write_hex(sp);
    s_write(" r0="); s_write_hex(r0);
    s_write(" r1="); s_write_hex(r1);
    s_write(" r2="); s_write_hex(r2);
    s_write(" r3="); s_write_hex(r3);
    s_write(" r12="); s_write_hex(r12);
    s_write("\n");
#endif

    /* Classify the fault address vs the slot region. */
    s_write("[stage2]   slot region [");
    s_write_hex(STAGE2_SLOT_LO);
    s_write(",");
    s_write_hex(STAGE2_SLOT_HI);
    s_write(")  ");
    if (fault >= STAGE2_SLOT_LO && fault < STAGE2_SLOT_HI) {
        s_write("si_addr IS inside the slot region -> slot ");
        s_write(slot_name(fault & ~3u));
        s_write("\n");
    } else {
        s_write("si_addr is NOT in the slot region\n");
    }

    /* Is PC a null jump, the abort stub, or one of the slot targets? */
    s_write("[stage2]   pc classify: ");
    if (pc == 0) {
        /* Session 21 (liveview-crash-camera-offbus-20261103, section 5): the
         * old handler called EVERY pc==0 fault "the pre-fix unfilled-slot
         * race" unconditionally.  It was wrong.  The checkpoint says
         * "slots filled", and on both observed crashes every slot word was
         * non-zero -- so a pc==0 there is a null function-pointer call inside
         * an already-resolved target (the 2.5.34 core / ptp2 / pentax camlib,
         * or pgphoto itself), NOT our unfilled-slot race.  Mislabelling it that
         * way sent every investigation down the wrong path.
         *
         * Scan the slot words with plain volatile loads (async-signal-safe: no
         * malloc, no printf, no locking) and report which case we actually have.
         * A genuine unfilled slot is still possible -- if any word is zero we
         * name it, because that IS our bug and it is actionable. */
        size_t zero_count = 0;
        const char *first_zero = NULL;
        for (size_t i = 0; i < STAGE2_SLOTS_LEN; i++) {
            uintptr_t tgt = *(volatile uintptr_t *)STAGE2_SLOTS[i].slot;
            if (tgt == 0) {
                zero_count++;
                if (!first_zero)
                    first_zero = STAGE2_SLOTS[i].name;
            }
        }
        if (zero_count) {
            s_write("NULL jump with ");
            s_write_dec((int)zero_count);
            s_write(" slot(s) == 0 -- UNFILLED SLOT (first: ");
            s_write(first_zero ? first_zero : "?");
            s_write(") -- this IS the pre-fix race\n");
        } else {
            s_write("NULL jump with ALL slots non-zero -- NOT the pre-fix "
                    "unfilled-slot race; a null pointer call inside an already-"
                    "resolved target (core/ptp2/pentax or pgphoto)\n");
        }
    } else if (pc == (uintptr_t)stage2_abort_stub) {
        s_write("== stage2_abort_stub (fail-closed landing pad)\n");
    } else {
        const char *hit = NULL;
        for (size_t i = 0; i < STAGE2_SLOTS_LEN; i++) {
            uintptr_t tgt = *(volatile uintptr_t *)STAGE2_SLOTS[i].slot;
            if (tgt == pc) { hit = STAGE2_SLOTS[i].name; break; }
        }
        if (hit) {
            s_write("== target of slot ");
            s_write(hit);
            s_write(" (jump to a resolved/bad target)\n");
        } else {
            s_write("not null, not the stub, not a current slot target\n");
        }
    }

    s_write("[stage2]   last checkpoint reached: ");
    s_write((const char *)g_last_ckpt);
    s_write("\n");

#ifndef STAGE2_NO_CONSTRUCTOR
    s_dump_process_maps();
#endif

    /* Restore default disposition and re-raise so the real exit code (139/…)
     * remains visible to the launcher. */
    signal(sig, SIG_DFL);
    raise(sig);
}

static int g_crash_reasserted;

static void install_one_crash_handler(int sig)
{
    struct sigaction sa;

    memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = stage2_crash_handler;
    sa.sa_flags = SA_SIGINFO;
    sigemptyset(&sa.sa_mask);
    sigaction(sig, &sa, NULL);
}

static void install_crash_handler(void)
{
    install_one_crash_handler(SIGSEGV);
    install_one_crash_handler(SIGBUS);
    install_one_crash_handler(SIGILL);
}

/* Re-assert our handler after the host application has installed its own.
 *
 * Observed on device (Clog_000249, three recorded deaths): the wrapper samples
 * the child's SigCgt as 0x188001e48, which covers SIGILL/SIGBUS/SIGSEGV *and*
 * SIGUSR1/SIGUSR2/SIGRTMIN+3. Our constructor installs only the first three,
 * so the broader set is polestar_app's, installed after us and superseding us.
 * The result is that a real fault is fatal but silent: `wait_status=132`
 * (SIGILL) and `=139` (SIGSEGV) are recorded by the wrapper, while
 * "[stage2] *** CRASH" / "pc classify" appears 0 times in 235 MB of retained
 * logs. The one datum that would localise the #176 death -- the faulting PC --
 * is thrown away because of the installation order.
 *
 * Re-asserting from the init shim (which necessarily runs after the app has
 * set up) puts us back in front for the capture. Opt-in: production behaviour
 * is unchanged unless STAGE2_REASSERT_CRASH_HANDLER is set, so this is a
 * diagnostic for the reproduction run and not a silent change to the shipped
 * signal disposition. It deliberately does NOT chain to the displaced handler:
 * that handler belongs to the application and calling an unknown SA_SIGINFO
 * handler with a synthesised siginfo_t risks a second fault inside the crash
 * path, which would lose the record we are trying to keep. The handler already
 * restores SIG_DFL and re-raises, so the process still dies of the original
 * signal and the wrapper's wait_status is unaffected. */
static void stage2_reassert_crash_handler(void)
{
    const char *want = getenv("STAGE2_REASSERT_CRASH_HANDLER");

    if (g_crash_reasserted) return;
    if (!want || !want[0] || !strcmp(want, "0")) return;
    g_crash_reasserted = 1;
    install_one_crash_handler(SIGSEGV);
    install_one_crash_handler(SIGBUS);
    install_one_crash_handler(SIGILL);
    s_write("[stage2] reassert: crash handler re-installed ahead of the first "
            "capture (the application's own handler is superseded for these "
            "three signals)\n");
}

/* ---------------------------------------------------------------------------
 * TEST-ONLY hooks (env-gated; production no-ops unless the env var is set).
 * They let the single-threaded qemu harness exercise the two device-only paths.
 * ------------------------------------------------------------------------- */
static void maybe_test_early_call(void)
{
    /* Simulate "a boundary fn is called before its slot is filled": reproduce the
     * in-file trampoline's second instruction by hand -- `ldr pc,[r12]` with
     * r12 == &slot -- during the pre-fill window.  The slot currently holds
     * &stage2_abort_stub, so this lands in the stub with r12==&slot exactly like
     * the real trampoline, giving a clean named abort (exit 97) instead of a null
     * jump.  This needs no dynamic symbol export (a non-PIE harness/pgphoto does
     * not put gp_* in .dynsym), so it faithfully models the device path. */
    if (!getenv("STAGE2_TEST_EARLY_CALL")) return;
    uintptr_t slot = STAGE2_SLOTS[16].slot;        /* gp_camera_init's slot */
    s_write("[stage2] TEST: a thread calls gp_camera_init via its trampoline "
            "BEFORE fill (expect clean abort stub, NOT segfault)\n");
#ifdef STAGE2_NO_CONSTRUCTOR
    stage2_abort_report(slot);
#else
    __asm__ volatile(
        "mov r12, %0\n\t"
        "ldr pc, [r12]\n\t"                        /* == the trampoline's 2nd insn */
        : : "r"(slot) : "r12", "memory");
#endif
}

static void maybe_test_segv(void)
{
    /* Deliberately fault so the crash handler's output can be inspected.  Use a
     * NULL-pointer DATA write (si_addr==0, pc==the faulting store): qemu-user
     * delivers this to the guest handler cleanly.  (A null EXECUTE / jump-to-0
     * would trip an unrelated qemu-user TB-translation assertion, not our code;
     * on the real device the same handler catches the pc==0 null-jump too.) */
    if (!getenv("STAGE2_TEST_SEGV")) return;
    s_write("[stage2] TEST: forcing a deliberate NULL-pointer write to exercise "
            "the crash handler\n");
    *(volatile int *)0 = 0;
}

/* ---------------------------------------------------------------------------
 * Session 18: create the slot page.  The slots are NOT the executable's .bss any
 * more (the device's kernel did not reliably map the extended-.bss region
 * writable).  This is the constructor's first memory action: confirm nothing
 * already overlaps the fixed slot region, then mmap a fresh anonymous
 * PROT_READ|PROT_WRITE page MAP_FIXED at STAGE2_SLOT_BASE.
 *
 *   - overlap (something already mapped there): log the offending /proc/self/maps
 *     line and _exit(96) -- REFUSE, never MAP_FIXED-clobber a live mapping.  On
 *     the real device this is what confirms STAGE2_SLOT_BASE is actually free: if
 *     a future firmware maps something there, the loader aborts cleanly instead of
 *     corrupting it.
 *   - mmap failure: log errno and _exit(97) -- never proceed without the page.
 *
 * On success the guaranteed-fresh RW page is in place before slots-safe-init
 * writes &abort_stub into every slot.
 * ------------------------------------------------------------------------- */
static void map_slot_page(void)
{
    const uintptr_t lo = STAGE2_SLOT_LO;
    const uintptr_t hi = STAGE2_SLOT_LO + STAGE2_SLOT_PAGE;

    /* TEST-ONLY (env-gated; production no-op): pre-occupy the slot page so the
     * overlap pre-check below trips.  Single-threaded qemu cannot otherwise force
     * a collision at a fixed vaddr; this models "something is already mapped
     * there" so the refuse-not-clobber path is exercised by exit code. */
    if (getenv("STAGE2_TEST_MAP_OVERLAP")) {
        mmap((void *)lo, STAGE2_SLOT_PAGE, PROT_READ,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
        s_write("[stage2] TEST: pre-occupied the slot page to exercise the "
                "overlap pre-check (expect clean refusal, exit 96)\n");
    }

    /* Pre-check: refuse if ANYTHING already overlaps [lo,hi). */
    FILE *mf = fopen("/proc/self/maps", "r");
    if (mf) {
        char line[512];
        while (fgets(line, sizeof line, mf)) {
            unsigned long s = 0, e = 0;
            if (sscanf(line, "%lx-%lx", &s, &e) == 2 &&
                (uintptr_t)s < hi && (uintptr_t)e > lo) {
                fprintf(stderr,
                        "[stage2] FATAL slot page [%#lx,%#lx) already mapped -- "
                        "refusing to clobber it. Offending region: %s",
                        (unsigned long)lo, (unsigned long)hi, line);
                fclose(mf);
                _exit(96);
            }
        }
        fclose(mf);
    } else {
        /* Cannot read maps -> cannot prove the region is free.  Do NOT blindly
         * MAP_FIXED (that could clobber).  Abort cleanly. */
        fprintf(stderr, "[stage2] FATAL cannot open /proc/self/maps (%s) -- "
                        "cannot confirm slot page @%#lx is free; aborting\n",
                strerror(errno), (unsigned long)lo);
        _exit(96);
    }

    /* TEST-ONLY (env-gated; production no-op): force the mmap to fail to exercise
     * the mmap-failure abort by exit code.  Drop MAP_ANONYMOUS while keeping fd=-1
     * -> the kernel returns EBADF (reliable under qemu-user, unlike len 0). */
    int flags = MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED;
    if (getenv("STAGE2_TEST_MAP_FAIL")) flags = MAP_PRIVATE | MAP_FIXED;

    void *p = mmap((void *)lo, STAGE2_SLOT_PAGE, PROT_READ | PROT_WRITE,
                   flags, -1, 0);
    if (p == MAP_FAILED || (uintptr_t)p != lo) {
        int en = errno;
        fprintf(stderr,
                "[stage2] FATAL mmap slot page @%#lx failed: errno=%d (%s) -- "
                "never proceeding without a writable slot page; aborting\n",
                (unsigned long)lo, en, strerror(en));
        _exit(97);
    }
    g_last_ckpt = "mmap slot page ok";
    fprintf(stderr, "[stage2] mmap slot page @%#lx ok (fresh RW anon page, "
                    "%u B)\n", (unsigned long)lo, STAGE2_SLOT_PAGE);
}

/* Still capture must preserve the exact dlsym target.  Keep this decision in a
 * small testable helper so a future Stage-2 policy cannot silently reintroduce
 * the extra capture ABI boundary. */
typedef int (*stage2_gp_camera_capture_fn)(void *camera, int type,
                                           void *path, void *context);
static stage2_gp_camera_capture_fn g_real_gp_camera_capture = NULL;
static _Atomic unsigned long g_capture_trace_seq = 0;

/* Trace and protection share one wrapper so diagnostic runs cannot bypass
 * the enabled guard or outcome check. The core is still called exactly once.
 * Empty-path validation is an API guard, not proof of disk publication or
 * correct handling by the closed caller (see #186/#188). */
static int stage2_capture_trace_enabled(void)
{
    const char *e = getenv("STAGE2_CAPTURE_TRACE");
    return e && strcmp(e, "0") != 0;
}

static int stage2_capture_empty_path_check_enabled(void)
{
    const char *e = getenv("STAGE2_CAPTURE_EMPTY_PATH_CHECK");
    return !e || strcmp(e, "0") != 0;
}

static int stage2_capture_storefull_remap_enabled(void)
{
    const char *e = getenv("STAGE2_CAPTURE_STOREFULL_REMAP");
    return !e || strcmp(e, "0") != 0;
}

/* Issue #362: companion reporting. Default on; STAGE2_EXTRA_CAPTURE_REPORT=0
 * is the escape hatch, matching every other capture mode in this file. */
static int stage2_extra_capture_report_enabled(void)
{
    const char *e = getenv("STAGE2_EXTRA_CAPTURE_REPORT");
    return !e || strcmp(e, "0") != 0;
}

/* gp_camera_get_extra_capture_files(Camera*, CameraFilePath*, int, int*).
 * Mirrored rather than included: the loader deliberately has no libgphoto2
 * headers on its include path (see the CameraFilePath comment below). */
typedef int (*stage2_get_extra_files_fn)(void *camera, void *paths,
                                         int max_count, int *count);
static stage2_get_extra_files_fn g_real_get_extra_files = NULL;
/* Set once a lookup has failed, so an older core without the symbol is not
 * re-resolved on every single capture. */
static int g_extra_files_lookup_failed = 0;

#define STAGE2_EXTRA_MAX 8
/* CameraFilePath: char name[128]; char folder[1024]. */
#define STAGE2_CAMERA_FILE_PATH_SIZE (128 + 1024)

/* Surface companions that the camlib detected but nobody asked for.
 *
 * Why this exists.  On a JPG+RAW capture the ptp2 Pentax driver reads the
 * output mode immediately before the shutter and records every extra member of
 * the exposure in params->pentax.extra_capture_count / extra_capture_files,
 * exposed through gp_camera_get_extra_capture_files().  Detection demonstrably
 * works: the [pentax] initiate-enter marker shows companions=1 on dual-format
 * captures across retained logs.  Nothing consumes it.  `strings` against the
 * deployed binaries gives zero references to extra_capture in pgphoto.stage2ondisk
 * and zero in libpolaris_stage2.so, so a companion is detected, paid for in
 * camera-side capture time, and then silently dropped -- which is exactly the
 * reported symptom "RAW+JPEG shown as RAW", with no error anywhere because
 * nothing ever asks for the second file.
 *
 * pgphoto is closed and cannot be changed here, so this loader queries the
 * driver itself after a successful still capture and makes the gap visible.
 * This deliberately does NOT alter the capture result: a failure to report is
 * never a reason to fail an exposure that actually happened.  It also does not
 * download anything -- the loader cannot know pgphoto's destination directory,
 * and writing a companion somewhere the closed caller will not look for it is
 * worse than not writing it.  Delivery remains open; what closes here is the
 * silence. */
static void stage2_report_extra_capture_files(void *camera)
{
    char buf[STAGE2_EXTRA_MAX * STAGE2_CAMERA_FILE_PATH_SIZE];
    int count = -1;
    int i, rc;

    if (!g_real_get_extra_files && !g_extra_files_lookup_failed) {
        if (g_stage2_core)
            g_real_get_extra_files = (stage2_get_extra_files_fn)
                dlsym(g_stage2_core, "gp_camera_get_extra_capture_files");
        /* In a process where the constructor never ran (offline tests) the core
         * handle is NULL, so fall back to the global namespace. */
        if (!g_real_get_extra_files)
            g_real_get_extra_files = (stage2_get_extra_files_fn)
                dlsym(RTLD_DEFAULT, "gp_camera_get_extra_capture_files");
        if (!g_real_get_extra_files)
            g_extra_files_lookup_failed = 1;
    }
    /* Older cores have no such symbol; there is nothing to ask. */
    if (!g_real_get_extra_files)
        return;

    memset(buf, 0, sizeof buf);
    rc = g_real_get_extra_files(camera, buf, STAGE2_EXTRA_MAX, &count);
    if (rc != 0) {
        /* GP_ERROR_NOT_SUPPORTED (-6) is the documented answer for a body or
         * camlib without dual-format support: normal, not a defect. */
        if (rc != STAGE2_GP_ERROR_NOT_SUPPORTED)
            fprintf(stderr, "[stage2] extra-capture-query=error ret=%d -- "
                            "companion count unknown (issue #362)\n", rc);
        return;
    }
    if (count <= 0)
        return;   /* single-format capture, nothing expected */

    fprintf(stderr, "[stage2] extra-capture count=%d primary delivered but "
                    "%d companion(s) of the same exposure were NOT requested by "
                    "any consumer -- pgphoto never calls "
                    "gp_camera_get_extra_capture_files (issue #362)\n",
            count, count);
    for (i = 0; i < count && i < STAGE2_EXTRA_MAX; i++) {
        char *p = buf + (i * STAGE2_CAMERA_FILE_PATH_SIZE);
        fprintf(stderr, "[stage2] extra-capture[%d] folder=%.1024s name=%.128s\n",
                i, p + 128, p);
    }
    fflush(stderr);
}

static int stage2_guarded_gp_camera_capture(void *camera, int type,
                                           void *path, void *context)
{
    int trace = stage2_capture_trace_enabled();
    int protected = stage2_capture_guard_enabled() ||
                    stage2_capture_empty_path_check_enabled();
    unsigned long seq = 0;
    if (trace) {
        if (!g_real_gp_camera_capture && g_stage2_core)
            g_real_gp_camera_capture = (stage2_gp_camera_capture_fn)
                dlsym(g_stage2_core, "gp_camera_capture");
        seq = atomic_fetch_add(&g_capture_trace_seq, 1) + 1;
        fprintf(stderr, "[stage2-trace] capture-enter seq=%lu pid=%ld type=%d camera=%p mono_ms=%lld\n",
                seq, (long)getpid(), type, camera, stage2_monotonic_ms());
    }
    if (!g_real_gp_camera_capture)
        return -1;                                   /* GP_ERROR */
    if (protected)
        atomic_store(&g_capture_in_flight, 1);
    int ret = g_real_gp_camera_capture(camera, type, path, context);
    if (protected)
        atomic_store(&g_capture_in_flight, 0);
    /* Keep the trace's return marker the raw core result; any conversion
     * below logs its own outcome and returns the validated result. */
    if (trace)
        fprintf(stderr, "[stage2-trace] capture-return seq=%lu ret=%d pid=%ld camera=%p mono_ms=%lld\n",
                seq, ret, (long)getpid(), camera, stage2_monotonic_ms());
    /* Issue #181 follow-up: pgphoto's capture_generic() prints "Could not
     * capture image." for any non-zero result but then returns only for an
     * explicit allowlist (-6, -3, -112, -115, -53, -60, -110, -114).  Every
     * other code falls through to the download path and is reported upstream as
     * a successful capture.  GP_ERROR_FIXED_LIMIT_EXCEEDED (-8) is not on that
     * list, and this libgphoto2 produces it from six places:
     *   library.c:126          PTP_RC_StoreFull (0x200c) -- camera card full
     *   pentax-publication.c:40  publication slot index out of range
     *   pentax-utils.c:1397/1426 requested size exceeds the capture buffer
     *   pentax-utils.c:1481      formatted filename longer than the buffer
     *   pentax-utils.c:1700      runaway command-count guard (>100000)
     * Two captures on the K-1 II rig returned gp=-8 and both reached the client
     * as "captureImage ret 0" with no file on the card, while codes on the list
     * (-110 x14, -112 x3) propagated normally.  Remap it onto
     * GP_ERROR_NO_SPACE (-115), which is on the list.  That code is exact for
     * StoreFull and approximate for the other five, but all six are genuine
     * failures that must never be reported as a successful exposure, and
     * surfacing them beats silently dropping a frame from an astro stack. */
    if (ret == STAGE2_GP_ERROR_FIXED_LIMIT_EXCEEDED &&
        stage2_capture_storefull_remap_enabled()) {
        fprintf(stderr, "[stage2] capture-outcome=storefull ret=-8 -> -115 "
                        "(GP_ERROR_NO_SPACE) -- pgphoto drops unmapped error "
                        "codes and would report success (issue #181)\n");
        return STAGE2_GP_ERROR_NO_SPACE;
    }
    if (ret == 0 && type == STAGE2_GP_CAPTURE_IMAGE && path &&
        stage2_capture_empty_path_check_enabled()) {
        /* CameraFilePath layout (gphoto2-camera.h): char name[128];
         * char folder[1024].  Do not include the header here (the loader
         * deliberately avoids libgphoto2 headers); mirror the layout. */
        char *name = (char *)path;
        char *folder = (char *)path + 128;
        if (name[0] == '\0' || folder[0] == '\0') {
            fprintf(stderr, "[stage2] capture-outcome=empty-path ret=0 "
                            "name_empty=%d folder_empty=%d -- reporting "
                            "GP_ERROR_CAMERA_ERROR instead of false success "
                            "(issue #183)\n",
                    name[0] == '\0', folder[0] == '\0');
            return STAGE2_GP_ERROR_CAMERA_ERROR;
        }
    }
    /* Issue #362: the primary file is what pgphoto asked for and got.  Ask the
     * driver whether the same exposure had companions it never requested, so a
     * silently dropped RAW stops being invisible.  Runs after the empty-path
     * guard so a bogus success is not reported as a partial delivery, and
     * never changes ret: an exposure that happened must not be failed because
     * reporting it was impossible. */
    if (ret == 0 && type == STAGE2_GP_CAPTURE_IMAGE &&
        stage2_extra_capture_report_enabled())
        stage2_report_extra_capture_files(camera);
    return ret;
}

/* ---------------------------------------------------------------------------
 * Wait-event tracing (STAGE2_CAPTURE_TRACE).  Observation only.
 *
 * A wait-clamp (STAGE2_CAPTURE_WAIT_CLAMP_MS) was tried here on 2026-12-01 to
 * shorten how long the core holds camera->pc->used inside gp_camera_wait_for_event.
 * It is REMOVED: on the K-1 II clamping the wait to 100 ms did not deliver a
 * single file (see docs/issue-capture-delivery-camera-busy.md).  Shipping it
 * would have changed pgphoto's pacing for no proven benefit, so this slot is
 * tracing again and changes nothing when STAGE2_CAPTURE_TRACE is unset.
 *
 * What this trace can and cannot tell us: a ret=-110 here means THIS call was
 * refused by the core's CHECK_INIT, i.e. camera->pc->used was already non-zero.
 * It does NOT say who set it -- pc->used is a bare counter with no owner field, so
 * no tid-only trace can name the holder.  A -110 on the event loop's OWN wait call
 * is still valuable: it shows the counter was held independently of the download,
 * which is what makes a stuck/leaked counter the leading hypothesis.
 * ------------------------------------------------------------------------- */
/* Preserve caller-owned event storage and timeout. Suppress routine short
 * polls: pgphoto can request an event every 10 ms while awaiting companions. */
typedef int (*stage2_wait_event_fn)(void *, int, void *, void **, void *);
static stage2_wait_event_fn g_real_wait_event;

/* GP_ERROR_CAMERA_BUSY is -110 in every libgphoto2 release we ship against. */
#define STAGE2_GP_ERROR_CAMERA_BUSY_RETRYABLE (-110) /* GP_ERROR_CAMERA_BUSY */

static int stage2_trace_wait_event(void *camera, int timeout_ms, void *event_type,
                                   void **event_data, void *context)
{
    long long start = stage2_monotonic_ms();
    int rc = g_real_wait_event(camera, timeout_ms, event_type, event_data, context);
    int saved_errno = errno;
    long long end = stage2_monotonic_ms();
    /* tid is the CALLER's tid, recorded so a refusal can be attributed to a call
     * site.  It must not be read as identifying who holds camera->pc->used: the
     * guard has no owner field, and on the K-1 II the event-loop and download calls
     * share a tid simply because pgphoto calls them sequentially on one thread
     * (wait_and_handle_event -> save_captured_file -> getImageToBuffer).  Naming the
     * holder needs enter/exit pairing, not a caller tid.  -110 is emitted even on a
     * short poll: an instant CHECK_INIT refusal is the event worth keeping, and it
     * is rare.  The caller's timeout_ms is passed through unmodified -- this shim
     * never alters behaviour, only observes it. */
    if (timeout_ms >= 250 || end - start >= 250 || rc == STAGE2_GP_ERROR_CAMERA_BUSY_RETRYABLE)
        fprintf(stderr, "[stage2-trace] wait-event pid=%ld tid=%d camera=%p start_ms=%lld "
                        "end_ms=%lld requested_ms=%d ret=%d\n",
                (long)getpid(), (int)syscall(SYS_gettid), camera, start, end,
                timeout_ms, rc);
    errno = saved_errno;
    return rc;
}

/* ------------------------------------------------------------------ *
 * Capture-delivery retry (docs/issue-capture-delivery-camera-busy.md)
 *
 * pgphoto runs an event loop that calls gp_camera_wait_for_event() continuously
 * while a capture is in flight.  In the matched libgphoto2 core that call is
 * guarded by CHECK_INIT, which sets camera->pc->used for the WHOLE blocking wait
 * and only clears it via CAMERA_UNUSED when it returns:
 *
 *     libgphoto2/gphoto2-camera.c:196-198  (CHECK_INIT)
 *         if ((c)->pc->used) return (GP_ERROR_CAMERA_BUSY);
 *         (c)->pc->used++;
 *
 * So any other thread calling a CHECK_INIT-guarded function while the event
 * thread is parked gets GP_ERROR_CAMERA_BUSY (-110) immediately, with no PTP
 * traffic at all.
 *
 * pgphoto's download path (getImageToBuffer, gpManager.decompiled.c:4365) starts
 * with gp_camera_folder_list_files() and then calls gp_camera_file_get().  Both
 * are CHECK_INIT-guarded, so while some other thread is inside a guarded call the
 * very first download call is refused instantly.  That is exactly what the K-1 II
 * logs show: the exposure succeeds (captureImageEvent:0 Path:K1II8859.JPG),
 * "get file to buffer" reports 0 ms -- an instant refusal, not a transfer --
 * captureImage returns -110, and pgphoto collapses that to -1005 for the app.
 *
 * Deliberately NOT applied to gp_camera_capture itself: an initiate retry could
 * double-expose.  Only read-only download calls are retried.
 *
 * HARDWARE DISPROOF (K-1 II, 2026-12-01) -- READ BEFORE RELYING ON THIS.
 * This shim was written against the premise that pc->used is released between
 * event-loop polls, so a bounded sleep can land in one of those gaps.  That
 * premise is FALSE on this rig and the retry recovered nothing:
 *
 *   - 120 attempts / 11911 ms budget: every attempt refused -110 in <1 ms.
 *     There was no gap to land in, so sleeping cannot help here.  NOTE: this figure
 *     and the trace behind it were never persisted (Clog rotated on reboot), so treat
 *     it as a session observation, not a quotable measurement.
 *   - The vendor's own control flow argues against a transient holder at all: both
 *     gp_camera_wait_for_event and gp_camera_capture RETURN -- running CAMERA_UNUSED --
 *     before save_captured_file/getImageToBuffer runs (see
 *     docs/evidence/k1ii-v122-full-round-plan-20261201/.../HANDOVER.md §10).  So there
 *     is no open outer guarded call to re-enter, and the leading explanation is a
 *     counter that never decremented rather than a holder that would eventually release.
 *   - A /proc/self/task dump taken mid-starvation showed no thread blocked in
 *     USB I/O.  pgphoto's ipc_msg_loop (tid 1164) was state=R wchan=0.
 *
 * state=R with wchan=0 means only that the task was running in userspace at the
 * instant of the sample.  It is NOT proof that ipc_msg_loop owns pc->used, and no
 * instrumentation here has yet identified the owner -- pc->used carries no thread
 * identity, so a caller tid cannot name it.  That remains a hypothesis.
 *
 * So this retry is a no-op on the observed failure and only converts an instant
 * failure into a multi-second stall.  It is DEFAULT OFF.  It is kept as an opt-in
 * diagnostic (=1) because it is still correct for a genuinely transient refusal,
 * and it must never be described as a fix.
 * ------------------------------------------------------------------ */

typedef int (*stage2_folder_list_files_fn)(void *camera, const char *folder,
                                           void *list, void *context);
typedef int (*stage2_file_get_fn)(void *camera, const char *folder,
                                  const char *file, int type,
                                  void *f, void *context);

static stage2_folder_list_files_fn g_real_folder_list_files;
static stage2_file_get_fn          g_real_file_get;

/* DEFAULT OFF -- this is a DIAGNOSTIC, not a fix.  See the disproof above and
 * docs/issue-capture-delivery-camera-busy.md.  On the observed K-1 II failure no
 * gap in camera->pc->used ever opens, so retrying cannot deliver the file; it only
 * turns an instant -110 into a stall.  Enable (=1) solely to measure how long a
 * refusal persists on a rig where you have independently proven the holder is
 * transient.
 */
static int stage2_capture_delivery_retry_enabled(void)
{
    const char *e = getenv("STAGE2_CAPTURE_DELIVERY_RETRY");
    return e && strcmp(e, "0") != 0;
}

/* Attempts and spacing.  pgphoto's event loop polls on a ~10 ms cadence, so gaps
 * open frequently; the defaults cover a full poll cycle several times over while
 * still bounding the worst case to a couple of seconds. */
static int stage2_delivery_retry_attempts(void)
{
    const char *e = getenv("STAGE2_CAPTURE_DELIVERY_RETRY_ATTEMPTS");
    int n = e ? atoi(e) : 40;
    if (n < 1) n = 1;
    if (n > 200) n = 200;          /* hard bound: <= ~10 s at the default spacing */
    return n;
}

static int stage2_delivery_retry_sleep_ms(void)
{
    const char *e = getenv("STAGE2_CAPTURE_DELIVERY_RETRY_MS");
    int n = e ? atoi(e) : 50;
    if (n < 1) n = 1;
    if (n > 500) n = 500;
    return n;
}

/* Retry a read-only download call while another thread transiently holds the
 * camera.  Returns the first non-BUSY result, or the last BUSY result once the
 * budget is exhausted.  `call` is invoked with an opaque context so this stays
 * plain C -- no closures. */
static int stage2_retry_on_camera_busy(const char *what,
                                       int (*call)(void *ctx), void *ctx)
{
    int attempts = stage2_delivery_retry_attempts();
    int sleep_ms = stage2_delivery_retry_sleep_ms();
    long long started = stage2_monotonic_ms();
    int rc;

    for (int i = 1; i <= attempts; i++) {
        rc = call(ctx);
        if (rc != STAGE2_GP_ERROR_CAMERA_BUSY_RETRYABLE) {
            if (i > 1)
                fprintf(stderr, "[stage2] delivery-retry %s recovered after %d "
                                "attempt(s) held_ms=%lld ret=%d\n",
                        what, i, stage2_monotonic_ms() - started, rc);
            return rc;
        }
        if (i < attempts) {
            struct timespec ts;
            ts.tv_sec = sleep_ms / 1000;
            ts.tv_nsec = (long)(sleep_ms % 1000) * 1000000L;
            nanosleep(&ts, NULL);   /* pc->used is released between event polls */
        }
    }
    fprintf(stderr, "[stage2] delivery-retry %s still CAMERA_BUSY after %d "
                    "attempt(s) held_ms=%lld -- surfacing -110 unchanged\n",
            what, attempts, stage2_monotonic_ms() - started);
    return rc;
}

struct stage2_list_files_ctx {
    void *camera; const char *folder; void *list; void *context;
};

static int stage2_call_folder_list_files(void *vctx)
{
    struct stage2_list_files_ctx *c = (struct stage2_list_files_ctx *)vctx;
    return g_real_folder_list_files(c->camera, c->folder, c->list, c->context);
}

struct stage2_file_get_ctx {
    void *camera; const char *folder; const char *file; int type;
    void *f; void *context;
};

static int stage2_call_file_get(void *vctx)
{
    struct stage2_file_get_ctx *c = (struct stage2_file_get_ctx *)vctx;
    return g_real_file_get(c->camera, c->folder, c->file, c->type, c->f,
                           c->context);
}

static int stage2_shim_gp_camera_folder_list_files(void *camera,
                                                   const char *folder,
                                                   void *list, void *context)
{
    struct stage2_list_files_ctx ctx;
    if (!g_real_folder_list_files)
        return STAGE2_GP_ERROR_CAMERA_BUSY_RETRYABLE;   /* never fabricate success */
    ctx.camera = camera; ctx.folder = folder; ctx.list = list; ctx.context = context;
    int rc = stage2_retry_on_camera_busy("folder_list_files",
                                         stage2_call_folder_list_files, &ctx);
    if (getenv("STAGE2_CAPTURE_TRACE"))
        fprintf(stderr, "[stage2-trace] folder_list_files pid=%ld tid=%d camera=%p "
                        "ret=%d\n",
                (long)getpid(), (int)syscall(SYS_gettid), camera, rc);
    return rc;
}

static int stage2_shim_gp_camera_file_get(void *camera, const char *folder,
                                          const char *file, int type,
                                          void *f, void *context)
{
    struct stage2_file_get_ctx ctx;
    if (!g_real_file_get)
        return STAGE2_GP_ERROR_CAMERA_BUSY_RETRYABLE;   /* never fabricate success */
    ctx.camera = camera; ctx.folder = folder; ctx.file = file; ctx.type = type;
    ctx.f = f; ctx.context = context;
    int rc = stage2_retry_on_camera_busy("file_get", stage2_call_file_get, &ctx);
    if (getenv("STAGE2_CAPTURE_TRACE"))
        fprintf(stderr, "[stage2-trace] file_get pid=%ld tid=%d camera=%p file=%s ret=%d\n",
                (long)getpid(), (int)syscall(SYS_gettid), camera,
                file ? file : "(null)", rc);
    return rc;
}

static void *stage2_capture_slot_target(const char *name, void *resolved)
{
    /* Delivery retry composes at the download boundary. It must NOT early-return:
     * this function also wires the wait-event trace and the capture guard below,
     * and disabling one mode must never silently disable the others. */
    if (stage2_capture_delivery_retry_enabled()) {
        if (resolved && name && strcmp(name, "gp_camera_folder_list_files") == 0) {
            g_real_folder_list_files = (stage2_folder_list_files_fn)resolved;
            fprintf(stderr, "[stage2] delivery-retry: gp_camera_folder_list_files "
                            "slot -> shim\n");
            return (void *)&stage2_shim_gp_camera_folder_list_files;
        }
        if (resolved && name && strcmp(name, "gp_camera_file_get") == 0) {
            g_real_file_get = (stage2_file_get_fn)resolved;
            fprintf(stderr, "[stage2] delivery-retry: gp_camera_file_get slot -> shim\n");
            return (void *)&stage2_shim_gp_camera_file_get;
        }
    }
    if (resolved && name && strcmp(name, "gp_camera_wait_for_event") == 0 &&
        stage2_capture_trace_enabled()) {
        g_real_wait_event = (stage2_wait_event_fn)resolved;
        return (void *)&stage2_trace_wait_event;
    }
    if (name && strcmp(name, "gp_camera_capture") == 0) {
        /* All enabled capture modes compose at the same call boundary.
         * With every mode off, preserve the exact resolved core target. */
        if (stage2_capture_trace_enabled() || stage2_capture_guard_enabled() ||
            stage2_capture_empty_path_check_enabled() ||
            stage2_capture_storefull_remap_enabled() ||
            stage2_extra_capture_report_enabled()) {
            g_real_gp_camera_capture = (stage2_gp_camera_capture_fn)resolved;
            return (void *)&stage2_guarded_gp_camera_capture;
        }
    }
    return resolved;
}

/* STAGE2_NO_CONSTRUCTOR is defined ONLY by the offline unit test that #includes
 * this file to exercise the shims directly; production builds always run the
 * constructor at load. */
#ifndef STAGE2_NO_CONSTRUCTOR
__attribute__((constructor))
#endif
static void stage2_ondisk_init(void)
{
    /* Unbuffered stderr so a crash never hides the last checkpoint. */
    setvbuf(stderr, NULL, _IONBF, 0);

    /* (2) Crash handler FIRST -- so a fault anywhere below is pinpointed. */
    install_crash_handler();

    /* (0) SLOT PAGE FIRST -- create the guaranteed-writable slot page (Session 18)
     * before any slot is touched.  Confirms the region is free, then MAP_FIXED an
     * anonymous RW page; refuses cleanly (never clobbers) on overlap / mmap fail. */
    map_slot_page();

    /* (1) SLOTS-SAFE-INIT -- before dlopen, before resolution, before the
     * CAMLIBS log.  Every slot -> &abort_stub, then a store barrier so other
     * threads (spCamera IPC / httpd, or a re-exec sibling) observe the stub
     * immediately.  These are plain stores into the fresh RW anon page mmap'd
     * above -- no mprotect, no .text write.  A re-exec (execve of self) gives a
     * fresh address space, so each pass's constructor maps its own page and
     * stub-fills cleanly (no inherited slot page to trip the overlap check). */
    for (size_t i = 0; i < STAGE2_SLOTS_LEN; i++)
        slot_store(STAGE2_SLOTS[i].slot, (void *)stage2_abort_stub);
    __sync_synchronize();                       /* publish the stub to all threads */
    g_last_ckpt = "init: stubbed slots";
    fprintf(stderr, "[stage2] init: stubbed %zu slots (fail-closed baseline; "
                    "slot base %#lx)\n",
            STAGE2_SLOTS_LEN, (unsigned long)STAGE2_SLOT_LO);

    /* Point the self-contained core at the Stage-2 camlib/iolib dirs.
     * overwrite=0: a command-line CAMLIBS/IOLIBS override wins. */
    setenv("CAMLIBS", STAGE2_CAMLIBS_DIR, 0);
    setenv("IOLIBS",  STAGE2_IOLIBS_DIR,  0);
    fprintf(stderr, "[stage2] on-disk loader: CAMLIBS=%s IOLIBS=%s\n",
            getenv("CAMLIBS"), getenv("IOLIBS"));

    maybe_test_early_call();   /* env-gated; no-op in production */
    maybe_test_segv();         /* env-gated; no-op in production */

    void *core = dlopen_pref("STAGE2_CORE_PATH", STAGE2_CORE_PATH,
                             STAGE2_CORE_SONAME, "core");
    if (!core) {
        fprintf(stderr, "[stage2] dlopen core FAILED (%s) -- all %zu slots left "
                        "at abort stub (fail-closed)\n", dlerror(),
                STAGE2_SLOTS_LEN);
        return;
    }
    g_last_ckpt = "dlopen core ok";
    fprintf(stderr, "[stage2] dlopen core ok\n");
    g_stage2_core = core;   /* SHIM #1: source handle for the shim's lazy dlsym */

    void *port = dlopen_pref("STAGE2_PORT_PATH", STAGE2_PORT_PATH,
                             STAGE2_PORT_SONAME, "port");
    if (!port) {
        fprintf(stderr, "[stage2] dlopen port FAILED (%s) -- all %zu slots left "
                        "at abort stub (fail-closed)\n", dlerror(),
                STAGE2_SLOTS_LEN);
        return;
    }
    g_last_ckpt = "dlopen port ok";
    fprintf(stderr, "[stage2] dlopen port ok\n");

    /* Resolve each boundary symbol and store it into its slot. */
    unsigned filled = 0, unresolved = 0;
    for (size_t i = 0; i < STAGE2_SLOTS_LEN; i++) {
        const char *name = STAGE2_SLOTS[i].name;
#ifdef STAGE2_NATIVE_CAMERA_WORD
        void *native = NULL;
        if (!strcmp(name, "waitCameraIdle")) native = native_wait_camera_idle;
        else if (!strcmp(name, "setCameraStatus")) native = native_set_camera_status;
        else if (!strcmp(name, "setCameraConfig")) native = native_set_camera_config;
#ifdef STAGE2_PREVIEW_REFRESH_RETURN
        else if (!strcmp(name, "deal_camera_control_handler")) native = native_camera_command;
        else if (!strcmp(name, "getCameraConfigInfoAndUpdate")) native = native_camera_info;
        else if (!strcmp(name, "check_client_status")) native = native_client_status;
        else if (!strcmp(name, "stream_write")) native = stream_write;
        else if (!strcmp(name, "compare_shutter")) native = compare_shutter;
#ifdef STAGE2_STOCK_SHUTTER_SECONDS
        else if (!strcmp(name, "shutter_seconds")) native = shutter_seconds;
#endif
#endif
        if (native) {
            slot_store(STAGE2_SLOTS[i].slot, native);
            filled++;
            continue;
        }
#endif
        void *t = dlsym(core, name);
        if (!t) t = dlsym(port, name);
        if (!t) {
            fprintf(stderr, "[stage2] unresolved %s -- slot 0x%08lx left at abort "
                            "stub\n", name, (unsigned long)STAGE2_SLOTS[i].slot);
            unresolved++;
            continue;                                  /* slot stays = abort stub */
        }
        if (!strcmp(name, "gp_camera_exit") && getenv("STAGE2_USB_BINDING_DIR")) {
            binding_real_exit = t;
            slot_store(STAGE2_SLOTS[i].slot, (void *)binding_camera_exit);
            filled++;
            continue;
        }
        /* SHIM #1: gp_camera_init is the ONE slot redirected to a loader-internal
         * wrapper (stage2_shim_gp_camera_init), which then calls the real core
         * init `t` (via g_stage2_core) and populates Benro's storageType@+0x1c
         * after a successful init.  All other non-shimmed slots go DIRECT to the
         * core/port target.  Match by EXACT boundary symbol name (robust to slot
         * ordering). */
        if (strcmp(name, "gp_camera_init") == 0) {
            slot_store(STAGE2_SLOTS[i].slot, (void *)&stage2_shim_gp_camera_init);
            fprintf(stderr, "[stage2] storage: gp_camera_init slot -> shim "
                            "(real core fn cached for pass-through)\n");
            filled++;
            continue;
        }
        /* SHIM #2: gp_camera_set_config is redirected to the capturetarget
         * wrapper (stage2_shim_gp_camera_set_config).  It forces the camera's
         * capturetarget to Internal RAM (when STAGE2_TETHER_CAPTURE is ON) while
         * every other config passes straight through to the real core fn. */
        if (strcmp(name, "gp_camera_set_config") == 0) {
            slot_store(STAGE2_SLOTS[i].slot,
                       (void *)&stage2_shim_gp_camera_set_config);
            fprintf(stderr, "[stage2] capturetarget: gp_camera_set_config slot -> "
                            "shim (real core fn cached for pass-through)\n");
            filled++;
            continue;
        }
        /* SHIM #3: gp_camera_set_single_config is redirected to the single-config
         * capturetarget wrapper (stage2_shim_gp_camera_set_single_config) -- the
         * entry Benro's app actually uses to set individual configs (the primary
         * path per gpManager_update.c).  Same STAGE2_TETHER_CAPTURE gate + Internal
         * RAM forcing as Shim #2; every other single-config passes straight
         * through.  Belt-and-suspenders with the Shim #2 tree-walk fallback. */
        if (strcmp(name, "gp_camera_set_single_config") == 0) {
            slot_store(STAGE2_SLOTS[i].slot,
                       (void *)&stage2_shim_gp_camera_set_single_config);
            fprintf(stderr, "[stage2] capturetarget: gp_camera_set_single_config "
                            "slot -> shim (real core fn cached for pass-through)\n");
            filled++;
            continue;
        }
        /* SHIM #5: gp_camera_capture_preview is redirected to the Pentax
         * preview-backoff wrapper (stage2_shim_gp_camera_capture_preview).  It
         * counts consecutive GP_ERROR_TIMEOUT results and backs off before the
         * next request, bounding pgphoto's otherwise-unbounded preview loop so
         * a dead PC-LV session cannot starve the Wi-Fi radio (#55).  Pure
         * pass-through for non-Pentax models or STAGE2_PENTAX_PREVIEW_BACKOFF=0. */
        if (strcmp(name, "gp_camera_capture_preview") == 0) {
            slot_store(STAGE2_SLOTS[i].slot,
                       (void *)&stage2_shim_gp_camera_capture_preview);
            fprintf(stderr, "[stage2] preview-backoff: gp_camera_capture_preview "
                            "slot -> shim (real core fn cached for pass-through)\n");
            filled++;
            continue;
        }
        /* SHIM #6 (Issue #187): gp_camera_get_single_config is redirected to the
         * shutter-fallback wrapper (stage2_shim_gp_camera_get_single_config).  It
         * passes through normally; on failure for "shutterspeed" (bulb mode /
         * degraded PTP session) it synthesizes a minimal TEXT widget so pgphoto's
         * updateCameraViewFinder does not see ret:-1 and trigger a restart loop.
         * The synthesis is gated by STAGE2_SHUTTER_FALLBACK (default OFF --
         * fail-closed per the #187 review; the wrapper exports it). */
        if (strcmp(name, "gp_camera_get_single_config") == 0) {
            slot_store(STAGE2_SLOTS[i].slot,
                       (void *)&stage2_shim_gp_camera_get_single_config);
            fprintf(stderr, "[stage2] shutter-fallback: gp_camera_get_single_config "
                            "slot -> shim (issue #187)\n");
            filled++;
            continue;
        }
        /* Still capture deliberately remains direct-to-core.  The historical
         * Stage-2 wrapper added a second function-call/ABI boundary around
         * gp_camera_capture and the first-shot K-3 III failures at o-v12j/k/n
         * all crashed at that boundary before the core returned.  Capture
         * readiness, candidate ownership and bounded recovery belong to the
         * matched libgphoto2 core; Stage-2 must not interpose another policy. */
        slot_store(STAGE2_SLOTS[i].slot,
                   stage2_capture_slot_target(name, t));
        filled++;
    }
    g_last_ckpt = "resolved slots";
    fprintf(stderr, "[stage2] resolved %u/%zu\n", filled, STAGE2_SLOTS_LEN);

    /* Publish all slot writes before main() (and Benro's first boundary call)
     * can observe them. */
    __sync_synchronize();
    g_last_ckpt = "slots filled";

    fprintf(stderr, "[stage2] slots filled %u/%zu%s\n",
            filled, STAGE2_SLOTS_LEN,
            unresolved ? " [some unresolved: left at abort stub, fail-closed]"
                       : "");
}
