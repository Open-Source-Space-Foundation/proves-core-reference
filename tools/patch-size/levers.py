#!/usr/bin/env python3
"""Build firmware variants and measure SPatch size per lever.

usage: levers.py TREE EXPERIMENTS.json OUT_DIR [--only NAME ...]

TREE is a built PCR-style checkout (build-fprime-automatic-zephyr exists, fprime-util on PATH) at a
release tag. Use a clone made for this: after each experiment the harness reverts every edit in TREE,
its submodules and west projects. It refuses to start on a tree with uncommitted changes.
Each experiment mutates TREE, builds, saves NAME.bin/NAME.elf in OUT_DIR, then restores TREE.
Mutations:
  {"inject": SYMBOL, "code": C}        insert C after the opening brace of SYMBOL (located via the base ELF)
  {"append": FILE, "text": T}          append T to FILE (file-scope additions such as static buffers)
  {"replace": FILE, "old": A, "new": B}
  any mutation may add "reconf": true to force a fresh CMake generate (e.g. linker script edits)
  {"prj": LINE}                        append a Kconfig line to prj.conf
  {"cmake": TEXT}                      insert TEXT right after find_package(Zephyr ...) in CMakeLists.txt
  {"tag": NAME}                        move the version tag: HEAD is tagged NAME instead of BASE_TAG
Edited tracked files are marked assume-unchanged so `git describe --dirty` (the on-board version string)
stays identical to the base build; otherwise every variant would carry a 6-byte longer "-dirty" version.
An experiment may name "base": another experiment whose image is the patch's old image (default: base).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SUBMODULES = [
    "lib/fprime",
    "lib/fprime-extras",
    "lib/fprime-zephyr",
    "lib/zephyr-workspace/zephyr",
    "lib/RadioLib",
]
# west projects are separate git trees too; restore them like submodules
WEST_GLOBS = ["lib/zephyr-workspace/bootloader/*", "lib/zephyr-workspace/modules/*/*"]
BASE_TAG = os.environ.get(
    "BASE_TAG"
)  # release tag on HEAD; read from the tree when unset
base_tag_object = (
    ""  # what refs/tags/BASE_TAG points at, so a moved tag comes back unchanged
)
moved_tags: list[str] = []
ZEPHYR_PATCH = "patches/zephyr-veml6031-data-ready-timeout.patch"


def sh(cmd, cwd, **kw):
    """Run a shell command in cwd and return its stdout"""
    return subprocess.run(
        cmd, cwd=cwd, shell=True, check=True, text=True, capture_output=True, **kw
    ).stdout


def nested_repos(tree: Path) -> list[str]:
    """Submodules and west projects: separate git trees the experiments may edit"""
    west = [
        str(p.relative_to(tree))
        for g in WEST_GLOBS
        for p in tree.glob(g)
        if (p / ".git").exists()
    ]
    return [s for s in SUBMODULES if (tree / s / ".git").exists()] + west


def refuse_dirty(tree: Path):
    """Exit unless TREE and its nested repos are clean (the known Zephyr patch may be applied)"""
    hidden = [f[2:] for f in sh("git ls-files -v", tree).splitlines() if f[0].islower()]
    if hidden:
        sys.exit(
            "levers.py clears assume-unchanged flags; files already flagged: "
            + ", ".join(hidden[:10])
        )
    zephyr = "lib/zephyr-workspace/zephyr"
    expected = ""
    if (tree / ZEPHYR_PATCH).exists():
        expected = sh(f"git patch-id --stable < ../../../{ZEPHYR_PATCH}", tree / zephyr)
    dirty = [
        f"{line[3:]}"
        for line in sh(
            "git status --porcelain --ignore-submodules=all", tree
        ).splitlines()
    ]
    for repo in nested_repos(tree):
        status = sh("git status --porcelain", tree / repo).splitlines()
        applied = (
            sh("git diff | git patch-id --stable", tree / repo)
            if repo == zephyr
            else ""
        )
        if expected and applied.split()[:1] == expected.split()[:1]:
            status = [line for line in status if line.startswith("??")]
        dirty += [f"{repo}/{line[3:]}" for line in status]
    if dirty:
        sys.exit(
            "levers.py reverts every edit in TREE; refusing to run on uncommitted changes. "
            "Use a separate clone. Dirty: " + ", ".join(dirty[:10])
        )


def restore(tree: Path):
    """Return the tree, its submodules and west projects to the base build state"""
    for f in sh("git ls-files -v", tree).splitlines():
        if f.startswith("h "):
            sh(f"git update-index --no-assume-unchanged '{f[2:]}'", tree)
    while moved_tags:
        sh(f"git tag -d {moved_tags.pop()}", tree)
    sh(f"git update-ref refs/tags/{BASE_TAG} {base_tag_object}", tree)
    sh("git checkout -q -- . && git clean -fdq PROVESFlightControllerReference", tree)
    for s in nested_repos(tree):
        sh("git checkout -q -- . && git clean -fdq", tree / s)
    if (tree / ZEPHYR_PATCH).exists():
        sh(f"git apply ../../../{ZEPHYR_PATCH}", tree / "lib/zephyr-workspace/zephyr")


def symbol_sources(nm: str, elf: Path) -> dict:
    """Function name -> (source file, line) from the ELF debug info"""
    out = {}
    for line in sh(
        f"{nm} -C -l --defined-only {elf.resolve()}", elf.parent
    ).splitlines():
        m = re.match(r"^[0-9a-f]+ [tT] (.*)\t(/.*):(\d+)$", line)
        if m:
            out.setdefault(m.group(1), (m.group(2), int(m.group(3))))
    return out


def inject(syms, name, code):
    """Insert code right after the opening brace of function name"""
    hits = [k for k in syms if k == name or k.startswith(name + "(")]
    if not hits:
        sys.exit(f"symbol {name} not found")
    path, line = syms[hits[0]]
    src = Path(path).read_text().split("\n")
    i = line - 1
    while "{" not in src[i]:
        i += 1
    col = src[i].index("{") + 1
    src[i] = src[i][:col] + " " + code + " " + src[i][col:]
    Path(path).write_text("\n".join(src))


def mutate(tree: Path, syms, m):
    """Apply one mutation (see module docstring)"""
    if "inject" in m:
        inject(syms, m["inject"], m["code"])
    elif "append" in m:
        with open(tree / m["append"], "a") as f:
            f.write("\n" + m["text"] + "\n")
    elif "replace" in m:
        p = tree / m["replace"]
        s = p.read_text()
        assert m["old"] in s, m
        p.write_text(s.replace(m["old"], m["new"], 1))
    elif "prj" in m:
        with open(tree / "prj.conf", "a") as f:
            f.write("\n" + m["prj"] + "\n")
    elif "tag" in m:
        sh(f"git update-ref -d refs/tags/{BASE_TAG} && git tag {m['tag']}", tree)
        moved_tags.append(m["tag"])
    elif "cmake" in m:
        p = tree / "CMakeLists.txt"
        s = p.read_text()
        anchor = re.search(r"find_package\(Zephyr[^)]*\)\n", s)
        p.write_text(s[: anchor.end()] + m["cmake"] + "\n" + s[anchor.end() :])
    else:
        sys.exit(f"unknown mutation {m}")


def build(tree: Path, out: Path, name: str, log: Path):
    """Build the tree and save the signed image and ELF as out/name.*"""
    shutil.rmtree(tree / "build-fprime-automatic-zephyr/versions", ignore_errors=True)
    r = subprocess.run(
        "fprime-util build -j4",
        cwd=tree,
        shell=True,
        text=True,
        capture_output=True,
        check=False,
    )
    log.write_text(r.stdout + r.stderr)
    if r.returncode:
        raise RuntimeError(f"{name}: build failed, see {log}")
    shutil.copy(tree / "build-artifacts/zephyr.signed.bin", out / f"{name}.bin")
    shutil.copy(
        tree / "build-fprime-automatic-zephyr/zephyr/zephyr.elf", out / f"{name}.elf"
    )


def main():
    """Build every experiment that has no image yet"""
    ap = argparse.ArgumentParser()
    ap.add_argument("tree", type=Path)
    ap.add_argument("experiments", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--nm", default="arm-zephyr-eabi-nm")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    exps = json.loads(a.experiments.read_text())
    global BASE_TAG, base_tag_object
    tags = sh("git tag --points-at HEAD", a.tree).split()
    if not BASE_TAG and len(tags) != 1:
        sys.exit(f"HEAD has tags {tags}: check out one release tag or set BASE_TAG")
    exp_tags = {m["tag"] for e in exps for m in e["mutations"] if "tag" in m}
    if exp_tags & set(tags):
        sys.exit(
            f"HEAD carries experiment tag {exp_tags & set(tags)} from a killed run; delete it"
        )
    BASE_TAG = BASE_TAG or tags[0]
    if exp_tags and set(tags) - {BASE_TAG}:
        sys.exit(
            f"HEAD has tags besides {BASE_TAG}; git describe may pick them over a tag experiment"
        )
    base_tag_object = sh(f"git rev-parse refs/tags/{BASE_TAG}", a.tree).strip()
    refuse_dirty(a.tree)
    stamp = a.out / "source.txt"
    source = f"{a.tree.resolve()} {sh('git rev-parse HEAD', a.tree).strip()}\n"
    if stamp.exists() and stamp.read_text() != source:
        sys.exit(
            f"{a.out} holds builds of {stamp.read_text().strip()}; use a fresh output dir"
        )
    stamp.write_text(source)
    restore(a.tree)
    if not (a.out / "base.elf").exists():
        build(a.tree, a.out, "base", a.out / "base.log")
    syms = symbol_sources(a.nm, a.out / "base.elf")
    for e in exps:
        if a.only and e["name"] not in a.only:
            continue
        done = all((a.out / f"{e['name']}.{x}").exists() for x in ("bin", "elf"))
        if done and not a.only:
            continue
        reconf = False
        try:
            for m in e["mutations"]:
                mutate(a.tree, syms, m)
            for f in sh("git diff --name-only", a.tree).split():
                sh(f"git update-index --assume-unchanged '{f}'", a.tree)
            reconf = any(
                "prj" in m or "cmake" in m or m.get("reconf") for m in e["mutations"]
            )
            if reconf:
                shutil.rmtree(a.tree / "build-fprime-automatic-zephyr")
                sh("fprime-util generate --force", a.tree)
            build(a.tree, a.out, e["name"], a.out / f"{e['name']}.log")
            print(e["name"], "built", flush=True)
        finally:
            restore(a.tree)
            if reconf:
                shutil.rmtree(a.tree / "build-fprime-automatic-zephyr")
                sh("fprime-util generate --force", a.tree)


if __name__ == "__main__":
    main()
