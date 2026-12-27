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
static float sentinel_duration(const char *text) { (void)text; return -99.0f; }
#define STAGE2_STOCK_SHUTTER_SECONDS sentinel_duration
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

/* Actual GP symbols resolved by the loader through the test executable. */
static const char *conditions;
static int released, writes;
static struct shutter_reply source;
int gp_camera_get_single_config(void *camera, const char *key, void **widget, void *context)
{
    assert((uintptr_t)camera == camera_word && !context && busy_word);
    assert(!strcmp(key, "pentaxconditions"));
    *widget = &conditions;
    return 0;
}
int gp_widget_get_value(void *widget, void *value)
{
    assert(widget == &conditions);
    *(const char **)value = conditions;
    return 0;
}
int gp_widget_free(void *widget)
{
    assert(widget == &conditions);
    released++;
    return 0;
}

static void test_shutter(void)
{
    void *out = NULL;
    const char *manual = "state=3; exposure-mode-raw=8; exposure-step=1; task-changing=no; "
        "Tv-changeable=yes; bulb-timer=no; bulb-seconds=1/3200;";
    const char *bulb = "state=3; exposure-mode-raw=9; exposure-step=1; task-changing=no; "
        "Tv-changeable=no; bulb-timer=yes; bulb-seconds=20/1;";
    source = (struct shutter_reply){0,"shutterspeed","2","1/3200","00-20,1/4,1/3200,00-00,",5,{0}};
    expected_depth = 1;
    g_stage2_core = dlopen(NULL, RTLD_LAZY);
    assert(g_stage2_core);
    writes = 0;
    conditions = manual;
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out));
    struct shutter_reply *r = out;
    assert(!r->readonly && !strcmp(r->choices,"20,1/4,1/3200,") && !strcmp(r->index,"2"));
    assert(compare_shutter(r->value, r->value));
    assert(!compare_shutter(r->value, r->value));
    assert(!handle_camera_command(0x100738,31,"shutterspeed=2",NULL));
    assert(handle_camera_command(0x100738,31,"shutterspeed=3",NULL) == -6);
    strcpy(source.choices, "00-20,1/4,1/3200,1/8000,");
    assert(handle_camera_command(0x100738,31,"shutterspeed=2",NULL) == -6);
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out));
    assert(compare_shutter(r->value, r->value)); /* same label, changed descriptor */
    conditions = bulb;
    assert(handle_camera_command(0x100738,31,"shutterspeed=1",NULL) == -6);
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out));
    assert(r->readonly && !strcmp(r->choices,"20,") && !strcmp(r->index,"0"));
    assert(!strcmp(r->value, "20") && compare_shutter(r->value, "20"));
    assert(handle_camera_command(0x100738,31,"shutterspeed=0",NULL) == -6);
    assert(writes == 1 && released >= 8);
    conditions = "state=3; exposure-mode-raw=12; exposure-step=1; task-changing=no; "
        "Tv-changeable=no; bulb-timer=no; bulb-seconds=0/0;";
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out));
    assert(r->readonly && !strcmp(r->choices,"Bulb,"));
    conditions = "state=3; exposure-mode-raw=9; exposure-step=1; task-changing=no; "
        "Tv-changeable=yes; bulb-timer=yes; bulb-seconds=600/1;";
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out));
    assert(r->readonly && !strcmp(r->choices,"600,"));
    strcpy(source.choices, "00-20,05-00,10-00,");
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out));
    assert(!r->readonly && !strcmp(r->index,"2") && !strcmp(r->choices,"20,300,600,"));
    assert(!handle_camera_command(0x100738,31,"shutterspeed=2",NULL));
    conditions = "truncated";
    assert(handle_camera_command(0x100738,31,"shutterspeed=1",NULL) == -110);
    assert(handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out) == -110);
    assert(writes == 2 && !busy_word);
    conditions = "state=3; exposure-mode-raw=9; exposure-step=1; task-changing=no; "
        "Tv-changeable=no; bulb-timer=no; bulb-seconds=0/0; software-bulb=yes;";
    source = (struct shutter_reply){0,"shutterspeed","99","02:00","00-01,02-00,10-00,",5,{0}};
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out));
    assert(!r->readonly && !strcmp(r->index,"1") && !strcmp(r->value,"120"));
    assert(!handle_camera_command(0x100738,31,"shutterspeed=2",NULL));
    assert(handle_camera_command(0x100738,31,"shutterspeed=3",NULL) == -6);
    conditions = bulb;
    assert(handle_camera_command(0x100738,31,"shutterspeed=1",NULL) == -6);
    assert(writes == 3);
    conditions = manual;
    strcpy(source.value, "1/3200");
    strcpy(source.choices, "1/800,1/3200,00-00,");
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out));
    assert(!strcmp(r->index,"1") && !strcmp(r->choices,"1/800,1/3200,"));
    strcpy(source.choices, "1/800,00-00,1/3200,");
    assert(handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out) == -110);
    strcpy(source.choices, "1/800,1/3200,1/3200,");
    assert(handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out) == -110);
    strcpy(source.choices, "1/800,1/1600,");
    assert(handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"shutterspeed",&out) == -110);
    assert(!out);
    source = (struct shutter_reply){0,"iso","6","6400","100,200,400,800,1600,3200,6400,",5,{0}};
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"iso",&out));
    assert(compare_shutter(r->value, "6400"));
    assert(!compare_shutter(r->value, "6400"));
    strcat(source.choices, "12800,25600,51200,102400,204800,");
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN,29,"iso",&out));
    assert(compare_shutter(r->value, "6400"));
    assert(!compare_shutter(r->value, "6400"));
    dlclose(g_stage2_core);
    g_stage2_core = NULL;
    conditions = NULL;
    puts("PASS: shutter mode, locked timer, sparse timer, changed list, stale writes");
}

