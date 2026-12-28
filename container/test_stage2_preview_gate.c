/* Issue #147 deterministic tests for the Pentax preview gate in
 * stage2_shim_gp_camera_capture_preview().
 *
 * These pin the CURRENT behaviour of the process-global preview state machine
 * before any ownership refactor is attempted. They are deliberately written
 * against the existing globals so that a later move to a real session-ownership
 * scheduler has something to prove equivalence against -- and so that a
 * regression in error classification cannot ship silently.
 *
 * Coverage maps directly onto #147's "Deterministic tests" list:
 *   - bounded retry by error class      (NOT_SUPPORTED / IO / transient / unknown)
 *   - cancellation                      (-112 -> CAMERA_BUSY, not terminal)
 *   - no tight loop after permanent err (poll N times, zero further PTP traffic)
 *   - generation reset                  (a fresh init re-arms the capability)
 *   - no stale cooldown                 (success clears backoff + counter)
 *   - monotonic timing                  (settle window expiry without sleeping)
 *   - preview consumer backpressure     (min-interval gate suppresses PTP)
 *
 * Not covered here, and deliberately not faked: "capture/config admission while
 * preview active". That decision lives in the request/session ownership layer
 * (stage2_policy.c), which is exactly the boundary #143 must identify first.
 * Inventing a test for it now would encode an unproven ownership model.
 *
 * Timing is deterministic: every window is armed and then advanced by writing
 * the absolute deadline directly, so no test sleeps and none can flake.
 */
#define STAGE2_NO_CONSTRUCTOR 1
#define clock_gettime preview_test_clock
#include "stage2_loader.c"
#undef clock_gettime
extern int clock_gettime(clockid_t, struct timespec *);
static long long replay_ms, fetch_cost_ms;
int preview_test_clock(clockid_t id, struct timespec *ts)
{
    if (!replay_ms || id != CLOCK_MONOTONIC)
        return clock_gettime(id, ts);
    ts->tv_sec = replay_ms / 1000;
    ts->tv_nsec = (replay_ms % 1000) * 1000000;
    return 0;
}

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- harness ---------------------------------------------------------
 * Deliberately not bare assert(): this repo has already shipped a guard that
 * silently no-ops when NDEBUG is set. CHECK always evaluates, always reports,
 * and the process exits non-zero if any check failed.
 */
static int g_checks;
static int g_failures;

#define CHECK(cond, msg)                                                     \
    do {                                                                     \
        g_checks++;                                                          \
        if (!(cond)) {                                                       \
            g_failures++;                                                    \
            fprintf(stderr, "  FAIL: %s   [%s:%d]\n", (msg), __FILE__,       \
                    __LINE__);                                               \
        }                                                                    \
    } while (0)

#define CHECK_EQ(actual, expected, msg)                                      \
    do {                                                                     \
        long long _a = (long long)(actual);                                  \
        long long _e = (long long)(expected);                                \
        g_checks++;                                                          \
        if (_a != _e) {                                                      \
            g_failures++;                                                    \
            fprintf(stderr, "  FAIL: %s -- expected %lld, got %lld"          \
                            "   [%s:%d]\n", (msg), _e, _a, __FILE__,         \
                    __LINE__);                                               \
        }                                                                    \
    } while (0)

/* ---- GP result codes used by the gate -------------------------------- */
#define GP_OK                0
#define GP_ERR_NOT_SUPPORTED (-6)
#define GP_ERR_IO            (-7)
#define GP_ERR_TIMEOUT       (-10)
#define GP_ERR_NO_SPACE      (-115)
#define GP_ERR_CAMERA_BUSY   (-110)
#define GP_ERR_CANCEL        (-112)
#define GP_ERR_UNKNOWN_CLASS (-99)   /* not a real code: stands for "unclassified" */

/* ---- fakes ----------------------------------------------------------- */
static int  fake_preview_calls;      /* how much PTP traffic actually happened */
static int  fake_preview_result;     /* what the camera returns next call */
static char fake_model[128];         /* abilities.model the gate sees */

static int fake_get_abilities(void *camera, void *abilities)
{
    (void)camera;
    memset(abilities, 0, 4096);
    strncpy((char *)abilities, fake_model, 127);
    return GP_OK;
}

