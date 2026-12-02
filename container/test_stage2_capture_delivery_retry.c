/* Capture-delivery retry regression test.
 *
 * Why this exists.  pgphoto runs an event loop calling gp_camera_wait_for_event()
 * continuously while a capture is in flight.  In the matched libgphoto2 core that
 * call is guarded by CHECK_INIT, which sets camera->pc->used for the whole blocking
 * wait (libgphoto2/gphoto2-camera.c:196-198) and returns GP_ERROR_CAMERA_BUSY (-110)
 * to any other thread already inside.  pgphoto's download path (getImageToBuffer,
 * gpManager.decompiled.c:4365) begins with gp_camera_folder_list_files() and then
 * calls gp_camera_file_get(); both are CHECK_INIT-guarded, so while the event thread
 * is parked the very first download call is refused instantly.
 *
 * Observed on the K-1 II rig (docs/evidence/k1ii-v122-full-round-plan-20261201/):
 * the exposure succeeds (captureImageEvent:0 Path:K1II8859.JPG), "get file to buffer"
 * reports 0 ms -- an instant refusal, not a transfer -- captureImage returns -110 and
 * pgphoto collapses that to -1005 for the app.  No file ever reaches the head.
 *
 * The event thread releases pc->used between polls, so a bounded retry lets the
 * download land in one of those gaps.  Only read-only download calls are retried;
 * gp_camera_capture is never retried because an initiate retry could double-expose.
 *
 * Test cases:
 *   1. BUSY then success                       -> 0, and the call was made twice.
 *   2. immediate success                       -> 0, exactly one call (no retry cost).
 *   3. permanently BUSY                        -> -110 preserved, bounded attempts.
 *   4. a non-BUSY error is not retried         -> -53 after exactly one call.
 *   5. escape hatch disables the shim          -> -110 after exactly one call.
 *   6. unset real fn never fabricates success  -> -110, zero calls.
 *   7. file_get behaves identically to list_files.
 *   8. slot target wiring returns the shims and leaves capture guard alone.
 */
#define STAGE2_NO_CONSTRUCTOR 1
#include "stage2_loader.c"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int list_calls;
static int get_calls;
static int list_ret_sequence[8];
static int list_seq_len;
static int list_seq_idx;
static int get_ret_sequence[8];
static int get_seq_len;
static int get_seq_idx;

static int fake_folder_list_files(void *camera, const char *folder, void *list,
                                  void *context)
{
    (void)camera; (void)folder; (void)list; (void)context;
    int rc = (list_seq_idx < list_seq_len)
                 ? list_ret_sequence[list_seq_idx++]
                 : -110;
    list_calls++;
    return rc;
}

static int fake_file_get(void *camera, const char *folder, const char *file,
                         int type, void *f, void *context)
{
    (void)camera; (void)folder; (void)file; (void)type; (void)f; (void)context;
    int rc = (get_seq_idx < get_seq_len)
                 ? get_ret_sequence[get_seq_idx++]
                 : -110;
    get_calls++;
    return rc;
}

static void reset_get_seq(int *seq, int len)
{
    get_calls = 0;
    get_seq_idx = 0;
    get_seq_len = len;
    memcpy(get_ret_sequence, seq, (size_t)len * sizeof(int));
}

static void reset_seq(int *seq, int len)
{
    list_calls = 0;
    list_seq_idx = 0;
    list_seq_len = len;
    memcpy(list_ret_sequence, seq, (size_t)len * sizeof(int));
}

