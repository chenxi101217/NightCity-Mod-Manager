"""AI-generated ports stay inside the project, follow the SDK contract and reach the loader check."""
import json
import os
os.environ["NIGHTCITY_LANG"] = "zh"  # assertions below use the Chinese UI strings
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
import ai_port


def make_zip(root, with_reds=True):
    archive = root / "release.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("red4ext/plugins/Process/Process.dll", b"fixture")
        if with_reds:
            z.writestr("red4ext/plugins/Process/Scripts/Process.reds",
                       "module Process\npublic native func GetProcessId() -> Int32;\n")
    return archive


class ValidateTest(unittest.TestCase):
    def test_valid_tree_accepted(self):
        files = ai_port.validate_generated({
            "summary": "port", "blockers": [],
            "files": {
                "Main.cpp": (
                    "#include <RED4ext/RED4ext.hpp>\n"
                    "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* i) {}\n"
                    "RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() { return 1; }\n"
                    "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle h, "
                    "RED4ext::v1::EMainReason r, const RED4ext::v1::Sdk* s) { return true; }\n"),
            },
        }, "Process")
        self.assertIn("Main.cpp", files)

    def test_traversal_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.validate_generated({"summary": "", "blockers": [],
                                        "files": {"../evil.cpp": "int x;"}}, "Process")

    def test_forbidden_pattern_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.validate_generated({"summary": "", "blockers": [],
                                        "files": {"Main.cpp": "#include <RED4ext/RED4ext.hpp>\nsystem(\"rm -rf /\");"}},
                                       "Process")

    def test_missing_exports_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.validate_generated({"summary": "", "blockers": [],
                                        "files": {"Main.cpp": "int x;"}}, "Process")

    def test_blockers_raise(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.validate_generated({"summary": "blocked", "blockers": ["no address"],
                                        "files": {}}, "Process")


class MaterialTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_surface_extracted(self):
        archive = make_zip(self.root)
        dll, surface, scripts, layout = ai_port.reds_material(archive)
        self.assertEqual(dll[2], "Process")
        self.assertEqual(len(surface), 1)
        self.assertEqual(surface[0]["name"], "GetProcessId")
        self.assertIn("public native func GetProcessId", scripts["red4ext/plugins/Process/Scripts/Process.reds"])

    def test_missing_reds_rejected(self):
        archive = make_zip(self.root, with_reds=False)
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.reds_material(archive)


class GenerateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = make_zip(self.root)
        self.source = self.root / "library"
        self.source.mkdir()
        self.request = dict(zip=str(self.archive), sourceFolder=str(self.source), provider="LM Studio",
                            aiModel="test-model", rounds=2)
        game = patch.object(ai_port.mods, "check_game",
                            return_value=(None, {"uuid": "7D7382D0-EADD-36F0-BA1C-CEBEC1D5BEBC",
                                                 "version": "2.5.0"}))
        game.start()
        self.addCleanup(game.stop)
        verdict = patch.object(ai_port.mods, "support_verdict", return_value=("ok", "matches"))
        verdict.start()
        self.addCleanup(verdict.stop)

    def respond(self, files, summary="port", blockers=None):
        return dict(summary=summary, blockers=blockers or [], files=files)

    def minimal_files(self, extra=""):
        return {
            "Main.cpp": (
                "#include <RED4ext/RED4ext.hpp>\n"
                + extra +
                "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* i) {}\n"
                "RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() { return 1; }\n"
                "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle h, "
                "RED4ext::v1::EMainReason r, const RED4ext::v1::Sdk* s) { return true; }\n"),
        }

    def test_rounds_and_project(self):
        responses = iter([
            self.respond(self.minimal_files(extra="int broken() { return undeclared_symbol; }\n")),
            self.respond(self.minimal_files()),
        ])
        lib = self.root / "Process.dylib"
        lib.write_bytes(b"fixture")
        with patch.object(ai_port, "ask_model",
                          side_effect=lambda request, payload, system=ai_port.PROMPT: next(responses)), \
             patch.object(ai_port, "compile_files",
                          side_effect=[dict(ok=False, diagnostics="use of undeclared identifier", lib=None),
                                       dict(ok=True, diagnostics="", lib=lib)]), \
             patch.object(ai_port.mods, "port_package", return_value=(self.root / "out.zip", True)) as packaged:
            answer = ai_port.generate(self.request, self.root, self.source)
        self.assertEqual(packaged.call_args.args[1], self.source / "ai-builds")
        joined = "\n".join(answer["details"])
        self.assertIn("第 1 轮", joined)
        self.assertIn("第 2 轮", joined)
        self.assertTrue(any("已生成" in line for line in answer["details"]))
        project = Path(answer["portProject"])
        self.assertTrue((project / "source/Main.cpp").is_file())
        manifest = __import__("json").loads((project / "manifest.json").read_text())
        self.assertTrue(manifest["generated"])
        self.assertTrue((project / "reference/Process.reds").is_file())

    def test_diagnostics_sent_back(self):
        snapshots = []
        responses = iter([
            self.respond(self.minimal_files(extra="int broken() { return undeclared_symbol; }\n")),
            self.respond(self.minimal_files()),
        ])
        lib = self.root / "Process.dylib"
        lib.write_bytes(b"fixture")

        def record(request, payload, system=ai_port.PROMPT):
            snapshots.append(dict(payload))  # copy: payload is mutated across rounds
            return next(responses)

        with patch.object(ai_port, "ask_model", side_effect=record), \
             patch.object(ai_port, "compile_files",
                          side_effect=[dict(ok=False, diagnostics="undeclared identifier", lib=None),
                                       dict(ok=True, diagnostics="", lib=lib)]), \
             patch.object(ai_port.mods, "port_package", return_value=(self.root / "out.zip", True)):
            ai_port.generate(self.request, self.root, self.source)
        self.assertEqual(snapshots[0]["diagnostics"], "")
        self.assertIn("undeclared", snapshots[1]["diagnostics"])
        self.assertIn("Main.cpp", snapshots[1]["current_files"])

    def test_max_rounds_failure(self):
        with patch.object(ai_port, "ask_model",
                          side_effect=lambda request, payload, system=ai_port.PROMPT:
                          self.respond(self.minimal_files())), \
             patch.object(ai_port, "compile_files",
                          return_value=dict(ok=False, diagnostics="still broken", lib=None)):
            with self.assertRaises(ai_port.mods.ModError):
                ai_port.generate(self.request, self.root, self.source)

    def test_version_mismatch_blocked(self):
        with patch.object(ai_port.mods, "support_verdict", return_value=("mismatch", "version")):
            with self.assertRaises(ai_port.mods.ModError):
                ai_port.generate(self.request, self.root, self.source)


if __name__ == "__main__":
    unittest.main()


class LargeScriptTest(unittest.TestCase):
    """Large REDscript files must not abort analysis: declarations stay complete, payload is trimmed."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def make_large_zip(self):
        filler = "\n".join(f"func filler_{i}() -> Void {{ let x = {i}; }}" for i in range(8000))
        archive = self.root / "large.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("red4ext/plugins/Big/Big.dll", b"fixture")
            z.writestr("red4ext/plugins/Big/Scripts/BigLib.reds",
                       "module Big\npublic native func GetBigValue() -> Int32;\n")
            z.writestr("red4ext/plugins/Big/Scripts/BigData.reds", filler + "\n")
            z.writestr("red4ext/plugins/Big/Scripts/BigUse.reds",
                       "module Big\npublic class User {\n\tpublic func Run() -> Void {\n"
                       "\t\tlet v = GetBigValue();\n\t}\n}\n")
        return archive

    def test_large_scripts_are_accepted(self):
        archive = self.make_large_zip()
        self.assertGreater((self.root / "large.zip").stat().st_size, ai_port.REDS_FILE_CAP)
        dll, surface, scripts, layout = ai_port.reds_material(archive)
        self.assertEqual(dll[2], "Big")
        self.assertEqual([entry["name"] for entry in surface], ["GetBigValue"])
        self.assertLessEqual(sum(map(len, scripts.values())), ai_port.REDS_PAYLOAD_CAP)
        self.assertIn("GetBigValue()", scripts["red4ext/plugins/Big/Scripts/BigUse.reds"])

    def test_trim_budget_and_excerpt(self):
        big = "module X\npublic native func F() -> Void;\n" + ("// pad\n" * 20000) + "public func G() -> Void { F(); }\n"
        scripts = {"big.reds": big}
        trimmed = ai_port.trim_reds(scripts, ai_port.mods.parse_native_surface(big, "big.reds"))
        self.assertLessEqual(len(trimmed["big.reds"]), ai_port.REDS_FILE_CAP + 200)
        self.assertIn("public native func F", trimmed["big.reds"])
        self.assertIn("F();", trimmed["big.reds"])
        self.assertNotIn("pad\n// pad\n// pad\n// pad\n// pad\n// pad\n// pad\n// pad\n// pad\n// pad\n// pad\n// pad\n// pad", trimmed["big.reds"])

    def test_payload_budget_when_many_files(self):
        scripts = {f"file{i}.reds": "module M\npublic native func N{i}() -> Void;\n" + ("x\n" * 5000)
                   for i in range(12)}
        surface = [entry for text in scripts.values() for entry in ai_port.mods.parse_native_surface(text, "")]
        trimmed = ai_port.trim_reds(scripts, surface)
        self.assertLessEqual(sum(map(len, trimmed.values())), ai_port.REDS_PAYLOAD_CAP + 12 * 60)

class ParsingTest(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(ai_port.parse_model_json('{"a":1}'), {"a": 1})

    def test_fenced_json(self):
        self.assertEqual(ai_port.parse_model_json('```json\n{"a":2}\n```'), {"a": 2})

    def test_prose_wrapped(self):
        self.assertEqual(ai_port.parse_model_json('Here is the plan:\n{"a":3}\nThanks!'), {"a": 3})

    def test_no_json_rejected(self):
        with self.assertRaises(ValueError):
            ai_port.parse_model_json("I cannot help with that.")

    def test_truncation_raises_truncated(self):
        completion = dict(choices=[dict(finish_reason="length",
                                        message=dict(content='{"summary": "x", "files": {"Main.cpp": "#inc'))])
        run = __import__("subprocess").CompletedProcess([], 0, json.dumps(completion) + "\n200", "")
        with patch.object(ai_port.subprocess, "run", return_value=run) as runner:
            with self.assertRaises(ai_port.ReplyTruncated):
                ai_port.ask_model(dict(provider="LM Studio", aiModel="m"), {})
        body = json.loads(runner.call_args.kwargs["input"])
        self.assertIn("max_tokens", body)
        self.assertGreaterEqual(body["max_tokens"], 4096)

    def test_empty_content_message(self):
        completion = dict(choices=[dict(finish_reason="stop", message=dict(content=""))])
        run = __import__("subprocess").CompletedProcess([], 0, json.dumps(completion) + "\n200", "")
        with patch.object(ai_port.subprocess, "run", return_value=run):
            with self.assertRaises(ai_port.mods.ModError):
                ai_port.ask_model(dict(provider="LM Studio", aiModel="m"), {})


class StagedGatherTest(GenerateTest):
    def test_pending_files_are_requested_in_batches(self):
        first = dict(summary="part 1", blockers=[], pending=[{"path": "Natives.cpp", "role": "extra unit"}],
                     files={"Main.cpp": (
                         "#include <RED4ext/RED4ext.hpp>\n"
                         "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* i) {}\n"
                         "RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() { return 1; }\n"
                         "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle h, "
                         "RED4ext::v1::EMainReason r, const RED4ext::v1::Sdk* s) { return true; }\n")})
        second = dict(summary="part 2", blockers=[], pending=[],
                      files={"Natives.cpp": "// extra unit\n"})
        lib = self.root / "Process.dylib"
        lib.write_bytes(b"fixture")
        snapshots = []

        def record(request, payload, system=ai_port.PROMPT):
            snapshots.append(dict(payload))
            return first if len(snapshots) == 1 else second

        with patch.object(ai_port, "ask_model", side_effect=record), \
             patch.object(ai_port, "compile_files",
                          return_value=dict(ok=True, diagnostics="", lib=lib)), \
             patch.object(ai_port.mods, "port_package", return_value=(self.root / "out.zip", True)):
            answer = ai_port.generate(self.request, self.root, self.source)
        self.assertEqual(len(snapshots), 2)
        self.assertEqual(snapshots[1]["pending"], ["Natives.cpp"])
        self.assertIn("Main.cpp", snapshots[1]["current_files"])
        self.assertEqual(snapshots[0]["current_files"], {})
        self.assertEqual(answer["blockers"], [])


class SalvageTest(unittest.TestCase):
    def test_single_file_salvage(self):
        content = ('{"summary": "x", "file": {"path": "Main.cpp", "content": "#include <RED4ext/RED4ext.hpp>\\n'
                   'int x;\\n"}, "pending": [{"path": "Nat')
        salvaged = ai_port.salvage_partial_reply(content)
        self.assertIsNotNone(salvaged)
        self.assertIn("Main.cpp", salvaged["files"])
        self.assertIn("RED4ext.hpp", salvaged["files"]["Main.cpp"])

    def test_multi_file_salvage(self):
        content = '{"summary": "x", "files": {"A.cpp": "int a;\\n", "B.cpp": "int b;\\n", "C.cpp": "int c'
        salvaged = ai_port.salvage_partial_reply(content)
        self.assertEqual(set(salvaged["files"]), {"A.cpp", "B.cpp"})

    def test_no_complete_file(self):
        self.assertIsNone(ai_port.salvage_partial_reply('{"summary": "x", "file": {"path": "Main.cpp", "content": "int'))
        self.assertIsNone(ai_port.salvage_partial_reply(""))


class SalvageGenerateTest(GenerateTest):
    def valid_main(self):
        return ("#include <RED4ext/RED4ext.hpp>\n"
                "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* i) {}\n"
                "RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() { return 1; }\n"
                "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle h, "
                "RED4ext::v1::EMainReason r, const RED4ext::v1::Sdk* s) { return true; }\n")

    def test_truncated_reply_is_salvaged_then_completed(self):
        salvaged_reply = ('{"summary": "part 1", "file": {"path": "Main.cpp", "content": '
                          + json.dumps(self.valid_main())[:2000] + '}, "pending": [{"path": "Nat')
        lib = self.root / "Process.dylib"
        lib.write_bytes(b"fixture")
        answers = [
            ai_port.ReplyTruncated("truncated", content=salvaged_reply, used=16384, limit=16384),
            dict(summary="done", blockers=[], pending=[], files={"Natives.cpp": "// unit\n"}),
        ]

        def respond(request, payload, system=ai_port.PROMPT):
            answer = answers[len(respond.calls)] if len(respond.calls) < len(answers) else answers[-1]
            respond.calls.append(dict(request))
            if isinstance(answer, Exception):
                raise answer
            return answer
        respond.calls = []
        with patch.object(ai_port, "ask_model", side_effect=respond), \
             patch.object(ai_port, "compile_files", return_value=dict(ok=True, diagnostics="", lib=lib)), \
             patch.object(ai_port.mods, "port_package", return_value=(self.root / "out.zip", True)):
            answer = ai_port.generate(self.request, self.root, self.source)
        self.assertTrue(any("抢救" in line for line in answer["details"]))
        project = Path(answer["portProject"])
        self.assertTrue((project / "source/Main.cpp").is_file())
        self.assertTrue((project / "source/Natives.cpp").is_file())

    def test_escalates_budget_and_retries(self):
        lib = self.root / "Process.dylib"
        lib.write_bytes(b"fixture")
        answers = [
            ai_port.ReplyTruncated("truncated", content="", used=16384, limit=16384),
            dict(summary="done", blockers=[], pending=[], files={"Main.cpp": self.valid_main()}),
        ]

        def respond(request, payload, system=ai_port.PROMPT):
            index = len(respond.calls)
            respond.calls.append(dict(request))
            if isinstance(answers[index], Exception):
                raise answers[index]
            return answers[index]
        respond.calls = []
        with patch.object(ai_port, "ask_model", side_effect=respond), \
             patch.object(ai_port, "compile_files", return_value=dict(ok=True, diagnostics="", lib=lib)), \
             patch.object(ai_port.mods, "port_package", return_value=(self.root / "out.zip", True)):
            ai_port.generate(self.request, self.root, self.source)
        self.assertEqual(respond.calls[0].get("maxTokens"), None)
        self.assertGreater(respond.calls[1].get("maxTokens", 0), 16384)

    def test_all_truncated_reports_budget(self):
        def respond(request, payload, system=ai_port.PROMPT):
            raise ai_port.ReplyTruncated("truncated", content="", used=65536, limit=65536)
        with patch.object(ai_port, "ask_model", side_effect=respond):
            with self.assertRaises(ai_port.mods.ModError) as caught:
                ai_port.generate(self.request, self.root, self.source)
        self.assertIn("65536", str(caught.exception))


class NotesTest(unittest.TestCase):
    def test_collect_batch_keeps_blockers_as_notes(self):
        files, pending, summary, notes = ai_port.collect_batch(
            {}, {"summary": "设计说明", "blockers": ["在线功能降级为返回 false"],
                 "pending": [], "files": {"Main.cpp": "#include <RED4ext/RED4ext.hpp>\nint x;\n"}})
        self.assertIn("Main.cpp", files)
        self.assertEqual(notes, ["在线功能降级为返回 false"])


class NotesGenerateTest(GenerateTest):
    def test_blockers_do_not_abort_generation(self):
        lib = self.root / "Process.dylib"
        lib.write_bytes(b"fixture")
        answers = [
            dict(summary="设计说明", blockers=["在线功能在 macOS 上安全降级"], pending=[],
                 files={"Main.cpp": (
                     "#include <RED4ext/RED4ext.hpp>\n"
                     "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* i) {}\n"
                     "RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() { return 1; }\n"
                     "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle h, "
                     "RED4ext::v1::EMainReason r, const RED4ext::v1::Sdk* s) { return true; }\n")}),
        ]
        with patch.object(ai_port, "ask_model", side_effect=lambda *a, **k: answers[0]), \
             patch.object(ai_port, "compile_files", return_value=dict(ok=True, diagnostics="", lib=lib)), \
             patch.object(ai_port.mods, "port_package", return_value=(self.root / "out.zip", True)):
            answer = ai_port.generate(self.request, self.root, self.source)
        self.assertEqual(answer["blockers"], ["在线功能在 macOS 上安全降级"])
        self.assertTrue(any("模型说明" in line for line in answer["details"]))


class ListModelsTest(unittest.TestCase):
    def test_lm_studio_models(self):
        run = __import__("subprocess").CompletedProcess([], 0, json.dumps(
            {"data": [{"id": "qwen2.5-coder-7b"}, {"id": "llama-3.3-70b"}]}), "")
        with patch.object(ai_port.subprocess, "run", return_value=run):
            answer = ai_port.list_models({"provider": "LM Studio"})
        self.assertEqual(answer["models"], ["llama-3.3-70b", "qwen2.5-coder-7b"])

    def test_deepseek_requires_key(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.list_models({"provider": "DeepSeek"})


class CMakeListsTest(unittest.TestCase):
    def test_cmakelists_allowed(self):
        files = ai_port.validate_file_batch({
            "CMakeLists.txt": "cmake_minimum_required(VERSION 3.21)\n",
            "Main.cpp": "#include <RED4ext/RED4ext.hpp>\n",
        })
        self.assertIn("CMakeLists.txt", files)

    def test_other_text_files_still_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.validate_file_batch({"build.py": "import os\n"})
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.validate_file_batch({"notes.md": "# notes\n"})


class ManyRoundsTest(GenerateTest):
    def main_file(self):
        return ("#include <RED4ext/RED4ext.hpp>\n"
                "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* i) {}\n"
                "RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() { return 1; }\n"
                "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle h, "
                "RED4ext::v1::EMainReason r, const RED4ext::v1::Sdk* s) { return true; }\n")

    def test_twelve_files_across_twelve_rounds(self):
        pending = [f"unit{i}.cpp" for i in range(1, 12)]
        responses = []
        for index in range(12):
            name = "Main.cpp" if index == 0 else pending[index - 1]
            responses.append(dict(summary=f"file {name}", blockers=[], pending=pending[index:],
                                  files={name: self.main_file() if index == 0 else f"// {name}\n"}))
        calls = {"n": 0}

        def respond(request, payload, system=ai_port.PROMPT):
            answer = responses[calls["n"]]
            calls["n"] += 1
            return answer
        lib = self.root / "Process.dylib"
        lib.write_bytes(b"fixture")
        with patch.object(ai_port, "ask_model", side_effect=respond), \
             patch.object(ai_port, "compile_files", return_value=dict(ok=True, diagnostics="", lib=lib)), \
             patch.object(ai_port.mods, "port_package", return_value=(self.root / "out.zip", True)):
            answer = ai_port.generate(self.request, self.root, self.source)
        self.assertEqual(calls["n"], 12)
        self.assertIn("12", str(answer["details"][-2]))

    def test_stall_detection(self):
        response = dict(summary="stalled", blockers=[], pending=["Natives.cpp"],
                        files={"Main.cpp": self.main_file()})
        with patch.object(ai_port, "ask_model", return_value=response):
            with self.assertRaises(ai_port.mods.ModError) as caught:
                ai_port.generate(self.request, self.root, self.source)
        self.assertIn("连续多轮", str(caught.exception))


class OutputAndShareTest(GenerateTest):
    def test_generate_output_directory(self):
        lib = self.root / "Process.dylib"
        lib.write_bytes(b"fixture")
        out_root = self.root / "MyPorts"
        request = dict(self.request, output=str(out_root))
        files = {"Main.cpp": (
            "#include <RED4ext/RED4ext.hpp>\n"
            "RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* i) {}\n"
            "RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() { return 1; }\n"
            "RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle h, "
            "RED4ext::v1::EMainReason r, const RED4ext::v1::Sdk* s) { return true; }\n")}
        with patch.object(ai_port, "ask_model",
                          return_value=dict(summary="ok", blockers=[], pending=[], files=files)), \
             patch.object(ai_port, "compile_files", return_value=dict(ok=True, diagnostics="", lib=lib)), \
             patch.object(ai_port.mods, "port_package", return_value=(out_root / "out.zip", True)) as packaged:
            answer = ai_port.generate(request, self.root, self.source)
        self.assertTrue((out_root / "ports" / "Process" / "source" / "Main.cpp").is_file())
        self.assertEqual(packaged.call_args.args[1], out_root)

    def test_export_import_roundtrip(self):
        shared = self.root / "shared"
        shared.mkdir()
        exported = ai_port.export_port({"plugin": "nightcitycheck", "output": str(shared)})
        self.assertTrue(Path(exported["path"]).is_file())
        user_dir = self.root / "user-ports"
        with patch.object(ai_port.mods, "user_ports_dir", return_value=user_dir):
            imported = ai_port.import_port({"zip": exported["path"]})
        port_dir = Path(imported["path"])
        self.assertTrue((port_dir / "manifest.json").is_file())
        self.assertTrue(any((port_dir / "source").glob("*.cpp")))

    def test_import_rejects_foreign_zip(self):
        archive = self.root / "notaport.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("readme.txt", "hello")
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.import_port({"zip": str(archive)})


class CustomEndpointTest(unittest.TestCase):
    def test_invalid_url_rejected(self):
        with self.assertRaises(ai_port.mods.ModError):
            ai_port.resolve_endpoint({"provider": ai_port.CUSTOM_PROVIDER, "endpoint": "api.example.com"})

    def test_remote_transport_and_credentials(self):
        for url in ("http://example.org/v1", "https://user:secret@example.org/v1",
                    "https://example.org/v1?token=a", "https://example.org/#fragment",
                    "http://localhost@example.org", "https://host:99999", "https://[bad",
                    "http://localhost.example.org", "https://example.org/{a,b}"):
            with self.subTest(url=url), self.assertRaises(ai_port.mods.ModError):
                ai_port.resolve_endpoint({"provider": ai_port.CUSTOM_PROVIDER, "endpoint": url})
        for url in ("http://localhost:8080/v1", "http://127.0.0.1/v1", "http://[::1]:8080/v1"):
            self.assertTrue(ai_port.resolve_endpoint({"provider": ai_port.CUSTOM_PROVIDER,
                                                      "endpoint": url})[1])
        self.assertTrue(ai_port.resolve_endpoint({"provider": "LM Studio"})[1])

    def test_custom_url_used(self):
        url, is_local = ai_port.resolve_endpoint({"provider": ai_port.CUSTOM_PROVIDER,
                                                  "endpoint": "https://api.example.com/v1/chat/completions"})
        self.assertEqual(url, "https://api.example.com/v1/chat/completions")
        self.assertFalse(is_local)

    def test_custom_request_body(self):
        completion = dict(choices=[dict(finish_reason="stop",
                                        message=dict(content='{"summary": "x", "blockers": [], "files": {}}'))])
        run = __import__("subprocess").CompletedProcess([], 0, json.dumps(completion) + "\n200", "")
        request = {"provider": ai_port.CUSTOM_PROVIDER, "endpoint": "https://api.example.com/v1/chat/completions",
                   "aiModel": "my-model", "apiKey": "sk-test123"}
        with patch.object(ai_port.subprocess, "run", return_value=run) as runner:
            ai_port.ask_model(request, {})
        body = json.loads(runner.call_args.kwargs["input"])
        self.assertEqual(body["model"], "my-model")
        self.assertEqual(body["max_tokens"], 16384)
        self.assertEqual(runner.call_args.args[0][-1], "https://api.example.com/v1/chat/completions")
