#!/usr/bin/env python3
"""Verify subx2 FFmpeg component presence, LGPL-only config, zero configure warnings,
and mpv_smoke runtime list superset across all Darwin slices."""

import argparse
import hashlib
import shlex
from collections import Counter
import re
import sys
from pathlib import Path

SLICES = (
    "ios-arm64",
    "iossimulator-arm64",
    "macos-arm64",
    "macos-amd64",
)

EXPECTED = {
    "DECODER": [
        "ccaption",
        "sami",
        "microdvd",
        "truehd",
        "mlp",
        "amrnb",
        "amrwb",
        "vc1",
        "vc1image",
        "prores",
        "png",
        "gif",
        "webp",
        "adpcm_ms",
        "adpcm_ima_wav",
        "adpcm_ima_qt",
    ],
    "DEMUXER": [
        "sup",
        "vobsub",
        "lrc",
        "scc",
        "sami",
        "microdvd",
        "caf",
        "amr",
        "gif",
        "dtshd",
    ],
    "FILTER": ["aresample"],
    "PARSER": [
        "mlp",
        "vc1",
        "vp8",
        "vp9",
        "av1",
        "opus",
    ],
}

RETAINED = {
    "DECODER": ["pgssub", "dvdsub", "dvbsub", "stl"],
    "DEMUXER": ["stl", "truehd"],
}

RUNTIME = {
    "parser-list": [],
    "lavf-protocol-list": ["http", "https", "tls"],
    "protocol-list": [],  # exact routing delta checked by check_protocols
    "encoder-list": [],
    "lavc-subtitle-decoders": ["cc_dec", "sami", "microdvd", "pgssub", "dvdsub", "dvbsub", "stl"],
    "decoder-list": ["truehd", "mlp", "vc1", "prores", "png", "gif", "webp", "amrnb", "amrwb"],
    "demuxer-lavf-list": ["sup", "vobsub", "lrc", "scc", "sami", "microdvd", "caf", "amr", "gif", "dtshd", "eac3"],
}

DEFINE_RE = re.compile(r"^#define\s+(CONFIG_[A-Z0-9_]+)\s+([01])\s*$")
LIST_LINE_RE = re.compile(r"^([a-z0-9-]+)\s+\(\d+\):\s*(.*)$")


def parse_config_header(path: Path) -> dict[str, int]:
    vals: dict[str, int] = {}
    for line in path.read_text(errors="replace").splitlines():
        m = DEFINE_RE.match(line)
        if m:
            vals[m.group(1)] = int(m.group(2))
    return vals


# The four Phase 2A config_components.h snapshots are byte-identical.
BASELINE_SHA = "8d8dbb95b7d240fa48e8ed0f16eab6cbc831088a93a72363d345d1c24f34c17d"
ADDED = {"CONFIG_AMR_DEMUXER", "CONFIG_ARESAMPLE_FILTER", "CONFIG_EAC3_DEMUXER"}
NEW_FLAGS = {"--enable-demuxer=amr", "--enable-filter=aresample"}


def selectors():
    lines = Path(__file__).with_name("subx2_configure_additions.txt").read_text().splitlines()
    flags = set(shlex.split("\n".join(lines)))
    if len(lines) != 31 or len(flags) != 31 or not NEW_FLAGS <= flags:
        raise ValueError("expected 31 distinct selectors including amr and aresample")
    return flags


def enabled(path):
    return {k for k, v in parse_config_header(path).items() if v}


def check_slice(build, prefix, baseline, sl):
    old = baseline / sl / "config_components.h"
    if hashlib.sha256(old.read_bytes()).hexdigest() != BASELINE_SHA:
        raise ValueError(f"unexpected baseline inventory {old}")
    base = enabled(old)
    adpcm = {k for k in base if k.startswith("CONFIG_ADPCM_") and k.endswith("_DECODER")}
    ff = build / sl / "ffmpeg/build"
    cc = enabled(ff / "config_components.h")
    required = base | ADDED | {"CONFIG_AV1_FRAME_SPLIT_BSF"}
    for group in (EXPECTED, RETAINED):
        for kind, names in group.items():
            required.update(f"CONFIG_{name.upper()}_{kind}" for name in names)
    if len(adpcm) != 53 or required - cc or cc - base != ADDED:
        raise ValueError(f"ADPCM retained={len(adpcm & cc)}/53 missing={sorted(required-cc)} "
                         f"unexpected={sorted(cc-base-ADDED)}")

    header = ff / "config.h"
    cfg = parse_config_header(header)
    for key in "GPL NONFREE VERSION3 LIBDAV1D VIDEOTOOLBOX AUDIOTOOLBOX MBEDTLS LIBXML2 ZLIB NETWORK".split():
        if cfg.get("CONFIG_" + key) != int(key not in ("GPL", "NONFREE")):
            raise ValueError(f"bad CONFIG_{key}")
    line = next(s for s in header.read_text().splitlines() if s.startswith("#define FFMPEG_CONFIGURATION "))
    flags = set(shlex.split(line.split('"')[1]))
    if missing := (selectors() | {"--enable-bsf=av1_frame_split"}) - flags:
        raise ValueError(f"missing flags {sorted(missing)}")
    for log in (build / sl / "ffmpeg.log", ff / "ffbuild/config.log",
                prefix / sl / "ffmpeg/share/ffmpeg/ffmpeg-config.log"):
        text = log.read_text(errors="replace")
        if not text or "did not match anything" in text.lower():
            raise ValueError(f"empty log or unmatched selector in {log}")
    print(f"PASS {sl}: 31 selectors, {len(base)} retained, 53 ADPCM, LGPLv3, 0 unmatched selectors")