static int fake_capture_preview(void *camera, void *file, void *context)
{
    (void)camera; (void)file; (void)context;
    fake_preview_calls++;
    if (replay_ms) replay_ms += fetch_cost_ms;
    return fake_preview_result;
}

/* init-path fakes: the generation-reset test drives the real init shim. */
static int fake_init_calls;
static int fake_get_single_config(void *camera, const char *name,
                                  void **widget_out, void *context)
{
    (void)camera; (void)context;
    if (strcmp(name, "pentaxpclvmode") == 0 || strcmp(name, "pentaxpclvkeep") == 0) {
        *widget_out = (void *)0x1;
        return GP_OK;
    }
    *widget_out = NULL;
    return -1;
}
static int fake_set_single_config(void *camera, const char *name,
                                  void *widget, void *context)
{
    (void)camera; (void)name; (void)widget; (void)context;
    return GP_OK;
}
static int fake_widget_set_value_int(void *widget, const void *value)
{
    (void)widget; (void)value;
    return GP_OK;
}

/* A successful init is what #127 treats as the session-generation boundary. */
static int fake_gp_camera_init(void *camera, void *context)
{
    (void)camera; (void)context;
    fake_init_calls++;
    return GP_OK;
}

/* ---- fixture --------------------------------------------------------- */
#define MODEL_K1II  "Pentax K-1 Mark II (PTP mode)"
#define MODEL_K3III "Pentax K-3 Mark III (MTP mode)"

static void reset_fixture(const char *model)
{
    g_real_gp_camera_capture_preview = fake_capture_preview;
    g_real_gp_camera_get_abilities   = fake_get_abilities;
    g_real_gp_camera_init            = NULL;   /* init shim guards on this */
    g_real_gp_camera_get_single_config = fake_get_single_config;
    g_real_gp_camera_set_single_config = fake_set_single_config;
    g_real_gp_widget_set_value_int   = fake_widget_set_value_int;
    g_real_gp_widget_get_value       = NULL;   /* skip the d035 probe entirely */
    g_stage2_core                    = RTLD_DEFAULT;

    strncpy(fake_model, model, 127);
    fake_model[127] = '\0';
    fake_preview_calls = 0;
    fake_preview_result = GP_OK;
    fake_init_calls = 0;

    /* Every piece of process-global preview state the gate reads. If a future
     * change adds a new global, this list is where it must be added -- that
     * requirement is itself the point of #147. */
    g_pentax_preview_disabled           = 0;
    g_pentax_preview_timeouts           = 0;
    g_pentax_preview_backoff_until      = 0;
    g_pentax_preview_session_unhealthy  = 0;
    g_pentax_preview_last_terminal      = 0;
    g_pentax_preview_last_fetch         = 0;
    g_k1ii_preview_prompt               = 0;
    preview_reset_rate();
    atomic_store(&preview_pressure, 0);
    g_pentax_session_was_open           = 0;
    g_pentax_preview_settle_until       = 0;
    g_pentax_preview_cooldown_logged_until = 0;
    g_pentax_preview_cooldown_suppressed   = 0;

    /* Deterministic policy: never inherit the ambient environment. */
    setenv("STAGE2_PENTAX_PREVIEW_BACKOFF", "1", 1);
    setenv("STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS", "0", 1);  /* gate off by default */
    setenv("STAGE2_PENTAX_PREVIEW_BACKOFF_MAX", "3", 1);
    setenv("STAGE2_PENTAX_PREVIEW_BACKOFF_SECS", "30", 1);
}

static int grab(void)
{
    int camera = 0, file = 0;
    return stage2_shim_gp_camera_capture_preview(&camera, &file, NULL);
}

/* ---- tests ----------------------------------------------------------- */

/* A permanent NOT_SUPPORTED must disable live view for the session and stop
 * generating PTP traffic. Polling it further must not reach the camera again. */
