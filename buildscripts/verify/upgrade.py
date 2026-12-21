"""Upgrade-specific checks against the published Darwin 0.6.6-subx2 archives."""

import gzip
import hashlib
from pathlib import Path
import plistlib
import re
import shlex
import subprocess
import tarfile
import tempfile
from collections import Counter

import leak_check
import macho
from subx2_components import selectors, NEW_FLAGS

FRAMEWORKS = set("Ass Avcodec Avfilter Avformat Avutil Dav1d Freetype Fribidi Harfbuzz "
                 "Mbedcrypto Mbedtls Mbedx509 Mpv Png16 Swresample Swscale Uchardet Xml2".split())
BASE_SHA = {
    "ios": "534eebd29f4500a3a78da36d7b1b3a15aaa02eaf7f96487cd0a02ab2918dc97b",
    "macos": "40ff78d81a8fe0766539150e553a0dffb23de5e71ab2697477e05d93788b4073",
}
MAJOR = {"Avcodec": 60, "Avformat": 60, "Avutil": 58, "Swscale": 7, "Swresample": 4, "Avfilter": 9}
SIM = "ios-arm64-simulator"
OLD_SIM = "ios-arm64_x86_64-simulator"
MATRIX = {
    "ios": {"ios-arm64": ("IOS", ["arm64"]), SIM: ("IOSSIMULATOR", ["arm64"])},
    "macos": {"macos-arm64_x86_64": ("MACOS", ["arm64", "x86_64"])},
}
OBSOLETE = set("mpv_detach_destroy mpv_suspend mpv_resume mpv_get_sub_api".split())
SWIFT = set("mpv_render_context_create mpv_render_context_set_update_callback mpv_render_context_render "
            "mpv_render_context_free mpv_get_property mpv_free_node_contents mpv_error_string".split())
GL = {"pl_opengl_" + n for n in "create create_swapchain default_params destroy get swapchain_update_fb unwrap wrap".split()}
GPU = re.compile(r"(?i:moltenvk|shaderc|glslang|libvulkan|vulkan\.framework)|_vk[A-Z]")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def exports(root):
    binding = root / "third_party/media_kit/lib/generated/libmpv/bindings.dart"
    dart = set(re.findall(r"'(mpv_\w+)'", binding.read_text()))
    require(len(dart) == 47 and OBSOLETE <= dart and "mpv_client_api_version" in dart, "Dart manifest drift")
    obsolete = re.compile(r"\b(?:" + "|".join(OBSOLETE) + r")\b")
    swift = set()
    for sub in ("lib", "ios/Runner", "macos/Runner", "third_party/media_kit/lib", "third_party/media_kit_video"):
        folder = root / sub
        require(folder.is_dir(), f"missing client source {folder}")
        for path in folder.rglob("*"):
            if path == binding or path.suffix not in (".dart", ".swift") or not path.is_file():
                continue
            text = path.read_text()
            require(not obsolete.search(text), f"obsolete mpv reference in {path}")
            if path.suffix == ".swift":
                swift.update(re.findall(r"\b(mpv_\w+)\s*\(", text))
    require(SWIFT <= swift, f"missing Swift callers {SWIFT-swift}")
    # Struct constructors in Swift are not exported functions.
    constructors = {"mpv_render_param", "mpv_opengl_init_params", "mpv_opengl_fbo", "mpv_node"}
    return {"_" + name for name in (dart - OBSOLETE) | (swift - constructors) | GL}


def manifest(path):
    # Consume the gzip trailer too. Validate before extraction or Makefile replay.
    with gzip.open(path) as src:
        while src.read(1024 * 1024):
            pass
    items = {}
    top = path.name.removesuffix(".tar.gz")
    with tarfile.open(path, "r:gz") as tar:
        for m in tar:
            parts = m.name.split("/")
            require(parts[0] == top and not {"", ".", ".."}.intersection(parts), f"unsafe entry {m.name}")
            name = "/".join(parts[1:])
            require(name not in items and not any("xattr" in k.lower() or k.startswith("LIBARCHIVE")
                                                  for k in m.pax_headers), f"duplicate or xattr {name}")
            require((m.isdir() and m.mode == 0o755) or (m.isreg() and m.mode == 0o644) or m.issym(),
                    f"bad type/mode {name} {oct(m.mode)}")
            require(not m.issym() or (not m.linkname.startswith("/") and ".." not in Path(m.linkname).parts),
                    f"unsafe link {name}")
            items[name] = (m.type, m.mode, m.linkname)
    return items


