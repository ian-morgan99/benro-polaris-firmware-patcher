/* #363: optional K-1 II A/B format for the native 8080 writer only.
 * Keep the camera buffer, dimensions and the other receivers untouched.
 * Included by the loader at its audited send_stream redirect. */
#ifndef STAGE2_MJPEG_H
#define STAGE2_MJPEG_H

#include <arpa/inet.h>

enum {
    K1_WIDTH = 720, K1_HEIGHT = 480,
    K1_PIXELS = K1_WIDTH * K1_HEIGHT,
    K1_JPEG_LIMIT = 512 * 1024,
    /* libjpeg-turbo 2.x turbojpeg.h */
    K1_TJSAMP_422 = 1, K1_TJSAMP_420 = 2, K1_TJCS_YCBCR = 1,
    K1_TJ_NOREALLOC = 1024, K1_TJ_STOPONWARNING = 8192
};

/* The selected camera emits planar 4:2:0. Keep Y and expand Cb and Cr
 * vertically in place, reading backwards to avoid clobbering the next
 * source row. Width is a multiple of 16, with no padding at pad=1. */
static void k1_expand_chroma(unsigned char *planes)
{
    unsigned char *chroma = planes + K1_PIXELS;
    const size_t stride = K1_WIDTH / 2;
    for (int row = K1_HEIGHT - 1; row >= 0; --row) {
        const unsigned char *src = chroma + row * stride;
        unsigned char *dst = chroma + 2 * row * stride;
        memcpy(dst + stride, src, stride);
        if (row)
            memcpy(dst, src, stride);
    }
}

/* The camera varies quantization with each frame to contain network load.
 * Estimate the IJG quality from its first luma quantizer (base 16). A fixed
 * quality of 90 inflated the ten direct K-1 II frames by 2.5x in aggregate.
 * Only interpret the measured two-table, 8-bit DQT prefix. */
static int k1_preview_quality(const unsigned char *data, size_t size)
{
    if (!data || size < 8 || memcmp(data, "\xff\xd8\xff\xdb\x00\x84\x00", 7) || !data[7])
        return 0;
    int dc = data[7];
    int q = dc >= 16 ? (800 + dc / 2) / dc : 100 - (dc * 100 + 16) / 32;
    return q > 95 ? 95 : q;
}

/* Resolve only on the test path. The standard producer and loader startup
 * have no additional library dependency. Both handles are private to this
 * invocation. The caller frees the fixed-capacity output with free(). */
#ifndef STAGE2_TURBOJPEG
#define STAGE2_TURBOJPEG "/app/lib/libturbojpeg.so.0"
#endif
static unsigned char *k1_mjpeg_422(const unsigned char *data, size_t size,
                                  size_t *result_size)
{
    *result_size = 0;
    int quality = k1_preview_quality(data, size);
    if (!quality || size > K1_JPEG_LIMIT || memcmp(data + size - 2, "\xff\xd9", 2))
        return NULL;
    void *lib = dlopen(STAGE2_TURBOJPEG, RTLD_NOW | RTLD_LOCAL);
    if (!lib)
        return NULL;
    void *(*decoder)(void) = dlsym(lib, "tjInitDecompress");
    void *(*encoder)(void) = dlsym(lib, "tjInitCompress");
    int (*destroy)(void *) = dlsym(lib, "tjDestroy");
    int (*header)(void *, const unsigned char *, unsigned long, int *, int *, int *, int *)
        = dlsym(lib, "tjDecompressHeader3");
    int (*decode)(void *, const unsigned char *, unsigned long, unsigned char *,
                  int, int, int, int) = dlsym(lib, "tjDecompressToYUV2");
    unsigned long (*bound)(int, int, int) = dlsym(lib, "tjBufSize");
    int (*encode)(void *, const unsigned char *, int, int, int, int,
                  unsigned char **, unsigned long *, int, int) = dlsym(lib, "tjCompressFromYUV");
    void *dec = NULL, *enc = NULL;
    unsigned char *planes = NULL, *jpeg = NULL, *result = NULL;
    int w, h, sampling, color;
    if (!decoder || !encoder || !destroy || !header || !decode || !bound || !encode)
        goto done;
    dec = decoder();
    if (!dec || header(dec, data, size, &w, &h, &sampling, &color) ||
        w != K1_WIDTH || h != K1_HEIGHT ||
        sampling != K1_TJSAMP_420 || color != K1_TJCS_YCBCR)
        goto done;
    planes = malloc(2 * K1_PIXELS);
    if (!planes || decode(dec, data, size, planes, w, 1, h, K1_TJ_STOPONWARNING))
        goto done;
    k1_expand_chroma(planes);
    unsigned long capacity = bound(w, h, K1_TJSAMP_422);
    if (!capacity || capacity > 2 * 1024 * 1024)
        goto done;
    unsigned long length = capacity;
    jpeg = malloc(capacity);
    enc = encoder();
    if (!jpeg || !enc || encode(enc, planes, w, 1, h, K1_TJSAMP_422, &jpeg,
                                &length, quality, K1_TJ_NOREALLOC | K1_TJ_STOPONWARNING))
        goto done;
    if (length < 4 || length > capacity || length > K1_JPEG_LIMIT ||
        memcmp(jpeg + length - 2, "\xff\xd9", 2) ||
        header(dec, jpeg, length, &w, &h, &sampling, &color) ||
        w != K1_WIDTH || h != K1_HEIGHT ||
        sampling != K1_TJSAMP_422 || color != K1_TJCS_YCBCR)
        goto done;
    /* Release the worst-case encoder capacity before a slow socket can
     * retain it. A failed shrink leaves jpeg owned by the cleanup path. */
    result = realloc(jpeg, length);
    if (!result)
        goto done;
    *result_size = length;
    jpeg = NULL;
done:
    if (enc) destroy(enc);
    if (dec) destroy(dec);
    free(planes);
    free(jpeg);
    dlclose(lib);
    return result;
}

static int k1_mjpeg_peer(int fd)
{
    const char *peer = getenv("STAGE2_K1II_422_PEER");
    struct in_addr selected;
    if (!peer || inet_pton(AF_INET, peer, &selected) != 1 ||
        (ntohl(selected.s_addr) >> 8) != 0xc0a800 ||
        (ntohl(selected.s_addr) & 255) < 2 || (ntohl(selected.s_addr) & 255) == 255)
        return 0;
    struct sockaddr_in addr = {0};
    socklen_t n = sizeof(addr);
    return getpeername(fd, (struct sockaddr *)&addr, &n) == 0 &&
           n == sizeof(addr) && addr.sin_family == AF_INET &&
           addr.sin_addr.s_addr == selected.s_addr;
}

#endif
