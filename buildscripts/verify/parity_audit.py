#!/usr/bin/env python3
"""Compare a Bash-built xcframeworks tarball against the published Nix baseline.

  parity_audit.py [--upgrade] --baseline <tar.gz> --new <tar.gz> [--json out.json]

Versions are normalized from the archive names. Exits non-zero on any FAIL.
Expected (allowlisted) differences are reported as NOTE:
  - absolute (non-@) LC_RPATH entries present in the baseline (/nix/store leak)
  - binary sizes / UUIDs / code-signature hashes
"""

import argparse
import json
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import macho  # noqa: E402
import upgrade

ARCHIVE_RE = re.compile(r"^libmpv-xcframeworks_(?P<ver>.+)_(?P<os>ios|macos)-universal-video-default\.tar\.gz$")
SYMLINKS_SH = {
    "ios": "third_party/media_kit_libs/ios/media_kit_libs_ios_video/ios/create_framework_symlinks.sh",
    "macos": "third_party/media_kit_libs/macos/media_kit_libs_macos_video/macos/create_framework_symlinks.sh",
}

STRING_PATTERNS = {
    "mpv_version": re.compile(rb"mpv 0\.\d+\.\d+[^\0\n]*"),
    "ffmpeg_version": re.compile(rb"FFmpeg version [0-9][^\0\n]*"),
    "license": re.compile(rb"lib[a-z]+ license: [^\0\n]+"),
    "ffmpeg_configure": re.compile(rb"--disable-autodetect --disable-all[^\0]*"),
}
PATH_NORMALIZE = [
    (re.compile(r"/nix/store/[a-z0-9]{32}-[^/ '\"]+(?=/Contents/Developer/)"), "<XCODE>"),
    (re.compile(r"/nix/store/[a-z0-9]{32}-[^/ '\"]+"), "<STORE>"),
    (re.compile(r"/Users/[^ '\"]*/buildscripts/prefix/[a-z0-9-]+/[a-z0-9]+"), "<STORE>"),
    (re.compile(r"/Users/[^ '\"]*/buildscripts/host-bin/pkg-config"), "<STORE>/bin/pkg-config"),
    (re.compile(r"/Applications/Xcode[^/]*\.app"), "<XCODE>"),
]


class Report:
    def __init__(self):
        self.items = []

    def add(self, status, check, detail=""):
        self.items.append({"status": status, "check": check, "detail": detail})

    def ok(self, check, detail=""):
        self.add("PASS", check, detail)

    def fail(self, check, detail):
        self.add("FAIL", check, detail)

    def note(self, check, detail):
        self.add("NOTE", check, detail)

    @property
    def failed(self):
        return [i for i in self.items if i["status"] == "FAIL"]


def norm_path(p, ver):
    return p.replace(ver, "<VER>")


def tar_entries(path, ver):
    out = {}
    with tarfile.open(path) as t:
        for m in t.getmembers():
            kind = "dir" if m.isdir() else "symlink" if m.issym() else "file" if m.isfile() else "other"
            out[norm_path(m.name.rstrip("/"), ver)] = {
                "kind": kind,
                "mode": oct(m.mode & 0o7777),
                "link": m.linkname if m.issym() else None,
                "pax": sorted(k for k in (m.pax_headers or {}) if "xattr" in k.lower() or k.startswith("LIBARCHIVE")),
            }
    return out


def extract(path, dest):
    subprocess.run(["tar", "-xzf", str(path), "-C", str(dest)], check=True)
    (top,) = [p for p in Path(dest).iterdir() if p.is_dir()]
    return top


