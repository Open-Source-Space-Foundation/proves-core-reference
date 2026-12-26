#!/usr/bin/env python3
"""Model a relocation-aware patch format: how small would the patch be if the board re-pointed shifted
addresses itself?

From the two ELFs, build an old->new address map (matched symbols, flash and RAM). Predict the new image
from the old one: lay old bytes out at their new addresses, add the shift to every 32-bit word that holds a
mapped address, and re-encode every Thumb-2 BL/B.W so it still reaches its (moved) target. The residual is
SPatch(predicted, new). A real format would also ship the map (counted here as 8 B per distinct shift run).

usage: relocate.py OUT_DIR OLD NEW
"""

import bisect
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from analyze import (  # noqa: E402
    FLASH,
    IMAGE_BASE,
    RAM,
    is_bl_first,
    is_bl_second,
    run,
    symbols,
)
from fprime_extras_spatch import spatch  # noqa: E402


def runs(old_syms, new_syms):
    """Sorted old-address runs (old_start, old_end, delta) where consecutive matched symbols share a shift"""
    pairs = sorted(
        (o[0], o[0] + max(o[1], 1), new_syms[n][0] - o[0])
        for n, o in old_syms.items()
        if n in new_syms and new_syms[n][1] == o[1]
    )
    merged = []
    for s, e, d in pairs:
        if merged and merged[-1][2] == d:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e, d])
    return merged


def make_lookup(rs):
    """Address -> shift of the run that contains or precedes it"""
    starts = [r[0] for r in rs]

    def delta(a):
        i = bisect.bisect_right(starts, a) - 1
        return rs[i][2] if i >= 0 else 0

    return delta


def bl_decode(h1, h2):
    """Byte offset of a Thumb-2 BL/B.W"""
    s = (h1 >> 10) & 1
    j1, j2 = (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = 1 - (j1 ^ s), 1 - (j2 ^ s)
    off = (
        (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    )
    return off - (1 << 25) if s else off


def bl_encode(h1, h2, off):
    """Halfwords of the same BL/B.W kind with a new byte offset"""
    off &= (1 << 25) - 1
    s = (off >> 24) & 1
    i1, i2 = (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = (~(i1 ^ s)) & 1, (~(i2 ^ s)) & 1
    return (h1 & 0xF800) | (s << 10) | ((off >> 12) & 0x3FF), (h2 & 0xD000) | (
        j1 << 13
    ) | (j2 << 11) | ((off >> 1) & 0x7FF)


def predict(old, new_len, delta_old, new_to_old, text_old):
    """New image as a relocating patcher would build it from the old one"""
    pred = bytearray(new_len)
    for off in range(new_len):
        o = new_to_old(IMAGE_BASE + off) - IMAGE_BASE
        pred[off] = old[o] if 0 <= o < len(old) else 0
    # pointers
    for off in range(0, new_len - 3, 4):
        v = struct.unpack_from("<I", pred, off)[0]
        if FLASH[0] <= v < FLASH[1] or RAM[0] <= v < RAM[1]:
            struct.pack_into("<I", pred, off, (v + delta_old(v & ~1)) & 0xFFFFFFFF)
    # Thumb-2 BL / B.W, decoded at their old address
    off = 0
    while off < new_len - 3:
        h1, h2 = struct.unpack_from("<HH", pred, off)
        new_pc = IMAGE_BASE + off
        old_pc = new_to_old(new_pc)
        if text_old[0] <= old_pc < text_old[1] and is_bl_first(h1) and is_bl_second(h2):
            tgt = old_pc + 4 + bl_decode(h1, h2)
            ntgt = tgt + delta_old(tgt)
            struct.pack_into("<HH", pred, off, *bl_encode(h1, h2, ntgt - (new_pc + 4)))
            off += 4
        else:
            off += 2
    return bytes(pred)


def residual(
    out, oname, nname, nm="arm-zephyr-eabi-nm", objdump="arm-zephyr-eabi-objdump"
):
    """(relocated residual SPatch bytes, map bytes)"""
    os_, ns_ = symbols(nm, out / f"{oname}.elf"), symbols(nm, out / f"{nname}.elf")
    fwd = runs(os_, ns_)
    back = [[s + d, e + d, -d] for s, e, d in fwd]
    back.sort()
    delta_old, delta_new = make_lookup(fwd), make_lookup(back)
    text = next(
        line.split()
        for line in run(f"{objdump} -h {out / f'{oname}.elf'}").splitlines()
        if " text " in line
    )
    text_old = (int(text[3], 16), int(text[3], 16) + int(text[2], 16))
    old, new = (out / f"{oname}.bin").read_bytes(), (out / f"{nname}.bin").read_bytes()
    pred = predict(old, len(new), delta_old, lambda a: a + delta_new(a), text_old)
    return len(spatch.create(pred, new, size_width=8)), 8 * len(fwd)


def main():
    """Print the residual for one pair"""
    out, oname, nname = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    res, map_bytes = residual(out, oname, nname)
    print(f"{oname}->{nname}: relocated-residual {res} map {map_bytes} B")


if __name__ == "__main__":
    main()