def parse_smoke_lists(path):
    lists = {}
    for line in path.read_text().splitlines():
        if m := LIST_LINE_RE.match(line):
            key, raw = m.groups()
            if key in lists or (not raw and key != "encoder-list"):
                raise ValueError(f"duplicate or empty {key}")
            # Some lavf demuxers expose multiple comma-delimited aliases.
            lists[key] = Counter(raw.split(",") if raw else [])
    if set(lists) != set(RUNTIME):
        raise ValueError(f"unexpected/missing inventories: {set(lists) ^ set(RUNTIME)}")
    return lists


# mpv 0.36 stream_lavf.c used static routes, even for absent FFmpeg handlers.
# 0.41 derives routes from avio_enum_protocols, plus aliases and native streams.
LAVF_INPUTS = Counter("""async cache crypto data ffrtmphttp file ftp hls http httpproxy https
                        pipe rtmp rtmps rtmpt rtmpts rtp subfile tcp tls udp""".split())
STATIC_ONLY = Counter("""concat gopher gophers ipfs ipns md5 mms mmsh mmshttp mmst rist
                        rtmpe rtmpte sftp smb srt srtp unix""".split())
# file is exposed twice (native and lavf). Preserve multiplicity.
NEW_ROUTES = Counter("async cache crypto dav davs ffrtmphttp file hls mpv pipe subfile".split())


def check_protocols(old, new):
    for report in (old, new):
        inputs = report["lavf-protocol-list"]
        if inputs != LAVF_INPUTS:
            raise ValueError(f"FFmpeg inputs missing={LAVF_INPUTS-inputs} unexpected={inputs-LAVF_INPUTS}")
    before, after = old["protocol-list"], new["protocol-list"]
    removed, added = before - after, after - before
    if removed != STATIC_ONLY or added != NEW_ROUTES or LAVF_INPUTS - after:
        raise ValueError(f"mpv routes removed={removed} added={added} missing inputs={LAVF_INPUTS-after}")


def check_runtime(baseline, candidate):
    old, new = map(parse_smoke_lists, (baseline, candidate))
    check_protocols(old, new)
    failures = []
    for key, required in RUNTIME.items():
        if key == "protocol-list":
            print(f"PASS mpv routes: {old[key].total()} -> {new[key].total()}, "
                  f"static-only removed={sorted(STATIC_ONLY)}, added={sorted(NEW_ROUTES)}, "
                  "all 21 FFmpeg inputs exposed")
            continue
        expected = old[key].copy()
        if key == "demuxer-lavf-list":
            expected.update(["amr", "eac3"])
        missing = set(required) - new[key].keys()
        if missing or new[key] != expected:
            failures.append(f"{key}: missing={missing} dropped/absent={expected-new[key]} "
                            f"unexpected={new[key]-expected}")
            continue
        if key == "decoder-list":
            # FFmpeg exposes three CONFIG_ADPCM_G* decoders without the prefix.
            count = sum(k.startswith("adpcm_") or k in ("g722", "g726", "g726le") for k in old[key])
            if count != 53:
                raise ValueError("incomplete baseline ADPCM inventory")
        print(f"PASS {key}: {old[key].total()} -> {new[key].total()} entries including aliases, 0 dropped")

    if failures:
        raise ValueError("\n".join(failures))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build-root", type=Path, default=Path("build"))
    ap.add_argument("--prefix-root", type=Path, default=Path("prefix"))
    ap.add_argument("--baseline-root", type=Path, default=Path("deps/baseline"))
    ap.add_argument("--smoke-output", type=Path)
    ap.add_argument("--smoke-baseline", type=Path)
    ap.add_argument("--dry-run", choices=SLICES, help="check one built slice only, without runtime gates")
    a = ap.parse_args()
    if not a.dry_run and not (a.smoke_baseline and a.smoke_output):
        ap.error("both smoke reports are required")
    try:
        for sl in ([a.dry_run] if a.dry_run else SLICES):
            check_slice(a.build_root, a.prefix_root, a.baseline_root, sl)
        if a.dry_run:
            print("dry run only")
        else:
            check_runtime(a.smoke_baseline, a.smoke_output)
            print("subx2_components: PASS (all 4 slices + runtime smoke verified)")
    except (OSError, ValueError, StopIteration) as exc:
        sys.exit(f"subx2_components: FAIL {exc!s}")


if __name__ == "__main__":
    main()