def unpack(path, dest):
    with tarfile.open(path, "r:gz") as tar:
        tar.extractall(dest, filter="data")
    return dest / path.name.removesuffix(".tar.gz")


def tool(*args):
    return subprocess.check_output(args, text=True)


def version(value):
    parts = tuple(map(int, value.split(".")))
    return parts + (0,) * (3 - len(parts))


def check_commands(path, s, platform, candidate):
    arch = s["arch"]
    tag = f"{path.name}/{platform}/{arch}"
    lines = tool("otool", "-arch", arch, "-L", path).splitlines()[1:]
    external = []
    for line in lines:
        m = re.fullmatch(r"\s+(.+?) \(compatibility version ([\d.]+), current version ([\d.]+)(?:, [^)]*)?\)", line)
        require(m, f"{tag} unparsed otool row {line}")
        external.append((m[1], version(m[2]), version(m[3])))
    parsed = [(d["path"], version(d["compatibility"]), version(d["current"])) for d in s["dylibs"]]
    require(parsed == external, f"{tag} otool version mismatch")
    middle = "Versions/A/" if platform == "MACOS" and not candidate else ""
    ids = {f"@rpath/{n}.framework/{middle}{n}": n for n in FRAMEWORKS}
    require(len(s["loads"]) == len(set(s["loads"])) and s["id"] not in s["loads"], f"{tag} duplicate load")
    require(s["filetype"] == 6 and ids.get(s["id"]) == path.name, f"{tag} bad id {s['id']}")
    deps = set()
    for ref, compat, current in parsed:
        if ref.startswith(leak_check.SYSTEM):
            continue
        require(ref in ids, f"{tag} foreign dependency {ref}")
        name = ids[ref]
        if name in MAJOR:
            require(compat[0] == MAJOR[name] + int(candidate), f"{tag} {ref} compat={compat} current={current}")
        if ref != s["id"]:
            deps.add(name)
    return deps


def floor(path, s, platform):
    text = tool("vtool", "-arch", s["arch"], "-show-build", path)
    fields = [line.split() for line in text.splitlines()]
    for key, expected in (("cmd", "LC_BUILD_VERSION"), ("platform", platform), ("minos", s["minos"])):
        require([f[1] for f in fields if len(f) == 2 and f[0] == key] == [expected], f"{path} {key}: {text}")
    v = version(s["minos"])
    require(s["platform"] == platform and
            (v == (12, 0, 0) if platform == "MACOS" else (15, 0, 0) <= v <= (15, 5, 0)),
            f"{path} wrong platform/floor {platform} {v}")


