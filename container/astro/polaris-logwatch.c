/* ===========================================================================
 * polaris-logwatch -- reliably follow /app/Mlog.txt.
 *
 * WHY THIS EXISTS. The app truncates Mlog.txt every few seconds (observed
 * 13439 -> 979 bytes in 20 s). Two naive approaches both lose data:
 *   - `tail -f`  follows by DESCRIPTOR, so after the first truncation it is
 *     reading a file nobody writes to any more and goes silent forever.
 *   - a 1-second shell poll loses anything written AND truncated inside one
 *     tick, which is exactly what happened to the 530 step:2 confirm message.
 *
 * This polls at 20 ms, follows by SIZE, and resets on shrink. That matters
 * beyond debugging: the auto-align daemon detects the alignment-arm message
 * (530 step:1) from this log, and a missed trigger means no auto-solve.
 *
 *   polaris-logwatch [--file F] [--match RE] [--out F [--keep-lines N]] [--exec CMD] [--once]
 *
 * --match is a plain substring (several allowed, OR'd). --exec runs CMD with
 * the matching line in $POLARIS_LINE; with --once it exits after the first.
 *
 * MIT.
 * =========================================================================== */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <time.h>
#include <sys/stat.h>
#include <sys/file.h>

#define MAXMATCH 16
#define CHUNK    65536

static const char *g_match[MAXMATCH];
static int         g_nmatch = 0;

/* strip ANSI colour so downstream greps and JSON stay clean */
static void strip_ansi(char *s) {
    char *r = s, *w = s;
    while (*r) {
        if (*r == 0x1b && r[1] == '[') {
            r += 2;
            while (*r && *r != 'm') r++;
            if (*r) r++;
        } else *w++ = *r++;
    }
    *w = 0;
}

static int matches(const char *line) {
    int i;
    if (!g_nmatch) return 1;
    for (i = 0; i < g_nmatch; i++)
        if (strstr(line, g_match[i])) return 1;
    return 0;
}

/* Only the optional flight recorder owns rotation. Keep the last N lines
 * after 2N, with no polling of an open file by the shell. */
static volatile sig_atomic_t stopping;
static void stop_recording(int sig) { (void)sig; stopping = 1; }

static FILE *open_roll(const char *path, size_t *lines) {
    FILE *f = fopen(path, "a+");
    if (!f) return NULL;
    if (flock(fileno(f), LOCK_EX | LOCK_NB) || fseek(f, 0, SEEK_SET)) goto fail;
    int c;
    *lines = 0;
    while ((c = getc(f)) != EOF) *lines += (c == '\n');
    if (ferror(f) || fseek(f, 0, SEEK_END)) goto fail;
    return f;
fail:
    fclose(f);
    return NULL;
}

static int compact(FILE **out, const char *path, size_t *lines, size_t keep) {
    FILE *old = *out;
    char *tmp = NULL;
    FILE *next = NULL;
    if (asprintf(&tmp, "%s.XXXXXX", path) < 0) return -1;
    int fd = mkstemp(tmp);
    if (fd < 0) { free(tmp); return -1; }
    next = fdopen(fd, "w+");
    if (!next) { close(fd); goto done; }
    if (flock(fd, LOCK_EX | LOCK_NB) || fflush(old) || fseek(old, 0, SEEK_SET))
        goto done;
    size_t skip = *lines - keep;
    int c;
    while ((c = getc(old)) != EOF) {
        if (skip) { if (c == '\n') --skip; }
        else if (putc(c, next) == EOF) goto done;
    }
    if (skip || ferror(old) || fflush(next) || fsync(fd)) goto done;
    /* Hold locks on both generations across replacement. Never write
     * through the unlinked descriptor after rename. */
    if (rename(tmp, path)) goto done;
    *out = next;
    *lines = keep;
    free(tmp);
    return fclose(old);
done:
    if (next) fclose(next);
    unlink(tmp);
    free(tmp);
    return -1;
}

