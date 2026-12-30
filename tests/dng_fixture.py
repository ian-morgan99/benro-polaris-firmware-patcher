"""Small classic TIFF/DNG container with a CFA strip and a rendered SubIFD."""
import struct


def wrap_preview(jpeg, endian="<", *, raw_only=False, declared_size=None, raw_format="dng"):
    def integer(value):
        return struct.pack(endian + "I", value)

    def directory(tags):
        entries = []
        for tag, kind, count, value in sorted(tags):
            if kind == 3:
                value = struct.pack(endian + "H", value) + bytes(2)
            elif kind == 4:
                value = integer(value)
            entries.append(struct.pack(endian + "HHI", tag, kind, count) + value)
        return struct.pack(endian + "H", len(entries)) + b"".join(entries) + bytes(4)

    # Directory sizes deliberately differ from the actual SOF dimensions.
    makers = {"pef": b"PENTAX Corporation", "arw": b"SONY ", "nef": b"NIKON",
              "cr2": b"Canon", "tif": b"Generic"}
    maker = makers.get(raw_format, b"") + b"\0"
    root_offset = 16 if raw_format == "cr2" else 8
    root_count = 8
    preview_ifd = root_offset + 6 + 12 * root_count
    maker_offset = preview_ifd + 6 + 12 * 6
    raw_offset = maker_offset + len(maker)
    raw = b"\xff\xd8RAW\xff\xd9"
    root = [(256, 4, 1, 9000), (257, 4, 1, 6000), (259, 3, 1, 7),
            (262, 3, 1, 32803), (273, 4, 1, raw_offset),
            (279, 4, 1, len(raw)), (330, 4, 1, preview_ifd),
            (50706, 1, 4, bytes([1, 2, 0, 0]))]
    if raw_format != "dng":
        root[-1] = (271, 2, len(maker), integer(maker_offset))
    preview = [(256, 4, 1, 720), (257, 4, 1, 480), (259, 3, 1, 7),
               (262, 3, 1, 32803 if raw_only else 6),
               (273, 4, 1, raw_offset + len(raw)),
               (279, 4, 1, len(jpeg) if declared_size is None else declared_size)]
    order = b"II" if endian == "<" else b"MM"
    header = order + struct.pack(endian + "HI", 42, root_offset)
    if raw_format == "cr2":
        header += b"CR\x02\x00" + integer(root_offset)
    return (header + directory(root)
            + directory(preview) + maker + raw + jpeg + b"trailing TIFF data")
