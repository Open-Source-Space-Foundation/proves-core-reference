#!/usr/bin/env python3
"""SPatch tool-side levers on fixed image pairs: chunk size, coder, size width, copy_min, plus
whole-image references (bsdiff4/bz2 and the SPatch op stream under xz) that no flight decoder runs.

usage: sweep.py OUT_DIR RESULTS.json OLD:NEW [OLD:NEW ...]

Measured pairs are merged into RESULTS.json if it exists; other pairs in it are kept.
"""

import json
import lzma
import sys
import zlib
from pathlib import Path

import bsdiff4
from fprime_extras_spatch import coders, spatch


def sizes(old, new):
    """Patch sizes for one pair under every setting and reference"""
    ops = spatch.ops_from_bsdiff(old, new)
    r = {}
    for coder in ("none", "rle", "lzss"):
        for cb in (512, 1024, 2048, 4096, 8192):
            for w in (4, 8):
                try:
                    r[f"{coder}/{cb}/w{w}"] = len(
                        spatch.create(
                            old, new, coders.NAMES[coder], cb, ops=ops, size_width=w
                        )
                    )
                except spatch.SPatchError:
                    r[f"{coder}/{cb}/w{w}"] = None
    for cm in (4, 8, 16, 32):
        r[f"lzss/4096/w8/copy_min{cm}"] = len(
            spatch.create(old, new, size_width=8, copy_min=cm)
        )
    stream = b"".join(spatch.chunk_ops(ops, len(old), len(new), len(new)))
    r["ref/opstream_xz_unchunked"] = len(
        lzma.compress(stream, preset=9 | lzma.PRESET_EXTREME)
    )
    hdr = 20 + 3 * 8
    for cb in (4096, 8192):
        chunks = spatch.chunk_ops(ops, len(old), len(new), cb)
        r[f"ref/deflate_per_chunk/{cb}"] = hdr + sum(
            12 + len(zlib.compress(c, 9)[2:-4]) for c in chunks
        )
        r[f"ref/lzma_per_chunk/{cb}"] = hdr + sum(
            12
            + len(
                lzma.compress(
                    c,
                    lzma.FORMAT_RAW,
                    filters=[
                        {"id": lzma.FILTER_LZMA2, "preset": 9, "dict_size": 1 << 16}
                    ],
                )
            )
            for c in chunks
        )
    r["ref/bsdiff4_bz2"] = len(bsdiff4.diff(old, new))
    r["ref/new_image_xz"] = len(lzma.compress(new, preset=9 | lzma.PRESET_EXTREME))
    r["ref/literal_lzss_4096"] = len(
        spatch.create(old, new, ops=spatch.ops_literal(new), size_width=8)
    )
    return r


out, results = Path(sys.argv[1]), Path(sys.argv[2])
res = json.loads(results.read_text()) if results.exists() else {}
for pair in sys.argv[3:]:
    o, n = pair.split(":")
    res[pair] = sizes((out / f"{o}.bin").read_bytes(), (out / f"{n}.bin").read_bytes())
    print(
        pair,
        {
            k: v
            for k, v in res[pair].items()
            if k.startswith("ref") or k.endswith("/w8")
        },
        flush=True,
    )
results.write_text(json.dumps(res, indent=1) + "\n")
