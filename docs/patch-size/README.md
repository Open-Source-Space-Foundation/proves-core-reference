# What drives SPatch size

Goal: know, before writing an update, how big its DeltaPatcher patch (SPatch) will be, and which levers make it smaller.

Method: one change per firmware variant, each built from the same tree and patched against its own base with `fprime-extras-spatch` defaults (lzss coder, 4 KB chunks, 8-byte size fields). The base is PROVES Electra's flight v2.0.2 image (david-cubesat `v2.0.2-david`, 716,808 B, F Prime + Zephyr 4.4.2 on RP2350, `-Os`). A cloud rebuild of that tag differs from the flight image only in the auth key and the MCUboot signature (3.2 KB patch, `flight_v202:base` in `data/sweep.json`), so the setup reproduces flight. 40 firmware variants built, plus 5 real changes measured earlier on the same base. KB here means 1,024 B.

## The answer

![Patch size by kind of update](update-classes.svg)

Patch size depends on whether addresses move, not on how much you change.

- **Nothing moves: 3-5 KB.** Changed constants, a same-length version string, or fixes that keep every function the same size. Most of this is the format floor (2.8 KB for an identical image).
- **Addresses move: 17-80 KB.** Any change in code size, or any new object placed before others. 8 B of new code costs 18-37 KB.
- **Everything changes: 100-700 KB.** A Kconfig switch, an optimization level, a toolchain or framework bump. At `-O2` the patch (708 KB) is bigger than the whole `-O2` image compressed with xz (372 KB). The flight full-image path writes the uploaded file to the slot as is and has no decoder, so that 372 KB is a reference, not an update path you can use today.

## Why a small change is expensive

![Changed bytes by position](position-changed-bytes.svg)

Adding code moves everything linked after it. The patch must then carry every reference that crosses the change:

- **Absolute addresses: about 26 KB of pointer bytes rewritten, no matter where.** `.rodata` sits right after `.text`, so any code growth moves all of `.rodata`. Every literal-pool pointer to a string or table, and every vtable entry, changes everywhere in the image.
- **PC-relative calls and branches.** Thumb-2 `BL`/`B.W` offsets change for each call that crosses the change. This grows with the number of crossing calls: 1.5 KB at the start of `.text`, 35 KB at 75 %.

![Patch bytes per chunk](chunk-heat.svg)

The heat strips show where the patch bytes land: in every chunk after the change, in the pointer tables at the start of `.rodata`, and, through literal pools, in chunks before the change too.

## Size barely matters, position does

![Patch size against size of change](size-sweep.svg)

From 8 B to 4 KB of new code in the same function, the patch stays between 37 and 49 KB with no trend: the bsdiff matcher's luck varies more than the change size does. Growth of 2-4 B can vanish into alignment padding, but neighbouring code still shifts, so even that cost 27 KB.

![Patch size by position](position-patch.svg)

The same 64 B cost 21 KB at the start of `.text` and 52 KB at 75 %.

RAM and constants follow the same rule. Zephyr links with `--sort-section=alignment` (`CONFIG_LINKER_SORT_BY_ALIGNMENT`), so placement depends on alignment:

| +64 B added as | Where the linker put it | Patch |
| --- | --- | --- |
| byte array in `.bss` | last in `.bss` | 3.2 KB |
| 8-aligned array in `.bss` | late in `.bss` | 5.0 KB |
| initialized array (`.data`) | `.data` image after `.rodata` | 6.4 KB |
| 8-aligned constant array | early in `.rodata` | 16.6 KB |

## Levers

![Levers on one change](tool-levers.svg)

All bars are the same change (+64 B of code at 50 % of `.text`).

| Lever | Patch | Needs | Status |
| --- | --- | --- | --- |
| Today's defaults | 45.7 KB | - | - |
| 8 KB chunks (`--chunk-bytes 8192`) | 42.4 KB (-7 %) | ground tool flag only; flight max is 8192 | measured; check on-board RAM and tick time first |
| 4-byte size fields | 45.0 KB | `FwSizeType` U32 on board | measured; not worth a framework change |
| Gap between `.text` and `.rodata` (`. = ALIGN(0x2000)` at the end of `.text`) | 33.2 KB (-27 %) | new link layout; 3.6 KB of flash; one-time 16.3 KB patch to adopt; holds only while total `.text` growth stays inside the 3.6 KB padding, then needs re-padding | measured |
| deflate per 4 KB chunk | 37.5 KB (-18 %) | new flight decoder | measured on the real op stream |
| LZMA per 8 KB chunk | 31.2 KB (-32 %) | new flight decoder | measured on the real op stream |
| One stream, no chunks (xz) | 19.4 KB (-58 %) | decoder that keeps state across chunks | reference only |
| Relocation-aware patcher | 4.7 KB with its 40 B shift map (-90 %) | flight pass that re-points shifted addresses from a shift map | modeled, not built |

Three findings drive this table:

