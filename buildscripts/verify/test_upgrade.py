"""Run from buildscripts with .venv/bin/python3 verify/test_upgrade.py."""

from collections import Counter
import tempfile
import unittest
from pathlib import Path

import leak_check
import macho
import subx2_components as components
import upgrade


class VerificationTests(unittest.TestCase):
    def test_paths(self):
        for path in ("/opt/homebrew", "/usr/local", "/nix/store", str(Path.home()),
                     "/private/tmp/build", "/var/folders/aa/tmp", "/var/tmp/src"):
            self.assertTrue(leak_check.forbidden(path.encode()))
        self.assertFalse(leak_check.forbidden(b"\0/tmp/%sXXXXXX\0"))

    def test_header(self):
        with tempfile.TemporaryDirectory() as td:
            header = Path(td) / "config.h"
            header.write_text(f'#define CONFIGURATION "-Dgl=enabled -Dprefix={leak_check.ROOT}/prefix"\n'
                              f'#define MPV_CONFDIR "{leak_check.ROOT}/prefix/etc/mpv"\n')
            leak_check.normalize_config(header)
            self.assertEqual(header.read_text(), '#define CONFIGURATION "-Dgl=enabled -Dprefix=/subx/prefix"\n'
                             '#define MPV_CONFDIR "/subx/prefix/etc/mpv"\n')

    def test_stage_only_masks_command(self):
        prefix = Path("prefix/ios-arm64").resolve()
        data = (prefix / "dav1d/lib/libdav1d.dylib").read_bytes()
        s, = macho.parse(data)["slices"]
        self.assertTrue(s["id"].startswith(str(prefix)))
        self.assertFalse(list(leak_check.problems(data, prefix)))
        self.assertTrue(list(leak_check.problems(data, prefix / "mpv")))
        self.assertTrue(list(leak_check.problems(data)))
        self.assertTrue(list(leak_check.problems(data + s["id"].encode(), prefix)))

    def test_ffmpeg_versions(self):
        for name, old in upgrade.MAJOR.items():
            path = Path("prefix/ios-arm64/ffmpeg/lib") / f"lib{name.lower()}.dylib"
            s, = macho.parse(path.read_bytes())["slices"]
            self.assertEqual(len(s["dylibs"]), len(s["loads"]) + 1)
            dylib = s["dylibs"][0]
            self.assertEqual(dylib["command"], "LC_ID_DYLIB")
            self.assertEqual(upgrade.version(dylib["compatibility"])[0], old + 1)
            self.assertEqual(upgrade.version(dylib["current"])[0], old + 1)

    def test_size_limit(self):
        self.assertEqual(upgrade.size_gate(11870536)["delta_bytes"], 10000000)
        with self.assertRaises(ValueError):
            upgrade.size_gate(11870537)

    def test_inventory(self):
        self.assertEqual(len(components.selectors()), 31)
        self.assertEqual(len(components.SLICES), 4)
        for sl in components.SLICES:
            baseline = components.enabled(Path("deps/baseline") / sl / "config_components.h")
            self.assertEqual(len(baseline), 330)
            self.assertEqual(len([k for k in baseline if k.startswith("CONFIG_ADPCM_") and k.endswith("_DECODER")]), 53)

    def test_protocol_inventory(self):
        inputs = components.LAVF_INPUTS
        native = Counter("file rtsp rtsps".split())
        old = {"lavf-protocol-list": inputs.copy(),
               "protocol-list": components.STATIC_ONLY + (inputs - components.NEW_ROUTES) + native}
        new = {"lavf-protocol-list": inputs.copy(),
               "protocol-list": (old["protocol-list"] - components.STATIC_ONLY) + components.NEW_ROUTES}
        components.check_protocols(old, new)
        for key in new:
            for name in new[key]:
                with self.subTest(key=key, name=name), self.assertRaises(ValueError):
                    components.check_protocols(old, {**new, key: new[key] - Counter([name])})
        with self.assertRaises(ValueError):
            components.check_protocols(old, {**new, "protocol-list": new["protocol-list"] + Counter(["srt"])})

    def test_gpu(self):
        for text in ("-lMoltenVK", "_shaderc_compile", "glslang.a", "_vkCreateDevice"):
            self.assertRegex(text, upgrade.GPU)
        self.assertNotRegex("_pl_opengl_create", upgrade.GPU)


if __name__ == "__main__":
    unittest.main()