static void test_permanent_error_disables_and_stops_traffic(void)
{
    reset_fixture(MODEL_K3III);
    fake_preview_result = GP_ERR_NOT_SUPPORTED;

    CHECK_EQ(grab(), GP_ERR_NOT_SUPPORTED, "NOT_SUPPORTED surfaced verbatim");
    CHECK_EQ(fake_preview_calls, 1, "one real attempt");
    CHECK_EQ(g_pentax_preview_disabled, 1, "capability disabled for session");
    /* The invariant #147 calls out: a permanent error is not treated as
     * transient forever. */
    CHECK_EQ(g_pentax_preview_backoff_until, 0, "no cooldown armed for permanent error");

    int i;
    for (i = 0; i < 50; i++)
        CHECK_EQ(grab(), GP_ERR_NOT_SUPPORTED, "still NOT_SUPPORTED on every poll");
    CHECK_EQ(fake_preview_calls, 1, "no tight loop: zero further PTP traffic after disable");
}

/* An I/O / no-device failure is a transport failure, not "camera busy". It must
 * keep surfacing the original terminal class and must NOT arm the transient
 * cooldown, which would mask it and delay lifecycle rebind. */
static void test_io_error_is_terminal_not_busy(void)
{
    int terminal_codes[] = { GP_ERR_IO, -25, -31 };   /* IO + IO_USB/IO_PORT range */
    size_t k;
    for (k = 0; k < sizeof(terminal_codes) / sizeof(terminal_codes[0]); k++) {
        reset_fixture(MODEL_K3III);
        int code = terminal_codes[k];
        fake_preview_result = code;

        CHECK_EQ(grab(), code, "I/O class surfaced verbatim");
        CHECK_EQ(g_pentax_preview_session_unhealthy, 1, "session marked unhealthy");
        CHECK_EQ(g_pentax_preview_last_terminal, code, "terminal class remembered");
        CHECK_EQ(g_pentax_preview_backoff_until, 0, "transient backoff NOT armed");

        int i;
        for (i = 0; i < 10; i++)
            CHECK_EQ(grab(), code, "unhealthy session keeps surfacing terminal class, never BUSY");
        CHECK_EQ(fake_preview_calls, 1, "no PTP traffic against a dead port");
    }
}

/* Only genuinely transient results belong in the bounded backoff, and the
 * budget must actually bound it. */
static void test_transient_backoff_is_bounded(void)
{
    reset_fixture(MODEL_K3III);
    fake_preview_result = GP_ERR_TIMEOUT;

    /* BACKOFF_MAX=3: first three attempts reach the camera, the cooldown arms
     * on the third. */
    CHECK_EQ(grab(), GP_ERR_TIMEOUT, "transient 1 surfaced");
    CHECK_EQ(grab(), GP_ERR_TIMEOUT, "transient 2 surfaced");
    CHECK_EQ(g_pentax_preview_backoff_until, 0, "cooldown not armed before budget met");
    CHECK_EQ(grab(), GP_ERR_TIMEOUT, "transient 3 surfaced");
    CHECK_EQ(fake_preview_calls, 3, "exactly one camera call per counted failure");
    CHECK(g_pentax_preview_backoff_until > stage2_monotonic_secs(),
          "cooldown armed once budget exhausted");

    /* Inside the window: BUSY, non-blocking, and no PTP traffic at all. */
    int i;
    for (i = 0; i < 100; i++)
        CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "in cooldown -> BUSY without blocking");
    CHECK_EQ(fake_preview_calls, 3, "cooldown suppresses all PTP traffic");
}

/* An unclassified result must be surfaced as-is. Relabelling it CAMERA_BUSY
 * hides a possibly terminal failure behind an endless retry. */
static void test_unknown_class_is_surfaced_not_relabelled(void)
{
    reset_fixture(MODEL_K3III);
    fake_preview_result = GP_ERR_UNKNOWN_CLASS;

    CHECK_EQ(grab(), GP_ERR_UNKNOWN_CLASS, "unknown class surfaced verbatim");
    CHECK_EQ(g_pentax_preview_backoff_until, 0, "unknown class arms no cooldown");
    CHECK_EQ(g_pentax_preview_session_unhealthy, 0, "unknown class is not a transport failure");
}

/* Cancellation means "no frame this time", not a dead session. */
static void test_cancellation_is_transient_busy(void)
{
    reset_fixture(MODEL_K3III);
    fake_preview_result = GP_ERR_CANCEL;

    CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "cancel translated to BUSY so the pane polls again");
    CHECK_EQ(g_pentax_preview_session_unhealthy, 0, "cancel is not terminal");
    CHECK_EQ(g_pentax_preview_timeouts, 1, "cancel counts toward the transient budget");
}

