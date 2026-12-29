"""Validate the complete release, including byte parity between package formats."""
import hashlib
import json
from pathlib import Path
import plistlib
import stat
import tarfile
import zipfile

import leak_check
from contract import SYMBOLS
from upgrade import FRAMEWORKS, MATRIX, TARGET_MAJOR, manifest, require

VERSION = "0.42.subx.3.0"
SDK = f"subx-native-sdk_{VERSION}"
SLICES = ("ios-arm64", "iossimulator-arm64", "macos-arm64", "macos-amd64")
PODS = {os: f"libmpv-xcframeworks_{VERSION}_{os}-universal-video-default.tar.gz" for os in MATRIX}
RUNTIME = set(PODS.values()) | {f"{name}.xcframework.zip" for name in FRAMEWORKS}
FILES = RUNTIME | {"native-manifest.json", SDK + ".tar.gz"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hashes(out, files):
    return {name: digest((out / name).read_bytes()) for name in sorted(files)}


def checksums(out):
    return "".join(f"{sha}  {name}\n" for name, sha in hashes(out, FILES).items())


def verify_runtime(out):
    # Compare each regular file and link against the corresponding CocoaPods member.
    expected = {}
    entries = {}
    floors = {}
    for os, filename in PODS.items():
        manifest(out / filename)
        with tarfile.open(out / filename) as tar:
            for m in tar:
                if m.isdir():
                    continue
                key = m.name.split("/", 1)[1]
                fw, rel = key.split("/", 1)
                name = fw.removesuffix(".xcframework")
                require(name in FRAMEWORKS, key)
                if m.issym():
                    expected[key] = ("link", m.linkname)
                    continue
                data = tar.extractfile(m).read()
                if rel == "Info.plist":
                    libs = plistlib.loads(data)["AvailableLibraries"]
                    require(len(libs) == len(MATRIX[os]), key)
                    for lib in libs:
                        ident = lib["LibraryIdentifier"]
                        require(lib["SupportedArchitectures"] == MATRIX[os][ident][1] and
                                lib["SupportedPlatform"] == os and
                                lib.get("SupportedPlatformVariant") == ("simulator" if ident.endswith("simulator") else None)
                                and lib["LibraryPath"] == name + ".framework"
                                and lib["BinaryPath"] == f"{name}.framework/{name}", key)
                        entries.setdefault(fw, {})[ident] = lib
                    continue
                if not key.endswith("/Info.plist"):
                    require(key.endswith("/" + name), key)
                    require(not list(leak_check.problems(data)), f"leak in {key}")
                    slices = leak_check.macho.parse(data)["slices"]
                    platform, archs = MATRIX[os][rel.split("/")[0]]
                    require(sorted(s["arch"] for s in slices) == archs, key)
                    for s in slices:
                        require(s["platform"] == platform, key)
                        sl = platform.lower() + "-" + s["arch"].replace("x86_64", "amd64")
                        floors.setdefault(sl, {})[name] = s["minos"]
                        allowed = {f"@rpath/{n}.framework/{n}" for n in FRAMEWORKS}
                        require(s["id"] == f"@rpath/{name}.framework/{name}" and
                                all(ref in allowed or ref.startswith(leak_check.SYSTEM) for ref in s["loads"]), key)
                expected[key] = ("file", digest(data))
    require(set(floors) == set(SLICES) and all(set(v) == FRAMEWORKS for v in floors.values()), "slice inventory")
    for name in sorted(FRAMEWORKS):
        fw = name + ".xcframework"
        mac = f"{fw}/macos-arm64_x86_64/{name}.framework/"
        for path, target in [(name, "Versions/Current/" + name), ("Resources", "Versions/Current/Resources"),
                             ("Versions/Current", "A")]:
            require(expected.get(mac + path) == ("link", target), mac + path)
        with zipfile.ZipFile(out / (fw + ".zip")) as archive:
            require(len(archive.namelist()) == len(set(archive.namelist())), fw)
            info = plistlib.loads(archive.read(fw + "/Info.plist"))
            libs = info["AvailableLibraries"]
            require(info["CFBundlePackageType"] == "XFWK" and info["XCFrameworkFormatVersion"] == "1.0"
                    and len(libs) == len(entries[fw]) == 3
                    and {lib["LibraryIdentifier"]: lib for lib in libs} == entries[fw], fw)
            for item in archive.infolist():
                key = item.filename
                require(key.startswith(fw + "/") and ".." not in Path(key).parts, key)
                if item.is_dir() or key == fw + "/Info.plist":
                    continue
                data = archive.read(item)
                value = ("link", data.decode()) if stat.S_ISLNK(item.external_attr >> 16) else ("file", digest(data))
                require(expected.pop(key, None) == value, f"SwiftPM mismatch: {key}")
    require(not expected, f"missing SwiftPM files: {list(expected)[:3]}")
    return floors


def verify(out):
    require({p.name for p in out.glob("*.xcframework.zip")} == RUNTIME-set(PODS.values()), "ZIP inventory")
    for name in FILES - {"native-manifest.json"}:
        require(not list(leak_check.archive_problems(out / name)), f"host paths in {name}")
    require((out / "checksums.sha256").read_text() == checksums(out), "checksum mismatch")
    raw = (out / "native-manifest.json").read_bytes()
    meta = json.loads(raw)
    require(meta["version"] == VERSION and meta["abi"] == TARGET_MAJOR and meta["required_symbols"] == SYMBOLS
            and meta["sha256"] == hashes(out, RUNTIME) and meta["floors"] == verify_runtime(out), "manifest drift")
    files = {}
    with tarfile.open(out / (SDK + ".tar.gz")) as tar:
        for m in tar:
            require(m.name.startswith(SDK + "/") and ".." not in Path(m.name).parts and m.isfile(), m.name)
            key = m.name.split("/", 1)[1]
            data = tar.extractfile(m).read()
            require(key not in files and data and not leak_check.forbidden(data), f"bad SDK member {key}")
            files[key] = digest(data)
    require(files.pop("native-manifest.json") == digest(raw) and files == meta["sdk_files"], "SDK drift")
    require("LINKING.md" in files and "licenses/ffmpeg/COPYING.LGPLv3" in files, "missing notices")
    for sl in SLICES:
        for header in ["mpv/client.h", "mpv/render.h", "mpv/render_gl.h", "libavutil/avconfig.h",
                       "libavutil/ffversion.h", *[f"lib{n.lower()}/{n.lower()}.h" for n in TARGET_MAJOR]]:
            require(f"{sl}/include/{header}" in files, f"missing {sl} {header}")
    print("PASS 18 SwiftPM ZIPs, two CocoaPods tarballs, SDK, manifest and 22 checksums")


if __name__ == "__main__":
    verify(Path("out"))
