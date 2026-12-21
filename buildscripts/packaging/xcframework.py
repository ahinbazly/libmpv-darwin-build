#!/usr/bin/env python3
"""Port of nix/utils/xctoolchain/xcodebuild.swift (the 0.6.6-subx1 xcframework writer).

  xcframework.py -framework <path> [-framework <path>...] -output <out.xcframework>

Kept instead of `xcodebuild -create-xcframework` because Xcode writes
BinaryPath=<Name>.framework/Versions/A/<Name> for macOS frameworks, while the
published SubX artifacts carry <Name>.framework/<Name>.
"""

import os
import plistlib
import shutil
import subprocess
import sys


def parse_args(argv):
    frameworks, output = [], ""
    it = iter(argv)
    for arg in it:
        if arg == "-framework":
            frameworks.append(next(it))
        elif arg == "-output":
            output = next(it)
    if not frameworks or not output:
        sys.exit(__doc__)
    return frameworks, output


def binary_path(framework):
    name = os.path.basename(framework).replace(".framework", "")
    path = os.path.join(framework, name)
    while os.path.islink(path):
        path = os.path.join(os.path.dirname(path), os.readlink(path))
    if not os.path.exists(path):
        raise FileNotFoundError(f"The binary path does not exist: {path}")
    return path


def architectures(binary):
    archs = subprocess.check_output(["lipo", "-archs", binary], text=True).split()
    if not archs or not set(archs) <= {"arm64", "x86_64"}:
        raise ValueError(f"Unsupported architectures for {binary}: {archs}")
    return sorted(archs)


def platform_and_variant(binary, archs):
    modern = {
        "IOS": ("ios", None),
        "IOSSIMULATOR": ("ios", "simulator"),
        "MACOS": ("macos", None),
    }
    platforms = set()
    for arch in archs:
        out = subprocess.check_output(["vtool", "-arch", arch, "-show-build", binary], text=True)
        fields = [line.split() for line in out.splitlines()]
        commands = [f[1] for f in fields if len(f) == 2 and f[0] == "cmd"]
        tokens = [f[1] for f in fields if len(f) == 2 and f[0] == "platform"]
        if commands == ["LC_BUILD_VERSION"] and len(tokens) == 1 and tokens[0] in modern:
            platforms.add(modern[tokens[0]])
        elif commands == ["LC_VERSION_MIN_IPHONEOS"] and not tokens:
            platforms.add(("ios", "simulator" if arch == "x86_64" else None))
        elif commands == ["LC_VERSION_MIN_MACOSX"] and not tokens:
            platforms.add(("macos", None))
        else:
            raise ValueError(f"Unknown or ambiguous platform for {binary} ({arch}): {commands} {tokens}")
    if len(platforms) != 1:
        raise ValueError(f"Inconsistent platforms for {binary}: {platforms}")
    return platforms.pop()


def identifier(info):
    ident = f"{info['platform']}-{'_'.join(sorted(info['architectures']))}"
    return ident + (f"-{info['variant']}" if info["variant"] else "")


def chmod_tree(path, mode):
    os.chmod(path, mode)
    if os.path.isdir(path) and not os.path.islink(path):
        for item in os.listdir(path):
            chmod_tree(os.path.join(path, item), mode)


def main():
    framework_paths, output = parse_args(sys.argv[1:])
    infos = []
    for fw in framework_paths:
        fw = fw.rstrip("/")
        b = binary_path(fw)
        archs = architectures(b)
        platform, variant = platform_and_variant(b, archs)
        infos.append({"path": fw, "architectures": archs, "platform": platform, "variant": variant})

    identifiers = set()
    libraries = []
    for info in infos:
        ident = identifier(info)
        if ident in identifiers:
            raise ValueError(f"Duplicate library identifier: {ident}")
        identifiers.add(ident)
        fw_dir = os.path.basename(info["path"])
        lib = {
            "LibraryIdentifier": ident,
            "LibraryPath": fw_dir,
            "BinaryPath": f"{fw_dir}/{fw_dir.replace('.framework', '')}",
            "SupportedArchitectures": info["architectures"],
            "SupportedPlatform": info["platform"],
        }
        if info["variant"]:
            lib["SupportedPlatformVariant"] = info["variant"]
        libraries.append(lib)
    plist = {"AvailableLibraries": libraries, "CFBundlePackageType": "XFWK", "XCFrameworkFormatVersion": "1.0"}

    os.makedirs(output, exist_ok=True)
    for info in infos:
        target = os.path.join(output, identifier(info))
        os.makedirs(target, exist_ok=True)
        dest = os.path.join(target, os.path.basename(info["path"]))
        shutil.copytree(info["path"], dest, symlinks=True)
        chmod_tree(dest, 0o755)
    with open(os.path.join(output, "Info.plist"), "wb") as f:
        plistlib.dump(plist, f, fmt=plistlib.FMT_XML, sort_keys=True)


if __name__ == "__main__":
    main()