/* A fresh session generation must clear every sticky flag, otherwise a single
 * permanent failure poisons the process for its whole lifetime. */
static void test_generation_reset_clears_sticky_state(void)
{
    int camera = 0, file = 0;

    /* Poison the process with both sticky states. */
    reset_fixture(MODEL_K3III);
    fake_preview_result = GP_ERR_NOT_SUPPORTED;
    grab();
    CHECK_EQ(g_pentax_preview_disabled, 1, "disabled armed");
    g_pentax_preview_session_unhealthy = 1;
    g_pentax_preview_last_terminal = GP_ERR_IO;
    g_pentax_preview_backoff_until = stage2_monotonic_secs() + 999;

    preview_level = 3;
    preview_quick = 1;
    g_k1ii_preview_prompt = 1;
    atomic_store(&preview_pressure, 1);
    /* A successful init is the generation boundary. */
    g_real_gp_camera_init = fake_gp_camera_init;
    CHECK_EQ(stage2_shim_gp_camera_init(&camera, NULL), GP_OK, "init succeeds");
    CHECK_EQ(fake_init_calls, 1, "real init was reached");
    CHECK_EQ(preview_level, 0, "no inherited rate");
    CHECK_EQ(preview_quick, 0, "no inherited startup credit");
    CHECK_EQ(g_k1ii_preview_prompt, 0, "no inherited model credit");
    CHECK_EQ(atomic_load(&preview_pressure), 0, "no inherited pressure");
    CHECK_EQ(g_pentax_preview_last_fetch, 0, "new generation has no last fetch");
    CHECK_EQ(g_pentax_preview_disabled, 0, "generation reset re-arms capability");
    CHECK_EQ(g_pentax_preview_session_unhealthy, 0, "generation reset clears unhealthy");
    CHECK_EQ(g_pentax_preview_last_terminal, 0, "generation reset clears terminal memory");
    CHECK_EQ(g_pentax_preview_backoff_until, 0, "generation reset clears stale cooldown");

    /* And real traffic resumes. */
    fake_preview_result = GP_OK;
    CHECK_EQ(grab(), GP_OK, "preview works again after generation reset");
}

/* Success must clear the failure budget and any armed cooldown: no stale
 * cooldown may outlive the recovery it was guarding. */
static void test_success_clears_stale_cooldown(void)
{
    reset_fixture(MODEL_K3III);
    fake_preview_result = GP_ERR_TIMEOUT;
    grab(); grab();
    CHECK_EQ(g_pentax_preview_timeouts, 2, "two failures counted");

    g_pentax_preview_backoff_until = stage2_monotonic_secs() + 999;
    CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "cooldown honoured while armed");

    /* Expire the window the way time would, then succeed. */
    g_pentax_preview_backoff_until = 0;
    fake_preview_result = GP_OK;
    CHECK_EQ(grab(), GP_OK, "recovered");
    CHECK_EQ(g_pentax_preview_timeouts, 0, "budget cleared on success");
    CHECK_EQ(g_pentax_preview_backoff_until, 0, "no cooldown left behind");
}

/* The settle window must expire on monotonic time without the caller sleeping,
 * and must clear its own state once spent. */
static void test_settle_window_expires_without_sleeping(void)
{
    reset_fixture(MODEL_K3III);

    g_pentax_session_was_open = 1;
    g_pentax_preview_settle_until = stage2_monotonic_secs() + 5;
    CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "inside settle window -> BUSY, no PTP");
    CHECK_EQ(fake_preview_calls, 0, "settle window generates no camera traffic");

    /* Advance past the deadline rather than sleeping on it. */
    g_pentax_preview_settle_until = stage2_monotonic_secs() - 1;
    fake_preview_result = GP_OK;
    CHECK_EQ(grab(), GP_OK, "after expiry the first real frame proceeds");
    CHECK_EQ(g_pentax_session_was_open, 0, "settle state self-clears");
    CHECK_EQ(g_pentax_preview_settle_until, 0, "deadline cleared once spent");

    /* And it must not re-arm itself. */
    CHECK_EQ(grab(), GP_OK, "settle does not re-arm");
}

