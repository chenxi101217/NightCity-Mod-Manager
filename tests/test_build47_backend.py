"""Build 47 backend hardening regression tests.

Covers the P1 compile-fix path-traversal bypass (single ``file`` vs plural
``files``) and the P2-8 experimental-package warning. Everything is offline:
no real compiler, no network, no game access.
"""
import os
os.environ.setdefault("NIGHTCITY_LANG", "zh")  # deterministic messages, independent of import order
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
sys.path.insert(0, str(ROOT / "app"))
import ai_port  # noqa: E402
import bridge  # noqa: E402
import mod_export  # noqa: E402


VALID_CPP = (
    "#include <RED4ext/RED4ext.hpp>\n"
    "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::PluginHandle aHandle, "
    "RED4ext::EMainReason aReason) {\n    return true;\n}\n"
    "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::PluginInfo* aInfo) "
    "{ aInfo->name = \"Process\"; }\n"
    "RED4EXT_C_EXPORT void RED4EXT_CALL Supports(RED4ext::PluginInfo* aInfo) "
    "{ aInfo->name = \"Process\"; }\n"
)


class FixRoundMergeTest(unittest.TestCase):
    """The compile-fix round merges single `file` + plural `files` then validates both."""

    def test_single_file_traversal_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.collect_batch({}, {"summary": "fix",
                                       "file": {"path": "../evil.cpp", "content": "int x;\n"}})

    def test_single_file_absolute_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.collect_batch({}, {"summary": "fix",
                                       "file": {"path": "/tmp/evil.cpp", "content": "int x;\n"}})

    def test_single_file_backslash_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.collect_batch({}, {"summary": "fix",
                                       "file": {"path": "..\\evil.cpp", "content": "int x;\n"}})

    def test_single_file_bad_suffix_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.collect_batch({}, {"summary": "fix",
                                       "file": {"path": "evil.exe", "content": "MZ\x00"}})

    def test_plural_files_traversal_still_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.collect_batch({}, {"summary": "fix",
                                       "files": {"../evil.cpp": "int x;\n"}})

    def test_legal_single_file_merges(self):
        merged, pending, summary, notes = ai_port.collect_batch(
            {"Main.cpp": "int old;\n"},
            {"summary": "fix", "file": {"path": "Main.cpp", "content": "int new;\n"}})
        self.assertEqual(merged["Main.cpp"], "int new;\n")
        self.assertEqual(pending, [])

    def test_single_and_plural_merged_together(self):
        merged, _, _, _ = ai_port.collect_batch(
            {}, {"summary": "x",
                 "file": {"path": "Main.cpp", "content": "int m;\n"},
                 "files": {"Header.hpp": "int h;\n"}})
        self.assertIn("Main.cpp", merged)
        self.assertIn("Header.hpp", merged)


