"""AI drafts are bound to their inputs and cannot edit outside the source snapshot."""
import json
import os
os.environ.setdefault("NIGHTCITY_LANG", "zh")  # deterministic messages, independent of import order
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
import ai_port


class DraftTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cpp = self.root / "Main.cpp"
        self.cpp.write_text("int process() { return GetCurrentProcessId(); }\n")
        archive = self.root / "release.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Process/Process.dll", b"fixture")
        self.request = dict(sourceFolder=str(self.root), zip=str(archive))
        game = patch.object(ai_port.mods, "check_game", return_value=(None, {"uuid": "fixture"}))
        game.start()
        self.addCleanup(game.stop)

    def propose(self, replacement, **fields):
        edit = dict(path="Main.cpp", before="return GetCurrentProcessId();", after=replacement)
        response = dict(summary="test", blockers=[], edits=[edit])
        with patch.object(ai_port, "ask_model", return_value=response):
            return ai_port.propose(dict(self.request, **fields), self.root)

    def test_review_and_stale_input(self):
        answer = self.propose("return getpid();")
        self.assertIn("+int process()", answer["details"][0])
        self.assertIn("GetCurrentProcessId", self.cpp.read_text())
        self.cpp.write_text("int changed;")
        with self.assertRaises(ai_port.mods.ModError):
            self.propose("return getpid();", aiDraft=answer["aiDraft"])

    def test_obvious_stub_is_blocked(self):
        with self.assertRaises(ai_port.mods.ModError):
            self.propose("return true;")

    def test_retry_uses_previous_draft_and_diagnostic(self):
        first = self.propose("return getpid();")
        request = dict(self.request, aiDraft=first["aiDraft"], diagnostics="use of undeclared identifier getpid")
        with patch.object(ai_port, "ask_model", return_value=dict(summary="fix", blockers=[], edits=[
                dict(path="Main.cpp", before="int process()", after="#include <unistd.h>\nint process()")])) as model:
            repaired = ai_port.propose(request, self.root)
        self.assertIn("return getpid()", model.call_args.args[1]["sources"]["Main.cpp"])
        self.assertIn("undeclared", model.call_args.args[1]["diagnostics"])
        self.assertIn("unistd.h", repaired["aiDraft"]["files"]["Main.cpp"])

    def test_outside_file_rejected(self):
        with patch.object(ai_port, "ask_model", return_value=dict(summary="test", blockers=[], edits=[
                dict(path="../outside.cpp", before="x", after="y")])):
            with self.assertRaises(ai_port.mods.ModError):
                ai_port.propose(self.request, self.root)

    def test_cloud_transport_keeps_key_out_of_argv_and_payload(self):
        from types import SimpleNamespace
        import json
        auth_paths = []
        def respond(argv, **options):
            auth = Path(next(a[1:] for a in argv if a.startswith("@") and a != "@-"))
            auth_paths.append(auth)
            self.assertEqual(auth.read_text(), "Authorization: Bearer fixture-key")
            self.assertNotIn("fixture-key", repr(argv) + options["input"])
            self.assertEqual(argv[-1], "https://api.deepseek.com/chat/completions")
            fields = json.loads(options["input"])
            self.assertEqual(fields["response_format"], {"type": "json_object"})
            return SimpleNamespace(returncode=0, stdout='{"choices":[{"message":{"content":"{}"}}]}\n200')
        with patch.object(ai_port.subprocess, "run", side_effect=respond):
            response = ai_port.ask_model(dict(provider="DeepSeek", aiModel="fixture", apiKey="fixture-key"), {})
        self.assertEqual(response, {})
        self.assertFalse(auth_paths[0].exists())


class PortShareTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "out"
        self.out.mkdir()
        self.user_ports = self.root / "user-ports"

    def make_project(self, manifest, files):
        project = Path(tempfile.mkdtemp(dir=self.root))
        (project / "source").mkdir(parents=True)
        (project / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        for rel, text in files.items():
            target = project / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return project

    def export(self, project):
        return ai_port.export_port({"project": str(project), "output": str(self.out)})["path"]

    def import_zip(self, zip_path, replace=None):
        request = {"zip": zip_path}
        if replace is not None:
            request["replace"] = replace
        with patch.object(ai_port.mods, "user_ports_dir", return_value=self.user_ports):
            return ai_port.import_port(request)

    def test_export_includes_cmake_and_docs(self):
        project = self.make_project({"plugin": "Demo", "id": "demo"}, {
            "source/CMakeLists.txt": "cmake_minimum_required(VERSION 3.21)\n",
            "source/Main.cpp": "int main() { return 0; }\n",
            "source/README.md": "read me\n",
            "reference/demo.reds": "module Demo\n",
        })
        exported = self.export(project)
        with ZipFile(exported) as z:
            names = set(z.namelist())
        self.assertIn("manifest.json", names)
        self.assertIn("source/CMakeLists.txt", names)
        self.assertIn("source/Main.cpp", names)
        self.assertIn("source/README.md", names)
        self.assertIn("reference/demo.reds", names)

    def test_v2_manifest_roundtrip(self):
        manifest = {
            "schema": 2, "id": "demo-plugin", "plugin": "DemoPlugin",
            "mod": "Demo Plugin", "mod_version": "1.0.0", "game_version": "2.5.0",
            "dylib": "DemoPlugin.dylib",
            "dll_sha256": ["ab" * 32],
            "match": {"dll_sha256": ["ab" * 32],
                      "interface": {"algorithm": "nightcity-native-surface/v2",
                                    "sha256": "cd" * 32, "count": 19}},
            "dependencies": ["red4ext"],
            "license": "MIT", "notice": "notice text",
        }
        project = self.make_project(manifest, {
            "source/CMakeLists.txt": "cmake_minimum_required(VERSION 3.21)\n",
            "source/Main.cpp": "int main() { return 0; }\n",
            "reference/DemoPluginLib.reds": "module DemoPluginLib\n",
        })
        imported = self.import_zip(self.export(project))
        installed = json.loads((Path(imported["path"]) / "manifest.json").read_text())
        self.assertEqual(installed["schema"], 2)
        self.assertEqual(installed["id"], "demo-plugin")
        self.assertEqual(installed["plugin"], "DemoPlugin")
        self.assertEqual(installed["dll_sha256"], ["ab" * 32])
        self.assertEqual(installed["match"]["interface"]["count"], 19)
        self.assertEqual(installed["dependencies"], ["red4ext"])
        self.assertEqual(installed["license"], "MIT")
        self.assertEqual(installed["notice"], "notice text")
        self.assertEqual(Path(imported["path"]).name, "demo-plugin")
        self.assertTrue((Path(imported["path"]) / "source" / "CMakeLists.txt").is_file())

    def test_legacy_flat_layout_importable(self):
        archive = self.root / "flat.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("manifest.json", json.dumps({"plugin": "Flat"}))
            z.writestr("CMakeLists.txt", "cmake_minimum_required(VERSION 3.21)\n")
            z.writestr("Main.cpp", "int main() { return 0; }\n")
        result = self.import_zip(str(archive))
        self.assertTrue((Path(result["path"]) / "source" / "Main.cpp").is_file())
        self.assertTrue((Path(result["path"]) / "source" / "CMakeLists.txt").is_file())

    def test_replace_requires_explicit_flag(self):
        project = self.make_project({"plugin": "Demo", "id": "demo"}, {
            "source/Main.cpp": "int v1; \n"})
        exported = self.export(project)
        self.import_zip(exported)
        with self.assertRaises(ai_port.mods.ModError) as caught:
            self.import_zip(exported)
        self.assertIn("已存在", str(caught.exception))
        (project / "source" / "Main.cpp").write_text("int v2; \n")
        replaced = self.import_zip(self.export(project), replace=True)
        self.assertEqual((Path(replaced["path"]) / "source" / "Main.cpp").read_text(), "int v2; \n")
        leftovers = [p.name for p in self.user_ports.iterdir()
                     if p.name.startswith((".staging-", ".backup-"))]
        self.assertEqual(leftovers, [])

    def test_unsafe_id_rejected(self):
        for bad_id in ("../evil", "a/b", "a b", ".hidden", "-leading", ".."):
            project = self.make_project({"plugin": "Demo", "id": bad_id}, {
                "source/Main.cpp": "int main() { return 0; }\n"})
            with self.subTest(id=bad_id):
                with self.assertRaises(ai_port.mods.ModError):
                    self.import_zip(self.export(project))

    def test_traversal_member_rejected(self):
        archive = self.root / "evil.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("manifest.json", json.dumps({"plugin": "Demo", "id": "demo"}))
            z.writestr("../evil.cpp", "int main;")
            z.writestr("source/Main.cpp", "int main;")
        with self.assertRaises(ai_port.mods.ModError):
            self.import_zip(str(archive))
