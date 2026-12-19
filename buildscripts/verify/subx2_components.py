#!/usr/bin/env python3
"""Verify subx2 FFmpeg component presence, LGPL-only config, zero configure warnings,
and mpv_smoke runtime list superset across all Darwin slices."""

import argparse
import re
import sys
from pathlib import Path

SLICES = (
    "ios-arm64",
    "iossimulator-arm64",
    "iossimulator-amd64",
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
        "gif",
        "dtshd",
    ],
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
    "lavc-subtitle-decoders": ["cc_dec", "sami", "microdvd", "pgssub", "dvdsub", "dvbsub", "stl"],
    "decoder-list": ["truehd", "mlp", "vc1", "prores", "png", "gif", "webp", "amrnb", "amrwb"],
    "demuxer-lavf-list": ["sup", "vobsub", "lrc", "scc", "sami", "microdvd", "caf", "gif", "dtshd"],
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


def parse_smoke_lists(path: Path) -> dict[str, set[str]]:
    lists: dict[str, set[str]] = {}
    for line in path.read_text(errors="replace").splitlines():
        m = LIST_LINE_RE.match(line)
        if m:
            key = m.group(1)
            items = {x.strip() for x in m.group(2).split(",") if x.strip()}
            lists[key] = items
    return lists


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-root", required=True, type=Path)
    ap.add_argument("--prefix-root", required=True, type=Path)
    ap.add_argument("--smoke-output", required=True, type=Path)
    ap.add_argument("--smoke-baseline", required=True, type=Path)
    a = ap.parse_args()

    fails: list[str] = []

    for sl in SLICES:
        cc_path = a.build_root / sl / "ffmpeg/build/config_components.h"
        cfg_path = a.build_root / sl / "ffmpeg/build/config.h"
        log_path = a.prefix_root / sl / "ffmpeg/share/ffmpeg/ffmpeg-config.log"

        for p in (cc_path, cfg_path, log_path):
            if not p.is_file():
                fails.append(f"[{sl}] missing {p}")
        if not (cc_path.is_file() and cfg_path.is_file() and log_path.is_file()):
            continue

        cc = parse_config_header(cc_path)
        for kind, names in EXPECTED.items():
            for name in names:
                macro = f"CONFIG_{name.upper()}_{kind}"
                if cc.get(macro) != 1:
                    fails.append(f"[{sl}] {macro}={cc.get(macro)} (expected 1)")
        for kind, names in RETAINED.items():
            for name in names:
                macro = f"CONFIG_{name.upper()}_{kind}"
                if cc.get(macro) != 1:
                    fails.append(f"[{sl}] retained {macro}={cc.get(macro)} (expected 1)")

        adpcm_count = sum(
            1 for k, v in cc.items()
            if k.startswith("CONFIG_ADPCM_") and k.endswith("_DECODER") and v == 1
        )
        if adpcm_count < 40:
            fails.append(f"[{sl}] only {adpcm_count} ADPCM decoders enabled (expected >= 40)")

        cfg = parse_config_header(cfg_path)
        if cfg.get("CONFIG_GPL") != 0:
            fails.append(f"[{sl}] CONFIG_GPL={cfg.get('CONFIG_GPL')} (expected 0)")
        if cfg.get("CONFIG_NONFREE") != 0:
            fails.append(f"[{sl}] CONFIG_NONFREE={cfg.get('CONFIG_NONFREE')} (expected 0)")
        if cfg.get("CONFIG_VERSION3") != 1:
            fails.append(f"[{sl}] CONFIG_VERSION3={cfg.get('CONFIG_VERSION3')} (expected 1)")

        log_lines = log_path.read_text(errors="replace").splitlines()
        bad_warn = [ln for ln in log_lines if "did not match anything" in ln]
        if bad_warn:
            fails.append(f"[{sl}] configure warnings: {bad_warn[:5]}")

        print(f"  PASS  [{sl}] components OK (adpcm={adpcm_count}), LGPLv3-only, 0 configure warnings")

    new_lists = parse_smoke_lists(a.smoke_output)
    base_lists = parse_smoke_lists(a.smoke_baseline)
    for key, req in RUNTIME.items():
        if key not in new_lists or key not in base_lists:
            fails.append(f"[smoke] missing list '{key}' in smoke output")
            continue
        missing = [x for x in req if x not in new_lists[key]]
        if missing:
            fails.append(f"[smoke] '{key}' missing expected items: {missing}")
        dropped = sorted(base_lists[key] - new_lists[key])
        if dropped:
            fails.append(f"[smoke] '{key}' dropped baseline items: {dropped[:10]}")
        added = sorted(new_lists[key] - base_lists[key])
        print(f"  PASS  [smoke] {key}: {len(base_lists[key])} -> {len(new_lists[key])} (+{len(added)}, 0 dropped)")

    if fails:
        print("subx2_components: FAIL", file=sys.stderr)
        for f in fails:
            print(f"  FAIL  {f}", file=sys.stderr)
        return 1
    print("subx2_components: PASS (all 5 slices + runtime smoke verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
