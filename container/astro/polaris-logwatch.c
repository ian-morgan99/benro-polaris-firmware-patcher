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

/* Flush the directory that holds `path`.
 *
 * WHY THIS EXISTS (#418, #419). /app/sd is vfat mounted errors=continue on a
 * kernel whose writeback can report success while leaving an existing FAT
 * directory entry stale. rename() only updates the cached entry; if that
 * update is lost while the close() that releases the replaced file's clusters
 * does become durable, the surviving entry points at a chain the FAT has
 * already marked free -- which is exactly the fault observed as
 * "fat_get_cluster: invalid cluster chain" with CAMERA~1LOG still listing a
 * freed cluster. The directory must be durable before the old generation is
 * released. Returns 0 on success. */
static int sync_parent(const char *path) {
    char *copy = strdup(path);
    if (!copy) return -1;
    char *slash = strrchr(copy, '/');
    if (!slash)            memmove(copy, ".", 2);
    else if (slash == copy) copy[1] = '\0';
    else                    *slash = '\0';
    int fd = open(copy, O_RDONLY | O_DIRECTORY);
    free(copy);
    if (fd < 0) return -1;
    int rc = fsync(fd);
    if (close(fd) != 0 && rc == 0) rc = -1;
    return rc;
}

static FILE *open_roll(const char *path, size_t *lines) {
    FILE *f = fopen(path, "a+");
    if (!f) return NULL;
    /* A newly created log is only visible after the directory is durable. A
     * lost create entry costs one generation of history rather than
     * corrupting the volume, so this is reported and not fatal. */
    if (sync_parent(path))
        fprintf(stderr, "polaris-logwatch: warning: cannot sync directory of %s\n", path);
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

    /* #418/#419: never rename ONTO a live FAT entry on this kernel.
     * fat_write_inode() inspects the two halves of the existing entry's
     * cluster and, if either is non-zero, skips the update and returns
     * success (0xc02a7edc-0xc02a7ef0 -> 0xc02a7fb0). A rename over an
     * attached target therefore leaves the surviving directory entry naming
     * the OLD cluster while close() of the detached generation frees it --
     * the exact "fat_get_cluster: invalid cluster chain" fault observed with
     * CAMERA~1LOG naming a free cluster. The disassembly shows a previously
     * EMPTY slot is populated normally, so unlink first, make that durable,
     * then create the entry. Losing the file for one window is recoverable;
     * an entry pointing at freed clusters is not. */
    if (unlink(path) && errno != ENOENT) goto done;
    int dir_ok = sync_parent(path) == 0;
    if (!dir_ok) {
        /* The slot is still occupied on disk. Renaming now would take the
         * skip path, so abandon this rotation and keep appending to `old`. */
        fprintf(stderr, "polaris-logwatch: error: cannot make removal of %s durable\n", path);
        goto done;
    }
    int renamed = 0;
    for (int attempt = 0; attempt < 3 && !renamed; attempt++) {
        renamed = rename(tmp, path) == 0;
        if (!renamed) usleep(50000);
    }
    if (!renamed) {
        /* The slot is empty and nothing is attached at the name. Report it
         * rather than leave a dangling temp the next run must guess about. */
        fprintf(stderr, "polaris-logwatch: error: rename to %s failed (%s)\n", path, strerror(errno));
        goto done;
    }
    /* The replacement entry must be durable BEFORE close() frees the replaced
     * generation's clusters, otherwise a lost create update plus a durable
     * free reproduces the same fault from the other direction. */
    for (int attempt = 0; attempt < 3 && !dir_ok; attempt++) {
        dir_ok = sync_parent(path) == 0;
        if (!dir_ok) usleep(50000);
    }
    /* Adopt the new generation first either way: after a successful rename the
     * old descriptor is unlinked and must never be written through again. */
    *out = next;
    *lines = keep;
    free(tmp);
    int rc = fclose(old);
    if (!dir_ok) {
        fprintf(stderr, "polaris-logwatch: error: rotation entry for %s is not durable\n", path);
        return -1;
    }
    return rc;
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
