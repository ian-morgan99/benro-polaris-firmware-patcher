# v129: the pin advance DID change ptp2.so bytes — one embedded line number

**Supersedes** the claim in `docs/release-change-summary-v129-af-fresh-frame-astro.json`
that the driver pin advance from `dc2848f84` to `866eca27c` "cannot alter compiled output".
That claim is false. It was written before the shipped binaries were compared, and the
comparison falsified it.

The summary file cannot be edited in place: its SHA-256 (`3a2b045a70bcbeef549fd732c3de1be6c3b5c1c410782ef9a3e4fe5650e79d1d`)
is bound into `out/astro-v129-af-fresh-frame-20261209/release-change-manifest.json` as
`artifact.change_summary_sha256`, and `verify-candidate-identity.py` compares the two. Editing
the shipped summary would make the kit disagree with its own provenance — the exact failure
mode recorded for astro-v113 and corrected in v125. This file is the correction.

## What was claimed

The delta between the two driver pins is two commits across four files:

| commit | files | nature |
| --- | --- | --- |
| `3be535f61` | `camlibs/ptp2/pentax-utils.h`, `tests/meson.build`, `tests/ptp-storage-stubs.c` | adds `#include "ptp.h"` to the header; test-only otherwise |
| `866eca27c` | `camlibs/ptp2/pentax-utils.c` | **comment-only**, 17 lines added / 8 removed = **+9 net** |

The summary concluded: "the only change to a shipped .c file is therefore comments, which
cannot alter compiled output".

## What measurement shows

`ptp2.so` differs between the two candidates. `pentax.so` is byte-identical.

```
v129  ptp2.so   697190250ddbd78338cf49b25d5f0467b3d2bab1fd9d476defdbe1e8a463251d
v128  ptp2.so   2d7537141c1cfbbe3371af38d6c3bfb062affa2a1d3d5346091982db94b6d0bc
```

Section sizes are identical to the byte — `text 1090202`, `data 116975`, `bss 872` — and
`.rodata` is identical. `.text` differs by **exactly one byte** out of 1,090,202:

```
cmp -l .text(v129) .text(v128)  ->  1 differing byte, at offset 153104 (0-based)
value 0x41 ('A') in v129, 0x38 ('8') in v128
```

Disassembling the whole of `.text` in both and comparing instruction words gives the same
result at word granularity:

```
words disassembled : 182610 in each
differing words    : 1
                     0x3ee20:  00000a41 (v129)   vs   00000a38 (v128)
```

`0x0a41` = 2625, `0x0a38` = 2616. **Difference = 9**, which is exactly the net line delta of
the comment-only commit.

## Why a comment changes a byte

`camlibs/ptp2/ptp-private.h:66` defines the PTP error-logging macro as calling
`log_on_ptp_error_helper((RESULT), #RESULT, __FILE__, __LINE__, __func__, ...)`. `__LINE__`
is compiled into the object file as a literal. Adding nine net lines above a call site shifts
that literal by nine.

The differing word sits at `.text+0x25610`, immediately before a `push {fp, lr}` function
prologue — i.e. it is a constant belonging to the preceding code, not an instruction. The
source line it records is the same statement in both builds:

```
old pin 2616:                                        : 0ULL));
new pin 2625:                                        : 0ULL));
```

Same statement, nine lines later in the file, because comments were inserted above it.

## Conclusion

**No instruction changed.** Every one of the other 182,609 words is identical, `.rodata` is
identical, and section sizes are identical. The single differing word is a diagnostic line
number that appears in PTP error logs. The observable effect is that a PTP failure inside
`pentax_report_storage_info()` now reports `pentax-utils.c:2625` instead of `:2616`.

So the pin advance is behaviour-neutral — but **not** because "comments cannot alter compiled
output". That reasoning was wrong; comments can and did alter it, via `__LINE__`. The advance
is neutral because the only thing altered is a diagnostic constant.

## The process lesson

The claim was made from reading the diff and reasoning about it, then written into a file that
gets hash-bound into the release artifact. The check that would have caught it — byte-comparing
the shipped `.so` files — was listed in `validation_focus` of that same summary and was only
run *after* the device had already been flashed. A claim about compiled output should be made
from a compiled-output comparison, not from reading source.

This also means "comment-only" is not a sufficient basis for calling a driver pin advance safe.
Any tree with `__LINE__` in a macro will produce different bytes from comment edits alone.
