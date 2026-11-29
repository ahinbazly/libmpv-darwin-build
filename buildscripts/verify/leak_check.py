#!/usr/bin/env python3
"""Fail if any Mach-O under the given paths references a host/build path.

  leak_check.py --mode stage --allow-root <prefix-root> <paths...>
  leak_check.py --mode final <paths...>

stage: absolute paths under --allow-root are tolerated (pre-packaging install names),
       /usr/lib and /System/Library are allowed, everything else fails.
final: only @rpath/, @loader_path/, /usr/lib/, /System/Library/ are allowed.
Checked load commands: LC_ID_DYLIB, LC_LOAD_*DYLIB, LC_REEXPORT_DYLIB, LC_RPATH.
Additionally any '/opt/homebrew' byte string is a hard failure in both modes.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import macho  # noqa: E402

SYSTEM = ("/usr/lib/", "/System/Library/")
RELATIVE = ("@rpath/", "@loader_path/", "@executable_path/")
BANNED_STRINGS = (b"/opt/homebrew",)


def iter_files(paths):
    for root in paths:
        if os.path.isfile(root) and not os.path.islink(root):
            yield root
            continue
        for dp, _dn, fn in os.walk(root):
            for f in fn:
                p = os.path.join(dp, f)
                if not os.path.islink(p) and os.path.isfile(p):
                    yield p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["stage", "final"], required=True)
    ap.add_argument("--allow-root", default=None)
    ap.add_argument("paths", nargs="+")
    a = ap.parse_args()
    allow_root = os.path.realpath(a.allow_root) + "/" if a.allow_root else None

    def ok(path):
        if path.startswith(RELATIVE) or path.startswith(SYSTEM):
            return True
        if a.mode == "stage" and allow_root and os.path.realpath(path).startswith(allow_root):
            return True
        return False

    errors = []
    checked = 0
    for f in iter_files(a.paths):
        with open(f, "rb") as fh:
            data = fh.read()
        if not macho.is_macho(data):
            continue
        checked += 1
        for b in BANNED_STRINGS:
            if b in data:
                errors.append(f"{f}: contains string {b.decode()}")
        for s in macho.parse(data)["slices"]:
            refs = [("LC_ID_DYLIB", s["id"])] if s["id"] else []
            refs += [("LOAD", x) for x in s["loads"]] + [("LC_RPATH", x) for x in s["rpaths"]]
            for kind, ref in refs:
                if not ok(ref):
                    errors.append(f"{f} [{s['arch']}] {kind} {ref}")
    for e in errors:
        print("LEAK:", e, file=sys.stderr)
    print(f"leak-check ({a.mode}): {checked} Mach-O files, {len(errors)} problems", file=sys.stderr)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
