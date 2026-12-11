"""Security and robustness regressions for port sharing and AI reply handling."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import os
os.environ["NIGHTCITY_LANG"] = "zh"

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "installer"))

import ai_port
import cp2077_mods as mods


class ImportSafetyTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def make_port_zip(self, plugin, entries):
        archive = self.root / "port.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("manifest.json", json.dumps({"plugin": plugin}))
            for name, data in entries.items():
                z.writestr(name, data)
        return archive

    def test_traversal_plugin_name_rejected(self):
        for bad in ("../escaped-plugin", "/tmp/abs", "a/b", "..", ""):
            archive = self.make_port_zip(bad, {"source/Main.cpp": "int main;"})
            ports_root = self.root / "ports"
            with patch.object(ai_port.mods, "user_ports_dir", return_value=ports_root):
                with self.assertRaises(mods.ModError):
                    ai_port.import_port({"zip": str(archive)})

    def test_valid_port_imports_into_kit(self):
        archive = self.make_port_zip("SafePlugin", {"source/Main.cpp": "int main;"})
        ports_root = self.root / "ports"
        with patch.object(ai_port.mods, "user_ports_dir", return_value=ports_root):
            result = ai_port.import_port({"zip": str(archive)})
        self.assertTrue((Path(result["path"]) / "source/Main.cpp").is_file())


class ManifestHardeningTest(unittest.TestCase):
    def test_manifest_cannot_override_dir(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        kit = Path(temp.name) / "kit"
        port = kit / "ports" / "Thing"
        (port / "source").mkdir(parents=True)
        (port / "source" / "Main.cpp").write_text("int main;", encoding="utf-8")
        (port / "manifest.json").write_text(json.dumps({
            "plugin": "Thing", "dir": "/tmp/evil", "dylib": "../../evil.dylib"}), encoding="utf-8")
        ports = mods.find_ports(kit)
        self.assertEqual(ports["thing"]["dir"], port)
        self.assertIn("thing", ports)

    def test_non_dict_manifest_skipped(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        kit = Path(temp.name) / "kit"
        (kit / "ports" / "Bad").mkdir(parents=True)
        (kit / "ports" / "Bad" / "manifest.json").write_text("[]", encoding="utf-8")
        self.assertEqual(mods.find_ports(kit), {})

    def test_invalid_plugin_name_skipped(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        kit = Path(temp.name) / "kit"
        (kit / "ports" / "Bad").mkdir(parents=True)
        (kit / "ports" / "Bad" / "manifest.json").write_text(
            json.dumps({"plugin": "../escape"}), encoding="utf-8")
        self.assertEqual(mods.find_ports(kit), {})


class AiReplyHardeningTest(unittest.TestCase):
    def test_files_type_error_is_mod_error(self):
        with self.assertRaises(mods.ModError):
            ai_port.collect_batch({}, {"summary": "x", "blockers": [], "files": ["a.cpp"]})
        with self.assertRaises(mods.ModError):
            ai_port.collect_batch({}, {"summary": "x", "blockers": [], "files": "Main.cpp"})

    def test_salvage_keeps_pending_list(self):
        """A truncated reply must not wipe the pending file list of an earlier round."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        source = root / "library"
        source.mkdir()
        archive = root / "mod.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.dll", b"fixture")
            z.writestr("red4ext/plugins/Process/Scripts/Process.reds",
                       "module Process\npublic native func GetProcessId() -> Int32;\n")
        main = ("#include <RED4ext/RED4ext.hpp>\n"
                "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* i) {}\n"
                "RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() { return 1; }\n"
                "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle h, "
                "RED4ext::v1::EMainReason r, const RED4ext::v1::Sdk* s) { return true; }\n")
        first = dict(summary="part", blockers=[], pending=[{"path": "A.cpp"}],
                     files={"Main.cpp": main})
        truncated = ('{"summary": "part", "file": {"path": "Natives.cpp", "content": '
                     + json.dumps("// unit\n") + '}, "pending": [{"path": "A.cpp"')
        final = dict(summary="done", blockers=[], pending=[], files={"A.cpp": "// a\n"})
        replies = [first, ai_port.ReplyTruncated("truncated", content=truncated, used=16384, limit=16384), final]
        snapshots = []

        def respond(request, payload, system=None):
            snapshots.append(dict(payload))
            answer = replies[len(snapshots) - 1]
            if isinstance(answer, Exception):
                raise answer
            return answer

        lib = root / "Process.dylib"
        lib.write_bytes(b"fixture")
        game = patch.object(ai_port.mods, "check_game",
                            return_value=(None, {"uuid": "7D7382D0-EADD-36F0-BA1C-CEBEC1D5BEBC",
                                                 "version": "2.5.0"}))
        game.start()
        self.addCleanup(game.stop)
        verdict = patch.object(ai_port.mods, "support_verdict", return_value=("ok", "matches"))
        verdict.start()
        self.addCleanup(verdict.stop)
        with patch.object(ai_port, "ask_model", side_effect=respond), \
             patch.object(ai_port, "reds_material",
                          return_value=(["red4ext", "plugins", "Process", "Process.dll"],
                                        [{"name": "GetProcessId", "decl": "GetProcessId()"}], {}, [])), \
             patch.object(ai_port, "sdk_headers", return_value=root), \
             patch.object(ai_port, "sdk_index", return_value=[]), \
             patch.object(ai_port, "example_files", return_value={}), \
             patch.object(ai_port.mods, "port_kit", return_value=root), \
             patch.object(ai_port, "compile_files",
                          return_value=dict(ok=True, diagnostics="", lib=lib)), \
             patch.object(ai_port, "save_generated_port", return_value=root / "project"), \
             patch.object(ai_port, "make_paired_package", return_value=root / "paired.zip"), \
             patch.object(ai_port.mods, "port_package", return_value=(root / "out.zip", True)):
            ai_port.generate(dict(zip=str(archive), provider="LM Studio", aiModel="m", rounds=2),
                             root, source)
        self.assertEqual(len(snapshots), 3)
        # Third request must still ask for the pending file from round 1.
        self.assertIn("A.cpp", snapshots[2]["pending"])
        self.assertIn("Natives.cpp", snapshots[2]["current_files"])


if __name__ == "__main__":
    unittest.main()


class PrivacyTest(unittest.TestCase):
    """API keys stay in memory and AI actions ask for consent first."""

    def source(self):
        return (ROOT / "app/NightCity.swift").read_text(encoding="utf-8")

    def test_api_key_not_persisted(self):
        source = self.source()
        for line in source.splitlines():
            if "aiKey" in line:
                self.assertNotIn("UserDefaults", line, f"API key must not be persisted: {line.strip()}")

    def test_key_cleared_on_provider_switch(self):
        source = self.source()
        self.assertIn('model.aiKey = ""', source)

    def test_ai_requires_consent(self):
        source = self.source()
        self.assertIn('pendingAIConsent', source)
        self.assertIn('grantAIConsent', source)
        self.assertIn('aiConsent', source)
