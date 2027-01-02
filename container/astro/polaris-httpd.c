/* ===========================================================================
 * polaris-httpd -- tiny HTTP server for the Benro Polaris plate solver.
 *
 * Serves three things from one process:
 *   1. a control/monitor web page          GET  /
 *   2. a JSON API the page drives          /api/ endpoints
 *   3. an ASCOM Alpaca telescope device    /api/v1/telescope/0/...
 *
 * WHY NOT busybox httpd + CGI: it is present on the device but its CGI never
 * produced output for us, and debugging someone else's CGI plumbing over a
 * serial-less SSH link cost more than writing this. This has no dependencies
 * beyond libc, forks for long jobs, and cannot wedge the capture path.
 *
 * MIT. Deliberately single-file and dependency-free so it cross-compiles with
 * the same toolchain as the rest of the on-disk tools.
 * =========================================================================== */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <signal.h>
#include <fcntl.h>
#include <dirent.h>
#include <time.h>
#include <math.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/time.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>
#include <netdb.h>
#include <ctype.h>
#include <stdarg.h>
#include <limits.h>
#include <stdint.h>
#include <sys/mman.h>

#include "polaris-job-token.h"
#include "polaris-raw-preview.h"
#include <sys/statvfs.h>
#include "polaris-link.h"
#include "polaris-jog.h"
#include "polaris-prog.h"
#include "polaris-astro.h"
#include "webui.h"

#define PORT_DEFAULT   8080
#define JOB_LOG        "/tmp/polaris-job.log"
#define JOB_STATUS     "/tmp/polaris-job.status"   /* idle|running|done|failed */
#define JOB_RESULT     "/tmp/polaris-job.result"   /* solver JSON */
#define JOB_PID        "/tmp/polaris-job.pid"      /* pid of the running job */
#define JOB_ALPACA_ID  "/tmp/polaris-job.alpaca-id" /* invalidated on every new solve */
#define KEEPWIFI_FLAG  "/app/sd/polaris-astro/keep-wifi-awake"
#define KEEPWIFI_PID   "/tmp/wifi-keepalive.pid"
#define KEEPWIFI_FORCE "/app/sd/polaris-astro/keep-wifi-force"

/* Find the keepalive by scanning /proc, not by trusting the pidfile and not
 * with `ps | grep`.
 *
 * The pidfile is a hint, not the truth: a duplicate instance that starts, sees
 * the first one and exits can take the file with it, after which the page
 * reported "not running" while the helper was connected and registered. And a
 * shell `ps | grep wifi-keepalive` run from here matches the very command line
 * doing the matching -- that mistake has already killed this session's ssh
 * twice and silently disabled a start guard. /proc has neither problem. */
static pid_t find_proc(const char *needle) {
    DIR *d = opendir("/proc");
    struct dirent *e;
    pid_t found = 0;
    if (!d) return 0;
    while ((e = readdir(d)) != NULL) {
        char path[64], buf[256];
        int fd, n; long pid;
        char *end;
        pid = strtol(e->d_name, &end, 10);
        if (*end || pid <= 0) continue;
        snprintf(path, sizeof path, "/proc/%ld/cmdline", pid);
        fd = open(path, O_RDONLY);
        if (fd < 0) continue;
        n = (int)read(fd, buf, sizeof buf - 1);
        close(fd);
        if (n <= 0) continue;
        buf[n] = 0;
        { int i; for (i = 0; i < n - 1; i++) if (!buf[i]) buf[i] = ' '; }
        if (strstr(buf, needle)) { found = (pid_t)pid; break; }
    }
    closedir(d);
    return found;
}
#define JOB_START      "/tmp/polaris-job.start"    /* unix time it began */

/* Historic-image tests are deliberately separate from the live capture job.
 * They never call the mount or EXIF writer and never reuse JOB_* state. */
#define TEST_STATUS     "/tmp/polaris-test-job.status"
#define TEST_RESULT     "/tmp/polaris-test-job.result"
#define TEST_LOG        "/tmp/polaris-test-job.log"
#define TEST_PID        "/tmp/polaris-test-job.pid"
#define TEST_START      "/tmp/polaris-test-job.start"
#define TEST_FRAME      "/tmp/polaris-test-job.frame"
#define TEST_MAX_UPLOAD (32L * 1024L * 1024L)

/* Absolute wall-clock bound on the pre-read of a request body, in handle().
 *
 * This exists because SO_RCVTIMEO alone does not bound that loop. The loop condition
 * is in BYTES (`have < sizeof req - 1`), and SO_RCVTIMEO is per read(), so a client
 * that claims a large Content-Length and then dribbles one byte every 200 ms re-arms
 * the timeout on every iteration -- up to ~8191 times. Measured on the live v139 head:
 * a client dribbling 1 byte per 2 s made an unrelated GET /api/version time out
 * outright at 25030 ms, and a silent client claiming Content-Length: 999999999 cost
 * 14202 ms. polaris-httpd is single-threaded (see :973), so one such connection takes
 * the entire web UI with it.
 *
 * Both bounds are required, and neither is sufficient alone:
 *   - the per-read SO_RCVTIMEO sheds a client that sends NOTHING at all, because a
 *     blocking read() returns nothing for the deadline to be checked against;
 *   - this absolute deadline caps the dribble case, where every read() succeeds.
 *
 * 3 s matches the header phase, which already reasons about the same trade-off. It is
 * ample for the bodies this loop actually pre-reads: everything except the upload
 * endpoint fits in req[8192], and the upload endpoint sets its own 30 s timeout and
 * reads the rest of its body in handle_test_upload(). Pinned by
 * tests/test_httpd_body_drain_deadline.py. */
#define BODY_DRAIN_DEADLINE_MS 3000.0

/* Bounds on the body read, in handle_test_upload().
 *
 * Same bug class as BODY_DRAIN_DEADLINE_MS, and larger: this loop is bounded by
 * content_length, which may be TEST_MAX_UPLOAD (32 MB), and it used a single 30 s
 * SO_RCVTIMEO with no absolute deadline at all. Measured against a host build of this
 * same source: while one such upload was in flight, GET /api/version timed out at
 * 8008 ms on every attempt for the whole window.
 *
 * The per-read bound is the real fix and is what most matters: dropping it from 30 s to
 * 3 s means a client that dies mid-upload -- the ordinary case, a phone app backgrounding
 * or the radio dropping -- releases the thread in 3 s instead of 30. TCP delivers steadily
 * during a live transfer, so a 3 s gap means the peer has stopped, not that the link is
 * merely slow.
 *
 * The total bound is a backstop, not a fix. It converts an effectively unbounded hold
 * (~33.5 million re-armed timeouts) into a bounded one, but a client that dribbles one
 * byte every 200 ms still occupies the single thread until it expires -- so this is set
 * generously (5 minutes) to avoid breaking a legitimate 32 MB upload over a slow hotspot.
 * Fully fixing the dribble case requires not reading the body on the accept thread at all,
 * which this does not do; it is recorded as such rather than glossed over. Both are
 * env-overridable so the field can be tuned without a reflash. Pinned by
 * tests/test_httpd_body_drain_deadline.py. */
#define UPLOAD_READ_TIMEOUT_MS 3000.0
#define UPLOAD_TOTAL_DEADLINE_MS 300000.0

#define AF_STATUS      "/tmp/polaris-af.status"     /* idle|running|done|failed */
#define AF_PID         "/tmp/polaris-af.pid"        /* pid of the autofocus job */
#define AF_JSON        "/tmp/polaris-af.json"       /* sweep progress + V-curve */
#define AF_LOG         "/tmp/polaris-af.log"
#define ASTRO_DIR      "/app/astro"

static const char *g_astro = ASTRO_DIR;
/* Where the head's own firmware version is read from for /api/version. Overridable
 * via --fwver-file so the alignment comparison can be exercised off-device; on the
 * Polaris it is the appfs file the stock updater writes. */
static const char *g_fwver_file = "/app/FwVer";
/* Issue #420: the Stage-2 loader publishes its cached exposure-mode dial here so a
 * diagnostic can read the same number the loader used without claiming the USB
 * interface. It lives in the run dir pgphoto.wrapper.in exports (STAGE2_USB_BINDING_DIR,
 * /var/run on the head). Overridable via --exposure-cache-file so the endpoint can be
 * exercised off-device against a fixture file. */
static const char *g_exposure_cache_file = "/var/run/exposure-mode-cache";
/* Which mount to talk to. Defaults to the real one on this device; point it at
 * polaris-sim to run a conformance suite without commanding real motors --
 * ConformU fires dozens of slews and syncs and wedged polestar_app when aimed
 * at the hardware. */
/* goto-radec only nudges after arrival if the sky moved more than
 * --refine-arcmin, default 2 arcmin = 120 arcsec. A slew takes ~10 s, during
 * which the sky moves ~150 arcsec, so most arrivals landed just under the
 * threshold and were never corrected -- Conform measured 80-150 arcsec of RA
 * error against a 10 arcsec tolerance. We ask for 0.1 arcmin (6 arcsec). */
static const char *g_mount_host = "127.0.0.1";
static int         g_mount_port = 9090;
/* pgphoto's MJPEG stream port. 8080 on the head, and what the WebUI's streamURL()
 * points a browser at directly -- so this is the live-view source for both the
 * browser stream and /api/snapshot. Configurable only so tests can drive it. */
static int         g_mjpeg_port = 8080;
static int         g_http_port  = 8080;   /* our own port, for the autofocus job */
static const char *g_media_root = "/app/sd";   /* where captured JPEGs land */
/* The site.conf the BOOT SCRIPT reads (polaris-astro-boot.sh: SITE=...) and
 * install_astro.sh writes -- NOT g_astro/site.conf. Runtime lat/lon persistence
 * must land here or it will not survive a reboot. */
static const char *g_site_conf = "/app/sd/polaris-astro/site.conf";
static double g_lat = 0.0, g_lon = 0.0;
static int    g_have_pos = 0;
static double g_focal = 400.0;

/* Manual focal override, set from the web UI and shared with the solve scripts
 * through a file so the autosolve daemon honours it too. Empty file / absent =
 * automatic (EXIF, then the cached focal, then a range search). */
#define FOCAL_OVERRIDE_FILE "/app/sd/polaris-astro/focal-override"

/* ---------------------------------------------------------------- helpers */

static double stage2_now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1.0e6;
}

static void set_status(const char *s) {
    int fd = open(JOB_STATUS, O_WRONLY|O_CREAT|O_TRUNC, 0644);
    if (fd >= 0) { if (write(fd, s, strlen(s)) < 0) {} close(fd); }
}

static void read_file(const char *path, char *buf, size_t cap) {
    int fd = open(path, O_RDONLY);
    ssize_t n = 0;
    buf[0] = 0;
    if (fd < 0) return;
    n = read(fd, buf, cap - 1);
    close(fd);
    if (n > 0) buf[n] = 0;
}

/* Pull "key=value" out of a KEY=VALUE text file into out. Returns 1 on hit.
 * Used for /app/astro/VERSION, which the bundle builder stamps with the build id
 * and the firmware version the kit was built against. Values are copied verbatim
 * up to end of line, so no quoting rules to honour. */
static int kv_get(const char *buf, const char *key, char *out, size_t cap) {
    size_t klen = strlen(key);
    const char *p = buf;
    out[0] = 0;
    while (*p) {
        if (!strncmp(p, key, klen) && p[klen] == '=') {
            p += klen + 1;
            size_t i = 0;
            while (*p && *p != '\n' && i < cap - 1) out[i++] = *p++;
            out[i] = 0;
            return 1;
        }
        while (*p && *p != '\n') p++;
        if (*p == '\n') p++;
    }
    return 0;
}

/* tail of a file, at most cap-1 bytes */
static void read_tail(const char *path, char *buf, size_t cap) {
    struct stat st;
    int fd;
    ssize_t n;
    buf[0] = 0;
    if (stat(path, &st) != 0) return;
    fd = open(path, O_RDONLY);
    if (fd < 0) return;
    if ((size_t)st.st_size > cap - 1)
        lseek(fd, st.st_size - (off_t)(cap - 1), SEEK_SET);
    n = read(fd, buf, cap - 1);
    close(fd);
    if (n > 0) buf[n] = 0;
}

/* JSON-escape into out (best effort; our strings are ASCII log lines) */
static void json_escape(const char *in, char *out, size_t cap) {
    size_t o = 0;
    for (; *in && o + 7 < cap; in++) {
        unsigned char c = (unsigned char)*in;
        if (c == '"' || c == '\\') { out[o++]='\\'; out[o++]=c; }
        else if (c == '\n') { out[o++]='\\'; out[o++]='n'; }
        else if (c == '\r') { }
        else if (c == '\t') { out[o++]='\\'; out[o++]='t'; }
        else if (c < 0x20 || c == 0x7f) { o += snprintf(out+o, cap-o, "\\u%04x", c); }
        else out[o++] = c;
    }
    out[o] = 0;
}

/* Append to a JSON buffer being built in place, keeping the cursor inside the buffer.
 *
 * snprintf() returns the length it WOULD have written. The idiom
 *     n += snprintf(out + n, sizeof out - n, ...)
 * therefore lets n exceed sizeof out once anything is truncated, after which
 * sizeof out - n wraps to a huge size_t and the very next call writes past the end of
 * the array. Every /api/link-style dump used that idiom; adding the recent-frame ring
 * (up to 64 more entries) makes truncation realistic rather than theoretical, so the
 * loops now go through here instead.
 *
 * Returns the new cursor, always clamped to cap - 1 so a truncated response is still
 * NUL-terminated and still safe to pass back to snprintf.
 */
static int json_append(char *out, size_t cap, int n, const char *fmt, ...) {
    va_list ap;
    int wrote;
    if (n < 0 || n >= (int)cap - 1) return n < 0 ? 0 : (int)cap - 1;
    va_start(ap, fmt);
    wrote = vsnprintf(out + n, (size_t)(cap - (size_t)n), fmt, ap);
    va_end(ap);
    if (wrote < 0) return n;
    if (n + wrote >= (int)cap - 1) return (int)cap - 1;
    return n + wrote;
}

/* Run a command, capture stdout (blocking, bounded).
 *
 * Returns 0 if we got ANY output, -1 otherwise -- deliberately NOT pclose()'s
 * status. pclose() cannot be trusted here: if SIGCHLD is ever SIG_IGN the child
 * is reaped by the kernel before pclose() can wait() for it and pclose returns
 * -1 even though the command ran perfectly. That exact combination silently
 * zeroed every mount reading in the first cut of this server.
 */
static int run_capture(const char *cmd, char *out, size_t cap) {
    FILE *p = popen(cmd, "r");
    size_t n;
    out[0] = 0;
    if (!p) return -1;
    n = fread(out, 1, cap - 1, p);
    out[n] = 0;
    pclose(p);
    return out[0] ? 0 : -1;
}


/* ---- passive state, straight out of the device's own log ------------------
 *
 * The device logs every 284 reply it sends the app:
 *     code[284],val[mode:8;state:0;track:1;speed:2;...]
 * Reading that file costs ZERO connections, so we can always show mode/track
 * without touching the control port. track:3 means never-aligned; it becomes 0
 * or 1 once an alignment completes.
 *
 * This is what makes "only poll when already aligned" possible: we learn the
 * alignment state for free, and only open a real connection when the mount is
 * in a state where doing so will not nag the app into re-prompting for compass
 * calibration.
 */
static int log_state(int *mode, int *track) {
    char buf[65536], *p, *last = NULL;
    int fd;
    struct stat st;
    ssize_t n;
    *mode = -1; *track = -1;
    if (stat("/app/Mlog.txt", &st) != 0) return 0;
    fd = open("/app/Mlog.txt", O_RDONLY);
    if (fd < 0) return 0;
    if ((size_t)st.st_size > sizeof buf - 1)
        lseek(fd, st.st_size - (off_t)(sizeof buf - 1), SEEK_SET);
    n = read(fd, buf, sizeof buf - 1);
    close(fd);
    if (n <= 0) return 0;
    buf[n] = 0;
    /* last occurrence wins -- the log is append-ordered */
    for (p = buf; (p = strstr(p, "code[284]")) != NULL; p++) last = p;
    if (!last) return 0;
    { const char *m = strstr(last, "mode:");  if (m) *mode  = atoi(m + 5); }
    { const char *t = strstr(last, "track:"); if (t) *track = atoi(t + 6); }
    return (*mode >= 0 || *track >= 0);
}

/* Last track value we have ever observed, from the log OR from a real read.
 * Mlog.txt is truncated constantly (seen at 124 bytes), so "no 284 in the log
 * right now" is the common case and does NOT mean "unaligned" -- it means we
 * do not know yet. Remembering the last value makes the decision stable. */
static int g_last_track = -1;
#define TRACK_FILE "/tmp/polaris-track"

/* PERSIST WHAT WE LEARN. The mount's state is read out of /app/Mlog.txt, and
 * the device TRUNCATES that file -- it has been found at 0 bytes, with no 284
 * lines at all, minutes after an alignment. Anything that re-derives alignment
 * by grepping the log therefore forgets it, which is how the wifi keepalive
 * sat "waiting for the mount to be aligned" while the mount was aligned and
 * tracking. Recording it in /tmp means every component agrees, and it survives
 * a restart of this server (but not a reboot, which is correct -- alignment
 * does not survive a power cycle either). */
static void note_track(int track) {
    if (track < 0) return;
    if (track != g_last_track) {
        FILE *f = fopen(TRACK_FILE, "w");
        if (f) { fprintf(f, "%d\n", track); fclose(f); }
    }
    g_last_track = track;
}

/* read back what a previous run (or another component) recorded */
static void load_track(void) {
    FILE *f = fopen(TRACK_FILE, "r");
    int t;
    if (!f) return;
    if (fscanf(f, "%d", &t) == 1 && t >= 0) g_last_track = t;
    fclose(f);
}

/* Tri-state: 1 aligned, 0 known-unaligned, -1 unknown. */
static int alignment_state(void) {
    int mode, track;
    if (log_state(&mode, &track) && track >= 0) {
        note_track(track);
        return track != 3;
    }
    if (g_last_track >= 0) return g_last_track != 3;
    return -1;                       /* never seen any state */
}

/* May we open a connection to the mount?
 *
 * Rule (the user's): only poll when it is already aligned. Connecting while the
 * mount is unaligned is what made the Benro app re-prompt for compass
 * calibration.
 *
 * Unknown is allowed exactly once, to bootstrap: a real read sends 284, the
 * device logs its reply, and every decision after that is evidence-based. That
 * costs at most one connection ever, versus refusing forever whenever the log
 * happens to be empty -- which, given how aggressively it is truncated, would
 * be most of the time. */
static int may_read_mount(void) {
    /* UNKNOWN MEANS NO.
     *
     * This used to allow one "bootstrap" read when the alignment state was
     * unknown, so it could learn the state by asking. That was wrong in the
     * worst way: after every reboot the state IS unknown, so the first position
     * read connected to an unaligned mount -- and connecting while unaligned is
     * exactly what makes the Benro app demand a compass calibration. The user
     * hit that, I fixed it, and then reintroduced it with this bootstrap.
     *
     * Alignment state is learned PASSIVELY from the device's own 284 log lines,
     * which cost nothing. If we have never seen one, we do not know, and the
     * safe answer is to stay quiet. Position reads fall back to the last solve.
     *
     * It also removes a hang: 518 never answers on an unaligned mount, so the
     * bootstrap read waited out polaris-mount's timeout on every request. */
    return alignment_state() == 1;
}

/* ------------------------------------------------------------ mount state */

/* Ask the mount where it is.
 *
 * Two different commands, two different shapes -- getting this wrong is why the
 * first cut reported alt/az 0 and aligned false on a mount that was aligned:
 *   pose  -> {"alt_deg":28.265282,"az_deg":162.074631}
 *   state -> {"mode":8,"track":0,"aligned":true,"astro":true}
 */
static int mount_pose(double *alt, double *az, char *raw, size_t rawcap) {
    char cmd[512], buf[1024];
    const char *p;
    int ok = 0;

    /* CACHE. Every polaris-mount invocation opens a NEW TCP connection to the
     * control port, which the device treats as an app connecting
     * (SP_EVENT_APP_CONNECT) and answers by pushing a state banner. With the
     * page polling every 1.5 s that is two fresh connections per poll, and the
     * Benro app flashes its celestial-position banner continuously. Observed on
     * hardware. So hold the last reading and only re-ask occasionally. */
    static double c_alt = 0, c_az = 0, c_when = 0;
    static char   c_raw[512] = {0};
    static int    c_ok = 0;
    double now = stage2_now_ms();
    double ttl = 5000.0;                     /* ms */
    {
        const char *e = getenv("POLARIS_MOUNT_CACHE_MS");
        if (e && *e) ttl = atof(e);
    }
    if (c_when != 0.0 && (now - c_when) < ttl) {
        *alt = c_alt; *az = c_az;
        if (raw) snprintf(raw, rawcap, "%s", c_raw);
        return c_ok;
    }

    snprintf(cmd, sizeof cmd, "%s/polaris-mount --host %s --port %d pose 2>/dev/null", g_astro, g_mount_host, g_mount_port);
    if (run_capture(cmd, buf, sizeof buf) >= 0 && buf[0]) {
        p = strstr(buf, "\"alt_deg\":"); if (p) { *alt = atof(p + 10); ok = 1; }
        p = strstr(buf, "\"az_deg\":");  if (p) { *az  = atof(p + 9);  ok = 1; }
    }
    snprintf(cmd, sizeof cmd, "%s/polaris-mount --host %s --port %d state 2>/dev/null", g_astro, g_mount_host, g_mount_port);
    if (run_capture(cmd, buf, sizeof buf) >= 0) {
        snprintf(c_raw, sizeof c_raw, "%s", buf);
        if (raw) snprintf(raw, rawcap, "%s", buf);
    }
    c_alt = *alt; c_az = *az; c_ok = ok; c_when = now;
    return ok;
}

/* ------------------------------------------------------------------- jobs */

/* Fork a solve job. Parent returns immediately so the UI can poll. */
/* mode: 0 = fire our own capture, 1 = solve newest frame, 2 = wait for a new one.
 *
 * Modes 1/2 exist because astro mode refuses externally-initiated captures --
 * opcode 264 is ignored and the 272 lapse sequence is refused while tracking.
 * In astro mode the user triggers the shot in the Benro app and we follow. */
/* Shared bounded liveness assessment. The detached worker can publish its PID
 * after the HTTP parent has returned. A grace period avoids false failures.
 * Do not kill an apparently timed-out process here: the solver's own timeout
 * and the existing job lifecycle own process termination. */
static int solve_job_alive(void) {
    char status[32] = "", pb[32] = "", sb[32] = "";
    long started, age, jp;
    read_file(JOB_STATUS, status, sizeof status);
    if (strcmp(status, "running")) return 0;
    read_file(JOB_START, sb, sizeof sb);
    started = atol(sb);
    age = started > 0 ? (long)time(NULL) - started : 999999;
    read_file(JOB_PID, pb, sizeof pb);
    jp = atol(pb);
    /* Do not treat a missing PID as failure until startup grace has passed.
     * A running PID is NOT proof of progress. There is no hard watchdog yet;
     * this checker must not kill an unknown process (PID reuse). */
    if (age >= 0 && age <= 10) return 1;
    if (jp > 1 && kill((pid_t)jp, 0) == 0) return 1;
    set_status("failed");
    unlink(JOB_PID);
    return 0;
}

/* Both Web UI jobs pass the same validated options to polaris-align.
 * Only constants and re-formatted finite numbers reach a command string. */
struct solve_options {
    char env[512], focal[48], hint[160];
    int native;
};
static unsigned long solve_sequence;
static int job_apply;
/* polaris-guide.sh --from-solve reads JOB_RESULT directly. Never publish
 * experimental coordinates there. The preview file also marks the job type. */
#define JOB_PREVIEW "/tmp/polaris-job.preview-only"

static int start_solve(int apply, int mode, const struct solve_options *opt) {
    pid_t pid;
    char status[32];
    read_file(JOB_STATUS, status, sizeof status);
    if (!strcmp(status, "running") && solve_job_alive()) return 0;

    if (unlink(JOB_RESULT) && errno != ENOENT) return -1;
    if (opt && opt->native) {
        int marker = open(JOB_PREVIEW, O_CREAT|O_TRUNC|O_WRONLY, 0600);
        if (marker < 0) return -1;
        close(marker);
    } else if (unlink(JOB_PREVIEW) && errno != ENOENT) return -1;
    solve_sequence++;
    job_apply = apply;
    set_status("running");
    unlink(JOB_ALPACA_ID);
    unlink(JOB_PID);
    unlink(JOB_LOG);
    { FILE *f = fopen(JOB_START, "w"); if (f) { fprintf(f, "%ld\n", (long)time(NULL)); fclose(f); } }

    pid = fork();
    if (pid < 0) { set_status("failed"); return -1; }
    if (pid > 0) { int st; waitpid(pid, &st, 0); return 1; } /* reap the middle child */

    /* ---- middle child: fork again so the job is orphaned to init ---- */
    pid = fork();
    if (pid < 0) { set_status("failed"); _exit(1); }
    if (pid > 0) _exit(0);

    /* ---- grandchild: the actual job ---- */
    setsid();
    { FILE *f = fopen(JOB_PID, "w"); if (f) { fprintf(f, "%ld\n", (long)getpid()); fclose(f); } }
    {
        char cmd[1024];
        int fd, i;
        /* CLOSE THE CLIENT SOCKET WE INHERITED.
         *
         * fork() hands the job a copy of the accepted connection, so the HTTP
         * response is written and the parent closes its end -- but the socket
         * stays open in the job, the client never sees EOF, and the request
         * hangs for as long as the job runs. With a --wait job that is five
         * minutes of a browser tab spinning on a request that was actually
         * answered immediately. Close everything above stderr and give the job
         * its own stdin. */
        for (i = 3; i < 64; i++) close(i);
        fd = open("/dev/null", O_RDONLY);
        if (fd >= 0) { dup2(fd, 0); if (fd != 0) close(fd); }
        fd = open(JOB_LOG, O_WRONLY|O_CREAT|O_TRUNC, 0644);
        if (fd >= 0) { dup2(fd, 1); dup2(fd, 2); close(fd); }
        /* mode 3 (capture) passes NO flag: solve-now.sh's default path fires a
         * single shot with opcode 264 and waits for the frame. It never uses
         * the 272 lapse sequence, which wedges the camera in astro mode. */
        const char *mflag = (mode == 1) ? "--latest" : (mode == 2 ? "--wait" : "");
        snprintf(cmd, sizeof cmd,
                 "LAT=%.6f LON=%.6f WAIT_FOR_FRAME=300 %s "
                 "sh %s/solve-now.sh --focal %s %s %s %s%s > %s 2>>%s",
                 g_lat, g_lon, opt ? opt->env : "", g_astro,
                 opt ? opt->focal : "auto", mflag, apply ? "--apply" : "",
                 opt && opt->hint[0] ? "--hint" : "", opt ? opt->hint : "",
                 opt && opt->native ? JOB_PREVIEW : JOB_RESULT, JOB_LOG);
        int rc = system(cmd);
        set_status(rc == 0 ? "done" : "failed");
        unlink(JOB_PID);
        _exit(0);
    }
}

/* --------------------------------------------------------------- autofocus */

static void af_set(const char *s) { FILE *f = fopen(AF_STATUS, "w"); if (f) { fputs(s, f); fclose(f); } }

/* Is a sweep genuinely running? Trust the pid, not the status string -- a job
 * that died without a final status would otherwise wedge every later start. */
static int af_running(void) {
    char status[32], pb[32]; long jp;
    read_file(AF_STATUS, status, sizeof status);
    if (strncmp(status, "running", 7) != 0) return 0;
    read_file(AF_PID, pb, sizeof pb); jp = atol(pb);
    if (jp > 0 && kill((pid_t)jp, 0) == 0) return 1;
    af_set("failed"); unlink(AF_PID);
    return 0;
}

/* Fork the focus sweep. It drives the focuser and grabs frames by calling BACK
 * into this server over localhost (the registered link + the snapshot proxy),
 * so the parent must keep serving while it runs -- which it does, the job being
 * a separate process on its own. Parent returns at once; the UI polls AF_JSON. */
static int start_autofocus(int steps, double settle, int adj, int backlash) {
    pid_t pid;
    if (af_running()) return 0;
    af_set("running");
    { FILE *f = fopen(AF_JSON, "w");
      if (f) { fputs("{\"state\":\"running\",\"step\":0,\"steps\":0,\"samples\":[]}\n", f); fclose(f); } }
    pid = fork();
    if (pid < 0) { af_set("failed"); return -1; }
    if (pid > 0) { int st; waitpid(pid, &st, 0); return 1; }   /* reap the middle child */
    if (fork() > 0) _exit(0);                                  /* orphan the job to init */
    setsid();
    { FILE *f = fopen(AF_PID, "w"); if (f) { fprintf(f, "%ld\n", (long)getpid()); fclose(f); } }
    {
        char cmd[1024]; int fd, i;
        for (i = 3; i < 64; i++) close(i);                     /* drop the client socket */
        fd = open("/dev/null", O_RDONLY); if (fd >= 0) { dup2(fd, 0); if (fd != 0) close(fd); }
        fd = open(AF_LOG, O_WRONLY|O_CREAT|O_TRUNC, 0644); if (fd >= 0) { dup2(fd, 1); dup2(fd, 2); close(fd); }
        snprintf(cmd, sizeof cmd,
            "HTTP_PORT=%d ASTRO=%s AF_STEPS=%d AF_ADJ=%d AF_SETTLE=%.2f AF_BACKLASH=%d "
            "AF_JSON=%s sh %s/autofocus.sh",
            g_http_port, g_astro, steps, adj, settle, backlash, AF_JSON, g_astro);
        { int rc = system(cmd); af_set(rc == 0 ? "done" : "failed"); }
        unlink(AF_PID);
        _exit(0);
    }
}

/* ------------------------------------------------------------- http utils */

static void send_all(int fd, const char *buf, size_t len) {
    size_t off = 0;
    while (off < len) {
        ssize_t n = write(fd, buf + off, len - off);
        if (n <= 0) { if (errno == EINTR) continue; return; }
        off += (size_t)n;
    }
}

static void respond(int fd, int code, const char *ctype, const char *body, size_t blen) {
    char hdr[512];
    int n = snprintf(hdr, sizeof hdr,
        "HTTP/1.1 %d %s\r\n"
        "Content-Type: %s\r\n"
        "Content-Length: %zu\r\n"
        "Access-Control-Allow-Origin: *\r\n"        /* Alpaca clients & the page */
        "Access-Control-Allow-Methods: GET,PUT,POST,OPTIONS\r\n"
        "Access-Control-Allow-Headers: Content-Type\r\n"
        "Connection: close\r\n\r\n",
        code, code == 200 ? "OK" : (code == 404 ? "Not Found" : "Error"),
        ctype, blen);
    send_all(fd, hdr, (size_t)n);
    if (blen) send_all(fd, body, blen);
}

/* Alpaca requires an HTTP error status for a malformed REQUEST (bad parameter
 * value, bad parameter name casing, unknown method), as distinct from a
 * well-formed request the device cannot satisfy -- that is HTTP 200 with
 * ErrorNumber set. We were answering 200 for both. */
static void respond_400(int fd, const char *why) {
    char body[256];
    int n = snprintf(body, sizeof body, "400 Bad Request: %s\n", why);
    respond(fd, 400, "text/plain", body, (size_t)n);
}

/* #396: upload failures must be machine-readable. The Gallery client parsed the
 * response as JSON, so a text/plain error body was discarded and the user saw
 * only "Upload failed." with no reason -- a broken feature that was also
 * undiagnosable from the browser. Callers must not put a double quote in `why`;
 * none of them do. */
static void respond_err_json(int fd, int code, const char *why) {
    char body[320];
    const char *fallback = "{\"ok\":false,\"error\":\"request rejected\"}";
    int n = snprintf(body, sizeof body, "{\"ok\":false,\"error\":\"%s\"}", why);
    if (n < 0 || n >= (int)sizeof body) {
        respond(fd, code, "application/json", fallback, strlen(fallback));
        return;
    }
    respond(fd, code, "application/json", body, (size_t)n);
}

static int parse_bool_strict(const char *v, int *out) {
    if (!strcmp(v, "True")  || !strcmp(v, "true"))  { *out = 1; return 1; }
    if (!strcmp(v, "False") || !strcmp(v, "false")) { *out = 0; return 1; }
    return 0;
}

static int parse_double_strict(const char *v, double *out) {
    char *end = NULL;
    if (!v || !*v) return 0;
    *out = strtod(v, &end);
    return end != v && *end == '\0';
}

static int parse_long_strict(const char *v, long *out) {
    char *end = NULL;
    if (!v || !*v) return 0;
    *out = strtol(v, &end, 10);
    return end != v && *end == '\0';
}

static void respond_json(int fd, const char *json) {
    respond(fd, 200, "application/json", json, strlen(json));
}

/* query/body param lookup: name=value, returns 1 if found */
/* Alpaca's casing rule is SPLIT, and getting it half right fails half the
 * suite either way:
 *   - PUT body parameters are CASE-SENSITIVE. A wrongly-cased one is a
 *     malformed request (HTTP 400). ConformU's device check requires this.
 *   - GET query parameters are CASE-INSENSITIVE. A differently-cased one must
 *     still be honoured (HTTP 200). ConformU's protocol check requires this.
 * ClientTransactionID follows the same split: echoed when it arrives in a query
 * string under any casing, exact-match only in a PUT body.
 *
 * I made everything case-sensitive after the device check and broke the
 * protocol check -- 55 issues from one over-generalised fix. */
static int param_ci(const char *qs, const char *name, char *out, size_t cap,
                    int case_sensitive) {
    size_t nl = strlen(name);
    const char *p = qs;
    out[0] = 0;
    if (!qs) return 0;
    while (*p) {
        const char *amp, *eq;
        while (*p == '&' || *p == '?') p++;
        if (!*p) break;
        amp = strchr(p, '&'); if (!amp) amp = p + strlen(p);
        eq  = memchr(p, '=', (size_t)(amp - p));
        if (eq && (size_t)(eq - p) == nl &&
            (case_sensitive ? strncmp(p, name, nl) : strncasecmp(p, name, nl)) == 0) {
            /* URL-DECODE. Bodies are application/x-www-form-urlencoded, so a
             * timestamp arrives as 2026-08-19T05%3A48%3A38Z. Returning the raw
             * text made ISO-8601 validation reject perfectly good dates -- and
             * my curl test passed only because curl sent literal colons. */
            const char *src = eq + 1;
            size_t vl = (size_t)(amp - eq - 1), i2 = 0, o2 = 0;
            for (; i2 < vl && o2 + 1 < cap; i2++) {
                if (src[i2] == '%' && i2 + 2 < vl &&
                    isxdigit((unsigned char)src[i2+1]) && isxdigit((unsigned char)src[i2+2])) {
                    char hx[3] = { src[i2+1], src[i2+2], 0 };
                    out[o2++] = (char)strtol(hx, NULL, 16);
                    i2 += 2;
                } else if (src[i2] == '+') {
                    out[o2++] = ' ';
                } else {
                    out[o2++] = src[i2];
                }
            }
            out[o2] = 0;
            return 1;
        }
        p = amp;
    }
    return 0;
}

static int param(const char *qs, const char *name, char *out, size_t cap);
static int alpaca_camera(int fd, const char *method, const char *m, const char *qs, const char *body);
static int param_ci(const char *qs, const char *name, char *out, size_t cap, int cs);
static int current_radec(double *ra, double *dec);
static int may_read_mount(void);
/* Corrected-UTC string for polaris-mount. Slews MUST use the same clock the
 * reads use: goto-radec converts RA/Dec to alt/az, so running it on the raw
 * device clock sent the mount ~105 deg (7 h) from the target while our position
 * reads were correct -- ConformU saw "Slewed 379127 arc seconds away". Third
 * place this same clock bug has surfaced. */
/* --clock-offset, NOT --utc.
 *
 * --utc freezes an instant (for replaying a past capture) and deliberately
 * disables goto arrival refinement. Passing it on every call -- which is what
 * we did to work around the Polaris' local-time clock -- silently disabled
 * refinement everywhere, leaving ~100 arcsec of RA error after every goto
 * because the sky moves during the ~10 s slew and nothing corrected for it.
 *
 * --clock-offset corrects the clock while letting time keep advancing, which
 * is what a wrong clock actually needs, and lets refinement work. */
static void utc_arg(char *out, size_t cap) {
    extern long tz_offset_sec(void);
    snprintf(out, cap, "--clock-offset %ld", tz_offset_sec());
}

/* Query-string lookup: case-INSENSITIVE (GET rule). */
static int param(const char *qs, const char *name, char *out, size_t cap) {
    return param_ci(qs, name, out, cap, 0);
}
/* Body lookup: case-SENSITIVE (PUT rule). */
static int param_body(const char *b, const char *name, char *out, size_t cap) {
    return param_ci(b, name, out, cap, 1);
}

static int solve_number(const char *str, double lo, double hi, double *out) {
    return parse_double_strict(str, out) && isfinite(*out) && *out >= lo && *out <= hi;
}

static int solve_options_read(const char *qs, const char *body, struct solve_options *opt) {
    char solver[24], focal[64], sensor[64], ra[64], dec[64], radius[64];
    char sensor_env[80] = "";
    double f, w, x, y, r = 60;
#define SOLVE_FIELD(v) do { if (!param(qs, #v, v, sizeof v)) param(body, #v, v, sizeof v); } while (0)
    SOLVE_FIELD(solver); SOLVE_FIELD(focal); SOLVE_FIELD(sensor);
    SOLVE_FIELD(ra); SOLVE_FIELD(dec); SOLVE_FIELD(radius);
#undef SOLVE_FIELD
    opt->native = !strcmp(solver, "native");
    if (*solver && !opt->native && strcmp(solver, "reference")) return 0;
    strcpy(opt->focal, "auto");
    if (*focal && strcmp(focal, "auto")) {
        if (!solve_number(focal, 1, 100000, &f)) return 0;
        snprintf(opt->focal, sizeof opt->focal, "%.9g", f);
    }
    if (*sensor && strcmp(sensor, "auto")) {
        if (!solve_number(sensor, 1, 100, &w)) return 0;
        snprintf(sensor_env, sizeof sensor_env, "SENSOR_MM=%.9g", w);
    }
    opt->hint[0] = 0;
    if (*ra || *dec) {
        if (!solve_number(ra, 0, 360, &x) || x >= 360 ||
            !solve_number(dec, -90, 90, &y) ||
            (*radius && (!solve_number(radius, 0, 180, &r) || r <= 0))) return 0;
        snprintf(opt->hint, sizeof opt->hint, " %.12g %.12g %.12g", x, y, r);
    }
    snprintf(opt->env, sizeof opt->env,
             "MOUNT_HINT=0 SOLVER_BIN=%s %s SOLVE_TIMEOUT=45 RANGE_TIMEOUT=90 "
             "INDEPENDENT_SEARCH_TIMEOUT=45 INDEPENDENT_SOLVER_TIMEOUT=10 "
             "INDEPENDENT_BLIND_FALLBACK=0 %s",
             opt->native ? "polaris-solve-independent-search" : "polaris-solve",
             sensor_env, opt->native ? "SOLVE_PREVIEW_ONLY=1 EXIF_WRITEBACK=0 EMBED_SOLVE_EXIF=0" : "");
    return 1;
}

/* ---------------------------------------------------------------- test jobs */
static int media_resolve(const char *rel, char *abs, size_t abscap);


static void test_set_status(const char *status) {
    int fd = open(TEST_STATUS, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd >= 0) { if (write(fd, status, strlen(status)) < 0) {} close(fd); }
}

static int test_running(pid_t *pid_out) {
    char status[32] = "", pb[32] = "";
    pid_t pid = 0;
    read_file(TEST_STATUS, status, sizeof status);
    read_file(TEST_PID, pb, sizeof pb);
    pid = (pid_t)atol(pb);
    if (!strncmp(status, "running", 7) && pid > 1 && kill(pid, 0) == 0) {
        if (pid_out) *pid_out = pid;
        return 1;
    }
    if (!strncmp(status, "running", 7)) test_set_status("failed");
    unlink(TEST_PID);
    return 0;
}

static int start_test_solve(const char *rel, const struct solve_options *opt) {
    char abs[PATH_MAX], cmd[2048];
    pid_t pid;
    if (test_running(NULL)) return 0;
    if (!media_resolve(rel, abs, sizeof abs)) return -2;
    { FILE *f = fopen(TEST_FRAME, "w"); if (!f) return -1; fprintf(f, "%s", rel); fclose(f); }
    unlink(TEST_RESULT); unlink(TEST_LOG);
    { FILE *f = fopen(TEST_START, "w"); if (f) { fprintf(f, "%ld\n", (long)time(NULL)); fclose(f); } }
    test_set_status("running");
    pid = fork();
    if (pid < 0) { test_set_status("failed"); return -1; }
    if (pid > 0) { int st; waitpid(pid, &st, 0); return 1; }
    if (fork() > 0) _exit(0);
    setsid();
    { FILE *f = fopen(TEST_PID, "w"); if (f) { fprintf(f, "%ld\n", (long)getpid()); fclose(f); } }
    { int i, logfd;
      for (i = 3; i < 64; i++) close(i);
      logfd = open(TEST_LOG, O_WRONLY | O_CREAT | O_TRUNC, 0644);
      if (logfd >= 0) { dup2(logfd, 1); dup2(logfd, 2); if (logfd > 2) close(logfd); }
      if (setenv("POLARIS_TEST_IMAGE", abs, 1) != 0) { test_set_status("failed"); _exit(1); }
      snprintf(cmd, sizeof cmd,
          "LAT=%.6f LON=%.6f %s EXIF_WRITEBACK=0 EMBED_SOLVE_EXIF=0 "
          "sh %s/polaris-align.sh \"$POLARIS_TEST_IMAGE\" %s%s > %s 2>> %s",
          g_lat, g_lon, opt->env, g_astro, opt->focal, opt->hint,
          TEST_RESULT, TEST_LOG);
      { int rc = system(cmd); test_set_status(rc == 0 ? "done" : "failed"); }
      unlink(TEST_PID); _exit(0);
    }
}

static void handle_test_state(int fd) {
    char status[32] = "idle", frame[700] = "", result[16384] = "", log[4096] = "";
    char es[64], ef[1400], er[32768], el[8192], out[45000];
    long started = 0;
    read_file(TEST_STATUS, status, sizeof status);
    read_file(TEST_FRAME, frame, sizeof frame);
    read_file(TEST_START, es, sizeof es); started = atol(es);
    read_file(TEST_RESULT, result, sizeof result);
    read_tail(TEST_LOG, log, sizeof log);
    json_escape(status, es, sizeof es); json_escape(frame, ef, sizeof ef);
    json_escape(result, er, sizeof er); json_escape(log, el, sizeof el);
    snprintf(out, sizeof out,
        "{\"ok\":true,\"status\":\"%s\",\"path\":\"%s\","
        "\"started\":%ld,\"result\":\"%s\",\"log\":\"%s\"}",
        es, ef, started, er, el);
    respond_json(fd, out);
}

static void handle_test_cancel(int fd) {
    char pb[32] = ""; pid_t pid;
    if (!test_running(&pid)) { respond_json(fd, "{\"ok\":false,\"reason\":\"nothing running\"}"); return; }
    read_file(TEST_PID, pb, sizeof pb); pid = (pid_t)atol(pb);
    if (pid > 1) { kill(-pid, SIGTERM); kill(pid, SIGTERM); }
    test_set_status("cancelled"); unlink(TEST_PID);
    respond_json(fd, "{\"ok\":true,\"cancelled\":true}");
}

/* ----------------------------------------------------------------- Alpaca */
/*
 * ASCOM Alpaca telescope device. Enough for Stellarium / NINA / SkySafari to
 * see where the mount is pointing and to slew it.
 *
 * Alpaca conventions that bite if you get them wrong:
 *   - RightAscension is in HOURS, not degrees. Declination is degrees.
 *   - Every response carries ClientTransactionID / ServerTransactionID.
 *   - Errors go in ErrorNumber/ErrorMessage with HTTP 200, not an HTTP error.
 */
static unsigned long g_server_txn = 0;
/* Alpaca PUTs carry their parameters -- ClientTransactionID included -- in the
 * request BODY, not the query string. handle_alpaca() parks it here so the
 * envelope builders can find it without threading it through every call. */
static const char *g_req_body = NULL;

/* ClientTransactionID from query string, falling back to the PUT body. */
static long client_txn(const char *qs) {
    char cid[32];
    long v;
    char *end = NULL;
    const char *src = NULL;
    if (param(qs, "ClientTransactionID", cid, sizeof cid)) src = cid;
    else if (g_req_body && param(g_req_body, "ClientTransactionID", cid, sizeof cid)) src = cid;
    if (!src) return 0;
    v = strtol(cid, &end, 10);
    /* Must be a valid UNSIGNED integer. A negative or unparseable value is
     * treated as absent and echoed as 0 -- echoing it back produces JSON the
     * client cannot parse into its unsigned field. */
    if (end == cid || *end != '\0' || v < 0) return 0;
    return v;
}
static double g_target_ra = 0.0, g_target_dec = 0.0;
static int    g_target_set = 0;
static int    g_connected = 1;
/* Slewing must read True while an async slew is in flight -- Conform checks it
 * immediately after SlewToCoordinatesAsync returns. We fork the slew and treat
 * "child still alive" as slewing, which is honest: the goto really is running. */
static pid_t  g_slew_pid = -1;
static double g_site_elev = 0.0;

/* DEFERRED ACCEPT: pending connection queue.
 *
 * polaris-httpd is a single-threaded select() server. handle() runs inline on the
 * one thread that also drives the mount link and ticks the slewing state machine,
 * so a stalled client blocks everything. The header/body deadlines (3 s each) bound
 * a single connection, but they do not bound the SUM: a browser that preconnects
 * (Chrome, Edge, Safari all do this) can open several sockets, and each one costs
 * up to 3 s before the next is even read.
 *
 * Measured on v141 before this fix:
 *   baseline GET /api/version                        17.5 ms
 *   one silent socket open, then GET                 2768.8 ms   <- the 3 s cap
 *   three silent sockets open, then GET              8939.3 ms   <- 3 x the cap
 *
 * The fix: accept into a pending queue, keep every pending socket in the select()
 * read set, and run handle() only on the connection that actually has bytes.
 * A silent socket then costs nothing but an fd. Pinned by
 * tests/test_httpd_pending_connections.py. */
#define MAX_PENDING 64
static int pending[MAX_PENDING];
static int pending_count = 0;

/* Alpaca Camera state. Alpaca is stateless HTTP handled in the main process, so
 * the captured frame persists between startexposure and imagearray on disk. */
static int    g_cam_ready = 0, g_cam_w = 0, g_cam_h = 0;
static double g_cam_lastdur = 0;
#define ALPACA_CAM_PGM "/tmp/alpaca-cam.pgm"
#define SNAP_JPG_DEFAULT "/tmp/polaris-snap.jpg"  /* same-origin live-view frame */

/* Overridable so a test can point it at a scratch file. Without this the path is
 * /tmp/polaris-snap.jpg, which no host test can create and remove without
 * racing anything else on the machine -- and the stale-frame defect below is
 * only observable when a previous frame is already sitting there. */
static const char *g_snap_jpg = SNAP_JPG_DEFAULT;

/* THE DEVICE CLOCK IS NOT UTC. It runs local time while reporting itself as
 * UTC; ConformU caught this as "Scope and ASCOM sidereal times are more than 1
 * hour apart" -- 7 hours, i.e. the whole PDT offset. The autosolve daemon was
 * fixed for this; polaris-httpd was not, so every Alpaca client saw wrong
 * positions. Offset is the app's own value, cached by the daemon. */
long tz_offset_sec(void) {
    static long cached = -1;
    char buf[64];
    if (cached >= 0) return cached;
    cached = 0;
    { const char *e = getenv("TZ_OFFSET_SEC");
      if (e && *e) { cached = atol(e); return cached; } }
    read_file("/app/sd/polaris-astro/tz.cache", buf, sizeof buf);
    if (buf[0]) cached = atol(buf);
    return cached;
}
time_t utc_now(void) { return time(NULL) + tz_offset_sec(); }

static void alpaca_value(int fd, const char *qs, const char *value_json) {
    char out[1024];
    long c = client_txn(qs);
    snprintf(out, sizeof out,
             "{\"Value\":%s,\"ClientTransactionID\":%ld,\"ServerTransactionID\":%lu,"
             "\"ErrorNumber\":0,\"ErrorMessage\":\"\"}",
             value_json, c, ++g_server_txn);
    respond_json(fd, out);
}

static void alpaca_error(int fd, const char *qs, int num, const char *msg) {
    char out[1024], esc[512];
    long c = client_txn(qs);
    json_escape(msg, esc, sizeof esc);
    snprintf(out, sizeof out,
             "{\"Value\":0,\"ClientTransactionID\":%ld,\"ServerTransactionID\":%lu,"
             "\"ErrorNumber\":%d,\"ErrorMessage\":\"%s\"}",
             c, ++g_server_txn, num, esc);
    respond_json(fd, out);
}

/* Last solved position, if we have one. RA degrees / Dec degrees. */
static int last_solution(double *ra_deg, double *dec_deg) {
    char buf[4096];
    const char *p;
    if (access(JOB_PREVIEW, F_OK) == 0 || solve_job_alive()) return 0;
    read_file(JOB_RESULT, buf, sizeof buf);
    if (!strstr(buf, "\"solved\":true")) return 0;
    p = strstr(buf, "\"ra_deg\":");  if (!p) return 0; *ra_deg  = atof(p + 9);
    p = strstr(buf, "\"dec_deg\":"); if (!p) return 0; *dec_deg = atof(p + 10);
    return 1;
}

/* ===========================================================================
 * ASCOM Alpaca Camera device (/api/v1/camera/0/...)
 *
 * So NINA (Alpaca-native) gets the same live-view capture the INDI CCD gives
 * Ekos. Alpaca Camera returns a PIXEL ARRAY, not a JPEG, so the frame is the
 * head's live-view JPEG decoded to grayscale by polaris-extract --gray-pgm and
 * served as a monochrome ImageArray. Same honesty as the INDI CCD: the head
 * refuses an externally-triggered shutter in astro mode, so a mode-independent
 * frame comes from live view -- solvable, for framing/EAA, not a raw light frame.
 * =========================================================================== */

/* ---- in-process live-view frame fetch -------------------------------------
 *
 * Two independent defects made every live-view path silently dead, and both had
 * to be fixed together or neither would help:
 *
 * 1. WRONG ENDPOINT. The head's camera server on :8080 implements only
 *    `?action=stream` (multipart MJPEG). There is no `?action=snapshot`; that
 *    path answers "501: not implemented and no www-folder configured". So even
 *    a working fetcher wrote a ~47-byte error page where a JPEG was expected.
 * 2. NO FETCHER. The device ships neither wget nor curl -- only /bin/busybox,
 *    with no HTTP client applet. Both halves of `wget ... || curl ...` failed,
 *    the output file was never created, and every caller reported
 *    "no live-view frame": /api/snapshot returned 502, and the Alpaca and INDI
 *    image paths had nothing to decode.
 *
 * So the HTTP is done here. Connect, GET the stream, and take the first
 * COMPLETE JPEG -- SOI through EOI -- then close. Requiring the terminator is
 * what stops the half-rendered frames a truncated read produces: top of the
 * image fine, garbage below. Finding that terminator correctly matters as much:
 * see jpeg_frame_end() for why a plain FF D9 search is not good enough.
 *
 * Bounded by SO_RCVTIMEO. This is a single-threaded select() server, so a
 * stalled camera must not be able to wedge it; on timeout we return 0 and the
 * caller serves its usual "no frame" response. */
#define LV_MAX_FRAME (6 * 1024 * 1024)

/* Find the end of the JPEG that starts at `start` (its SOI). Returns the offset
 * just past EOI, 0 if more bytes are still needed, or -1 if the marker stream is
 * corrupt. Walks segments rather than searching for FF D9.
 *
 * A naive FF D9 search is wrong here, and wrong in exactly the way this whole
 * path exists to fix. A JPEG routinely carries an EXIF APP1 segment containing a
 * complete embedded thumbnail -- its own SOI and its own EOI. Scanning for the
 * first FF D9 after the real SOI stops at the THUMBNAIL's terminator, so we would
 * write a few KB of thumbnail and hand the client a frame whose top decodes and
 * whose rest is garbage. Walking markers skips those segments intact.
 *
 * A second SOI outside a length-bearing segment abandons the incomplete
 * candidate. Update the caller's offset too, including on fragmented input. */
static long jpeg_frame_end(const unsigned char *buf, size_t n, long *start) {
    size_t p = (size_t)*start + 2;
    while (p + 1 < n) {
        if (buf[p] != 0xFF) return -1;
        while (p + 1 < n && buf[p + 1] == 0xFF) p++;
        if (p + 1 >= n) return 0;
        unsigned char m = buf[p + 1];
        if (m == 0xD9) return (long)(p + 2);
        if (m == 0xD8) { *start = (long)p; p += 2; continue; }
        if (m == 0x01 || (m >= 0xD0 && m <= 0xD7)) { p += 2; continue; }
        if (p + 3 >= n) return 0;
        size_t len = ((size_t)buf[p + 2] << 8) | buf[p + 3];
        if (len < 2) return -1;
        p += 2 + len;
        if (m == 0xDA) {
            /* Skip the scan header, then only entropy bytes, stuffed FF
             * and restart markers. Resume marker parsing for subsequent
             * scans, metadata, EOI or a replacement frame. */
            while (p + 1 < n) {
                if (buf[p] != 0xFF) { p++; continue; }
                unsigned char next = buf[p + 1];
                if (next == 0 || (next >= 0xD0 && next <= 0xD7)) p += 2;
                else if (next == 0xFF) p++;
                else break;
            }
        }
    }
    return 0;
}

static long liveview_grab(const char *path, int timeout_ms) {
    int s; struct sockaddr_in sa; struct timeval tv;
    char req[320]; unsigned char *buf; size_t cap = 256 * 1024, n = 0;
    size_t scan_hdr = 0, i;
    ssize_t got; long jpg_start = -1, jpg_end = -1, sz = 0; FILE *f;

    s = socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) return 0;
    tv.tv_sec = timeout_ms / 1000; tv.tv_usec = (timeout_ms % 1000) * 1000;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);

    memset(&sa, 0, sizeof sa);
    sa.sin_family = AF_INET;
    sa.sin_port = htons(g_mjpeg_port);
    if (inet_pton(AF_INET, g_mount_host, &sa.sin_addr) != 1) {
        struct hostent *he = gethostbyname(g_mount_host);
        if (!he || he->h_addrtype != AF_INET || !he->h_addr_list[0]) { close(s); return 0; }
        memcpy(&sa.sin_addr, he->h_addr_list[0], sizeof sa.sin_addr);
    }
    if (connect(s, (struct sockaddr *)&sa, sizeof sa) < 0) { close(s); return 0; }

    snprintf(req, sizeof req,
             "GET /?action=stream HTTP/1.0\r\nHost: %s:%d\r\n"
             "User-Agent: polaris-httpd\r\nAccept: */*\r\nConnection: close\r\n\r\n",
             g_mount_host, g_mjpeg_port);
    send_all(s, req, strlen(req));

    buf = malloc(cap);
    if (!buf) { close(s); return 0; }
    while (1) {
        got = recv(s, buf + n, cap - n, 0);
        if (got > 0) n += (size_t)got;

        /* Parse what we hold BEFORE deciding the stream is over. A small MJPEG
         * frame routinely arrives in one recv(); if we broke out on the next
         * read's timeout first, we would discard a perfectly good complete frame
         * and answer "no live-view frame" forever. */
        if (jpg_start < 0) {
            for (i = scan_hdr; i + 2 < n; i++)
                if (buf[i] == 0xFF && buf[i+1] == 0xD8 && buf[i+2] == 0xFF) {
                    jpg_start = (long)i; break;
                }
            if (jpg_start < 0) scan_hdr = (n > 2) ? n - 2 : 0;
        }
        if (jpg_start >= 0) {
            long e = jpeg_frame_end(buf, n, &jpg_start);
            if (e > 0) { jpg_end = e; break; }
            if (e < 0) { jpg_start = -1; break; }   /* corrupt: serve no frame */
        }

        if (got <= 0) break;   /* stream ended/closed and the frame is not complete */

        if (n == cap) {
            size_t nc = cap * 2;
            unsigned char *nb;
            if (nc > LV_MAX_FRAME) nc = LV_MAX_FRAME;
            if (nc == cap) { jpg_start = -1; break; }   /* frame larger than cap */
            nb = realloc(buf, nc);
            if (!nb) break;
            buf = nb; cap = nc;
        }
    }
    close(s);

    if (jpg_start >= 0 && jpg_end > jpg_start) {
        /* Write to a sibling temp file and rename it into place. serve_snapshot()
         * can now have a background grab running while another request is reading
         * the frame, so a direct fopen(path, "wb") would let a reader see a
         * truncated file -- a JPEG with an SOI and no EOI decodes as a half image,
         * which is the "top of the frame decodes, rest is grey" symptom this file
         * already documents at :973. rename() is atomic within a filesystem, so a
         * reader sees either the old complete frame or the new complete frame. */
        char tmp[PATH_MAX + 8];
        sz = jpg_end - jpg_start;
        if (snprintf(tmp, sizeof tmp, "%s.tmp", path) >= (int)sizeof tmp) { sz = 0; }
        else {
            f = fopen(tmp, "wb");
            if (!f) sz = 0;
            else {
                if (fwrite(buf + jpg_start, 1, (size_t)sz, f) != (size_t)sz) sz = 0;
                if (fclose(f) != 0) sz = 0;
                if (sz > 0 && rename(tmp, path) != 0) sz = 0;
                if (sz == 0) unlink(tmp);      /* never leave a partial frame behind */
            }
        }
    }
    free(buf);
    return sz;
}


/* Same-origin proxy of a single live-view frame.
 *
 * The live MJPEG at :8080 is a DIFFERENT ORIGIN from this server, so a <canvas>
 * that draws the stream <img> is tainted and getImageData() throws -- which is
 * exactly what the histogram and focus-peaking overlays need. Fetching one frame
 * here and serving it from our own origin makes those client-side analyses legal.
 *
 * This is deliberately ONE frame, not the stream: pumping the continuous MJPEG
 * through this single-threaded select() server would wedge it. The frame is
 * cached to whole-second granularity so an overlay polling at a couple of fps
 * opens at most one upstream connection per second and never starves the jog
 * loop. */
static time_t g_snap_fail_t = 0;  /* second of the last FAILED attempt */

/* How old a frame may be and still be served without re-grabbing, and how long
 * to wait after a failure before trying again. Both are derived from the source's
 * frame cadence, which has been measured twice and disagrees:
 *
 *   192.168.68.25, K-1 II: first frame ~5.25 s after the stream opens, then gaps
 *     of 10.69/10.30/10.05/10.28 s  -> ~10.3 s
 *   192.168.0.1,  K-1 II (astro-v128 + this build), preview held open on code 291,
 *     polling /api/snapshot every 1 s for 90 s and hashing each 200 body: content
 *     changed 6 times, gaps 15.12/15.11/15.12/14.13/15.14 s -> ~15.1 s
 *
 * The second is the one that matters here because it measures what a poller is
 * actually DELIVERED, not how fast pgphoto produces: pgphoto gates rapid fetches
 * (a second request inside ~2 s returns 403), so delivered cadence is longer than
 * production cadence. The overlay in app.js polls once a second regardless, so it
 * asks for frames fifteen times faster than the source can produce them.
 *
 * That mismatch is #370. polaris-httpd is a single-threaded select() server and
 * liveview_grab() blocks that one thread for its whole timeout, so with a 6000 ms
 * budget against a cadence longer than that the grab usually expires without a frame
 * and every other request queues behind it: /api/state measured 22 ms alone and 5.74 s
 * while a snapshot was in flight -- a 260x degradation.
 *
 * Serving a frame that is already fresh enough costs one stat() and one read
 * instead of a blocking recv(), so the accept thread stays free. The window has
 * to be at least one full DELIVERED cadence or it defeats itself: it closes before
 * the next frame lands, and every poll in that dead interval is refused. That was
 * happening at 12 s against a 15.1 s cadence -- measured on the device, 23 of 90
 * polls answered 502 with fresh_sec=12, versus 6 of 75 with fresh_sec=18. Hence 18.
 * The failure backoff matters just as much: without it, a head with no camera
 * attached re-grabs on every poll and the thread is never free (#368's original
 * symptom was a 6.3 s response to *every* request). */
static int g_snap_fresh_sec = 18;
/* Minimum gap between grab ATTEMPTS while grabs are failing.
 *
 * It used to be 5 s, which was right when every attempt blocked the accept thread for
 * the full SO_RCVTIMEO. Attempts are now free -- they run in a child -- and 5 s of
 * silence after one failure cost real availability: measured on the device with the first
 * version of this fix, a failed child grab plus that backoff produced an 11 s run of
 * 502s while the cached frame sat expired. pgphoto's grabs are intermittent (~1 in 2 on
 * this build), so a failure is routine rather than exceptional and the next attempt has
 * to come quickly. 2 s keeps at most one child alive and stops a head with no camera
 * attached from forking per poll. */
static int g_snap_retry_sec = 2;
/* How long a caller that asked for a NEWER frame (/api/snapshot?need_after=) should
 * wait before polling again. Declared up here because snap_limits() reads its env
 * override, and that runs before the snapshot handler.
 *
 * The source cannot produce a frame faster than its cadence (~15.1 s delivered on
 * the K-1 II at 192.168.0.1; ~10.3 s gaps were recorded earlier at 192.168.68.25), so
 * a tight retry loop only burns connections against pgphoto's own loader gate -- which
 * is what made grabs succeed LESS often when the refresh-ahead knob was tuned: kicking
 * an attempt on every poll served 22/45 against 31/45 at a 9 s lead.
 * 1 s is a compromise: responsive enough that a caller waiting on a fresh frame gets it
 * within a few hundred ms of it landing, slow enough not to hammer the loader. */
#define SNAP_RETRY_HINT_MS 1000
static int g_snap_retry_hint_ms = SNAP_RETRY_HINT_MS;
/* Start a background refresh this long BEFORE the cached frame goes stale, so a newer
 * one is already on disk when the window closes.
 *
 * Without it there is a dead gap. Measured on the device with the first version of this
 * fix (fresh=1 for the test, first-frame latency ~5.25 s): 200, 200, then eight consecutive 502
 * for ~8 s, then 200 again. The window expired, the poll was answered immediately with
 * "no live-view frame" because nothing newer existed yet, and the child needed another
 * ~5 s to fetch one -- so every poll in that interval was refused. Pre-fix the same poll
 * blocked for up to 6 s and usually came back WITH the frame. Answering faster is only a
 * win if the answer is still a frame; otherwise this trades a stall for a freeze, which
 * is the complaint #368 was opened about.
 *
 * Tuning, measured on the device with a K-1 II attached (fresh=12 at the time, first-frame
 * latency ~5.25 s, pgphoto grabs succeed roughly half the time), polling /api/snapshot once
 * a second for 45 s and counting polls that were served a frame:
 *
 *   ahead=6  -> 24/45 served, longest refusal run 11 s
 *   ahead=9  -> 31/45 served, longest refusal run 3 s   <-- chosen
 *   ahead=0  -> 22/45 served, longest refusal run 16 s
 *
 * Carried forward unchanged when the window moved from 12 s to 18 s: that table was
 * measured at fresh=12 and has NOT been re-measured at 18. At 18 s the lead ahead of
 * expiry is larger than it was, so 9 s is unlikely to be worse -- but it is unverified
 * at the new window and should be re-tuned on hardware before being called optimal.
 *
 * 0 is worse, not better: kicking an attempt on every poll keeps a grab running almost
 * continuously, and pgphoto's own loader gate allows one upstream fetch per ~2 s, so the
 * extra connections contend with each other and succeed less often. 9 s leaves room for
 * roughly two attempts inside the window (one at age 9, a retry ~2 s later) without
 * competing with the source for the whole lifetime of the frame.
 *
 * The remaining gap is real and is not hidden here: when both attempts fail -- which on
 * this build happens about a quarter of the time -- the polls between expiry and the next
 * success answer 502 rather than serving an expired frame. That is deliberate. Serving a
 * frame past the window is #368, a frozen image indistinguishable from a live one, and
 * the age header exists so a client can say "this is N seconds old" instead of the server
 * quietly lying about it.
 */
static int g_snap_refresh_ahead_sec = 9;

/* Persistent-reader knobs live here with the rest of the snapshot policy because
 * snap_limits() reads their environment overrides, and it runs before any request
 * is served. */
#define SNAP_STREAM_IDLE_DEFAULT 30
static int g_snap_stream_idle_sec = SNAP_STREAM_IDLE_DEFAULT;
/* Default ON, proven on hardware 2026-12-11. Measured on 192.168.0.1 with a K-1 II
 * (healthy session, live view held on): 60 polls over 61 s produced ZERO stream opens
 * above baseline and 19 frames written through one held connection, against 5 opens for
 * the installed v129 build under the identical pattern. See
 * docs/evidence/v129-liveview-stream-ondevice-20261210.md.
 *
 * It was previously shipped OFF because against a wedged/full-card session it delivered
 * zero frames while the one-shot path served them. That failure was the camera session,
 * not the reader: the source answers headers + first boundary (335 bytes) immediately and
 * then waits for the body to produce a frame (~5.3 s cadence), so a reader against a body
 * that is not producing looks exactly like a broken reader. POLARIS_SNAP_STREAM=0 remains
 * the incident escape hatch and restores v129 behaviour exactly. */
static int g_snap_stream_mode = 1;      /* POLARIS_SNAP_STREAM=0 restores v129 */
/* How long to wait before restarting a reader that delivered nothing, in ms.
 * Doubles on each empty exit up to the cap. See snap_stream_note_exit() for why a
 * fixed interval here made churn WORSE than the path this replaces. */
#define SNAP_STREAM_BACKOFF_MAX_MS 30000
static long long g_snap_stream_backoff_ms = 0;   /* 0 = not yet initialised */
/* The reader's OWN failure clock. It must not be g_snap_fail_t: that one also gates
 * snap_start_background(), so a reader that cannot connect was suppressing the fallback
 * grab as well -- nothing fetched at all, and /api/snapshot answered 502 indefinitely.
 * Measured on 192.168.0.1: the candidate delivered zero frames across 45 s while the
 * installed build served 60/60 polls from the same camera in the same minute. */
static time_t g_snap_stream_fail_t = 0;

/* A grab that is running in a child process, so the accept thread never waits on it.
 *
 * Measured on 192.168.0.1 with a K-1 II attached (astro-v128), with each probe issued
 * from its own thread so nothing queued behind another of my own requests: while one
 * /api/snapshot grab was in flight, /api/state took 6141 ms, /api/version 6141 ms,
 * /api/media/list 6141 ms and POST /api/link/send 6140 ms. That last one is the
 * important number -- /api/link/send is how every order leaves this process, including
 * shutter release (264) and AF/MF drive (262), so a single overlay image polling once a
 * second can delay a shutter press by the whole 6 s SO_RCVTIMEO. The #370 fix removed
 * the *redundant* grabs; it could not remove the ones that genuinely have to happen,
 * and those still block every order behind them.
 *
 * So: refresh in a child, answer immediately from whatever is on disk. The frame is at
 * most one source cadence old either way -- measured distinct-frame gaps on this build
 * are 5.25/5.24/5.46/4.85 s -- and the age header already tells the client how old it
 * is, which is the contract #368 established. */
static pid_t g_snap_bg_pid = 0;
static time_t g_snap_bg_start = 0;

/* Record the outcome of a finished background grab and clear the slot.
 *
 * Shared with the accept loop's catch-all reap below. That loop collects children with
 * waitpid(-1), so it can take this one before snap_reap() sees it; if the status is not
 * recorded there, g_snap_fail_t never advances and a head with no camera attached forks
 * a fresh child on every poll -- the rate-limiting hole the retry interval exists to
 * close. The comment at :5950 documents this exact trap for the slew child.
 *
 * A child killed mid-write also leaves its half-written sibling temp file behind:
 * liveview_grab() unlinks it on a write failure it can observe, but SIGKILL gives it no
 * chance to. Harmless in the normal case -- the next grab truncates and renames the same
 * path -- but it accumulates wherever the watchdog fires repeatedly, and a stale .tmp
 * beside the frame misleads whoever reads /tmp next. */
static void snap_note_exit(int st) {
    time_t now = time(NULL);
    if (WIFEXITED(st) && WEXITSTATUS(st) == 0) g_snap_fail_t = 0;
    else {
        g_snap_fail_t = now;      /* failed, killed by the watchdog, or signalled */
        if (!WIFEXITED(st)) {
            char tmp[PATH_MAX + 8];
            if (snprintf(tmp, sizeof tmp, "%s.tmp", g_snap_jpg) < (int)sizeof tmp)
                unlink(tmp);
        }
    }
    g_snap_bg_pid = 0;
    g_snap_bg_start = 0;
}

/* Collect a finished background grab. Called from the accept loop, not only from
 * serve_snapshot(): SIGCHLD is deliberately not SIG_IGN here (see the note in main()),
 * so an unreaped child becomes a zombie, and a server that is never polled would
 * accumulate one per expired freshness window forever. waitpid(WNOHANG) costs nothing
 * when there is no child. */
static void snap_reap(void) {
    if (g_snap_bg_pid <= 0) return;
    int st = 0;
    pid_t r = waitpid(g_snap_bg_pid, &st, WNOHANG);
    if (r == g_snap_bg_pid) snap_note_exit(st);
    else if (r < 0) {                /* ECHILD: reaped by the catch-all loop below */
        g_snap_bg_pid = 0;
        g_snap_bg_start = 0;
    }
}

/* How long a background grab may run before it is killed. liveview_grab() sets
 * SO_RCVTIMEO/SO_SNDTIMEO, which bound recv() and send() but NOT connect(): a mount
 * host that silently drops SYNs leaves connect() in TCP SYN retries for minutes. In
 * the foreground that would have been a 6 s stall anyway; in a child it becomes a
 * permanent one, because g_snap_bg_pid stays non-zero and no new grab is ever started.
 * The watchdog is therefore load-bearing, not hygiene -- without it one wedged connect
 * stops live view refreshing until the head reboots. */
#define SNAP_BG_MAX_MS_DEFAULT 15000
static int g_snap_bg_max_ms = SNAP_BG_MAX_MS_DEFAULT;

/* Defined below with the other knobs; needed here so the watchdog bound can be
 * overridden by POLARIS_SNAP_BG_MAX_MS. Without this forward declaration the call
 * is an implicit declaration, which then collides with the static definition. */
static void snap_limits(void);

static void snap_start_background(void) {
    pid_t pid;
    snap_limits();
    snap_reap();
    if (g_snap_bg_pid > 0) {
        long long ran = (long long)(time(NULL) - g_snap_bg_start) * 1000LL;
        if (ran < g_snap_bg_max_ms) return;       /* one refresh at a time */
        kill(g_snap_bg_pid, SIGKILL);             /* wedged: stop it and retry */
        waitpid(g_snap_bg_pid, NULL, 0);
        g_snap_bg_pid = 0;
        g_snap_bg_start = 0;
    }
    /* Rate limit between FAILED attempts. This is the POLARIS_SNAP_RETRY_SEC knob; it
     * used to be enforced by serve_snapshot() refusing to ask at all, which also refused
     * the user their frame. Limiting attempts here instead keeps the head from being
     * hammered while every poll still kicks a refresh when one is allowed. */
    if (g_snap_fail_t != 0 &&
        (long long)(time(NULL) - g_snap_fail_t) * 1000LL < (long long)g_snap_retry_sec * 1000LL)
        return;
    pid = fork();
    if (pid < 0) return;                           /* out of processes: this poll 502s */
    if (pid == 0) {
        int i;
        /* CLOSE EVERYTHING ABOVE STDERR, including the client socket we were called
         * with. fork() hands the child a copy of the accepted connection, so if it is
         * left open the parent's response is written but the socket never reaches EOF
         * and the browser hangs on a request that was already answered -- the exact
         * bug documented at :543 for long-lived jobs. The listening sockets would be
         * inherited too, which keeps them alive across a restart. */
        for (i = 3; i < 1024; i++) close(i);
        { int d = open("/dev/null", O_RDWR);
          if (d >= 0) { dup2(d, 0); dup2(d, 1); dup2(d, 2); if (d > 2) close(d); } }
        /* _exit, not exit: exit() would run the parent's atexit handlers and flush
         * buffers the child inherited but does not own. */
        _exit(liveview_grab(g_snap_jpg, 6000) > 0 ? 0 : 1);
    }
    g_snap_bg_pid = pid;
    g_snap_bg_start = time(NULL);
}

static void snap_limits(void) {
    static int done = 0;
    if (done) return;
    done = 1;
    { const char *e = getenv("POLARIS_SNAP_FRESH_SEC");
      if (e && *e) { int v = atoi(e); if (v > 0) g_snap_fresh_sec = v; } }
    { const char *e = getenv("POLARIS_SNAP_RETRY_SEC");
      if (e && *e) { int v = atoi(e); if (v >= 0) g_snap_retry_sec = v; } }
    { const char *e = getenv("POLARIS_SNAP_BG_MAX_MS");
      if (e && *e) { int v = atoi(e); if (v > 0) g_snap_bg_max_ms = v; } }
    { const char *e = getenv("POLARIS_SNAP_REFRESH_AHEAD_SEC");
      if (e && *e) { int v = atoi(e); if (v >= 0) g_snap_refresh_ahead_sec = v; } }
    { const char *e = getenv("POLARIS_SNAP_RETRY_HINT_MS");
      if (e && *e) { int v = atoi(e); if (v > 0) g_snap_retry_hint_ms = v; } }
    { const char *e = getenv("POLARIS_SNAP_STREAM");
      if (e && *e) g_snap_stream_mode = (atoi(e) != 0); }
    { const char *e = getenv("POLARIS_SNAP_STREAM_IDLE_SEC");
      if (e && *e) { int v = atoi(e); if (v >= 1) g_snap_stream_idle_sec = v; } }
    /* Refreshing ahead of a window that has already closed is meaningless, and with
     * ahead >= fresh every cached serve would fork a child. Clamp rather than trust the
     * combination: a site.conf with FRESH_SEC=2 and no AHEAD override must not turn into
     * a fork-per-poll loop. */
    if (g_snap_refresh_ahead_sec >= g_snap_fresh_sec)
        g_snap_refresh_ahead_sec = g_snap_fresh_sec > 0 ? g_snap_fresh_sec - 1 : 0;
}

/* mtime of the cached frame, or 0 if there is no usable one. */
static time_t snap_frame_age(time_t now) {
    struct stat st;
    if (stat(g_snap_jpg, &st) != 0) return -1;
    if (st.st_size <= 0) return -1;
    return now - st.st_mtime;
}

/* The cached frame's mtime in whole milliseconds since the epoch, or -1.
 *
 * Sub-second, deliberately. Two reasons, both measured:
 *
 *   * Whole-second mtimes truncate DOWN, so snap_frame_age() reports a frame as
 *     younger than it is -- by up to 999 ms. Against a delivered cadence of ~15.1 s
 *     and a refresh-ahead trigger of 9 s, that late report is a late trigger.
 *   * The AF sweep needs to tell two frames apart, not two SECONDS apart. The K-1 II
 *     delivers one frame every ~15.1 s; whole-second granularity plus the freshness
 *     window means a sweep polling once a second sees the same frame for fifteen
 *     polls and cannot ask for a newer one at all.
 *
 * st_mtim is a glibc extension; this file defines _GNU_SOURCE and both targets
 * that build it (host gcc and arm-linux-gnueabi-gcc) are glibc. The device clock
 * is wrong by hours, which does not matter here: the value is only ever compared
 * against itself, echoed back by a client, or subtracted from time(NULL).
 */
static long long snap_frame_mtime_ms(void) {
    struct stat st;
    if (stat(g_snap_jpg, &st) != 0) return -1;
    if (st.st_size <= 0) return -1;
    return (long long)st.st_mtime * 1000LL + (long long)(st.st_mtim.tv_nsec / 1000000);
}

/* Age in milliseconds, for the same reason. */
static long long snap_frame_age_ms(time_t now) {
    long long m = snap_frame_mtime_ms();
    if (m < 0) return -1;
    return (long long)now * 1000LL - m;
}

/* Answer one live-view frame.
 *
 * `qs` is the request query string, and it carries one optional contract that
 * exists for autofocus: need_after=<ms>. The caller passes back the
 * X-Polaris-Frame-Mtime-Ms of the frame it already has, and the server answers
 * with a frame strictly newer than that or refuses -- never blocking.
 *
 * Why this is load-bearing for AF rather than a nicety: autofocus.sh steps the
 * focuser (opcode 311), sleeps AF_SETTLE (0.8 s default) and then GETs
 * /api/snapshot. Against a ~15.1 s delivered cadence, that poll is served the frame
 * that was fetched BEFORE the nudge landed. The
 * sweep scores a frame of the previous focus position, records it against the
 * current step, and its V-curve is noise -- the peak it settles on is wherever
 * the stale frames happened to score highest. There is no way for the caller to
 * know: every response is 200 with an image.
 *
 * need_after makes "give me a frame from after this moment" expressible. It is
 * answered from disk, so it costs the accept thread nothing; when no newer frame
 * exists yet the reply is 503 plus a retry hint, and the caller polls. That is
 * the same non-blocking rule the rest of this file now follows -- a snapshot
 * poll must never delay a shutter release (264) or an AF/MF drive (262).
 */
/* ---- persistent live-view stream reader ------------------------------------
 *
 * WHY THIS EXISTS (measured, not assumed).
 *
 * liveview_grab() opens the MJPEG stream, takes ONE frame and closes. The source
 * is MJPG-Streamer/0.2 serving multipart/x-mixed-replace on :8080, which is a
 * CONTINUOUS broadcast -- so taking one frame and hanging up, then reconnecting
 * for the next, is the expensive way to read a stream that never stops.
 *
 * Measured on 192.168.0.1 with a K-1 II attached (astro-v129), sampling :8080 at
 * 4 Hz while /api/snapshot was polled once per second: a full TCP open/close
 * cycle every ~7-9 s (conns 0->2->4->0, a grab child appearing and exiting with
 * each). On the K-1 II each stream open puts the body into live view and each
 * close takes it out, which the user sees as the camera screen flashing PCP and
 * back to the menu -- reported verbatim as "clearly connecting and disconnecting".
 * The 70 s soak that ran alongside it showed the body never left the USB bus
 * (cam=0183 at every sample) and pgphoto's pid never changed, so this is live-view
 * mode toggling on the body, not a link fault.
 *
 * An A/B with POLARIS_SNAP_REFRESH_AHEAD_SEC=0 did NOT reduce the churn -- same
 * ~7 s cadence -- which is why the fix here is the connection pattern rather than
 * the fetch schedule. See docs/evidence/v129-liveview-churn-k1ii-20261209.md.
 *
 * WHY A CHILD, AND WHY ONE CONNECTION IS SAFE TO HOLD.
 *
 * MJPG-Streamer broadcasts: three clients connected concurrently for 16 s each
 * received 3 complete frames apiece (76718/75270/75270 bytes, SOI==EOI in all
 * three). Holding a stream open therefore does not starve the Alpaca or INDI
 * capture paths, which still call liveview_grab() directly.
 *
 * It runs as a child because polaris-httpd is a single-threaded select() server:
 * recv() on a stream that delivers every ~5 s would otherwise hold the accept
 * thread for seconds at a time and delay shutter release (264) and AF/MF drive
 * (262) -- the exact defect #370 was raised for. The parent supervises it from
 * the accept loop, which wakes at most every 250 ms even with no traffic, so no
 * extra fd is needed to notice a dead reader.
 *
 * LIFETIME. The reader exists only while someone is actually looking. It starts
 * on demand and exits after POLARIS_SNAP_STREAM_IDLE_SEC without a poll, so the
 * camera returns to the menu when live view is not in use instead of sitting in
 * PCP forever. That keeps the fix from trading "flashing" for "permanently in
 * live view", which would be its own surprise. */
static pid_t g_snap_stream_pid = 0;
static time_t g_snap_stream_start = 0;
static time_t g_snap_last_poll_t = 0;   /* last /api/snapshot[_meta] request */
/* Churn is now a first-class metric, not something to rediscover over SSH.
 * stream_opens is the number the PCP-flashing complaint turned on: one per
 * second or so means the bug is back. frames_written lets a reader tell "the
 * stream is open but the body is not producing" from "no one asked for frames". */
static unsigned long g_snap_stream_opens = 0;
static unsigned long g_snap_frames_written = 0;
/* When the reader last delivered a frame, in seconds. File-scope (not a function
 * static) because snap_refresh_now() needs it too: it decides whether the reader is
 * actually feeding us, which is not the same question as whether a reader process
 * exists. Measured on 192.168.0.1: a reader can be alive, connected and writing
 * nothing for minutes while the one-shot path serves frames -- suppressing the fallback
 * on process existence alone turned that into a total outage. */
static time_t g_snap_stream_last_frame_t = 0;
/* Frames the READER itself delivered, in memory shared with the child.
 *
 * A plain global cannot carry this across fork(): the child gets a copy and it is
 * gone when the child exits, so an increment there is invisible to the parent. The
 * parent could instead watch the frame file's mtime, but that cannot tell a reader
 * delivery from anyone else touching the file -- a test (or an operator) doing
 * utime() on the cache would look exactly like a healthy stream and silence the
 * watchdog forever. MAP_SHARED gives one honest number owned by the child. */
static volatile unsigned long *g_snap_stream_frames = NULL;
/* Write [buf+start, buf+end) to `path` atomically. Same sibling-temp-and-rename
 * discipline as liveview_grab(): a reader can be served the file while this child
 * is mid-write, and a JPEG with an SOI and no EOI decodes as half an image. */
static long stream_write_frame(const unsigned char *buf, long start, long end,
                               const char *path) {
    char tmp[PATH_MAX + 8];
    long sz = end - start;
    FILE *f;
    if (sz <= 0) return 0;
    if (snprintf(tmp, sizeof tmp, "%s.tmp", path) >= (int)sizeof tmp) return 0;
    f = fopen(tmp, "wb");
    if (!f) return 0;
    if (fwrite(buf + start, 1, (size_t)sz, f) != (size_t)sz) sz = 0;
    if (fclose(f) != 0) sz = 0;
    if (sz > 0 && rename(tmp, path) != 0) sz = 0;
    if (sz == 0) unlink(tmp);           /* never leave a partial frame behind */
    return sz;
}

/* Child body: hold one stream open and write every complete frame until the
 * reader is no longer wanted. Returns frames written (the exit status).
 *
 * The buffer is compacted after each frame rather than rescanned from offset 0,
 * so a long-lived connection does not grow the scan cost quadratically; and it
 * keeps at most one frame's worth of bytes, because a stalled EOI must not be
 * able to grow this child into the whole broadcast. */
static long liveview_stream_loop(const char *path) {
    int s; struct sockaddr_in sa; struct timeval tv;
    char req[320]; unsigned char *buf; size_t cap = 256 * 1024, n = 0;
    size_t scan_hdr = 0, i;
    ssize_t got; long jpg_start = -1; long written = 0; time_t last_frame;

    s = socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) return 0;
    /* Bound connect() too. SO_RCVTIMEO covers recv() only, and a mount host that
     * drops SYNs would otherwise leave this child in TCP retries for minutes while
     * the parent believes a reader is alive. */
    tv.tv_sec = 8; tv.tv_usec = 0;
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    tv.tv_sec = 20; tv.tv_usec = 0;     /* > one ~15 s cadence, so a slow body is
                                           not mistaken for a dead stream */
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);

    memset(&sa, 0, sizeof sa);
    sa.sin_family = AF_INET;
    sa.sin_port = htons(g_mjpeg_port);
    if (inet_pton(AF_INET, g_mount_host, &sa.sin_addr) != 1) {
        struct hostent *he = gethostbyname(g_mount_host);
        if (!he || he->h_addrtype != AF_INET || !he->h_addr_list[0]) { close(s); return 0; }
        memcpy(&sa.sin_addr, he->h_addr_list[0], sizeof sa.sin_addr);
    }
    if (connect(s, (struct sockaddr *)&sa, sizeof sa) < 0) { close(s); return 0; }

    /* No Connection: close semantics wanted here -- we keep reading until WE hang
     * up. MJPG-Streamer/0.2 answers HTTP/1.0 regardless, so the request is the
     * same one liveview_grab() sends; only what happens after it differs. */
    snprintf(req, sizeof req,
             "GET /?action=stream HTTP/1.0\r\nHost: %s:%d\r\n"
             "User-Agent: polaris-httpd\r\nAccept: */*\r\n\r\n",
             g_mount_host, g_mjpeg_port);
    send_all(s, req, strlen(req));

    buf = malloc(cap);
    if (!buf) { close(s); return 0; }
    last_frame = time(NULL);

    while (1) {
        /* Stop when nobody has asked for a frame recently. The parent also kills
         * this child, but doing it here means the camera leaves live view on the
         * reader's own terms rather than on a SIGKILL mid-frame. */
        /* No poll-based exit here. fork() copies g_snap_last_poll_t, so the child's
         * copy is frozen at fork time and any idle test against it would quit ~idle
         * seconds after starting regardless of whether clients are still polling.
         * Idle shutdown is therefore the parent's job -- see snap_stream_supervise().
         *
         * A stream that delivers nothing at all (live view off, body asleep) must not
         * pin this child forever: exit and let the parent back off and retry. This one
         * uses the child's own clock and is sound. */
        if (time(NULL) - last_frame > (long long)g_snap_stream_idle_sec) break;

        got = recv(s, buf + n, cap - n, 0);
        if (got > 0) n += (size_t)got;

        /* Parse what we hold BEFORE deciding the stream is over -- the same ordering
         * liveview_grab() documents at :1046, and the reason this reader initially
         * delivered nothing at all. A frame routinely arrives in one recv() and the
         * source closes immediately after; breaking on got == 0 first threw away the
         * complete frame already sitting in the buffer, so every child exited having
         * written zero frames and /api/snapshot answered 502 forever. */
        /* Drain buffered frames before blocking again, including at EOF. */
        for (;;) {
            if (jpg_start < 0) {
                for (i = scan_hdr; i + 2 < n; i++)
                    if (buf[i] == 0xFF && buf[i+1] == 0xD8 && buf[i+2] == 0xFF) {
                        jpg_start = (long)i; break;
                    }
                if (jpg_start < 0) scan_hdr = (n > 2) ? n - 2 : 0;
            }
            if (jpg_start >= 0) {
                long e = jpeg_frame_end(buf, n, &jpg_start);
                if (e > 0) {
                    if (stream_write_frame(buf, jpg_start, e, path) > 0) {
                        /* Shared with the parent (see g_snap_stream_frames): this is the
                         * only truthful place to count frames, because only the child
                         * knows it parsed and wrote one. */
                        written++;
                        if (g_snap_stream_frames) (*g_snap_stream_frames)++;
                        last_frame = time(NULL);
                    }
                    /* Compact: keep only the bytes after this frame. */
                    memmove(buf, buf + e, n - (size_t)e);
                    n -= (size_t)e;
                    jpg_start = -1; scan_hdr = 0;
                    continue;
                } else if (e < 0) {
                    /* Corrupt marker stream: drop what we hold and resync on the next
                     * SOI rather than serving a half frame. */
                    n = 0; scan_hdr = 0; jpg_start = -1;
                }
            }
            break;
        }

        if (got == 0) break;             /* server hung up; anything usable is parsed */
        if (got < 0 && errno != EINTR) break;   /* timeout or error, same reason */

        if (n == cap) {
            size_t nc = cap * 2;
            unsigned char *nb;
            if (nc > LV_MAX_FRAME) nc = LV_MAX_FRAME;
            if (nc == cap) {             /* one frame bigger than the cap: drop it */
                n = 0; scan_hdr = 0; jpg_start = -1;
            } else {
                nb = realloc(buf, nc);
                if (!nb) break;
                buf = nb; cap = nc;
            }
        }
    }
    close(s);
    free(buf);
    return written;
}

/* Record a finished reader and clear the slot.
 *
 * BACKOFF IS THE POINT HERE, not a detail. Measured on 192.168.0.1 with a K-1 II: when
 * live view is OFF the source answers the GET with its 200 header and nothing else, then
 * closes (280 bytes, no SOI). A reader that produced no frame exits non-zero, and with
 * only g_snap_retry_sec (2 s) between attempts it reconnects ~30 times a minute -- WORSE
 * churn than the one-shot path it replaced, which is gated by the 18 s freshness window
 * and opens ~4 times a minute. That is the opposite of what this change is for, so a
 * reader that delivers nothing backs off exponentially instead of linearly.
 *
 * A SIGTERM from snap_stream_supervise() is an orderly idle shutdown, not a fault: it
 * must not advance the backoff, or reopening the webui would wait out a penalty the
 * camera never earned. */
static void snap_stream_note_exit(int st) {
    int ok = WIFEXITED(st) && WEXITSTATUS(st) > 0;
    int orderly = WIFSIGNALED(st) && WTERMSIG(st) == SIGTERM;
    time_t now = time(NULL);

    if (ok || orderly) {
        g_snap_stream_fail_t = 0;
        g_snap_stream_backoff_ms = (long long)g_snap_retry_sec * 1000LL;
    } else {
        g_snap_stream_fail_t = now;
        /* Double, floor at the retry interval, cap at SNAP_STREAM_BACKOFF_MAX_MS. The cap
         * keeps a head with no camera attached -- a permanently empty stream -- polling at
         * most once every 30 s rather than hammering pgphoto forever. */
        g_snap_stream_backoff_ms *= 2;
        if (g_snap_stream_backoff_ms < (long long)g_snap_retry_sec * 1000LL)
            g_snap_stream_backoff_ms = (long long)g_snap_retry_sec * 1000LL;
        if (g_snap_stream_backoff_ms > SNAP_STREAM_BACKOFF_MAX_MS)
            g_snap_stream_backoff_ms = SNAP_STREAM_BACKOFF_MAX_MS;
    }
    g_snap_stream_pid = 0;
    g_snap_stream_start = 0;
}

/* Collect a finished reader. Called from the accept loop alongside snap_reap(). */
static void snap_stream_reap(void) {
    if (g_snap_stream_pid <= 0) return;
    int st = 0;
    pid_t r = waitpid(g_snap_stream_pid, &st, WNOHANG);
    if (r == g_snap_stream_pid) snap_stream_note_exit(st);
    else if (r < 0) { g_snap_stream_pid = 0; g_snap_stream_start = 0; }
}

/* Start the persistent reader if one is not already running.
 *
 * Demand-gated: it starts on a poll, never on its own, so a head whose webui has
 * been closed for an hour holds no stream and the body is not in live view.
 * Restarts are gated by g_snap_stream_backoff_ms on g_snap_stream_fail_t -- the
 * reader's own clock -- so a missing camera costs one reconnect per backoff interval
 * rather than one per accept-loop tick, and while that backoff is running
 * snap_refresh_now() falls through to the v129 one-shot grab. The two clocks must
 * stay separate: sharing g_snap_fail_t meant a failing reader also suppressed the
 * fallback, leaving /api/snapshot on 502 with nothing even attempting to fetch. */
static void snap_stream_start(void) {
    pid_t pid;
    snap_limits();
    if (!g_snap_stream_mode) return;
    snap_stream_reap();
    if (g_snap_stream_pid > 0) return;
    /* First use: seed from the configured retry interval, which snap_limits() may
     * have overridden from the environment. */
    if (g_snap_stream_backoff_ms <= 0)
        g_snap_stream_backoff_ms = (long long)g_snap_retry_sec * 1000LL;
    /* Gate on the ADAPTIVE backoff, not the fixed interval. A body with live view off
     * answers headers-only and closes immediately, so a reader exits empty in well
     * under a second; at a flat 2 s that is ~30 stream opens a minute, which is more
     * PCP flashing than the one-shot path this replaces, not less. */
    if (g_snap_stream_fail_t != 0 &&
        (long long)(time(NULL) - g_snap_stream_fail_t) * 1000LL < g_snap_stream_backoff_ms)
        return;
    if (!g_snap_stream_frames) {
        void *m = mmap(NULL, sizeof(unsigned long), PROT_READ | PROT_WRITE,
                       MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        if (m == MAP_FAILED) g_snap_stream_frames = NULL;
        else { g_snap_stream_frames = (volatile unsigned long *)m; *g_snap_stream_frames = 0; }
    }
    pid = fork();
    if (pid < 0) return;
    if (pid == 0) {
        int i;
        /* Same fd discipline as the one-shot child: close everything above stderr,
         * including the accepted client socket, or the parent's response is written
         * but the connection never reaches EOF and the browser hangs on a request
         * that was already answered. A reader lives for minutes, so inheriting a
         * listener here would also keep it alive across a restart. */
        for (i = 3; i < 1024; i++) close(i);
        { int d = open("/dev/null", O_RDWR);
          if (d >= 0) { dup2(d, 0); dup2(d, 1); dup2(d, 2); if (d > 2) close(d); } }
        /* _exit, not exit: exit() would run the parent's atexit handlers and flush
         * buffers this child inherited but does not own. Status > 0 means "wrote at
         * least one frame", which is what clears the shared failure backoff. */
        _exit(liveview_stream_loop(g_snap_jpg) > 0 ? 1 : 0);
    }
    /* Deliberately NOT zeroed here. Zeroing on every start discarded deliveries the
     * parent had not yet sampled: a reader writes a frame, exits, and the next poll
     * reaps it and resets the counter before supervise() ever read it -- measured on
     * 192.168.0.1 as meta reporting frames_written:0 while /tmp/snap-fix.jpg was being
     * rewritten every few seconds. The buffer is allocated once and successive children
     * keep incrementing it, so the parent's monotonic comparison sees every delivery no
     * matter how often readers turn over. */
    g_snap_stream_pid = pid;
    g_snap_stream_start = time(NULL);
    g_snap_stream_opens++;
}

/* Is a healthy reader alive? The accept loop uses this to decide whether the
 * one-shot path is needed at all. */
static int snap_stream_alive(void) {
    return g_snap_stream_mode && g_snap_stream_pid > 0;
}

/* Ask for a newer frame, by the cheapest correct means.
 *
 * With a reader alive the broadcast is already being read and every frame is
 * already landing on disk, so there is nothing to fetch: opening a second
 * connection to take one frame is precisely the per-poll reconnect that caused
 * the K-1 II to flash PCP. Without one -- stream mode off, or the reader still
 * coming up under the failure backoff -- fall back to the v129 one-shot grab so
 * behaviour is unchanged when this feature is disabled.
 *
 * Every poll-triggered refresh in serve_snapshot() goes through here for exactly
 * that reason: four call sites each deciding on their own is how the reconnect
 * rate grew in the first place. */
static void snap_refresh_now(void) {
    /* Suppress the fallback ONLY while the reader is demonstrably delivering.
     *
     * Process existence is not delivery. Measured on 192.168.0.1 with a K-1 II: the
     * reader stayed alive and connected while writing zero frames, and the v129
     * one-shot path served every frame in that window. Returning early on
     * snap_stream_alive() alone therefore converts a useless reader into a total
     * /api/snapshot outage. The window is the freshness window: a reader that landed
     * a frame within it is feeding us; one that has not is not, whatever its pid says.
     *
     * This is also what makes the feature safe to leave off by default and safe to
     * turn on: worst case it degrades to exactly v129 behaviour. */
    if (snap_stream_alive() && g_snap_stream_last_frame_t != 0 &&
        (long long)(time(NULL) - g_snap_stream_last_frame_t) <= g_snap_fresh_sec)
        return;
    snap_start_background();
}

/* Parent-side supervision and accounting for the live-view frame pipeline.
 *
 * FRAMES: counted here, in the parent, by watching the cached file's mtime. A
 * child cannot report them -- fork() gives it its own copy of every counter and
 * that memory is gone when it exits -- so the only honest place to observe a
 * delivered frame is whoever is left alive afterwards. rename() is atomic, so a
 * changed mtime always means one complete frame landed, from the reader or from
 * a one-shot grab alike.
 *
 * IDLE SHUTDOWN: hang up when nobody has polled for g_snap_stream_idle_sec. This
 * must happen in the parent too -- only it sees live poll traffic, and leaving a
 * stream open forever would keep the body in live view after the webui was
 * closed, trading the reported flashing for a camera that never returns to its
 * menu.
 *
 * Called from the accept loop, which wakes at most every 250 ms even with no
 * traffic, so no timer fd is needed. */
static void snap_stream_supervise(void) {
    static unsigned long seen_frames = 0;
    time_t now;
    unsigned long delivered;

    /* Nothing to supervise and nothing to count while the feature is off, which is the
     * shipped default. This runs on every accept-loop tick -- up to four a second even
     * with no traffic -- so it must not cost a time(NULL) for a disabled feature. */
    if (!g_snap_stream_mode && g_snap_stream_pid <= 0 && !g_snap_stream_frames) return;

    now = time(NULL);
    delivered = g_snap_stream_frames ? *g_snap_stream_frames : 0;

    if (delivered > seen_frames) {
        g_snap_frames_written += delivered - seen_frames;
        seen_frames = delivered;
        g_snap_stream_last_frame_t = now;
    }

    if (g_snap_stream_pid <= 0) {
        /* No reader running. Deliberately do NOT stamp g_snap_stream_last_frame_t here:
         * that variable means "a frame actually landed", and seeding it with now made a
         * freshly started but silent reader look like it had just delivered -- which
         * suppressed the one-shot fallback for a whole freshness window. That is the
         * starvation test_silent_reader_does_not_starve_the_fallback caught. The watchdog
         * below uses g_snap_stream_start instead, which is set when a reader starts. */
        return;
    }

    /* Watchdog. SO_RCVTIMEO bounds recv() but NOT connect(): a mount host that
     * silently drops SYNs leaves connect() in TCP SYN retries for minutes. Without
     * this, g_snap_stream_pid stays non-zero forever, no reader is ever started
     * again, and live view stops refreshing until the head reboots -- the same trap
     * the one-shot path guards with POLARIS_SNAP_BG_MAX_MS (:1298). A reader is
     * meant to live for minutes, so the bound is on SILENCE, not on runtime: kill it
     * when nothing has landed for g_snap_stream_idle_sec.
     *
     * The reference point is the later of "reader started" and "last frame landed",
     * so a reader that has never delivered is judged from its start, not from a
     * timestamp seeded before it existed. */
    {
        time_t ref = g_snap_stream_start;
        if (g_snap_stream_last_frame_t > ref) ref = g_snap_stream_last_frame_t;
        if (ref != 0 && (long long)(now - ref) > g_snap_stream_idle_sec) {
            kill(g_snap_stream_pid, SIGTERM);
            return;
        }
    }

    /* Idle shutdown: nobody has polled for g_snap_stream_idle_sec. This must happen
     * in the parent -- only it sees live poll traffic -- and leaving a stream open
     * forever would keep the body in live view after the webui was closed, trading
     * the reported flashing for a camera that never returns to its menu. */
    if (g_snap_last_poll_t != 0 &&
        (long long)(now - g_snap_last_poll_t) > g_snap_stream_idle_sec)
        kill(g_snap_stream_pid, SIGTERM);
}

/* Grab a live-view JPEG and decode it to /tmp/alpaca-cam.pgm. Returns 1 on ok. */
static int alpaca_cam_capture(double dur) {
    char cmd[700], magic[4]; FILE *f; int w = 0, h = 0, mx = 0;
    /* Prefer the frame the persistent reader is already maintaining: it costs no
     * connection at all, and the broadcast means it is no older than a fresh grab
     * would have been. polaris-extract reads whatever path it is given, so there
     * is nothing to copy -- point it at the reader's file. Falls back to a
     * dedicated grab when the reader is not running (stream mode off, or nothing
     * has polled recently) or its frame is past the freshness window. */
    const char *src = "/tmp/alpaca-cam.jpg";
    if (snap_stream_alive() && g_snap_jpg[0] &&
        snap_frame_age(time(NULL)) >= 0 &&
        snap_frame_age(time(NULL)) <= g_snap_fresh_sec) {
        src = g_snap_jpg;
    } else if (liveview_grab("/tmp/alpaca-cam.jpg", 8000) <= 0) return 0;
    snprintf(cmd, sizeof cmd,
        "%s/polaris-extract --jpeg %s --downsample 1 --gray-pgm > %s 2>/dev/null",
        g_astro, src, ALPACA_CAM_PGM);
    if (system(cmd) == -1) {}
    f = fopen(ALPACA_CAM_PGM, "rb");
    if (!f) return 0;
    if (fscanf(f, "%2s %d %d %d", magic, &w, &h, &mx) != 4) { fclose(f); return 0; }
    fclose(f);
    if (strcmp(magic, "P5") || w <= 0 || h <= 0) return 0;
    g_cam_w = w; g_cam_h = h; g_cam_lastdur = dur; g_cam_ready = 1;
    return 1;
}

static void serve_snapshot(int fd, const char *qs) {
    /* Demand signal for the persistent reader: someone is looking. Recorded here
     * and in serve_snapshot_meta() so the parent knows when to hang up and let the
     * body leave live view.
     *
     * Then start the reader if one is not already running. This is the whole point
     * of the change: one connection maintained across polls replaces the open/close
     * per frame that made the K-1 II flash PCP. snap_stream_start() is non-blocking,
     * keeps at most one child, and honours the same failure backoff as the one-shot
     * path, so a head with no camera attached costs one reconnect per retry interval
     * rather than one per poll. */
    g_snap_last_poll_t = time(NULL);
    snap_stream_start();
    FILE *f; long sz; char *buf; time_t now = time(NULL);
    /* time_t, not long: on 32-bit ARM with _TIME_BITS=64 time_t is 64-bit while
     * long is 32, so a long here would silently truncate the age. e5b5d61 was
     * exactly this class of bug -- unsigned long long vs uint64_t, which differ
     * on x86-64 and coincide on ARM -- and it shipped because nothing built the
     * host target. Keep the type of the value being held equal to the type the
     * API returns. */
    time_t age;
    long long need_after = -1, mtime_ms, age_ms;
    char na[32] = "";
    snap_limits();

    /* Optional: serve only a frame strictly newer than this mtime (see above).
     * Malformed or absent means "no requirement", which is every existing caller,
     * so the overlay and the browser stream are unaffected. */
    if (qs && param(qs, "need_after", na, sizeof na)) {
        long v = 0;
        if (parse_long_strict(na, &v) && v >= 0) need_after = (long long)v;
    }

    /* Freshness is the cached file's mtime, not a timestamp we kept in memory:
     * liveview_grab() only writes the file when it has a complete SOI..EOI frame
     * (see :1004-1012) and now renames it into place, so the mtime is exactly the
     * moment a real frame landed. A failed grab leaves the previous frame there
     * untouched.
     *
     * The old code ignored the return value and opened the file regardless, so a
     * dead or absent camera answered 200 image/jpeg with a frame from hours ago.
     * Measured on 192.168.68.25 with no camera attached: /tmp/polaris-snap.jpg
     * was 7h06m old, byte-identical across requests, and every response was
     * 200 after ~6.3 s. polaris-httpd.c:890 already documents the intended
     * behaviour -- "on timeout we return 0 and the caller serves its usual 'no
     * frame' response" -- this is the caller not honouring it. The age check below
     * is what honours it now, and it holds for frames written by a background child
     * just as it did for frames written inline. */
    age = snap_frame_age(now);
    mtime_ms = snap_frame_mtime_ms();
    age_ms = snap_frame_age_ms(now);

    /* A newer frame than the caller already holds is required, and what is on
     * disk does not qualify. Kick a refresh and say when to ask again. This runs
     * BEFORE the freshness window check on purpose: the window says "this frame
     * is recent enough to serve", which is true of a frame the caller has just
     * scored and wants replaced. */
    if (need_after >= 0 && !(mtime_ms > need_after)) {
        snap_refresh_now();
        {
            char m[192];
            int n = snprintf(m, sizeof m,
                "{\"ok\":false,\"error\":\"no live-view frame newer than the one "
                "you hold\",\"retry_after_ms\":%d}", g_snap_retry_hint_ms);
            /* 503, not 502: #368's 502 means "there is no frame at all". Here a
             * frame exists and is simply the one the caller already scored, so
             * the two conditions stay distinguishable in a client's log. */
            respond(fd, 503, "application/json", m, (size_t)n);
        }
        return;
    }

    if (age >= 0 && age <= g_snap_fresh_sec) {
        /* Fresh enough: hand it over without touching the network. This is the
         * whole point -- the source cannot produce a newer frame than this yet,
         * so blocking to ask for one buys nothing and starves every other
         * endpoint for the duration.
         *
         * But start the next grab now, in the background, if we are close enough to
         * expiry that it will not land in time. The delivered cadence is ~15.1 s, so a
         * refresh begun only after the window closes leaves every poll in the following
         * ~5-15 s answering "no live-view frame" -- faster than the old 6 s stall, but still
         * a freeze to the user. Beginning it here means the newer frame is already on
         * disk when this one expires. snap_start_background() is non-blocking and keeps
         * at most one child alive, so this costs nothing on the polls that do not need it. */
        if (age >= g_snap_refresh_ahead_sec) snap_refresh_now();
    } else if (age >= 0) {
        /* A frame exists but is past the freshness window. Answer immediately --
         * serving it would be #368, a frozen image indistinguishable from a live one --
         * and make sure a refresh is running.
         *
         * Do NOT skip the attempt because a recent one failed. That backoff used to
         * protect the accept thread, which an attempt no longer touches; leaving it here
         * meant nothing was even tried for g_snap_retry_sec while there was nothing to
         * serve, and the measured result was an 11 s run of refusals. The rate limit now
         * lives inside snap_start_background(), which keeps one child alive and waits
         * g_snap_retry_sec between failed attempts. */
        snap_refresh_now();
        respond(fd, 502, "text/plain", "no live-view frame", 18);
        return;
    } else {
        /* Nothing on disk at all. Same rule: never block the accept thread. The
         * first poll after a boot answers 502 in microseconds and the child's
         * frame lands shortly after, instead of every consumer queueing behind a
         * 6 s recv() before any of them get an answer. */
        snap_refresh_now();
        respond(fd, 502, "text/plain", "no live-view frame", 18);
        return;
    }
    /* No re-check of need_after against the file we are about to read. A background
     * grab can rename a frame in between the stat above and this fopen, but
     * liveview_grab() only ever writes a COMPLETE frame it just fetched and renames it
     * into place, so whatever lands here is newer than what was stat'd -- never older.
     * A re-check would be a branch justified by a state that cannot occur. */
    f = fopen(g_snap_jpg, "rb");
    if (!f) { respond(fd, 502, "text/plain", "no live-view frame", 18); return; }
    fseek(f, 0, SEEK_END); sz = ftell(f); fseek(f, 0, SEEK_SET);
    if (sz <= 0) { fclose(f); respond(fd, 502, "text/plain", "no live-view frame", 18); return; }
    buf = malloc((size_t)sz);
    if (!buf) { fclose(f); respond(fd, 500, "text/plain", "oom", 3); return; }
    if (fread(buf, 1, (size_t)sz, f) != (size_t)sz) { free(buf); fclose(f); respond(fd, 502, "text/plain", "read", 4); return; }
    fclose(f);

    /* Tell the client how old the frame actually is. Without this a served frame
     * is indistinguishable from a live one over HTTP -- no Last-Modified, no age
     * field -- which is exactly what made #368 invisible: the overlay showed a
     * seven-hour-old image and nothing in the response said so. The overlay polls
     * once a second against a source that produces one frame every ~10.3 s, so
     * most responses legitimately carry a frame a few seconds old; the client
     * needs to be able to show that rather than silently display a freeze. */
    {
        char hdr[640];
        time_t a = snap_frame_age(time(NULL));
        /* long long + %lld rather than long + %ld: same 32-bit-ARM truncation
         * concern as above, and the format must match the promoted type. */
        long long age_s = (long long)(a < 0 ? 0 : a);
        /* The mtime is echoed so a caller can ask for "anything newer than this"
         * without owning a clock. The head's clock is wrong by hours and the
         * device running autofocus.sh has no sub-second date at all (busybox %N
         * is absent -- see polaris-align.sh:130), so a wall-clock handshake
         * between them would not work. This one needs neither side to know what
         * time it is. */
        long long mt_ms = snap_frame_mtime_ms();
        int n = snprintf(hdr, sizeof hdr,
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: image/jpeg\r\n"
            "Content-Length: %ld\r\n"
            "X-Polaris-Frame-Age-Sec: %lld\r\n"
            "X-Polaris-Frame-Age-Msec: %lld\r\n"
            "X-Polaris-Frame-Mtime-Ms: %lld\r\n"
            "Cache-Control: no-store\r\n"
            "Access-Control-Allow-Origin: *\r\n"
            "Connection: close\r\n\r\n",
            sz, age_s, (long long)(age_ms < 0 ? 0 : age_ms), mt_ms);
        send_all(fd, hdr, (size_t)n);
        send_all(fd, buf, (size_t)sz);
    }
    free(buf);
}

/* Metadata about the cached frame, WITHOUT the bytes.
 *
 * The sweep needs the frame's identity (its mtime) BEFORE it asks for the next
 * one, so make the identity directly readable: one small JSON GET, no headers to
 * parse. This matters more than it looks because the head has NO HTTP client at
 * all -- no curl, no wget, and busybox offers only nc (verified on rig
 * 192.168.0.1: `find / -name "curl*"` is empty, `type curl` is "not found",
 * `/bin/busybox --list | grep -c '^curl$'` is 0). polaris-autoalign.sh already
 * records this and does its GET through `polaris-mount ... fetch`. autofocus.sh
 * still shells out to ${AF_CURL:-curl}, so on a head it cannot reach this
 * endpoint at all: every call returns 127 with empty output, the sweep moves no
 * lens and scores nothing, and the probe below reports handshake:0 -- which reads
 * as "older kit" but actually means "no client". See
 * docs/evidence/v129-af-sweep-inert-no-curl-20261209.md. Giving autofocus.sh a
 * client that exists (polaris-mount fetch, or nc) is a prerequisite for any claim
 * about AF sweep quality.
 *
 * It also kicks a refresh when asked (?kick=1), which is how a sweep starts the
 * fetch it is about to wait for instead of sitting through the whole cadence
 * first. Non-blocking by the same rule as serve_snapshot(): the accept thread
 * never waits on a grab, so a shutter release or an AF/MF drive cannot queue
 * behind either of these.
 */
static void serve_snapshot_meta(int fd, const char *qs) {
    char out[512]; int n;
    long long mt = snap_frame_mtime_ms();
    long long age = snap_frame_age_ms(time(NULL));
    char kick[8] = "";

    snap_limits();
    g_snap_last_poll_t = time(NULL);
    /* A metadata read is a poll too: the AF sweep and any client using the handshake
     * are watching, so maintain the reader here as well. */
    snap_stream_start();
    if (qs && param(qs, "kick", kick, sizeof kick) &&
        (kick[0] == '1' || !strcmp(kick, "true"))) {
        /* With the reader running there is nothing to kick: it is already holding
         * the broadcast and writing every frame. Starting a one-shot grab here would
         * open a second connection for a frame that arrives on its own within the
         * cadence -- exactly the per-poll reconnect this change removes. */
        if (snap_stream_alive()) { /* nothing to do */ }
        else snap_start_background();
    }

    /* fresh mirrors what serve_snapshot() would decide right now, so a caller
     * can tell "this frame is inside the window" from "it is stale and a refresh
     * is running" without re-implementing the policy. */
    /* stream_opens is the churn metric the PCP-flashing report turned on: with the
     * persistent reader working it should be ~1 per live-view session, not ~1 per
     * poll. frames_written separates "stream open but body silent" from "nobody
     * asked". */
    n = snprintf(out, sizeof out,
        "{\"ok\":%s,\"mtime_ms\":%lld,\"age_ms\":%lld,"
        "\"fresh\":%s,\"fresh_sec\":%d,\"retry_after_ms\":%d,"
        "\"stream\":{\"mode\":%d,\"alive\":%s,\"opens\":%lu,\"frames_written\":%lu,"
        "\"backoff_ms\":%lld}}\n",
        mt >= 0 ? "true" : "false", mt, (long long)(age < 0 ? -1 : age),
        (mt >= 0 && age >= 0 && age <= (long long)g_snap_fresh_sec * 1000LL) ? "true" : "false",
        g_snap_fresh_sec, g_snap_retry_hint_ms,
        g_snap_stream_mode, snap_stream_alive() ? "true" : "false",
        g_snap_stream_opens, g_snap_frames_written, g_snap_stream_backoff_ms);
    if (n < 0) n = 0;
    if (n > (int)sizeof out - 1) n = (int)sizeof out - 1;
    respond(fd, 200, "application/json", out, (size_t)n);
}

/* ===========================================================================
 * Media gallery
 *
 * Captured JPEGs land on the Polaris SD next to us (see
 * docs/PLATE-SOLVE-CAPTURE-FLOW.md for the ownership and qualification
 * boundary):
 *   /app/sd/{normal,starskyStack,HDR,panorama,focusStack,sun,test-input} and
 *   /app/sd/Lapse/class_* . The test-input directory is for historic JPEGs
 *   uploaded through the WebUI or copied to the SD for a non-motor test.
 * We list them, serve a small cached colour thumbnail
 * per photo (polaris-extract --thumb), and stream the full frame on demand. The
 * head exposes no thumbnail endpoint, so the phone app pulls whole ~9 MB frames
 * one at a time; running beside the files we do much better.
 *
 * Resolve gallery reads under the configured media root. Historic uploads
 * accept FAT-compatible basenames. Pass filenames to the extractor as argv
 * and to the solve script through a quoted child environment variable.
 * =========================================================================== */

static const char *MEDIA_CATS[] = { "normal","starskyStack","HDR","panorama","focusStack","sun","Lapse","test-input" };
#define MEDIA_NCATS 8
#define MEDIA_THUMB_DIR "/tmp/polaris-thumb"

static int ends_jpg(const char *s) {
    size_t n = strlen(s);
    return (n > 4 && !strcasecmp(s + n - 4, ".jpg")) || (n > 5 && !strcasecmp(s + n - 5, ".jpeg"));
}

static int solve_image_name(const char *name) {
    return ends_jpg(name) || raw_filename_format(name);
}

static int media_basename_ok(const char *name, size_t limit) {
    size_t i, stem;
    int alnum_seen = 0;
    if (!name || !name[0] || strlen(name) > limit) return 0;
    if (strstr(name, "..") || strchr(name, '/') || strchr(name, '\\')) return 0;
    if (name[0] == '.') return 0;
    if (!solve_image_name(name)) return 0;
    /* The extension has already been matched, so the last '.'
     * is that suffix's dot and everything before it is the stem. */
    stem = strlen(name);
    while (stem > 0 && name[stem - 1] != '.') stem--;
    if (stem == 0) return 0;
    for (i = 0; name[i]; i++) {
        unsigned char c = (unsigned char)name[i];
        if (c < 0x20 || c == 0x7f) return 0;
        if (c >= 0x80) { if (i < stem) alnum_seen = 1; continue; }
        if (isalnum(c)) { if (i < stem) alnum_seen = 1; continue; }
        switch (c) {
            case '.': case '_': case '-': case ' ': case '(': case ')':
            case '[': case ']': case ',': case '#': case '+': case '@':
            case '!': case '~': case '\'':
                break;
            default:
                return 0;
        }
    }
    return alnum_seen;
}

/* Validate a client path and build the absolute file path. Returns 1 if safe. */
static int media_resolve(const char *rel, char *abs, size_t abscap) {
    size_t i, L; int catok = 0; char real[PATH_MAX], rroot[PATH_MAX];
    if (!rel || !rel[0] || rel[0] == '/' || strlen(rel) > 512) return 0;
    if (strstr(rel, "..")) return 0;
    int uploaded = !strncmp(rel, "test-input/", 11) && media_basename_ok(rel + 11, 255);
    for (i = 0; !uploaded && rel[i]; i++) {
        char c = rel[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '/' || c == '-'))
            return 0;                          /* strict whitelist — no shell metachars */
    }
    if (!solve_image_name(rel)) return 0;
    for (i = 0; i < MEDIA_NCATS; i++) {        /* first component must be a known category */
        L = strlen(MEDIA_CATS[i]);
        if (!strncmp(rel, MEDIA_CATS[i], L) && rel[L] == '/') { catok = 1; break; }
    }
    if (!catok) return 0;
    if ((size_t)snprintf(abs, abscap, "%s/%s", g_media_root, rel) >= abscap) return 0;
    if (!realpath(abs, real) || !realpath(g_media_root, rroot)) return 0;
    L = strlen(rroot);
    if (strncmp(real, rroot, L) || (real[L] != '/' && real[L] != 0)) return 0;
    return 1;
}

/* Historic JPEG upload. This endpoint consumes only the declared request body,
 * writes it under test-input, validates SOI/EOI, and publishes it atomically.
 * It is intentionally not a generic file upload: basename-only JPEG names and a
 * 32 MiB ceiling keep the SD and the media resolver's trust boundary narrow. */
/* #396: accept real-world JPEG filenames.
 *
 * The old rule was isalnum plus "._-", which rejected a space, parentheses,
 * commas and every non-ASCII byte. "IMG_20261129 (1).jpg" came back 400, so
 * Gallery upload was unusable for most files a camera actually produces.
 *
 * What still has to be refused, because the name is concatenated into a path:
 *   - '/' and '\\'. param() URL-decodes BEFORE this runs, so %2F arrives here as
 *     a literal '/' and is caught; that ordering is load-bearing and must not
 *     be moved in front of param().
 *   - "..", kept even though separators are already blocked.
 *   - control bytes and 0x7f: they corrupt the JSON echo and terminal listings.
 *   - a leading '.', which would drop a hidden file into the media root.
 *   - ? * < > : | and ". /app/sd is vfat (codepage=437, shortname=mixed) and
 *     refuses these outright -- verified on the rig, where "q?.jpg" failed at
 *     touch(). Accepting them here would only move the failure to open() and
 *     surface it as a 507 with no reason attached.
 *
 * Non-ASCII bytes are allowed: verified on the rig that a UTF-8 name written to
 * /app/sd reads back byte-for-byte (303 251 for "cafe" with an accented e), so
 * the name round-trips rather than being mangled by the codepage.
 *
 * At least one alphanumeric must appear in the stem -- the part before the
 * extension -- so " .jpg" or "( ).jpg" cannot land as an effectively anonymous
 * file in the gallery listing. Checking alnum anywhere in the name is not enough:
 * the ".jpg" suffix itself supplies letters, which is how "( ).jpg" slipped through
 * the first version of this fix.
 */


static int test_write_all(int fd, const unsigned char *buf, size_t len) {
    while (len) {
        ssize_t n = write(fd, buf, len);
        if (n <= 0) return 0;
        buf += n; len -= (size_t)n;
    }
    return 1;
}

static int test_upload_bytes(int outfd, const unsigned char *buf, size_t len,
                             unsigned char first[2], int *first_n,
                             unsigned char tail[2], int *tail_n, long *total) {
    size_t i;
    if (!test_write_all(outfd, buf, len)) return 0;
    for (i = 0; i < len; i++) {
        if (*first_n < 2) first[(*first_n)++] = buf[i];
        if (*tail_n < 2) tail[(*tail_n)++] = buf[i];
        else { tail[0] = tail[1]; tail[1] = buf[i]; }
    }
    *total += (long)len;
    return 1;
}

static void handle_test_upload(int fd, const char *qs, const unsigned char *initial,
                               size_t initial_len, long content_length) {
    char name[128] = "historic.jpg", dir[PATH_MAX], tmp[PATH_MAX], rel[700], esc[800];
    char base[192];
    int outfd = -1, ok = 1;
    unsigned char buf[65536], first[2] = {0}, tail[2] = {0};
    int first_n = 0, tail_n = 0;
    long remaining, total = 0;
    /* Bounds on the body read. It used to be a single 30 s SO_RCVTIMEO with no
     * absolute deadline, and this loop is bounded by content_length -- up to
     * TEST_MAX_UPLOAD (32 MB) -- so a client that claimed 33554432 bytes and then
     * dribbled one byte per read re-armed the 30 s timeout on every iteration.
     * Measured against this same source: GET /api/version timed out at 8008 ms on
     * every attempt for as long as such an upload was in flight. See
     * UPLOAD_READ_TIMEOUT_MS. Both bounds are required; a blocking read() returns
     * nothing for an absolute deadline to be checked against. */
    static double read_ms = UPLOAD_READ_TIMEOUT_MS;
    static double total_ms = UPLOAD_TOTAL_DEADLINE_MS;
    static int upload_limits_done = 0;
    struct timeval tv;
    if (!upload_limits_done) {
        upload_limits_done = 1;
        { const char *e = getenv("POLARIS_UPLOAD_READ_MS");
          if (e && *e) { int v = atoi(e); if (v > 0) read_ms = v; } }
        { const char *e = getenv("POLARIS_UPLOAD_TOTAL_MS");
          if (e && *e) { int v = atoi(e); if (v > 0) total_ms = v; } }
    }
    tv.tv_sec = (int)(read_ms / 1000.0);
    tv.tv_usec = 0;
    if (!param(qs, "name", name, sizeof name)) strcpy(name, "historic.jpg");
    if (!media_basename_ok(name, 120)) {
        respond_err_json(fd, 400, "expected a supported image basename valid on the SD card");
        return;
    }
    enum raw_format format = raw_filename_format(name);
    if (content_length <= 0 || content_length > (format ? 128L*1024*1024 : TEST_MAX_UPLOAD)) {
        respond_err_json(fd, 413, format ? "RAW body must be 1..134217728 bytes" :
                                       "JPEG body must be 1..33554432 bytes");
        return;
    }
    snprintf(dir, sizeof dir, "%s/test-input", g_media_root);
    if (mkdir(dir, 0755) != 0 && errno != EEXIST) {
        respond_err_json(fd, 507, "cannot create test-input directory"); return;
    }
    if (format) {
        struct statvfs space;
        if (statvfs(dir, &space) || !space.f_frsize ||
            (uint64_t)space.f_bavail < ((uint64_t)content_length + space.f_frsize - 1) / space.f_frsize) {
            respond_err_json(fd, 507, "insufficient SD space for RAW");
            return;
        }
    }
    snprintf(tmp, sizeof tmp, "%s/.upload-XXXXXX", dir);
    outfd = mkstemp(tmp);
    if (outfd < 0) { respond_err_json(fd, 507, "cannot create upload file"); return; }
    snprintf(base, sizeof base, "upload-%ld-%s-%s", (long)time(NULL), tmp + strlen(tmp) - 6, name);
    snprintf(rel, sizeof rel, "test-input/%s", base);
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    remaining = content_length;
    /* Absolute cap on the whole body. The per-read timeout above sheds a client that
     * stops; this caps one that keeps going slowly, which is the case SO_RCVTIMEO
     * cannot bound because every read() succeeds. */
    double upload_deadline = stage2_now_ms() + total_ms;
    if (initial_len > (size_t)remaining) initial_len = (size_t)remaining;
    if (initial_len && !test_upload_bytes(outfd, initial, initial_len, first, &first_n,
                                          tail, &tail_n, &total)) ok = 0;
    remaining -= (long)initial_len;
    while (ok && remaining > 0) {
        size_t want = remaining > (long)sizeof buf ? sizeof buf : (size_t)remaining;
        if (stage2_now_ms() >= upload_deadline) { ok = 0; break; }
        ssize_t n = read(fd, buf, want);
        if (n <= 0 || !test_upload_bytes(outfd, buf, (size_t)n, first, &first_n,
                                         tail, &tail_n, &total)) { ok = 0; break; }
        remaining -= n;
    }
    if (ok && fsync(outfd) != 0) ok = 0;
    if (close(outfd) != 0) ok = 0;
    if (ok && format) {
        struct raw_preview preview;
        FILE *f = fopen(tmp, "rb");
        ok = f && raw_preview_info(f, &preview) && preview.format == format;
        if (f) fclose(f);
    } else if (ok) {
        ok = first_n == 2 && tail_n == 2 && first[0] == 0xff && first[1] == 0xd8 &&
             tail[0] == 0xff && tail[1] == 0xd9;
    }
    if (!ok || remaining != 0) {
        unlink(tmp);
        respond_err_json(fd, 400, format ? "RAW type must match the extension and include a rendered JPEG preview of at least 640 by 400 (either orientation)" :
                                       "upload was not a complete JPEG");
        return;
    }
    {
        char final_path[PATH_MAX];
        snprintf(final_path, sizeof final_path, "%s/%s", dir, base);
        if (rename(tmp, final_path) != 0) {
            unlink(tmp); respond_err_json(fd, 507, "cannot publish upload"); return;
        }
    }
    json_escape(rel, esc, sizeof esc);
    { char out[960]; snprintf(out, sizeof out,
        "{\"ok\":true,\"path\":\"%s\",\"size\":%ld}", esc, total); respond_json(fd, out); }
}

/* Stream a file to the client in bounded chunks — the full frames are ~9 MB and
 * must not be read whole into memory on the head. */
static void serve_gallery_jpeg(int fd, const char *path, enum raw_format format) {
    FILE *f = fopen(path, "rb");
    long sz; char hdr[320], buf[65536]; size_t r;
    if (!f) { respond(fd, 404, "text/plain", "not found", 9); return; }
    if (format) {
        struct raw_preview preview;
        if (!raw_preview_info(f, &preview) || preview.format != format || fseek(f, preview.start, SEEK_SET)) {
            fclose(f);
            respond(fd, 422, "text/plain", "RAW preview unavailable", 23);
            return;
        }
        sz = preview.length;
    } else {
        sz = fseek(f, 0, SEEK_END) ? -1 : ftell(f);
        if (fseek(f, 0, SEEK_SET)) sz = -1;
    }
    if (sz < 0) { fclose(f); respond(fd, 500, "text/plain", "stat", 4); return; }
    snprintf(hdr, sizeof hdr,
        "HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %ld\r\n"
        "Cache-Control: max-age=60\r\nConnection: close\r\n\r\n", "image/jpeg", sz);
    send_all(fd, hdr, strlen(hdr));
    while (sz > 0) {
        size_t chunk = sz < (long)sizeof buf ? (size_t)sz : sizeof buf;
        r = fread(buf, 1, chunk, f);
        if (!r) break;
        send_all(fd, buf, r);
        sz -= (long)r;
    }
    fclose(f);
}

typedef struct { char rel[600]; long mtime; long size; } media_ent_t;

static int media_cmp(const void *a, const void *b) {   /* newest first */
    long d = ((const media_ent_t *)b)->mtime - ((const media_ent_t *)a)->mtime;
    return d < 0 ? -1 : d > 0 ? 1 : 0;
}

/* Collect the .jpg regular files directly inside <root>/<catrel> into ents. */
static void media_scan_dir(const char *catrel, media_ent_t *ents, int *n, int cap) {
    char dp[PATH_MAX]; DIR *d; struct dirent *e;
    snprintf(dp, sizeof dp, "%s/%s", g_media_root, catrel);
    d = opendir(dp); if (!d) return;
    while (*n < cap && (e = readdir(d))) {
        char fp[PATH_MAX + 300]; struct stat st;
        if (e->d_name[0] == '.' || !solve_image_name(e->d_name)) continue;
        snprintf(fp, sizeof fp, "%s/%s", dp, e->d_name);
        if (stat(fp, &st) != 0 || !S_ISREG(st.st_mode)) continue;
        snprintf(ents[*n].rel, sizeof ents[*n].rel, "%s/%s", catrel, e->d_name);
        ents[*n].mtime = (long)st.st_mtime; ents[*n].size = (long)st.st_size;
        (*n)++;
    }
    closedir(d);
}

static unsigned long media_hash(const char *s) {   /* djb2 */
    unsigned long h = 5381; int c;
    while ((c = (unsigned char)*s++)) h = ((h << 5) + h) + (unsigned long)c;
    return h;
}

/* Persist the observing site to site.conf so a runtime change survives a reboot
 * (the boot script reads LAT=/LON= from it). Rewrites only those two lines and
 * keeps everything else — FOCAL, the start-disabled flag, etc. */
static void persist_site_latlon(double lat, double lon) {
    char tmp[PATH_MAX], line[512];
    const char *path = g_site_conf;
    FILE *in, *out;
    snprintf(tmp, sizeof tmp, "%s.tmp", g_site_conf);
    out = fopen(tmp, "w");
    if (!out) return;
    in = fopen(path, "r");
    if (in) {
        while (fgets(line, sizeof line, in)) {
            const char *p = line; while (*p == ' ' || *p == '\t') p++;
            if (!strncmp(p, "LAT=", 4) || !strncmp(p, "LON=", 4)) continue;   /* drop old */
            fputs(line, out);
        }
        fclose(in);
    }
    fprintf(out, "LAT=%.6f\nLON=%.6f\n", lat, lon);
    fclose(out);
    rename(tmp, path);
}

/* Serve the captured PGM as an ASCOM ImageArray (Type Int32, Rank 2, mono).
 * ImageArray[x][y]; the PGM is row-major, so column x = px[y*w + x]. */
static void alpaca_cam_imagearray(int fd, const char *qs) {
    FILE *f; long fsz; unsigned char *buf, *px; int w = 0, h = 0, x, y, nv = 0, vals[3];
    const char *p, *end; long doff; char *json; size_t cap, o; long c = client_txn(qs);
    if (!g_cam_ready || !(f = fopen(ALPACA_CAM_PGM, "rb"))) {
        alpaca_error(fd, qs, 1025, "no image — start an exposure first"); return; }
    fseek(f, 0, SEEK_END); fsz = ftell(f); fseek(f, 0, SEEK_SET);
    if (fsz <= 8) { fclose(f); alpaca_error(fd, qs, 1025, "empty image"); return; }
    buf = malloc((size_t)fsz);
    if (!buf) { fclose(f); alpaca_error(fd, qs, 1025, "out of memory"); return; }
    if (fread(buf, 1, (size_t)fsz, f) != (size_t)fsz) { free(buf); fclose(f); alpaca_error(fd, qs, 1025, "read"); return; }
    fclose(f);
    p = (const char *)buf + 2; end = (const char *)buf + fsz;   /* skip "P5" */
    while (nv < 3 && p < end) {
        while (p < end && (*p==' '||*p=='\n'||*p=='\r'||*p=='\t')) p++;
        if (p < end && *p == '#') { while (p < end && *p != '\n') p++; continue; }
        { int v = 0, any = 0; while (p < end && *p >= '0' && *p <= '9') { v = v*10 + (*p-'0'); p++; any = 1; }
          if (any) vals[nv++] = v; else break; }
    }
    if (nv < 3) { free(buf); alpaca_error(fd, qs, 1025, "bad pgm"); return; }
    w = vals[0]; h = vals[1];
    if (p < end) p++;                    /* the single whitespace before the data */
    doff = p - (const char *)buf;
    if (doff + (long)w * h > fsz) { free(buf); alpaca_error(fd, qs, 1025, "truncated pgm"); return; }
    px = buf + doff;
    cap = (size_t)w * h * 4 + (size_t)w * 2 + 256;
    json = malloc(cap);
    if (!json) { free(buf); alpaca_error(fd, qs, 1025, "out of memory"); return; }
    o = (size_t)snprintf(json, cap, "{\"Type\":2,\"Rank\":2,\"Value\":[");
    for (x = 0; x < w; x++) {
        if (x) json[o++] = ',';
        json[o++] = '[';
        for (y = 0; y < h; y++) {
            int v = px[(size_t)y * w + x];
            if (y) json[o++] = ',';
            if (v >= 100) { json[o++]='0'+v/100; json[o++]='0'+(v/10)%10; json[o++]='0'+v%10; }
            else if (v >= 10) { json[o++]='0'+v/10; json[o++]='0'+v%10; }
            else json[o++]='0'+v;
        }
        json[o++] = ']';
    }
    json[o++] = ']';
    o += (size_t)snprintf(json + o, cap - o,
        ",\"ClientTransactionID\":%ld,\"ServerTransactionID\":%lu,\"ErrorNumber\":0,\"ErrorMessage\":\"\"}",
        c, ++g_server_txn);
    respond(fd, 200, "application/json", json, o);
    free(json); free(buf);
}

static int alpaca_camera(int fd, const char *method, const char *m, const char *qs, const char *body) {
    int xs = g_cam_w > 0 ? g_cam_w : 960, ys = g_cam_h > 0 ? g_cam_h : 640;
    char b[64];
    int put = !strcmp(method, "PUT");

    /* ---- common device ---- */
    if (!strcmp(m, "connected")) {
        if (put) {
            const char *src = (body && *body) ? body : qs; char v2[16]; int bv;
            if (!(body && *body ? param_body(src, "Connected", v2, sizeof v2) : param(src, "Connected", v2, sizeof v2))
                || !parse_bool_strict(v2, &bv)) { respond_400(fd, "bad Connected"); return 1; }
            alpaca_value(fd, qs, "null"); return 1;
        }
        alpaca_value(fd, qs, "true"); return 1;
    }
    if (!strcmp(m, "name"))            { alpaca_value(fd, qs, "\"Benro Polaris Camera\""); return 1; }
    if (!strcmp(m, "description"))     { alpaca_value(fd, qs, "\"Benro Polaris live-view camera via polaris-httpd\""); return 1; }
    if (!strcmp(m, "driverinfo"))      { alpaca_value(fd, qs, "\"polaris-httpd camera\""); return 1; }
    if (!strcmp(m, "driverversion"))   { alpaca_value(fd, qs, "\"1.0\""); return 1; }
    if (!strcmp(m, "interfaceversion")){ alpaca_value(fd, qs, "3"); return 1; }
    if (!strcmp(m, "supportedactions")){ alpaca_value(fd, qs, "[]"); return 1; }
    if (!strcmp(m, "sensorname"))      { alpaca_value(fd, qs, "\"live-view\""); return 1; }

    /* ---- geometry / capability (mono, no cooler, no gain, 8-bit) ---- */
    if (!strcmp(m, "cameraxsize")) { snprintf(b, sizeof b, "%d", xs); alpaca_value(fd, qs, b); return 1; }
    if (!strcmp(m, "cameraysize")) { snprintf(b, sizeof b, "%d", ys); alpaca_value(fd, qs, b); return 1; }
    if (!strcmp(m, "sensortype"))  { alpaca_value(fd, qs, "0"); return 1; }          /* Monochrome */
    if (!strcmp(m, "maxadu"))      { alpaca_value(fd, qs, "255"); return 1; }
    if (!strcmp(m, "pixelsizex") || !strcmp(m, "pixelsizey")) { alpaca_value(fd, qs, "4.0"); return 1; }
    if (!strcmp(m, "maxbinx") || !strcmp(m, "maxbiny")) { alpaca_value(fd, qs, "1"); return 1; }
    if (!strcmp(m, "canasymmetricbin") || !strcmp(m, "canabortexposure") ||
        !strcmp(m, "canstopexposure")) { alpaca_value(fd, qs, "true"); return 1; }
    if (!strcmp(m, "canpulseguide") || !strcmp(m, "canfastreadout") ||
        !strcmp(m, "cangetcoolerpower") || !strcmp(m, "cansetccdtemperature") ||
        !strcmp(m, "hasshutter") || !strcmp(m, "cooleron")) { alpaca_value(fd, qs, "false"); return 1; }
    if (!strcmp(m, "electronsperadu")) { alpaca_value(fd, qs, "1.0"); return 1; }
    if (!strcmp(m, "fullwellcapacity")) { alpaca_value(fd, qs, "255.0"); return 1; }
    if (!strcmp(m, "exposuremin"))  { alpaca_value(fd, qs, "0.0"); return 1; }
    if (!strcmp(m, "exposuremax"))  { alpaca_value(fd, qs, "3600.0"); return 1; }
    if (!strcmp(m, "exposureresolution")) { alpaca_value(fd, qs, "0.001"); return 1; }
    if (!strcmp(m, "bayeroffsetx") || !strcmp(m, "bayeroffsety")) { alpaca_value(fd, qs, "0"); return 1; }
    if (!strcmp(m, "readoutmode"))  { alpaca_value(fd, qs, "0"); return 1; }
    if (!strcmp(m, "readoutmodes")) { alpaca_value(fd, qs, "[\"Live view\"]"); return 1; }
    if (!strcmp(m, "gains")) { alpaca_value(fd, qs, "[]"); return 1; }
    if (!strcmp(m, "startx") || !strcmp(m, "starty")) {
        if (put) { alpaca_value(fd, qs, "null"); return 1; } alpaca_value(fd, qs, "0"); return 1; }
    if (!strcmp(m, "binx") || !strcmp(m, "biny")) {
        if (put) { alpaca_value(fd, qs, "null"); return 1; } alpaca_value(fd, qs, "1"); return 1; }
    if (!strcmp(m, "numx")) {
        if (put) { alpaca_value(fd, qs, "null"); return 1; } snprintf(b, sizeof b, "%d", xs); alpaca_value(fd, qs, b); return 1; }
    if (!strcmp(m, "numy")) {
        if (put) { alpaca_value(fd, qs, "null"); return 1; } snprintf(b, sizeof b, "%d", ys); alpaca_value(fd, qs, b); return 1; }

    /* ---- properties an OSC/cooled camera has and we do not ---- */
    if (!strcmp(m, "gain") || !strcmp(m, "gainmin") || !strcmp(m, "gainmax") ||
        !strcmp(m, "offset") || !strcmp(m, "ccdtemperature") || !strcmp(m, "heatsinktemperature") ||
        !strcmp(m, "coolerpower") || !strcmp(m, "setccdtemperature") || !strcmp(m, "fastreadout") ||
        !strcmp(m, "lastexposurestarttime")) {
        alpaca_error(fd, qs, 1024, "not implemented on this camera"); return 1;
    }

    /* ---- exposure ---- */
    if (!strcmp(m, "camerastate")) { alpaca_value(fd, qs, "0"); return 1; }   /* always Idle: capture is synchronous */
    if (!strcmp(m, "imageready"))  { alpaca_value(fd, qs, g_cam_ready ? "true" : "false"); return 1; }
    if (!strcmp(m, "percentcompleted")) { alpaca_value(fd, qs, g_cam_ready ? "100" : "0"); return 1; }
    if (!strcmp(m, "lastexposureduration")) {
        snprintf(b, sizeof b, "%.3f", g_cam_lastdur); alpaca_value(fd, qs, b); return 1; }
    if (!strcmp(m, "startexposure")) {
        const char *src = (body && *body) ? body : qs; char v2[32]; double dur = 1;
        if ((body && *body ? param_body(src, "Duration", v2, sizeof v2) : param(src, "Duration", v2, sizeof v2)))
            dur = atof(v2);
        g_cam_ready = 0;
        if (alpaca_cam_capture(dur)) alpaca_value(fd, qs, "null");
        else alpaca_error(fd, qs, 1025, "live view returned no frame — turn preview on and check the camera");
        return 1;
    }
    if (!strcmp(m, "abortexposure") || !strcmp(m, "stopexposure")) {
        alpaca_value(fd, qs, "null"); return 1;                    /* nothing async to stop */
    }
    if (!strcmp(m, "imagearray") || !strcmp(m, "imagearrayvariant")) {
        alpaca_cam_imagearray(fd, qs); return 1;
    }

    alpaca_error(fd, qs, 1025, "unknown camera method");
    return 1;
}

/* returns 1 if handled */
static int handle_alpaca(int fd, const char *method, const char *path, const char *qs,
                         const char *body) {
    const char *m;
    char v[128];
    g_req_body = body;

    if (strncmp(path, "/management/", 12) == 0) {
        if (strstr(path, "apiversions"))
            { alpaca_value(fd, qs, "[1]"); return 1; }
        if (strstr(path, "/v1/description")) {
            alpaca_value(fd, qs,
                "{\"ServerName\":\"Benro Polaris plate solver\",\"Manufacturer\":\"polaris-httpd\","
                "\"ManufacturerVersion\":\"1.0\",\"Location\":\"on-device\"}");
            return 1;
        }
        if (strstr(path, "configureddevices")) {
            alpaca_value(fd, qs,
                "[{\"DeviceName\":\"Benro Polaris\",\"DeviceType\":\"Telescope\","
                "\"DeviceNumber\":0,\"UniqueID\":\"benro-polaris-0\"},"
                "{\"DeviceName\":\"Benro Polaris Camera\",\"DeviceType\":\"Camera\","
                "\"DeviceNumber\":0,\"UniqueID\":\"benro-polaris-cam-0\"}]");
            return 1;
        }
        alpaca_error(fd, qs, 1025, "unknown management call");
        return 1;
    }

    if (strncmp(path, "/api/v1/camera/0/", 17) == 0)
        return alpaca_camera(fd, method, path + 17, qs, body);

    if (strncmp(path, "/api/v1/telescope/0/", 20) != 0) return 0;
    m = path + 20;

    /* ---- validate the REQUEST before answering it ------------------------
     *
     * ConformU sends deliberately bad values (empty string, "abcd", wrong
     * name casing) and requires HTTP 400. Returning 200 for these was 40 of
     * the 44 issues it found. Each entry names the parameter the spec defines
     * and how it must parse; a value that does not is a malformed request. */
    if (!strcmp(method, "PUT")) {
        static const struct { const char *meth, *param; char type; } P[] = {
            { "connected",                "Connected",               'b' },
            { "tracking",                 "Tracking",                'b' },
            { "doesrefraction",           "DoesRefraction",          'b' },
            { "declinationrate",          "DeclinationRate",         'd' },
            { "rightascensionrate",       "RightAscensionRate",      'd' },
            { "guideratedeclination",     "GuideRateDeclination",    'd' },
            { "guideraterightascension",  "GuideRateRightAscension", 'd' },
            { "siteelevation",            "SiteElevation",           'd' },
            { "sitelatitude",             "SiteLatitude",            'd' },
            { "sitelongitude",            "SiteLongitude",           'd' },
            { "slewsettletime",           "SlewSettleTime",          'i' },
            { "sideofpier",               "SideOfPier",              'i' },
            { "trackingrate",             "TrackingRate",            'i' },
            { "targetrightascension",     "TargetRightAscension",    'd' },
            { "targetdeclination",        "TargetDeclination",       'd' },
            { "utcdate",                  "UTCDate",                 's' },
            { NULL, NULL, 0 }
        };
        int i;
        for (i = 0; P[i].meth; i++) {
            if (strcmp(m, P[i].meth)) continue;
            {
                const char *src = (body && *body) ? body : qs;
            /* PUT: body params are case-sensitive (see param_ci) */
                char v2[128];
                double dv; long lv; int bv;
                if (!(body && *body ? param_body(src, P[i].param, v2, sizeof v2)
                                    : param(src, P[i].param, v2, sizeof v2))) {
                    respond_400(fd, "required parameter missing or wrongly cased");
                    return 1;
                }
                switch (P[i].type) {
                    case 'b': if (!parse_bool_strict(v2, &bv))   { respond_400(fd, "not a boolean"); return 1; } break;
                    case 'd': if (!parse_double_strict(v2, &dv)) { respond_400(fd, "not a number");  return 1; } break;
                    case 'i': if (!parse_long_strict(v2, &lv))   { respond_400(fd, "not an integer");return 1; } break;
                    case 's': {
                        /* UTCDate must be a real ISO-8601 instant. Checking only
                         * for non-empty let garbage through with HTTP 200. */
                        int Y, Mo, D, h, mi; double se;
                        if (sscanf(v2, "%d-%d-%dT%d:%d:%lf", &Y, &Mo, &D, &h, &mi, &se) < 6 ||
                            Y < 1900 || Mo < 1 || Mo > 12 || D < 1 || D > 31 ||
                            h < 0 || h > 23 || mi < 0 || mi > 59 || se < 0 || se >= 61) {
                            respond_400(fd, "UTCDate is not an ISO-8601 instant");
                            return 1;
                        }
                        break;
                    }
                }
            }
            break;
        }
        /* coordinate setters: both parameters, both numeric, both exact case */
        if (!strcmp(m, "slewtocoordinates") || !strcmp(m, "slewtocoordinatesasync") ||
            !strcmp(m, "synctocoordinates") || !strcmp(m, "slewtoaltaz") ||
            !strcmp(m, "slewtoaltazasync")  || !strcmp(m, "synctoaltaz")) {
            const char *src = (body && *body) ? body : qs;
            /* PUT: body params are case-sensitive (see param_ci) */
            const char *a = (strstr(m, "altaz")) ? "Azimuth"  : "RightAscension";
            const char *b = (strstr(m, "altaz")) ? "Altitude" : "Declination";
            char v2[128]; double dv;
            if (!(body && *body ? param_body(src, a, v2, sizeof v2) : param(src, a, v2, sizeof v2))
                || !parse_double_strict(v2, &dv)) {
                respond_400(fd, "bad or missing coordinate parameter"); return 1;
            }
            if (!(body && *body ? param_body(src, b, v2, sizeof v2) : param(src, b, v2, sizeof v2))
                || !parse_double_strict(v2, &dv)) {
                respond_400(fd, "bad or missing coordinate parameter"); return 1;
            }
        }
    } else {
        /* GETs that take parameters must validate them too */
        char v2[128]; long lv; double dv;
        if (!strcmp(m, "axisrates") || !strcmp(m, "canmoveaxis")) {
            if (!param(qs, "Axis", v2, sizeof v2) || !parse_long_strict(v2, &lv) ||
                lv < 0 || lv > 2) { respond_400(fd, "bad Axis"); return 1; }
        }
        if (!strcmp(m, "destinationsideofpier")) {
            if (!param(qs, "RightAscension", v2, sizeof v2) || !parse_double_strict(v2, &dv) ||
                !param(qs, "Declination",    v2, sizeof v2) || !parse_double_strict(v2, &dv)) {
                respond_400(fd, "bad coordinate parameter"); return 1;
            }
        }
    }

    /* --- capability / static properties --- */
    if (!strcmp(m, "interfaceversion")) { alpaca_value(fd, qs, "3");     return 1; }
    if (!strcmp(m, "name"))        { alpaca_value(fd, qs, "\"Benro Polaris\""); return 1; }
    if (!strcmp(m, "description")) { alpaca_value(fd, qs, "\"Benro Polaris via on-device plate solver\""); return 1; }
    if (!strcmp(m, "driverinfo"))  { alpaca_value(fd, qs, "\"polaris-httpd\""); return 1; }
    if (!strcmp(m, "driverversion")) { alpaca_value(fd, qs, "\"1.0\""); return 1; }
    if (!strcmp(m, "supportedactions")) {
        alpaca_value(fd, qs, "[\"Polaris.PlateSolve.Start.V1\",\"Polaris.PlateSolve.Status.V1\"]");
        return 1;
    }
    /* Extension actions are opt-in and never alter Telescope Sync. */
    if (!strcmp(m, "action")) {
        char action[96] = "", parameters[64] = "";
        const char *src = (body && *body) ? body : qs;
        if (strcmp(method, "PUT")) { respond_400(fd, "Action requires PUT"); return 1; }
        if (!(body && *body ? param_body(src, "Action", action, sizeof action)
                            : param(src, "Action", action, sizeof action))) {
            respond_400(fd, "Action required"); return 1;
        }
        if (body && *body) param_body(src, "Parameters", parameters, sizeof parameters);
        else param(src, "Parameters", parameters, sizeof parameters);
        if (!strcmp(action, "Polaris.PlateSolve.Start.V1")) {
            if (parameters[0] && strcmp(parameters, "latest")) {
                alpaca_error(fd, qs, 1025, "only latest image supported"); return 1;
            }
            if (start_solve(0, 1, NULL) != 1) {
                alpaca_error(fd, qs, 1025, "solve busy or unavailable"); return 1;
            }
            {
                struct timeval tv;
                char id_json[64];
                uint64_t token;
                FILE *f;
                if (gettimeofday(&tv, NULL) != 0) {
                    alpaca_error(fd, qs, 1025, "cannot read job clock");
                    return 1;
                }
                /* Epoch microseconds fit uint64_t; multiplying by 1000
                 * would overflow on modern dates. Enforce strict monotonicity
                 * for repeated starts in this server process. */
                {
                    static uint64_t last_token = 0;
                    token = polaris_next_job_token(
                        (uint64_t)tv.tv_sec * 1000000ULL + (uint64_t)tv.tv_usec,
                        &last_token);
                    if (!token) {
                        alpaca_error(fd, qs, 1025, "job token exhausted");
                        return 1;
                    }
                }
                f = fopen(JOB_ALPACA_ID, "w");
                if (!f) {
                    alpaca_error(fd, qs, 1025, "cannot persist solve token");
                    return 1;
                }
                fprintf(f, "%llu\n", (unsigned long long)token);
                fclose(f);
                snprintf(id_json, sizeof id_json, "\"%llu\"", (unsigned long long)token);
                alpaca_value(fd, qs, id_json);
            }
            return 1;
        }
        if (!strcmp(action, "Polaris.PlateSolve.Status.V1")) {
            char status[32] = "", token_buf[64] = "", start_buf[32] = "";
            char result[4096] = "";
            char *escaped = NULL, *payload = NULL, *payload_escaped = NULL, *value = NULL;
            /* uint64_t, not unsigned long long: polaris_parse_job_token() and
             * polaris_parse_persisted_job_token() take uint64_t *, and on
             * x86-64 Linux those are distinct types (unsigned long vs unsigned
             * long long). Declaring these as unsigned long long made
             * polaris-httpd fail to compile on the host, which silently skipped
             * every test that builds and executes the server -- the fixture
             * skips rather than fails when gcc errors, so the gate reported
             * GREEN while the #348 serving regressions were not being run at
             * all. The ARM cross build accepted it because there uint64_t is
             * unsigned long long, so nothing caught this before merge. */
            uint64_t requested = 0, current = 0;
            long age_sec = 0, start_sec = 0;
            if (parameters[0] &&
                !polaris_parse_job_token(parameters, &requested)) {
                alpaca_error(fd, qs, 1025, "invalid job ID"); return 1;
            }
            read_file(JOB_ALPACA_ID, token_buf, sizeof token_buf);
            if (!polaris_parse_persisted_job_token(token_buf, &current))
                current = 0;
            if (parameters[0] && (current == 0 || requested != current)) {
                alpaca_error(fd, qs, 1025, "job ID does not match current solve"); return 1;
            }
            read_file(JOB_STATUS, status, sizeof status);
            read_file(JOB_START, start_buf, sizeof start_buf);
            start_sec = atol(start_buf);
            if (start_sec > 0 && (long)time(NULL) >= start_sec)
                age_sec = (long)time(NULL) - start_sec;
            if (strcmp(status, "done") && strcmp(status, "failed") &&
                strcmp(status, "running") && strcmp(status, "idle"))
                strcpy(status, "idle");
            /* Use the same startup-grace liveness check as start_solve. */
            if (!strcmp(status, "running") && !solve_job_alive())
                strcpy(status, "failed");
            if (!strcmp(status, "done") || !strcmp(status, "failed")) {
                struct stat st;
                /* A result from an earlier job must never be returned as the
                 * current solve, even if a previous crash left it on disk. */
                if (stat(JOB_RESULT, &st) == 0 && start_sec > 0 &&
                    st.st_mtime < (time_t)start_sec) {
                    alpaca_error(fd, qs, 1025, "stale solver result"); return 1;
                }
                if (stat(JOB_RESULT, &st) == 0 && st.st_size >= (off_t)sizeof result) {
                    alpaca_error(fd, qs, 1025, "solver result exceeds protocol limit");
                    return 1;
                }
                read_file(JOB_RESULT, result, sizeof result);
                { char *nl = strchr(result, '\n'); if (nl) *nl = 0; }
            }
            /* Bound allocations by actual input size, not a 35 KiB stack
             * reservation on a memory-constrained embedded device. */
            {
                size_t n = strlen(result), cap;
                if (n > (SIZE_MAX - 128) / 6) {
                    alpaca_error(fd, qs, 1025, "result too large"); return 1;
                }
                escaped = malloc(n * 6 + 8);
                if (!escaped) goto solve_status_oom;
                json_escape(result, escaped, n * 6 + 8);
                cap = strlen(escaped) + 160;
                payload = malloc(cap);
                if (!payload) goto solve_status_oom;
                snprintf(payload, cap,
                         "{\"schema_version\":1,\"job_id\":\"%llu\",\"state\":\"%s\","
                         "\"elapsed_sec\":%ld,\"result\":\"%s\"}",
                         (unsigned long long)current, status, age_sec, escaped);
                n = strlen(payload);
                if (n > (SIZE_MAX - 3) / 6) goto solve_status_oom;
                payload_escaped = malloc(n * 6 + 8);
                if (!payload_escaped) goto solve_status_oom;
                json_escape(payload, payload_escaped, n * 6 + 8);
                value = malloc(strlen(payload_escaped) + 3);
                if (!value) goto solve_status_oom;
                sprintf(value, "\"%s\"", payload_escaped);
            }
            /* Alpaca Value needs a larger envelope than the normal 1 KiB
             * alpaca_value helper. Never truncate a JSON string mid-escape. */
            {
                size_t cap = strlen(value) + 256;
                char *response = malloc(cap);
                if (!response) goto solve_status_oom;
                snprintf(response, cap,
                         "{\"Value\":%s,\"ClientTransactionID\":%ld,"
                         "\"ServerTransactionID\":%lu,\"ErrorNumber\":0,"
                         "\"ErrorMessage\":\"\"}",
                         value, client_txn(qs), ++g_server_txn);
                respond_json(fd, response);
                free(response);
            }
            free(value); free(payload_escaped); free(payload); free(escaped);
            return 1;
solve_status_oom:
            free(value); free(payload_escaped); free(payload); free(escaped);
            alpaca_error(fd, qs, 1025, "insufficient memory for solve status");
            return 1;
        }
        alpaca_error(fd, qs, 1024, "unsupported Action"); return 1;
    }

    if (!strcmp(m, "alignmentmode"))    { alpaca_value(fd, qs, "1"); return 1; } /* altaz */
    if (!strcmp(m, "equatorialsystem")) { alpaca_value(fd, qs, "2"); return 1; } /* J2000 */
    if (!strcmp(m, "cansetpark") || !strcmp(m, "canpark") ||
        !strcmp(m, "canfindhome") || !strcmp(m, "canpulseguide") ||
        !strcmp(m, "cansettracking") || !strcmp(m, "cansetpierside") ||
        !strcmp(m, "cansetguiderates") || !strcmp(m, "canslewaltaz") ||
        !strcmp(m, "canslewaltazasync") || !strcmp(m, "cansyncaltaz") ||
        !strcmp(m, "canmoveaxis") || !strcmp(m, "canunpark") ||
        !strcmp(m, "cansetdeclinationrate") || !strcmp(m, "cansetrightascensionrate"))
        { alpaca_value(fd, qs, "false"); return 1; }
    if (!strcmp(m, "canslew") || !strcmp(m, "canslewasync"))
        { alpaca_value(fd, qs, "true"); return 1; }
    /* CanSync is TRUE. A real two-axis sync IS possible: the 530 sequence
     * (star-align) declares the mount is looking at a given alt/az in BOTH
     * axes, which is exactly ASCOM's contract. An earlier version reported
     * false because I looked at `align` (compass/527, azimuth-only) and never
     * checked `star-align`.
     *
     * HAZARD, honoured with a cooldown: repeated 530s are documented to wedge
     * the motors ("send it ONCE" -- field traces from the Aperion work), and
     * the first ConformU run left polestar_app alive but no longer listening.
     * So syncs are rate-limited below. A refused sync returns a clear error
     * rather than silently doing nothing. */
    if (!strcmp(m, "cansync")) { alpaca_value(fd, qs, "true"); return 1; }

    if (!strcmp(m, "atpark") || !strcmp(m, "athome"))
        { alpaca_value(fd, qs, "false"); return 1; }
    /* NOT ispulseguiding: CanPulseGuide is False, so it must raise
     * NotImplemented. It used to be answered "false" by this branch, which sat
     * ABOVE the check that was supposed to reject it -- so the fix never ran. */
    if (!strcmp(m, "sideofpier")) { alpaca_value(fd, qs, "-1"); return 1; }

    if (!strcmp(m, "connected")) {
        if (!strcmp(method, "PUT")) {
            const char *src = (body && *body) ? body : qs;
            /* PUT: body params are case-sensitive (see param_ci) */
            char v2[32]; int bv;
            if (!(body && *body ? param_body(src, "Connected", v2, sizeof v2) : param(src, "Connected", v2, sizeof v2))
                || !parse_bool_strict(v2, &bv)) {
                respond_400(fd, "bad Connected value"); return 1;
            }
            /* A fresh connection is a fresh session: the target must be unset
             * again, or "read before write" wrongly succeeds with a stale value
             * left by the previous client. g_target_set otherwise lives for the
             * life of the process. */
            /* Reset on ANY Connected=True, not only a false->true edge.
             * Conform connects while g_connected is already 1 (it survives from
             * a previous client), so the edge never fired and "read before
             * write" kept succeeding with a stale target. */
            if (bv) g_target_set = 0;
            g_connected = bv;          /* must actually stick: Conform sets it False and reads back */
            alpaca_value(fd, qs, "null"); return 1;
        }
        alpaca_value(fd, qs, g_connected ? "true" : "false"); return 1;
    }
    /* Site properties must range-check AND round-trip. We were ignoring writes
     * and returning the configured value, which ConformU catches twice: no
     * error on an out-of-range value, and the test value not coming back. */
    if (!strcmp(m, "sitelatitude") || !strcmp(m, "sitelongitude") ||
        !strcmp(m, "siteelevation")) {
        double lo = -90, hi = 90, *slot = &g_lat;
        const char *pn = "SiteLatitude";
        char b[64];
        if (!strcmp(m, "sitelongitude")) { lo=-180; hi=180; slot=&g_lon; pn="SiteLongitude"; }
        if (!strcmp(m, "siteelevation")) { lo=-300; hi=10000; slot=&g_site_elev; pn="SiteElevation"; }
        if (!strcmp(method, "PUT")) {
            const char *src = (body && *body) ? body : qs;
            /* PUT: body params are case-sensitive (see param_ci) */
            char v2[64]; double dv;
            if (!param(src, pn, v2, sizeof v2) || !parse_double_strict(v2, &dv)) {
                respond_400(fd, "bad value"); return 1;
            }
            if (dv < lo || dv > hi) { alpaca_error(fd, qs, 1025, "value out of range"); return 1; }
            *slot = dv;
            alpaca_value(fd, qs, "null"); return 1;
        }
        snprintf(b, sizeof b, "%.6f", *slot);
        alpaca_value(fd, qs, b); return 1;
    }
    if (!strcmp(m, "slewsettletime")) {
        if (!strcmp(method, "PUT")) {
            const char *src = (body && *body) ? body : qs;
            /* PUT: body params are case-sensitive (see param_ci) */
            char v2[64]; long lv;
            if (!param(src, "SlewSettleTime", v2, sizeof v2) || !parse_long_strict(v2, &lv)) {
                respond_400(fd, "bad value"); return 1;
            }
            if (lv < 0) { alpaca_error(fd, qs, 1025, "SlewSettleTime cannot be negative"); return 1; }
            alpaca_value(fd, qs, "null"); return 1;
        }
        alpaca_value(fd, qs, "0"); return 1;
    }
    if (!strcmp(m, "doesrefraction")) { alpaca_value(fd, qs, "false"); return 1; }
    if (!strcmp(m, "focallength")) {
        char b[64]; snprintf(b, sizeof b, "%.4f", g_focal / 1000.0);   /* metres */
        alpaca_value(fd, qs, b); return 1;
    }
    /* Writing a property whose corresponding Can* is False must raise
     * NotImplemented, not silently succeed -- ConformU flags each one. */
    if (!strcmp(method, "PUT") &&
        (!strcmp(m, "declinationrate") || !strcmp(m, "rightascensionrate") ||
         !strcmp(m, "guideratedeclination") || !strcmp(m, "guideraterightascension") ||
         !strcmp(m, "sideofpier") || !strcmp(m, "trackingrate") ||
         !strcmp(m, "tracking"))) {
        alpaca_error(fd, qs, 1024, "not implemented: the matching Can property is False");
        return 1;
    }
    if (!strcmp(m, "ispulseguiding")) {
        alpaca_error(fd, qs, 1024, "not implemented: CanPulseGuide is False");
        return 1;
    }
    if (!strcmp(m, "trackingrate"))  { alpaca_value(fd, qs, "0"); return 1; }   /* sidereal */
    if (!strcmp(m, "trackingrates")) { alpaca_value(fd, qs, "[0]"); return 1; }
    if (!strcmp(m, "axisrates"))     { alpaca_value(fd, qs, "[]"); return 1; }
    if (!strcmp(m, "declinationrate") || !strcmp(m, "rightascensionrate") ||
        !strcmp(m, "guideratedeclination") || !strcmp(m, "guideraterightascension"))
        { alpaca_value(fd, qs, "0"); return 1; }
    if (!strcmp(m, "aperturearea") || !strcmp(m, "aperturediameter"))
        { alpaca_value(fd, qs, "0"); return 1; }

    /* Altitude/Azimuth: we genuinely have these from the mount.
     *
     * GATED, and this one was the hole. RightAscension/Declination check
     * may_read_mount(); these two did not, so ANY Alpaca client that polls
     * position -- which is the first thing they all do on connect -- opened a
     * connection to the control port per request while the mount was
     * unaligned, and that is precisely what makes the Benro app demand a
     * compass calibration. It needs no action from us at all: discovery
     * advertises the device on UDP 32227, a running ConformU/NINA/Stellarium
     * finds it by itself and starts polling. A compass prompt appearing in
     * single-photo mode, with nobody touching this box, is explained by
     * exactly this path. */
    if (!strcmp(m, "altitude") || !strcmp(m, "azimuth")) {
        double alt = 0, az = 0; char raw[512], b[64];
        if (!may_read_mount()) {
            alpaca_error(fd, qs, 1024,
                         "mount is not aligned: reading it now would make the "
                         "Benro app demand a compass calibration");
            return 1;
        }
        mount_pose(&alt, &az, raw, sizeof raw);
        snprintf(b, sizeof b, "%.6f", !strcmp(m, "altitude") ? alt : az);
        alpaca_value(fd, qs, b); return 1;
    }

    /* SiderealTime: polaris-mount reports lst_deg; Alpaca wants HOURS. */
    if (!strcmp(m, "siderealtime")) {
        char cmd[512], out[512], b[64];
        double lst = 0;
        {   char ub[64];
            snprintf(ub, sizeof ub, "--clock-offset %ld", tz_offset_sec());
            snprintf(cmd, sizeof cmd,
                 /* radec2altaz reports lst_deg; altaz2radec does NOT. */
                 "%s/polaris-mount --lat %.6f --lon %.6f %s radec2altaz --ra 0 --dec 0 2>/dev/null",
                 g_astro, g_lat, g_lon, ub);
        }
        if (run_capture(cmd, out, sizeof out) == 0) {
            const char *p2 = strstr(out, "\"lst_deg\":");
            if (p2) lst = atof(p2 + 10);
        }
        snprintf(b, sizeof b, "%.6f", lst / 15.0);
        alpaca_value(fd, qs, b); return 1;
    }

    /* Target coordinates: stored, and used by slewtotarget. */
    if (!strcmp(m, "targetrightascension") || !strcmp(m, "targetdeclination")) {
        char b[64];
        if (!strcmp(method, "PUT")) {
            const char *src = (body && *body) ? body : qs;
            /* PUT: body params are case-sensitive (see param_ci) */
            char v2[64];
            const char *want = !strcmp(m, "targetrightascension")
                             ? "TargetRightAscension" : "TargetDeclination";
            double dv;
            if (!param(src, want, v2, sizeof v2) || !parse_double_strict(v2, &dv)) {
                respond_400(fd, "bad target value"); return 1;
            }
            if (!strcmp(m, "targetrightascension")) {
                if (dv < 0.0 || dv >= 24.0) {         /* HOURS */
                    alpaca_error(fd, qs, 1025, "TargetRightAscension must be 0..24 hours");
                    return 1;
                }
                g_target_ra = dv * 15.0;
            } else {
                if (dv < -90.0 || dv > 90.0) {
                    alpaca_error(fd, qs, 1025, "TargetDeclination must be -90..90 degrees");
                    return 1;
                }
                g_target_dec = dv;
            }
            g_target_set = 1;
            alpaca_value(fd, qs, "null"); return 1;
        }
        if (!strcmp(m, "targetrightascension")) {
            if (!g_target_set) { alpaca_error(fd, qs, 1026, "target not set"); return 1; }
            snprintf(b, sizeof b, "%.6f", g_target_ra / 15.0);
        } else {
            if (!g_target_set) { alpaca_error(fd, qs, 1026, "target not set"); return 1; }
            snprintf(b, sizeof b, "%.6f", g_target_dec);
        }
        alpaca_value(fd, qs, b); return 1;
    }
    if (!strcmp(m, "destinationsideofpier")) { alpaca_value(fd, qs, "-1"); return 1; }

    /* --- where are we pointing? --- */
    if (!strcmp(m, "rightascension") || !strcmp(m, "declination")) {
        double ra = 0, dec = 0;
        char b[64];
        /* current_radec falls back to the last solve when the mount cannot be
         * read. With no solve yet it has NOTHING, and answering 0/0 would put
         * the telescope at the vernal equinox in every planetarium app -- the
         * exact bug the LX200 side was fixed for. Say so instead. */
        if (!current_radec(&ra, &dec)) {
            alpaca_error(fd, qs, 1024,
                         "position unknown: mount is not aligned and nothing "
                         "has been plate-solved yet");
            return 1;
        }
        if (!strcmp(m, "rightascension")) snprintf(b, sizeof b, "%.6f", ra / 15.0); /* HOURS */
        else                              snprintf(b, sizeof b, "%.6f", dec);
        alpaca_value(fd, qs, b);
        return 1;
    }
    if (!strcmp(m, "slewing")) {
        int slewing = 0;
        if (g_slew_pid > 0) {
            int st2;
            pid_t r = waitpid(g_slew_pid, &st2, WNOHANG);
            if (r == 0) slewing = 1;            /* still running */
            else g_slew_pid = -1;
        }
        alpaca_value(fd, qs, slewing ? "true" : "false");
        return 1;
    }
    if (!strcmp(m, "tracking")) { alpaca_value(fd, qs, "true"); return 1; }
    if (!strcmp(m, "utcdate")) {
        char b[64]; time_t t = utc_now(); struct tm g;
        gmtime_r(&t, &g);
        snprintf(b, sizeof b, "\"%04d-%02d-%02dT%02d:%02d:%02dZ\"",
                 g.tm_year+1900, g.tm_mon+1, g.tm_mday, g.tm_hour, g.tm_min, g.tm_sec);
        alpaca_value(fd, qs, b); return 1;
    }

    /* --- slew / sync --- */
    if (!strcmp(m, "synctocoordinates") || !strcmp(m, "synctotarget")) {
        static time_t last_sync = 0;
        const char *src = (body && *body) ? body : qs;
            /* PUT: body params are case-sensitive (see param_ci) */
        char v2[64], cmd[640], out[1024], ua[64];
        double sra, sdec, alt = 0, az = 0;
        time_t now = time(NULL);
        int cooldown = 30;
        { const char *e = getenv("SYNC_COOLDOWN_SEC"); if (e && *e) cooldown = atoi(e); }

        if (!strcmp(m, "synctotarget")) {
            if (!g_target_set) { alpaca_error(fd, qs, 1026, "target not set"); return 1; }
            sra = g_target_ra; sdec = g_target_dec;
        } else {
            double dv;
            if (!param(src, "RightAscension", v2, sizeof v2) || !parse_double_strict(v2, &dv)) {
                respond_400(fd, "bad RightAscension"); return 1;
            }
            if (dv < 0 || dv >= 24) { alpaca_error(fd, qs, 1025, "RA must be 0..24 h"); return 1; }
            sra = dv * 15.0;
            if (!param(src, "Declination", v2, sizeof v2) || !parse_double_strict(v2, &dv)) {
                respond_400(fd, "bad Declination"); return 1;
            }
            if (dv < -90 || dv > 90) { alpaca_error(fd, qs, 1025, "Dec must be -90..90"); return 1; }
            sdec = dv;
        }

        /* Repeated 530s wedge the motors. Refuse rather than risk the mount. */
        if (last_sync && (now - last_sync) < cooldown) {
            alpaca_error(fd, qs, 1025,
                "sync refused: repeated 530 alignment commands can wedge this "
                "mount's motors, so syncs are rate limited");
            return 1;
        }

        /* RA/Dec -> alt/az, then the 530 pair, which syncs BOTH axes. */
        utc_arg(ua, sizeof ua);
        snprintf(cmd, sizeof cmd,
            "%s/polaris-mount --lat %.6f --lon %.6f %s radec2altaz --ra %.6f --dec %.6f 2>/dev/null",
            g_astro, g_lat, g_lon, ua, sra, sdec);
        if (run_capture(cmd, out, sizeof out) == 0) {
            const char *q2 = strstr(out, "\"alt_deg\":");
            if (q2) alt = atof(q2 + 10);
            q2 = strstr(out, "\"az_deg\":");
            if (q2) az = atof(q2 + 9);
        }
        if (alt <= 0) { alpaca_error(fd, qs, 1025, "target is below the horizon"); return 1; }

        snprintf(cmd, sizeof cmd,
            "%s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f %s star-align --alt %.6f --az %.6f 2>&1",
            g_astro, g_mount_host, g_mount_port, g_lat, g_lon, ua, alt, az);
        run_capture(cmd, out, sizeof out);
        /* Let the mount apply the new model before we answer.
         *
         * A sync IS applied correctly -- told it it was 1.0 deg away, its
         * reported azimuth shifted +0.9983 deg -- but not instantly. Clients
         * read the position immediately after the call returns, and Conform saw
         * "synced to a position 3618 arcsec away" purely because it looked
         * before the mount had updated. Returning early is lying about when the
         * work finished. */
        { const char *e = getenv("SYNC_SETTLE_MS");
          long ms = (e && *e) ? atol(e) : 1500;
          if (ms > 0) usleep((useconds_t)(ms * 1000)); }
        last_sync = now;
        g_target_ra = sra; g_target_dec = sdec; g_target_set = 1;
        alpaca_value(fd, qs, "null");
        return 1;
    }
    if (!strcmp(m, "slewtocoordinates") || !strcmp(m, "slewtocoordinatesasync")) {
        char ra_s[64], dec_s[64], cmd[512], out[1024];
        const char *src = (body && *body) ? body : qs;
            /* PUT: body params are case-sensitive (see param_ci) */
        if (!param(src, "RightAscension", ra_s, sizeof ra_s) ||
            !param(src, "Declination", dec_s, sizeof dec_s)) {
            alpaca_error(fd, qs, 1025, "RightAscension/Declination required");
            return 1;
        }
        double ra_deg, dec_deg;
        char ua[64];
        char *endp = NULL;
        utc_arg(ua, sizeof ua);
        ra_deg = strtod(ra_s, &endp) * 15.0;          /* hours -> degrees */
        if (endp == ra_s) { alpaca_error(fd, qs, 1025, "RightAscension is not a number"); return 1; }
        endp = NULL;
        dec_deg = strtod(dec_s, &endp);
        if (endp == dec_s) { alpaca_error(fd, qs, 1025, "Declination is not a number"); return 1; }
        if (ra_deg < 0 || ra_deg >= 360 || dec_deg < -90 || dec_deg > 90) {
            alpaca_error(fd, qs, 1025, "coordinates out of range"); return 1;
        }
        if (!strcmp(m, "synctocoordinates"))
            snprintf(cmd, sizeof cmd,
                     "%s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f %s align --solved-ra %.6f --solved-dec %.6f 2>&1",
                     g_astro, g_mount_host, g_mount_port, g_lat, g_lon, ua, ra_deg, dec_deg);
        else
            snprintf(cmd, sizeof cmd,
                     "%s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f %s goto-radec --refine-arcmin 0.1 --ra %.6f --dec %.6f 2>&1",
                     g_astro, g_mount_host, g_mount_port, g_lat, g_lon, ua, ra_deg, dec_deg);
        /* The spec REQUIRES these to set the target properties; Conform reads
         * them back and got ValueNotSet. (My earlier edit for this silently
         * failed to apply -- I used replace() without asserting a match.) */
        g_target_ra = ra_deg; g_target_dec = dec_deg; g_target_set = 1;

        if (!strcmp(m, "slewtocoordinatesasync")) {
            /* Async MUST return immediately and leave Slewing true while the
             * goto runs. Running it inline took 8.2 s and reported Slewing
             * false, failing both the timing target and the state check. */
            pid_t pid = fork();
            if (pid == 0) { char o2[1024]; run_capture(cmd, o2, sizeof o2); _exit(0); }
            if (pid > 0) g_slew_pid = pid;
            else run_capture(cmd, out, sizeof out);   /* fork failed: do it inline */
        } else {
            run_capture(cmd, out, sizeof out);
        }
        alpaca_value(fd, qs, "null");
        return 1;
    }
    /* Mandatory whenever CanSlew / CanSync report True. Returning
     * NotImplemented for these while advertising the capability is a spec
     * violation, and ConformU flags every variant. They act on the stored
     * target, which is why TargetRA/Dec must be settable. */
    if (!strcmp(m, "slewtotarget") || !strcmp(m, "slewtotargetasync")) {
        char cmd[640], out[1024], ua[64];
        utc_arg(ua, sizeof ua);
        if (!g_target_set) {
            alpaca_error(fd, qs, 1026, "target not set");   /* ValueNotSet */
            return 1;
        }
        snprintf(cmd, sizeof cmd,
                     "%s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f %s goto-radec --refine-arcmin 0.1 --ra %.6f --dec %.6f 2>&1",
                     g_astro, g_mount_host, g_mount_port, g_lat, g_lon, ua, g_target_ra, g_target_dec);
        if (!strcmp(m, "slewtotargetasync")) {
            pid_t pid = fork();
            if (pid == 0) { char o2[1024]; run_capture(cmd, o2, sizeof o2); _exit(0); }
            if (pid > 0) g_slew_pid = pid;
            else run_capture(cmd, out, sizeof out);
        } else {
            run_capture(cmd, out, sizeof out);
        }
        alpaca_value(fd, qs, "null");
        return 1;
    }

    if (!strcmp(m, "abortslew")) {
        char cmd[256], out[512];
        if (g_slew_pid > 0) { kill(g_slew_pid, SIGTERM); g_slew_pid = -1; }
        snprintf(cmd, sizeof cmd, "%s/polaris-mount --host %s --port %d abort 2>&1", g_astro, g_mount_host, g_mount_port);
        run_capture(cmd, out, sizeof out);
        alpaca_value(fd, qs, "null");
        return 1;
    }

    /* VALID Alpaca members we do not implement must answer 200 with
     * ErrorNumber 1024 -- a client checks Can* and then expects a proper
     * NotImplemented, not an HTTP error. Returning 400 for these (my previous
     * over-correction) produced nine "Unexpected error" issues. Only a name
     * that is not in the spec at all is a malformed URL. */
    {
        static const char *known[] = {
            "park", "unpark", "setpark", "findhome", "moveaxis", "pulseguide",
            "slewtoaltaz", "slewtoaltazasync", "synctoaltaz",
            "action", "commandblind", "commandbool", "commandstring", "dispose",
            "devicestate", "connect", "disconnect", "connecting", NULL
        };
        int k;
        for (k = 0; known[k]; k++)
            if (!strcmp(m, known[k])) {
                alpaca_error(fd, qs, 1024, "not implemented");
                return 1;
            }
    }
    (void)v;
    respond_400(fd, "unknown method name");
    return 1;
}


/* Where is the mount pointing, right now?
 *
 * ONE implementation, shared by Alpaca and LX200. The first LX200 cut read only
 * the last plate-solve and reported RA 0 / Dec 0 until something solved, which
 * would draw the telescope at the vernal equinox in any planetarium app. Two
 * protocols answering the same question must not have two answers.
 *
 * Mount first (that is where it IS), last solve as a fallback. */
static int current_radec(double *ra, double *dec) {
    char cmd[512], out[512], raw[512], ub[64];
    double alt = 0, az = 0;
    *ra = 0; *dec = 0;
    snprintf(ub, sizeof ub, "--clock-offset %ld", tz_offset_sec());
    /* Do not ask an UNALIGNED mount where it is pointing: 518 never answers in
     * that state and polaris-mount waits out its timeout, so a client polling
     * position before the user has calibrated simply hangs. Fall back to the
     * last solve, which is the honest answer for "we cannot tell". */
    if (may_read_mount() && mount_pose(&alt, &az, raw, sizeof raw)) {
        snprintf(cmd, sizeof cmd,
            "%s/polaris-mount --lat %.6f --lon %.6f %s altaz2radec --alt %.6f --az %.6f 2>/dev/null",
            g_astro, g_lat, g_lon, ub, alt, az);
        if (run_capture(cmd, out, sizeof out) == 0) {
            const char *q2 = strstr(out, "\"ra_deg\":");
            if (q2) {
                *ra = atof(q2 + 9);
                q2 = strstr(out, "\"dec_deg\":");
                if (q2) *dec = atof(q2 + 10);
                return 1;
            }
        }
    }
    return last_solution(ra, dec);
}

/* ===========================================================================
 * LX200 over TCP
 *
 * WHY: Alpaca is not universally supported. Stellarium on macOS has NO Alpaca
 * support at all (verified: zero matches in the 26.2.0 binary) -- it speaks
 * INDI, RTS2, LX200 or its own protocol. LX200 is the smallest thing that
 * reaches Stellarium, SkySafari, KStars and most planetarium apps, and it is a
 * plain ASCII protocol, so it costs far less than an INDI driver.
 *
 * Implemented subset -- what those clients actually send:
 *     :GR#   get RA            -> "HH:MM:SS#"
 *     :GD#   get Dec           -> "sDD*MM:SS#"
 *     :Sr..# set target RA     -> "1" ok, "0" bad
 *     :Sd..# set target Dec    -> "1" ok, "0" bad
 *     :MS#   slew to target    -> "0" ok, "1<reason>#" refused
 *     :CM#   sync to target    -> "<text>#"
 *     :Q#    abort slew        -> (no reply)
 *     :GVP# :GVN# :GVD# :GVT#  product / firmware identification
 *     :Gt# :Gg#                site latitude / longitude
 *     :U#                      toggle precision (accepted, ignored)
 *
 * Each connection is handled in a forked child: LX200 clients hold the socket
 * open and poll once a second, which would otherwise block the HTTP server for
 * the entire session.
 * =========================================================================== */

static void lx_send(int fd, const char *s2) { send_all(fd, s2, strlen(s2)); }

/* degrees -> "HH:MM:SS" (RA) */
static void fmt_ra(double deg, char *out, size_t cap) {
    double h = deg / 15.0;
    int hh, mm, ss;
    while (h < 0) h += 24.0;
    while (h >= 24.0) h -= 24.0;
    hh = (int)h;
    mm = (int)((h - hh) * 60.0);
    ss = (int)(((h - hh) * 60.0 - mm) * 60.0 + 0.5);
    if (ss >= 60) { ss -= 60; mm++; }
    if (mm >= 60) { mm -= 60; hh = (hh + 1) % 24; }
    snprintf(out, cap, "%02d:%02d:%02d", hh, mm, ss);
}

/* degrees -> "sDD*MM:SS" (Dec) */
static void fmt_dec(double deg, char *out, size_t cap) {
    char sign = deg < 0 ? '-' : '+';
    int dd, mm, ss;
    double a = deg < 0 ? -deg : deg;
    dd = (int)a;
    mm = (int)((a - dd) * 60.0);
    ss = (int)(((a - dd) * 60.0 - mm) * 60.0 + 0.5);
    if (ss >= 60) { ss -= 60; mm++; }
    if (mm >= 60) { mm -= 60; dd++; }
    snprintf(out, cap, "%c%02d*%02d:%02d", sign, dd, mm, ss);
}

/* "HH:MM:SS" or "HH:MM.T" -> degrees; -1 on parse failure */
static double parse_ra(const char *s2) {
    int hh = 0, mm = 0; double ss = 0;
    if (sscanf(s2, "%d:%d:%lf", &hh, &mm, &ss) >= 2)
        return (hh + mm / 60.0 + ss / 3600.0) * 15.0;
    return -1.0;
}

/* "sDD*MM:SS" / "sDD:MM:SS" -> degrees; -999 on failure */
static double parse_dec(const char *s2) {
    int sign = 1, dd = 0, mm = 0; double ss = 0;
    const char *p2 = s2;
    if (*p2 == '+') p2++;
    else if (*p2 == '-') { sign = -1; p2++; }
    if (sscanf(p2, "%d%*[*:\xdf]%d:%lf", &dd, &mm, &ss) >= 2)
        return sign * (dd + mm / 60.0 + ss / 3600.0);
    if (sscanf(p2, "%d%*[*:\xdf]%d", &dd, &mm) == 2)
        return sign * (dd + mm / 60.0);
    return -999.0;
}

static void lx200_session(int fd) {
    char buf[512];
    double tgt_ra = 0, tgt_dec = 0;
    int have_ra = 0, have_dec = 0;
    size_t used = 0;

    for (;;) {
        ssize_t n = read(fd, buf + used, sizeof buf - 1 - used);
        char *p2;
        if (n <= 0) return;
        used += (size_t)n;
        buf[used] = 0;

        /* commands are ":CMD#"; process each complete one */
        while ((p2 = memchr(buf, '#', used)) != NULL) {
            char cmd[128];
            size_t len = (size_t)(p2 - buf);
            if (len >= sizeof cmd) len = sizeof cmd - 1;
            memcpy(cmd, buf, len); cmd[len] = 0;
            /* consume through the '#' */
            memmove(buf, p2 + 1, used - (size_t)(p2 - buf) - 1);
            used -= (size_t)(p2 - buf) + 1;
            buf[used] = 0;

            {
                const char *c = cmd;
                char out[128];
                while (*c == ':' || *c == ' ') c++;

                if (!strncmp(c, "GR", 2)) {
                    double ra = 0, dec = 0;
                    current_radec(&ra, &dec);
                    fmt_ra(ra, out, sizeof out);
                    strcat(out, "#"); lx_send(fd, out);
                } else if (!strncmp(c, "GD", 2)) {
                    double ra = 0, dec = 0;
                    current_radec(&ra, &dec);
                    fmt_dec(dec, out, sizeof out);
                    strcat(out, "#"); lx_send(fd, out);
                } else if (!strncmp(c, "Sr", 2)) {
                    double v = parse_ra(c + 2);
                    if (v >= 0) { tgt_ra = v; have_ra = 1; lx_send(fd, "1"); }
                    else lx_send(fd, "0");
                } else if (!strncmp(c, "Sd", 2)) {
                    double v = parse_dec(c + 2);
                    if (v > -999.0) { tgt_dec = v; have_dec = 1; lx_send(fd, "1"); }
                    else lx_send(fd, "0");
                } else if (!strncmp(c, "MS", 2)) {
                    if (!have_ra || !have_dec) {
                        lx_send(fd, "1target not set#");
                    } else {
                        char cm[512], o2[512];
                        snprintf(cm, sizeof cm,
                          "%s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f goto-radec --refine-arcmin 0.1 --ra %.6f --dec %.6f 2>&1",
                          g_astro, g_mount_host, g_mount_port, g_lat, g_lon, tgt_ra, tgt_dec);
                        run_capture(cm, o2, sizeof o2);
                        lx_send(fd, "0");          /* 0 = slew started */
                    }
                } else if (!strncmp(c, "CM", 2)) {
                    if (have_ra && have_dec) {
                        char cm[512], o2[512];
                        snprintf(cm, sizeof cm,
                          "%s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f align --solved-ra %.6f --solved-dec %.6f 2>&1",
                          g_astro, g_mount_host, g_mount_port, g_lat, g_lon, tgt_ra, tgt_dec);
                        run_capture(cm, o2, sizeof o2);
                    }
                    lx_send(fd, "Aligned#");
                } else if (!strncmp(c, "Q", 1)) {
                    char cm[256], o2[256];
                    snprintf(cm, sizeof cm, "%s/polaris-mount --host %s --port %d abort 2>&1", g_astro, g_mount_host, g_mount_port);
                    run_capture(cm, o2, sizeof o2);
                    /* :Q# has no reply */
                } else if (!strncmp(c, "GVP", 3)) { lx_send(fd, "Benro Polaris#");
                } else if (!strncmp(c, "GVN", 3)) { lx_send(fd, "1.0#");
                } else if (!strncmp(c, "GVD", 3)) { lx_send(fd, "polaris-httpd#");
                } else if (!strncmp(c, "GVT", 3)) { lx_send(fd, "00:00:00#");
                } else if (!strncmp(c, "Gt", 2)) {
                    fmt_dec(g_lat, out, sizeof out); strcat(out, "#"); lx_send(fd, out);
                } else if (!strncmp(c, "Gg", 2)) {
                    /* LX200 reports longitude POSITIVE WEST -- the opposite of
                     * the usual convention. Getting this backwards puts a
                     * client's horizon on the wrong side of the sky. */
                    fmt_dec(-g_lon, out, sizeof out); strcat(out, "#"); lx_send(fd, out);
                } else if (!strncmp(c, "U", 1)) {
                    /* precision toggle: accepted, we always send high precision */
                } else {
                    /* Unknown commands get no reply, which is what a real LX200
                     * does; clients probe with commands the mount may not have. */
                }
            }
        }
        if (used >= sizeof buf - 1) used = 0;      /* garbage; resync */
    }
}

/* ===========================================================================
 * INDI over TCP (port 7624)
 *
 * WHY, alongside Alpaca and LX200: KStars/Ekos and PHD2 are INDI-native, and
 * LX200 cannot express what they need for real imaging -- track state, sync as
 * distinct from slew, an async slew you can abort. INDI is an XML property
 * protocol over a persistent socket. Rather than pull in libindi (a C++ stack
 * with cfitsio/libnova that will not cross-compile on the debian:9 ARM
 * toolchain), this is a hand-rolled minimal INDI::Telescope, exactly the way the
 * Alpaca device above is hand-rolled -- no new dependency, same toolchain.
 *
 * It translates INDI's standard telescope properties to the SAME polaris-mount
 * commands the Alpaca and LX200 paths use (goto-radec to slew, align to sync,
 * abort to stop, current_radec to report). Like LX200, each client is a forked
 * child; position is pushed ~1 Hz on a select() timeout, and current_radec is
 * connection-safe at that rate (5 s mount_pose cache, and it never connects
 * while unaligned -- it falls back to the last solve).
 *
 * Implemented properties: CONNECTION, DRIVER_INFO, ON_COORD_SET,
 * EQUATORIAL_EOD_COORD, TELESCOPE_ABORT_MOTION, TELESCOPE_TRACK_STATE,
 * GEOGRAPHIC_COORD, TIME_UTC. Enough for Ekos to connect, slew, sync, track,
 * abort, and plot the mount.
 * =========================================================================== */

#define INDI_DEV "Benro Polaris"

static void indi_ts(char *out, size_t cap) {
    time_t t = utc_now();               /* device clock corrected to real UTC */
    struct tm g;
    if (gmtime_r(&t, &g)) strftime(out, cap, "%Y-%m-%dT%H:%M:%S", &g);
    else snprintf(out, cap, "2000-01-01T00:00:00");
}

static void indi_send(int fd, const char *fmt, ...) {
    char buf[2560];
    va_list ap; int n;
    va_start(ap, fmt);
    n = vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    send_all(fd, buf, (size_t)n < sizeof buf ? (size_t)n : sizeof buf - 1);
    send_all(fd, "\n", 1);
}

/* Extract one complete top-level XML element into `out`, removing it from buf.
 * Returns 1 on success, 0 if more bytes are needed. INDI messages do not nest a
 * tag inside another of the same name at top level, so a plain search for the
 * matching close tag is safe. */
static int indi_take(char *buf, size_t *used, char *out, size_t outcap) {
    size_t i = 0, ts, te, j, endpos, len;
    char tag[64]; size_t tl;
    while (i < *used && (buf[i]==' '||buf[i]=='\n'||buf[i]=='\r'||buf[i]=='\t')) i++;
    if (i >= *used) { if (i) { memmove(buf, buf+i, *used-i); *used-=i; } return 0; }
    if (buf[i] != '<') {                 /* junk before an element: drop a byte */
        memmove(buf, buf+i+1, *used-i-1); *used -= i+1; return 0;
    }
    ts = i+1; te = ts;
    while (te < *used && buf[te]!=' ' && buf[te]!='>' && buf[te]!='/' &&
           buf[te]!='\n' && buf[te]!='\r' && buf[te]!='\t') te++;
    if (te >= *used) return 0;
    tl = te - ts; if (tl >= sizeof tag) tl = sizeof tag - 1;
    memcpy(tag, buf+ts, tl); tag[tl] = 0;
    j = te;
    while (j < *used && buf[j] != '>') j++;
    if (j >= *used) return 0;            /* opening tag not finished */
    if (j > ts && buf[j-1] == '/') {
        endpos = j + 1;                  /* self-closing, e.g. <getProperties/> */
    } else {
        char close[72]; size_t cl, k; const char *cp = NULL;
        snprintf(close, sizeof close, "</%s>", tag);
        cl = strlen(close);
        for (k = j+1; k + cl <= *used; k++)
            if (!memcmp(buf+k, close, cl)) { cp = buf+k; break; }
        if (!cp) return 0;               /* close tag not arrived yet */
        endpos = (size_t)(cp - buf) + cl;
    }
    len = endpos - i;
    if (len >= outcap) { memmove(buf, buf+endpos, *used-endpos); *used-=endpos; return 0; }
    memcpy(out, buf+i, len); out[len] = 0;
    memmove(buf, buf+endpos, *used-endpos); *used -= endpos;
    return 1;
}

/* key="val" / key='val' attribute lookup within one element. */
static int indi_attr(const char *el, const char *key, char *out, size_t cap) {
    char pat[64]; const char *p; char q; size_t o = 0;
    snprintf(pat, sizeof pat, "%s=", key);
    for (p = strstr(el, pat); p; p = strstr(p+1, pat))
        if (p == el || p[-1]==' ' || p[-1]=='\t' || p[-1]=='\n') break;
    if (!p) { if (cap) out[0]=0; return 0; }
    p += strlen(pat);
    if (*p!='"' && *p!='\'') { if (cap) out[0]=0; return 0; }
    q = *p++;
    while (*p && *p!=q && o+1<cap) out[o++]=*p++;
    out[o]=0; return 1;
}

/* Value of a child <childtag name="name">VALUE</childtag>. */
static int indi_one(const char *el, const char *childtag, const char *name,
                    char *out, size_t cap) {
    const char *p = el, *gt, *v; char open[24], seg[256], nm[64]; size_t sl, o;
    snprintf(open, sizeof open, "<%s", childtag);
    while ((p = strstr(p, open)) != NULL) {
        gt = strchr(p, '>'); if (!gt) break;
        sl = (size_t)(gt - p); if (sl >= sizeof seg) sl = sizeof seg - 1;
        memcpy(seg, p, sl); seg[sl] = 0;
        if (indi_attr(seg, "name", nm, sizeof nm) && !strcmp(nm, name)) {
            v = gt + 1; o = 0;
            while (*v && *v != '<' && o+1 < cap) out[o++] = *v++;
            while (o > 0 && (out[o-1]==' '||out[o-1]=='\n'||out[o-1]=='\r'||out[o-1]=='\t')) o--;
            out[o] = 0;
            { char *s = out; while (*s==' '||*s=='\n'||*s=='\r'||*s=='\t') s++;
              if (s != out) memmove(out, s, strlen(s)+1); }
            return 1;
        }
        p = gt + 1;
    }
    if (cap) out[0] = 0;
    return 0;
}

static double indi_lon360(void) {
    double l = g_lon; while (l < 0) l += 360; while (l >= 360) l -= 360; return l;
}

/* Push the current pointing. `busy` sets the vector state (slewing vs settled). */
static void indi_push_coord(int fd, int busy) {
    double ra = 0, dec = 0; char ts[32];
    current_radec(&ra, &dec);
    indi_ts(ts, sizeof ts);
    indi_send(fd,
        "<setNumberVector device='%s' name='EQUATORIAL_EOD_COORD' state='%s' timestamp='%s'>"
        "<oneNumber name='RA'>%.6f</oneNumber>"
        "<oneNumber name='DEC'>%.6f</oneNumber>"
        "</setNumberVector>",
        INDI_DEV, busy ? "Busy" : "Ok", ts, ra/15.0, dec);
}

static void indi_def_all(int fd) {
    char ts[32], utc[32]; double ra = 0, dec = 0; int trk = 0, mode = -1, tk = -1;
    indi_ts(ts, sizeof ts); indi_ts(utc, sizeof utc);
    current_radec(&ra, &dec);
    if (log_state(&mode, &tk) && tk >= 0) trk = (tk == 1);

    indi_send(fd,
      "<defSwitchVector device='%s' name='CONNECTION' label='Connection' group='Main Control' state='Ok' perm='rw' rule='OneOfMany' timeout='60' timestamp='%s'>"
      "<defSwitch name='CONNECT' label='Connect'>On</defSwitch>"
      "<defSwitch name='DISCONNECT' label='Disconnect'>Off</defSwitch></defSwitchVector>", INDI_DEV, ts);
    indi_send(fd,
      "<defTextVector device='%s' name='DRIVER_INFO' label='Driver Info' group='General Info' state='Ok' perm='ro' timeout='60' timestamp='%s'>"
      "<defText name='DRIVER_NAME' label='Name'>Benro Polaris</defText>"
      "<defText name='DRIVER_EXEC' label='Exec'>polaris-httpd</defText>"
      "<defText name='DRIVER_VERSION' label='Version'>1.0</defText>"
      "<defText name='DRIVER_INTERFACE' label='Interface'>1</defText></defTextVector>", INDI_DEV, ts);
    indi_send(fd,
      "<defSwitchVector device='%s' name='ON_COORD_SET' label='On Set' group='Main Control' state='Ok' perm='rw' rule='OneOfMany' timeout='60' timestamp='%s'>"
      "<defSwitch name='TRACK' label='Track'>On</defSwitch>"
      "<defSwitch name='SLEW' label='Slew'>Off</defSwitch>"
      "<defSwitch name='SYNC' label='Sync'>Off</defSwitch></defSwitchVector>", INDI_DEV, ts);
    indi_send(fd,
      "<defNumberVector device='%s' name='EQUATORIAL_EOD_COORD' label='Eq. Coordinates' group='Main Control' state='Ok' perm='rw' timeout='60' timestamp='%s'>"
      "<defNumber name='RA' label='RA (hh:mm:ss)' format='%%010.6m' min='0' max='24' step='0'>%.6f</defNumber>"
      "<defNumber name='DEC' label='DEC (dd:mm:ss)' format='%%010.6m' min='-90' max='90' step='0'>%.6f</defNumber></defNumberVector>",
      INDI_DEV, ts, ra/15.0, dec);
    indi_send(fd,
      "<defSwitchVector device='%s' name='TELESCOPE_ABORT_MOTION' label='Abort Motion' group='Main Control' state='Ok' perm='rw' rule='AtMostOne' timeout='60' timestamp='%s'>"
      "<defSwitch name='ABORT' label='Abort'>Off</defSwitch></defSwitchVector>", INDI_DEV, ts);
    indi_send(fd,
      "<defSwitchVector device='%s' name='TELESCOPE_TRACK_STATE' label='Tracking' group='Main Control' state='Ok' perm='rw' rule='OneOfMany' timeout='60' timestamp='%s'>"
      "<defSwitch name='TRACK_ON' label='On'>%s</defSwitch>"
      "<defSwitch name='TRACK_OFF' label='Off'>%s</defSwitch></defSwitchVector>",
      INDI_DEV, ts, trk?"On":"Off", trk?"Off":"On");
    indi_send(fd,
      "<defNumberVector device='%s' name='GEOGRAPHIC_COORD' label='Location' group='Site' state='Ok' perm='rw' timeout='60' timestamp='%s'>"
      "<defNumber name='LAT' label='Lat (dd:mm:ss)' format='%%010.6m' min='-90' max='90' step='0'>%.6f</defNumber>"
      "<defNumber name='LONG' label='Lon (dd:mm:ss)' format='%%010.6m' min='0' max='360' step='0'>%.6f</defNumber>"
      "<defNumber name='ELEV' label='Elevation (m)' format='%%g' min='-200' max='10000' step='0'>%.0f</defNumber></defNumberVector>",
      INDI_DEV, ts, g_lat, indi_lon360(), g_site_elev);
    indi_send(fd,
      "<defTextVector device='%s' name='TIME_UTC' label='UTC' group='Site' state='Ok' perm='rw' timeout='60' timestamp='%s'>"
      "<defText name='UTC' label='UTC Time'>%s</defText>"
      "<defText name='OFFSET' label='UTC Offset'>0</defText></defTextVector>", INDI_DEV, ts, utc);
    indi_send(fd,
      "<defSwitchVector device='%s' name='TELESCOPE_PARK' label='Parking' group='Main Control' state='Ok' perm='rw' rule='OneOfMany' timeout='60' timestamp='%s'>"
      "<defSwitch name='PARK' label='Park'>Off</defSwitch>"
      "<defSwitch name='UNPARK' label='UnPark'>On</defSwitch></defSwitchVector>", INDI_DEV, ts);
    /* Pulse guiding: the mount's a goto not an ST4, so these jog an axis briefly
     * -- PHD2/Ekos calibrate the rate themselves. */
    indi_send(fd,
      "<defNumberVector device='%s' name='TELESCOPE_TIMED_GUIDE_NS' label='Guide N/S' group='Guide' state='Idle' perm='rw' timeout='60' timestamp='%s'>"
      "<defNumber name='TIMED_GUIDE_N' label='N (ms)' format='%%g' min='0' max='60000' step='10'>0</defNumber>"
      "<defNumber name='TIMED_GUIDE_S' label='S (ms)' format='%%g' min='0' max='60000' step='10'>0</defNumber></defNumberVector>", INDI_DEV, ts);
    indi_send(fd,
      "<defNumberVector device='%s' name='TELESCOPE_TIMED_GUIDE_WE' label='Guide W/E' group='Guide' state='Idle' perm='rw' timeout='60' timestamp='%s'>"
      "<defNumber name='TIMED_GUIDE_W' label='W (ms)' format='%%g' min='0' max='60000' step='10'>0</defNumber>"
      "<defNumber name='TIMED_GUIDE_E' label='E (ms)' format='%%g' min='0' max='60000' step='10'>0</defNumber></defNumberVector>", INDI_DEV, ts);
}

static void indi_mount(const char *sub, double ra_deg, double dec_deg) {
    char cmd[512], out[512], ub[64];
    if (!strcmp(sub, "abort")) {
        snprintf(cmd, sizeof cmd, "%s/polaris-mount --host %s --port %d abort 2>&1",
                 g_astro, g_mount_host, g_mount_port);
        run_capture(cmd, out, sizeof out); return;
    }
    utc_arg(ub, sizeof ub);
    if (!strcmp(sub, "sync"))
        snprintf(cmd, sizeof cmd,
            "timeout -t 25 %s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f %s "
            "align --solved-ra %.6f --solved-dec %.6f >/dev/null 2>&1",
            g_astro, g_mount_host, g_mount_port, g_lat, g_lon, ub, ra_deg, dec_deg);
    else   /* slew: run in the BACKGROUND so ABORT stays responsive */
        snprintf(cmd, sizeof cmd,
            "timeout -t 60 %s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f %s "
            "goto-radec --refine-arcmin 0.1 --ra %.6f --dec %.6f >/dev/null 2>&1 &",
            g_astro, g_mount_host, g_mount_port, g_lat, g_lon, ub, ra_deg, dec_deg);
    if (system(cmd) == -1) {}
}

/* Sidereal tracking on/off, the honest way -- polaris-mount has a `track`
 * subcommand (531). */
static void indi_track(int on) {
    char cmd[400], out[256];
    snprintf(cmd, sizeof cmd,
        "%s/polaris-mount --host %s --port %d track %s >/dev/null 2>&1",
        g_astro, g_mount_host, g_mount_port, on ? "on" : "off");
    run_capture(cmd, out, sizeof out);
}

/* A guide pulse: jog one gimbal axis at a low speed for `ms` milliseconds, then
 * stop. `opcode` is 513 (RA/pan/HADJ) or 514 (Dec/tilt/VADJ); `sign` picks the
 * direction. The Polaris is a goto mount, not an ST4 one, so this is an
 * approximation -- but PHD2/Ekos calibrate it by pulsing and measuring, so a
 * consistent small nudge per ms is all it needs. Blocks the session for the
 * pulse, which is what a client expects of a timed guide. */
#define INDI_GUIDE_SPEED 150
static void indi_pulse(int opcode, int sign, int ms) {
    char cmd[400], out[256];
    if (ms <= 0) return;
    if (ms > 5000) ms = 5000;                    /* a runaway pulse is a bug */
    snprintf(cmd, sizeof cmd,
        "%s/polaris-mount --host %s --port %d send --msg '1&%d&3&speed:%d;' >/dev/null 2>&1",
        g_astro, g_mount_host, g_mount_port, opcode, sign < 0 ? -INDI_GUIDE_SPEED : INDI_GUIDE_SPEED);
    run_capture(cmd, out, sizeof out);
    usleep((useconds_t)ms * 1000);
    snprintf(cmd, sizeof cmd,
        "%s/polaris-mount --host %s --port %d send --msg '1&%d&3&speed:0;' >/dev/null 2>&1",
        g_astro, g_mount_host, g_mount_port, opcode);
    run_capture(cmd, out, sizeof out);
}

/* ---- INDI CCD (a second device, so Ekos sees a camera too) ----------------
 *
 * The image is the head's live-view MJPEG frame, grabbed as a single JPEG from
 * :8080/?action=stream -- the SAME source the plate solver uses. That is a
 * deliberate, honest choice: the head REFUSES an externally-triggered shutter in
 * astro mode (opcode 264 is ignored while tracking; solve-now.sh documents this),
 * so a mode-independent capture has to come from live view. It is a real,
 * solvable frame (framing, plate-solving, EAA); full-res light frames are still
 * taken through the Benro app / the camera, as they must be. */
#define INDI_CAM "Benro Polaris Camera"

static const char B64[] =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
static size_t base64_encode(const unsigned char *in, size_t n, char *out, size_t cap) {
    size_t i, o = 0;
    for (i = 0; i + 3 <= n; i += 3) {
        if (o + 4 >= cap) break;
        out[o++] = B64[in[i] >> 2];
        out[o++] = B64[((in[i] & 3) << 4) | (in[i+1] >> 4)];
        out[o++] = B64[((in[i+1] & 15) << 2) | (in[i+2] >> 6)];
        out[o++] = B64[in[i+2] & 63];
    }
    if (i < n && o + 4 < cap) {
        unsigned a = in[i], b = (i+1 < n) ? in[i+1] : 0;
        out[o++] = B64[a >> 2];
        out[o++] = B64[((a & 3) << 4) | (b >> 4)];
        out[o++] = (i+1 < n) ? B64[(b & 15) << 2] : '=';
        out[o++] = '=';
    }
    out[o] = 0;
    return o;
}

/* Grab one live-view JPEG to `path`. Returns its byte size, or 0. */
static long indi_ccd_grab(const char *path) {
    return liveview_grab(path, 8000);
}

/* Read a JPEG and push it as the CCD1 BLOB (base64). Handles a large frame by
 * sending the base64 straight to the socket rather than through indi_send. */
static void indi_send_blob(int fd, const char *path, long sz) {
    FILE *f; unsigned char *raw; char *b64, hdr[256], ts[32]; size_t bl;
    if (sz <= 0 || sz > 6*1024*1024) return;
    f = fopen(path, "rb"); if (!f) return;
    raw = malloc((size_t)sz);
    if (!raw) { fclose(f); return; }
    if (fread(raw, 1, (size_t)sz, f) != (size_t)sz) { free(raw); fclose(f); return; }
    fclose(f);
    b64 = malloc(((size_t)sz/3 + 1) * 4 + 8);
    if (!b64) { free(raw); return; }
    bl = base64_encode(raw, (size_t)sz, b64, ((size_t)sz/3 + 1) * 4 + 8);
    free(raw);
    indi_ts(ts, sizeof ts);
    snprintf(hdr, sizeof hdr,
        "<setBLOBVector device='%s' name='CCD1' state='Ok' timestamp='%s'>"
        "<oneBLOB name='CCD1' size='%ld' format='.jpg'>", INDI_CAM, ts, sz);
    send_all(fd, hdr, strlen(hdr));
    send_all(fd, b64, bl);
    send_all(fd, "</oneBLOB></setBLOBVector>\n", 26);
    free(b64);
}

static void indi_def_cam(int fd) {
    char ts[32]; indi_ts(ts, sizeof ts);
    indi_send(fd,
      "<defSwitchVector device='%s' name='CONNECTION' label='Connection' group='Main Control' state='Ok' perm='rw' rule='OneOfMany' timeout='60' timestamp='%s'>"
      "<defSwitch name='CONNECT' label='Connect'>On</defSwitch>"
      "<defSwitch name='DISCONNECT' label='Disconnect'>Off</defSwitch></defSwitchVector>", INDI_CAM, ts);
    indi_send(fd,
      "<defTextVector device='%s' name='DRIVER_INFO' label='Driver Info' group='General Info' state='Ok' perm='ro' timeout='60' timestamp='%s'>"
      "<defText name='DRIVER_NAME' label='Name'>Benro Polaris Camera</defText>"
      "<defText name='DRIVER_EXEC' label='Exec'>polaris-httpd</defText>"
      "<defText name='DRIVER_VERSION' label='Version'>1.0</defText>"
      "<defText name='DRIVER_INTERFACE' label='Interface'>2</defText></defTextVector>", INDI_CAM, ts);
    indi_send(fd,
      "<defNumberVector device='%s' name='CCD_EXPOSURE' label='Expose' group='Main Control' state='Idle' perm='rw' timeout='60' timestamp='%s'>"
      "<defNumber name='CCD_EXPOSURE_VALUE' label='Duration (s)' format='%%.3f' min='0' max='3600' step='0.1'>1</defNumber></defNumberVector>", INDI_CAM, ts);
    indi_send(fd,
      "<defSwitchVector device='%s' name='CCD_ABORT_EXPOSURE' label='Abort' group='Main Control' state='Idle' perm='rw' rule='AtMostOne' timeout='60' timestamp='%s'>"
      "<defSwitch name='ABORT' label='Abort'>Off</defSwitch></defSwitchVector>", INDI_CAM, ts);
    indi_send(fd,
      "<defNumberVector device='%s' name='CCD_INFO' label='CCD Information' group='Image Info' state='Ok' perm='ro' timeout='60' timestamp='%s'>"
      "<defNumber name='CCD_MAX_X' label='Max X' format='%%g' min='1' max='40000' step='1'>960</defNumber>"
      "<defNumber name='CCD_MAX_Y' label='Max Y' format='%%g' min='1' max='40000' step='1'>640</defNumber>"
      "<defNumber name='CCD_PIXEL_SIZE' label='Pixel (um)' format='%%g' min='0' max='100' step='0'>4</defNumber>"
      "<defNumber name='CCD_PIXEL_SIZE_X' label='Pixel X' format='%%g' min='0' max='100' step='0'>4</defNumber>"
      "<defNumber name='CCD_PIXEL_SIZE_Y' label='Pixel Y' format='%%g' min='0' max='100' step='0'>4</defNumber>"
      "<defNumber name='CCD_BITSPERPIXEL' label='Bits' format='%%g' min='8' max='16' step='0'>8</defNumber></defNumberVector>", INDI_CAM, ts);
    indi_send(fd,
      "<defBLOBVector device='%s' name='CCD1' label='Image' group='Image Info' state='Ok' perm='ro' timeout='60' timestamp='%s'>"
      "<defBLOB name='CCD1' label='Image'/></defBLOBVector>", INDI_CAM, ts);
}

static void indi_session(int fd) {
    char buf[8192]; size_t used = 0;
    int coord_mode = 0;          /* 0 track, 1 slew, 2 sync                 */
    int slewing = 0; double tgt_ra_h = 0, tgt_dec = 0, slew_started = 0;

    for (;;) {
        fd_set rf; struct timeval tv; int s;
        FD_ZERO(&rf); FD_SET(fd, &rf);
        tv.tv_sec = 1; tv.tv_usec = 0;
        s = select(fd + 1, &rf, NULL, NULL, &tv);
        if (s < 0) { if (errno == EINTR) continue; return; }

        if (s > 0 && FD_ISSET(fd, &rf)) {
            char el[8192];
            ssize_t n = read(fd, buf + used, sizeof buf - 1 - used);
            if (n <= 0) return;
            used += (size_t)n; buf[used] = 0;
            while (indi_take(buf, &used, el, sizeof el)) {
                char pname[64], v1[64], v2[64], dev[64], ts[32];
                int is_cam;
                indi_ts(ts, sizeof ts);
                indi_attr(el, "device", dev, sizeof dev);
                is_cam = !strcmp(dev, INDI_CAM);
                if (!strncmp(el, "<getProperties", 14)) {
                    indi_def_all(fd);        /* mount */
                    indi_def_cam(fd);        /* camera */
                    indi_push_coord(fd, slewing);
                } else if (is_cam && !strncmp(el, "<newNumberVector", 16) &&
                           (indi_attr(el, "name", pname, sizeof pname), !strcmp(pname, "CCD_EXPOSURE"))) {
                    /* Take a frame: grab a live-view JPEG and push it as CCD1. */
                    char jpg[64], expo[24];
                    double t = indi_one(el, "oneNumber", "CCD_EXPOSURE_VALUE", v1, sizeof v1) ? atof(v1) : 1;
                    long sz;
                    snprintf(expo, sizeof expo, "%.3f", t);
                    indi_send(fd, "<setNumberVector device='%s' name='CCD_EXPOSURE' state='Busy' timestamp='%s'>"
                        "<oneNumber name='CCD_EXPOSURE_VALUE'>%s</oneNumber></setNumberVector>", INDI_CAM, ts, expo);
                    snprintf(jpg, sizeof jpg, "/tmp/indi-ccd-%d.jpg", (int)getpid());
                    sz = indi_ccd_grab(jpg);
                    if (sz > 0) {
                        indi_send_blob(fd, jpg, sz);
                        indi_send(fd, "<setNumberVector device='%s' name='CCD_EXPOSURE' state='Ok' timestamp='%s'>"
                            "<oneNumber name='CCD_EXPOSURE_VALUE'>0</oneNumber></setNumberVector>", INDI_CAM, ts);
                    } else {
                        indi_send(fd, "<setNumberVector device='%s' name='CCD_EXPOSURE' state='Alert' timestamp='%s'>"
                            "<oneNumber name='CCD_EXPOSURE_VALUE'>0</oneNumber></setNumberVector>", INDI_CAM, ts);
                        indi_send(fd, "<message device='%s' timestamp='%s' message='live view did not return a frame — turn preview on'/>", INDI_CAM, ts);
                    }
                    unlink(jpg);
                } else if (is_cam && !strncmp(el, "<newSwitchVector", 16)) {
                    indi_attr(el, "name", pname, sizeof pname);
                    if (!strcmp(pname, "CONNECTION"))
                        indi_send(fd, "<setSwitchVector device='%s' name='CONNECTION' state='Ok' timestamp='%s'>"
                            "<oneSwitch name='CONNECT'>On</oneSwitch><oneSwitch name='DISCONNECT'>Off</oneSwitch>"
                            "</setSwitchVector>", INDI_CAM, ts);
                    else if (!strcmp(pname, "CCD_ABORT_EXPOSURE"))
                        indi_send(fd, "<setSwitchVector device='%s' name='CCD_ABORT_EXPOSURE' state='Ok' timestamp='%s'>"
                            "<oneSwitch name='ABORT'>Off</oneSwitch></setSwitchVector>", INDI_CAM, ts);
                } else if (!strncmp(el, "<newSwitchVector", 16)) {
                    indi_attr(el, "name", pname, sizeof pname);
                    if (!strcmp(pname, "ON_COORD_SET")) {
                        if (indi_one(el, "oneSwitch", "SYNC", v1, sizeof v1) && !strcmp(v1,"On")) coord_mode = 2;
                        else if (indi_one(el, "oneSwitch", "SLEW", v1, sizeof v1) && !strcmp(v1,"On")) coord_mode = 1;
                        else coord_mode = 0;
                        indi_send(fd, "<setSwitchVector device='%s' name='ON_COORD_SET' state='Ok' timestamp='%s'>"
                            "<oneSwitch name='TRACK'>%s</oneSwitch><oneSwitch name='SLEW'>%s</oneSwitch>"
                            "<oneSwitch name='SYNC'>%s</oneSwitch></setSwitchVector>", INDI_DEV, ts,
                            coord_mode==0?"On":"Off", coord_mode==1?"On":"Off", coord_mode==2?"On":"Off");
                    } else if (!strcmp(pname, "TELESCOPE_ABORT_MOTION")) {
                        indi_mount("abort", 0, 0); slewing = 0;
                        indi_send(fd, "<setSwitchVector device='%s' name='TELESCOPE_ABORT_MOTION' state='Ok' timestamp='%s'>"
                            "<oneSwitch name='ABORT'>Off</oneSwitch></setSwitchVector>", INDI_DEV, ts);
                        indi_push_coord(fd, 0);
                    } else if (!strcmp(pname, "TELESCOPE_TRACK_STATE")) {
                        int on = indi_one(el, "oneSwitch", "TRACK_ON", v1, sizeof v1) && !strcmp(v1,"On");
                        indi_track(on);          /* real sidereal tracking (531) */
                        indi_send(fd, "<setSwitchVector device='%s' name='TELESCOPE_TRACK_STATE' state='Ok' timestamp='%s'>"
                            "<oneSwitch name='TRACK_ON'>%s</oneSwitch><oneSwitch name='TRACK_OFF'>%s</oneSwitch>"
                            "</setSwitchVector>", INDI_DEV, ts, on?"On":"Off", on?"Off":"On");
                    } else if (!strcmp(pname, "TELESCOPE_PARK")) {
                        int park = indi_one(el, "oneSwitch", "PARK", v1, sizeof v1) && !strcmp(v1,"On");
                        /* Park = stop moving: tracking off and any slew aborted.
                         * The Polaris has no safe motorised stow-to-home we can
                         * command, so park does not slew -- it makes the mount
                         * stationary, which is the part that matters. */
                        if (park) { indi_track(0); indi_mount("abort", 0, 0); slewing = 0; }
                        indi_send(fd, "<setSwitchVector device='%s' name='TELESCOPE_PARK' state='Ok' timestamp='%s'>"
                            "<oneSwitch name='PARK'>%s</oneSwitch><oneSwitch name='UNPARK'>%s</oneSwitch>"
                            "</setSwitchVector>", INDI_DEV, ts, park?"On":"Off", park?"Off":"On");
                    } else if (!strcmp(pname, "CONNECTION")) {
                        indi_send(fd, "<setSwitchVector device='%s' name='CONNECTION' state='Ok' timestamp='%s'>"
                            "<oneSwitch name='CONNECT'>On</oneSwitch><oneSwitch name='DISCONNECT'>Off</oneSwitch>"
                            "</setSwitchVector>", INDI_DEV, ts);
                    }
                } else if (!strncmp(el, "<newNumberVector", 16)) {
                    indi_attr(el, "name", pname, sizeof pname);
                    if (!strcmp(pname, "EQUATORIAL_EOD_COORD")) {
                        if (indi_one(el, "oneNumber", "RA", v1, sizeof v1) &&
                            indi_one(el, "oneNumber", "DEC", v2, sizeof v2)) {
                            tgt_ra_h = atof(v1); tgt_dec = atof(v2);
                            if (coord_mode == 2) {
                                indi_mount("sync", tgt_ra_h*15.0, tgt_dec);
                                slewing = 0; indi_push_coord(fd, 0);
                            } else {
                                indi_mount("slew", tgt_ra_h*15.0, tgt_dec);
                                slewing = 1; slew_started = stage2_now_ms();
                                indi_send(fd, "<setNumberVector device='%s' name='EQUATORIAL_EOD_COORD' state='Busy' timestamp='%s'>"
                                    "<oneNumber name='RA'>%.6f</oneNumber><oneNumber name='DEC'>%.6f</oneNumber>"
                                    "</setNumberVector>", INDI_DEV, ts, tgt_ra_h, tgt_dec);
                            }
                        }
                    } else if (!strcmp(pname, "TELESCOPE_TIMED_GUIDE_NS")) {
                        double gn = 0, gs = 0;
                        if (indi_one(el, "oneNumber", "TIMED_GUIDE_N", v1, sizeof v1)) gn = atof(v1);
                        if (indi_one(el, "oneNumber", "TIMED_GUIDE_S", v2, sizeof v2)) gs = atof(v2);
                        if (gn > 0) indi_pulse(514, +1, (int)gn);          /* Dec = tilt (514) */
                        else if (gs > 0) indi_pulse(514, -1, (int)gs);
                        indi_send(fd, "<setNumberVector device='%s' name='TELESCOPE_TIMED_GUIDE_NS' state='Ok' timestamp='%s'>"
                            "<oneNumber name='TIMED_GUIDE_N'>0</oneNumber><oneNumber name='TIMED_GUIDE_S'>0</oneNumber></setNumberVector>", INDI_DEV, ts);
                    } else if (!strcmp(pname, "TELESCOPE_TIMED_GUIDE_WE")) {
                        double gw = 0, ge = 0;
                        if (indi_one(el, "oneNumber", "TIMED_GUIDE_W", v1, sizeof v1)) gw = atof(v1);
                        if (indi_one(el, "oneNumber", "TIMED_GUIDE_E", v2, sizeof v2)) ge = atof(v2);
                        if (gw > 0) indi_pulse(513, +1, (int)gw);          /* RA = pan (513) */
                        else if (ge > 0) indi_pulse(513, -1, (int)ge);
                        indi_send(fd, "<setNumberVector device='%s' name='TELESCOPE_TIMED_GUIDE_WE' state='Ok' timestamp='%s'>"
                            "<oneNumber name='TIMED_GUIDE_W'>0</oneNumber><oneNumber name='TIMED_GUIDE_E'>0</oneNumber></setNumberVector>", INDI_DEV, ts);
                    } else if (!strcmp(pname, "GEOGRAPHIC_COORD")) {
                        if (indi_one(el, "oneNumber", "LAT", v1, sizeof v1)) g_lat = atof(v1);
                        if (indi_one(el, "oneNumber", "LONG", v2, sizeof v2)) {
                            double L = atof(v2); if (L > 180) L -= 360; g_lon = L;
                        }
                        if (indi_one(el, "oneNumber", "ELEV", v1, sizeof v1)) g_site_elev = atof(v1);
                        g_have_pos = 1;
                        indi_send(fd, "<setNumberVector device='%s' name='GEOGRAPHIC_COORD' state='Ok' timestamp='%s'>"
                            "<oneNumber name='LAT'>%.6f</oneNumber><oneNumber name='LONG'>%.6f</oneNumber>"
                            "<oneNumber name='ELEV'>%.0f</oneNumber></setNumberVector>",
                            INDI_DEV, ts, g_lat, indi_lon360(), g_site_elev);
                    }
                } else if (!strncmp(el, "<newTextVector", 14)) {
                    indi_attr(el, "name", pname, sizeof pname);
                    if (!strcmp(pname, "TIME_UTC"))     /* accepted; device clock is separate */
                        indi_send(fd, "<setTextVector device='%s' name='TIME_UTC' state='Ok' timestamp='%s'/>", INDI_DEV, ts);
                }
                /* <enableBLOB> and anything else: ignored, as a driver may. */
            }
        } else {
            /* 1 Hz: a slew settles when the pointing is within ~0.05 h / 0.5 deg
             * of the target, or after 60 s; then the vector goes Ok. */
            if (slewing) {
                double ra = 0, dec = 0; current_radec(&ra, &dec);
                double dra = fabs(ra/15.0 - tgt_ra_h), ddec = fabs(dec - tgt_dec);
                if (dra > 12) dra = 24 - dra;
                if ((dra < 0.05 && ddec < 0.5) || stage2_now_ms() - slew_started > 60000)
                    slewing = 0;
            }
            indi_push_coord(fd, slewing);
        }
        if (used >= sizeof buf - 1) used = 0;   /* oversized garbage; resync */
    }
}

/* --------------------------------------------------------------- web page */
static const char PAGE[] =
"<!doctype html><html><head><meta charset=utf-8>"
"<meta name=viewport content='width=device-width,initial-scale=1,viewport-fit=cover'>"
"<title>Polaris Plate Solver</title>"
"<link rel=icon href='/icon.svg' type='image/svg+xml'>"
"<link rel='apple-touch-icon' href='/icon.svg'>"
"<meta name='apple-mobile-web-app-capable' content='yes'>"
"<meta name='apple-mobile-web-app-status-bar-style' content='black-translucent'>"
"<meta name='apple-mobile-web-app-title' content='Polaris'>"
"<meta name='theme-color' content='#0b0e14'>"
"<style>"
":root{--bg:#0b0e14;--fg:#e6e6e6;--dim:#8b93a7;--acc:#5aa9e6;--ok:#4caf50;--err:#e05252;--card:#151a23}"
"*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);"
"font:15px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
"padding:16px;padding:max(16px,env(safe-area-inset-top)) 16px 24px}"
"h1{font-size:19px;margin:0 0 14px;display:flex;align-items:center;gap:10px}"
"h1 img{width:26px;height:26px;border-radius:6px}"
"h2{font-size:13px;text-transform:uppercase;"
"letter-spacing:.08em;color:var(--dim);margin:0 0 8px}"
".card{background:var(--card);border-radius:12px;padding:14px;margin-bottom:12px;"
"border:1px solid #1e2532}"
/* WIDE SCREENS: a single 640px column wastes a desktop. Masonry-ish columns
 * keep the cards readable without stretching tables and charts to absurd
 * widths, and it degrades to one column on a phone with no media-query
 * gymnastics. */
"@media(min-width:900px){body{max-width:1400px;margin:0 auto}"
".wrap{column-count:2;column-gap:14px}"
".card{break-inside:avoid;-webkit-column-break-inside:avoid;display:inline-block;width:100%}}"
"@media(min-width:1500px){.wrap{column-count:3}}"
".row{display:flex;justify-content:space-between;gap:12px;padding:3px 0}"
".row span:last-child{font-variant-numeric:tabular-nums;text-align:right}"
"button{background:var(--acc);color:#04121f;border:0;border-radius:8px;padding:11px 16px;"
"font-size:15px;font-weight:600;cursor:pointer;margin:4px 6px 4px 0}"
"button.alt{background:#2c3444;color:var(--fg)}button:disabled{opacity:.45;cursor:default}"
"pre{background:#0a0d13;border-radius:8px;padding:10px;overflow:auto;max-height:260px;"
"font-size:12px;margin:0;white-space:pre-wrap;word-break:break-word}"
".s{display:inline-block;padding:2px 9px;border-radius:20px;font-size:12px;font-weight:600}"
".s.running{background:#3a3410;color:#e8c547}.s.done{background:#12331a;color:var(--ok)}"
".s.failed{background:#3a1414;color:var(--err)}.s.idle{background:#232a36;color:var(--dim)}"
"</style></head><body>"
"<h1><img src='/icon.svg' alt=''>Benro Polaris &mdash; Plate Solver</h1>"
"<div class=wrap>"
"<div class=card><h2>Solve</h2>"
"<div data-solver-options></div>"
"<button id=b6 class=alt onclick=go(0,'capture')>Capture &amp; Solve</button>"
"<button id=b0 onclick=go(1,'capture')>Capture, Solve &amp; Apply</button>"
"<button id=b1 class=alt onclick=go(0,'latest')>Solve Latest Frame</button>"
"<button id=b2 class=alt onclick=go(0,'wait')>Wait for Next Shot</button>"
"<button id=b3 class=alt onclick=go(1,'latest')>Solve Latest &amp; Apply</button>"
"<button id=b5 class=alt onclick=applylast()>Apply Last Solution</button>"
"<button id=b4 class=alt onclick=cancel()>Cancel</button>"
"<div id=msg style='color:var(--dim);font-size:12.5px;margin-top:8px'></div>"
"<div style='color:var(--dim);font-size:12.5px;margin-top:8px'>"
"<b>Capture, Solve &amp; Apply</b> fires one frame (opcode 264), solves it and pushes the "
"correction &mdash; the whole loop in one press. It works once compass alignment is done, but "
"<b>not while astro mode owns the shutter</b>: there the device ignores an external capture, so "
"take the shot in the Benro app and use <b>Solve Latest</b>. <b>Apply Last Solution</b> pushes "
"the solve already on screen without redoing it &mdash; it applies at that frame\u2019s time and "
"refuses if the frame is stale, since the mount has probably moved since.</div>"
"<div class=row style='margin-top:10px'><span>status</span>"
"<span><span id=st class='s idle'>idle</span></span></div></div>"
"<div class=card><h2>Last solution</h2><div id=sol></div></div>"
"<div class=card><h2>Focal length</h2>"
"<div id=fcs style='margin-bottom:8px'></div>"
"<input id=fin type=number min=1 max=100000 step=any placeholder='e.g. 400' "
  "style='background:#0a0d13;color:var(--fg);border:1px solid #2c3444;border-radius:8px;"
  "padding:10px;font-size:15px;width:130px;margin-right:6px'>"
"<button style='padding:9px 14px;font-size:14px' onclick=setf()>Set</button>"
"<button class=alt style='padding:9px 14px;font-size:14px' onclick=setf('auto')>Auto</button>"
"<div id=ferr style='color:var(--err);font-size:12.5px;margin-top:6px'></div>"
"<div style='color:var(--dim);font-size:12.5px;margin-top:6px'>Auto reads the focal from each "
"frame&rsquo;s EXIF. Set it manually for a telescope or a manual lens, which report none &mdash; "
"a wrong focal makes solving impossible, not just slow.</div></div>"
"<div class=card><h2>Mount</h2><div id=mnt></div>"
"<button class=alt style='margin-top:8px;padding:7px 12px;font-size:13px' onclick=mnow()>Read Mount</button>"
"<div style='color:var(--dim);font-size:12.5px;margin-top:6px'>Read on demand only &mdash; polling the mount "
"makes the Benro app re-prompt for compass calibration.</div></div>"
"<div class=card><h2>Home network</h2><div id=nws style='margin-bottom:8px'></div>"
"<input id=nssid placeholder='Wi-Fi name (SSID)' autocapitalize=off autocorrect=off "
  "style='background:#0a0d13;color:var(--fg);border:1px solid #2c3444;border-radius:8px;"
  "padding:10px;font-size:15px;width:100%;margin-bottom:6px'>"
"<input id=npsk type=password placeholder='Password' autocomplete='new-password' "
  "style='background:#0a0d13;color:var(--fg);border:1px solid #2c3444;border-radius:8px;"
  "padding:10px;font-size:15px;width:100%;margin-bottom:6px'>"
"<button style='padding:9px 14px;font-size:14px' onclick=wsave()>Save</button>"
"<button class=alt style='padding:9px 14px;font-size:14px' onclick=wact('up')>Join</button>"
"<button class=alt style='padding:9px 14px;font-size:14px' onclick=wact('down')>Disconnect</button>"
"<label style='display:block;margin-top:8px;font-size:13.5px;cursor:pointer'>"
"<input type=checkbox id=naj onchange=wauto() style='vertical-align:-2px;margin-right:6px'>"
"Join automatically at power-up</label>"
"<div id=nerr style='color:var(--err);font-size:12.5px;margin-top:6px'></div>"
"<pre id=nlog style='max-height:120px;margin-top:8px;display:none'></pre>"
"<div style='color:var(--dim);font-size:12.5px;margin-top:6px'>Joins your home network on a "
"<b>second</b> interface &mdash; the Polaris access point keeps running, so the Benro app still "
"reaches it at 192.168.0.1. Only the hashed key is stored, never the password. WPA2 only: "
"a WPA3-only network will not associate. If joining fails, a watchdog removes the interface "
"and leaves the access point untouched.</div></div>"
"<div class=card><h2>Wi-Fi sleep</h2><div id=kws style='margin-bottom:8px'></div>"
"<button style='padding:9px 14px;font-size:14px' onclick=kw(1)>Keep Awake</button>"
"<button class=alt style='padding:9px 14px;font-size:14px' onclick=kw('force')>Force Awake</button>"
"<button class=alt style='padding:9px 14px;font-size:14px' onclick=kw(0)>Allow Sleep</button>"
"<div style='color:var(--dim);font-size:12.5px;margin-top:6px'>The Polaris powers its "
"Wi-Fi down <b>60 s after the Benro app disconnects</b>, taking this page, ssh, Alpaca "
"and LX200 with it &mdash; firmware behaviour, with no setting. Keep Awake holds one "
"connection that registers itself as a client the way the app does, so the timer never "
"starts. It uses battery, and it waits until the mount is aligned before connecting, "
"because connecting earlier makes the Benro app ask for a compass calibration. "
"<b>Force Awake</b> skips that wait \u2014 useful for working on the box without keeping a "
"phone in the app, at the cost of possibly triggering that dialog.</div></div>"
"<div class=card><h2>Guiding</h2>"
"<div id=gst style='margin-bottom:8px'></div>"
"<svg id=gchart viewBox='0 0 640 180' preserveAspectRatio='none' "
  "style='width:100%;height:180px;background:#0a0d13;border-radius:8px;display:block'></svg>"
"<div id=glegend style='color:var(--dim);font-size:12px;margin-top:6px'></div>"
"<button id=g1 style='padding:9px 14px;font-size:14px;margin-top:8px' onclick=guide(1)>Start Guiding</button>"
"<button id=g0 class=alt style='padding:9px 14px;font-size:14px;margin-top:8px' onclick=guide(0)>Stop</button>"
"<div id=gerr style='color:var(--err);font-size:12.5px;margin-top:6px'></div>"
"<div style='color:var(--dim);font-size:12.5px;margin-top:6px'>Guiding measures drift against an "
"anchor frame and re-centres when it exceeds the threshold. It needs a solved position to anchor "
"on, and an aligned mount &mdash; it will refuse without both. Corrections are small slews, not "
"rate adjustments: the mount exposes no axis-rate primitive.</div></div>"
"<div class=card><h2>Log</h2><pre id=log>&hellip;</pre></div>"
"</div>"
"<script src='/solver-options.js'></script>"
"<script>\n"
"function f(n,d){return (n===undefined||n===null||isNaN(n))?'--':Number(n).toFixed(d)}\n"
"function hms(deg){if(deg==null||isNaN(deg))return '--';var t=Math.round(deg*2400)%864000,H=Math.floor(t/36000),"
"M=Math.floor(t/600)%60,S=t%600/10;return H+'h '+M+'m '+S.toFixed(1)+'s'}\n"
"function dms(deg){if(deg==null||isNaN(deg))return '--';var s=deg<0?'-':'+';deg=Math.abs(deg);"
"var t=Math.round(deg*36000),D=Math.floor(t/36000),M=Math.floor(t/600)%60,S=t%600/10;"
"return s+D+'\\u00b0 '+M+'\\u2032 '+S.toFixed(1)+'\\u2033'}\n"
"function row(k,v){return '<div class=row><span>'+k+'</span><span>'+v+'</span></div>'}\n"
"var BTNS=['b0','b1','b2','b3','b5','b6'],pending=false,nativeMode=false,current={},pollId=0,paintedId=0;\n"
"function buttons(){var busy=pending||current.status==='running';\n"
"  BTNS.forEach(i=>document.getElementById(i).disabled=busy||(nativeMode&&(i==='b0'||i==='b3')));\n"
"  document.getElementById('b5').disabled=busy||current.solver==='native'||!current.solution||!current.solution.solved;}\n"
"PolarisSolver.init(function(n){nativeMode=n;buttons()});\n"
"function go(a,m){pending=true;buttons();var msg=document.getElementById('msg');msg.textContent='Starting solve…';\n"
"  PolarisSolver.start(m,a).then(function(){msg.textContent=''}).catch(function(e){msg.textContent=e.message})\n"
"  .then(function(){pending=false;paintedId=pollId;buttons();tick()})}\n"
"function applylast(){var m=document.getElementById('msg');m.textContent='applying\u2026';\n"
"  fetch('/api/apply',{method:'POST'}).then(r=>r.json()).then(function(d){\n"
"    m.textContent=d.ok?('applied the last solution ('+(d.age_sec||0)+'s old)'):(d.error||'failed');\n"
"    tick()})}\n"
"function cancel(){fetch('/api/cancel',{method:'POST'}).then(r=>r.json()).then(d=>{\n"
"  document.getElementById('msg').textContent=d.cancelled?'cancelled':(d.reason||'nothing to cancel');\n"
"  tick()})}\n"
"function tick(){var id=++pollId;fetch('/api/state',{cache:'no-store'}).then(r=>r.json()).then(s=>{\n"
"  if(id<=paintedId||pending)return;paintedId=id;current=s;var st=document.getElementById('st');\n"
"  st.textContent=PolarisSolver.status(s);st.className='s '+s.status;\n"
"  var busy=s.status==='running';rate(busy);buttons();\n"
"  document.getElementById('b4').disabled=!busy;\n"
"  var o=s.solution;\n"
"  document.getElementById('sol').innerHTML = (o&&o.solved)\n"
"    ? row('RA',hms(o.ra_deg))+row('Dec',dms(o.dec_deg))+(s.solver==='native'?row('catalogue',PolarisSolver.catalogueDetails(o)):row('roll',f(o.roll_deg,2)+'\\u00b0')\n"
"      +row('pixel scale',f(o.pixscale_arcsec,3)+'\\u2033/px')\n"
"      +row('field',f(o.field_w_deg,2)+'\\u00b0 \\u00d7 '+f(o.field_h_deg,2)+'\\u00b0')\n"
"      +row('matches',o.nmatch+' of '+o.nfield)+row('solve time',f(o.solve_seconds,2)+' s'))\n"
"    : '<div class=row><span>no solution yet</span><span></span></div>';\n"
"  document.getElementById('mnt').innerHTML=row('aligned',s.aligned?'yes':'no')\n"
"    +row('tracking',s.tracking?'yes':'no')+(s.mount_read?'':'');\n"
"  if(s.mount_read){document.getElementById('mnt').innerHTML=\n"
"    row('alt',f(s.alt,3)+'\\u00b0')+row('az',f(s.az,3)+'\\u00b0')\n"
"    +row('aligned',s.aligned?'yes':'no')+row('tracking',s.tracking?'yes':'no')}\n"
"  document.getElementById('log').textContent=s.log||'(empty)';\n"
"}).catch(function(){if(id>paintedId&&!pending)document.getElementById('st').textContent='Connection interrupted. Retrying…'})}\n"
"function fshow(d){var t;\n"
"  if(d.override) t='<b>'+d.override+' mm</b> &mdash; manual override';\n"
"  else if(d.exif_cache) t='auto &mdash; last frame reported <b>'+d.exif_cache+' mm</b>';\n"
"  else t='auto &mdash; no focal seen yet; will search a range';\n"
"  document.getElementById('fcs').innerHTML=t}\n"
"function fload(){fetch('/api/focal').then(r=>r.json()).then(fshow)}\n"
"function setf(v){var e=document.getElementById('ferr');e.textContent='';\n"
"  var val=(v==='auto')?'auto':document.getElementById('fin').value;\n"
"  if(v!=='auto'&&!val){e.textContent='enter a focal length in mm';return}\n"
"  fetch('/api/focal?focal='+encodeURIComponent(val),{method:'POST'})\n"
"   .then(r=>r.json()).then(d=>{if(d.ok){if(v==='auto')document.getElementById('fin').value='';fshow(d)}\n"
"     else e.textContent=d.error||'failed'})}\n"

"function kwshow(d){var t;\n"
"  if(d.enabled&&d.running&&d.forced)t='<b>keeping Wi-Fi awake</b> \u2014 forced, ignoring alignment';\n"
"  else if(d.enabled&&d.running)t=d.aligned?'<b>keeping Wi-Fi awake</b>':'<b>armed</b> \u2014 waiting for the mount to be aligned';\n"
"  else if(d.enabled)t='<b>enabled</b> but the helper is not running';\n"
"  else t='Wi-Fi will sleep 60 s after the app disconnects (firmware default)';\n"
"  document.getElementById('kws').innerHTML=t}\n"
"function kwload(){fetch('/api/keepwifi').then(r=>r.json()).then(kwshow)}\n"
"function kw(v){fetch('/api/keepwifi?on='+v,{method:'POST'}).then(r=>r.json()).then(kwshow)}\n"
"function gchart(d){var s=document.getElementById('gchart'),p=d.points||[],W=640,H=180,pad=24;\n"
"  if(!p.length){s.innerHTML='<text x=\"320\" y=\"95\" fill=\"#8b93a7\" font-size=\"13\" "
"text-anchor=\"middle\">no drift measurements yet</text>';return}\n"
"  var th=parseFloat(d.threshold)||60;\n"
"  var mx=Math.max(th*1.3,Math.max.apply(null,p.map(function(q){return q.d})) *1.15);\n"
"  var n=p.length,dx=(W-pad*2)/Math.max(n-1,1);\n"
"  function X(i){return pad+i*dx}\n"
"  function Y(v){return H-pad-(v/mx)*(H-pad*2)}\n"
"  var o='';\n"
"  o+='<line x1=\"'+pad+'\" y1=\"'+Y(th)+'\" x2=\"'+(W-pad)+'\" y2=\"'+Y(th)+'\" "
"stroke=\"#e05252\" stroke-width=\"1\" stroke-dasharray=\"4 3\"/>';\n"
"  o+='<text x=\"'+(W-pad)+'\" y=\"'+(Y(th)-4)+'\" fill=\"#e05252\" font-size=\"11\" "
"text-anchor=\"end\">threshold '+th+'\u2033</text>';\n"
"  o+='<line x1=\"'+pad+'\" y1=\"'+(H-pad)+'\" x2=\"'+(W-pad)+'\" y2=\"'+(H-pad)+'\" stroke=\"#2c3444\"/>';\n"
"  var dpath='';\n"
"  for(var i=0;i<n;i++){dpath+=(i?' L':'M')+X(i).toFixed(1)+' '+Y(p[i].d).toFixed(1)}\n"
"  o+='<path d=\"'+dpath+'\" fill=\"none\" stroke=\"#5aa9e6\" stroke-width=\"1.6\"/>';\n"
"  for(var i=0;i<n;i++){var c=p[i].c;\n"
"    o+='<circle cx=\"'+X(i).toFixed(1)+'\" cy=\"'+Y(p[i].d).toFixed(1)+'\" r=\"'+(c?3.2:2)+'\" fill=\"'+(c?'#e8c547':'#5aa9e6')+'\"><title>'+p[i].t+'  '+p[i].d+'\u2033'+(c?' (corrected)':'')+'</title></circle>'}\n"
"  o+='<text x=\"'+pad+'\" y=\"14\" fill=\"#8b93a7\" font-size=\"11\">arcsec</text>';\n"
"  o+='<text x=\"'+pad+'\" y=\"'+(H-6)+'\" fill=\"#8b93a7\" font-size=\"11\">'+p[0].t+'</text>';\n"
"  o+='<text x=\"'+(W-pad)+'\" y=\"'+(H-6)+'\" fill=\"#8b93a7\" font-size=\"11\" text-anchor=\"end\">'+p[n-1].t+'</text>';\n"
"  s.innerHTML=o;\n"
"  var corr=p.filter(function(q){return q.c}).length;\n"
"  document.getElementById('glegend').innerHTML='last '+n+' checks \u00b7 '+corr+' correction'+(corr==1?'':'s')+' \u00b7 peak '+Math.max.apply(null,p.map(function(q){return q.d})).toFixed(1)+'\u2033'}\n"
"function gshow(d){document.getElementById('gst').innerHTML=d.running?'<b>guiding</b> \u00b7 every '+d.interval+'s, threshold '+d.threshold+'\u2033':'not guiding';\n"
"  document.getElementById('g1').disabled=!!d.running;document.getElementById('g0').disabled=!d.running;\n"
"  gchart(d)}\n"
"function gload(){fetch('/api/guide').then(r=>r.json()).then(gshow)}\n"
"function guide(v){document.getElementById('gerr').textContent='';\n"
"  fetch('/api/guide?on='+v,{method:'POST'}).then(r=>r.json()).then(function(d){\n"
"    if(d.ok===false)document.getElementById('gerr').textContent=d.error||'failed';\n"
"    else gshow(d)})}\n"
"gload();setInterval(gload,10000);\n"
"function wshow(d){var t='';\n"
"  t+='Access point: <b>'+(d.ap_ip||'down')+'</b>';\n"
"  t+=' &middot; home network: <b>'+(d.sta_ip||'not joined')+'</b>';\n"
"  if(d.configured)t+='<br>configured for <b>'+(d.ssid||'(unknown)')+'</b>';\n"
"  var cb=document.getElementById('naj'); if(cb)cb.checked=!!d.autojoin;\n"
"  else t+='<br>no network configured yet';\n"
"  document.getElementById('nws').innerHTML=t}\n"
"function wload(){fetch('/api/wifi').then(r=>r.json()).then(wshow)}\n"
"function wsave(){var e=document.getElementById('nerr');e.textContent='';\n"
"  var s=document.getElementById('nssid').value,p=document.getElementById('npsk').value;\n"
"  if(!s||p.length<8){e.textContent='enter a network name and a password of at least 8 characters';return}\n"
"  fetch('/api/wifi',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},\n"
"    body:'action=save&ssid='+encodeURIComponent(s)+'&psk='+encodeURIComponent(p)})\n"
"   .then(r=>r.json()).then(function(d){\n"
"     document.getElementById('npsk').value='';\n"
"     if(d.ok)e.style.color='var(--ok)',e.textContent='saved (only the hashed key is stored)';\n"
"     else e.style.color='var(--err)',e.textContent=d.error||'failed';\n"
"     wload()})}\n"
"function wauto(){var on=document.getElementById('naj').checked;\n"
"  fetch('/api/wifi',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},\n"
"    body:'action=autojoin_'+(on?'on':'off')}).then(function(){\n"
"      document.getElementById('nerr').style.color='var(--dim)';\n"
"      document.getElementById('nerr').textContent=on?'will join automatically at power-up':'auto-join off';\n"
"      wload()})}\n"
"function wact(a){var e=document.getElementById('nerr');e.style.color='var(--dim)';\n"
"  e.textContent=(a=='up'?'joining\u2026 (up to 45s)':'disconnecting\u2026');\n"
"  fetch('/api/wifi',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},\n"
"    body:'action='+a}).then(r=>r.json()).then(function(d){\n"
"      var L=document.getElementById('nlog');L.style.display='block';L.textContent=d.log||'';\n"
"      e.textContent='';wload()})}\n"
"wload();\n"
"kwload();\n"
"fload();\n"
"tick();var iv=setInterval(tick,4000);\n// poll fast only while a job is actually running\nfunction rate(busy){clearInterval(iv);iv=setInterval(tick,busy?1500:4000)}\n\n"
"</script></body></html>";

/* ------------------------------------------------------------------- main */

/* ===================== the control link and its policy =====================
 *
 * The web UI reaches the mount through ONE persistent connection (polaris-link)
 * rather than by running polaris-mount per request -- see polaris-link.h for
 * why. What follows is the gate in front of it.
 *
 * DEFAULT DENY. The UI can only send opcodes named here. That is not
 * ceremony: this protocol has commands that wedge the motors (530 -- field
 * traces from the Aperion work show repeated 530s jamming the head) and
 * commands that write persistent state, and a control surface reachable by
 * anything on the wifi should not be one typo in a fetch() away from either.
 * An opcode absent from this table is refused with its number in the error, so
 * extending the table is the obvious next step rather than a mystery.
 *
 * `moves` marks anything that can drive a motor. Those are refused unless the
 * request carries confirm=1, so a page reload or a stray retry cannot slew the
 * head while the user is looking through the camera.
 */
typedef struct {
    int         cmd;
    const char *name;
    int         sub;        /* subsystem selector -- see below             */
    int         moves;      /* 1 => needs confirm=1                        */
    const char *note;
} opcode_policy_t;

/* THE SUBSYSTEM SELECTOR IS PER-OPCODE AND THE TABLE OWNS IT.
 *
 * The third wire field is not a constant: camera parameters ride 1, status and
 * capture ride 2, gimbal motion rides 3, camera identity rides 4 -- and there
 * are exceptions inside those ranges (520 and 526 use 2 despite being 5xx).
 * A command sent on the wrong subsystem is not rejected, it is IGNORED, which
 * debugs like a dead mount. So the client does not get to choose: it names an
 * opcode and the server supplies the selector documented for it.
 *
 * Values below are from docs/APP-PROTOCOL.md §5, each traceable to the
 * decompiled app. An opcode whose payload is not documented there does not
 * belong in this table yet -- see the note at the end.
 */
static const opcode_policy_t OPCODES[] = {
    /* --- read-only telemetry and identity ------------------------------ */
    { 284, "mode",          3, 0, "operating mode + tracking flag" },
    { 517, "raw-angles",    3, 0, "raw motor angles (radians, pitch negated)" },
    { 518, "pose",          3, 0, "quaternion + compass + altitude" },
    { 778, "battery",       2, 0, "capacity + charging state" },
    { 775, "sd-info",       2, 0, "card status, total/free/used space" },
    { 286, "camera-info",   4, 0, "connected camera identity" },
    { 282, "image-format",  4, 0, "current image format" },
    { 292, "preview-state", 2, 0, "is the camera preview stream on" },

    /* --- camera option lists. Fetch these BEFORE setting anything: the
     *     set commands take an INDEX into these lists, not a physical value,
     *     so a hardcoded table silently sets the wrong exposure. ---------- */
    { 265, "iso-options",     1, 0, "ISO option list + selected index" },
    { 266, "wb-options",      1, 0, "white-balance option list + index" },
    { 267, "ev-options",      1, 0, "exposure-compensation list + index" },
    { 268, "shutter-options", 1, 0, "shutter-speed list + index" },
    { 275, "aperture-options",1, 0, "aperture list + index" },

    /* --- camera settings. Index-valued; see above. --------------------- */
    { 258, "set-iso",       1, 0, "iso:<index into 265's list>" },
    { 259, "set-wb",        1, 0, "wb:<index into 266's list>" },
    { 260, "set-ev",        1, 0, "ev:<index into 267's list>" },
    { 261, "set-shutter",   1, 0, "s:<index into 268's list>" },
    { 276, "set-aperture",  1, 0, "fNum:<index into 275's list>" },
    { 262, "set-focus",     1, 0, "mod:<mode>;f:<value>" },
    { 311, "focus-adjust",  1, 0, "mode:<m>;adj:<v> -- nudges focus" },
    { 291, "set-preview",   2, 0, "state:<0|1> -- the MJPEG stream on :8080" },

    /* --- capture. Not motion, but these DO commit frames to the card, so
     *     they are confirmed like motion is: a stray retry should not fire
     *     the shutter during a long exposure. --------------------------- */
    { 264, "photo",         2, 1, "state:<s>;bulb:<b>;c:<c> -- fires the shutter" },
    /* 263 is listed so the number is documented, NOT because it works: there is no
     * Pentax movie path in our camlib (every moviequality table in config.c is Nikon),
     * no movie widgets in the K-1 II config tree, and no record handler in pgphoto's
     * decompilation. Sending it can only fail. Kept in the table so the opcode is
     * accounted for rather than refused as unknown; the WebUI button is disabled.
     * Real movie support is a libgphoto2 feature (IT2 trace first), not a patcher fix.
     * See docs/evidence/k1ii-what-remains-20261211.md. */
    { 263, "record",        2, 1, "state:<0|1> -- UNSUPPORTED: no Pentax movie path in camlib or pgphoto" },

    /* --- motion ---------------------------------------------------------
     * The jog opcodes (513/514/521, 532/533/534) are deliberately NOT here:
     * they go through /api/move, which owns the 50 ms repeat and the dead-man
     * stop. Reaching them through the raw send endpoint would bypass both and
     * is exactly how an axis gets left running. */
    { 519, "goto",          3, 1, "state;yaw;pitch;lat;lng;track;speed -- slews" },
    { 531, "track",         3, 1, "sidereal tracking on/off" },
    { 523, "recentre",      3, 1, "axis:<1|2|3> -- re-zero one axis" },
    { 549, "auto-level",    3, 1, "state:<0|1> -- actively levels the head" },

    /* --- alignment ------------------------------------------------------ */
    { 527, "set-heading",   3, 1, "compass heading; UNSIGNED [0,360) offset by 180" },
    { 547, "auto-level-en", 3, 0, "read the auto-level enable flag" },
    { 548, "set-auto-level-en", 3, 0, "en:<0|1> -- persistent" },
    /* Tilt compensation: the head corrects for a non-level base from its own
     * attitude, so deep-sky tracking does not need a perfectly level tripod. A
     * persistent SETTING, not motion -- so it is not confirm-gated. (538) */
    { 537, "tilt-comp-get", 3, 0, "read the tilt-compensation flag -> state:<0|1>" },
    { 538, "tilt-comp",     3, 0, "state:<0|1> -- compensate for an unlevel base; persistent" },
    /* Dithering: shifts the framing a hair between exposures so stacking averages
     * out hot pixels and fixed-pattern noise. The SET does not move the head
     * then-and-there -- the tiny nudges happen between frames of a running
     * capture -- so it is a setting, not confirm-gated motion. (539 get / 540 set) */
    { 539, "dither-get",    3, 0, "read the dithering flag -> state:<0|1>" },
    { 540, "dither",        3, 0, "state:<0|1> -- dither between frames (stacking); persistent" },
    /* Camera-plate direction: re-orients the plate (e.g. portrait/landscape). It
     * MOVES, so it is confirmed, but it is benign -- unlike 542 it cannot drive
     * the head into its own accessory. (545 read / 546 set) */
    { 545, "camera-dir-get", 3, 0, "read the camera-plate direction -> dir:<0|1>" },
    { 546, "camera-dir",     3, 1, "dir:<0|1> -- re-orient the camera plate" },
    /* Device identity + clock, read-only. 780 replies hw:;sw:;exAxis:;sv:; (the
     * firmware version and whether the Astro Kit / external axis is attached);
     * 781 the device system time. The client reads both from the /api/link dump. */
    { 780, "device-version", 2, 0, "read hw/sw/exAxis/sv version" },
    { 781, "system-time",    2, 0, "read the device system time" },

    /* NOT LISTED, DELIBERATELY:
     *   530  multi-step star alignment -- wedges the motors on repeat, and the
     *        app, the alpaca driver and polaris-mount.c describe three
     *        DIFFERENT step sequences. One 527 does the job.
     *   542  releases the travel limits -- and the polarity is inverted from
     *        the obvious reading (state:1 = limits OFF). A UI one fetch() away
     *        from letting the head swing into its own accessory is not a UI.
     *   772  deletes files.
     *   808  registration -- owned by the link layer.
     *   anything that writes flash or firmware.
     * Adding an opcode here means finding its payload in docs/APP-PROTOCOL.md
     * first. A guess in this table is a command sent blind at real hardware. */
};
#define OPCODE_COUNT (sizeof OPCODES / sizeof OPCODES[0])

static const opcode_policy_t *opcode_policy(int cmd) {
    size_t i;
    for (i = 0; i < OPCODE_COUNT; i++)
        if (OPCODES[i].cmd == cmd) return &OPCODES[i];
    return NULL;
}

/* Should the link be up? It is the radio-keepalive as a side effect, and
 * registering while UNALIGNED is what makes the Benro app demand a compass
 * calibration (wifi-keepalive.sh documents this at length). So the same rule
 * applies here: connect once the mount is aligned, or when the user has
 * explicitly forced it. */
static int link_wanted(void) {
    /* POLARIS_LINK_FORCE=1 brings the link up regardless of what we know about
     * alignment. It exists for two real cases: bench work against polaris-sim,
     * where there is no device log to learn alignment from, and diagnosing a
     * device whose log has been truncated (the firmware rotates /app/Mlog.txt,
     * which is exactly how "aligned" becomes unknowable mid-session). It is an
     * env var rather than a UI switch because the cost -- registering while
     * unaligned makes the Benro app demand a compass calibration -- should be
     * paid deliberately by someone who read this comment. */
    const char *f = getenv("POLARIS_LINK_FORCE");
    if (f && *f && *f != '0') return 1;
    if (access(KEEPWIFI_FORCE, F_OK) == 0) return 1;
    return alignment_state() == 1;
}

/* Ask for the things the head does NOT push.
 *
 * Pose, mode and raw angles stream on their own once registered. Battery, card
 * space and camera identity are request/response -- the phone app polls them on
 * a 2 s timer. We poll slower: nothing here changes fast, the AP is shared with
 * the live-view stream, and a status chip that is five seconds stale is honest
 * while a flooded radio is not.
 *
 * Camera identity is asked for less often still: it only changes when a body is
 * plugged or unplugged, and it rides subsystem 4 rather than 2. */
static double link_reader_until;
static void telemetry_poll(void) {
    static double last_fast = 0, last_slow = 0;
    double now = plink_now_ms();
    if (plink_status() != PLINK_UP) { last_fast = last_slow = 0; return; }
    if (now - last_fast > 5000.0) {
        last_fast = now;
        plink_send(778, 2, "");     /* battery: capacity + charging      */
        plink_send(775, 2, "");     /* card: status + free/total/used    */
        plink_send(517, 3, "");     /* mechanical pose (radians) -- for
                                     * FREE PROGRAM keyframe capture     */
    }
    if (now < link_reader_until && now - last_slow > 30000.0) {
        last_slow = now;
        plink_send(286, 4, "");     /* camera identity                   */
        plink_send(292, 2, "");     /* is the preview stream running     */
    }
}

/* Bring the link up or down to match policy. Called from the event loop, so it
 * must be cheap and must not block. */
static void link_reconcile(void) {
    static int last = -1;
    int want = link_wanted();
    if (want == last) return;
    last = want;
    if (want) plink_open(g_mount_host, g_mount_port);
    else      plink_close();
}

/* Did the client ask for gzip?
 *
 * Tokenised properly rather than substring-matched, because a naive strstr(req,
 * "gzip") is wrong in both directions: it matches "x-gzip" (fine) but also
 * "notgzip", and more importantly it ignores "gzip;q=0", which is an explicit
 * refusal. It must also stop at the end of the Accept-Encoding header, or a
 * later header that happens to contain the word is read as consent. */
static int header_wants_gzip(const char *req) {
    const char *p = req, *end;
    while (*p) {
        if (!strncasecmp(p, "accept-encoding:", 16)) {
            p += 16;
            break;
        }
        /* Advance to the next header line. */
        while (*p && *p != '\n') p++;
        if (*p == '\n') p++;
    }
    if (!*p) return 0;

    /* The header value runs to the blank line or the next header. */
    end = p;
    while (*end && *end != '\r' && *end != '\n') end++;

    while (p < end) {
        const char *tok = p, *tokend;
        double q = 1.0;
        while (p < end && (*p == ' ' || *p == ',' || *p == '\t')) p++;
        tok = p;
        while (p < end && *p != ',' && *p != ';') p++;
        tokend = p;
        while (tokend > tok && (*(tokend - 1) == ' ' || *(tokend - 1) == '\t')) tokend--;

        /* Parameters: take q= if present. */
        while (p < end && *p == ';') {
            p++;
            while (p < end && (*p == ' ' || *p == '\t')) p++;
            if (p + 2 <= end && !strncasecmp(p, "q=", 2)) {
                q = atof(p + 2);
                while (p < end && *p != ',') p++;
            } else {
                while (p < end && *p != ',') p++;
            }
        }

        {
            size_t tl = (size_t)(tokend - tok);
            if (tl == 4 && !strncasecmp(tok, "gzip", 4) && q > 0.0) return 1;
            /* "*" means any encoding is acceptable, but RFC 9110 ranks identity
             * above it when the client offers no explicit preference, and gzip
             * with an explicit q is what browsers actually send. Honour "*" only
             * when it is not refused. */
            if (tl == 1 && tok[0] == '*' && q > 0.0) return 1;
        }
        if (p < end && *p == ',') p++;
    }
    return 0;
}

/* Serve an embedded asset. Returns 1 if the path matched.
 *
 * accept_gzip is whether the client advertised gzip in Accept-Encoding. It
 * decides BOTH the body we send and whether we claim Content-Encoding at all,
 * and the two must agree. Sending a gzipped body with no Content-Encoding header
 * hands the browser raw gzip bytes it will render as garbage; sending
 * Content-Encoding: gzip to a client that never asked for it is the mirror error
 * and breaks anything that does not decompress (proxies, curl without
 * --compressed, hardened clients that strip Accept-Encoding). Both were possible
 * here because the header was driven purely by how the asset happened to be
 * stored, ignoring the request entirely. */
static int serve_asset(int fd, const char *path, int accept_gzip) {
    size_t i;
    const char *want = (!strcmp(path, "/")) ? "/index.html" : path;
    for (i = 0; i < WEBUI_ASSET_COUNT; i++) {
        const webui_asset_t *a = &WEBUI_ASSETS[i];
        if (strcmp(a->path, want)) continue;
        {
            char hdr[512];
            const unsigned char *body;
            size_t len;
            int enc;
            if (a->gzip && accept_gzip) { body = a->body; len = a->len; enc = 1; }
            else                        { body = a->raw; len = a->rawlen; enc = 0; }
            int hl = snprintf(hdr, sizeof hdr,
                "HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %zu\r\n"
                "%s"
                /* The UI is versioned with the binary, so a long cache would
                 * strand a browser on the previous build after an upgrade --
                 * exactly the bug that is impossible to diagnose remotely.
                 * no-cache still allows a 304 revalidation, which is cheap. */
                "%s"
                /* Vary is not decoration. The response now differs on
                 * Accept-Encoding, so a shared cache that ignores this header
                 * can hand a gzipped body to a client that cannot decode it --
                 * reintroducing the exact failure this function exists to avoid,
                 * but only for some users, which is far harder to diagnose. */
                "Vary: Accept-Encoding\r\n"
                "Connection: close\r\n\r\n",
                a->ctype, len,
                enc ? "Content-Encoding: gzip\r\n" : "",
                !strcmp(want, "/fine-preview.js") ?
                    "Cache-Control: no-store\r\n"
                    "Content-Security-Policy: default-src 'none'; connect-src 'none'\r\n"
                    : "Cache-Control: no-cache\r\n");
            send_all(fd, hdr, (size_t)hl);
            send_all(fd, (const char *)body, len);
        }
        return 1;
    }
    return 0;
}

static void handle(int fd) {
    char req[8192], *body = NULL;
    size_t body_have = 0;
    long content_length = 0;
    ssize_t n;
    char method[16] = {0}, target[1024] = {0}, path[1024], *qs;

    /* BOUND THE READS. This is a single-threaded select() server: handle() runs
     * inline on the one thread that also serves every other client, drives the
     * mount link and ticks the slewing state machine. A read() with no deadline
     * therefore does not just stall one request -- it stops the whole product.
     *
     * That is exactly what "the webui will not open" was. Browsers routinely
     * open a speculative connection and send nothing on it (preconnect,
     * HTTP/2-style early connect, a tab backgrounded mid-request, or a proxy
     * that keeps a warm socket). select() reports the listening socket readable
     * the instant a connection lands, so we accepted, entered handle(), called
     * read() and blocked there forever. Every later request -- including GET /
     * from the very next tab -- queued behind it and timed out, while the port
     * stayed open and still answered a bare TCP connect, so the server looked
     * healthy from outside. Reproduced on v110 by accepting one connection,
     * sending nothing, and watching four consecutive GETs time out at 8 s; they
     * recovered only when that socket was closed.
     *
     * Two different deadlines, because the two phases have different reasons to
     * be slow:
     *
     *   head (3 s)  a client that has sent nothing at all is not slow, it is
     *               absent. Preconnect sockets never produce a request, so
     *               waiting long for one just burns the single thread. Three
     *               seconds is ample for a first packet on the head's own AP and
     *               short enough that several speculative connections cannot add
     *               up to a page load the user gives up on.
     *
     *   body (3 s)  once a request head has arrived the client is real, but the
     *               drain loop only pre-reads into req[8192]; the one endpoint
     *               that legitimately takes many seconds -- the several-megabyte
     *               JPEG upload for the historic-image solver test -- sets its
     *               OWN 30 s SO_RCVTIMEO in handle_test_upload() and reads the
     *               remainder there (see polaris-httpd.c:2313). It does not
     *               depend on this deadline, so relaxing it bought nothing and
     *               cost the whole server. See BODY_DRAIN_DEADLINE_MS below.
     *
     * SO_SNDTIMEO bounds the write side for the same reason as the head: a client
     * that stops reading a 56 KB page would otherwise block send() once its
     * socket buffer fills, and that blocks everything else again. */
    {
        struct timeval tv;
        tv.tv_sec = 3; tv.tv_usec = 0;
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
        tv.tv_sec = 15; tv.tv_usec = 0;
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    }

    /* Read headers, then DRAIN Content-Length bytes of body.
     *
     * A single read() is not enough: a PUT's body often arrives in a second TCP
     * segment, and closing the socket with unread data in flight makes the
     * kernel send RST -- the client sees "connection reset by peer" even though
     * we answered. Alpaca PUTs carry their parameters in the body, so this also
     * fixes reading them at all.
     *
     * Both loops below are bounded by BYTES, and SO_RCVTIMEO is per read(), so
     * neither is bounded in TIME without the explicit deadline checked in each
     * iteration. See BODY_DRAIN_DEADLINE_MS. */
    {
        size_t have = 0;
        char *hdr_end = NULL;
        long clen = 0;
        double phase_deadline = stage2_now_ms() + BODY_DRAIN_DEADLINE_MS;
        while (have < sizeof req - 1) {
            /* The header loop has the same byte-bounded shape as the body drain,
             * so a client dribbling one byte per read re-arms the 3 s SO_RCVTIMEO
             * indefinitely here too. Cap it for the same reason. */
            if (stage2_now_ms() >= phase_deadline) break;
            n = read(fd, req + have, sizeof req - 1 - have);
            if (n <= 0) break;
            have += (size_t)n;
            req[have] = 0;
            hdr_end = strstr(req, "\r\n\r\n");
            if (hdr_end) break;
        }
        if (!have) return;
        req[have] = 0;
        if (!hdr_end) hdr_end = strstr(req, "\r\n\r\n");
        if (hdr_end) {
            const char *cl = strcasestr(req, "content-length:");
            body = hdr_end + 4;
            if (cl) clen = atol(cl + 15);
            {
                /* Bound the pre-read of the body. It used to be relaxed to 15 s on
                 * the theory that a several-megabyte JPEG upload over a phone link
                 * needs it -- but this loop only fills req[8192], and the upload
                 * endpoint sets its own 30 s SO_RCVTIMEO and reads the remainder in
                 * handle_test_upload(). The relaxation protected nothing and let one
                 * silent client hold the single thread for 15 s. */
                struct timeval tv;
                tv.tv_sec = (int)(BODY_DRAIN_DEADLINE_MS / 1000.0);
                tv.tv_usec = 0;
                setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);

                /* Fresh budget for this phase: the header read above may have used
                 * most of it legitimately, and the two phases are independent. */
                phase_deadline = stage2_now_ms() + BODY_DRAIN_DEADLINE_MS;
                body_have = have - (size_t)(body - req);
                content_length = clen;
                while ((long)body_have < clen && have < sizeof req - 1) {
                    if (stage2_now_ms() >= phase_deadline) break;
                    n = read(fd, req + have, sizeof req - 1 - have);
                    if (n <= 0) break;
                    have += (size_t)n;
                    body_have += (size_t)n;
                    req[have] = 0;
                }
            }
        }
    }
    if (sscanf(req, "%15s %1023s", method, target) != 2) return;

    if (!strcmp(method, "OPTIONS")) { respond(fd, 200, "text/plain", "", 0); return; }

    snprintf(path, sizeof path, "%s", target);
    qs = strchr(path, '?');
    if (qs) { *qs = 0; qs++; } else qs = (char *)"";

    /* ACTING ENDPOINTS ARE POST-ONLY.
     *
     * Nine routes below call their side effect without ever looking at the
     * method, so a GET performs it too. That is not theoretical: a documentation
     * pass that GETs every /api/ route to record its response shape would stop
     * tracking mid-session (/api/astro/track defaults `on` to 0 when the parameter
     * is absent), leave celestial mode, kill the running job, or start an
     * UNBOUNDED capture stack (/api/astro/capture with no shots= means shots=-1).
     * Browsers prefetch and resubmit URLs; link unfurlers and virus scanners GET
     * anything they are given. A control-plane endpoint must not be idempotent-by-
     * accident.
     *
     * Listed here rather than gated per-handler so a new route cannot be added
     * without passing through this list. /api/media/thumb is deliberately absent:
     * it shells out to polaris-extract to build a cached thumbnail, but that is a
     * read of an existing file and the gallery loads it through <img src>, which is
     * always GET. /api/astro/autofocus is absent too -- it already answers GET with
     * status and only acts on POST. */
    if (strcmp(method, "POST") && strcmp(method, "PUT")) {
        static const char *post_only[] = {
            "/api/stop",
            "/api/cancel",
            "/api/astro/enter",
            "/api/astro/leave",
            "/api/astro/align",
            "/api/astro/track",
            "/api/astro/goto",
            "/api/astro/capture",
            "/api/prog/grail/off",
        };
        size_t pi;
        for (pi = 0; pi < sizeof post_only / sizeof post_only[0]; pi++) {
            if (!strcmp(path, post_only[pi])) {
                respond(fd, 405, "text/plain", "POST only\n", 10);
                return;
            }
        }
    }

    /* Upload is the one binary-body endpoint. It must run before any form-body
     * parsing and may consume a body larger than the small request buffer. */
    if (!strcmp(path, "/api/test/upload")) {
        if (strcmp(method, "POST")) { respond(fd, 405, "text/plain", "POST only\n", 10); return; }
        handle_test_upload(fd, qs, (const unsigned char *)body, body_have, content_length);
        return;
    }

    /* Home-screen icon. Served inline so the page stays self-contained -- there
     * is no filesystem to drop a .png into and no CDN to reach. iOS uses
     * apple-touch-icon; everything else takes the SVG favicon. */
    if (!strcmp(path, "/icon.svg")) {
        static const char ICON[] =
            "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 180 180'>"
            "<defs><radialGradient id='s' cx='50%' cy='40%'>"
            "<stop offset='0%' stop-color='#1b2436'/><stop offset='100%' stop-color='#0b0e14'/>"
            "</radialGradient></defs>"
            "<rect width='180' height='180' rx='38' fill='url(#s)'/>"
            "<circle cx='52' cy='48' r='2.6' fill='#e6e6e6'/>"
            "<circle cx='128' cy='40' r='2' fill='#cfd6e4'/>"
            "<circle cx='142' cy='96' r='2.4' fill='#e6e6e6'/>"
            "<circle cx='38' cy='118' r='1.8' fill='#cfd6e4'/>"
            "<circle cx='96' cy='138' r='2.2' fill='#e6e6e6'/>"
            "<circle cx='74' cy='86' r='3.4' fill='#fff'/>"
            "<path d='M52 48 L74 86 L142 96 L96 138 Z' fill='none' stroke='#5aa9e6' "
            "stroke-width='2.4' stroke-linejoin='round' opacity='.9'/>"
            "<circle cx='90' cy='90' r='58' fill='none' stroke='#5aa9e6' stroke-width='3' "
            "opacity='.35'/>"
            "<path d='M90 26 v12 M90 142 v12 M26 90 h12 M142 90 h12' stroke='#5aa9e6' "
            "stroke-width='3' stroke-linecap='round' opacity='.55'/>"
            "</svg>";
        respond(fd, 200, "image/svg+xml", ICON, sizeof ICON - 1);
        return;
    }

    /* The new control app. The plate-solve dashboard that used to live here is
     * still built and still served at /legacy: it is field-tested, it is what
     * the docs screenshot, and retiring it the same day its replacement lands
     * would leave no way back if the new one misbehaves in the dark at 2 a.m.
     * It becomes a panel inside the new UI, and /legacy goes when that panel
     * has been used in the field. */
    if (!strcmp(path, "/legacy") || !strcmp(path, "/legacy.html")) {
        respond(fd, 200, "text/html; charset=utf-8", PAGE, sizeof PAGE - 1);
        return;
    }
    /* #240: explicit per-request opt-in only. No shared enable bit, no
     * persistent grant and no motor dispatch, even for a direct API caller.
     * Reject missing, repeated and ambiguous fields before asset lookup. */
    if (!strcmp(path, "/fine-preview.js")) {
        if (strcmp(method, "GET") || strcmp(target, "/fine-preview.js?preview=1") ||
            content_length != 0 || body_have != 0 || !astro_active() ||
            plink_status() != PLINK_UP) {
            respond_err_json(fd, 403, "preview disabled");
            return;
        }
    }
    if (!strcmp(path, "/api/astro/fine-speed")) {
        if (!strcmp(method, "GET") && !*qs)
            respond_json(fd, "{\"preview_only\":true,\"motion_enabled\":false}");
        else
            respond_err_json(fd, 403, "fine-speed motion unavailable");
        return;
    }
    if (serve_asset(fd, path, header_wants_gzip(req))) return;

    /* One live-view frame, same-origin, so the overlays can read its pixels. */
    if (!strcmp(path, "/api/snapshot")) { serve_snapshot(fd, qs); return; }

    /* The cached frame's identity without its bytes, for callers that cannot
     * parse response headers (see serve_snapshot_meta). */
    if (!strcmp(path, "/api/snapshot/meta")) { serve_snapshot_meta(fd, qs); return; }

    /* Kit identity, and the firmware it is running beside.
     *
     * WHY. The only version visible on the device was /app/FwVer -- the appfs
     * version -- which an SD-kit-only release never changes. After astro-v112
     * shipped, the head still displayed .110 and nothing on the device could say
     * which kit was installed; confirming it meant SSH plus a manual sha256 of
     * polaris-httpd. That made a successful install indistinguishable from a
     * failed one, which is the #312/#58 class of blindness pointed the other way.
     *
     * Reporting both halves together is what makes alignment checkable: kit and
     * firmware are built separately and deployed together, and a mismatch used to
     * be invisible until it misbehaved. fwver_expected comes from the build-time
     * stamp; fwver_actual is read live from /app/FwVer. When they differ the
     * caller knows immediately that the kit and the appfs are not a matched pair.
     */
    if (!strcmp(path, "/api/version")) {
        char raw[1024], fwraw[256];
        char bid[128] = "", fwexp[64] = "", fwsrc[32] = "", commit[64] = "";
        char fwact[64] = "";
        char out[1024];
        char vpath[512];
        /* g_astro, not ASTRO_DIR: the binary honours --astro, and hardcoding the
         * compile-time path would make this endpoint report nothing whenever the
         * kit is installed anywhere else -- and be untestable off-device. */
        snprintf(vpath, sizeof vpath, "%s/VERSION", g_astro);
        read_file(vpath, raw, sizeof raw);
        if (raw[0]) {
            kv_get(raw, "build_id", bid, sizeof bid);
            kv_get(raw, "firmware_version", fwexp, sizeof fwexp);
            kv_get(raw, "firmware_version_source", fwsrc, sizeof fwsrc);
            kv_get(raw, "patcher_commit", commit, sizeof commit);
        }
        /* /app/FwVer is "FwVer:6.0.0.54.110;date:2026.11.17;" -- take what sits
         * between the colon and the first semicolon. */
        read_file(g_fwver_file, fwraw, sizeof fwraw);
        {
            const char *c = strstr(fwraw, "FwVer:");
            if (c) {
                c += 6;
                size_t i = 0;
                while (*c && *c != ';' && *c != '\n' && i < sizeof fwact - 1)
                    fwact[i++] = *c++;
                fwact[i] = 0;
            }
        }
        snprintf(out, sizeof out,
            "{\"ok\":true,\"build_id\":\"%s\",\"firmware_version_expected\":\"%s\","
            "\"firmware_version_actual\":\"%s\",\"aligned\":%s,"
            "\"firmware_version_source\":\"%s\",\"patcher_commit\":\"%s\"}",
            bid[0] ? bid : "unknown",
            fwexp[0] ? fwexp : "unknown",
            fwact[0] ? fwact : "unknown",
            (fwexp[0] && fwact[0] && !strcmp(fwexp, fwact)) ? "true" : "false",
            fwsrc[0] ? fwsrc : "unknown",
            commit[0] ? commit : "unknown");
        respond_json(fd, out); return;
    }

    /* Issue #420: the loader's cached exposure-mode dial, for a diagnostic that must
     * NOT claim the USB interface. WHY. scripts/canary-probe.py needs the camera's
     * real exposure mode to gate ordinary timed shots when the dial is in B (modes
     * 9/12). Its only prior path opened a fresh gphoto2 session over SSH against a
     * body pgphoto already owns, and on a live K-1 II that loses at USB claim before
     * any PTP transaction starts (-53 'Could not claim the USB device'); pgphoto also
     * refuses a second instance outright. So the probe fell open to the 268 list-shape
     * heuristic, which #251/#413 show is unreliable in B. The loader already holds the
     * authoritative value in process (shutter_menu.dial); it publishes it here so the
     * probe reads the SAME number the loader used rather than re-querying the camera.
     * This is a CACHE, not a live read: every field is labelled as such and carries its
     * generation and age. It must never become an admission decision -- consistent with
     * the owner snapshot being a timing hint only. When no cache exists yet (loader has
     * not run, or STAGE2_USB_BINDING_DIR unset) we say so plainly rather than inventing
     * a value; the caller keeps its documented fail-open fallback. */
    if (!strcmp(path, "/api/exposure-mode")) {
        char raw[1024];
        char dial[32] = "", step[32] = "", secs[32] = "", timer[16] = "";
        char changeable[16] = "", software[16] = "", readonly[16] = "";
        char gen[32] = "", stamp[64] = "";
        char out[768];
        read_file(g_exposure_cache_file, raw, sizeof raw);
        if (!raw[0]) {
            snprintf(out, sizeof out,
                "{\"ok\":false,\"source\":\"cache\",\"available\":false,"
                "\"reason\":\"no cached exposure mode; loader has not published one\"}");
            respond_json(fd, out); return;
        }
        kv_get(raw, "exposure_mode_raw", dial, sizeof dial);
        kv_get(raw, "step", step, sizeof step);
        kv_get(raw, "seconds", secs, sizeof secs);
        kv_get(raw, "timer", timer, sizeof timer);
        kv_get(raw, "changeable", changeable, sizeof changeable);
        kv_get(raw, "software", software, sizeof software);
        kv_get(raw, "readonly", readonly, sizeof readonly);
        kv_get(raw, "generation", gen, sizeof gen);
        kv_get(raw, "cached_at_epoch_ms", stamp, sizeof stamp);
        /* Age is computed against the head's wall clock. A clock jump (the #402 class)
         * can make it negative; clamp to 0 and let the caller judge freshness from the
         * generation plus this age rather than trusting either alone. */
        long long cached_ms = strtoll(stamp, NULL, 10);
        struct timespec now;
        long long now_ms = 0;
        if (clock_gettime(CLOCK_REALTIME, &now) == 0)
            now_ms = (long long)now.tv_sec * 1000LL + (long long)(now.tv_nsec / 1000000);
        long long age_ms = (cached_ms > 0 && now_ms >= cached_ms) ? (now_ms - cached_ms) : 0;
        snprintf(out, sizeof out,
            "{\"ok\":true,\"source\":\"cache\",\"available\":true,"
            "\"exposure_mode_raw\":%s,\"step\":%s,\"seconds\":%s,\"timer\":%s,"
            "\"changeable\":%s,\"software\":%s,\"readonly\":%s,\"generation\":%s,"
            "\"cached_at_epoch_ms\":%lld,\"age_ms\":%lld}",
            dial[0] ? dial : "null", step[0] ? step : "null", secs[0] ? secs : "null",
            timer[0] ? timer : "null", changeable[0] ? changeable : "null",
            software[0] ? software : "null", readonly[0] ? readonly : "null",
            gen[0] ? gen : "null", cached_ms, age_ms);
        respond_json(fd, out); return;
    }

    /* Observing site (lat/lon). The solver hint, Alpaca's site, and every
     * alt/az conversion read g_lat/g_lon; GET reports them, POST sets them at
     * runtime and persists to site.conf so a reboot keeps them. */
    if (!strcmp(path, "/api/site")) {
        char out[192];
        if (!strcmp(method, "GET")) {
            snprintf(out, sizeof out,
                "{\"ok\":true,\"have_pos\":%s,\"lat\":%.6f,\"lon\":%.6f}",
                g_have_pos ? "true" : "false", g_lat, g_lon);
            respond_json(fd, out); return;
        }
        {
            char la[32] = "", lo[32] = ""; double lat, lon;
            if (!param(qs, "lat", la, sizeof la) && body) param(body, "lat", la, sizeof la);
            if (!param(qs, "lon", lo, sizeof lo) && body) param(body, "lon", lo, sizeof lo);
            if (!la[0] || !lo[0]) { respond_400(fd, "lat and lon required"); return; }
            lat = atof(la); lon = atof(lo);
            if (lat < -90 || lat > 90 || lon < -180 || lon > 180) {
                respond_400(fd, "lat -90..90, lon -180..180"); return; }
            g_lat = lat; g_lon = lon; g_have_pos = 1;
            persist_site_latlon(lat, lon);
            fprintf(stderr, "[site] position set to %.6f, %.6f (persisted)\n", lat, lon);
            snprintf(out, sizeof out, "{\"ok\":true,\"lat\":%.6f,\"lon\":%.6f}", lat, lon);
            respond_json(fd, out); return;
        }
    }

    /* Gallery: list the captured JPEGs, newest first, across the capture dirs. */
    if (!strcmp(path, "/api/media/list")) {
        int cap = 400, n = 0, i; media_ent_t *ents; char *out; size_t o, ocap;
        ents = malloc((size_t)cap * sizeof *ents);
        if (!ents) { respond(fd, 500, "text/plain", "oom", 3); return; }
        for (i = 0; i < MEDIA_NCATS; i++) {
            if (!strcmp(MEDIA_CATS[i], "Lapse")) {           /* Lapse/class_* subdirs */
                char lp[PATH_MAX]; DIR *ld; struct dirent *le;
                snprintf(lp, sizeof lp, "%s/Lapse", g_media_root);
                ld = opendir(lp);
                if (ld) {
                    while (n < cap && (le = readdir(ld))) {
                        char sub[640], full[PATH_MAX]; struct stat s2;
                        if (le->d_name[0] == '.') continue;
                        snprintf(sub, sizeof sub, "Lapse/%s", le->d_name);
                        snprintf(full, sizeof full, "%s/%s", g_media_root, sub);
                        if (stat(full, &s2) == 0 && S_ISDIR(s2.st_mode))
                            media_scan_dir(sub, ents, &n, cap);
                    }
                    closedir(ld);
                }
            } else media_scan_dir(MEDIA_CATS[i], ents, &n, cap);
        }
        qsort(ents, (size_t)n, sizeof *ents, media_cmp);
        ocap = (size_t)n * 760 + 128;
        out = malloc(ocap);
        if (!out) { free(ents); respond(fd, 500, "text/plain", "oom", 3); return; }
        o = (size_t)snprintf(out, ocap, "{\"ok\":true,\"count\":%d,\"items\":[", n);
        for (i = 0; i < n; i++) {
            char esc[1210], cat[40]; const char *slash = strchr(ents[i].rel, '/');
            size_t cl = slash ? (size_t)(slash - ents[i].rel) : 0;
            if (cl >= sizeof cat) cl = sizeof cat - 1;
            memcpy(cat, ents[i].rel, cl); cat[cl] = 0;
            json_escape(ents[i].rel, esc, sizeof esc);
            o += (size_t)snprintf(out + o, ocap - o,
                "%s{\"path\":\"%s\",\"cat\":\"%s\",\"size\":%ld,\"mtime\":%ld}",
                i ? "," : "", esc, cat, ents[i].size, ents[i].mtime);
        }
        o += (size_t)snprintf(out + o, ocap - o, "]}");
        respond(fd, 200, "application/json", out, o);
        free(out); free(ents);
        return;
    }

    /* A cached colour thumbnail for one photo. Generated once by polaris-extract
     * --thumb; the cache key folds in the file's mtime so a re-shot frame with
     * the same name regenerates. */
    if (!strcmp(path, "/api/media/thumb")) {
        char rel[600] = "", abs[PATH_MAX], cache[PATH_MAX];
        struct stat sa, sc;
        if (!param(qs, "path", rel, sizeof rel)) { respond_400(fd, "path required"); return; }
        if (!media_resolve(rel, abs, sizeof abs)) { respond(fd, 403, "text/plain", "forbidden", 9); return; }
        if (stat(abs, &sa) != 0) { respond(fd, 404, "text/plain", "not found", 9); return; }
        mkdir(MEDIA_THUMB_DIR, 0755);
        snprintf(cache, sizeof cache, "%s/%lu_%ld.jpg", MEDIA_THUMB_DIR, media_hash(rel), (long)sa.st_mtime);
        if (stat(cache, &sc) != 0 || sc.st_size == 0) {
            char binary[PATH_MAX];
            snprintf(binary, sizeof binary, "%s/polaris-extract", g_astro);
            pid_t child = fork();
            if (child == 0) {
                int output = open(cache, O_WRONLY | O_CREAT | O_TRUNC, 0600);
                if (output < 0 || dup2(output, STDOUT_FILENO) < 0) _exit(1);
                close(output);
                execl(binary, binary, "--jpeg", abs, "--thumb", "320", (char *)NULL);
                _exit(1);
            }
            int status;
            if (child < 0 || waitpid(child, &status, 0) != child ||
                !WIFEXITED(status) || WEXITSTATUS(status) != 0) {
                unlink(cache);
                respond(fd, 422, "text/plain", "thumbnail unavailable", 21);
                return;
            }
        }
        serve_gallery_jpeg(fd, cache, 0);
        return;
    }

    /* The full frame, streamed (they are ~9 MB — not read whole into memory). */
    if (!strcmp(path, "/api/media/full")) {
        char rel[600] = "", abs[PATH_MAX];
        if (!param(qs, "path", rel, sizeof rel)) { respond_400(fd, "path required"); return; }
        if (!media_resolve(rel, abs, sizeof abs)) { respond(fd, 403, "text/plain", "forbidden", 9); return; }
        serve_gallery_jpeg(fd, abs, raw_filename_format(rel));
        return;
    }

    /* Historic-image solver tests. These routes never call the live capture
     * job, mount link, goto/align, or EXIF writer. They are safe test scenarios
     * for images already listed in the gallery or uploaded to test-input. */
    if (!strcmp(path, "/api/test/state")) { handle_test_state(fd); return; }
    if (!strcmp(path, "/api/test/cancel")) {
        if (strcmp(method, "POST")) { respond(fd, 405, "text/plain", "POST only\n", 10); return; }
        handle_test_cancel(fd); return;
    }
    if (!strcmp(path, "/api/test/solve")) {
        char rel[600];
        struct solve_options opt;
        int rc;
        if (strcmp(method, "POST") && strcmp(method, "PUT")) {
            respond(fd, 405, "text/plain", "POST only\n", 10); return;
        }
        if (!param(qs, "path", rel, sizeof rel)) param(body, "path", rel, sizeof rel);
        if (!rel[0]) { respond_400(fd, "path required"); return; }
        if (!solve_options_read(qs, body, &opt)) { respond_400(fd, "invalid solver options"); return; }
        rc = start_test_solve(rel, &opt);
        if (rc == 0) { respond(fd, 409, "text/plain", "test solve already running\n", 27); return; }
        if (rc == -2) { respond_400(fd, "invalid test path, solver, or numeric input"); return; }
        if (rc < 0) { respond(fd, 500, "text/plain", "cannot start test solve\n", 24); return; }
        respond_json(fd, "{\"started\":true,\"motor_control\":false,\"exif_writeback\":false}");
        return;
    }

    /* ------------------------------------------------------ control link */

    /* Everything the link has heard, plus its own health. One request, so the
     * UI can render a whole frame without fanning out. */
    if (!strcmp(path, "/api/link")) {
        /* Avoid unsolicited 286/292 polls while only Benro Connect is active. */
        link_reader_until = plink_now_ms() + 10000.0;
        const plink_stats_t *st = plink_stats();
        char out[16384];
        int n = 0, first = 1, i;
        double now = plink_now_ms();
        const char *status =
            st->status == PLINK_UP ? "up" :
            st->status == PLINK_CONNECTING ? "connecting" : "down";
        char esc[256];
        json_escape(st->last_error, esc, sizeof esc);
        n += snprintf(out + n, sizeof out - n,
            "{\"status\":\"%s\",\"wanted\":%s,\"connects\":%lu,\"drops\":%lu,"
            "\"rx\":%lu,\"tx\":%lu,\"parse_errors\":%lu,\"evictions\":%lu,"
            "\"recent_dropped\":%lu,"
            "\"up_ms\":%.0f,\"last_rx_age_ms\":%.0f,\"error\":\"%s\",\"opcodes\":{",
            status, link_wanted() ? "true" : "false",
            st->connects, st->drops, st->rx_msgs, st->tx_msgs,
            st->parse_errors, st->slot_evictions, st->recent_dropped,
            st->up_since_ms ? now - st->up_since_ms : 0.0,
            st->last_rx_ms ? now - st->last_rx_ms : -1.0,
            esc);
        /* Dump every opcode the link has a payload for. The UI decodes these
         * itself, so a newly understood opcode needs no C change -- which is
         * the whole point while the protocol is still being mapped. */
        for (i = 0; i < PLINK_SLOTS && n < (int)sizeof out - 512; i++) {
            const plink_slot_t *sl = plink_get_index(i);
            char aesc[PLINK_ARGS_MAX * 2];
            if (!sl) continue;
            json_escape(sl->args, aesc, sizeof aesc);
            n = json_append(out, sizeof out, n,
                "%s\"%d\":{\"args\":\"%s\",\"age_ms\":%.0f,\"count\":%lu}",
                first ? "" : ",", sl->cmd, aesc, now - sl->when_ms, sl->count);
            first = 0;
        }
        /* Close the opcodes object only. The outer object stays open until the recent
         * array below has been appended -- closing here used to emit "...}} ,\"recent\""
         * which is not valid JSON and broke the whole endpoint. */
        n = json_append(out, sizeof out, n, "}");
        /* Then the newest frames in arrival order, newest first.
         *
         * The opcodes object above keeps ONE payload per opcode, so an opcode reused with
         * different requests overwrites its own answer. That is exactly how #407 lost an AF
         * failure: the head answered mod:0;f:0;ret:-8 and a mod:1 reply 5 ms later replaced
         * it, before the UI's next 500 ms poll. A caller that needs "the answer to the
         * request I just sent" scans this array instead.
         *
         * seq is the cumulative rx count when the frame arrived, so it orders frames without
         * asking three clocks to agree. Bounded by the same byte guard as the opcode dump;
         * telemetry (284/517) shares the ring, so the newest frames are what a poll would
         * have missed, not an archive.
         */
        n = json_append(out, sizeof out, n, ",\"recent\":[");
        {
            int k, firstf = 1;
            for (k = 0; k < PLINK_RECENT && n < (int)sizeof out - 512; k++) {
                const plink_frame_t *fr = plink_recent_index(k);
                char fesc[PLINK_ARGS_MAX * 2];
                if (!fr) break;
                json_escape(fr->args, fesc, sizeof fesc);
                n = json_append(out, sizeof out, n,
                    "%s{\"cmd\":%d,\"args\":\"%s\",\"age_ms\":%.0f,\"seq\":%lu}",
                    firstf ? "" : ",", fr->cmd, fesc, now - fr->when_ms, fr->seq);
                firstf = 0;
            }
        }
        n = json_append(out, sizeof out, n, "]}");
        respond_json(fd, out);
        return;
    }

    /* Send one allowlisted opcode. POST cmd=519&args=...&confirm=1 */
    if (!strcmp(path, "/api/link/send")) {
        char cmds[16] = "", args[PLINK_ARGS_MAX] = "", conf[8] = "";
        const opcode_policy_t *pol;
        long cmd = 0;
        if (strcmp(method, "POST") && strcmp(method, "PUT")) {
            respond(fd, 405, "text/plain", "POST only\n", 10); return;
        }
        if (!param(qs, "cmd", cmds, sizeof cmds) && body) param(body, "cmd", cmds, sizeof cmds);
        if (!param(qs, "args", args, sizeof args) && body) param(body, "args", args, sizeof args);
        if (!param(qs, "confirm", conf, sizeof conf) && body) param(body, "confirm", conf, sizeof conf);
        /* parse_*_strict return 1 on SUCCESS (they read as predicates at the
         * call sites in handle_alpaca). Inverting that here cost a debugging
         * round: every request answered "cmd must be a number" for a cmd that
         * was a perfectly good number. */
        if (!parse_long_strict(cmds, &cmd)) { respond_400(fd, "cmd must be a number"); return; }

        pol = opcode_policy((int)cmd);
        if (!pol) {
            char msg[192];
            snprintf(msg, sizeof msg,
                "{\"ok\":false,\"error\":\"opcode %ld is not allowed\","
                "\"hint\":\"add it to OPCODES[] in polaris-httpd.c once "
                "docs/APP-PROTOCOL.md documents its payload\"}", cmd);
            respond(fd, 403, "application/json", msg, strlen(msg));
            return;
        }
        if (pol->moves && !(conf[0] == '1' || !strcmp(conf, "true"))) {
            char msg[192];
            snprintf(msg, sizeof msg,
                "{\"ok\":false,\"error\":\"%s moves the mount; resend with confirm=1\"}",
                pol->name);
            respond(fd, 409, "application/json", msg, strlen(msg));
            return;
        }
        if (plink_status() != PLINK_UP) {
            const char *msg = "{\"ok\":false,\"error\":\"control link is down\"}";
            respond(fd, 503, "application/json", msg, strlen(msg));
            return;
        }
        /* The TABLE's subsystem, never the client's: see the comment above
         * OPCODES[]. A wrong selector is ignored by the head, not rejected. */
        if (plink_send((int)cmd, pol->sub, args) != 0) {
            const char *msg = "{\"ok\":false,\"error\":\"send failed\"}";
            respond(fd, 502, "application/json", msg, strlen(msg));
            return;
        }
        {
            char msg[160];
            /* rx_seq is the correlation key for #407. The opcode cache holds one frame per
             * opcode, so a reply can be replaced by a later request on the same opcode before
             * the UI's next poll -- which is how an AF failure came back as "no response".
             * A caller remembers this number and accepts only frames for its opcode with a
             * higher seq, which cannot be satisfied by a reply to an earlier request. */
            snprintf(msg, sizeof msg,
                     "{\"ok\":true,\"cmd\":%ld,\"name\":\"%s\",\"rx_seq\":%lu}",
                     cmd, pol->name, plink_stats()->rx_msgs);
            respond_json(fd, msg);
        }
        return;
    }

    /* ------------------------------------------------------------- motion */

    /* Hold-to-move. The BROWSER DOES NOT DRIVE THE WIRE: it declares an intent
     * with a short lease and re-affirms while a control is held, and the server
     * owns both the 50 ms fast-jog repeat and the stop. See polaris-jog.h --
     * the head is not known to stop on its own when a client goes away, so the
     * dead man has to live on this side. */
    if (!strcmp(path, "/api/move")) {
        char ax[8] = "", sp[16] = "", gr[16] = "";
        long speed = 0, gear = 0;
        jog_axis_t axis;
        char out[512];
        int n;
        if (strcmp(method, "POST") && strcmp(method, "PUT")) {
            respond(fd, 405, "text/plain", "POST only\n", 10); return;
        }
        if (!param(qs, "axis", ax, sizeof ax) && body) param(body, "axis", ax, sizeof ax);
        if (!param(qs, "speed", sp, sizeof sp) && body) param(body, "speed", sp, sizeof sp);
        if (!param(qs, "gear", gr, sizeof gr) && body) param(body, "gear", gr, sizeof gr);
        if      (!strcmp(ax, "pan"))  axis = JOG_PAN;
        else if (!strcmp(ax, "tilt")) axis = JOG_TILT;
        else if (!strcmp(ax, "rot"))  axis = JOG_ROT;
        else { respond_400(fd, "axis must be pan, tilt or rot"); return; }
        if (sp[0] && !parse_long_strict(sp, &speed)) { respond_400(fd, "speed must be a number"); return; }
        if (gr[0] && !parse_long_strict(gr, &gear))  { respond_400(fd, "gear must be a number"); return; }
        if (plink_status() != PLINK_UP) {
            const char *msg = "{\"ok\":false,\"error\":\"control link is down\"}";
            respond(fd, 503, "application/json", msg, strlen(msg));
            return;
        }
        if (jog_set(axis, (int)speed, (int)gear) != 0) {
            const char *msg = "{\"ok\":false,\"error\":\"jog refused\"}";
            respond(fd, 502, "application/json", msg, strlen(msg));
            return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"lease_ms\":%.0f,\"jog\":", JOG_LEASE_MS);
        n += jog_status_json(out + n, (int)sizeof out - n);
        snprintf(out + n, sizeof out - n, "}");
        respond_json(fd, out);
        return;
    }

    /* Stop everything. Deliberately answers 200 even with the link down: the
     * caller asked for motion to end, and "there is no link" means it already
     * has. A UI that treats stop as failable will show a scary error at the
     * exact moment the user is trying to make something stop. */
    if (!strcmp(path, "/api/stop")) {
        char out[512];
        int n;
        jog_stop_all();
        n = snprintf(out, sizeof out, "{\"ok\":true,\"jog\":");
        n += jog_status_json(out + n, (int)sizeof out - n);
        snprintf(out + n, sizeof out - n, "}");
        respond_json(fd, out);
        return;
    }

    /* ---------------------------------------------------------- programmes */

    /* Timelapse and panorama run ON THE HEAD once started; the server owns the
     * progress poll so a run stays observable with no client connected (see
     * polaris-prog.h). Both MOVE MOTORS, so both are gated on confirm=1. */
    if (!strcmp(path, "/api/prog/lapse")) {
        char iv[24]="", sh[24]="", bl[24]="", fp[24]="", conf[8]="";
        lapse_params_t lp; char err[160]="", out[512]; int n;
        if (strcmp(method, "POST") && strcmp(method, "PUT")) { respond(fd, 405, "text/plain", "POST only\n", 10); return; }
        if (!param(qs,"interval",iv,sizeof iv) && body) param(body,"interval",iv,sizeof iv);
        if (!param(qs,"shots",sh,sizeof sh) && body) param(body,"shots",sh,sizeof sh);
        if (!param(qs,"bulb",bl,sizeof bl) && body) param(body,"bulb",bl,sizeof bl);
        if (!param(qs,"fps",fp,sizeof fp) && body) param(body,"fps",fp,sizeof fp);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        lp.interval_s = atof(iv);
        lp.shots = sh[0] ? atol(sh) : -1;
        lp.bulb_s = atof(bl);
        lp.fps = fp[0] ? atoi(fp) : 24;
        if (!(conf[0]=='1' || !strcmp(conf,"true"))) {
            /* No preview step for timelapse -- the guard is the confirm and the
             * derived-duration readout the UI shows before you press it. */
            respond(fd, 409, "application/json",
                "{\"ok\":false,\"error\":\"timelapse moves the mount and fires the shutter; resend with confirm=1\"}", 92);
            return;
        }
        if (prog_start_lapse(&lp, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m));
            return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"prog\":");
        n += prog_status_json(out+n, (int)sizeof out - n);
        snprintf(out+n, sizeof out - n, "}");
        respond_json(fd, out);
        return;
    }

    /* Panorama. Because the START payload is inference (see polaris-prog.h), a
     * GET here (or POST without confirm) returns the EXACT frame that would be
     * sent, so a human can read it before committing. confirm=1 sends it. */
    if (!strcmp(path, "/api/prog/pano")) {
        char cols[16]="", rows[16]="", ha[24]="", va[24]="", sd[8]="", ps[8]="", iv[8]="", bl[24]="", isp[8]="", conf[8]="";
        pano_params_t pp; char err[160]="", out[1024]; int n;
        if (!param(qs,"cols",cols,sizeof cols) && body) param(body,"cols",cols,sizeof cols);
        if (!param(qs,"rows",rows,sizeof rows) && body) param(body,"rows",rows,sizeof rows);
        if (!param(qs,"hangle",ha,sizeof ha) && body) param(body,"hangle",ha,sizeof ha);
        if (!param(qs,"vangle",va,sizeof va) && body) param(body,"vangle",va,sizeof va);
        if (!param(qs,"startdir",sd,sizeof sd) && body) param(body,"startdir",sd,sizeof sd);
        if (!param(qs,"perspot",ps,sizeof ps) && body) param(body,"perspot",ps,sizeof ps);
        if (!param(qs,"interval",iv,sizeof iv) && body) param(body,"interval",iv,sizeof iv);
        if (!param(qs,"bulb",bl,sizeof bl) && body) param(body,"bulb",bl,sizeof bl);
        if (!param(qs,"isp",isp,sizeof isp) && body) param(body,"isp",isp,sizeof isp);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        pp.h_num = cols[0] ? atoi(cols) : 0;
        pp.v_num = rows[0] ? atoi(rows) : 0;
        pp.h_angle = atof(ha);
        pp.v_angle = atof(va);
        pp.start_dir = sd[0] ? atoi(sd) : 1;
        pp.per_spot = ps[0] ? atoi(ps) : 1;
        pp.interval_s = iv[0] ? atoi(iv) : 0;
        pp.bulb_s = atof(bl);
        pp.isp = (isp[0]=='1' || !strcmp(isp,"true")) ? 1 : 0;

        if (!(conf[0]=='1' || !strcmp(conf,"true"))) {
            char frame[PLINK_ARGS_MAX], fesc[PLINK_ARGS_MAX*2], m[900];
            if (prog_check_pano(&pp, err, sizeof err) != 0) {
                json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"valid\":false,\"error\":\"%s\"}", out);
                respond(fd, 200, "application/json", m, strlen(m));
                return;
            }
            prog_pano_preview(&pp, frame, sizeof frame);
            json_escape(frame, fesc, sizeof fesc);
            /* `inferred` is the whole reason this endpoint exists: the UI shows
             * the frame and says the binding is a guess until hardware confirms. */
            snprintf(m, sizeof m,
                "{\"ok\":true,\"valid\":true,\"preview\":true,\"inferred\":true,"
                "\"shots\":%ld,\"frame\":\"%s\"}",
                (long)pp.h_num*pp.v_num*pp.per_spot, fesc);
            respond(fd, 200, "application/json", m, strlen(m));
            return;
        }
        if (prog_start_pano(&pp, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m));
            return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"prog\":");
        n += prog_status_json(out+n, (int)sizeof out - n);
        snprintf(out+n, sizeof out - n, "}");
        respond_json(fd, out);
        return;
    }

    /* HDR. GET/POST-without-confirm returns the exact frame AND the three real
     * shutter speeds it resolved to (from the camera's own list), so the bracket
     * is never a mystery before it fires. confirm=1 sends it. */
    if (!strcmp(path, "/api/prog/hdr")) {
        char sp[8]="", isp[8]="", conf[8]="";
        hdr_params_t hp; char err[160]="", out[1024]; int n;
        if (!param(qs,"spread",sp,sizeof sp) && body) param(body,"spread",sp,sizeof sp);
        if (!param(qs,"isp",isp,sizeof isp) && body) param(body,"isp",isp,sizeof isp);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        hp.spread = sp[0] ? atoi(sp) : 3;
        hp.isp = (isp[0]=='1' || !strcmp(isp,"true")) ? 1 : 0;
        if (!(conf[0]=='1' || !strcmp(conf,"true"))) {
            char frame[600], fesc[1200], m[1400];
            if (prog_check_hdr(&hp, err, sizeof err) != 0) {
                json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"valid\":false,\"error\":\"%s\"}", out);
                respond(fd, 200, "application/json", m, strlen(m)); return;
            }
            prog_hdr_preview(&hp, frame, sizeof frame);
            json_escape(frame, fesc, sizeof fesc);
            snprintf(m, sizeof m, "{\"ok\":true,\"valid\":true,\"preview\":true,\"frame\":\"%s\"}", fesc);
            respond(fd, 200, "application/json", m, strlen(m)); return;
        }
        if (prog_start_hdr(&hp, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"prog\":");
        n += prog_status_json(out+n, (int)sizeof out - n);
        snprintf(out+n, sizeof out - n, "}");
        respond_json(fd, out); return;
    }

    /* Focus stack. Setup (mark near/far, preview) then start. Racking the lens
     * between the marks goes through the ordinary 311 focus-adjust send. */
    if (!strcmp(path, "/api/prog/focus/mark")) {
        char v[8]="";
        if (!param(qs,"which",v,sizeof v) && body) param(body,"which",v,sizeof v);
        if (prog_focus_mark((v[0]=='1'||!strcmp(v,"far")||!strcmp(v,"end")) ? 1 : 0) != 0) {
            respond(fd, 503, "application/json", "{\"ok\":false,\"error\":\"control link is down\"}", 48); return;
        }
        respond_json(fd, "{\"ok\":true}"); return;
    }
    if (!strcmp(path, "/api/prog/focus")) {
        char sh[8]="", isp[8]="", prev[8]="", conf[8]="";
        focus_params_t fp; char err[160]="", out[512]; int n;
        if (!param(qs,"shots",sh,sizeof sh) && body) param(body,"shots",sh,sizeof sh);
        if (!param(qs,"isp",isp,sizeof isp) && body) param(body,"isp",isp,sizeof isp);
        if (!param(qs,"preview",prev,sizeof prev) && body) param(body,"preview",prev,sizeof prev);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        fp.shots = sh[0] ? atoi(sh) : 14;
        fp.isp = (isp[0]=='1' || !strcmp(isp,"true")) ? 1 : 0;
        if (prev[0]=='1' || !strcmp(prev,"true")) {
            if (prog_focus_preview(&fp, err, sizeof err) != 0) {
                char m[256]; json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
                respond(fd, 409, "application/json", m, strlen(m)); return;
            }
        } else if (conf[0]=='1' || !strcmp(conf,"true")) {
            if (prog_start_focus(&fp, err, sizeof err) != 0) {
                char m[256]; json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
                respond(fd, 409, "application/json", m, strlen(m)); return;
            }
        } else {
            /* No confirm, no preview: just validate. */
            char m[256];
            if (prog_check_focus(&fp, err, sizeof err) != 0) {
                json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"valid\":false,\"error\":\"%s\"}", out);
            } else snprintf(m, sizeof m, "{\"ok\":true,\"valid\":true}");
            respond(fd, 200, "application/json", m, strlen(m)); return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"prog\":");
        n += prog_status_json(out+n, (int)sizeof out - n);
        snprintf(out+n, sizeof out - n, "}");
        respond_json(fd, out); return;
    }

    /* Progress. Cheap read of server memory; the poll to the head runs in the
     * event loop, not here. */
    if (!strcmp(path, "/api/prog")) {
        char out[512];
        prog_status_json(out, sizeof out);
        respond_json(fd, out);
        return;
    }

    if (!strcmp(path, "/api/prog/cancel")) {
        prog_cancel();
        respond_json(fd, "{\"ok\":true}");
        return;
    }

    if (!strcmp(path, "/api/prog/pano/pause")) {
        char v[8]=""; int paused;
        if (!param(qs,"paused",v,sizeof v) && body) param(body,"paused",v,sizeof v);
        paused = (v[0]=='1' || !strcmp(v,"true"));
        if (prog_pano_pause(paused) != 0) { respond(fd, 409, "application/json", "{\"ok\":false,\"error\":\"no panorama running\"}", 46); return; }
        respond_json(fd, "{\"ok\":true}");
        return;
    }

    if (!strcmp(path, "/api/prog/pano/interval")) {
        char v[8]=""; long iv;
        if (!param(qs,"seconds",v,sizeof v) && body) param(body,"seconds",v,sizeof v);
        if (!parse_long_strict(v, &iv)) { respond_400(fd, "seconds must be a number"); return; }
        if (prog_pano_interval((int)iv) != 0) { respond(fd, 409, "application/json", "{\"ok\":false,\"error\":\"no panorama running\"}", 46); return; }
        respond_json(fd, "{\"ok\":true}");
        return;
    }

    /* -------------------------------------------------------------- astro */

    /* The astro session: mode 8 + the AHRS heartbeat, held open server-side so
     * neither lapses when the browser is away. Compass alignment is the browser
     * stand-in for the phone magnetometer; the solver on /legacy is the precise
     * path. See polaris-astro.h. */
    if (!strcmp(path, "/api/astro/enter")) {
        char err[160]="", out[256];
        if (astro_enter(g_lat, g_lon, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 503, "application/json", m, strlen(m)); return;
        }
        respond_json(fd, "{\"ok\":true}"); return;
    }
    if (!strcmp(path, "/api/astro/leave")) {
        astro_leave();
        respond_json(fd, "{\"ok\":true}"); return;
    }
    if (!strcmp(path, "/api/astro/align")) {
        char v[24]="", err[160]="", out[256];
        if (!param(qs,"compass",v,sizeof v) && body) param(body,"compass",v,sizeof v);
        if (!v[0]) { respond_400(fd, "compass (degrees) required"); return; }
        if (astro_align(atof(v), err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        respond_json(fd, "{\"ok\":true}"); return;
    }
    if (!strcmp(path, "/api/astro/track")) {
        char on[8]="", rate[8]="", half[8]="", err[160]="", out[256];
        if (!param(qs,"on",on,sizeof on) && body) param(body,"on",on,sizeof on);
        if (!param(qs,"rate",rate,sizeof rate) && body) param(body,"rate",rate,sizeof rate);
        if (!param(qs,"half",half,sizeof half) && body) param(body,"half",half,sizeof half);
        if (astro_track((on[0]=='1'||!strcmp(on,"true")) ? 1 : 0,
                        rate[0] ? atoi(rate) : 0,
                        (half[0]=='1'||!strcmp(half,"true")) ? 1 : 0,
                        err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        respond_json(fd, "{\"ok\":true}"); return;
    }
    if (!strcmp(path, "/api/astro")) {
        char out[512];
        astro_status_json(out, sizeof out);
        respond_json(fd, out); return;
    }
    /* Read-only plate-solve state for the web UI and external clients. The
     * shell hooks publish these JSON files atomically; expose them without
     * making the HTTP daemon parse or mutate the solve state. */
    if (!strcmp(path, "/api/astro/solve")) {
        char target[1024], frame[2048], out[4096];
        read_file("/app/sd/polaris-astro/target.json", target, sizeof target);
        read_file("/app/sd/polaris-astro/last-frame-solution.json", frame, sizeof frame);
        snprintf(out, sizeof out, "{\"target\":%s,\"last_frame\":%s}",
                 target[0] ? target : "null", frame[0] ? frame : "null");
        respond_json(fd, out); return;
    }

    /* GOTO a catalogue target: slew to RA/Dec and track it. The catalogue lives
     * in the browser (fixed J2000 coordinates); this just points the head. Uses
     * the SAME goto-radec the Alpaca/INDI/LX200 bridges use -- which tracks by
     * default -- so one code path aims the mount. MOVES: confirm-gated. */
    if (!strcmp(path, "/api/astro/goto")) {
        char ra[24]="", dec[24]="", nm[64]="", conf[8]="", cmd[640], out[1024], ub[64];
        double ra_deg, dec_deg;
        if (!param(qs,"ra",ra,sizeof ra) && body) param(body,"ra",ra,sizeof ra);
        if (!param(qs,"dec",dec,sizeof dec) && body) param(body,"dec",dec,sizeof dec);
        if (!param(qs,"name",nm,sizeof nm) && body) param(body,"name",nm,sizeof nm);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        if (!ra[0] || !dec[0]) { respond_400(fd, "ra and dec (degrees) required"); return; }
        ra_deg = atof(ra); dec_deg = atof(dec);
        if (ra_deg < 0 || ra_deg >= 360 || dec_deg < -90 || dec_deg > 90) {
            respond_400(fd, "ra 0..360, dec -90..90 (degrees)"); return; }
        if (!(conf[0]=='1' || !strcmp(conf,"true"))) {
            char m[256];
            snprintf(m, sizeof m, "{\"ok\":true,\"valid\":true,\"preview\":true,\"ra\":%.4f,\"dec\":%.4f}",
                     ra_deg, dec_deg);
            respond(fd, 200, "application/json", m, strlen(m)); return;
        }
        if (!g_have_pos) {
            const char *msg = "{\"ok\":false,\"error\":\"set your observing location first (Settings ▸ Observing site) — a go-to needs it to point\"}";
            respond(fd, 409, "application/json", msg, strlen(msg)); return;
        }
        if (!may_read_mount()) {
            const char *msg = "{\"ok\":false,\"error\":\"align the mount first — a GOTO on an unaligned head points nowhere\"}";
            respond(fd, 409, "application/json", msg, strlen(msg)); return;
        }
        utc_arg(ub, sizeof ub);
        /* Background it so the browser is not held for the ~10 s slew; the astro
         * tab polls position. goto-radec tracks by default. When explicitly
         * enabled, use the same post-GOTO solve wrapper as the BenroConnect
         * watcher: it captures live view after arrival, validates the solve,
         * records the target, and only applies 527 when GOTO_SOLVE_APPLY=1. */
        if (getenv("GOTO_PLATESOLVE") && !strcmp(getenv("GOTO_PLATESOLVE"), "1"))
            snprintf(cmd, sizeof cmd,
                "timeout -t 180 env LAT=%.6f LON=%.6f FOCAL_MM=%.0f "
                "SOLVER_BIN=%s INDEPENDENT_CATALOG=%s "
                "GOTO_SOLVE_APPLY=%s GOTO_SOLVE_RECENTER=%s "
                "sh %s/polaris-goto-solve.sh --ra %.6f --dec %.6f >/dev/null 2>&1 &",
                g_lat, g_lon, g_focal,
                getenv("SOLVER_BIN") ? getenv("SOLVER_BIN") : "polaris-solve",
                getenv("INDEPENDENT_CATALOG") ? getenv("INDEPENDENT_CATALOG") : "/app/sd/polaris-astro/catalogue.polcat",
                getenv("GOTO_SOLVE_APPLY") ? getenv("GOTO_SOLVE_APPLY") : "0",
                getenv("GOTO_SOLVE_RECENTER") ? getenv("GOTO_SOLVE_RECENTER") : "1",
                g_astro, ra_deg, dec_deg);
        else
            snprintf(cmd, sizeof cmd,
                "timeout -t 60 %s/polaris-mount --host %s --port %d --lat %.6f --lon %.6f %s "
                "goto-radec --refine-arcmin 0.1 --ra %.6f --dec %.6f >/dev/null 2>&1 &",
                g_astro, g_mount_host, g_mount_port, g_lat, g_lon, ub, ra_deg, dec_deg);
        if (system(cmd) == -1) {}
        { char nesc[128]; json_escape(nm, nesc, sizeof nesc);
          snprintf(out, sizeof out,
            "{\"ok\":true,\"slewing\":true,\"ra\":%.4f,\"dec\":%.4f,\"name\":\"%s\"}",
            ra_deg, dec_deg, nesc); }
        respond_json(fd, out); return;
    }

    /* Start the in-head astro capture sequence: a 272 lapse with an integer
     * interval, which is exactly the astro-lapse shape (StarrySkyLayout, mode 8)
     * -- the head does its own stacking (starskyStack). CAVEAT, surfaced in the
     * UI: an externally-triggered capture in astro mode is documented as
     * unreliable (solve-now.sh), so this is an attempt, not a guarantee. */
    if (!strcmp(path, "/api/astro/capture")) {
        char iv[16]="", sh[16]="", bl[16]="", conf[8]="";
        lapse_params_t lp; char err[160]="", out[512]; int n;
        if (!param(qs,"interval",iv,sizeof iv) && body) param(body,"interval",iv,sizeof iv);
        if (!param(qs,"shots",sh,sizeof sh) && body) param(body,"shots",sh,sizeof sh);
        if (!param(qs,"bulb",bl,sizeof bl) && body) param(body,"bulb",bl,sizeof bl);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        lp.interval_s = iv[0] ? (double)atoi(iv) : 4;   /* astro uses INTEGER seconds */
        lp.shots = sh[0] ? atol(sh) : -1;               /* -1 = unbounded stack       */
        lp.bulb_s = atof(bl);
        lp.fps = 24;
        if (!(conf[0]=='1' || !strcmp(conf,"true"))) {
            respond(fd, 409, "application/json",
                "{\"ok\":false,\"error\":\"astro capture moves the mount and fires the shutter; resend with confirm=1\"}", 100);
            return;
        }
        if (prog_start_lapse(&lp, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"prog\":");
        n += prog_status_json(out+n, (int)sizeof out - n);
        snprintf(out+n, sizeof out - n, "}");
        respond_json(fd, out); return;
    }

    /* Restricted-angle (travel-limit) state. RELEASING the limits (state:1) lets
     * the head reach the zenith or ground angle -- and lets it swing into its
     * own Astro Kit or the tripod. So 542 is deliberately NOT in the generic
     * send allowlist; this dedicated route is the only way to release it, and a
     * release REQUIRES a physical-attestation flag (attest=1) -- exactly as the
     * app makes the user confirm "Aligned Manually. Enable It". Re-enforcing the
     * limits (state:0) is always safe and needs no attestation. Polarity is
     * inverted: state:0 = limits ENFORCED (safe), state:1 = RELEASED. */
    if (!strcmp(path, "/api/astro/limits")) {
        char st[8]="", at[8]="", out[512];
        if (!strcmp(method, "GET")) {
            const plink_slot_t *s;
            int released = -1;
            if (plink_status() == PLINK_UP) plink_send(541, 3, "");   /* prime a fresh read */
            s = plink_get(541);
            if (s) released = (int)plink_arg_num(s->args, "state", -1);
            snprintf(out, sizeof out, "{\"ok\":true,\"released\":%s}",
                     released == 1 ? "true" : released == 0 ? "false" : "null");
            respond_json(fd, out); return;
        }
        if (!param(qs,"state",st,sizeof st) && body) param(body,"state",st,sizeof st);
        if (!param(qs,"attest",at,sizeof at) && body) param(body,"attest",at,sizeof at);
        {
            int want   = (st[0]=='1' || !strcmp(st,"true")) ? 1 : 0;
            int attest = (at[0]=='1' || !strcmp(at,"true")) ? 1 : 0;
            const char *msg;
            if (plink_status() != PLINK_UP) {
                msg = "{\"ok\":false,\"error\":\"control link is down\"}";
                respond(fd, 503, "application/json", msg, strlen(msg)); return;
            }
            if (want && !attest) {
                msg = "{\"ok\":false,\"error\":\"releasing the travel limits lets the head swing into its "
                      "own Astro Kit or the tripod — confirm you have physically checked the clearance, "
                      "then retry with attest=1\"}";
                respond(fd, 409, "application/json", msg, strlen(msg)); return;
            }
            plink_send(542, 3, want ? "state:1;" : "state:0;");
            fprintf(stderr, "[astro] travel limits %s\n", want ? "RELEASED (attested)" : "enforced");
            snprintf(out, sizeof out, "{\"ok\":true,\"released\":%s}", want ? "true" : "false");
            respond_json(fd, out); return;
        }
    }

    /* Astro autofocus: sweep the focuser and settle at the sharpest stars.
     * GET returns {status, progress} where progress is the sweep's own JSON
     * (step, V-curve samples, best). POST confirm=1 starts a sweep; POST stop=1
     * aborts one. It drives the focuser automatically, so it is confirm-gated and
     * needs the link up; the sweep itself scores frames with the HFR metric. */
    if (!strcmp(path, "/api/astro/autofocus")) {
        if (!strcmp(method, "GET")) {
            char status[32], prog[8192], out[8500];
            read_file(AF_STATUS, status, sizeof status);
            read_file(AF_JSON, prog, sizeof prog);
            if (strncmp(status, "running", 7) == 0 && !af_running()) strcpy(status, "failed");
            if (!prog[0]) strcpy(prog, "{\"state\":\"idle\"}");
            else { size_t L = strlen(prog); while (L && (prog[L-1]=='\n'||prog[L-1]=='\r')) prog[--L]=0; }
            snprintf(out, sizeof out, "{\"ok\":true,\"status\":\"%.16s\",\"progress\":%s}",
                     status[0] ? status : "idle", prog);
            respond_json(fd, out); return;
        }
        {
            char conf[8]="", stop[8]="", v[16]="";
            int steps = 12, adj = 1, backlash = 3; double settle = 0.8;
            if (!param(qs,"stop",stop,sizeof stop) && body) param(body,"stop",stop,sizeof stop);
            if (stop[0]=='1' || !strcmp(stop,"true")) {
                char pb[32]; long jp; read_file(AF_PID, pb, sizeof pb); jp = atol(pb);
                if (jp > 0) kill((pid_t)jp, SIGTERM);
                af_set("failed");
                respond_json(fd, "{\"ok\":true,\"stopped\":true}"); return;
            }
            if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
            if (!(conf[0]=='1' || !strcmp(conf,"true"))) {
                const char *m = "{\"ok\":false,\"error\":\"autofocus sweeps the focuser automatically; resend with confirm=1\"}";
                respond(fd, 409, "application/json", m, strlen(m)); return;
            }
            if (plink_status() != PLINK_UP) {
                const char *m = "{\"ok\":false,\"error\":\"control link is down — connect and turn live view on first\"}";
                respond(fd, 503, "application/json", m, strlen(m)); return;
            }
            if (af_running()) {
                const char *m = "{\"ok\":false,\"error\":\"autofocus already running\"}";
                respond(fd, 409, "application/json", m, strlen(m)); return;
            }
            if ((param(qs,"steps",v,sizeof v) || (body && param(body,"steps",v,sizeof v))) && v[0]) {
                steps = atoi(v); if (steps < 3) steps = 3; if (steps > 40) steps = 40; }
            v[0]=0; if ((param(qs,"adj",v,sizeof v) || (body && param(body,"adj",v,sizeof v))) && v[0]) {
                adj = atoi(v); if (adj < 1) adj = 1; if (adj > 10) adj = 10; }
            v[0]=0; if ((param(qs,"settle",v,sizeof v) || (body && param(body,"settle",v,sizeof v))) && v[0]) {
                settle = atof(v); if (settle < 0) settle = 0; if (settle > 5) settle = 5; }
            v[0]=0; if ((param(qs,"backlash",v,sizeof v) || (body && param(body,"backlash",v,sizeof v))) && v[0]) {
                backlash = atoi(v); if (backlash < 0) backlash = 0; if (backlash > 20) backlash = 20; }
            start_autofocus(steps, settle, adj, backlash);
            respond_json(fd, "{\"ok\":true,\"started\":true}"); return;
        }
    }

    /* --------------------------------------------------- free program (283) */

    /* Fly the head with the jog, capture its pose as a keyframe, repeat, then
     * play. Keyframes are held server-side between captures. */
    if (!strcmp(path, "/api/prog/plc/key")) {
        char v[16]="", err[160]="", out[256];
        double t;
        if (!param(qs,"t",v,sizeof v) && body) param(body,"t",v,sizeof v);
        t = atof(v);
        { int n = prog_plc_add_key(t, err, sizeof err);
          if (n < 0) { char m[256]; json_escape(err, out, sizeof out);
              snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
              respond(fd, 409, "application/json", m, strlen(m)); return; }
          snprintf(out, sizeof out, "{\"ok\":true,\"keys\":%d}", n);
          respond_json(fd, out); return; }
    }
    if (!strcmp(path, "/api/prog/plc/clear")) {
        prog_plc_clear();
        respond_json(fd, "{\"ok\":true,\"keys\":0}"); return;
    }
    if (!strcmp(path, "/api/prog/plc")) {
        char pi[16]="", pc[16]="", hold[8]="", appt[16]="", conf[8]="";
        plc_params_t pp; char err[160]="", out[2048]; int n;
        memset(&pp, 0, sizeof pp);
        if (!param(qs,"photo_interval",pi,sizeof pi) && body) param(body,"photo_interval",pi,sizeof pi);
        if (!param(qs,"photo_count",pc,sizeof pc) && body) param(body,"photo_count",pc,sizeof pc);
        if (!param(qs,"hold",hold,sizeof hold) && body) param(body,"hold",hold,sizeof hold);
        if (!param(qs,"appointment",appt,sizeof appt) && body) param(body,"appointment",appt,sizeof appt);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        /* Pull the captured keyframes back out via the module's own store. */
        pp.n_keys = prog_plc_key_count_export(pp.keys, PLC_MAX_KEYS);
        pp.photo_interval_s = atof(pi);
        pp.photo_count = pc[0] ? atol(pc) : -1;
        pp.hold = (hold[0]=='1'||!strcmp(hold,"true")) ? 1 : 0;
        pp.appointment_unix = appt[0] ? atol(appt) : 0;
        if (!(conf[0]=='1'||!strcmp(conf,"true"))) {
            char frame[2048], fesc[3072], m[3300];
            if (prog_check_plc(&pp, err, sizeof err) != 0) {
                json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"valid\":false,\"error\":\"%s\"}", out);
                respond(fd, 200, "application/json", m, strlen(m)); return;
            }
            prog_plc_preview(&pp, frame, sizeof frame);
            json_escape(frame, fesc, sizeof fesc);
            snprintf(m, sizeof m, "{\"ok\":true,\"valid\":true,\"preview\":true,\"keys\":%d,\"frame\":\"%s\"}", pp.n_keys, fesc);
            respond(fd, 200, "application/json", m, strlen(m)); return;
        }
        if (prog_start_plc(&pp, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"prog\":");
        n += prog_status_json(out+n, (int)sizeof out - n);
        snprintf(out+n, sizeof out - n, "}");
        respond_json(fd, out); return;
    }

    /* ---------------------------------------------------- path-lapse (272) */

    /* A motion timelapse: fly the head, capture a waypoint with the frames to
     * shoot on the leg INTO it, repeat (2..8 points), then run. Same server-held
     * capture-then-play shape as the free program; same 272 opcode as timelapse
     * so it reports on the identical step-4 poll. Moves motors -> confirm gated. */
    if (!strcmp(path, "/api/prog/pathlapse/wp")) {
        char v[16]="", err[160]="", out[256]; long pc;
        if (!param(qs,"count",v,sizeof v) && body) param(body,"count",v,sizeof v);
        /* -1 (or "inf") = shoot for the whole leg; otherwise a positive count. */
        pc = (v[0]=='\0') ? -1 : (!strcmp(v,"inf") ? -1 : atol(v));
        { int n = prog_pathlapse_add_wp(pc, err, sizeof err);
          if (n < 0) { char m[256]; json_escape(err, out, sizeof out);
              snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
              respond(fd, 409, "application/json", m, strlen(m)); return; }
          snprintf(out, sizeof out, "{\"ok\":true,\"waypoints\":%d}", n);
          respond_json(fd, out); return; }
    }
    if (!strcmp(path, "/api/prog/pathlapse/clear")) {
        prog_pathlapse_clear();
        respond_json(fd, "{\"ok\":true,\"waypoints\":0}"); return;
    }
    if (!strcmp(path, "/api/prog/pathlapse")) {
        char iv[24]="", conf[8]="";
        pathlapse_params_t pp; char err[160]="", out[2048]; int n;
        memset(&pp, 0, sizeof pp);
        if (!param(qs,"interval",iv,sizeof iv) && body) param(body,"interval",iv,sizeof iv);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        pp.interval_s = atof(iv);
        pp.n_wp = prog_pathlapse_wp_export(pp.wp, PATHLAPSE_MAX_WP);
        if (!(conf[0]=='1'||!strcmp(conf,"true"))) {
            char frame[2048], fesc[3072], m[3300];
            if (prog_check_pathlapse(&pp, err, sizeof err) != 0) {
                json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"valid\":false,\"error\":\"%s\"}", out);
                respond(fd, 200, "application/json", m, strlen(m)); return;
            }
            prog_pathlapse_preview(&pp, frame, sizeof frame);
            json_escape(frame, fesc, sizeof fesc);
            snprintf(m, sizeof m, "{\"ok\":true,\"valid\":true,\"preview\":true,\"waypoints\":%d,\"frame\":\"%s\"}", pp.n_wp, fesc);
            respond(fd, 200, "application/json", m, strlen(m)); return;
        }
        if (prog_start_pathlapse(&pp, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"prog\":");
        n += prog_status_json(out+n, (int)sizeof out - n);
        snprintf(out+n, sizeof out - n, "}");
        respond_json(fd, out); return;
    }

    /* ---------------------------------------------------------- sun (277) */

    /* A scheduled sunrise/sunset lapse: the head does the solar GOTO and parks.
     * The window is clamped to now ±1h by the head, so the client's clock is the
     * authority for the pre-flight range check (the device clock is not UTC).
     * The UI passes `now` (its own unix time). GET/POST-without-confirm previews
     * the exact 277 frame; confirm=1 sends it. Moves motors -> confirm gated. */
    if (!strcmp(path, "/api/prog/sun")) {
        char set[8]="", iv[24]="", st[24]="", en[24]="", nw[24]="", conf[8]="";
        sun_params_t sp; char err[160]="", out[512]; long now = 0; int n;
        memset(&sp, 0, sizeof sp);
        if (!param(qs,"sunset",set,sizeof set) && body) param(body,"sunset",set,sizeof set);
        if (!param(qs,"interval",iv,sizeof iv) && body) param(body,"interval",iv,sizeof iv);
        if (!param(qs,"start",st,sizeof st) && body) param(body,"start",st,sizeof st);
        if (!param(qs,"end",en,sizeof en) && body) param(body,"end",en,sizeof en);
        if (!param(qs,"now",nw,sizeof nw) && body) param(body,"now",nw,sizeof nw);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);
        sp.sunset = (set[0]=='1'||!strcmp(set,"true")||!strcmp(set,"sunset")) ? 1 : 0;
        sp.interval_s = atof(iv);
        sp.start_unix = atol(st);
        sp.end_unix   = atol(en);
        now = nw[0] ? atol(nw) : 0;
        if (!(conf[0]=='1'||!strcmp(conf,"true"))) {
            char frame[512], fesc[1024], m[1400];
            if (prog_check_sun(&sp, now, err, sizeof err) != 0) {
                json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"valid\":false,\"error\":\"%s\"}", out);
                respond(fd, 200, "application/json", m, strlen(m)); return;
            }
            prog_sun_preview(&sp, frame, sizeof frame);
            json_escape(frame, fesc, sizeof fesc);
            snprintf(m, sizeof m, "{\"ok\":true,\"valid\":true,\"preview\":true,\"frame\":\"%s\"}", fesc);
            respond(fd, 200, "application/json", m, strlen(m)); return;
        }
        /* Range-check with the CLIENT clock before committing (start_sun skips
         * the now-check because the device clock cannot be trusted for it). */
        if (prog_check_sun(&sp, now, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        if (prog_start_sun(&sp, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"prog\":");
        n += prog_status_json(out+n, (int)sizeof out - n);
        snprintf(out+n, sizeof out - n, "}");
        respond_json(fd, out); return;
    }

    /* -------------------------------------------------- holy grail (305) */

    /* Configure the day->night exposure ramp. NOT a run: it uploads the target
     * brightness curve and the three axis ranges the head applies during a
     * timelapse/path-lapse, and the ramp meters through the external Optical
     * Matrix Sensor Module accessory (docs/APP-FEATURES.md 3.7). No motor and no
     * shutter, so there is no confirm gate -- but the axis-value and priority
     * encodings are inferred, so a POST without confirm returns the exact 305
     * batch to read first; confirm=1 uploads it. `/off` disables the ramp;
     * `/status` reports the enable flag and the last runtime brightness. */
    if (!strcmp(path, "/api/prog/grail")) {
        char en[8]="", pr[32]="", isoen[8]="", isolo[16]="", isohi[16]="",
             fen[8]="", flo[16]="", fhi[16]="", sen[8]="", sh[64]="",
             curve[2048]="", conf[8]="";
        grail_params_t gp; char err[160]="", out[512]; int n;
        memset(&gp, 0, sizeof gp);
        if (!param(qs,"enable",en,sizeof en) && body) param(body,"enable",en,sizeof en);
        if (!param(qs,"priority",pr,sizeof pr) && body) param(body,"priority",pr,sizeof pr);
        if (!param(qs,"iso_en",isoen,sizeof isoen) && body) param(body,"iso_en",isoen,sizeof isoen);
        if (!param(qs,"iso_lo",isolo,sizeof isolo) && body) param(body,"iso_lo",isolo,sizeof isolo);
        if (!param(qs,"iso_hi",isohi,sizeof isohi) && body) param(body,"iso_hi",isohi,sizeof isohi);
        if (!param(qs,"f_en",fen,sizeof fen) && body) param(body,"f_en",fen,sizeof fen);
        if (!param(qs,"f_lo",flo,sizeof flo) && body) param(body,"f_lo",flo,sizeof flo);
        if (!param(qs,"f_hi",fhi,sizeof fhi) && body) param(body,"f_hi",fhi,sizeof fhi);
        if (!param(qs,"s_en",sen,sizeof sen) && body) param(body,"s_en",sen,sizeof sen);
        if (!param(qs,"shutter",sh,sizeof sh) && body) param(body,"shutter",sh,sizeof sh);
        if (!param(qs,"curve",curve,sizeof curve) && body) param(body,"curve",curve,sizeof curve);
        if (!param(qs,"confirm",conf,sizeof conf) && body) param(body,"confirm",conf,sizeof conf);

        gp.enable = (en[0]=='1'||!strcmp(en,"true")) ? 1 : 0;
        if (pr[0] &&                                     /* "a,b,c" -> opt-in */
            sscanf(pr, "%d,%d,%d", &gp.priority[0], &gp.priority[1], &gp.priority[2]) == 3)
            gp.set_priority = 1;
        gp.iso_en = (isoen[0]=='1'||!strcmp(isoen,"true")) ? 1 : 0;
        gp.iso_lo = isolo[0] ? atol(isolo) : 0;
        gp.iso_hi = isohi[0] ? atol(isohi) : 0;
        gp.f_en = (fen[0]=='1'||!strcmp(fen,"true")) ? 1 : 0;
        gp.f_lo = atof(flo); gp.f_hi = atof(fhi);
        gp.s_en = (sen[0]=='1'||!strcmp(sen,"true")) ? 1 : 0;
        if (sh[0]) sscanf(sh, "%d,%d,%d,%d", &gp.s[0], &gp.s[1], &gp.s[2], &gp.s[3]);
        {   /* curve: "dmin/ev,dmin/ev,..." */
            char *save = NULL, *tok;
            gp.n_nodes = 0;
            for (tok = strtok_r(curve, ",", &save); tok && gp.n_nodes < GRAIL_MAX_NODES;
                 tok = strtok_r(NULL, ",", &save)) {
                int dm; double ev;
                if (sscanf(tok, "%d/%lf", &dm, &ev) == 2) {
                    gp.node[gp.n_nodes].dmin = dm;
                    gp.node[gp.n_nodes].ev = ev;
                    gp.n_nodes++;
                }
            }
        }
        /* The line-0 anchor is mandatory; default it if the client sent none. */
        if (gp.n_nodes == 0) { gp.node[0].dmin = 0; gp.node[0].ev = 0; gp.n_nodes = 1; }

        if (!(conf[0]=='1'||!strcmp(conf,"true"))) {
            char frame[3072], fesc[4096], m[4300];
            if (prog_grail_check(&gp, err, sizeof err) != 0) {
                json_escape(err, out, sizeof out);
                snprintf(m, sizeof m, "{\"ok\":false,\"valid\":false,\"error\":\"%s\"}", out);
                respond(fd, 200, "application/json", m, strlen(m)); return;
            }
            prog_grail_preview(&gp, frame, sizeof frame);
            json_escape(frame, fesc, sizeof fesc);
            /* `inferred` flags that the axis-value and priority encodings are a
             * best guess (like panorama) so the UI can say so before it sends. */
            snprintf(m, sizeof m,
                "{\"ok\":true,\"valid\":true,\"preview\":true,\"inferred\":true,"
                "\"nodes\":%d,\"frame\":\"%s\"}", gp.n_nodes, fesc);
            respond(fd, 200, "application/json", m, strlen(m)); return;
        }
        if (prog_grail_apply(&gp, err, sizeof err) != 0) {
            char m[256]; json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        n = snprintf(out, sizeof out, "{\"ok\":true,\"enabled\":%s}",
                     prog_grail_enabled() ? "true" : "false");
        respond(fd, 200, "application/json", out, (size_t)n); return;
    }
    if (!strcmp(path, "/api/prog/grail/off")) {
        char err[160]="", out[256], m[256];
        if (prog_grail_disable(err, sizeof err) != 0) {
            json_escape(err, out, sizeof out);
            snprintf(m, sizeof m, "{\"ok\":false,\"error\":\"%s\"}", out);
            respond(fd, 409, "application/json", m, strlen(m)); return;
        }
        respond_json(fd, "{\"ok\":true,\"enabled\":false}"); return;
    }
    if (!strcmp(path, "/api/prog/grail/status")) {
        char br[PLINK_ARGS_MAX], bresc[PLINK_ARGS_MAX*2], out[1200];
        prog_grail_brightness(br, sizeof br);
        json_escape(br, bresc, sizeof bresc);
        snprintf(out, sizeof out, "{\"enabled\":%s,\"brightness\":\"%s\"}",
                 prog_grail_enabled() ? "true" : "false", bresc);
        respond_json(fd, out); return;
    }

    /* What the UI is allowed to send, so it can grey out what it cannot do
     * instead of discovering it with a 403 mid-gesture. */
    if (!strcmp(path, "/api/link/opcodes")) {
        char out[8192];
        int n = 0; size_t i;
        n += snprintf(out + n, sizeof out - n, "{\"opcodes\":[");
        for (i = 0; i < OPCODE_COUNT && n < (int)sizeof out - 256; i++) {
            n += snprintf(out + n, sizeof out - n,
                "%s{\"cmd\":%d,\"name\":\"%s\",\"sub\":%d,\"moves\":%s,\"note\":\"%s\"}",
                i ? "," : "", OPCODES[i].cmd, OPCODES[i].name, OPCODES[i].sub,
                OPCODES[i].moves ? "true" : "false", OPCODES[i].note);
        }
        n += snprintf(out + n, sizeof out - n, "]}");
        respond_json(fd, out);
        return;
    }

    if (!strcmp(path, "/api/state")) {
        char status[32], log[4096], logesc[8192], result[4096], raw[1024], out[16384];
        double alt = 0, az = 0;
        int aligned = 0, tracking = 0, want_mount = 0, mount_blocked = 0;
        long elapsed = 0;
        solve_job_alive();
        read_file(JOB_STATUS, status, sizeof status);
        if (!status[0]) snprintf(status, sizeof status, "idle");
        { char *e = status + strlen(status);
          while (e > status && (e[-1]=='\n'||e[-1]==' ')) *--e = 0; }
        read_tail(JOB_LOG, log, sizeof log);
        json_escape(log, logesc, sizeof logesc);
        int preview = access(JOB_PREVIEW, F_OK) == 0;
        read_file(preview ? JOB_PREVIEW : JOB_RESULT, result, sizeof result);
        { char *e = strchr(result, '\n'); if (e) *e = 0; }
        if (!strcmp(status, "running") || !strstr(result, "\"solved\""))
            snprintf(result, sizeof result, "null");

        /* DO NOT poll the mount on a timer.
         *
         * Every polaris-mount call opens a fresh TCP connection to the control
         * port; the device treats each one as an app connecting
         * (SP_EVENT_APP_CONNECT) and answers with a state push. With the page
         * polling on an interval that nagged the Benro app into repeatedly
         * prompting for compass calibration -- confirmed by isolation: httpd
         * idle produced 0 connections in 15 s, four /api/state polls produced
         * exactly four. Caching only reduced the rate; the fix is to not do it
         * unless the user actually asks.
         *
         * Mount fields are populated ONLY for /api/state?mount=1, which the
         * page issues from an explicit Refresh button. */
        /* Alignment/mode always come from the LOG -- free, no connections. */
        { int lmode, ltrack;
          if (log_state(&lmode, &ltrack) && ltrack >= 0) note_track(ltrack);
          (void)lmode;
          aligned  = (g_last_track >= 0 && g_last_track != 3);
          tracking = (g_last_track == 1); }

        /* An ACTIVE read (which opens a connection) happens only when asked
         * AND only when the mount is already aligned. While it is unaligned --
         * i.e. exactly when the app is running its calibration -- connecting
         * makes the app re-prompt for compass calibration, so we refuse. */
        { char mq[8];
          if (param(qs, "mount", mq, sizeof mq) && mq[0] == '1')
              want_mount = 1; }
        if (want_mount && !may_read_mount()) {
            want_mount = 0;
            mount_blocked = 1;
        }
        if (want_mount && mount_pose(&alt, &az, raw, sizeof raw)) {
            /* a real read is authoritative -- record it for later decisions */
            { const char *t = strstr(raw, "\"track\":");
              if (t) { note_track(atoi(t + 8)); tracking = atoi(t + 8) == 1; } }
            if (strstr(raw, "\"aligned\":true")) aligned = 1;
            else if (strstr(raw, "\"aligned\":false")) aligned = 0;
        }
        { char sb[32]; long st0; read_file(JOB_START, sb, sizeof sb); st0 = atol(sb);
          elapsed = (st0 > 0 && !strcmp(status, "running")) ? (long)time(NULL) - st0 : 0; }
        snprintf(out, sizeof out,
            "{\"job\":%lu,\"solver\":\"%s\",\"apply_requested\":%s,"
            "\"status\":\"%s\",\"elapsed_sec\":%ld,\"mount_read\":%s,\"mount_blocked\":%s,"
            "\"alt\":%.4f,\"az\":%.4f,"
            "\"aligned\":%s,\"tracking\":%s,\"solution\":%s,\"log\":\"%s\"}",
            solve_sequence, preview ? "native" : "reference",
            job_apply ? "true" : "false", status, elapsed, want_mount?"true":"false", mount_blocked?"true":"false", alt, az,
            aligned?"true":"false", tracking?"true":"false", result, logesc);
        respond_json(fd, out);
        return;
    }

    /* Focal length. GET reports what the solver will use and where it came
     * from; POST sets or clears the manual override.
     *
     * The override exists because a telescope or an adapted manual lens has no
     * electrical contacts and reports NO focal length, and a body will stamp a
     * stale value into EXIF for one. A typed-in number is better information
     * than anything we can infer, so it outranks EXIF. "auto" deletes it. */
    /* Cancel a running solve. A range search runs for minutes and there was no
     * way to stop it except waiting -- during which every other solve request
     * was refused. */
    if (!strcmp(path, "/api/cancel")) {
        char pb[32]; long jp = 0; int killed = 0;
        read_file(JOB_PID, pb, sizeof pb);
        jp = atol(pb);
        if (jp > 0 && kill((pid_t)jp, 0) == 0) {
            /* the job is a session leader (setsid), so signal the whole group
             * -- killing only the shell would leave polaris-solve running and
             * still holding the cpu. */
            kill((pid_t)-jp, SIGTERM);
            kill((pid_t)jp, SIGTERM);
            killed = 1;
        }
        set_status("failed");
        unlink(JOB_PID);
        respond_json(fd, killed ? "{\"cancelled\":true}"
                                : "{\"cancelled\":false,\"reason\":\"nothing running\"}");
        return;
    }

    /* Keep the wifi radio awake.
     *
     * The firmware powers wifi down 60 s after the last client disconnects
     * ("wifi auto off" in its own log) and unloads the driver, which takes the
     * SSID, ssh and this page with it. There is no setting for that, so the
     * workaround is to stay connected: one idle TCP connection to the control
     * port keeps the client count above zero.
     *
     * OFF by default and deliberately so -- it costs battery, and the device
     * counts our connection as an app connecting, which is what makes the Benro
     * app demand a compass calibration while the mount is unaligned. The helper
     * therefore waits for alignment before it connects. */
    /* Home-network (station) configuration and control.
     *
     * HOW THE PASSWORD IS HANDLED, because this is the one place the page
     * carries a real secret:
     *   - accepted ONLY in the request BODY, never the query string, which is
     *     the part that ends up in browser history and proxy logs;
     *   - never written to any log and never echoed back -- GET returns the
     *     SSID and whether a key is configured, never the key;
     *   - never placed on a command line, because argv is world-readable
     *     through /proc; it goes to wpa_passphrase on stdin via a 0600 file
     *     that is unlinked immediately;
     *   - only the PSK HASH is stored. wpa_passphrase helpfully repeats the
     *     plaintext back as a "#psk=" comment; that line is stripped.
     *
     * What this does NOT do is make the transport secure: the page is plain
     * HTTP. The link itself is WPA2-encrypted between your device and the
     * Polaris AP, so it is not in the clear over the air, but anything already
     * on that AP could read it. The ssh path (setup-wifi.sh) avoids that. */
    if (!strcmp(path, "/api/wifi")) {
        char out[1024];
        const char *WD = "/app/sd/polaris-wifi";
        /* #302: the PSK hash is a credential, but /app/sd is vfat fmask=0022
           -- chmod 600 there is a silent no-op and the file sits world-
           readable at 755. The config therefore lives on UBIFS
           (/var/lib/polaris/wpa.conf) where permissions are honoured.
           Reads fall back to the SD path so existing cards keep working;
           writes always go to UBIFS. Keep this resolver in agreement with
           setup-wifi.sh / polaris-apsta.sh / polaris-autojoin.sh. */
        const char *WPA_UBIFS = "/var/lib/polaris/wpa.conf";
        const char *WPA_SD = "/app/sd/polaris-wifi/wpa.conf";
        char action[16] = "", ssid[128] = "", psk[128] = "";

        if (!strcmp(method, "POST") || !strcmp(method, "PUT")) {
            if (body) {
                param_body(body, "action", action, sizeof action);
                param_body(body, "ssid", ssid, sizeof ssid);
                param_body(body, "psk", psk, sizeof psk);
            }
            if (!action[0]) param(qs, "action", action, sizeof action);

            if (!strcmp(action, "save")) {
                char cmd[768], tmp[64] = "/tmp/.wpa-psk";
                FILE *f;
                size_t i;
                /* An SSID goes onto wpa_passphrase's command line, so refuse
                 * anything that could break out of the quoting. */
                for (i = 0; ssid[i]; i++) {
                    if (ssid[i] == '\'' || ssid[i] == '"' || ssid[i] == '\\' ||
                        ssid[i] == '`'  || ssid[i] == '$' || ssid[i] == '\n') {
                        respond_json(fd, "{\"ok\":false,\"error\":\"that SSID contains a "
                            "character this cannot safely quote (quote, backslash, backtick "
                            "or $) -- use the ssh setup script instead\"}");
                        memset(psk, 0, sizeof psk);
                        return;
                    }
                }
                if (!ssid[0] || strlen(psk) < 8) {
                    respond_json(fd, "{\"ok\":false,\"error\":\"need an SSID and a password "
                        "of at least 8 characters\"}");
                    memset(psk, 0, sizeof psk);
                    return;
                }
                f = fopen(tmp, "w");
                if (!f) { respond_json(fd, "{\"ok\":false,\"error\":\"cannot stage the key\"}");
                          memset(psk, 0, sizeof psk); return; }
                chmod(tmp, 0600);
                fputs(psk, f);
                fclose(f);
                memset(psk, 0, sizeof psk);          /* out of our memory too */

                snprintf(cmd, sizeof cmd,
                    "cd %s && { echo ctrl_interface=/var/run/wpa_supplicant; "
                    "echo update_config=1; "
                    "./wpa_passphrase '%s' < %s | grep -v '^[[:space:]]*#psk='; } "
                    "> .wpa.tmp 2>/dev/null && mkdir -p /var/lib/polaris && "
                    "mv .wpa.tmp %s && chmod 600 %s",
                    WD, ssid, tmp, WPA_UBIFS, WPA_UBIFS);
                { int rc = system(cmd);
                  unlink(tmp);
                  if (rc != 0) {
                      respond_json(fd, "{\"ok\":false,\"error\":\"wpa_passphrase failed\"}");
                      return;
                  } }
                respond_json(fd, "{\"ok\":true,\"saved\":true}");
                return;
            }
            if (!strcmp(action, "autojoin_on") || !strcmp(action, "autojoin_off")) {
                if (!strcmp(action, "autojoin_on")) {
                    FILE *f = fopen("/app/sd/polaris-wifi/autojoin", "w");
                    if (f) { fputs("1\n", f); fclose(f); }
                } else unlink("/app/sd/polaris-wifi/autojoin");
                respond_json(fd, "{\"ok\":true}");
                return;
            }
            if (!strcmp(action, "up") || !strcmp(action, "down")) {
                char cmd[256], res[2048], esc[4096];
                /* "up" runs the SAME script boot uses, so what you test from
                 * the page is exactly what happens at power-on -- no second
                 * code path to drift out of agreement. */
                if (!strcmp(action, "up"))
                    snprintf(cmd, sizeof cmd, "timeout -t 110 %s/polaris-autojoin.sh 2>&1 | tail -20", WD);
                else
                    snprintf(cmd, sizeof cmd, "timeout -t 75 %s/polaris-apsta.sh down 2>&1", WD);
                run_capture(cmd, res, sizeof res);
                json_escape(res, esc, sizeof esc);
                snprintf(out, sizeof out, "{\"ok\":true,\"action\":\"%s\",\"log\":\"%s\"}",
                         action, esc);
                respond_json(fd, out);
                return;
            }
            /* #273: a POST whose action we do not recognise used to fall through
             * into the status block below and answer {"ok":true,...} carrying the
             * current wifi state. The caller had asked for a change, received HTTP
             * 200 with ok:true, and concluded the change had taken effect. It had
             * not. That is exactly how the auto-join toggle came to look like it
             * worked: app.js posts "autojoin=1", which matches no action at all,
             * so every flip of that checkbox was a silent no-op reported as a
             * success. Reject instead -- a broken contract should fail loudly on
             * the first call rather than quietly forever. */
            respond_json(fd, "{\"ok\":false,\"error\":\"unknown or missing action "
                "(expected save, autojoin_on, autojoin_off, up or down)\"}");
            return;
        }

        /* status: SSID yes, key never */
        {
            char apip[64] = "", staip[64] = "", cssid[160] = "", res[256];
            int haskey = 0, autojoin = 0;
            if (run_capture("ifconfig wlan0 2>/dev/null | sed -n 's/.*inet addr:\\([0-9.]*\\).*/\\1/p'",
                            res, sizeof res) == 0) {
                snprintf(apip, sizeof apip, "%s", res);
                { char *e = apip; while (*e) { if (*e=='\n'||*e=='\r') { *e=0; break; } e++; } }
            }
            if (run_capture("ifconfig wlan1 2>/dev/null | sed -n 's/.*inet addr:\\([0-9.]*\\).*/\\1/p'",
                            res, sizeof res) == 0) {
                snprintf(staip, sizeof staip, "%s", res);
                { char *e = staip; while (*e) { if (*e=='\n'||*e=='\r') { *e=0; break; } e++; } }
            }
            if (run_capture("sed -n 's/^[[:space:]]*ssid=\"\\(.*\\)\"/\\1/p' "
                            "/var/lib/polaris/wpa.conf /app/sd/polaris-wifi/wpa.conf 2>/dev/null | head -1",
                            res, sizeof res) == 0) {
                snprintf(cssid, sizeof cssid, "%s", res);
                { char *e = cssid; while (*e) { if (*e=='\n'||*e=='\r') { *e=0; break; } e++; } }
            }
            { FILE *c = fopen(WPA_UBIFS, "r");
              if (!c) c = fopen(WPA_SD, "r");
              if (c) { haskey = 1; fclose(c); } }
            { FILE *aj = fopen("/app/sd/polaris-wifi/autojoin", "r");
              if (aj) { autojoin = 1; fclose(aj); } }
            snprintf(out, sizeof out,
                "{\"ok\":true,\"ap_ip\":\"%s\",\"sta_ip\":\"%s\","
                "\"ssid\":\"%s\",\"configured\":%s,\"autojoin\":%s}",
                apip, staip, cssid, haskey ? "true" : "false",
                autojoin ? "true" : "false");
            respond_json(fd, out);
        }
        return;
    }

    if (!strcmp(path, "/api/keepwifi")) {
        char out[320]; int on = 0, running = 0, forced = 0;
        if (!strcmp(method, "POST") || !strcmp(method, "PUT")) {
            char v[16] = "";
            if (!param(qs, "on", v, sizeof v) && body) param(body, "on", v, sizeof v);
            if (v[0] == '1' || !strcmp(v, "true") || !strcmp(v, "force")) {
                FILE *f = fopen(KEEPWIFI_FLAG, "w");
                if (f) { fputs("1\n", f); fclose(f); }
                /* "force" means connect without waiting for alignment. It is a
                 * deliberate choice with a real consequence -- registering while
                 * the mount is unaligned is what makes the Benro app ask for a
                 * compass calibration -- so it is a separate, explicit flag
                 * rather than a quietly relaxed default. */
                if (!strcmp(v, "force")) {
                    FILE *ff = fopen(KEEPWIFI_FORCE, "w");
                    if (ff) { fputs("1\n", ff); fclose(ff); }
                } else {
                    unlink(KEEPWIFI_FORCE);
                }
                /* Launch unconditionally; the script refuses to double-start
                 * using a pidfile. Do NOT guard with `ps | grep` here: the
                 * guard runs in a subshell whose own command line contains the
                 * pattern, so it matches itself and never starts anything. */
                { char cmd[320];
                  snprintf(cmd, sizeof cmd,
                     "setsid %s/wifi-keepalive.sh </dev/null >/dev/null 2>&1 &", g_astro);
                  if (system(cmd) == -1) { /* reported via `running` below */ } }
            } else {
                char pb[32]; long kp;
                unlink(KEEPWIFI_FLAG);
                unlink(KEEPWIFI_FORCE);
                read_file(KEEPWIFI_PID, pb, sizeof pb);
                kp = atol(pb);
                if (kp <= 0 || kill((pid_t)kp, 0) != 0) kp = (long)find_proc("wifi-keepalive.sh");
                if (kp > 0) {
                    int w;
                    /* it is a session leader, so signal the group -- killing
                     * only the script would leave the nc holding the socket,
                     * and the whole point is to release it */
                    kill((pid_t)-kp, SIGTERM);
                    kill((pid_t)kp, SIGTERM);
                    /* VERIFY, do not assume. Reporting "off" while the helper
                     * is still holding the connection is worse than useless --
                     * the wifi would stay awake and the page would say it is
                     * not. Escalate if TERM was not enough. */
                    for (w = 0; w < 20 && kill((pid_t)kp, 0) == 0; w++) usleep(100000);
                    if (kill((pid_t)kp, 0) == 0) {
                        kill((pid_t)-kp, SIGKILL);
                        kill((pid_t)kp, SIGKILL);
                        for (w = 0; w < 10 && kill((pid_t)kp, 0) == 0; w++) usleep(100000);
                    }
                    /* duplicates can exist -- earlier races left two running */
                    { pid_t o; int guard = 0;
                      while ((o = find_proc("wifi-keepalive.sh")) > 0 && guard++ < 8) {
                          kill(-o, SIGTERM); kill(o, SIGTERM);
                          usleep(300000);
                          if (kill(o, 0) == 0) { kill(-o, SIGKILL); kill(o, SIGKILL); usleep(200000); }
                      } }
                }
                unlink(KEEPWIFI_PID);
            }
        }
        { FILE *f = fopen(KEEPWIFI_FLAG, "r"); if (f) { on = 1; fclose(f); } }
        running = (find_proc("wifi-keepalive.sh") > 0);
        { FILE *ff = fopen(KEEPWIFI_FORCE, "r"); if (ff) { forced = 1; fclose(ff); } }
        snprintf(out, sizeof out,
                 "{\"ok\":true,\"enabled\":%s,\"running\":%s,\"aligned\":%s,\"forced\":%s}",
                 on ? "true" : "false", running ? "true" : "false",
                 may_read_mount() ? "true" : "false", forced ? "true" : "false");
        respond_json(fd, out);
        return;
    }

    /* Guiding: status, drift history, and start/stop.
     *
     * The drift history is parsed out of the guider's own log rather than kept
     * in a second place that could disagree with it. Lines look like
     *     14:02:11 drift 61.2" (dx=1.2 dy=3.4 px) exceeds 60"
     *     14:02:41 drift 12.3" (dx=0.2 dy=0.7 px) -- within tolerance
     * and a correction is logged separately as "correcting: goto-radec ...".
     */
    if (!strcmp(path, "/api/guide")) {
        char out[16384], pts[12288], tail[3072], tailesc[6144];
        int running = 0, npt = 0;
        double last = -1;
        pts[0] = 0;

        if (!strcmp(method, "POST") || !strcmp(method, "PUT")) {
            char v[16] = "";
            if (!param(qs, "on", v, sizeof v) && body) param(body, "on", v, sizeof v);
            if (v[0] == '1' || !strcmp(v, "true")) {
                /* Guiding needs something to guide ON. Without a solved
                 * position there is no anchor, so refuse rather than start a
                 * process that will immediately give up. */
                double ra, dec;
                if (!last_solution(&ra, &dec)) {
                    respond_json(fd, "{\"ok\":false,\"error\":"
                        "\"nothing solved yet -- solve a frame first so there is a target to guide on\"}");
                    return;
                }
                if (!may_read_mount()) {
                    respond_json(fd, "{\"ok\":false,\"error\":"
                        "\"mount is not aligned -- guiding would move it against an unknown pointing\"}");
                    return;
                }
                { char cmd[640];
                  snprintf(cmd, sizeof cmd,
                     "LAT=%.6f LON=%.6f FOCAL_MM=%.0f DRY_RUN=%s INTERVAL=%s THRESH_ARCSEC=%s "
                     "setsid sh %s/polaris-guide.sh --ra %.6f --dec %.6f "
                     "</dev/null >/tmp/guide.out 2>&1 &",
                     g_lat, g_lon, g_focal,
                     getenv("GUIDE_DRY_RUN") ? getenv("GUIDE_DRY_RUN") : "0",
                     getenv("GUIDE_INTERVAL") ? getenv("GUIDE_INTERVAL") : "30",
                     getenv("GUIDE_THRESH") ? getenv("GUIDE_THRESH") : "60",
                     g_astro, ra, dec);
                  if (system(cmd) == -1) {} }
            } else {
                pid_t g; int guard = 0;
                while ((g = find_proc("polaris-guide.sh")) > 0 && guard++ < 8) {
                    kill(-g, SIGTERM); kill(g, SIGTERM);
                    usleep(300000);
                    if (kill(g, 0) == 0) { kill(-g, SIGKILL); kill(g, SIGKILL); usleep(200000); }
                }
            }
        }

        running = (find_proc("polaris-guide.sh") > 0);

        /* drift points, oldest first, from the guider's log */
        {
            FILE *f = fopen("/app/sd/polaris-guide.log", "r");
            if (f) {
                char line[512];
                char stack[64][64];
                int nst = 0;
                while (fgets(line, sizeof line, f)) {
                    const char *d = strstr(line, "drift ");
                    if (!d) continue;
                    { double val = atof(d + 6);
                      int corrected = (strstr(line, "exceeds") != NULL);
                      char hhmm[16] = "";
                      /* leading "HH:MM:SS " timestamp written by log() */
                      if (strlen(line) > 8 && line[2] == ':' && line[5] == ':') {
                          memcpy(hhmm, line, 8); hhmm[8] = 0;
                      }
                      snprintf(stack[nst % 64], 64, "{\"t\":\"%s\",\"d\":%.2f,\"c\":%s}",
                               hhmm, val, corrected ? "true" : "false");
                      nst++;
                      last = val; }
                }
                fclose(f);
                { int start = nst > 64 ? nst - 64 : 0, i;
                  for (i = start; i < nst; i++) {
                      size_t used = strlen(pts);
                      const char *one = stack[i % 64];
                      if (used + strlen(one) + 2 >= sizeof pts) break;
                      if (npt) strcat(pts, ",");
                      strcat(pts, one);
                      npt++;
                  } }
            }
        }
        read_tail("/app/sd/polaris-guide.log", tail, sizeof tail);
        json_escape(tail, tailesc, sizeof tailesc);
        snprintf(out, sizeof out,
            "{\"ok\":true,\"running\":%s,\"threshold\":%s,\"interval\":%s,"
            "\"last_drift\":%.2f,\"points\":[%s],\"log\":\"%s\"}",
            running ? "true" : "false",
            getenv("GUIDE_THRESH") ? getenv("GUIDE_THRESH") : "60",
            getenv("GUIDE_INTERVAL") ? getenv("GUIDE_INTERVAL") : "30",
            last, pts, tailesc);
        respond_json(fd, out);
        return;
    }

    if (!strcmp(path, "/api/focal")) {
        char ovr[64] = "", cache[64] = "", out[512];
        if (!strcmp(method, "POST") || !strcmp(method, "PUT")) {
            char v[64] = "";
            /* accept ?focal=... or a form body */
            if (!param(qs, "focal", v, sizeof v) && body)
                param(body, "focal", v, sizeof v);
            if (!v[0] || !strcmp(v, "auto") || !strcmp(v, "0")) {
                unlink(FOCAL_OVERRIDE_FILE);
            } else {
                double d = atof(v);
                /* Reject nonsense rather than storing it: a bad focal does not
                 * make solving slow, it makes it IMPOSSIBLE, and a silently
                 * accepted "0" or "abc" would look like the feature is on
                 * while every solve fails. */
                if (d < 1.0 || d > 100000.0) {
                    respond_json(fd, "{\"ok\":false,\"error\":\"focal must be 1-100000 mm, or auto\"}");
                    return;
                }
                { FILE *f = fopen(FOCAL_OVERRIDE_FILE, "w");
                  if (!f) { respond_json(fd, "{\"ok\":false,\"error\":\"cannot write override file\"}"); return; }
                  fprintf(f, "%.4f\n", d); fclose(f); }
            }
        }
        read_file(FOCAL_OVERRIDE_FILE, ovr, sizeof ovr);
        read_file("/app/sd/polaris-astro/last-focal", cache, sizeof cache);
        { char *e; for (e = ovr;   *e; e++) if (*e=='\n'||*e=='\r') { *e = 0; break; }
                   for (e = cache; *e; e++) if (*e=='\n'||*e=='\r') { *e = 0; break; } }
        snprintf(out, sizeof out,
                 "{\"ok\":true,\"override\":%s%s%s,\"exif_cache\":%s%s%s,\"config\":%.1f}",
                 ovr[0]?"\"":"",   ovr[0]?ovr:"null",     ovr[0]?"\"":"",
                 cache[0]?"\"":"", cache[0]?cache:"null", cache[0]?"\"":"",
                 g_focal);
        respond_json(fd, out);
        return;
    }

    /* Apply the LAST solution, without re-solving.
     *
     * Solving and applying were welded together, so a solve you liked could
     * only be used by solving again -- and the second solve might fail or land
     * differently. The result is already on disk; this pushes it.
     *
     * It applies at the FRAME'S time, not now: RA/Dec is fixed in the sky
     * frame, and the sky turns 15.041"/s. It also refuses a stale solution --
     * if the frame is minutes old the mount has probably moved and the
     * solution no longer describes where it points. */
    if (!strcmp(path, "/api/apply")) {
        double ra, dec;
        char eb[32], out[512];
        long fep = 0, age = 0, maxage = 600;
        if (!last_solution(&ra, &dec)) {
            respond_json(fd, "{\"ok\":false,\"error\":\"no solution to apply\"}");
            return;
        }
        read_file("/tmp/polaris-job.frame-epoch", eb, sizeof eb);
        fep = atol(eb);
        if (fep > 0) age = (long)time(NULL) - fep;
        { char f[8]; if (param(qs, "force", f, sizeof f) && f[0] == '1') maxage = 86400; }
        /* FAIL CLOSED ON UNKNOWN AGE. If we do not know when the frame was
         * taken we cannot know whether the mount has moved since, and applying
         * a solution that no longer describes where it points is exactly the
         * failure this guard exists to prevent. The first version skipped the
         * check when the timestamp was missing -- i.e. it was most permissive
         * precisely when it knew least. */
        if (fep <= 0 && maxage != 86400) {
            respond_json(fd, "{\"ok\":false,\"error\":\"this solution has no recorded frame time, "
                "so its age cannot be checked -- solve a fresh frame, or pass force=1 if you are "
                "certain the mount has not moved\"}");
            return;
        }
        if (fep > 0 && age > maxage) {
            snprintf(out, sizeof out,
                "{\"ok\":false,\"error\":\"that solution is %ld s old -- the mount has "
                "probably moved since, so it no longer describes where it points. "
                "Solve a fresh frame.\",\"age_sec\":%ld}", age, age);
            respond_json(fd, out);
            return;
        }
        if (!may_read_mount()) {
            respond_json(fd, "{\"ok\":false,\"error\":\"mount is not aligned\"}");
            return;
        }
        {
            char cmd[640], res[1024], ub[64] = "";
            if (fep > 0) {
                time_t t = (time_t)(fep + tz_offset_sec());
                struct tm *g = gmtime(&t);
                if (g) { char ts[32]; strftime(ts, sizeof ts, "%Y-%m-%dT%H:%M:%S", g);
                         snprintf(ub, sizeof ub, "--utc %s", ts); }
            }
            /* bounded: an unaligned mount never answers 518/530, and
             * polaris-mount then sits out its own timeout while this request
             * hangs. Observed hanging a smoke test for the full client timeout. */
            snprintf(cmd, sizeof cmd,
                "timeout -t 25 %s/polaris-mount --lat %.6f --lon %.6f %s align "
                "--solved-ra %.6f --solved-dec %.6f 2>&1",
                g_astro, g_lat, g_lon, ub, ra, dec);
            if (run_capture(cmd, res, sizeof res) == 0) {
                char esc[2048];
                json_escape(res, esc, sizeof esc);
                snprintf(out, sizeof out,
                    "{\"ok\":true,\"age_sec\":%ld,\"result\":\"%s\"}", age, esc);
            } else {
                snprintf(out, sizeof out,
                    "{\"ok\":false,\"error\":\"align failed\",\"age_sec\":%ld}", age);
            }
            respond_json(fd, out);
        }
        return;
    }

    if (!strcmp(path, "/api/solve")) {
        char a[16], m[16];
        int apply = (param(qs, "apply", a, sizeof a) || param(body, "apply", a, sizeof a))
                    && !strcmp(a, "1");
        int mode = 0;
        if (param(qs, "mode", m, sizeof m) || param(body, "mode", m, sizeof m)) {
            if (!strcmp(m, "latest")) mode = 1;
            else if (!strcmp(m, "wait")) mode = 2;
            else if (!strcmp(m, "capture")) mode = 3;   /* fire the shutter ourselves */
            else { respond_400(fd, "invalid solve mode"); return; }
        }
        struct solve_options opt;
        if (!solve_options_read(qs, body, &opt)) { respond_400(fd, "invalid solver options"); return; }
        if (opt.native && apply) { respond_400(fd, "experimental solver is solve-only"); return; }
        int started = start_solve(apply, mode, &opt);
        if (started < 0) { respond_json(fd, "{\"started\":false,\"reason\":\"could not launch solver\"}"); return; }
        if (started == 0) {
            /* Do not lie by omission. This used to answer started:true whether
             * or not anything started, so a solve requested while a long one
             * was still running looked like a solve that failed. A range
             * search takes ~148 s, so that window is minutes wide. */
            char busy[192], sb[32]; long st0 = 0, el = 0;
            read_file(JOB_START, sb, sizeof sb);
            st0 = atol(sb);
            if (st0 > 0) el = (long)time(NULL) - st0;
            snprintf(busy, sizeof busy,
                     "{\"started\":false,\"reason\":\"a solve is already running\","
                     "\"elapsed_sec\":%ld}", el);
            respond_json(fd, busy);
            return;
        }
        char reply[128];
        snprintf(reply, sizeof reply, "{\"started\":true,\"job\":%lu}", solve_sequence);
        respond_json(fd, reply);
        return;
    }

    if (handle_alpaca(fd, method, path, qs, body)) return;

    respond(fd, 404, "text/plain", "not found\n", 10);
}

/* ALPACA DISCOVERY (UDP 32227).
 *
 * Clients broadcast the ASCII string "alpacadiscovery1" and expect
 * {"AlpacaPort":<n>} back. Without it every client has to be told our address
 * by hand, which is most of the friction in setting one up. */
#define ALPACA_DISCOVERY_PORT 32227

static int make_discovery_socket(void) {
    int fd, one = 1;
    struct sockaddr_in a;
    fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) return -1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    fcntl(fd, F_SETFD, FD_CLOEXEC);      /* children must not hold the listener */
    setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &one, sizeof one);
    memset(&a, 0, sizeof a);
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_ANY);
    a.sin_port = htons(ALPACA_DISCOVERY_PORT);
    if (bind(fd, (struct sockaddr *)&a, sizeof a) < 0) { close(fd); return -1; }
    return fd;
}

static void handle_discovery(int fd, int http_port) {
    char buf[256], reply[64];
    struct sockaddr_in from;
    socklen_t fl = sizeof from;
    ssize_t n = recvfrom(fd, buf, sizeof buf - 1, 0, (struct sockaddr *)&from, &fl);
    if (n <= 0) return;
    buf[n] = 0;
    if (!strstr(buf, "alpacadiscovery")) return;
    n = snprintf(reply, sizeof reply, "{\"AlpacaPort\":%d}", http_port);
    sendto(fd, reply, (size_t)n, 0, (struct sockaddr *)&from, fl);
}

static int make_listener(int port) {
    int fd, one = 1;
    struct sockaddr_in a;
    fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    fcntl(fd, F_SETFD, FD_CLOEXEC);      /* children must not hold the listener */
    memset(&a, 0, sizeof a);
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_ANY);
    a.sin_port = htons((unsigned short)port);
    if (bind(fd, (struct sockaddr *)&a, sizeof a) < 0) { close(fd); return -1; }
    if (listen(fd, 8) < 0) { close(fd); return -1; }
    return fd;
}

int main(int argc, char **argv) {
    int port = PORT_DEFAULT, sfd, i;
    int lx_port = 10001, lxfd = -1, dfd = -1, discovery = 1;
    int indi_port = 7624, indifd = -1;
    struct sockaddr_in a;

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--port") && i+1 < argc) port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--lat") && i+1 < argc) { g_lat = atof(argv[++i]); g_have_pos = 1; }
        else if (!strcmp(argv[i], "--lon") && i+1 < argc) { g_lon = atof(argv[++i]); g_have_pos = 1; }
        else if (!strcmp(argv[i], "--focal") && i+1 < argc) g_focal = atof(argv[++i]);
        else if (!strcmp(argv[i], "--astro") && i+1 < argc) g_astro = argv[++i];
        else if (!strcmp(argv[i], "--fwver-file") && i+1 < argc) g_fwver_file = argv[++i];
        else if (!strcmp(argv[i], "--exposure-cache-file") && i+1 < argc) g_exposure_cache_file = argv[++i];
        else if (!strcmp(argv[i], "--lx200-port") && i+1 < argc) lx_port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--indi-port") && i+1 < argc) indi_port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--no-discovery")) discovery = 0;
        else if (!strcmp(argv[i], "--media-root") && i+1 < argc) g_media_root = argv[++i];
        else if (!strcmp(argv[i], "--site-conf") && i+1 < argc) g_site_conf = argv[++i];
        else if (!strcmp(argv[i], "--mount-host") && i+1 < argc) g_mount_host = argv[++i];
        else if (!strcmp(argv[i], "--mount-port") && i+1 < argc) g_mount_port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--snap-jpg") && i+1 < argc) g_snap_jpg = argv[++i];
        /* pgphoto's MJPEG stream. Default 8080, which is what the head runs it on and
         * what the WebUI's streamURL() points a browser at; the option exists so the
         * grab path can be exercised against a controlled source in tests without
         * taking that port over on a developer machine. */
        else if (!strcmp(argv[i], "--mjpeg-port") && i+1 < argc) {
            int v = atoi(argv[++i]);
            if (v > 0 && v < 65536) g_mjpeg_port = v;
        }
        else {
            fprintf(stderr,
                "usage: %s [--port N] --lat DEG --lon DEG [--focal MM] [--astro DIR]\n", argv[0]);
            return 2;
        }
    }
    /* The observing position is NO LONGER required to start. Without it the
     * server still comes up so the web app can be reached and the location set
     * there (Settings > Observing site, via the browser's GPS or by hand) and
     * persisted -- no site.conf editing, no SSH. The features that genuinely
     * need a position (plate-solve alignment, go-to) gate on g_have_pos and say
     * so; framing, focus, the gallery and the programmes work without it. */
    if (!g_have_pos)
        fprintf(stderr, "no --lat/--lon yet -- starting without a position; set it in the "
                        "web app (Settings > Observing site). Alignment and go-to need it.\n");
    g_http_port = port;   /* the autofocus job calls back in on this port */

    signal(SIGPIPE, SIG_IGN);
    /* NOTE: do NOT set SIGCHLD to SIG_IGN -- it makes popen()/pclose() and
     * system() unable to reap their own children, so every command we run
     * would look like it failed. start_solve() double-forks instead, which
     * orphans the job to init and leaves no zombie to reap. */

    (void)a;
    sfd = make_listener(port);
    if (sfd < 0) { perror("bind http"); return 1; }
    if (lx_port > 0) {
        lxfd = make_listener(lx_port);
        if (lxfd < 0) fprintf(stderr, "could not bind LX200 port %d (continuing)\n", lx_port);
    }
    if (indi_port > 0) {
        indifd = make_listener(indi_port);
        if (indifd < 0) fprintf(stderr, "could not bind INDI port %d (continuing)\n", indi_port);
    }
    if (discovery) {
        dfd = make_discovery_socket();
        if (dfd < 0) fprintf(stderr, "could not bind Alpaca discovery :%d (continuing)\n",
                             ALPACA_DISCOVERY_PORT);
    }

    if (access(JOB_STATUS, F_OK) != 0) set_status("idle");
    load_track();
    fprintf(stderr, "polaris-httpd on :%d  (lat %.5f lon %.5f focal %.0fmm, mount %s:%d)\n",
            port, g_lat, g_lon, g_focal, g_mount_host, g_mount_port);
    if (lxfd >= 0) fprintf(stderr, "LX200 on :%d\n", lx_port);
    if (indifd >= 0) fprintf(stderr, "INDI on :%d\n", indi_port);
    if (dfd  >= 0) fprintf(stderr, "Alpaca discovery on udp:%d\n", ALPACA_DISCOVERY_PORT);

    for (;;) {
        fd_set rf;
        int mx = sfd, lfd;
        struct timeval tv;
        FD_ZERO(&rf);
        FD_SET(sfd, &rf);
        if (lxfd >= 0) { FD_SET(lxfd, &rf); if (lxfd > mx) mx = lxfd; }
        if (indifd >= 0) { FD_SET(indifd, &rf); if (indifd > mx) mx = indifd; }
        if (dfd  >= 0) { FD_SET(dfd,  &rf); if (dfd  > mx) mx = dfd;  }
        /* Add all pending connections to the read set so select() wakes when any
         * of them has data. This is what makes deferred accept work: a silent
         * socket stays parked here costing nothing, while a real request wakes the
         * loop immediately. */
        for (int i = 0; i < pending_count; i++) {
            FD_SET(pending[i], &rf);
            if (pending[i] > mx) mx = pending[i];
        }
        /* The control link rides the same loop: its socket joins the read set
         * so pushed telemetry is absorbed the moment it lands, and the timeout
         * below means the reconnect backoff and re-registration still run when
         * nothing at all is happening. Without the timeout a link that dropped
         * while the UI was closed would never come back -- select() would sit
         * forever waiting on an fd that no longer exists. */
        lfd = plink_fd();
        if (lfd >= 0) { FD_SET(lfd, &rf); if (lfd > mx) mx = lfd; }
        /* Sleep until the next thing that needs doing. While an axis is
         * moving that is the 50 ms fast-jog repeat (or, sooner, the moment a
         * lease expires and the axis must be STOPPED -- being late with a stop
         * is the one deadline here with a physical consequence). Otherwise
         * 250 ms is plenty and keeps an idle server idle. */
        {
            double due = jog_next_deadline_ms();
            double pdue = prog_next_deadline_ms();
            double adue = astro_next_deadline_ms();
            if (pdue >= 0 && (due < 0 || pdue < due)) due = pdue;
            if (adue >= 0 && (due < 0 || adue < due)) due = adue;
            double ms = (due >= 0 && due < 250.0) ? due : 250.0;
            if (ms < 1.0) ms = 1.0;
            tv.tv_sec = 0;
            tv.tv_usec = (long)(ms * 1000.0);
        }
        if (select(mx + 1, &rf, NULL, NULL, &tv) < 0) {
            if (errno == EINTR) continue;
            break;
        }
        link_reconcile();
        plink_pump();
        telemetry_poll();
        jog_tick();
        prog_tick();
        astro_tick();
        snap_reap();
        snap_stream_reap();
        snap_stream_supervise();
        if (FD_ISSET(sfd, &rf)) {
            int c = accept(sfd, NULL, NULL);
            /* CLOSE-ON-EXEC. Anything we launch with system() forks a shell
             * that would otherwise inherit this socket, and a LONG-LIVED child
             * (the wifi keepalive runs forever) then holds the client
             * connection open so the HTTP response never completes and the
             * browser hangs on a request that was already answered. */
            if (c >= 0) fcntl(c, F_SETFD, FD_CLOEXEC);
            /* DEFERRED ACCEPT: push onto the pending queue instead of calling
             * handle() inline. The loop will process it when select() reports it
             * readable, so a silent preconnect socket costs nothing. */
            if (c >= 0) {
                if (pending_count < MAX_PENDING) {
                    pending[pending_count++] = c;
                } else {
                    /* Queue full: drop the oldest. Better than unbounded growth,
                     * and 64 is far more than a browser will ever open at once. */
                    close(pending[0]);
                    memmove(pending, pending + 1, (MAX_PENDING - 1) * sizeof(int));
                    pending[MAX_PENDING - 1] = c;
                }
            }
        }
        /* Process pending connections that have data. One per loop iteration keeps
         * the main loop responsive: even if one client stalls for 3 s, the next
         * iteration still checks lfd and other fds, so new connections are accepted
         * and the mount link keeps ticking. */
        for (int i = 0; i < pending_count; ) {
            if (FD_ISSET(pending[i], &rf)) {
                handle(pending[i]);
                close(pending[i]);
                /* Remove from queue by shifting everything after it left. */
                memmove(pending + i, pending + i + 1, (--pending_count - i) * sizeof(int));
            } else {
                i++;
            }
        }
        if (lxfd >= 0 && FD_ISSET(lxfd, &rf)) {
            int c = accept(lxfd, NULL, NULL);
            if (c >= 0) fcntl(c, F_SETFD, FD_CLOEXEC);
            if (c >= 0) {
                /* LX200 clients hold the socket open and poll once a second, so
                 * the session runs in a child; handling it inline would block
                 * the HTTP server for as long as the planetarium app is open. */
                pid_t pid = fork();
                if (pid == 0) {
                    close(sfd);
                    lx200_session(c);
                    close(c);
                    _exit(0);
                }
                close(c);
                if (pid > 0) { int st; waitpid(pid, &st, WNOHANG); }
            }
        }
        if (indifd >= 0 && FD_ISSET(indifd, &rf)) {
            int c = accept(indifd, NULL, NULL);
            if (c >= 0) fcntl(c, F_SETFD, FD_CLOEXEC);
            if (c >= 0) {
                /* INDI, like LX200, is a persistent socket the client polls; run
                 * each in its own child so a long Ekos session never blocks the
                 * HTTP server. */
                pid_t pid = fork();
                if (pid == 0) { close(sfd); indi_session(c); close(c); _exit(0); }
                close(c);
                if (pid > 0) { int st; waitpid(pid, &st, WNOHANG); }
            }
        }
        if (dfd >= 0 && FD_ISSET(dfd, &rf)) handle_discovery(dfd, port);
        {   /* Reap finished LX200 sessions -- but NOT the slew child, whose
             * liveness IS the Slewing property. Reaping it with waitpid(-1)
             * made every async slew report Slewing=false immediately. */
            int st; pid_t r;
            while ((r = waitpid(-1, &st, WNOHANG)) > 0) {
                if (r == g_slew_pid) g_slew_pid = -1;
                /* Same trap for the snapshot grab: this loop can collect it before
                 * snap_reap() runs, and its exit status is what enforces the retry
                 * interval. Dropped silently, a head with no camera forks per poll. */
                if (r == g_snap_bg_pid) snap_note_exit(st);
                /* And the same for the persistent reader: its status decides whether
                 * the next poll reconnects immediately or backs off. */
                if (r == g_snap_stream_pid) snap_stream_note_exit(st);
            }
        }
    }
    return 0;
}