static int sent, fault;
ssize_t send(int fd, const void *data, size_t size, int flags)
{
    assert(fd == 17 && flags == MSG_NOSIGNAL);
    assert(size == 8u - sent && !memcmp(data, "ABCDEFGH"+sent, size));
    if (sent == 3 && fault) {
        if (fault == 1)
            return 0;
        errno = fault;
        if (fault == EINTR)
            fault = 0;
        return -1;
    }
    int n = size > 3 ? 3 : (int)size;
    sent += n;
    return n;
}

static void test_stream(void)
{
    int faults[] = {0,EINTR,EAGAIN,EPIPE,1};
    for (unsigned i=0; i<sizeof(faults)/sizeof(faults[0]); i++) {
        atomic_store(&preview_pressure, 0);
        fault = faults[i];
        sent = 0;
        assert(stream_write(17,"ABCDEFGH",8) == (i < 2 ? 8 : -1));
        assert(sent == (i < 2 ? 8 : 3));
        assert(atomic_load(&preview_pressure) == (faults[i] == EAGAIN));
    }
    atomic_store(&preview_pressure, 0);
    stream_progress(0x105858, 17, 100, 1, 10, 0);
    stream_progress(0x105ae0, 17, 20, 10, 11, 0);
    stream_progress(0x105b04, 17, 8192, 11, 261, 1);
    assert(!stream.frames && stream.short_writes == 1 && stream.slow == 1);
    assert(atomic_load(&preview_pressure));
    stream_progress(0x105b6c, 17, 24, 261, 262, 0);
    assert(stream.frames == 1 && stream.last == 262);
    stream_progress(0x105858, 17, 100, 301, 310, 0);
    assert(!stream.frames && !stream.short_writes && !stream.slow);
    puts("PASS: partial MJPEG sends, interruption, zero, closed and stalled peer");
}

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
    if (conditions && command == 29)
        memcpy(shared, &source, sizeof(source));
    if (conditions && command == 31)
        writes++;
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
    char menu[] = "00-01,00-20,01-05,10-00,1/800,";
    wire_seconds(menu);
    assert(!strcmp(menu, "1,20,65,600,1/800,"));
    assert(shutter_seconds("65") == (targeted ? 65 : -99));
    assert(shutter_seconds("00:02") == (targeted ? 2 : -99));
    assert(shutter_seconds("00-20") == (targeted ? 20 : -99));
    assert(shutter_seconds("10-00") == (targeted ? 600 : -99));
    assert(shutter_seconds("01:05") == (targeted ? 65 : -99));
    const char *stock[] = {"", "00:", "00:1", "00:60", "01:02x", "Bulb", "1/3200", "25/10"};
    for (unsigned i = 0; i < sizeof(stock)/sizeof(stock[0]); ++i)
        assert(shutter_seconds(stock[i]) == -99);
    if (targeted) test_shutter();
    /* The K-1 II exposes aperture, while the stock periodic table uses
     * key 8 (f-number). Only its background, read-only lookup may change. */
    int aperture_key = strstr(body, "K-1 Mark II") ? 7 : 8;
    assert(config_wait_polls(1, "shutterspeed") == 500);
    atomic_store(&native_gate.owner_site, 0x101b0c);
    assert(keep_stock_af_wait(0x102ff0) == (aperture_key == 7));
    assert(!keep_stock_af_wait(0x101b0c));
    assert(!keep_stock_af_wait(STAGE2_CONFIG_WAIT_RETURN));
    atomic_store(&native_gate.owner_site, STAGE2_CONFIG_WAIT_RETURN);
    assert(!keep_stock_af_wait(0x102ff0));
    atomic_store(&native_gate.owner_site, STAGE2_PREVIEW_WAIT_RETURN);
    assert(config_wait_polls(1, "shutterspeed") == (aperture_key == 7 ? 1000 : 500));
    assert(config_wait_polls(0, "shutterspeed") == 500);
    assert(config_wait_polls(1, "iso") == (aperture_key == 7 ? 1000 : 500));
    assert(config_wait_polls(1, "whitebalance") == (aperture_key == 7 ? 1000 : 500));
    assert(config_wait_polls(0, "whitebalance") == 500);
    assert(config_wait_polls(0, "iso") == 500);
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
    unsigned gen = atomic_load(&native_gate.generation);
    atomic_store(&iso_retry_generation, gen);
    assert(refresh.next == 1);
    atomic_store(&last_preview_poll, now_ms);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 0, NULL, 0) == 0);
    assert(refresh.next == 1);
    now_ms += 2000;
    atomic_store(&last_preview_poll, now_ms);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 0, NULL, 0) == -2110);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 1, NULL, 0) == 1);
    assert(!handle_camera_command(STAGE2_CONFIG_READ_RETURN, 29, "iso", &reply));
    assert(!atomic_load(&iso_retry_generation));
    atomic_store(&iso_retry_generation, gen - 1);
    now_ms += 2000;
    atomic_store(&last_preview_poll, now_ms);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 0, NULL, 0) == -2110);
    assert(read_camera_info(STAGE2_PREVIEW_REFRESH_RETURN, 3, NULL, 0) == 3);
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
    test_stream();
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
