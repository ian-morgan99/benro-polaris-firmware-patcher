/* #363. Same writer for the host contract test and the optional ARM replay.
 * Stock call sites, captured JPEG inputs, simulated peer and short sends. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <sys/socket.h>
/* Only redirect the loader. Don't override libc's GNU transparent-union
 * prototype for getpeername or interpose on the actual codec. */
static int test_peer(int, struct sockaddr *, socklen_t *);
static ssize_t test_send(int, const void *, size_t, int);
#define getpeername test_peer
#define send test_send
static uintptr_t camera_word = 1;
static unsigned busy_word;
#define STAGE2_NATIVE_CAMERA_WORD ((uintptr_t)&camera_word)
#define STAGE2_NATIVE_BUSY_WORD ((uintptr_t)&busy_word)
#define STAGE2_CONFIG_COMMAND 0x1e618u
#define STAGE2_CONFIG_WAIT_RETURN 0x100540u
#define STAGE2_PREVIEW_WAIT_RETURN 0x102ba0u
#define STAGE2_VIEWFINDER_WAIT_RETURN 0x102cd4u
#define STAGE2_PREVIEW_REFRESH_RETURN 0x1d490u
#define STAGE2_CONFIG_READ_RETURN 0x1e3f8u
#define STAGE2_STREAM_CHECK_RETURN 0x1076d0u
#define STAGE2_CONFIG_BYTES 2260u
#define STAGE2_NO_CONSTRUCTOR 1
#ifndef REAL_CODEC
#define STAGE2_TURBOJPEG NULL
#endif
#include "stage2_loader.c"
#undef getpeername
#undef send

static const char response[] = "HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace;"
    "boundary=boundarydonotcross\r\n\r\n--boundarydonotcross\r\n";
static const char boundary[] = "\r\n--boundarydonotcross\r\n";
static unsigned char wire[K1_JPEG_LIMIT + 1024];
static size_t sent, cut = sizeof(wire);
static const char peer[] = "192.168.0.42";

static int test_peer(int fd, struct sockaddr *dest, socklen_t *n)
{
    struct sockaddr_in addr = {.sin_family = AF_INET};
    assert(*n >= sizeof(addr) && fd == 17);
    assert(inet_pton(AF_INET, peer, &addr.sin_addr) == 1);
    memcpy(dest, &addr, sizeof(addr));
    *n = sizeof(addr);
    return 0;
}

static ssize_t test_send(int fd, const void *data, size_t size, int flags)
{
    assert(fd == 17 && flags == MSG_NOSIGNAL);
    if (sent >= cut) {
        errno = EPIPE;
        return -1;
    }
    size_t n = size > 137 ? 137 : size;
    if (n > cut - sent) n = cut - sent;
    assert(sent + n <= sizeof(wire));
    memcpy(wire + sent, data, n);
    sent += n;
    return n;
}

static void start(const char *address, int model)
{
    sent = 0;
    cut = sizeof(wire);
    setenv("STAGE2_K1II_422_PEER", address, 1);
    atomic_store(&paced_camera, model ? camera_word : 0);
    atomic_store(&k1ii_preview_camera, model == 1 ? camera_word : 0);
    assert(stream_part(0x105858, 17, response, sizeof(response)-1) == sizeof(response)-1);
    assert(sent == sizeof(response)-1 && !memcmp(wire, response, sent));
}

static void part(size_t size)
{
    char header[128];
    int n = snprintf(header, sizeof(header), "Content-Type: image/jpeg\r\n"
                     "Content-Length: %zu\r\nX-Timestamp: 0.000000\r\n\r\n", size);
    assert(stream_part(0x105ae0, 17, header, n) == n);
}

static void finish(void)
{
    assert(stream_part(0x105b6c, 17, boundary, sizeof(boundary)-1) == sizeof(boundary)-1);
    assert(!stream.payload && !stream.pending);
}

