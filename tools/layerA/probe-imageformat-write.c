/* Write/read-back/restore test for status/imageformat and status/imagequality.
   No capture is performed: this only exercises the settings write path.
   Build with PRODUCTION flags (see tools/layerA/README.md). */
#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
#include <string.h>

/* GPContextErrorFunc is (GPContext*, const char *text, void *data): three args, NO va_list. */
static void on_error(GPContext *c, const char *text, void *d) {
    (void)c; (void)d;
    printf("  [cam-error] %s\n", text);
}

static CameraWidget *find(CameraWidget *root, const char *sec, const char *nm) {
    CameraWidget *s = NULL, *w = NULL;
    gp_widget_get_child_by_name(root, sec, &s);
    if (!s) return NULL;
    gp_widget_get_child_by_name(s, nm, &w);
    return w;
}

/* One write per property: pick an advertised value different from current, push it,
   read back from a FRESH config tree, then restore. */
static void try_prop(Camera *cam, GPContext *ctx, const char *sec, const char *nm) {
    CameraWidget *root = NULL;
    if (gp_camera_get_config(cam, &root, ctx) < 0) { printf("%s/%s: CFG FAIL\n", sec, nm); return; }

    CameraWidget *w = find(root, sec, nm);
    if (!w) { printf("%s/%s: ABSENT\n", sec, nm); gp_widget_free(root); return; }

    const char *curp = NULL;
    gp_widget_get_value(w, &curp);
    char cur[64];
    snprintf(cur, sizeof(cur), "%s", curp ? curp : "");   /* COPY: curp aliases widget storage */

    int n = gp_widget_count_choices(w);
    const char *tgt = NULL;
    for (int i = 0; i < n; i++) {
        const char *ch = NULL;
        gp_widget_get_choice(w, i, &ch);
        if (ch && strcmp(ch, cur) != 0) { tgt = ch; break; }
    }
    printf("%s/%s: current='%s' choices=%d target='%s'\n", sec, nm, cur, n, tgt ? tgt : "(none)");
    if (!tgt) { gp_widget_free(root); return; }

    int r = gp_widget_set_value(w, tgt);
    if (r == GP_OK) r = gp_camera_set_single_config(cam, nm, w, ctx);
    printf("  SET '%s' -> ret=%d (%s)\n", tgt, r, gp_result_as_string(r));
    gp_widget_free(root);

    /* fresh read-back straight from the body */
    CameraWidget *r2 = NULL;
    gp_camera_get_config(cam, &r2, ctx);
    CameraWidget *w2 = r2 ? find(r2, sec, nm) : NULL;
    const char *bp = NULL;
    if (w2) gp_widget_get_value(w2, &bp);
    char back[64];
    snprintf(back, sizeof(back), "%s", bp ? bp : "");
    int applied = strcmp(back, cur) != 0;
    printf("  READBACK='%s' -> %s\n", back, applied ? "APPLIED" : "NOT APPLIED");

    if (applied && w2) {
        int rr = gp_widget_set_value(w2, cur);
        if (rr == GP_OK) rr = gp_camera_set_single_config(cam, nm, w2, ctx);
        printf("  RESTORE '%s' -> ret=%d (%s)\n", cur, rr, gp_result_as_string(rr));
    } else {
        printf("  RESTORE: not needed (value never changed)\n");
    }
    if (r2) gp_widget_free(r2);
}

int main(void) {
    GPContext *ctx = gp_context_new();
    gp_context_set_error_func(ctx, on_error, NULL);
    Camera *cam = NULL;
    if (gp_camera_new(&cam) < 0) return 1;
    int r = gp_camera_init(cam, ctx);
    printf("INIT: ret=%d\n", r);
    if (r < 0) return 2;

    try_prop(cam, ctx, "status", "imageformat");
    try_prop(cam, ctx, "status", "imagequality");

    gp_camera_exit(cam, ctx);
    gp_camera_free(cam);
    return 0;
}
