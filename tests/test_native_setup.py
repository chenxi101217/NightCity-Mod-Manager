"""Opt-in integration test with a locally owned Steam executable and upstream assets."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.getenv("NIGHTCITY_CLEAN_EXECUTABLE") and os.getenv("NIGHTCITY_FRAMEWORK_ZIPS"),
                     "set the clean executable and offline framework paths to run this test")
class NativeSetupTest(unittest.TestCase):
    def test_setup_install_and_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = root / "Game"
            exe = game / "Cyberpunk2077.app/Contents/MacOS/Cyberpunk2077"
            exe.parent.mkdir(parents=True)
            shutil.copy2(os.environ["NIGHTCITY_CLEAN_EXECUTABLE"], exe)
            def checksum():
                with exe.open("rb") as handle:
                    digest = hashlib.sha256()
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk)
                    return digest.hexdigest()
            original = checksum()
            offline = root / "Source/native-setup"
            offline.mkdir(parents=True)
            for name in ("redscript-v0.5.32-macos.zip", "RED4ext-macOS-arm64-0.3.0.zip"):
                shutil.copyfile(Path(os.environ["NIGHTCITY_FRAMEWORK_ZIPS"]) / name, offline / name)
            mod = root / "demo.zip"
            with ZipFile(mod, "w") as archive:
                archive.writestr("archive/pc/mod/demo.archive", b"RDARfixture")
            env = dict(os.environ, HOME=temp, NIGHTCITY_LANG="en", PYTHONPATH=str(ROOT / "installer"))
            python, bridge = sys.executable, ROOT / "app/bridge.py"
            if os.environ.get("TEST_APP"):
                resources = Path(os.environ["TEST_APP"]).resolve() / "Contents/Resources"
                env.pop("PYTHONPATH")
                env["PYTHONHOME"] = str(resources / "Runtime")
                python, bridge = resources / "Runtime/bin/python3.14", resources / "bridge.py"

            def call(command, **fields):
                request = dict(command=command, game=str(game), profile="native", source=str(offline.parent),
                               files=[str(mod)], **fields)
                run = subprocess.run([python, "-B", "-s", "-S", bridge], input=json.dumps(request),
                                     env=env, capture_output=True, text=True, check=True)
                return json.loads(run.stdout)

            self.assertFalse(call("plan")["ok"])
            setup = call("setup-native")
            self.assertTrue(setup["ok"], setup)
            self.assertNotEqual(checksum(), original, "use an unmodified executable for this test")
            self.assertEqual(len(call("setup-native")["history"]), 1)
            plan = call("plan")
            self.assertTrue(plan["ok"], plan)
            self.assertTrue(call("install", expected=plan["changes"])["ok"])
            asset = game / "archive/Mac/mod/demo.archive"
            self.assertEqual(asset.read_bytes(), b"RDARfixture")
            self.assertTrue(call("reset")["ok"])
            self.assertEqual(checksum(), original)
            self.assertFalse(asset.exists())
            self.assertFalse((game / "launch_red4ext.sh").exists())
