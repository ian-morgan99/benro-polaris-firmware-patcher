/* Exercise the production adapters with the native camera and status words
 * backed by the fixture. Linux supplies real distinct thread IDs. */
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
static uintptr_t camera_word = 1;
static unsigned busy_word;
static int fake_config(int, char *, int);
#define STAGE2_NATIVE_CAMERA_WORD ((uintptr_t)&camera_word)
#define STAGE2_NATIVE_BUSY_WORD ((uintptr_t)&busy_word)
#define STAGE2_CONFIG_COMMAND ((uintptr_t)fake_config)
#define STAGE2_CONFIG_WAIT_RETURN 0x100540u
#define STAGE2_PREVIEW_WAIT_RETURN 0x102ba0u
#define STAGE2_VIEWFINDER_WAIT_RETURN 0x102cd4u
#define STAGE2_PREVIEW_REFRESH_RETURN 0x1d490u
#define STAGE2_CONFIG_READ_RETURN 0x1e3f8u
#define STAGE2_STREAM_CHECK_RETURN 0x1076d0u
#define STAGE2_CONFIG_BYTES 2260u
#define STAGE2_NO_CONSTRUCTOR 1
#include "stage2_loader.c"

static int dispatches;
static const char *model;
static int init_result;

static int fake_abilities(void *camera, void *out)
{
    (void)camera;
    if (!model)
        return -1;
    strcpy(out, model);
    return 0;
}

static int fake_init(void *camera, void *context)
{
    (void)camera;
    (void)context;
    return init_result;
}

static void test_viewfinder(void)
{
    g_real_gp_camera_get_abilities = fake_abilities;
    g_real_gp_camera_init = fake_init;
    setenv("STAGE2_PENTAX_KEEP_LV", "0", 1);
    model = "Pentax K-1 Mark II (PTP mode)";
    assert(stage2_shim_gp_camera_init((void *)camera_word, NULL) == 0);
    /* Session 67: the failed legacy widget scan held the gate for seconds.
     * Decline only that request, never fake a successful camera operation. */
    assert(native_claim_from(STAGE2_VIEWFINDER_WAIT_RETURN, 500) == -1);
    assert(!busy_word && !atomic_load(&native_gate.owner_tid));
    assert(native_claim_from(STAGE2_PREVIEW_WAIT_RETURN, 500) == 0);
    assert(atomic_load(&native_gate.owner_kind) == STAGE2_CAMERA_PREVIEW);
    native_set_camera_status(0);
    assert(native_claim_from(STAGE2_CONFIG_WAIT_RETURN, 500) == 0);
    assert(native_claim_from(STAGE2_VIEWFINDER_WAIT_RETURN, 500) == -1);
    assert(atomic_load(&native_gate.owner_depth) == 1 && busy_word);
    native_set_camera_status(0);
    assert(native_claim_from(0x102ff0, 500) == 0); /* autofocus */
    native_set_camera_status(0);
    camera_word++;
    assert(native_claim_from(STAGE2_VIEWFINDER_WAIT_RETURN, 500) == 0);
    native_set_camera_status(0);
    camera_word--;
    init_result = -7;
    assert(stage2_shim_gp_camera_init((void *)camera_word, NULL) == -7);
    assert(native_claim_from(STAGE2_VIEWFINDER_WAIT_RETURN, 500) == 0);
    native_set_camera_status(0);
    init_result = 0;
    const char *others[] = {"Pentax K-1 (PTP mode)", "Pentax K-3 Mark III (MTP mode)",
                            "Canon EOS R5 Mark II", NULL};
    for (unsigned i = 0; i < sizeof(others) / sizeof(*others); ++i) {
        model = others[i];
        assert(stage2_shim_gp_camera_init((void *)camera_word, NULL) == 0);
        assert(native_claim_from(STAGE2_VIEWFINDER_WAIT_RETURN, 500) == 0);
        native_set_camera_status(0);
    }
    unsetenv("STAGE2_PENTAX_KEEP_LV");
    puts("PASS: K-1 II legacy viewfinder lookup isolated from real preview and controls");
}

static void *competing_preview(void *unused)
{
    (void)unused;
    assert(native_claim_from(STAGE2_PREVIEW_WAIT_RETURN, 500) == -1);
    native_set_camera_status(0);
    assert(busy_word == 1);
    return NULL;
}

