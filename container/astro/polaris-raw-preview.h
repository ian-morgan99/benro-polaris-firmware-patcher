/* Read a classic TIFF-based RAW preview without decoding the sensor mosaic.
 * Pentax stores the full-resolution rendered image in a JPEG SubIFD.
 * Use offsets from the directory, since the raw CFA strip can also start
 * with a JPEG marker. Bound directory traversal and every file access. */
#ifndef POLARIS_RAW_PREVIEW_H
#define POLARIS_RAW_PREVIEW_H
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <strings.h>
#include <limits.h>

enum raw_format { RAW_UNKNOWN, RAW_DNG, RAW_PEF, RAW_NEF, RAW_ARW, RAW_CR2 };

static inline enum raw_format raw_filename_format(const char *path) {
    const char *ext = strrchr(path, '.');
    if (!ext) return RAW_UNKNOWN;
    if (!strcasecmp(ext, ".dng")) return RAW_DNG;
    if (!strcasecmp(ext, ".pef")) return RAW_PEF;
    if (!strcasecmp(ext, ".nef")) return RAW_NEF;
    if (!strcasecmp(ext, ".arw")) return RAW_ARW;
    if (!strcasecmp(ext, ".cr2")) return RAW_CR2;
    return RAW_UNKNOWN;
}

struct raw_preview {
    enum raw_format format;
    uint32_t start, length;
    uint64_t pixels;
    double focal, focal35;
    char model[128];
};
struct dng_reader {
    FILE *file;
    long size;
    int big;
};
static uint16_t dng_u16(const unsigned char *p, int big) {
    return big ? (p[0] << 8) | p[1] : (p[1] << 8) | p[0];
}
static uint32_t dng_u32(const unsigned char *p, int big) {
    return big ? ((uint32_t)dng_u16(p,1) << 16) | dng_u16(p+2,1)
               : ((uint32_t)dng_u16(p+2,0) << 16) | dng_u16(p,0);
}
static int dng_read(struct dng_reader *r, uint64_t pos, void *dest, size_t len) {
    return pos <= (uint64_t)r->size && len <= (uint64_t)r->size-pos &&
           fseek(r->file,(long)pos,SEEK_SET)==0 && fread(dest,1,len,r->file)==len;
}
/* Read SOF geometry from the rendered image itself. The TIFF directory
 * may describe a sensor or thumbnail with different dimensions. Only use
 * 8-bit grayscale or three-component JPEGs the embedded decoder handles. */
static uint64_t dng_preview_pixels(struct dng_reader *reader, uint32_t start, uint32_t length) {
    unsigned char header[10];
    uint64_t end = (uint64_t)start + length;
    uint64_t pos = (uint64_t)start + 2;
    uint64_t pixels = 0;
    for (unsigned segments = 0; segments < 256 && pos + 4 <= end; segments++) {
        if (!dng_read(reader, pos, header, 4) || header[0] != 0xff) return 0;
        if (header[1] == 0xff) { pos++; continue; }
        unsigned marker = header[1];
        unsigned size = dng_u16(header + 2, 1);
        if (size < 2 || size > end - pos - 2) return 0;
        if (marker == 0xda) return pixels;
        if (marker == 0xc0 || marker == 0xc1 || marker == 0xc2) {
            if (size < 11 || !dng_read(reader, pos + 4, header, 6)) return 0;
            unsigned height = dng_u16(header + 1, 1);
            unsigned width = dng_u16(header + 3, 1);
            unsigned components = header[5];
            if (header[0] != 8 || (components != 1 && components != 3) ||
                size != 8 + 3 * components) return 0;
            if (width < 400 || height < 400 || (width < 640 && height < 640)) return 0;
            pixels = (uint64_t)width * height;
            if (pixels > 64000000) return 0;
        }
        pos += 2 + size;
    }
    return 0;
}

