"""Frozen n9.1 component inventory, including concrete software ADPCM decoders."""
import json
import re
from pathlib import Path

GROUPS = json.loads(Path(__file__).with_name("components.json").read_text())
SYMBOLS = Path(__file__).with_name("symbols-0.42.subx.3.0.txt").read_text().split()


def check_config(folder, log, android=False):
    flags = "VERSION3 SMALL NETWORK ZLIB MBEDTLS LIBDAV1D LIBXML2 LIBASS LIBBROTLI LIBZSTD SWSCALE_ALPHA"
    flags += " STATIC JNI MEDIACODEC" if android else " SHARED ICONV AUDIOTOOLBOX VIDEOTOOLBOX"
    off = "GPL NONFREE " + ("ICONV SHARED" if android else "STATIC")
    expected = {"CONFIG_" + name: "1" for name in flags.split()}
    expected.update({"CONFIG_" + name: "0" for name in off.split()})
    expected["HAVE_PTHREADS"] = "1"
    expected.update({f"CONFIG_{name}_{kind}".upper(): "1"
                     for kind, names in GROUPS.items() for name in names})
    header = (folder / "config.h").read_text() + "\n" + (folder / "config_components.h").read_text()
    actual = dict(re.findall(r"^#define (\w+) ([01])$", header, re.M))
    bad = [k for k, v in expected.items() if actual.get(k) != v]
    if bad:
        raise ValueError(f"{folder}: incorrect or missing {bad}")
    if "did not match anything" in log.lower() or not re.search(
            r"^License: LGPL version 3 or later$", log, re.M):
        raise ValueError(f"{folder}: unmatched selector or missing LGPLv3+ declaration")
