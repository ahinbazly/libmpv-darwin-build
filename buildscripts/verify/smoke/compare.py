"""Compile and compare host smoke probes using each release's own headers."""

import argparse
import difflib
import hashlib
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from subx2_components import check_runtime, LIST_LINE_RE
from artifacts import SDK, verify
from upgrade import FRAMEWORKS, BASE_SHA, manifest

ARCH = platform.machine()
SLICE = "macos-" + {"arm64": "arm64", "x86_64": "amd64"}[ARCH]


def baseline_headers(dest):
    # --clean replaces the old prefix. Use the verified 0.41/7.1 archives and
    # recreate FFmpeg's two public avconfig.h defines from the captured slice.
    for archive, digest, dirs in [
        ("mpv-v0.41.0-110", "32be3dc8bbf938c71c674375670b88fa9d0ae098f618672615cb8af9275e3568",
         {"include/mpv": "mpv"}),
        ("ffmpeg-n7.1.3", "1fa39b5a6ae9ac02c2cf280ec5cc8321a0dd0b9ab34b6c73133cafccaf5dfa79",
         {d: d for d in "libavcodec libavformat libavfilter libavutil libswscale libswresample".split()}),
    ]:
        path = Path("deps/cache") / (archive + ".archive")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            sys.exit(f"invalid baseline header archive {path}")
        with tarfile.open(path) as src:
            for member in src:
                parts = Path(member.name).parts
                if member.isfile() and "/".join(parts[1:-1]) in dirs and member.name.endswith(".h"):
                    folder = dest / dirs["/".join(parts[1:-1])]
                    folder.mkdir(exist_ok=True)
                    (folder / parts[-1]).write_bytes(src.extractfile(member).read())
    cfg = (Path("deps/baseline") / SLICE / "config.h").read_text()
    macros = re.findall(r"^#define (HAVE_(?:BIGENDIAN|FAST_UNALIGNED)) ([01])$", cfg, re.M)
    if len(macros) != 2:
        sys.exit("missing avconfig baseline")
    (dest / "libavutil/avconfig.h").write_text("".join(f"#define AV_{k} {v}\n" for k, v in macros))
    return [dest]


def check_images(directory, work, expected):
    images = set()
    for line in (directory / "dyld.txt").read_text().splitlines():
        match = re.match(r"^dyld(?:\[\d+\])?: (?:<[^>]+> )?(/.*)$", line)
        if match:
            path = Path(match[1]).resolve()
            if not str(path).startswith(("/usr/lib/", "/System/Library/")) and path != work / "mpv_smoke":
                images.add(path)
    (directory / "loaded-frameworks.txt").write_text("".join(f"{p}\n" for p in sorted(images)))
    if images != expected or len(images) != 18:
        sys.exit(f"dyld missing={expected-images} foreign={images-expected}")


def run_one(directory, archive, candidate, timeout):
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        work = Path(temp).resolve()
        manifest(archive)
        with tarfile.open(archive) as src:
            src.extractall(work, filter="data")
        fw, = work.iterdir()
        if {p.name for p in fw.iterdir()} != {f"{n}.xcframework" for n in FRAMEWORKS}:
            sys.exit("expected exactly 18 xcframeworks")
        if candidate:
            verify(archive.parent)
            with tarfile.open(archive.parent / (SDK + ".tar.gz")) as src:
                src.extractall(work, filter="data")
            headers = [work / SDK / SLICE / "include"]
        else:
            headers = baseline_headers(work)
        exe = work / "mpv_smoke"
        cmd = ["xcrun", "clang", "-arch", ARCH, "-Wall", "-Werror", "verify/smoke/mpv_smoke.c", "-o", exe]
        cmd.extend(f"-I{p}" for p in headers)
        expected = set()
        for name in sorted(FRAMEWORKS):
            root = fw / f"{name}.xcframework/macos-arm64_x86_64"
            expected.add(root / f"{name}.framework/Versions/A/{name}")
            cmd.extend(["-F", root, f"-Wl,-rpath,{root}"])
            if name in ("Mpv", "Avcodec", "Avformat", "Avfilter", "Avutil", "Swscale", "Swresample"):
                cmd.extend(["-framework", name])
        subprocess.run(cmd, check=True)
        with (directory / "output.txt").open("w") as out, (directory / "dyld.txt").open("w") as err:
            try:
                proc = subprocess.run([exe, work] + (["--upgrade"] if candidate else ["--baseline"]),
                                      env={**os.environ, "DYLD_PRINT_LIBRARIES": "1"},
                                      stdout=out, stderr=err, timeout=timeout)
            except subprocess.TimeoutExpired:
                sys.exit(f"{directory}: timeout after {timeout}s")
        if proc.returncode < 0:
            sys.exit(f"{directory}: signal {-proc.returncode}")
        if proc.returncode:
            sys.exit(f"{directory}: exit {proc.returncode}")
        check_images(directory, work, expected)
        if candidate:
            probe = work / "network"
            cmd[cmd.index(exe)] = probe
            cmd[cmd.index("verify/smoke/mpv_smoke.c")] = "verify/smoke/network.c"
            subprocess.run(cmd, check=True)
            subprocess.run([sys.executable, Path(__file__).with_name("network.py").resolve(), probe],
                           check=True, cwd=work, timeout=120)
    output = (directory / "output.txt").read_text().splitlines(keepends=True)
    if not output or output[-1].strip() != "result: PASS (0 failures)":
        sys.exit(f"{directory}: missing successful completion")
    print(f"{directory}: {output[0].strip()}, 18 packaged frameworks, 0 foreign images")
    return output


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline", type=Path)
    ap.add_argument("new", type=Path)
    ap.add_argument("out", type=Path, nargs="?", default=Path("out/smoke"))
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--upgrade", action="store_true")
    mode.add_argument("--allow-list-additions", action="store_true")
    ap.add_argument("--timeout", type=int, default=30)
    a = ap.parse_intermixed_args()
    if a.upgrade and hashlib.sha256(a.baseline.read_bytes()).hexdigest() != BASE_SHA["macos"]:
        sys.exit("wrong macOS baseline")
    before = run_one(a.out / "baseline", a.baseline, False, a.timeout)
    after = run_one(a.out / "new", a.new, a.upgrade, a.timeout)
    (a.out / "ab.diff").write_text("".join(difflib.unified_diff(before, after, "baseline", "candidate")))
    if a.upgrade:
        try:
            check_runtime(a.out / "baseline/output.txt", a.out / "new/output.txt")
        except ValueError as exc:
            sys.exit(f"runtime parity failed: {exc}")
        if "ffmpeg-version: n9.1\n" not in after or not re.search(r"^mpv-version: mpv v0\.42\.\d+", "".join(after), re.M):
            sys.exit("wrong upgrade versions")

    def comparable(lines):
        for line in lines:
            if (a.upgrade or a.allow_list_additions) and LIST_LINE_RE.match(line):
                continue
            if a.upgrade and line.startswith(("client-api-version:", "mpv-version:", "ffmpeg-version:", "libass-version:", "registered ")):
                continue
            yield line

    if list(comparable(before)) != list(comparable(after)):
        sys.exit(f"unexpected smoke differences, see {a.out}/ab.diff")
    print("A/B smoke PASS")


if __name__ == "__main__":
    main()
