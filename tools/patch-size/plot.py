#!/usr/bin/env python3
"""Draw the patch-size study charts (SVG) from analyze.py and sweep.py output.

usage: plot.py RESULTS.json SWEEP.json OUT_DIR
"""

import json
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "text.color": INK,
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "axes.edgecolor": GRID,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.axisbelow": True,
        "svg.fonttype": "none",
        "figure.dpi": 100,
    }
)
KB = 1024


def save(fig, out, name):
    """Write the figure as SVG (and PNG when $PNG is set)"""
    fig.tight_layout()
    fig.savefig(out / f"{name}.svg")
    if os.environ.get("PNG"):
        fig.savefig(out / f"{name}.png", dpi=110)
    plt.close(fig)


def label_bars(ax, bars, values, fmt="{:.1f} KB", horizontal=False):
    """Print each bar's value at its end"""
    for b, v in zip(bars, values):
        if horizontal:
            ax.text(
                b.get_width() * 1.04
                if ax.get_xscale() == "log"
                else b.get_width() + ax.get_xlim()[1] * 0.01,
                b.get_y() + b.get_height() / 2,
                fmt.format(v),
                va="center",
                fontsize=9,
                color=INK,
            )
        else:
            ax.text(
                b.get_x() + b.get_width() / 2,
                b.get_height(),
                fmt.format(v),
                ha="center",
                va="bottom",
                fontsize=9,
            )


def classes(rows, sweep, out):
    """Patch size per kind of update"""
    r = {x["name"]: x for x in rows}

    def real(pair):
        return sweep[pair]["lzss/4096/w8"]

    items = [
        ("Identical image (format floor)", r["base"]["patch"], "floor"),
        ("Rebuild, same source (new signature)", r["rebuild"]["patch"], "floor"),
        ("Version tag, same length", r["tag_same_len"]["patch"], "data"),
        (
            "+64 B byte array in RAM (linker puts it last)",
            r["bss64_p40"]["patch"],
            "data",
        ),
        ("Size-neutral fixes, 3 PRs (real)", real("real_v202:real_final3"), "data"),
        ("Version tag, one character longer", r["tag_plus1"]["patch"], "shift"),
        ("+64 B 8-aligned RAM (.bss)", r["bssa8_64_p40"]["patch"], "shift"),
        ("+64 B initialized RAM (.data)", r["data64_p40"]["patch"], "shift"),
        ("+64 B 8-aligned constants (.rodata)", r["rodataa8_64_p40"]["patch"], "shift"),
        ("+8 B code, start of image", r["code8_p03"]["patch"], "shift"),
        ("+8 B code, middle of image", r["code8_p50"]["patch"], "shift"),
        (
            "Two small driver/logic fixes, #668 + #678 (real)",
            real("real_v202:real_c668_678"),
            "shift",
        ),
        ("New component, linked at end (real)", real("real_v202:real_op_d"), "shift"),
        ("New command in a component (real)", real("real_v202:real_small1c"), "shift"),
        (
            "New component, linked mid-image (real)",
            real("real_v202:real_op_a"),
            "shift",
        ),
        ("Kconfig: CONFIG_ASSERT=n", r["cfg_noassert"]["patch"], "rebuild"),
        (
            "Whole new image, xz (no patch)",
            sweep["base:code64_p50"]["ref/new_image_xz"],
            "rebuild",
        ),
        ("Compiler -O2 instead of -Os", r["cfg_O2"]["patch"], "rebuild"),
    ]
    color = {"floor": INK2, "data": AQUA, "shift": BLUE, "rebuild": ORANGE}
    fig, ax = plt.subplots(figsize=(8.6, 6.8))
    ys = list(range(len(items)))[::-1]
    bars = ax.barh(
        ys,
        [v / KB for _, v, _ in items],
        color=[color[c] for *_, c in items],
        height=0.62,
    )
    ax.set_yticks(ys, [n for n, *_ in items])
    ax.set_xscale("log")
    ax.set_xlim(2, 3000)
    ax.set_xlabel("SPatch size, KB (log scale; lzss, 4 KB chunks)")
    label_bars(ax, bars, [v / KB for _, v, _ in items], horizontal=True)
    for x, t, ha in ((9.6, "1 segment ", "right"), (16.7, " 1 good pass", "left")):
        ax.axvline(x, color=INK2, lw=0.8, ls=(0, (3, 3)))
        ax.text(x, len(items) - 0.3, t, fontsize=8, color=INK2, ha=ha)
    from matplotlib.patches import Patch

    ax.legend(
        [Patch(color=color[k]) for k in ("floor", "data", "shift", "rebuild")],
        ["format floor", "nothing moves", "addresses move", "everything changes"],
        loc="upper right",
        frameon=False,
        fontsize=9,
    )
    ax.set_title(
        "Patch size by kind of update (Electra v2.0.2 base, 717 KB image)",
        loc="left",
        fontsize=11,
    )
    save(fig, out, "update-classes")