int main(int argc, char **argv) {
    const char *file = "/app/Mlog.txt", *outp = NULL, *cmd = NULL;
    int once = 0, i;
    size_t keep = 0, lines = 0;
    long long last = -1;                 /* -1 = start at current EOF */
    FILE *out = NULL;
    char *buf = malloc(CHUNK + 1);
    char carry[8192]; size_t carrylen = 0;

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--file")  && i+1 < argc) file = argv[++i];
        else if (!strcmp(argv[i], "--out")   && i+1 < argc) outp = argv[++i];
        else if (!strcmp(argv[i], "--keep-lines") && i+1 < argc) {
            char *end;
            long n = strtol(argv[++i], &end, 10);
            if (*end || n < 1 || n > 100000) return 2;
            keep = (size_t)n;
        }
        else if (!strcmp(argv[i], "--exec")  && i+1 < argc) cmd  = argv[++i];
        else if (!strcmp(argv[i], "--once")) once = 1;
        else if (!strcmp(argv[i], "--from-start")) last = 0;
        else if (!strcmp(argv[i], "--match") && i+1 < argc) {
            if (g_nmatch < MAXMATCH) g_match[g_nmatch++] = argv[++i];
        } else {
            fprintf(stderr,
              "usage: %s [--file F] [--match SUBSTR]... [--out F [--keep-lines N]] [--exec CMD] [--once] [--from-start]\n",
              argv[0]);
            return 2;
        }
    }
    if (!buf) return 1;
    signal(SIGPIPE, SIG_IGN);

    if (keep && (!outp || cmd)) return 2;
    if (outp) {
        out = keep ? open_roll(outp, &lines) : fopen(outp, "a");
        if (!out) { perror("open --out"); return 1; }
        if (!cmd) {
            signal(SIGTERM, stop_recording);
            signal(SIGINT, stop_recording);
        }
        if (!keep) setvbuf(out, NULL, _IOLBF, 0);
        else if (lines > 2 * keep && compact(&out, outp, &lines, keep)) goto failed;
    }
    carry[0] = 0;

    while (!stopping) {
        struct stat st;
        int fd;
        if (stat(file, &st) != 0) { usleep(200000); continue; }

        if (last < 0) last = st.st_size;                 /* first sight: tail */
        if (st.st_size < last) { last = 0; carry[0] = 0; carrylen = 0; }                 /* truncated: rewind */

        if (st.st_size > last) {
            fd = open(file, O_RDONLY);
            if (fd < 0) { usleep(20000); continue; }
            if (lseek(fd, (off_t)last, SEEK_SET) == (off_t)-1) { close(fd); last = 0; continue; }
            for (;;) {
                ssize_t n = read(fd, buf, CHUNK);
                char *p, *nl;
                if (n <= 0) break;
                buf[n] = 0;
                last += n;
                p = buf;
                while ((nl = strchr(p, '\n')) != NULL) {
                    char line[8192];
                    size_t len;
                    *nl = 0;
                    len = carrylen + strlen(p);
                    if (len < sizeof line) {
                        snprintf(line, sizeof line, "%s%s", carry, p);
                        carry[0] = 0; carrylen = 0;
                        strip_ansi(line);
                        if (line[0] && matches(line)) {
                            if (out) {
                                if (fprintf(out, "%s\n", line) < 0 || ferror(out)) goto failed;
                                if (keep && ++lines > 2 * keep &&
                                    compact(&out, outp, &lines, keep)) goto failed;
                            }
                            else     { printf("%s\n", line); fflush(stdout); }
                            if (cmd) {
                                setenv("POLARIS_LINE", line, 1);
                                if (system(cmd) == -1)
                                    fprintf(stderr, "exec failed: %s\n", strerror(errno));
                            }
                            if (once) { close(fd); goto finished; }
                        }
                    } else { carry[0] = 0; carrylen = 0; }
                    p = nl + 1;
                }
                /* keep the partial tail for the next read */
                carrylen = strlen(p);
                if (carrylen >= sizeof carry) carrylen = 0, carry[0] = 0;
                else memcpy(carry, p, carrylen + 1);
            }
            close(fd);
            if (keep && fflush(out)) goto failed;
        }
        usleep(20000);                                    /* 20 ms */
    }
finished:
    if (keep && (fflush(out) || fsync(fileno(out)))) goto failed;
    if (out && fclose(out)) { perror("close --out"); return 1; }
    return 0;
failed:
    perror("record --out");
    if (out) fclose(out);
    return 1;
}
