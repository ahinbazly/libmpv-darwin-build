#!/usr/bin/env python3
"""Check Mach-O paths or normalize generated headers before compilation."""

import argparse
import os
import re
import sys
from pathlib import Path

import macho

SYSTEM = ("/usr/lib/", "/System/Library/")
RELATIVE = ("@rpath/", "@loader_path/", "@executable_path/")
ROOT = Path(__file__).resolve().parents[1]


def forbidden(data):
    # FFmpeg's runtime mkstemp format is not a temporary build path.
    data = data.replace(b"\0/tmp/%sXXXXXX\0", b"\0")
    paths = {"/opt/homebrew", "/usr/local", "/nix/store", "/Users/", "/home/",
             "/tmp/", "/var/tmp/", "/var/folders/", str(Path.home()), str(ROOT)}
    if os.getenv("TMPDIR"):
        paths.add(os.environ["TMPDIR"].rstrip("/") + "/")
    return sorted(p for p in paths if p != "/" and os.fsencode(p) in data)


def normalize_config(path):
    # Do not change the actual build, toolchain, or pkg-config search paths.
    header = path.read_text()
    pattern = r'^#define (?:FFMPEG_CONFIGURATION|CONFIGURATION|MPV_CONFDIR|(?:FFMPEG|AVCONV)_DATADIR) ".*"$'

    def replace(match):
        line = match[0]
        developer = os.environ.get("DEVELOPER_DIR", "/Applications/Xcode.app/Contents/Developer")
        line = line.replace(developer, "/Xcode/Contents/Developer").replace(str(ROOT), "/subx")
        if leaks := forbidden(line.encode()):
            raise ValueError(f"{path}: unexpected paths {leaks}")
        return line

    normalized, count = re.subn(pattern, replace, header, flags=re.M)
    if count != (3 if "FFMPEG_CONFIGURATION" in header else 2):
        raise ValueError(f"{path}: unexpected generated config layout")
    path.write_text(normalized)


def problems(data, allow_root=None):
    scan = bytearray(data)
    for s in macho.parse(data)["slices"]:
        for offset, ref in s["path_offsets"]:
            if ".." not in Path(ref).parts:
                if ref.startswith(SYSTEM + RELATIVE):
                    continue
                if (allow_root and os.path.isabs(ref) and ref.startswith(str(allow_root) + "/")
                        and Path(ref).resolve().is_relative_to(allow_root)):
                    # Mask this command's bytes only. Identical strings elsewhere must fail.
                    size = len(ref.encode())
                    scan[offset:offset + size] = bytes(size)
                    continue
            yield f"{s['arch']}: forbidden reference {ref}"
    for path in forbidden(scan):
        yield f"contains {path}"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--mode", choices=["stage", "final"])
    group.add_argument("--normalize-config", type=Path)
    ap.add_argument("--allow-root", type=Path, help="staging prefix only")
    ap.add_argument("paths", nargs="*", type=Path)
    a = ap.parse_args()
    if a.normalize_config:
        if a.paths or a.allow_root:
            ap.error("header normalization is separate from scanning")
        normalize_config(a.normalize_config)
        return 0
    root = a.allow_root.resolve() if a.allow_root else None
    if root and (a.mode != "stage" or not root.is_dir() or root in
                 (Path("/"), Path.home(), ROOT, Path("/private/tmp"), Path("/usr/local"), Path("/opt/homebrew"))):
        ap.error("expected a controlled staging prefix in stage mode only")
    if not a.paths or any(not p.exists() for p in a.paths):
        ap.error("supply existing scan paths")
    checked = errors = 0
    for path in a.paths:
        for f in path.rglob("*") if path.is_dir() else [path]:
            if f.is_symlink() or not f.is_file():
                continue
            with f.open("rb") as src:
                if not macho.is_macho(src.read(4)):
                    continue
                src.seek(0)
                checked += 1
                for problem in problems(src.read(), root):
                    print(f"LEAK: {f}: {problem}", file=sys.stderr)
                    errors += 1
    if a.mode == "final" and not checked:
        ap.error("no final Mach-O files")
    print(f"leak-check ({a.mode}): {checked} Mach-O files, {errors} problems", file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