static int fake_config(int key, char *value, int command)
{
    assert(key == 3 && !strcmp(value, "3") && command == 31);
    if (native_claim_from(STAGE2_CONFIG_WAIT_RETURN, 1) < 0)
        return -2110;
    assert(atomic_load(&native_gate.owner_kind) == STAGE2_CAMERA_SET);
    native_set_camera_status(1);
    dispatches++;
    pthread_t thread;
    assert(!pthread_create(&thread, NULL, competing_preview, NULL));
    assert(!pthread_join(thread, NULL));
    native_set_camera_status(0);
    return -7;
}

static unsigned now_ms = 10000;
static unsigned test_clock(void) { return now_ms; }
static int calls, refusals, window_waits, reset_in_wait, read_error;
static unsigned char shared[STAGE2_CONFIG_BYTES];
static int expected_depth;

int stock_deal_camera_control_handler(int command, char *name, void **out)
{
    assert(command == 29 || command == 31);
    (void)name;
    ++calls;
    /* Reproduce the stock ordering, including both hazards. */
    assert((int)atomic_load(&native_gate.owner_depth) == expected_depth);
    memset(shared, 0, sizeof(shared));
    assert(native_claim_from(STAGE2_CONFIG_WAIT_RETURN, 1) == 0);
    shared[132] = 42;
    shared[sizeof(shared) - 1] = 99;
    native_set_camera_status(0);
    assert((int)atomic_load(&native_gate.owner_depth) == expected_depth);
    if (out)
        *out = shared;
    return read_error;
}

int stock_getCameraConfigInfoAndUpdate(int key, void **out, int update)
{
    (void)out;
    (void)update;
    calls++;
    return key;
}

int stock_check_client_status(void *client)
{
    assert(client == shared);
    ++calls;
    return calls <= refusals;
}

static void age_window(void)
{
    ++window_waits;
    assert(!busy_word);
    if (reset_in_wait)
        stage2_camera_gate_reset(&native_gate, &busy_word);
}

static int reopen(int first_refusals, unsigned site)
{
    calls = window_waits = 0;
    refusals = first_refusals;
    return stream_status(site, shared, age_window);
}

static void test_preview_controls(const char *body, int targeted)
{
    void *reply = NULL;
    model = body;
    init_result = 0;
    setenv("STAGE2_PENTAX_KEEP_LV", "0", 1);
    assert(stage2_shim_gp_camera_init((void *)camera_word, NULL) == 0);
    assert(paced_session() == targeted);
    /* The K-1 II exposes aperture, while the stock periodic table uses
     * key 8 (f-number). Only its background, read-only lookup may change. */
    int aperture_key = strstr(body, "K-1 Mark II") ? 7 : 8;
    assert(config_wait_polls(1, "shutterspeed") == 500);
    atomic_store(&native_gate.owner_site, STAGE2_PREVIEW_WAIT_RETURN);
    assert(config_wait_polls(1, "shutterspeed") == (aperture_key == 7 ? 1000 : 500));
    assert(config_wait_polls(0, "shutterspeed") == 500);
    assert(config_wait_polls(1, "iso") == 500);
    assert(config_wait_polls(1, NULL) == 500);
    assert(config_wait_polls(1, "imageformat") == 2500);
    uintptr_t saved = atomic_exchange(&k1ii_preview_camera, camera_word + 1);
    assert(config_wait_polls(1, "shutterspeed") == 500);
    atomic_store(&k1ii_preview_camera, saved);
    atomic_store(&native_gate.owner_site, 0);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 8, NULL, 0) == aperture_key);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 7, NULL, 0) == 7);
    assert(read_camera_info(0x1e460, 8, NULL, 0) == 8);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 8, NULL, 1) == 8);
    expected_depth = targeted;
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN, 29, "imageformat", &reply));
    assert(!busy_word && !atomic_load(&native_gate.owner_tid));
    memset(shared, 0, sizeof(shared));
    if (!targeted) {
        assert(reply == shared);
        assert(reopen(1, STAGE2_STREAM_CHECK_RETURN) == 1 && calls == 1 && !window_waits);
        atomic_store(&last_preview_poll, now_ms);
        assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 3, NULL, 0) == 3);
        return;
    }
    assert(reply != shared && ((unsigned char *)reply)[132] == 42 &&
           ((unsigned char *)reply)[sizeof(shared)-1] == 99);
    read_error = -7;
    assert(handle_camera_command(STAGE2_CONFIG_READ_RETURN, 29, "imageformat", &reply) == -7);
    assert(!busy_word);
    read_error = 0;
    native_setting++;
    assert(!handle_camera_command(0x100738, 31, "shutterspeed", NULL));
    native_setting--;
    assert(!busy_word);

    stage2_camera_set_clock(test_clock);
    /* First pass yields to live view, then just one field at a time. */
    int keys[] = {0, 1, 3, 2, 8};
    for (int pass = 0; pass < 12; ++pass) {
        /* Exercise both the default table and the vendor override. */
        if (pass == 6)
            keys[4] = 7;
        atomic_store(&last_preview_poll, now_ms);
        calls = 0;
        for (int i = 0; i < 5; ++i) {
            int ret = read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, keys[i], NULL, 0);
            int expected = keys[i] == 8 ? aperture_key : keys[i];
            assert(ret == (pass && i == (pass-1)%5 ? expected : -2110));
        }
        assert(calls == (pass != 0));
        /* Explicit reads and format probes still reach the original handler. */
        assert(read_camera_info(0x1e460, 3, NULL, 1) == 3);
        assert(read_camera_info(0x2169c, 9, NULL, 0) == 9);
        assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 8, NULL, 0) == -2110);
        now_ms += 2000;
    }
    now_ms += 4000;
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 3, NULL, 0) == -2110);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 0, NULL, 0) == 0);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 3, NULL, 0) == 3);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 8, NULL, 0) == aperture_key);
    stage2_camera_set_clock(NULL);

    assert(!reopen(0, STAGE2_STREAM_CHECK_RETURN) && !window_waits && calls == 1);
    assert(!reopen(1, STAGE2_STREAM_CHECK_RETURN) && window_waits == 1 && calls == 2);
    assert(reopen(2, STAGE2_STREAM_CHECK_RETURN) == 1 && window_waits == 1 && calls == 2);
    assert(reopen(1, 0x107220) == 1 && !window_waits && calls == 1);
    reset_in_wait = 1;
    assert(reopen(1, STAGE2_STREAM_CHECK_RETURN) == 1 && window_waits == 1 && calls == 1);
    reset_in_wait = 0;
    clear_usb_binding();
    assert(!paced_session());
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 8, NULL, 0) == 8);
    assert(reopen(1, STAGE2_STREAM_CHECK_RETURN) == 1 && !window_waits);
    printf("PASS: %s read isolation, refresh rotation and stream recheck\n", body);
}