int main(void)
{
    int ret;
    int seq[8];

    /* Keep the retry cheap so the test is fast; bounds are exercised separately. */
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY", "1", 1);
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY_ATTEMPTS", "5", 1);
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY_MS", "1", 1);

    g_real_folder_list_files = fake_folder_list_files;
    g_real_file_get = fake_file_get;

    /* 1. BUSY then success: recovers, and the camera was actually called twice. */
    { int s[] = {-110, -110, 0}; reset_seq(s, 3);
      ret = stage2_shim_gp_camera_folder_list_files(NULL, "/100PENTX", NULL, NULL);
      assert(ret == 0);
      assert(list_calls == 3);
      printf("PASS: BUSY then success recovers after 3 calls\n"); }

    /* 2. Immediate success costs nothing extra. */
    { int s[] = {0}; reset_seq(s, 1);
      ret = stage2_shim_gp_camera_folder_list_files(NULL, "/100PENTX", NULL, NULL);
      assert(ret == 0);
      assert(list_calls == 1);
      printf("PASS: immediate success makes exactly one call\n"); }

    /* 3. Permanently BUSY: bounded, and the real code is surfaced unchanged. */
    { int s[] = {-110,-110,-110,-110,-110,-110,-110,-110}; reset_seq(s, 8);
      ret = stage2_shim_gp_camera_folder_list_files(NULL, "/100PENTX", NULL, NULL);
      assert(ret == -110);
      assert(list_calls == 5);          /* exactly the configured attempt budget */
      printf("PASS: permanent BUSY is bounded to the attempt budget\n"); }

    /* 4. A different error must not be retried -- only CAMERA_BUSY is retryable. */
    { int s[] = {-53, -53}; reset_seq(s, 2);
      ret = stage2_shim_gp_camera_folder_list_files(NULL, "/100PENTX", NULL, NULL);
      assert(ret == -53);
      assert(list_calls == 1);
      printf("PASS: non-BUSY errors are surfaced without retry\n"); }

    /* 5. Documented escape hatch restores stock pass-through: the slot must be
     *    wired straight to the resolved core target, so no retry ever happens. */
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY", "0", 1);
    assert(stage2_capture_delivery_retry_enabled() == 0);
    { void *t5 = (void *)&fake_folder_list_files;
      assert(stage2_capture_slot_target("gp_camera_folder_list_files", t5) == t5);
      assert(stage2_capture_slot_target("gp_camera_file_get", t5) == t5);
      printf("PASS: STAGE2_CAPTURE_DELIVERY_RETRY=0 leaves slots direct-to-core\n"); }
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY", "1", 1);
    assert(stage2_capture_delivery_retry_enabled() == 1);

    /* 5b. The DEFAULT is now OFF.  Hardware disproved the premise this retry was
     *     built on (K-1 II, 2026-12-01): with a 120-attempt / 11911 ms budget the
     *     download was still refused -110 in <1 ms every time, and a task dump
     *     taken mid-starvation showed no thread blocked in USB I/O -- pgphoto's
     *     ipc_msg_loop was state=R wchan=0, spinning while holding pc->used.  A
     *     sleep-retry cannot beat that, so shipping it on by default would only
     *     turn an instant failure into a ~2 s stall per capture.  Lock the default
     *     down so a future edit cannot silently re-enable a proven no-op. */
    unsetenv("STAGE2_CAPTURE_DELIVERY_RETRY");
    assert(stage2_capture_delivery_retry_enabled() == 0);
    { void *t5b = (void *)&fake_folder_list_files;
      assert(stage2_capture_slot_target("gp_camera_folder_list_files", t5b) == t5b);
      assert(stage2_capture_slot_target("gp_camera_file_get", t5b) == t5b);
      printf("PASS: delivery-retry is default-off (hardware-disproved premise)\n"); }
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY", "1", 1);
    assert(stage2_capture_delivery_retry_enabled() == 1);

    /* 6. Fail-closed: with no real function resolved, never fabricate success. */
    { stage2_folder_list_files_fn saved = g_real_folder_list_files;
      g_real_folder_list_files = NULL;
      list_calls = 0;
      ret = stage2_shim_gp_camera_folder_list_files(NULL, "/100PENTX", NULL, NULL);
      assert(ret == -110);
      assert(list_calls == 0);
      g_real_folder_list_files = saved;

      stage2_file_get_fn saved_get = g_real_file_get;
      g_real_file_get = NULL;
      get_calls = 0;
      ret = stage2_shim_gp_camera_file_get(NULL, "/100PENTX", "x.jpg", 0, NULL, NULL);
      assert(ret == -110);
      assert(get_calls == 0);
      g_real_file_get = saved_get;
      printf("PASS: unresolved real fn returns BUSY instead of fake success\n"); }

    /* 7. gp_camera_file_get retries identically: BUSY then success, and a
     *    permanently-BUSY download surfaces -110 after the bounded budget. */
    { int s7[] = {-110, 0}; reset_get_seq(s7, 2);
      ret = stage2_shim_gp_camera_file_get(NULL, "/100PENTX", "K1II8859.JPG", 0,
                                           NULL, NULL);
      assert(ret == 0);
      assert(get_calls == 2);
      printf("PASS: file_get recovers after BUSY\n"); }
    { int s7b[] = {-110,-110,-110,-110,-110,-110}; reset_get_seq(s7b, 6);
      ret = stage2_shim_gp_camera_file_get(NULL, "/100PENTX", "K1II8859.JPG", 0,
                                           NULL, NULL);
      assert(ret == -110);
      assert(get_calls == 5);           /* same bounded budget as list_files */
      printf("PASS: file_get is bounded to the same attempt budget\n"); }

    /* 8. Slot wiring: the download symbols get shims, and unrelated symbols are
     *    returned untouched so the capture guard still composes. */
    { void *t = (void *)&fake_folder_list_files;
      assert(stage2_capture_slot_target("gp_camera_folder_list_files", t) ==
             (void *)&stage2_shim_gp_camera_folder_list_files);
      assert(stage2_capture_slot_target("gp_camera_file_get", t) ==
             (void *)&stage2_shim_gp_camera_file_get);
      /* An unrelated symbol must pass through unchanged. */
      assert(stage2_capture_slot_target("gp_camera_get_summary", t) == t);
      printf("PASS: slot wiring redirects only the download symbols\n"); }

    /* 9. Bounds are enforced even on hostile env values. */
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY_ATTEMPTS", "100000", 1);
    assert(stage2_delivery_retry_attempts() == 200);
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY_ATTEMPTS", "-5", 1);
    assert(stage2_delivery_retry_attempts() == 1);
    setenv("STAGE2_CAPTURE_DELIVERY_RETRY_MS", "99999", 1);
    assert(stage2_delivery_retry_sleep_ms() == 500);
    printf("PASS: retry bounds clamp hostile env values\n");

    printf("PASS: capture delivery retry (9 cases)\n");
    return 0;
}