def check_archive(r, base_tar, new_tar, bver, nver):
    b = tar_entries(base_tar, bver)
    n = tar_entries(new_tar, nver)
    missing, extra = sorted(set(b) - set(n)), sorted(set(n) - set(b))
    if missing or extra:
        r.fail("archive.entries", f"missing={missing[:10]} extra={extra[:10]}")
    else:
        r.ok("archive.entries", f"{len(b)} entries identical (version-normalized)")
    diffs = [k for k in sorted(set(b) & set(n)) if {**b[k], "pax": None} != {**n[k], "pax": None}]
    if diffs:
        r.fail("archive.types_modes_links", "; ".join(f"{k}: {b[k]} != {n[k]}" for k in diffs[:5]))
    else:
        r.ok("archive.types_modes_links", "entry kinds, modes and symlink targets identical")
    bad = [k for k, v in n.items() if v["pax"] or os.path.basename(k).startswith("._") or "/__MACOSX" in k]
    if bad:
        r.fail("archive.no_xattrs", f"{bad[:5]}")
    else:
        r.ok("archive.no_xattrs", "no AppleDouble/xattr/__MACOSX entries")


def check_makefile_replay(r, new_tar, os_name, subx_root, upgrading=False):
    script = Path(subx_root) / SYMLINKS_SH[os_name]
    if not script.is_file():
        (r.fail if upgrading else r.note)("makefile.replay", f"skipped: {script} not found")
        return
    with tempfile.TemporaryDirectory() as td:
        fw = Path(td) / "Frameworks"
        fw.mkdir()
        subprocess.run(["tar", "-xf", str(new_tar), "--strip-components", "1", "-C", str(fw)], check=True)
        (fw / ".symlinks/mpv").mkdir(parents=True)
        subprocess.run(["sh", str(script), "Frameworks/Mpv.xcframework", "Frameworks/.symlinks/mpv"], cwd=td, check=True)
        links = {p.name: os.readlink(p) for p in sorted((fw / ".symlinks/mpv").iterdir())}
        expected = (
            {"ios": "../../Mpv.xcframework/ios-arm64", "ios-simulator": "../../Mpv.xcframework/ios-arm64-simulator"}
            if os_name == "ios"
            else {"macos": "../../Mpv.xcframework/macos-arm64_x86_64"}
        )
        # The published 0.6.6 simulator was universal. Its exact target is
        # still mandatory in legacy replay, never in upgrade mode.
        if os_name == "ios" and not upgrading and ARCHIVE_RE.match(Path(new_tar).name)["ver"].startswith("0.6.6"):
            expected["ios-simulator"] = "../../Mpv.xcframework/" + upgrade.OLD_SIM
        resolved = all((fw / ".symlinks/mpv" / k / "Mpv.framework").is_dir() for k in expected)
        if upgrading and os_name == "ios":
            paths = [fw / ".symlinks/mpv" / k / "Mpv.framework/Mpv" for k in expected]
            platforms = [macho.parse(p.read_bytes())["slices"][0]["platform"] for p in paths]
            resolved = resolved and not paths[0].samefile(paths[1]) and platforms == ["IOS", "IOSSIMULATOR"]
        nxc = len(list(fw.glob("*.xcframework")))
        if links == expected and resolved and nxc == 18:
            r.ok("makefile.replay", f"tar --strip-components 1 -> {nxc} xcframeworks; symlinks {links}")
        else:
            r.fail("makefile.replay", f"xcframeworks={nxc} links={links} resolved={resolved}")


def load_plist(p):
    data = p.read_bytes()
    return data[:8] == b"bplist00", plistlib.loads(data)


def norm_xcf_plist(pl):
    pl = dict(pl)
    pl["AvailableLibraries"] = sorted(pl.get("AvailableLibraries", []), key=lambda d: d["LibraryIdentifier"])
    return pl


def binaries(root):
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink() and p.name != "Info.plist":
            with open(p, "rb") as f:
                if macho.is_macho(f.read(4)):
                    yield p


def nm_exports(path, arch):
    out = subprocess.run(["nm", "-gUj", "-arch", arch, str(path)], capture_output=True, text=True, check=True).stdout
    return set(out.split())


def interesting_strings(data):
    found = {}
    for key, rx in STRING_PATTERNS.items():
        vals = sorted({m.group(0).decode(errors="replace") for m in rx.finditer(data)})
        if vals:
            found[key] = vals
    return found


def norm_str(s):
    for rx, rep in PATH_NORMALIZE:
        s = rx.sub(rep, s)
    return s