def position(rows, out):
    """Changed bytes and patch size against where the code grew"""
    r = sorted(
        [x for x in rows if x["cls"] == "code-grow-position"], key=lambda x: x["pos"]
    )
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    xs = [x["pos"] for x in r]
    keys = (
        ("pointer", "absolute addresses (literal pools, vtables)", BLUE),
        ("branch", "PC-relative calls/branches", ORANGE),
        ("other", "everything else", AQUA),
    )
    bottom = [0] * len(r)
    for k, lab, c in keys:
        v = [x["changed"].get(k, 0) / KB for x in r]
        ax.bar(
            xs,
            v,
            bottom=bottom,
            width=5,
            color=c,
            label=lab,
            edgecolor="white",
            linewidth=1,
        )
        bottom = [a + b for a, b in zip(bottom, v)]
    ax.set_xlabel("Where 64 B of code were added (% of .text from start)")
    ax.set_ylabel("Changed bytes in new image, KB")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.set_title(
        "A 64 B change rewrites 28-65 KB of the image: every reference that crosses it",
        loc="left",
        fontsize=11,
    )
    save(fig, out, "position-changed-bytes")

    fig, ax = plt.subplots(figsize=(8.6, 3.2))
    bars = ax.bar(
        xs, [x["patch"] / KB for x in r], width=5, color=BLUE, label="SPatch today"
    )
    label_bars(ax, bars, [x["patch"] / KB for x in r], "{:.0f}")
    bars2 = ax.bar(
        [x + 0 for x in xs],
        [x["relocated"] / KB for x in r],
        width=5,
        color=AQUA,
        label="relocation-aware (modeled)",
    )
    label_bars(ax, bars2, [x["relocated"] / KB for x in r], "{:.1f}")
    ax.set_xlabel("Where 64 B of code were added (% of .text from start)")
    ax.set_ylabel("Patch, KB")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.set_title(
        "Patch size follows position; a relocation-aware patcher would flatten it",
        loc="left",
        fontsize=11,
    )
    save(fig, out, "position-patch")


def size(rows, out):
    """Patch size against how much code grew"""
    r = sorted(
        [x for x in rows if x["cls"] == "code-grow-size" and x["pos"] == 50]
        + [x for x in rows if x["name"] == "code64_p50"],
        key=lambda x: x["section_delta"]["text"],
    )
    r = [
        x for x in r if x["section_delta"]["text"] > 0
    ]  # 2-4 B growths vanish into alignment padding
    fig, ax = plt.subplots(figsize=(8.6, 3.2))
    xs = [x["section_delta"]["text"] for x in r]
    ax.plot(
        xs,
        [x["patch"] / KB for x in r],
        color=BLUE,
        lw=2,
        marker="o",
        ms=7,
        label="SPatch today",
    )
    ax.plot(
        xs,
        [x["relocated"] / KB for x in r],
        color=AQUA,
        lw=2,
        marker="o",
        ms=7,
        label="relocation-aware (modeled)",
    )
    ax.set_xscale("log", base=2)
    ax.set_xticks(xs, [str(x) for x in xs])
    ax.set_ylim(0, None)
    ax.set_xlabel(".text growth at the middle of the image, bytes (log scale)")
    ax.set_ylabel("Patch, KB")
    ax.legend(frameon=False, fontsize=9, loc="center right")
    ax.set_title(
        "How much code you add barely matters; that anything moves does",
        loc="left",
        fontsize=11,
    )
    save(fig, out, "size-sweep")


