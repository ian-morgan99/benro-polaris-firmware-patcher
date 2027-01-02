/* Exercise the production parser and embedded assets on private socket pairs.
 * No listening socket, camera, motor transport or device IP is used. */
#define main unused_server_main
#include "astro/polaris-httpd.c"
#undef main
#include <assert.h>

static int test_active;
static plink_status_t test_link;

int __wrap_astro_active(void) { return test_active; }
plink_status_t __wrap_plink_status(void) { return test_link; }
int __wrap_plink_send(int cmd, int type, const char *args) {
    (void)type; (void)args;
    fprintf(stderr, "Unexpected motor/link command %d\n", cmd);
    abort();
}

static void check(const char *method, const char *url, const char *payload,
                  int expected, const char *marker) {
    int fds[2], code = 0;
    char buf[16384];
    assert(socketpair(AF_UNIX, SOCK_STREAM, 0, fds) == 0);
    int n = snprintf(buf, sizeof buf,
        "%s %s HTTP/1.1\r\nHost: localhost\r\nContent-Length: %zu\r\n\r\n%s",
        method, url, strlen(payload), payload);
    assert(n > 0 && n < (int)sizeof buf);
    assert(write(fds[0], buf, n) == n);
    shutdown(fds[0], SHUT_WR);
    handle(fds[1]);
    close(fds[1]);
    size_t used = 0;
    for (;;) {
        ssize_t got = read(fds[0], buf + used, sizeof buf - used - 1);
        assert(got >= 0);
        if (!got) break;
        used += got;
    }
    close(fds[0]);
    buf[used] = 0;
    assert(sscanf(buf, "HTTP/1.1 %d", &code) == 1);
    if (code != expected) fprintf(stderr, "%s %s got %d\n", method, url, code);
    assert(code == expected);
    assert(strstr(buf, marker));
    if (expected != 200) assert(!strstr(buf, "self.onmessage"));
    if (strstr(buf, "self.onmessage")) {
        assert(strstr(buf, "Cache-Control: no-store"));
        assert(strstr(buf, "connect-src 'none'"));
    }
}

int main(void) {
    const char *worker = "/fine-preview.js?preview=1";
    const char *feature = "/api/astro/fine-speed";
    for (test_active = 0; test_active <= 1; ++test_active) {
        for (test_link = PLINK_DOWN; test_link <= PLINK_UP; ++test_link) {
            int ready = test_active && test_link == PLINK_UP;
            check("GET", worker, "", ready ? 200 : 403,
                  ready ? "self.onmessage" : "preview disabled");
            check("GET", "/fine-preview.js", "", 403, "preview disabled");
            check("GET", "/fine-preview.js?preview=0", "", 403, "preview disabled");
            check("GET", "/fine-preview.js?preview=1&preview=0", "", 403, "preview disabled");
            check("GET", worker, "rate=1", 403, "preview disabled");
            check("POST", worker, "", 403, "preview disabled");
            check("GET", feature, "", 200, "\"motion_enabled\":false");
            check("POST", feature, "enabled=1&axis=1&rate=0.001", 403, "unavailable");
            check("PUT", feature, "enabled=1", 403, "unavailable");
            check("GET", "/api/astro/fine-speed?enabled=1", "", 403, "unavailable");
            check("POST", "/api/link/send", "cmd=522&confirm=1", 403, "not allowed");
            check("POST", "/api/link/send", "cmd=529&confirm=1", 403, "not allowed");
        }
    }
    puts("PASS 72 server gate checks, no transport calls");
    return 0;
}