def check_tree(r, broot, nroot, allow_ffmpeg_additions=None):
    bx = sorted(p.name for p in broot.glob("*.xcframework"))
    nx = sorted(p.name for p in nroot.glob("*.xcframework"))
    if bx == nx and len(bx) == 18:
        r.ok("layout.xcframeworks", f"18 xcframeworks: {', '.join(x[:-12] for x in bx)}")
    else:
        r.fail("layout.xcframeworks", f"baseline={bx} new={nx}")

    plist_fail, plist_bytes = [], []
    for xcf in bx:
        bp, np_ = broot / xcf / "Info.plist", nroot / xcf / "Info.plist"
        if not np_.exists():
            plist_fail.append(f"{xcf}: missing Info.plist")
            continue
        (bbin, bpl), (nbin, npl) = load_plist(bp), load_plist(np_)
        if bbin != nbin or norm_xcf_plist(bpl) != norm_xcf_plist(npl):
            plist_fail.append(f"{xcf}: binary={bbin}/{nbin} {bpl} != {npl}")
        elif bp.read_bytes() != np_.read_bytes():
            plist_bytes.append(xcf)
    for bfp in sorted(broot.rglob("*.framework/**/Info.plist")):
        rel = bfp.relative_to(broot)
        nfp = nroot / rel
        if not nfp.exists():
            plist_fail.append(f"{rel}: missing")
            continue
        (bbin, bpl), (nbin, npl) = load_plist(bfp), load_plist(nfp)
        if bbin != nbin or bpl != npl:
            plist_fail.append(f"{rel}: binary={bbin}/{nbin} {bpl} != {npl}")
    if plist_fail:
        r.fail("plists", "; ".join(plist_fail[:5]))
    else:
        r.ok("plists", "xcframework + framework Info.plists identical (content and binary/XML format)")
    if plist_bytes:
        r.note("plists.xcframework_bytes", f"same content, different serialization: {plist_bytes[:5]}")
    else:
        r.ok("plists.xcframework_bytes", "xcframework Info.plists byte-identical")

    macho_fail, rpath_notes, oso_fail, sym_fail, sig_fail, size_rows = [], [], [], [], [], []
    bstrings, nstrings = {}, {}
    for bb in binaries(broot):
        rel = bb.relative_to(broot)
        nb = nroot / rel
        if not nb.exists():
            macho_fail.append(f"{rel}: missing")
            continue
        bdata, ndata = bb.read_bytes(), nb.read_bytes()
        bm, nm = macho.parse(bdata), macho.parse(ndata)
        size_rows.append((str(rel), len(bdata), len(ndata)))
        if (bm["fat"], bm["nfat"]) != (nm["fat"], nm["nfat"]):
            macho_fail.append(f"{rel}: fat {bm['fat']}/{bm['nfat']} != {nm['fat']}/{nm['nfat']}")
        bsl = {s["arch"]: s for s in bm["slices"]}
        nsl = {s["arch"]: s for s in nm["slices"]}
        if [s["arch"] for s in bm["slices"]] != [s["arch"] for s in nm["slices"]]:
            macho_fail.append(f"{rel}: archs {list(bsl)} != {list(nsl)}")
            continue
        for arch, bs in bsl.items():
            ns = nsl[arch]
            for key in ("id", "loads", "platform", "minos", "sdk", "version_cmd"):
                if bs[key] != ns[key]:
                    macho_fail.append(f"{rel}[{arch}] {key}: {bs[key]} != {ns[key]}")
            if bs["signed"] != ns["signed"]:
                sig_fail.append(f"{rel}[{arch}] signed {bs['signed']} != {ns['signed']}")
            b_at = [p for p in bs["rpaths"] if p.startswith("@")]
            b_abs = [p for p in bs["rpaths"] if not p.startswith("@")]
            if ns["rpaths"] != b_at:
                macho_fail.append(f"{rel}[{arch}] rpaths {bs['rpaths']} -> {ns['rpaths']} (expected {b_at})")
            if b_abs:
                rpath_notes.append(f"{rel}[{arch}] baseline {b_abs}")
            if (bs["oso"] > 0) != (ns["oso"] > 0):
                oso_fail.append(f"{rel}[{arch}] N_OSO {bs['oso']} != {ns['oso']}")
            bsyms, nsyms = nm_exports(bb, arch), nm_exports(nb, arch)
            if bsyms != nsyms:
                missing_syms = bsyms - nsyms
                extra_syms = nsyms - bsyms
                if (
                    allow_ffmpeg_additions is not None
                    and not missing_syms
                    and str(rel).startswith(("Avcodec.xcframework/", "Avformat.xcframework/"))
                ):
                    r.note(
                        "macho.exported_symbols_added",
                        f"{rel}[{arch}] +{len(extra_syms)} symbols ({sorted(extra_syms)[:5]})",
                    )
                else:
                    sym_fail.append(
                        f"{rel}[{arch}] -{sorted(missing_syms)[:5]} +{sorted(extra_syms)[:5]} "
                        f"({len(missing_syms)} missing, {len(extra_syms)} extra)"
                    )
        if ns.get("signed"):
            for arch in nsl:
                if not nsl[arch]["signed"]:
                    continue
                with tempfile.NamedTemporaryFile() as tmp:
                    subprocess.run(["lipo", "-thin", arch, str(nb), "-output", tmp.name], check=True)
                    if subprocess.run(["codesign", "-v", tmp.name], capture_output=True).returncode:
                        sig_fail.append(f"{rel}[{arch}] codesign -v failed")
        for k, v in interesting_strings(bdata).items():
            bstrings.setdefault(k, set()).update(norm_str(s) for s in v)
        for k, v in interesting_strings(ndata).items():
            nstrings.setdefault(k, set()).update(norm_str(s) for s in v)

    (r.fail if macho_fail else r.ok)("macho.load_commands", "; ".join(macho_fail[:8]) or
                                     "ids, LC_LOAD_* order, platform/minos/sdk/version-cmd, @rpath graph identical")
    (r.fail if sig_fail else r.ok)("macho.signatures", "; ".join(sig_fail[:8]) or
                                   "signed/unsigned per slice identical; signed slices verify")
    (r.fail if oso_fail else r.ok)("macho.debug_map_n_oso", "; ".join(oso_fail[:8]) or
                                   "N_OSO presence identical per slice")
    (r.fail if sym_fail else r.ok)("macho.exported_symbols", "; ".join(sym_fail[:8]) or
                                   "exported symbol sets identical per slice")
    if rpath_notes:
        r.note("macho.absolute_rpaths_stripped", "; ".join(rpath_notes))

    str_fail = []
    for k in sorted(set(bstrings) | set(nstrings)):
        if bstrings.get(k) != nstrings.get(k):
            if k == "ffmpeg_configure" and allow_ffmpeg_additions is not None:
                btoks = set(" ".join(bstrings.get(k, [])).split())
                ntoks = set(" ".join(nstrings.get(k, [])).split())
                removed = sorted(btoks - ntoks)
                added = sorted(ntoks - btoks)
                expected_add = sorted(allow_ffmpeg_additions)
                if not removed and added == expected_add:
                    r.note("strings.ffmpeg_configure_additions", f"+{len(added)} expected flags verified")
                else:
                    str_fail.append(
                        f"{k}: removed={removed[:5]} unexpected_added={sorted(set(added) - allow_ffmpeg_additions)[:5]} "
                        f"missing_expected={sorted(allow_ffmpeg_additions - set(added))[:5]}"
                    )
            else:
                str_fail.append(f"{k}: {sorted(bstrings.get(k, []))[:3]} != {sorted(nstrings.get(k, []))[:3]}")
    summary = [sorted(bstrings.get(k, ["?"]))[0] for k in ("mpv_version", "ffmpeg_version")]
    (r.fail if str_fail else r.ok)("strings", " | ".join(str_fail) or
                                   "versions, licenses, FFmpeg configure line identical (paths normalized): "
                                   + ", ".join(summary))

    tb, tn = sum(b for _, b, _ in size_rows), sum(n for _, _, n in size_rows)
    worst = sorted(size_rows, key=lambda x: -abs(x[2] - x[1]) / max(x[1], 1))[:3]
    r.note("sizes", f"binaries total {tb} -> {tn} ({(tn - tb) / tb * 100:+.2f}%); largest deltas: "
           + ", ".join(f"{Path(p).name}[{p.split('/')[1]}] {b}->{n}" for p, b, n in worst))
    return size_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--new")
    ap.add_argument("--upgrade", action="store_true", help="enforce the Darwin 0.42.subx.3.0 contract")
    ap.add_argument("--dry-run", action="store_true", help="validate the baseline only")
    ap.add_argument("--build-root", default="build", help="Ninja trees for upgrade linker checks")
    ap.add_argument("--subx-root", default=os.environ.get("SUBX_ROOT", str(Path.home() / "FlutterProjects/subx_player")))
    ap.add_argument("--allow-ffmpeg-configure-additions", help="File with expected added FFmpeg configure flags (one per line)")
    ap.add_argument("--json")
    a = ap.parse_args()

    allow_ffmpeg_additions = None
    if a.allow_ffmpeg_configure_additions:
        allow_ffmpeg_additions = {
            ln.strip()
            for ln in Path(a.allow_ffmpeg_configure_additions).read_text().splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        }

    if bool(a.new) == a.dry_run or (a.upgrade and allow_ffmpeg_additions is not None):
        ap.error("choose --new or --dry-run, and use custom additions only in legacy mode")
    bm = ARCHIVE_RE.match(Path(a.baseline).name)
    nm = ARCHIVE_RE.match(Path(a.new).name) if a.new else bm
    if not bm or not nm or bm["os"] != nm["os"]:
        ap.error("expected matching libmpv-xcframeworks archive names and platforms")
    r = Report()
    if a.upgrade:
        try:
            if bm["ver"] != "0.7.0-subx2" or (a.new and nm["ver"] != "0.42.subx.3.0"):
                raise ValueError("expected 0.7.0-subx2 baseline and 0.42.subx.3.0 candidate")
            upgrade.audit(r, a, bm["os"])
            if a.new:
                check_makefile_replay(r, a.new, nm["os"], a.subx_root, upgrading=True)
        except (OSError, EOFError, ValueError, struct.error, subprocess.CalledProcessError,
                tarfile.TarError, plistlib.InvalidFileException) as e:
            r.fail("upgrade", str(e))
    elif a.dry_run:
        check_archive(r, a.baseline, a.baseline, bm["ver"], bm["ver"])
        check_makefile_replay(r, a.baseline, bm["os"], a.subx_root)
    else:
        check_archive(r, a.baseline, a.new, bm["ver"], nm["ver"])
        check_makefile_replay(r, a.new, nm["os"], a.subx_root)
        td = tempfile.mkdtemp(prefix="parity-")
        try:
            (Path(td) / "b").mkdir()
            (Path(td) / "n").mkdir()
            check_tree(r, extract(a.baseline, Path(td) / "b"), extract(a.new, Path(td) / "n"), allow_ffmpeg_additions)
            tbs, tns = os.path.getsize(a.baseline), os.path.getsize(a.new)
            r.note("tarball_size", f"{tbs} -> {tns} bytes ({(tns - tbs) / tbs * 100:+.2f}%)")
        finally:
            shutil.rmtree(td)

    print(f"parity audit [{nm['os']}]: {bm['ver']} (baseline) vs {nm['ver']} (new)"
          if a.new else f"parity audit [{bm['os']}]: {bm['ver']} (baseline dry run)")
    for i in r.items:
        if isinstance(i["detail"], dict) and i["check"].endswith((".macho", ".Mpv")):
            continue
        print(f"  {i['status']:4}  {i['check']}: {i['detail']}")
    print(f"  => {'FAIL' if r.failed else 'PASS'} ({len(r.failed)} failing checks)")
    if a.json:
        Path(a.json).write_text(json.dumps(r.items, indent=2))
    sys.exit(1 if r.failed else 0)


if __name__ == "__main__":
    main()