def tool(sweep, rows, out):
    """All levers on one change"""
    s = sweep["base:code64_p50"]
    r = {x["name"]: x for x in rows}
    reloc = r["code64_p50"]
    items = [
        ("Today: lzss, 4 KB chunks, 8-byte sizes", s["lzss/4096/w8"], "today"),
        ("lzss, 512 B chunks", s["lzss/512/w8"], "format"),
        ("4-byte size fields", s["lzss/4096/w4"], "format"),
        ("8 KB chunks (flight max already)", s["lzss/8192/w8"], "format"),
        ("Text/rodata gap in the linker script", r["gap_code64_p50"]["patch"], "build"),
        ("deflate per 4 KB chunk", s["ref/deflate_per_chunk/4096"], "format"),
        ("LZMA per 8 KB chunk", s["ref/lzma_per_chunk/8192"], "format"),
        (
            "Op stream, xz, one stream (no chunks)",
            s["ref/opstream_xz_unchunked"],
            "format",
        ),
        ("bsdiff4 (bzip2), one stream", s["ref/bsdiff4_bz2"], "format"),
        (
            "Relocation-aware patcher (modeled)",
            reloc["relocated"] + reloc["reloc_map"],
            "model",
        ),
    ]
    color = {"today": INK2, "format": ORANGE, "build": BLUE, "model": AQUA}
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    ys = list(range(len(items)))[::-1]
    bars = ax.barh(
        ys,
        [v / KB for _, v, _ in items],
        color=[color[c] for *_, c in items],
        height=0.62,
    )
    ax.set_yticks(ys, [n for n, *_ in items])
    ax.set_xlim(0, max(v for _, v, _ in items) / KB * 1.15)
    label_bars(ax, bars, [v / KB for _, v, _ in items], horizontal=True)
    from matplotlib.patches import Patch

    ax.legend(
        [Patch(color=color[k]) for k in ("format", "build", "model")],
        ["patch format or coder", "image layout", "modeled, not built"],
        loc="lower right",
        frameon=False,
        fontsize=9,
    )
    ax.set_xlabel("Patch for +64 B of code mid-image, KB")
    ax.set_title(
        "Levers on one change: +64 B of code at 50 % of .text", loc="left", fontsize=11
    )
    save(fig, out, "tool-levers")


def heat(rows, out):
    """Patch bytes per chunk across the image"""
    r = {x["name"]: x for x in rows}
    names = [
        ("code64_p03", "+64 B code at 3 %"),
        ("code64_p50", "+64 B code at 50 %"),
        ("gap_code64_p50", "+64 B code at 50 %, text/rodata gap"),
        ("rodataa8_64_p40", "+64 B constants (.rodata)"),
    ]
    fig, axs = plt.subplots(len(names), 1, figsize=(8.6, 5.2), sharex=True)
    for ax, (n, lab) in zip(axs, names):
        x = r[n]
        c = x["chunks"]
        ax.bar(
            [i * 4 for i in range(len(c))],
            c,
            width=4,
            color=BLUE,
            align="edge",
            linewidth=0,
        )
        t0, t1 = [v / KB for v in x["chunk_regions"]["text"]]
        r0, r1 = [v / KB for v in x["chunk_regions"]["rodata"]]
        ax.axvspan(r0, r1, color=YELLOW, alpha=0.15, lw=0)
        ax.set_ylim(0, 800)
        ax.set_yticks([0, 400, 800])
        ax.text(2, 640, f"{lab}: {x['patch'] / KB:.1f} KB", fontsize=9)
        ax.grid(axis="x", visible=False)
    axs[-1].set_xlabel("Offset in image, KB (shaded: .rodata)")
    axs[len(axs) // 2].set_ylabel("Patch bytes per 4 KB chunk")
    axs[0].set_title(
        "Where the patch bytes go: every chunk after the change, plus all of .rodata",
        loc="left",
        fontsize=11,
    )
    save(fig, out, "chunk-heat")


def main():
    """Draw every chart"""
    rows = json.loads(Path(sys.argv[1]).read_text())
    sweep = json.loads(Path(sys.argv[2]).read_text())
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    classes(rows, sweep, out)
    position(rows, out)
    size(rows, out)
    tool(sweep, rows, out)
    heat(rows, out)


if __name__ == "__main__":
    main()
