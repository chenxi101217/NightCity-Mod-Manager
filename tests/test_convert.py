"""Generic mod conversion: any ZIP layout becomes a macOS-installable package."""
import io
import os
os.environ["NIGHTCITY_LANG"] = "zh"  # assertions below use the Chinese UI strings
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))

import cp2077_mods as mods

HEADER = b"RDAR" + b"\x00" * 12


class ConvertBase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "out"
        self.out.mkdir()

    def make_zip(self, name, entries):
        path = self.root / f"{name}.zip"
        with zipfile.ZipFile(path, "w") as z:
            for arcname, data in entries.items():
                z.writestr(arcname, data)
        return path

    def convert(self, path):
        return mods.port_package(path, self.out, None, "native", source=self.root)


class PassthroughTest(ConvertBase):
    def test_pure_archive_passthrough(self):
        source = self.make_zip("Skin", {"archive/pc/mod/skin.archive": HEADER})
        before = source.stat().st_mtime_ns
        result, complete = self.convert(source)
        self.assertTrue(complete)
        self.assertTrue(result.name.startswith("Skin Mac"), result.name)
        self.assertTrue(result.is_file())
        self.assertGreaterEqual(source.stat().st_mtime_ns, before)  # original untouched
        with zipfile.ZipFile(result) as z:
            self.assertEqual(z.namelist(), ["archive/pc/mod/skin.archive"])

    def test_redscript_and_tweaks_passthrough(self):
        source = self.make_zip("Scripts", {
            "r6/scripts/MyMod/mod.reds": "module MyMod\n",
            "r6/tweaks/MyMod/tweak.yaml": "- a: 1\n",
        })
        result, complete = self.convert(source)
        self.assertTrue(complete)


