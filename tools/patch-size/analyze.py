#!/usr/bin/env python3
"""Measure and explain SPatch sizes for the images levers.py built.

usage: analyze.py EXPERIMENTS.json OUT_DIR RESULTS.json [--nm arm-zephyr-eabi-nm] [--objdump ...]

Per experiment: default SPatch size (lzss, 4096 B chunks, 8-byte sizes), section size deltas, per-chunk coded
bytes, and a split of the changed new-image halfwords into
  pointer  the aligned 32-bit word holds a flash/RAM address in both images (literal pools, vtables, tables)
  branch   the halfword belongs to a Thumb-2 BL/B.W whose PC-relative offset changed
  other    everything else (new instructions, changed immediates, data)
after mapping each new address back to its old address through matched symbols.
"""

import argparse
import bisect
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

from fprime_extras_spatch import spatch

FLASH = (0x10000000, 0x10400000)
RAM = (0x20000000, 0x20082000)
ZEPHYR_DATA = (
    "dat" + "as"
)  # Zephyr's initialized-RAM output section; split so codespell skips it
SECTION_NAMES = {ZEPHYR_DATA: "data"}
IMAGE_BASE = (
    0x10100000  # signed image byte 0 (MCUboot header lives at the start of rom_start)
)


def run(cmd):
    """Run a shell command and return its stdout"""
    return subprocess.run(
        cmd, shell=True, check=True, text=True, capture_output=True
    ).stdout


def sections(objdump, elf):
    """Output sections of an ELF: name -> size, vma, lma"""
    out = {}
    for line in run(f"{objdump} -h {elf}").splitlines():
        p = line.split()
        if len(p) >= 7 and p[0].isdigit():
            out[p[1]] = dict(size=int(p[2], 16), vma=int(p[3], 16), lma=int(p[4], 16))
    return out


def symbols(nm, elf):
    """Defined code and data symbols: name -> (address, size)"""
    syms = {}
    for line in run(f"{nm} -S --defined-only {elf}").splitlines():
        p = line.split()
        if len(p) == 4 and p[2] in "tTrRdDbB":
            syms.setdefault(p[3], (int(p[0], 16), int(p[1], 16)))
    return syms


def shift_map(old_syms, new_syms):
    """Sorted (new_addr, new_end, shift) for flash symbols; shift is None unless the
    symbol is in both images with equal size"""
    pairs = []
    for name, (na, ns) in new_syms.items():
        o = old_syms.get(name)
        if FLASH[0] <= na < FLASH[1]:
            pairs.append((na, na + ns, na - o[0] if o and o[1] == ns else None))
    pairs.sort()
    return pairs


def is_addr(v):
    """True for a value inside flash or RAM"""
    return FLASH[0] <= v < FLASH[1] or RAM[0] <= v < RAM[1]


def is_bl_first(hw):
    """First halfword of a Thumb-2 32-bit branch"""
    return (hw & 0xF800) == 0xF000


def is_bl_second(hw):
    """Second halfword of BL, B.W or BLX"""
    return (hw & 0xD000) in (0xD000, 0x9000, 0xC000)  # BL, B.W, BLX


def classify(old, new, pairs, text_end):
    """Bytes of the new image that differ from their old counterpart, split pointer/branch/other"""
    starts = [p[0] for p in pairs]
    shifts, last = [], None
    for _, _, d in pairs:
        last = d if d is not None else last
        shifts.append(last)
    counts = dict(pointer=0, branch=0, other=0, unmapped=0)

    def old_of(a):
        """Old address of new address a; gaps between symbols move with the last matched one"""
        i = bisect.bisect_right(starts, a) - 1
        if i < 0 or shifts[i] is None or (pairs[i][2] is None and a < pairs[i][1]):
            return None
        return a - shifts[i]

    def hw(buf, off):
        return (
            struct.unpack_from("<H", buf, off)[0] if 0 <= off <= len(buf) - 2 else None
        )

    def wd(buf, off):
        return (
            struct.unpack_from("<I", buf, off)[0] if 0 <= off <= len(buf) - 4 else None
        )

    for off in range(0, len(new) - 1, 2):
        a = IMAGE_BASE + off
        oa = old_of(a)
        if oa is None:
            counts["unmapped"] += 1
            continue
        ooff = oa - IMAGE_BASE
        if hw(new, off) == hw(old, ooff):
            continue
        woff = off & ~3
        wo = wd(old, ooff - (off - woff))
        wn = wd(new, woff)
        if wo is not None and wn is not None and is_addr(wo) and is_addr(wn):
            counts["pointer"] += 1
            continue
        if a < text_end:
            cur, prev, nxt = hw(new, off), hw(new, off - 2), hw(new, off + 2)
            if (is_bl_first(cur) and nxt is not None and is_bl_second(nxt)) or (
                prev is not None and is_bl_first(prev) and is_bl_second(cur)
            ):
                counts["branch"] += 1
                continue
        counts["other"] += 1
    return {k: 2 * v for k, v in counts.items()}  # bytes


