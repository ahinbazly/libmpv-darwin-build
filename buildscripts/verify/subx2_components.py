#!/usr/bin/env python3
"""Verify subx2 FFmpeg component presence, LGPL-only config, zero configure warnings,
and mpv_smoke runtime list superset across all Darwin slices."""

import argparse
from contract import GROUPS, check_config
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

RUNTIME = {
    "parser-list": [],
    "lavf-protocol-list": ["http", "https", "tls"],
    "protocol-list": [],
    "encoder-list": [],
    "lavc-subtitle-decoders": ["cc_dec", "sami", "microdvd", "pgssub", "dvdsub", "dvbsub", "stl"],
    "decoder-list": ["truehd", "mlp", "vc1", "prores", "png", "gif", "webp", "amrnb", "amrwb"],
    "demuxer-lavf-list": ["sup", "vobsub", "lrc", "scc", "sami", "microdvd", "caf", "amr", "gif", "dtshd", "eac3"],
}

LIST_LINE_RE = re.compile(r"^([a-z0-9-]+)\s+\(\d+\):\s*(.*)$")


def selectors():
    lines = Path(__file__).with_name("subx2_configure_additions.txt").read_text().splitlines()
    flags = set(shlex.split("\n".join(lines)))
    if len(lines) != 31 or len(flags) != 31 or not {
            "--enable-decoder=adpcm*", "--enable-demuxer=amr", "--enable-filter=aresample"} <= flags:
        raise ValueError("expected 31 distinct selectors including amr and aresample")
    return flags


def check_slice(build, prefix, sl):
    root = build / sl
    ff = root / "ffmpeg/build"
    log = (root / "ffmpeg.configure.log").read_text()
    for folder in (root / "ffmpeg/audit", ff):
        check_config(folder, log)
    cfg = (ff / "config.h").read_text()
    line = next(s for s in cfg.splitlines() if s.startswith("#define FFMPEG_CONFIGURATION "))
    flags = set(shlex.split(line.split('"')[1]))
    if missing := selectors() - flags:
        raise ValueError(f"missing flags {sorted(missing)}")
    for path in (root / "ffmpeg.log", ff / "ffbuild/config.log",
                 prefix / sl / "ffmpeg/share/ffmpeg/ffmpeg-config.log"):
        text = path.read_text(errors="replace")
        if not text or "did not match anything" in text.lower():
            raise ValueError(f"empty log or unmatched selector in {path}")
    print(f"PASS {sl}: 31 selectors, n9.1 inventory, LGPLv3+, no unmatched selectors")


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


def check_registrations(candidate):
    lists = parse_smoke_lists(candidate)
    registered = {kind: set() for kind in GROUPS}
    for group, name in re.findall(r"^registered (\w+) (.+)$", candidate.read_text(), re.M):
        registered[group].update(name.split(","))
    for kind, key in [("parser", "parser-list"), ("protocol", "lavf-protocol-list"),
                      ("demuxer", "demuxer-lavf-list")]:
        registered[kind].update(lists[key])
    aliases = dict(ccaption="cc_dec", movtext="mov_text", image_png_pipe="png_pipe",
                   adpcm_g722="g722", adpcm_g726="g726", adpcm_g726le="g726le")
    for kind, names in GROUPS.items():
        if kind == "hwaccel":  # Internal FFmpeg accelerator, checked in config_components.h.
            continue
        missing = {aliases.get(n, n) for n in names} - registered[kind]
        if missing:
            raise ValueError(f"unregistered {kind}: {sorted(missing)}")


def check_runtime(baseline, candidate):
    check_registrations(candidate)
    old, new = map(parse_smoke_lists, (baseline, candidate))
    for key, required in RUNTIME.items():
        expected = old[key].copy()
        if key in ("protocol-list", "lavf-protocol-list"):
            del expected["hls"]  # obsolete protocol, demuxer still required
            if key == "protocol-list":
                expected.update(["aes-ctr", "env"])
            if expected != new[key]:
                raise ValueError(f"{key}: route drift {expected-new[key]} {new[key]-expected}")
        if expected - new[key] or set(required) - new[key].keys():
            raise ValueError(f"{key}: dropped {expected-new[key]} missing {set(required)-new[key].keys()}")
        print(f"PASS {key}: {old[key].total()} -> {new[key].total()}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build-root", type=Path, default=Path("build"))
    ap.add_argument("--prefix-root", type=Path, default=Path("prefix"))
    ap.add_argument("--smoke-output", type=Path)
    ap.add_argument("--smoke-baseline", type=Path)
    ap.add_argument("--dry-run", choices=SLICES, help="check one built slice only, without runtime gates")
    a = ap.parse_args()
    if not a.dry_run and not (a.smoke_baseline and a.smoke_output):
        ap.error("both smoke reports are required")
    try:
        for sl in ([a.dry_run] if a.dry_run else SLICES):
            check_slice(a.build_root, a.prefix_root, sl)
        if a.dry_run:
            print("dry run only")
        else:
            check_runtime(a.smoke_baseline, a.smoke_output)
            print("subx2_components: PASS (all 4 slices + runtime smoke verified)")
    except (OSError, ValueError, StopIteration) as exc:
        sys.exit(f"subx2_components: FAIL {exc!s}")


if __name__ == "__main__":
    main()