class RedmodTest(ConvertBase):
    def test_redmod_layout_is_converted(self):
        source = self.make_zip("Redmod", {
            "mods/MyRedmod/info.json": "{}",
            "mods/MyRedmod/archives/body.archive": HEADER,
            "mods/MyRedmod/body.archive.xl": 'name = "body"\n',
            "mods/MyRedmod/tweaks/gameplay.yaml": "- a: 1\n",
            "mods/MyRedmod/scripts/extra.reds": "module Extra\n",
        })
        result, complete = self.convert(source)
        self.assertTrue(complete)
        with zipfile.ZipFile(result) as z:
            names = set(z.namelist())
        self.assertIn("archive/pc/mod/body.archive", names)
        self.assertIn("archive/pc/mod/body.archive.xl", names)
        self.assertIn("r6/tweaks/MyRedmod/gameplay.yaml", names)
        self.assertIn("r6/scripts/MyRedmod/extra.reds", names)
        self.assertFalse(any("audio/" in name for name in names))
        self.assertFalse(any(name.startswith("mods/") for name in names))

    def test_redmod_published_without_mods_prefix_is_converted(self):
        source = self.make_zip("WrappedRedmod", {
            "MyRedmod/info.json": "{}",
            "MyRedmod/archives/body.archive": HEADER,
            "MyRedmod/body.archive.xl": 'name = "body"\n',
            "MyRedmod/tweaks/gameplay.yaml": "- a: 1\n",
            "MyRedmod/scripts/extra.reds": "module Extra\n",
        })
        result, complete = self.convert(source)
        self.assertTrue(complete)
        with zipfile.ZipFile(result) as z:
            names = set(z.namelist())
        self.assertIn("archive/pc/mod/body.archive", names)
        self.assertIn("archive/pc/mod/body.archive.xl", names)
        self.assertIn("r6/tweaks/MyRedmod/gameplay.yaml", names)
        self.assertIn("r6/scripts/MyRedmod/extra.reds", names)
        self.assertFalse(any(name.startswith("mods/") for name in names))
        self.assertFalse(any(name.startswith("MyRedmod/") for name in names))

    def test_other_mod_with_info_json_is_not_rewritten_as_redmod(self):
        source = self.make_zip("MyTool", {
            "MyTool/info.json": "{}",
            "MyTool/init.lua": "print(1)\n",
        })
        with zipfile.ZipFile(source) as z:
            parts = [parts for _, parts in mods.port_members(z)]
        self.assertIn(["MyTool", "info.json"], parts)
        self.assertIn(["MyTool", "init.lua"], parts)
        self.assertFalse(any(item[0] == "mods" for item in parts))

    def test_outer_wrapper_around_canonical_redmod_is_unwrapped(self):
        source = self.make_zip("DoubleWrappedRedmod", {
            "Release/mods/MyRedmod/info.json": "{}",
            "Release/mods/MyRedmod/archives/body.archive": HEADER,
            "Release/mods/MyRedmod/scripts/extra.reds": "module Extra\n",
        })
        result, complete = self.convert(source)
        self.assertTrue(complete)
        with zipfile.ZipFile(result) as z:
            names = set(z.namelist())
        self.assertIn("archive/pc/mod/body.archive", names)
        self.assertIn("r6/scripts/MyRedmod/extra.reds", names)
        self.assertFalse(any(name.startswith("Release/") for name in names))

    def test_wrapped_redmod_with_r6_sibling_is_unwrapped_together(self):
        source = self.make_zip("MixedWrapper", {
            "Release/mods/M/info.json": "{}",
            "Release/mods/M/scripts/a.reds": "module A\n",
            "Release/r6/tweaks/a.yaml": "- a: 1\n",
        })
        result, complete = self.convert(source)
        self.assertTrue(complete)
        with zipfile.ZipFile(result) as z:
            names = set(z.namelist())
        self.assertIn("r6/scripts/M/a.reds", names)
        self.assertIn("r6/tweaks/a.yaml", names)
        self.assertFalse(any(name.startswith("Release/") for name in names))

    def test_redmod_wrapper_with_only_info_and_unsupported_script_is_not_rewritten(self):
        source = self.make_zip("WeakInfo", {
            "M/info.json": "{}",
            "M/scripts/setup.py": "print(1)\n",
        })
        with zipfile.ZipFile(source) as z:
            parts = [parts for _, parts in mods.port_members(z)]
        self.assertIn(["M", "scripts", "setup.py"], parts)
        self.assertFalse(any(item[0] == "mods" for item in parts))
        with self.assertRaises(mods.ModError):
            self.convert(source)

    def test_redmod_wrapper_with_windows_installer_still_blocks_complete_package(self):
        source = self.make_zip("WrappedRuntime", {
            "M/info.json": "{}",
            "M/archives/body.archive": HEADER,
            "M/archives/installer.exe": b"MZ",
        })
        self.assertEqual(self.convert(source), (None, False))

    def test_redmod_wrapper_with_incomplete_marker_still_blocks_complete_package(self):
        source = self.make_zip("WrappedIncomplete", {
            "M/info.json": "{}",
            "M/archives/body.archive": HEADER,
            "M/NIGHTCITY-INCOMPLETE.txt": "partial\n",
        })
        self.assertEqual(self.convert(source), (None, False))

    def test_redmod_wrapper_file_directory_conflict_raises(self):
        source = self.make_zip("Conflict", {
            "Release": "x",
            "Release/mods/M/info.json": "{}",
            "Release/mods/M/scripts/a.reds": "module A\n",
        })
        with self.assertRaises(mods.ModError):
            self.convert(source)

    def test_unnamed_zip_stream_members_work(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            z.writestr("red4ext/plugins/Probe/Probe.dll", b"MZ")
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            parts = [parts for _, parts in mods.port_members(z)]
        self.assertEqual(parts, [["red4ext", "plugins", "Probe", "Probe.dll"]])


class LooseArchiveTest(ConvertBase):
    def test_loose_archives_are_organized(self):
        source = self.make_zip("Loose", {"body.archive": HEADER, "body.archive.xl": 'name = "body"\n'})
        result, complete = self.convert(source)
        self.assertTrue(complete)
        with zipfile.ZipFile(result) as z:
            names = z.namelist()
        self.assertIn("archive/Mac/mod/body.archive", names)
        self.assertIn("archive/Mac/mod/body.archive.xl", names)

    def test_wrapper_folder_is_stripped(self):
        source = self.make_zip("Wrapped", {"MyMod/archive/pc/mod/w.archive": HEADER})
        result, complete = self.convert(source)
        self.assertTrue(complete)
        with zipfile.ZipFile(result) as z:
            self.assertIn("archive/pc/mod/w.archive", set(z.namelist()))


class UnsupportedTest(ConvertBase):
    def test_windows_installer_blocks_conversion(self):
        source = self.make_zip("Packer", {"install.exe": b"MZ", "archive/pc/mod/x.archive": HEADER})
        result, complete = self.convert(source)
        self.assertFalse(complete)
        self.assertIsNone(result)


class ClassifyTest(ConvertBase):
    def classify(self, path):
        output = []
        with patch("builtins.print", lambda *args, **kwargs: output.append(" ".join(map(str, args)))):
            code = mods.mod_classify(path, self.root, None, "native")
        return code, "\n".join(output)

    def test_archive_mod_convertible(self):
        code, report = self.classify(self.make_zip("A", {"archive/pc/mod/a.archive": HEADER}))
        self.assertEqual(code, 0)

    def test_redmod_listed(self):
        code, report = self.classify(self.make_zip("R", {
            "mods/M/archives/a.archive": HEADER, "mods/M/info.json": b"{}"}))
        self.assertEqual(code, 0)
        self.assertIn("REDmod", report)

    def test_redmod_runtime_blocks_complete_package(self):
        z = self.make_zip("Runtime", {"mods/M/audio/b.bin": b"x", "mods/M/archives/a.archive": HEADER})
        self.assertEqual(self.classify(z)[0], 1)
        self.assertEqual(self.convert(z), (None, False))

    def test_script_installer_blocks_complete_package(self):
        z = self.make_zip("Script", {"install.bat": "echo", "archive/pc/mod/a.archive": HEADER})
        self.assertEqual(self.convert(z), (None, False))

    def test_installer_flagged(self):
        code, report = self.classify(self.make_zip("P", {"setup.exe": b"MZ"}))
        self.assertEqual(code, 1)
        self.assertIn("无法在 Mac 运行", report)


if __name__ == "__main__":
    unittest.main()