int main(void)
{
    assert(native_set_camera_config(3, "3") == -7);
    assert(!busy_word && !native_setting && dispatches == 1);
    camera_word = 0;
    assert(native_set_camera_config(3, "3") == -2110);
    assert(!busy_word && !native_setting && dispatches == 1);
    camera_word = 1;
    assert(native_claim_from(STAGE2_CONFIG_WAIT_RETURN, 1) == 0);
    assert(atomic_load(&native_gate.owner_kind) == STAGE2_CAMERA_CONFIG);
    native_set_camera_status(0);

    /* STAGE2_NATIVE_GATE=0 is an ATTRIBUTION DIAGNOSTIC, not a fix.  It must be
     * default-on (a release build never changes gate behaviour), and when
     * disabled it must skip the claim without corrupting gate state -- otherwise
     * toggling it on a live head could leave a phantom lease behind. */
    assert(native_gate_enabled() == 1);
    setenv("STAGE2_NATIVE_GATE", "0", 1);
    assert(native_gate_enabled() == 0);
    /* With the gate disabled, wait-camera-idle admits unconditionally... */
    assert(native_wait_camera_idle(1) == 0);
    /* ...and claims nothing: no owner is recorded. */
    assert(atomic_load(&native_gate.owner_tid) == 0);
    /* Releasing with nothing claimed is a no-op, not corruption. */
    native_set_camera_status(0);
    assert(atomic_load(&native_gate.owner_tid) == 0);
    unsetenv("STAGE2_NATIVE_GATE");
    assert(native_gate_enabled() == 1);
    /* Any other value keeps the gate on -- only the literal "0" disables it. */
    setenv("STAGE2_NATIVE_GATE", "off", 1);
    assert(native_gate_enabled() == 1);
    unsetenv("STAGE2_NATIVE_GATE");
    puts("PASS: native gate kill-switch is default-on and state-safe when disabled");
    test_viewfinder();
    test_preview_controls("Pentax K-1 Mark II (PTP mode)", 1);
    test_preview_controls("Pentax K-3 Mark III (MTP mode)", 1);
    test_preview_controls("Pentax K-1 (PTP mode)", 0);
    test_preview_controls("Canon EOS R5 Mark II", 0);
    test_preview_controls("Pentax K-3 Mark II", 0);
    return 0;
}