#ifndef REAL_CODEC
/* Tiny codec double. No fake JPEG goes into the ARM replay. */
static unsigned char input[] = {255,216,255,219,0,132,0,100,0,255,217};
static unsigned char output[] = {255,216,1,2,3,4,5,6,7,8,255,217};
static int dec, enc, handles, unplug;
void *tjInitDecompress(void) { ++handles; return &dec; }
void *tjInitCompress(void) { ++handles; return &enc; }
int tjDestroy(void *p) { assert(p == &dec || p == &enc); --handles; return 0; }
unsigned long tjBufSize(int w, int h, int s)
{
    assert(w == 720 && h == 480 && s == 1);
    return 512;
}
int tjDecompressHeader3(void *p, const unsigned char *in, unsigned long n,
                        int *w, int *h, int *s, int *color)
{
    assert(p == &dec);
    *w = 720; *h = 480; *color = 1;
    *s = n == sizeof(input) ? 2 : 1;
    return in[8] == 99 ? -1 : 0;
}
int tjDecompressToYUV2(void *p, const unsigned char *in, unsigned long n,
                       unsigned char *y, int w, int pad, int h, int flags)
{
    assert(p == &dec && n == sizeof(input) && w == 720 && pad == 1 &&
           h == 480 && flags == 8192);
    if (in[8] == 98) return -1;
    for (int i = 0; i < K1_PIXELS * 3/2; ++i) y[i] = i % 251;
    return 0;
}
int tjCompressFromYUV(void *p, const unsigned char *y, int w, int pad, int h,
                      int s, unsigned char **out, unsigned long *n, int q, int flags)
{
    assert(p == &enc && w == 720 && pad == 1 && h == 480 && s == 1 &&
           q == 8 && flags == (1024|8192) && *n == 512);
    for (int i = 0; i < K1_PIXELS; ++i) assert(y[i] == i % 251);
    for (int row = 0; row < 960; ++row)
        for (int x = 0; x < 360; ++x)
            assert(y[K1_PIXELS + row*360+x] == (K1_PIXELS + (row/2)*360+x) % 251);
    *n = sizeof(output);
    memcpy(*out, output, *n);
    if (unplug)
        atomic_store(&k1ii_preview_camera, 0);
    return 0;
}

int main(void)
{
    assert(k1_preview_quality(input, 7) == 0);
    input[7] = 0;
    assert(k1_preview_quality(input, sizeof(input)) == 0);
    input[7] = 67;
    assert(k1_preview_quality(input, sizeof(input)) == 12);
    input[7] = 2;
    assert(k1_preview_quality(input, sizeof(input)) == 94);
    input[7] = 100;
    const char *selectors[] = {"", "192.168.0.1", "192.168.0.41", "127.0.0.1",
                               "192.168.0.42;no", peer, peer};
    for (int i = 0; i < 7; ++i) {
        start(selectors[i], i == 5 ? 3 : i == 6 ? 0 : 1);
        part(sizeof(input));
        assert(!stream.pending);
        size_t offset = sent;
        assert(stream_part(0x105b04, 17, input, sizeof(input)) == sizeof(input));
        assert(!memcmp(wire + offset, input, sizeof(input)));
        finish();
    }
    start(peer, 1);
    for (int i = 0; i < 3; ++i) {
        size_t offset = sent;
        part(sizeof(input));
        assert(sent == offset);
        assert(stream_part(0x105b04, 17, input, sizeof(input)) == sizeof(input));
        assert(!memcmp(wire + sent - sizeof(output), output, sizeof(output)));
        assert(memmem(wire + offset, sent - offset, "Content-Length: 12\r\n", 20));
        finish();
        assert(stream.frames == (unsigned)i+1 && handles == 0);
    }
    for (int i = 0; i < 8; ++i) {
        start(peer, 1);
        size_t offset = sent;
        part(sizeof(input) + (i == 0));
        if (i == 1) atomic_fetch_add(&native_gate.generation, 1);
        if (i == 2) input[8] = 99;
        if (i == 3) input[8] = 98;
        if (i == 4) input[10] = 0;
        if (i == 5) stream.part[0] = 'X';
        if (i == 6) input[3] = 224;
        unplug = i == 7;
        assert(stream_part(0x105b04, 17, input, sizeof(input)) == -1);
        assert(sent == offset && !stream.frames && !handles);
        unplug = 0;
        input[3] = 219; input[8] = 0; input[10] = 217;
    }
    for (int i = 0; i < 2; i++) {
        start(peer, 1);
        part(sizeof(input));
        cut = sent + (i ? 74 : 3);
        assert(stream_part(0x105b04, 17, input, sizeof(input)) == -1);
        assert(errno == EPIPE && sent == cut && !stream.frames && !handles);
    }
    puts("PASS: #363 peer and camera isolation, chroma rows, lengths, rebind and failed writes");
    return 0;
}
#else
int main(int argc, char **argv)
{
    static unsigned char jpeg[K1_JPEG_LIMIT];
    assert(argc >= 3);
    int reject = !strcmp(argv[1], "reject");
    int bypass = !strcmp(argv[1], "bypass");
    start(bypass ? "" : peer, 1);
    for (int i = 2; i < argc; ++i) {
        FILE *f = fopen(argv[i], "rb");
        assert(f);
        size_t n = fread(jpeg, 1, sizeof(jpeg), f);
        assert(n && feof(f) && !ferror(f));
        fclose(f);
        size_t before = sent;
        part(n);
        ssize_t ret = stream_part(0x105b04, 17, jpeg, n);
        if (reject) {
            assert(ret < 0 && sent == before);
            return 0;
        }
        assert(ret == (ssize_t)n);
        finish();
        assert(fwrite(wire, 1, sent, stdout) == sent);
        sent = 0;
    }
    return 0;
}
#endif
