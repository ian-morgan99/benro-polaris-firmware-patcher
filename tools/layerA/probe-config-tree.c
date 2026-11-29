#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
#include <string.h>
static int n_pentax = 0, n_total = 0;
static void walk(CameraWidget *widget, const char *path, int depth) {
    CameraWidgetType type;
    if (gp_widget_get_type(widget, &type) < 0) return;
    if (depth > 0) {
        n_total++;
        if (strstr(path, "pentax")) n_pentax++;
        if (n_total <= 80) printf("  %s\n", path);
    }
    if (type == GP_WIDGET_SECTION || depth == 0) {
        int n = gp_widget_count_children(widget);
        for (int i = 0; i < n; i++) {
            CameraWidget *child = NULL;
            if (gp_widget_get_child(widget, i, &child) < 0 || !child) continue;
            const char *cn = NULL;
            if (gp_widget_get_name(child, &cn) < 0 || !cn) continue;
            char full[768];
            if (depth == 0) snprintf(full, sizeof(full), "%s", cn);
            else            snprintf(full, sizeof(full), "%s/%s", path, cn);
            walk(child, full, depth + 1);
        }
    }
}
int main(void) {
    GPContext *context = gp_context_new();
    Camera *camera = NULL;
    if (gp_camera_new(&camera) < 0) { printf("camera_new failed\n"); return 1; }
    int r = gp_camera_init(camera, context);
    if (r < 0) { printf("INIT FAILED: %d (%s)\n", r, gp_result_as_string(r)); gp_camera_free(camera); return 2; }
    CameraAbilities ab; const char *model = "unknown";
    memset(&ab, 0, sizeof(ab));
    if (gp_camera_get_abilities(camera, &ab) >= 0 && ab.model[0]) model = ab.model;
    printf("INIT OK. model=%s\n", model);
    CameraWidget *root = NULL;
    r = gp_camera_get_config(camera, &root, context);
    if (r < 0) { printf("GET_CONFIG FAILED: %d (%s)\n", r, gp_result_as_string(r)); gp_camera_exit(camera, context); gp_camera_free(camera); return 3; }
    printf("config tree (first 15):\n");
    walk(root, "", 0);
    printf("\nRESULT: total_widgets=%d pentax_named=%d\n", n_total, n_pentax);
    gp_widget_free(root); gp_camera_exit(camera, context); gp_camera_free(camera);
    return 0;
}
