/* Dump the raw 0xd01b WritingFileFormat payload by capturing libgphoto2's own
   PTP data logging during a failing imageformat write. Read-only: the only
   transaction issued is GetDevicePropValue (the write never reaches the camera
   because validation fails first).

   Run with GP_DEBUG=ptp2:10 to capture the PTP hex dumps.
   Build with PRODUCTION flags; see tools/layerA/README.md. */
#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
#include <string.h>

static CameraWidget *find(CameraWidget *root, const char *sec, const char *nm) {
    CameraWidget *s = NULL, *w = NULL;
    gp_widget_get_child_by_name(root, sec, &s);
    if (!s) return NULL;
    gp_widget_get_child_by_name(s, nm, &w);
    return w;
}

/* GPContextErrorFunc is (GPContext*, const char *text, void *data): three args, NO va_list. */
static void on_error(GPContext *c, const char *text, void *d) {
    (void)c; (void)d;
    printf("  [cam-error] %s\n", text);
}

/* GPLogFunc is (GPLogLevel level, const char *domain, const char *str, void *data):
   four args, and str is ALREADY FORMATTED -- there is no va_list. */
static void on_log(GPLogLevel level, const char *domain, const char *str, void *data) {
    (void)data;
    if (strstr(str, "d01b") || strstr(str, "D01B") || strstr(str, "WritingFileFormat") ||
        strstr(str, "DevicePropValue") || level == GP_LOG_DATA) {
        printf("  [%s] %s\n", domain ? domain : "?", str);
    }
}

int main(void) {
    /* No gp_log_set_level() exists; verbosity comes from the GP_DEBUG env var. */
    gp_log_add_func(GP_LOG_DATA, on_log, NULL);

    GPContext *ctx = gp_context_new();
    gp_context_set_error_func(ctx, on_error, NULL);
    Camera *cam = NULL;
    if (gp_camera_new(&cam) < 0) return 1;
    int r = gp_camera_init(cam, ctx);
    printf("INIT: ret=%d\n", r);
    if (r < 0) return 2;

    CameraWidget *root = NULL;
    gp_camera_get_config(cam, &root, ctx);
    CameraWidget *w = find(root, "status", "imageformat");
    if (!w) { printf("imageformat ABSENT\n"); return 3; }

    const char *curp = NULL;
    gp_widget_get_value(w, &curp);
    char cur[64];
    snprintf(cur, sizeof(cur), "%s", curp ? curp : "");
    printf("current='%s'\n", cur);

    const char *tgt = "JPEG";
    int rr = gp_widget_set_value(w, tgt);
    if (rr == GP_OK) rr = gp_camera_set_single_config(cam, "imageformat", w, ctx);
    printf("SET '%s' -> ret=%d (%s)\n", tgt, rr, gp_result_as_string(rr));

    gp_widget_free(root);
    gp_camera_exit(cam, ctx);
    gp_camera_free(cam);
    return 0;
}