1. **Chunk independence costs about 1.6x, on top of the coder.** Each chunk restarts its coder, so it re-learns the same "+64" pattern 176 times. With the coder held fixed, the op stream is 31.2 KB as LZMA in independent 8 KB chunks and 19.4 KB as one xz stream. The flight LZSS coder, with its 256 B window, adds the rest of the gap to 45.7 KB.
2. **A relocation-aware patcher removes the move cost.** `tools/patch-size/relocate.py` predicts the new image from the old one: it lays old bytes at their new addresses, adds the shift to every word that holds a moved address, and re-encodes every `BL`/`B.W`. The patch from that prediction is 3.7-4.7 KB for every code-growth variant at every size and position, plus a shift map of 24-48 B. It does not model `MOVW`/`MOVT` pairs or PC-relative literal loads, so those stay in the residual.
3. **The format floor is 2.8 KB.** An identical image still costs 176 chunk headers of 12 B plus a few op bytes per chunk. 8 KB chunks halve the per-chunk cost: a same-source rebuild drops from 3.1 KB to 1.7 KB.

Build habits that need no flight change:

- Keep fixes size-neutral where you can. #668 + #678 + a boot fix, padded to their old sizes, cost 4.7 KB; #668 + #678 alone, unpadded, cost 38.0 KB.
- Link new code after everything else. A real new component cost 80.5 KB mid-image and 45.9 KB when its code and constants were placed last.
- Give new static buffers 1-byte alignment, or expect them to move everything after their alignment class.
- Build releases from a clean, fully tagged tree. A `-dirty` version string and untagged submodule versions grew the patch for a pure rebuild from 3.2 KB to 10.6 KB (`recorded` in `data/sweep.json`; that image was not kept). A same-length version change costs 3.1 KB; one more character costs 3.7 KB.
- Never mix a Kconfig, toolchain or optimization change into a patch update.

## What to expect per kind of update

| Kind of update | Expect | Measured example |
| --- | --- | --- |
| Parameter default, constant value | 3-5 KB | VEML6031 ranging fix (#687): 3.2 KB (`recorded`) |
| Fix padded to keep function sizes | 4-5 KB | #668 + #678 + boot hold, padded: 4.7 KB |
| Fix that changes code size | 18-55 KB, by position | #668 + #678: 38.0 KB |
| New command in a component | about 50 KB | 1 command: 49.1 KB |
| New component | 45-80 KB, linked last vs mid-image | 2 commands, 3 events |
| New static buffer or table | 3-17 KB, by alignment | see the RAM table above |
| Kconfig switch | about 100 KB | `CONFIG_ASSERT=n`: 99.9 KB |
| Compiler, toolchain or framework bump | more than a compressed full image | `-O2`: 708 KB |

## Reproduce

Run `levers.py` in a separate clone made for this, checked out at a release tag. After each experiment it reverts every edit in that clone, its submodules and west projects, and it refuses to start if any of them has uncommitted changes, a file already marked `assume-unchanged`, or an extra tag on `HEAD`. Use one output directory per clone and commit: `levers.py` records both in `source.txt` there and refuses an output directory made from another. The clone needs a finished `make` (so `build-fprime-automatic-zephyr/` exists) with `fprime-util` and `arm-zephyr-eabi-nm` on `PATH`. The scripts need a Python environment with `fprime-extras-spatch` (`lib/fprime-extras/python`), `bsdiff4` 1.2.x and `matplotlib`.

```bash
git clone --recurse-submodules <this repo> /tmp/pcr-levers && cd /tmp/pcr-levers && git checkout <release tag> && make
cd -   # back to your own checkout for the scripts and docs
python3 tools/patch-size/levers.py /tmp/pcr-levers tools/patch-size/experiments.json /tmp/patch-size   # about 1 min per variant
python3 tools/patch-size/analyze.py tools/patch-size/experiments.json /tmp/patch-size docs/patch-size/data/results.json
python3 tools/patch-size/sweep.py /tmp/patch-size docs/patch-size/data/sweep.json base:rebuild base:code64_p50 base:code64_p03 base:cfg_noassert base:cfg_O2
python3 tools/patch-size/plot.py docs/patch-size/data/results.json docs/patch-size/data/sweep.json docs/patch-size
```

`sweep.py` merges the pairs it measures into the existing `sweep.json`, so the committed real-change rows survive a rerun.

`levers.py` marks edited files `assume-unchanged` so `git describe --dirty` keeps the base version string; without that, every variant carries a 6-byte longer version. It restores submodules and west projects after each build. Injection sites are found by symbol name in the base ELF, so the experiment file also works on other PCR-based trees with the same functions.

The real-change rows (`real_*` and `flight_v202:base` in `data/sweep.json`) come from images rebuilt in earlier Electra patch work, measured against the flight image with the same tool settings. `levers.py` does not rebuild them. The `recorded` entry holds two earlier sizes whose images were not kept.

Limits: one base image, one compiler (Zephyr SDK 1.0.1 GCC), one run per variant. Function alignment is not a lever at `-Os`: `-falign-functions=32` produced a byte-identical image.