/* Backpressure: the min-interval gate must collapse a burst of consumer polls
 * into one frame fetch. This is the mechanism that keeps preview from starving
 * capture/config and the radio (#55). */
static void test_min_interval_gate_suppresses_burst(void)
{
    reset_fixture(MODEL_K3III);
    setenv("STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS", "60", 1);
    fake_preview_result = GP_OK;

    CHECK_EQ(grab(), GP_OK, "first poll fetches a frame");
    CHECK_EQ(fake_preview_calls, 1, "one frame fetched");

    int i;
    for (i = 0; i < 200; i++)
        CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "burst inside window -> BUSY, no PTP");
    CHECK_EQ(fake_preview_calls, 1, "200 polls produced exactly one frame");

    /* Backdating the last fetch is how the window elapses in practice. */
    g_pentax_preview_last_fetch = stage2_monotonic_ms() - 120000LL;
    CHECK_EQ(grab(), GP_OK, "after the window a new frame is fetched");
    CHECK_EQ(fake_preview_calls, 2, "second frame after window elapsed");
}

/* The gate must be bypassable without changing semantics for bodies that have
 * no keep-live-view widget at all. */
static void test_non_pentax_and_disabled_gate_pass_through(void)
{
    reset_fixture("Canon EOS R5");
    fake_preview_result = GP_OK;
    CHECK_EQ(grab(), GP_OK, "non-Pentax passes through");
    CHECK_EQ(fake_preview_calls, 1, "non-Pentax reaches the camera once");

    /* A Pentax body with the whole gate disabled must also pass through, and a
     * failure must not arm any state. */
    reset_fixture(MODEL_K3III);
    setenv("STAGE2_PENTAX_PREVIEW_BACKOFF", "0", 1);
    fake_preview_result = GP_ERR_TIMEOUT;
    int i;
    for (i = 0; i < 5; i++)
        CHECK_EQ(grab(), GP_ERR_TIMEOUT, "gate disabled -> raw result every time");
    CHECK_EQ(fake_preview_calls, 5, "gate disabled -> no suppression");
    CHECK_EQ(g_pentax_preview_timeouts, 0, "gate disabled -> no state accumulated");
}

/* The K-1 II is the body #147 is about. Its cadence must be selected by the
 * measured duration of the real call, and a slow/failed call must restore the
 * conservative interval rather than latching the fast one. */
static void test_k1ii_cadence_follows_measured_call(void)
{
    reset_fixture(MODEL_K1II);
    unsetenv("STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS");   /* exercise auto cadence */
    fake_preview_result = GP_OK;

    CHECK_EQ(grab(), GP_OK, "K-1 II first frame");
    CHECK_EQ(g_k1ii_preview_prompt, 1, "prompt success earns the short interval");

    /* A failure must drop back to the conservative interval. */
    g_pentax_preview_last_fetch = stage2_monotonic_ms() - 120000LL;
    fake_preview_result = GP_ERR_TIMEOUT;
    CHECK_EQ(grab(), GP_ERR_TIMEOUT, "K-1 II transient surfaced");
    CHECK_EQ(g_k1ii_preview_prompt, 0, "failure restores conservative cadence");

    /* And the conservative interval really is longer: an immediate retry is
     * suppressed at 8s but would have been allowed at 2s. */
    CHECK(g_pentax_preview_last_fetch > 0, "last fetch timestamped");
    CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "conservative interval suppresses immediate retry");
}

static void test_early_sequence(void)
{
    static const int gaps[] = {2000, 1000, 1000, 500, 500};
    reset_fixture(MODEL_K1II);
    unsetenv("STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS");
    replay_ms = 20000;
    for (int i = 0; i < 30; i++) {
        long long start = replay_ms;
        fetch_cost_ms = i ? 3 : 1632;
        CHECK_EQ(grab(), GP_OK, "early sequence admission");
        CHECK_EQ(preview_level, i < 6 ? (i + 1) / 2 : 3, "bounded level");
        replay_ms = start + (i < 5 ? gaps[i] : 250) - 1;
        CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "no early fetch");
        replay_ms++;
    }
    CHECK_EQ(fake_preview_calls, 30, "suppressed polls never reach PTP");
    fake_preview_result = GP_ERR_CANCEL;
    CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "cancel at peak");
    CHECK_EQ(preview_level, 0, "cancel clears acceleration");
    CHECK_EQ(preview_quick, 0, "cancel clears credit");
    fake_preview_result = GP_OK;
    replay_ms += 11000;
    CHECK_EQ(grab(), GP_OK, "resume after idle");
    CHECK_EQ(preview_level, 0, "no acceleration on resume");
    replay_ms = fetch_cost_ms = 0;
}

