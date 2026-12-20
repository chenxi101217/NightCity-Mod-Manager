"""The default test suite never downloads weights or touches a game directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "installer"), str(ROOT / "app")]
import ai_port
import bridge
import local_port as local


class LocalPortTest(unittest.TestCase):
    def test_adapter_identity(self):
        data = (ROOT / "training/port-lite.safetensors").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), local.ADAPTER_SHA)

    def test_no_network_and_no_source_write(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            text = "#include <Windows.h>\nvoid wait_a_bit() {\n    Sleep(91);\n}\n"
            src = directory / "Core.cpp"
            src.write_text(text)
            fake = Mock()
            fake.predict.return_value = "std::this_thread::sleep_for(std::chrono::milliseconds(91));"
            request = dict(command="local-preview", source=d, sourceFolder=d, profile="native")
            with patch.object(local, "load_model", return_value=fake), \
                 patch.object(subprocess, "run", side_effect=AssertionError("no subprocess")), \
                 patch.object(ai_port, "ask_model", side_effect=AssertionError("no external provider")), \
                 patch.object(local.mods, "find_game", side_effect=AssertionError("no game needed")):
                result = bridge.execute(request, None)
            self.assertEqual(src.read_text(), text)
            self.assertNotIn("aiDraft", result)
            self.assertIn("+#include <chrono>", result["details"][0])
            self.assertIn("-#include <Windows.h>", result["details"][0])
            self.assertIn("+    std::this_thread", result["details"][0])

    def test_untrusted_predictions(self):
        for line, proposal in [
            ("DWORD value = 12;", "std::uint32_t value = 13;"),
            ("DWORD age;", "std::uint32_t age;\nnew_call();"),
            ("void __cdecl OpenSettings() {", "void open_settings() {"),
            ("Sleep(0);", "std::this_thread::sleep_for(std::chrono::milliseconds(0));"),
            ("return GetCurrentProcessId();", "return 0;"),
            ("DWORD bits;", "BLOCK"),
            ("GetLastError();", "KEEP"),
        ]:
            self.assertIsNone(local.validate(line, proposal), proposal)

    def test_duplicate_lines_are_deduplicated_and_preserve_indentation(self):
        fake = Mock()
        fake.predict.return_value = "std::uint32_t value = 9;"
        files = {"A.cpp": "    DWORD value = 9;\n", "B.cpp": "DWORD value = 9;\n"}
        new, _, count, blocked = local.preview(files, lambda: fake)
        fake.predict.assert_called_once()
        self.assertEqual(count, 2)
        self.assertEqual(blocked, [])
        self.assertIn("\n    std::uint32_t", new["A.cpp"])

    def test_comments_macros_and_unknown_calls_are_not_rewritten(self):
        files = {"A.cpp": '// Sleep(999);\n#define COUNT DWORD\nGetLastError();\nconst char *text = "Sleep(1);";\n'}
        new, diff, count, blocked = local.preview(files, lambda: self.fail("no inference"))
        self.assertTrue(blocked)
        self.assertEqual((new, diff, count), (files, "", 0))

    def test_copyright_comments_literals_and_missing_final_newline(self):
        fake = Mock()
        fake.predict.return_value = "std::uint32_t depth = 9;"
        text = '/* License\n Sleep(23);\n*/\nconst char *s = "DWORD";\nDWORD depth = 9; // depth'
        new, diff, count, blocked = local.preview({"A.cpp": text}, lambda: fake)
        self.assertEqual((count, blocked), (1, []))
        self.assertTrue(new["A.cpp"].endswith("std::uint32_t depth = 9; // depth"))
        self.assertEqual(diff.count("\\ No newline at end of file"), 2)
        fake.predict.assert_called_once_with("DWORD depth = 9;")

    def test_export_preserves_crlf(self):
        fake = Mock()
        fake.predict.return_value = "std::uint32_t value = 9;"
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.cpp"
            path.write_bytes(b"DWORD value = 9;\r\n")
            original = ai_port.project(Path(d))
            new, diff, _, _ = local.preview(original, lambda: fake)
            self.assertEqual(new["source.cpp"], "#include <cstdint>\r\nstd::uint32_t value = 9;\r\n")
            self.assertIn("-DWORD value = 9;\r\n", diff)

    def test_no_model_for_portable_file(self):
        self.assertEqual(local.preview({"A.cpp": "int value = 9;\n"}, lambda: self.fail())[2:], (0, []))

    def test_standalone_zip_draft_binds_original_files_and_archive(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            src = folder / "Main.cpp"
            src.write_text("DWORD sample = 1;\n")
            archive = folder / "Sample.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("red4ext/plugins/Sample/Sample.dll", b"sample")
            request = dict(sourceFolder=d, zip=str(archive))
            fake = Mock()
            fake.predict.return_value = "std::uint32_t sample = 1;"
            with patch.object(local, "load_model", return_value=fake), \
                 patch.object(local.mods, "check_game", return_value=(None, {"uuid": "fixture"})):
                result = local.propose(request, folder)
                self.assertIn("std::uint32_t", result["aiDraft"]["files"]["Main.cpp"])
                src.write_text("DWORD sample = 2;\n")
                with self.assertRaises(local.mods.ModError):
                    ai_port.context({**request, "aiDraft": result["aiDraft"]}, folder)
                src.write_text("DWORD sample = 1;\nGetLastError();\n")
                report = local.propose(request, folder)
                self.assertNotIn("aiDraft", report)
                self.assertIn("Main.cpp:2", report["blockers"])

    def test_wrong_digest_never_loads_model(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "a").write_bytes(b"bad")
            with patch.object(local, "HASHES", {"a": ("0"*64, 3)}):
                self.assertFalse(local.available(folder, True))
                with patch.object(local, "paths", return_value=(folder, folder / "a")):
                    with self.assertRaises(local.mods.ModError):
                        local.load_model()

    def test_download_is_explicit_and_rejects_invalid_content(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            def fake(args, **kwargs):
                Path(args[args.index("--output") + 1]).write_bytes(b"bad")
                return subprocess.CompletedProcess(args, 0)
            with patch.object(local, "store", return_value=folder), \
                 patch.object(local, "HASHES", {"a": ("0"*64, 3)}), \
                 patch.object(subprocess, "run", side_effect=fake):
                with self.assertRaises(local.mods.ModError):
                    local.fetch()
                self.assertFalse((folder / "a").exists())

    def test_limit_before_inference(self):
        code = "\n".join(f"DWORD v{i};" for i in range(129))
        with self.assertRaises(local.mods.ModError):
            local.preview({"A.cpp": code}, lambda: self.fail())
