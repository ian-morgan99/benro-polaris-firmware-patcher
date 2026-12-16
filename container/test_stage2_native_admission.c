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
    return 0;
}