static void test_adaptive_preview(void)
{
    /* v141 K-1 II: first call included PC-LV startup. Frame two came
     * promptly, but frame three stalled for 2012 ms. */
    for (int pressure = 0; pressure <= 1; ++pressure) {
        reset_fixture(MODEL_K1II);
        unsetenv("STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS");
        replay_ms = 20000;
        fetch_cost_ms = 1632;
        CHECK_EQ(grab(), GP_OK, "first frame");
        CHECK_EQ(preview_level, 0, "startup alone cannot raise rate");
        replay_ms = 22010;
        atomic_store(&preview_pressure, pressure);
        fetch_cost_ms = 3;
        CHECK_EQ(grab(), GP_OK, "second frame");
        replay_ms = 23009;
        CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "protect first second");
        ++replay_ms;
        CHECK_EQ(grab(), pressure ? GP_ERR_CAMERA_BUSY : GP_OK,
                 "quick second frame permits third at one second unless pressured");
        replay_ms = 25010;
        fetch_cost_ms = 1632;
        CHECK_EQ(grab(), GP_OK, "steady slow frame");
        CHECK_EQ(preview_level, 0, "slow resets ramp");
        CHECK_EQ(preview_quick, 0, "no repeated startup credit");
        replay_ms = fetch_cost_ms = 0;
    }

    const char *models[] = {MODEL_K1II, MODEL_K3III};
    for (int m = 0; m < 2; m++) {
        reset_fixture(models[m]);
        unsetenv("STAGE2_PENTAX_PREVIEW_MIN_INTERVAL_SECS");
        for (int i = 1; i <= 8; ++i) {
            g_pentax_preview_last_fetch = stage2_monotonic_ms() - 3000;
            if (i == 1) g_pentax_preview_last_fetch = 0;
            CHECK_EQ(grab(), GP_OK, "fast preview succeeds");
            CHECK_EQ(preview_level, i < 6 ? i / 2 : 3, "bounded ramp");
        }
        CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "250 ms minimum");
        g_pentax_preview_last_fetch = stage2_monotonic_ms() - 300;
        CHECK_EQ(grab(), GP_OK, "fastest interval admitted");
        atomic_store(&preview_pressure, 1);
        g_pentax_preview_last_fetch = stage2_monotonic_ms() - 300;
        CHECK_EQ(grab(), GP_ERR_CAMERA_BUSY, "pressure restores 2 s gate");
        CHECK_EQ(preview_level, 0, "no fast resume after pressure");
        preview_sample(0, 124);
        preview_sample(0, 124);
        CHECK_EQ(preview_level, 1, "two prompt calls");
        preview_sample(0, 125);
        CHECK_EQ(preview_level, 0, "slow fetch resets ramp");
        preview_sample(0, 1);
        preview_sample(-110, 1);
        CHECK_EQ(preview_quick, 0, "failed fetch breaks streak");
    }
}

int main(void)
{
    printf("[test_stage2_preview_gate] Issue #147 preview gate determinism\n");
    test_permanent_error_disables_and_stops_traffic();
    test_io_error_is_terminal_not_busy();
    test_transient_backoff_is_bounded();
    test_unknown_class_is_surfaced_not_relabelled();
    test_cancellation_is_transient_busy();
    test_generation_reset_clears_sticky_state();
    test_success_clears_stale_cooldown();
    test_settle_window_expires_without_sleeping();
    test_min_interval_gate_suppresses_burst();
    test_non_pentax_and_disabled_gate_pass_through();
    test_k1ii_cadence_follows_measured_call();
    test_adaptive_preview();
    test_early_sequence();

    if (g_failures) {
        fprintf(stderr, "[test_stage2_preview_gate] %d/%d CHECKS FAILED\n",
                g_failures, g_checks);
        return 1;
    }
    printf("[test_stage2_preview_gate] ALL PASS (%d checks)\n", g_checks);
    return 0;
}
