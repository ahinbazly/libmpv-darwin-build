"""Combine already packaged slices and create the separate development SDK."""
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "verify"))
from artifacts import (FRAMEWORKS, PODS, RUNTIME, SDK, SLICES, SYMBOLS, TARGET_MAJOR,
                       VERSION, checksums, digest, hashes, require, verify, verify_runtime)
from upgrade import unpack

NOTICES = {
    "ffmpeg": "COPYING.LGPLv3 LICENSE.md", "mpv": "LICENSE.LGPL", "dav1d": "COPYING",
    "libplacebo": "LICENSE", "mbedtls": "subprojects/mbedtls/LICENSE", "libass": "COPYING",
    "libxml2": "Copyright", "freetype": "LICENSE.TXT docs/FTL.TXT", "fribidi": "COPYING",
    "harfbuzz": "COPYING", "libpng": "LICENSE", "uchardet": "subprojects/uchardet/COPYING",
    "brotli": "LICENSE", "zstd": "LICENSE",
}


def swift(out, work):
    ios, mac = [unpack(out / PODS[key], work) for key in ("ios", "macos")]
    for name in sorted(FRAMEWORKS):
        fw = name + ".xcframework"
        plist = ios / fw / "Info.plist"
        info = plistlib.loads(plist.read_bytes())
        other = plistlib.loads((mac / fw / "Info.plist").read_bytes())
        info["AvailableLibraries"].extend(other["AvailableLibraries"])
        plist.write_bytes(plistlib.dumps(info))
        folder = mac / fw / "macos-arm64_x86_64"
        folder.rename(ios / fw / folder.name)
        archive = work / (fw + ".zip")
        subprocess.run(["zip", "-qry", archive, fw], cwd=ios, check=True)
        archive.replace(out / archive.name)


def sources():
    script = """source include/depinfo.sh
    for key in ${!sha256_@}; do
        name=${key#sha256_}
        v=v_$name sha=sha_$name url=url_$name
        echo "$name|${!v}|${!sha}|${!url}|${!key}"
    done"""
    result = {}
    for row in subprocess.check_output(["bash", "-ec", script], text=True).splitlines():
        name, version, commit, url, sha = row.split("|")
        result[name] = dict(version=version, commit=commit or None, source=url, sha256=sha)
    require(set(NOTICES) <= result.keys(), "missing source lock")
    return result


def sdk(out, root, floors):
    for sl in SLICES:
        dest = root / sl / "include"
        for lib in TARGET_MAJOR:
            folder = "lib" + lib.lower()
            shutil.copytree(Path("prefix") / sl / "ffmpeg/include" / folder, dest / folder)
        shutil.copytree(Path("prefix") / sl / "mpv/include/mpv", dest / "mpv")
        require('"n9.1"' in (dest / "libavutil/ffversion.h").read_text(), f"{sl} wrong FFmpeg revision")
    for name, paths in NOTICES.items():
        folder = root / "licenses" / name
        folder.mkdir(parents=True)
        for path in paths.split():
            shutil.copyfile(Path("deps/src") / name / path, folder / Path(path).name)
    shutil.copyfile("packaging/LINKING.md", root / "LINKING.md")
    metadata = dict(version=VERSION, abi=TARGET_MAJOR, client_api="2.6", sources=sources(),
                    revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                    patches={str(p): digest(p.read_bytes()) for p in Path("patches").rglob("*.patch")},
                    ffmpeg_license="LGPL version 3 or later", floors=floors, required_symbols=SYMBOLS,
                    sha256=hashes(out, RUNTIME),
                    sdk_files={str(p.relative_to(root)): digest(p.read_bytes()) for p in root.rglob("*") if p.is_file()})
    raw = json.dumps(metadata, sort_keys=True, indent=2) + "\n"
    (out / "native-manifest.json").write_text(raw)
    (root / "native-manifest.json").write_text(raw)
    with tarfile.open(out / (SDK + ".tar.gz"), "w:gz") as tar:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                tar.add(path, str(path.relative_to(root.parent)), recursive=False)


if __name__ == "__main__":
    out = Path("out").resolve()
    with tempfile.TemporaryDirectory(dir=out / "work") as tmp:
        work = Path(tmp)
        swift(out, work)
        sdk(out, work / SDK, verify_runtime(out))
        (out / "checksums.sha256").write_text(checksums(out))
        verify(out)
