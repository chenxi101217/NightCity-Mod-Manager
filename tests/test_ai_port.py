"""AI drafts are bound to their inputs and cannot edit outside the source snapshot."""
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