def check_symbols(path, s, required, build, sl):
    arch = s["arch"]
    defined = set(tool("nm", "-arch", arch, "-gUj", path).split())
    require(required <= defined, f"{sl} missing exports {sorted(required-defined)}")
    undefined = tool("nm", "-arch", arch, "-uj", path)
    symbols = tool("nm", "-arch", arch, "-aj", path)
    commands = tool("otool", "-arch", arch, "-l", path)
    link = tool("ninja", "-C", build / sl / "mpv", "-t", "commands", "libmpv.2.dylib").splitlines()[-1]
    require(f"/{sl}/libplacebo/lib/libplacebo.a" in link and "-o libmpv.2.dylib" in link,
            f"{sl} missing static link evidence")
    for label, text in (("symbols", symbols), ("undefined", undefined), ("load commands", commands), ("link", link)):
        if bad := GPU.search(text):
            raise ValueError(f"{sl} forbidden {label}: {bad[0]}")
    require("dynamic_lookup" not in link and "dynamically looked up" not in
            tool("nm", "-arch", arch, "-um", path), f"{sl} unresolved dynamic lookup")
    linked = shlex.split(link)
    libs = {arg for arg in linked if arg.startswith("-l")}
    require(libs <= {"-lm", "-ldl", "-lc++", "-liconv", "-lz"}, f"{sl} unexpected libraries {libs}")
    dynamic = {Path(arg).name for arg in linked if arg.endswith(".dylib")}
    expected = {"libmpv.2.dylib", "libass.dylib", "libuchardet.dylib"}
    expected.update(f"lib{name.lower()}.dylib" for name in MAJOR)
    require(dynamic == expected, f"{sl} unexpected linker inputs {dynamic ^ expected}")
    frameworks = set(re.findall(r"-(?:weak_)?framework\s+(\w+)", link))
    allowed = {"Foundation", "CoreVideo", "AudioToolbox"}
    allowed |= ({"Cocoa", "IOKit", "QuartzCore", "CoreFoundation", "CoreAudio", "AudioUnit", "OpenGL",
                 "AppKit", "CoreGraphics", "IOSurface"} if sl.startswith("macos") else {"AVFAudio", "OpenGLES"})
    require(frameworks <= allowed, f"{sl} extra linker frameworks {frameworks-allowed}")


def config(data, pattern):
    values = {v.rstrip(b"\n") for v in re.findall(pattern + rb"[^\0]+", data)}
    require(len(values) == 1, f"expected one configuration for {pattern}, got {len(values)}")
    return next(iter(values)).decode()


def mpv_options(sl):
    ios = sl.startswith("ios")
    options = """-Dauto_features=disabled -Ddefault_library=shared -Db_lundef=true -Dgpl=false -Dcplayer=false
        -Dlibmpv=true -Dbuild-date=true -Dtests=false -Dfuzzers=false -Dlua=disabled -Diconv=enabled
        -Duchardet=enabled -Dzlib=enabled -Dgl=enabled -Dplain-gl=enabled -Dvulkan=disabled
        -Dlcms2=disabled -Davfoundation=disabled -Dvideotoolbox-pl=disabled -Dswift-build=disabled""".split()
    for feature in ("audiounit", "ios-gl", "coreaudio", "cocoa", "gl-cocoa", "videotoolbox-gl"):
        on = ios == (feature in ("audiounit", "ios-gl"))
        options.append(f"-D{feature}=" + ("enabled" if on else "disabled"))
    return options + [f"-Dprefix=/subx/prefix/{sl}/mpv", "-Dwrap_mode=nodownload",
                      f"--cross-file=/subx/build/{sl}/cross-file.ini", "--native-file=/subx/build/native-file.ini"]


def check_strings(name, sl, old, new):
    if name == "Mpv":
        before = config(old, rb"-Dgpl=false -Dcplayer=false")
        require(b"mpv 0.36.0\0" in old and "-Dlibmpv=true" in before, f"{sl} baseline mpv")
        if new is not None:
            after = config(new, rb"-Dauto_features=disabled -Ddefault_library=shared")
            require(b"mpv v0.41.0-110-g32a164cc0\0" in new and b"Jan  1 1980 00:00:00" in new,
                    f"{sl} mpv version/date")
            require(shlex.split(after) == mpv_options(sl), f"{sl} mpv options {after}")
            return {"baseline": re.sub(r"/Users/[^ ']+/buildscripts/", "/subx/", before), "candidate": after}
    if name not in MAJOR:
        return
    for data, ver in ((old, b"6.0"), (new, b"n7.1.3")):
        if data is None:
            continue
        # swscale embeds its configure and license strings but no FFmpeg version string.
        if name != "Swscale":
            require(b"FFmpeg version " + ver + b"\0" in data, f"{sl} {name} FFmpeg version")
        require(f"lib{name.lower()} license: LGPL version 3 or later".encode() in data, f"{sl} {name} license")
    pattern = rb"--disable-autodetect --disable-all"
    line = config(old, pattern)
    line = re.sub(r"/Users/[^ ']+/buildscripts/", "/subx/", line).replace("/Applications/Xcode.app/", "/Xcode/")
    before = shlex.split(line)
    require(set(before) & selectors() == selectors() - NEW_FLAGS, f"{sl} baseline selectors")
    if new is None:
        return
    expected = []
    for flag in before:
        flag = re.sub(r"(-m\w+-version-min=)[\d.]+", lambda m: m[1] + ("15.0" if sl.startswith("ios") else "12.0"), flag)
        if flag.startswith(("--host-cc=", "--host-ld=")):
            flag = flag.split("=")[0] + "=/usr/bin/cc"
        if flag.startswith("--extra-"):
            flag += " -Wl,-oso_prefix,/subx/" if flag.startswith("--extra-ldflags=") else " -ffile-prefix-map=/subx=/subx"
        expected.append(flag)
    after = shlex.split(config(new, pattern))
    delta = NEW_FLAGS | {"--enable-bsf=av1_frame_split"}
    require([x for x in after if x not in delta] == expected and Counter(after) == Counter(expected + sorted(delta)),
            f"{sl} {name} FFmpeg delta -{Counter(expected)-Counter(after)} +{Counter(after)-Counter(expected)}")


