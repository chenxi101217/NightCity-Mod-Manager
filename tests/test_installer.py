"""End-to-end bridge tests. Every game and archive is a disposable fixture."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
import cp2077_mods as mods


class InstallerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.game = Path(temporary.name) / "Game"
        self.source = Path(temporary.name) / "Source"
        self.pack = self.source / "mods" / "照明.ZIP"
        self.pack.parent.mkdir(parents=True)
        self.first = self.game / "archive/pc/mod/lights.archive"
        self.second = self.first.with_name("metro.archive")
        for path, data in [(self.first, b"RDARold"), (self.game / mods.WIN_EXE, b"fixture"),
                           (self.game / "archive/pc/content/game.archive", b"RDAR")]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        with ZipFile(self.pack, "w") as archive:
            archive.writestr("archive/pc/mod/lights.archive", b"RDARnew")
            archive.writestr("archive/pc/mod/metro.archive", b"RDARtest")

    def call(self, command, lang="en", **options):
        payload = dict(command=command, game=str(self.game), source=str(self.source),
                       profile="crossover", files=[str(self.pack)])
        payload.update(options)
        env = dict(os.environ, NIGHTCITY_LANG=lang, PYTHONPATH=str(ROOT / "installer"))
        python, bridge = sys.executable, ROOT / "app/bridge.py"
        if os.environ.get("TEST_APP"):
            resources = Path(os.environ["TEST_APP"]).resolve() / "Contents/Resources"
            env.pop("PYTHONPATH")
            env["PYTHONHOME"] = str(resources / "Runtime")
            python, bridge = resources / "Runtime/bin/python3.14", resources / "bridge.py"
        result = subprocess.run([python, "-B", "-s", "-S", bridge], input=json.dumps(payload),
                                capture_output=True, text=True, env=env, check=True)
        return json.loads(result.stdout)

    def test_transactions_in_both_languages(self):
        for lang, success, verb in [("en", "Preview ready", "rollback"), ("zh", "预览完成", "reset")]:
            self.assertEqual(self.call("scan", lang, files=[])["packages"][0]["state"], "updatable")
            plan = self.call("plan", lang)
            self.assertEqual(plan["message"], success)
            self.assertEqual(plan["order"], [self.pack.name])
            self.assertCountEqual([c["replace"] for c in plan["changes"]], [True, False])
            self.assertFalse(self.call("install", lang, expected=[], replace=True)["ok"])
            self.assertFalse(self.call("install", lang, expected=plan["changes"], replace=False)["ok"])
            history = self.call("install", lang, expected=plan["changes"], replace=True)["history"]
            self.assertEqual(self.call("plan", lang)["changes"], [])
            active = next(entry["id"] for entry in history if entry["status"] == "installed")
            self.assertTrue(self.call(verb, lang, transaction=active)["ok"])
            self.assertEqual(self.first.read_bytes(), b"RDARold")
            self.assertFalse(self.second.exists())

    def test_native_read_only_and_package(self):
        binary = self.game / mods.MAC_EXE
        binary.parent.mkdir(parents=True)
        if sys.platform == "darwin":
            import shutil
            shutil.copyfile("/usr/bin/true", binary)
        self.assertTrue(self.call("port", portAction="analyze", zip=str(self.pack))["ok"])
        if sys.platform == "darwin":
            result = self.call("port", portAction="package", zip=str(self.pack))
            self.assertTrue(result["ok"], result)
            with ZipFile(result["port"]["output"]) as archive:
                self.assertIn("archive/pc/mod/lights.archive", archive.namelist())
        self.call("doctor", profile="native")
        self.call("status", profile="native")
        self.assertFalse((self.game / mods.STATE).exists())

    def test_launch_dispatch(self):
        with patch.object(mods, "check_game", return_value=(self.game/mods.MAC_EXE, {})), \
             patch.object(mods, "red4ext_info", return_value={}), \
             patch.object(mods, "support_verdict", return_value=("ok", "")), \
             patch.object(mods, "mac_dependency"), patch.object(mods.subprocess, "call", return_value=0) as run:
            self.assertEqual(mods.play(self.game, "native", ["-test"]), 0)
            run.assert_called_once_with([str(self.game/"launch_red4ext.sh"), "-test"], cwd=self.game)
        bottle = self.game / "Steam Bottle" / "drive_c" / "Games" / "Cyberpunk 2077"
        binary = bottle / mods.WIN_EXE
        with patch.object(mods, "check_game", return_value=(binary, {})), \
             patch.object(Path, "is_file", lambda path: path.name == "wine"), \
             patch.object(mods.subprocess, "call", return_value=0) as run:
            self.assertEqual(mods.play(bottle, "crossover", []), 0)
            argv = run.call_args.args[0]
            self.assertEqual(argv[1:], ["--bottle", "Steam Bottle", "--cx-app", str(binary)])
            self.assertEqual(run.call_args.kwargs["env"]["SteamGameId"], "1091500")
        result = self.call("play")
        self.assertFalse(result["ok"])
        self.assertNotIn("Traceback", result["message"])

    def test_pack_recipe(self):
        plugin_zip = self.source / "sample.zip"
        with ZipFile(plugin_zip, "w") as archive:
            archive.writestr("red4ext/plugins/Museum/", b"")
            archive.writestr("red4ext/plugins/Museum/sub/legacy.DLL", b"sample")
            archive.writestr("red4ext/plugins/Museum/Tweaks/map.yaml", "example: true")
        analysis = self.call("port", portAction="analyze", zip=str(plugin_zip))
        self.assertEqual(analysis["port"]["code"], 1)
        result = self.call("port", portAction="package", zip=str(plugin_zip))
        self.assertTrue(result["ok"], result)
        with ZipFile(result["port"]["output"]) as archive:
            self.assertIn("r6/tweaks/Museum/map.yaml", archive.namelist())
            self.assertFalse(any(n.lower().endswith(".dll") for n in archive.namelist()))

    def test_framework_folder_aliases(self):
        for folder in ("前置mods", "frameworks"):
            path = self.source / folder / (folder + ".ZIP")
            path.parent.mkdir()
            with ZipFile(path, "w") as archive:
                archive.writestr("r6/scripts/adapter.reds", "// fixture")
        entries = self.call("scan", files=[])["packages"]
        self.assertEqual(sum(e["group"] == "framework" for e in entries), 2)


if __name__ == "__main__":
    unittest.main()
