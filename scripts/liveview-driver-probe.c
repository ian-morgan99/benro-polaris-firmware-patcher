/* Host only. Link the pinned Pentax utilities and system libjpeg, no USB or files.
 * Input is one complete synthetic JPEG, up to 1 MiB. */
#include "config.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef NDEBUG
#error "Driver probe requires active assertions"
#endif
#include <assert.h>
#include <jpeglib.h>
#include "ptp.h"
#include "pentax-utils.h"

int main(void)
{
    static unsigned char buf[1024 * 1024];
    size_t n = fread(buf, 1, sizeof buf, stdin), pos = 0, size = 0;
    if (n < 32 || n == sizeof buf || ferror(stdin)) return 2;
    assert(pentax_jpeg_bounds(buf, n, &pos, &size) == 0);
    assert(pos == 0 && size == n);
    assert(pentax_jpeg_bounds(buf, n-2, &pos, &size) < 0);
    if (2*n < sizeof buf) {
        memcpy(buf+n, buf, n);
        buf[n-1] = buf[n-2] = 0;
        assert(pentax_jpeg_bounds(buf, 2*n, &pos, &size) < 0);
        memcpy(buf, buf+n, n);
    }
    /* Recoverable reference gap versus a gap beyond the attempt budget. */
    for (int i = 1; i <= 30; i++)
        assert(!!pentax_live_view_frame_should_retry(0xa008, i, 33*(i-1), 0) == (i < 30));
    assert(!pentax_live_view_frame_should_retry(0xa008, 2, 1500, 0));
    assert(!pentax_live_view_frame_should_retry(0x2001, 17, 528, n));
    struct jpeg_decompress_struct src;
    struct jpeg_error_mgr errors;
    src.err = jpeg_std_error(&errors);
    jpeg_create_decompress(&src);
    jpeg_mem_src(&src, buf, n);
    jpeg_read_header(&src, TRUE);
    jpeg_start_decompress(&src);
    JSAMPARRAY row = (*src.mem->alloc_sarray)((j_common_ptr)&src, JPOOL_IMAGE,
        src.output_width * src.output_components, 1);
    while (src.output_scanline < src.output_height)
        if (jpeg_read_scanlines(&src, row, 1) != 1) return 1;
    jpeg_finish_decompress(&src);
    jpeg_destroy_decompress(&src);
    return errors.num_warnings ? 1 : 0;
}