def chunk_sizes(patch):
    """Bytes each chunk takes in the patch, chunk header included"""
    h = spatch.Header.unpack(patch)
    return [len(p) + h.chunk_header_size for _, _, p in spatch.iter_chunks(patch, h)]


def main():
    """Measure every built experiment"""
    ap = argparse.ArgumentParser()
    ap.add_argument("experiments", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("results", type=Path)
    ap.add_argument("--nm", default="arm-zephyr-eabi-nm")
    ap.add_argument("--objdump", default="arm-zephyr-eabi-objdump")
    a = ap.parse_args()
    exps = [dict(name="base", cls="control", base="base", mutations=[])] + json.loads(
        a.experiments.read_text()
    )
    rows = []
    for e in exps:
        new_p, old_p = (
            a.out / f"{e['name']}.bin",
            a.out / f"{e.get('base', 'base')}.bin",
        )
        if not new_p.exists():
            print("skip", e["name"], file=sys.stderr)
            continue
        old, new = old_p.read_bytes(), new_p.read_bytes()
        patch = spatch.create(old, new, size_width=8)
        oe, ne = old_p.with_suffix(".elf"), new_p.with_suffix(".elf")
        os_, ns_ = sections(a.objdump, oe), sections(a.objdump, ne)
        delta = {
            SECTION_NAMES.get(k, k): ns_[k]["size"] - os_[k]["size"]
            for k in ("text", "rodata", ZEPHYR_DATA, "bss")
        }
        pairs = shift_map(symbols(a.nm, oe), symbols(a.nm, ne))
        text_end = ns_["text"]["vma"] + ns_["text"]["size"]
        row = dict(
            name=e["name"],
            cls=e["cls"],
            base=e.get("base", "base"),
            pos=e.get("pos"),
            bytes=e.get("bytes"),
            new_size=len(new),
            patch=len(patch),
            section_delta=delta,
            rodata_shift=ns_["rodata"]["vma"] - os_["rodata"]["vma"],
            bss_shift=ns_["bss"]["vma"] - os_["bss"]["vma"],
            changed=classify(old, new, pairs, text_end) if e["name"] != "base" else {},
            chunks=chunk_sizes(patch),
            chunk_regions=dict(
                text=[ns_["text"]["vma"] - IMAGE_BASE, text_end - IMAGE_BASE],
                rodata=[
                    ns_["rodata"]["vma"] - IMAGE_BASE,
                    ns_["rodata"]["vma"] + ns_["rodata"]["size"] - IMAGE_BASE,
                ],
            ),
        )
        if e["name"] != "base":
            from relocate import residual

            row["relocated"], row["reloc_map"] = residual(
                a.out, e.get("base", "base"), e["name"], a.nm, a.objdump
            )
        rows.append(row)
        print(
            f"{row['name']:16} patch {row['patch']:7,} reloc {row.get('relocated')} delta {delta} changed {row['changed']}",
            flush=True,
        )
    text = json.dumps(rows, indent=1)
    text = re.sub(
        r"\[\s*(\d+(?:,\s*\d+)*)\s*\]",
        lambda m: "[" + re.sub(r"\s+", "", m.group(1)) + "]",
        text,
    )
    a.results.write_text(text + "\n")


if __name__ == "__main__":
    main()