static int raw_preview_info(FILE *f, struct raw_preview *out) {
    unsigned char h[12], e[12], buf[8];
    struct dng_reader r = {f,0,0};
    uint32_t dirs[32];
    unsigned count=1, index, is_dng=0;
    int cfa = 0, cr2 = 0;
    char make[64] = "";
    memset(out,0,sizeof *out);
    if (!f || fseek(f,0,SEEK_END) || (r.size=ftell(f))<8 || !dng_read(&r,0,h,8)) return 0;
    if (!memcmp(h,"MM\0*",4)) r.big=1;
    else if (memcmp(h,"II*\0",4)) return 0;
    dirs[0]=dng_u32(h+4,r.big);
    cr2 = !r.big && dng_read(&r, 8, buf, 8) && !memcmp(buf, "CR\x02\0", 4) &&
          dng_u32(buf + 4, 0) < (uint64_t)r.size && dng_u32(buf + 4, 0) >= 16;
    for (index=0; index<count; index++) {
        uint32_t off=dirs[index], compression=0, photo=0, strip=0, bytes=0;
        uint32_t jpg=0, jpglen=0;
        unsigned i,n;
        for (i=0;i<index && dirs[i]!=off;i++) {}
        if (i<index || !off) continue;
        if (!dng_read(&r,off,buf,2)) return 0;
        n=dng_u16(buf,r.big);
        if (n>1024) return 0;
        for (i=0;i<n;i++) {
            if (!dng_read(&r,(uint64_t)off+2+12*i,e,sizeof e)) return 0;
            unsigned tag=dng_u16(e,r.big), type=dng_u16(e+2,r.big);
            uint32_t items=dng_u32(e+4,r.big), v=dng_u32(e+8,r.big);
            uint32_t scalar=(items==1 && type==3)?dng_u16(e+8,r.big):
                             (items==1 && type==4)?v:0;
            switch(tag) {
            case 50706: if (index==0 && type==1 && items==4 && e[8]==1) is_dng=1; break;
            case 259: compression=scalar; break;
            case 262: photo=scalar; break;
            case 273: strip=scalar; break;
            case 279: bytes=scalar; break;
            case 513: jpg=scalar; break;
            case 514: jpglen=scalar; break;
            case 330: case 34665:
                if (type!=4 && type!=13) break;
                if (items>32-count) return 0;
                for (uint32_t j=0;j<items;j++) {
                    if (items==1) dirs[count++]=v;
                    else {
                        if (!dng_read(&r,(uint64_t)v+4*j,buf,4)) return 0;
                        dirs[count++]=dng_u32(buf,r.big);
                    }
                }
                break;
            case 271:
                if (index == 0 && type == 2 && items > 1 && items < sizeof make) {
                    if (items <= 4) memcpy(make, e + 8, items);
                    else if (!dng_read(&r, v, make, items)) return 0;
                    make[items] = 0;
                }
                break;
            case 272:
                if (index==0 && type==2 && items>4 && items<sizeof out->model &&
                    dng_read(&r,v,out->model,items)) {
                    out->model[items]=0;
                    for (char *p=out->model;*p;p++) if ((unsigned char)*p<32) *p=' ';
                    size_t len=strlen(out->model);
                    while(len && out->model[len-1]==' ') out->model[--len]=0;
                }
                break;
            case 37386:
                if (type==5 && items==1 && dng_read(&r,v,buf,8) && dng_u32(buf+4,r.big))
                    out->focal=(double)dng_u32(buf,r.big)/dng_u32(buf+4,r.big);
                break;
            case 41989: if (scalar) out->focal35=scalar; break;
            }
        }
        if (!dng_read(&r,(uint64_t)off+2+12*n,buf,4)) return 0;
        uint32_t next=dng_u32(buf,r.big);
        if (next) { if (count==32) return 0; dirs[count++]=next; }
        if (photo == 32803 && compression > 1) cfa = 1;
        if (!jpg && ((compression == 7 && (photo == 2 || photo == 6)) ||
                     (cr2 && index == 0 && compression == 6))) {
            jpg = strip;
            jpglen = bytes;
        }
        if (!jpg || jpglen<4 || jpglen>(32U<<20) || photo==32803 ||
            !dng_read(&r,jpg,buf,2) || buf[0]!=255 || buf[1]!=216 ||
            !dng_read(&r,(uint64_t)jpg+jpglen-2,buf,2) || buf[0]!=255 || buf[1]!=217) continue;
        uint64_t area = dng_preview_pixels(&r, jpg, jpglen);
        if (!area) continue;
        if (!out->length || area>out->pixels || (area==out->pixels && jpglen>out->length)) {
            out->start=jpg; out->length=jpglen; out->pixels=area;
        }
    }
    if (is_dng) out->format = RAW_DNG;
    else if (cr2 && !strcasecmp(make,"Canon")) out->format = RAW_CR2;
    else if (cfa && (!strncasecmp(make,"PENTAX",6) ||
             (!strncasecmp(make,"RICOH",5) && !strncasecmp(out->model,"PENTAX",6))))
        out->format = RAW_PEF;
    else if (cfa && !strncasecmp(make,"NIKON",5)) out->format = RAW_NEF;
    else if (cfa && !strncasecmp(make,"SONY",4)) out->format = RAW_ARW;
    return out->format != RAW_UNKNOWN && out->length;
}
#endif