class WriteBoundaryTest(unittest.TestCase):
    """_write_source_tree / compile_files / save_generated_port refuse escapes."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dest = self.root / "dest"

    def test_traversal_paths_rejected(self):
        for bad in ("../evil.cpp", "a/../../evil.cpp", "/abs/evil.cpp", "..\\evil.cpp",
                    "sub/../evil.cpp"):
            with self.subTest(path=bad):
                with self.assertRaises(ai_port.mods.ModError):
                    ai_port._write_source_tree(self.dest, {bad: "int x;\n"})

    def test_bad_suffix_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port._write_source_tree(self.dest, {"evil.exe": "MZ"})

    def test_no_escape_write(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port._write_source_tree(self.dest, {"../evil.cpp": "int x;\n"})
        self.assertFalse((self.root / "evil.cpp").exists())

    def test_legal_write(self):
        ai_port._write_source_tree(self.dest, {"src/Main.cpp": "int x;\n"})
        self.assertTrue((self.dest / "src" / "Main.cpp").is_file())

    def test_symlink_escape_rejected(self):
        self.dest.mkdir()
        outside = self.root / "outside"
        outside.mkdir()
        (self.dest / "link").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ai_port.mods.ModError):
            ai_port._write_source_tree(self.dest, {"link/evil.cpp": "int x;\n"})
        self.assertFalse((outside / "evil.cpp").exists())

    def test_compile_files_traversal_rejected(self):
        with patch.object(ai_port, "sdk_headers", return_value=self.root):
            with self.assertRaises(ai_port.mods.ModError):
                ai_port.compile_files({"../evil.cpp": "int x;\n"}, "X.dylib", self.root)

    def test_save_generated_port_traversal_rejected(self):
        archive = self.root / "release.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.reds",
                       "public native func Hello() -> Void;\n")
        base = self.root / "project"
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.save_generated_port(base, "Process",
                                        ["red4ext", "plugins", "Process", "Process.dll"],
                                        {"../evil.cpp": "int x;\n"}, archive)
        self.assertFalse((self.root / "evil.cpp").exists())

    def test_save_generated_port_legal_write(self):
        archive = self.root / "release.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.reds",
                       "public native func Hello() -> Void;\n")
        base = self.root / "project"
        ai_port.save_generated_port(base, "Process",
                                    ["red4ext", "plugins", "Process", "Process.dll"],
                                    {"src/Main.cpp": "int x;\n"}, archive)
        self.assertTrue((base / "source" / "src" / "Main.cpp").is_file())
        self.assertTrue((base / "manifest.json").is_file())

    def test_save_generated_port_symlink_source_refused(self):
        base = self.root / "project"
        base.mkdir()
        outside = self.root / "outside"
        outside.mkdir()
        (base / "source").symlink_to(outside, target_is_directory=True)
        archive = self.root / "release.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.reds", "public native func H() -> Void;\n")
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.save_generated_port(base, "Process",
                                        ["red4ext", "plugins", "Process", "Process.dll"],
                                        {"Main.cpp": "int x;\n"}, archive)
        self.assertEqual(list(outside.iterdir()), [])

    def test_save_generated_port_symlink_parent_refused(self):
        outside = self.root / "real-parent"
        outside.mkdir()
        link_parent = self.root / "link-parent"
        link_parent.symlink_to(outside, target_is_directory=True)
        base = link_parent / "project"
        archive = self.root / "release.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.reds", "public native func H() -> Void;\n")
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.save_generated_port(base, "Process",
                                        ["red4ext", "plugins", "Process", "Process.dll"],
                                        {"Main.cpp": "int x;\n"}, archive)
        self.assertEqual(list(outside.iterdir()), [])

    def test_save_generated_port_preserves_previous_on_failure(self):
        archive = self.root / "release.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.reds", "public native func H() -> Void;\n")
        base = self.root / "project"
        ai_port.save_generated_port(base, "Process",
                                    ["red4ext", "plugins", "Process", "Process.dll"],
                                    {"Main.cpp": "int x;\n"}, archive)
        marker = base / "manifest.json"
        original = marker.read_text()
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.save_generated_port(base, "Process",
                                        ["red4ext", "plugins", "Process", "Process.dll"],
                                        {"../evil.cpp": "int x;\n"}, archive)
        self.assertTrue(marker.is_file())
        self.assertEqual(marker.read_text(), original)
        self.assertTrue((base / "source" / "Main.cpp").is_file())
        self.assertEqual(list(self.root.rglob("evil.cpp")), [])

    def test_save_generated_port_resave_swaps_atomically(self):
        archive = self.root / "release.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.reds", "public native func H() -> Void;\n")
        base = self.root / "project"
        ai_port.save_generated_port(base, "Process",
                                    ["red4ext", "plugins", "Process", "Process.dll"],
                                    {"Main.cpp": "int old;\n"}, archive)
        ai_port.save_generated_port(base, "Process",
                                    ["red4ext", "plugins", "Process", "Process.dll"],
                                    {"Main.cpp": "int new;\n"}, archive)
        self.assertEqual((base / "source" / "Main.cpp").read_text(), "int new;\n")
        self.assertTrue((base / "manifest.json").is_file())
        leftovers = [p.name for p in self.root.iterdir()
                     if p.name.startswith((".staging-", ".backup-"))]
        self.assertEqual(leftovers, [])


class GenerateFixRoundTest(unittest.TestCase):
    """The generate() compile-fix round routes a malicious single `file` through validation."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "out"
        archive = self.root / "release.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.dll", b"fixture")
            z.writestr("red4ext/plugins/Process/Process.reds",
                       "public native func Hello() -> Void;\n")
        self.request = {"zip": str(archive), "rounds": 1, "output": str(self.out)}

    def test_fix_round_traversal_rejected(self):
        responses = [
            {"summary": "port", "file": {"path": "Main.cpp", "content": VALID_CPP}},
            {"summary": "fix", "file": {"path": "../evil.cpp", "content": "int x;\n"}},
        ]
        compile_mock = patch.object(ai_port, "compile_files",
                                    return_value={"ok": False, "diagnostics": "boom", "lib": None})
        save_mock = patch.object(ai_port, "save_generated_port")
        package_mock = patch.object(ai_port, "make_paired_package")
        env = (
            patch.object(ai_port.mods, "check_game",
                         return_value=(None, {"uuid": "fixture", "version": "2.0"})),
            patch.object(ai_port.mods, "support_verdict", return_value=("ok", "")),
            patch.object(ai_port.mods, "red4ext_info", return_value={}),
            patch.object(ai_port.mods, "port_kit", return_value=self.root),
            patch.object(ai_port, "sdk_headers", return_value=self.root),
            patch.object(ai_port, "sdk_index", return_value=[]),
            patch.object(ai_port, "example_files", return_value={}),
        )
        ask = patch.object(ai_port, "ask_model", side_effect=responses)
        with compile_mock as cm, save_mock as sm, package_mock as pm, ask, env[0], env[1], \
                env[2], env[3], env[4], env[5], env[6]:
            with self.assertRaises(ai_port.mods.ModError) as ctx:
                ai_port.generate(self.request, self.root, self.root)
        # Must be the path-validation error, NOT "reached max rounds" — the latter
        # is what the pre-fix implementation surfaced via the single-file bypass.
        self.assertIn("越界路径", str(ctx.exception))
        self.assertNotIn("达到最大轮数", str(ctx.exception))
        # The malicious single-file path must never reach a compile, a write, or a package.
        self.assertEqual(cm.call_count, 1)
        for call in cm.call_args_list:
            self.assertNotIn("../evil.cpp", call.args[0])
        sm.assert_not_called()
        pm.assert_not_called()
        self.assertEqual(list(self.root.rglob("evil.cpp")), [])


class BridgeScanTest(unittest.TestCase):
    """An empty source folder must yield an empty package list, not an exception."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name)

    def test_catalog_empty_returns_list(self):
        self.assertEqual(bridge.catalog(self.source, [], None, "native"), [])

    def test_scan_empty_source_returns_empty_packages(self):
        request = {"command": "scan", "profile": "native",
                   "source": str(self.source), "files": []}
        with patch.object(bridge.installer, "find_game", return_value=None):
            result = bridge.execute(request, None)
        self.assertFalse(result["ok"])
        self.assertEqual(result["packages"], [])
        self.assertIn("没有找到 ZIP", result["message"])


if __name__ == "__main__":
    unittest.main()