def slices(path, archs, candidate):
    data = path.read_bytes()
    if candidate:
        errors = list(leak_check.problems(data))
        require(not errors and b"iossimulator-amd64" not in data, f"{path} leaks {errors}")
    result = {}
    for s in macho.parse(data)["slices"]:
        arch = s["arch"]
        require(arch not in result, f"duplicate {arch} in {path}")
        result[arch] = (s, data[s["offset"]:s["offset"] + s["size"]])
    require(sorted(result) == archs, f"{path} expected {archs} got {list(result)}")
    return result


def signature(s, data, signed):
    require(s["signed"] == signed, f"wrong signature state for {s['id']} {s['arch']}")
    if signed:
        with tempfile.TemporaryDirectory() as td:
            thin = Path(td) / "thin"
            thin.write_bytes(data)
            subprocess.run(["codesign", "-v", thin], check=True)


def size_gate(size):
    delta = size - 1870536
    require(delta <= 10_000_000, f"device Mpv grew by {delta} bytes")
    return {"baseline_bytes": 1870536, "candidate_bytes": size, "delta_bytes": delta}


def check_tree(report, base, new, target, required, build):
    matrix = MATRIX[target]
    names = {n + ".xcframework" for n in FRAMEWORKS}
    require({p.name for p in base.iterdir()} == names, "wrong framework set")
    for name in sorted(FRAMEWORKS):
        xcf = name + ".xcframework"
        info = plistlib.loads((base / xcf / "Info.plist").read_bytes())
        for entry in info["AvailableLibraries"]:
            if entry["LibraryIdentifier"] == OLD_SIM:
                entry.update(LibraryIdentifier=SIM, SupportedArchitectures=["arm64"])
        if new:
            raw = (new / xcf / "Info.plist").read_bytes()
            require(raw.startswith(b"<?xml") and info == plistlib.loads(raw), f"{xcf} metadata mismatch")
        for ident, (platform, archs) in matrix.items():
            old_id = OLD_SIM if ident == SIM else ident
            old_fw = base / xcf / old_id / f"{name}.framework"
            old = slices(old_fw / name, ["arm64", "x86_64"] if ident == SIM else archs, False)
            if new:
                fw = new / xcf / ident / f"{name}.framework"
                candidate = slices(fw / name, archs, True)
                plist = "Resources/Info.plist" if target == "macos" else "Info.plist"
                expected = plistlib.loads((old_fw / plist).read_bytes())
                key = "LSMinimumSystemVersion" if target == "macos" else "MinimumOSVersion"
                expected[key] = candidate["arm64"][0]["minos"]
                raw = (fw / plist).read_bytes()
                require(raw.startswith(b"bplist00") and plistlib.loads(raw) == expected, f"{fw} bad Info.plist")
                if name == "Mpv" and ident == "ios-arm64":
                    require((old_fw / name).stat().st_size == 1870536, "device baseline size")
                    report.ok("ios-arm64.Mpv.size", size_gate((fw / name).stat().st_size))
            for arch, (bs, before) in old.items():
                deps = check_commands(old_fw / name, bs, platform, False)
                signed = arch == "arm64" and platform != "IOS"
                signature(bs, before, signed)
                sl = platform.lower() + "-" + ("amd64" if arch == "x86_64" else arch)
                if not new or arch not in archs:
                    check_strings(name, sl, before, None)
                    continue
                ns, after = candidate[arch]
                floor(fw / name, ns, platform)
                signature(ns, after, signed)
                require(bs["rpaths"] == ns["rpaths"] and bool(bs["oso"]) == bool(ns["oso"]),
                        f"{sl} {name} rpath or N_OSO change")
                if name == "Avfilter":
                    deps.add("Swresample")  # aresample
                require(check_commands(fw / name, ns, platform, True) == deps, f"{sl} {name} closure")
                system = {p for p in bs["loads"] if p.startswith(leak_check.SYSTEM)}
                if name == "Mpv":
                    system.add("/usr/lib/libc++.1.dylib")
                    if target == "ios":
                        system.update(f"/System/Library/Frameworks/{f}.framework/{f}"
                                      for f in ("AVFAudio", "CoreVideo", "OpenGLES"))
                    if platform == "IOSSIMULATOR":
                        # The 0.36 simulator omitted AudioUnit and iOS GL. Match device imports.
                        system.update({"/usr/lib/libobjc.A.dylib",
                                       "/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox",
                                       "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"})
                    elif platform == "MACOS":
                        # hwdec_mac_gl.c calls IOSurfaceGet{Width,Height}OfPlane directly.
                        surface = "/System/Library/Frameworks/IOSurface.framework/Versions/A/IOSurface"
                        require(surface in ns["loads"], f"{sl} missing IOSurface")
                        system.add(surface)
                extra = {p for p in ns["loads"] if p.startswith(leak_check.SYSTEM)} - system
                require(not extra, f"{sl} {name} extra dynamic dependencies {extra}")
                options = check_strings(name, sl, before, after)
                if name == "Mpv":
                    check_symbols(fw / name, ns, required, build, sl)
                    report.ok(f"{sl}.Mpv", {"exports": sorted(required), "configure": options,
                                           "version": "v0.41.0-110-g32a164cc0", "forbidden_gpu": 0})
                report.ok(f"{sl}.{name}.macho", {"platform": platform, "minos": ns["minos"],
                                                 "signed": signed, "dylibs": ns["dylibs"]})
    report.ok("baseline", f"{target} 18 frameworks, FFmpeg 6.0, mpv 0.36.0, otool and signatures verified")
    if new:
        transitions = {k: (v, v + 1) for k, v in MAJOR.items()}
        report.ok("upgrade", f"{list(matrix)} FFmpeg n7.1.3, 31 selectors, av1_frame_split, "
                  f"compatibility: {transitions}")


def audit(report, args, target):
    base = Path(args.baseline)
    require(hashlib.sha256(base.read_bytes()).hexdigest() == BASE_SHA[target], "baseline SHA-256 mismatch")
    expected = {k.replace(OLD_SIM, SIM): v for k, v in manifest(base).items()}
    required = exports(Path(args.subx_root))
    report.ok("client", f"{len(required)} required exports, no obsolete callers")
    with tempfile.TemporaryDirectory() as td:
        old = unpack(base, Path(td) / "old")
        new = None
        if args.new:
            path = Path(args.new)
            actual = manifest(path)
            require(actual == expected, "archive entries/types/modes/symlinks differ from upgraded layout")
            report.ok("archive", f"{len(actual)} entries, 0755/0644, exact symlinks")
            report.note("tarball_size", {"baseline_bytes": base.stat().st_size, "candidate_bytes": path.stat().st_size})
            new = unpack(path, Path(td) / "new")
        check_tree(report, old, new, target, required, Path(args.build_root))
