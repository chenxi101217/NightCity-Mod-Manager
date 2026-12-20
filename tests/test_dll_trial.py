"""No model, game files or compiler required."""
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"installer"))
import dll_trial


class TrialTest(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path=Path(work.name)/"only.zip"

    def test_single_input_only(self):
        for entries in ({"payload.dll":b"fake","license.txt":b"other"},
                        {"first.dll":b"fake","other.dll":b"second"}):
            with ZipFile(self.path,"w") as z:
                for name,data in entries.items():
                    z.writestr(name,data)
            with patch.object(dll_trial,"generate",side_effect=AssertionError("unexpected inference")):
                with self.assertRaises(ValueError):
                    dll_trial.trial(self.path,None)

    def test_unknown_build_can_never_reach_native_host(self):
        raw=b"unregistered sample"
        with ZipFile(self.path,"w") as z:
            z.writestr("nested/a.dll",raw)
        proposal={"evidence":{"sha256":sha256(raw).hexdigest(),"registration_candidates":[]}}
        with patch.object(dll_trial,"generate",return_value=proposal), \
             patch.object(dll_trial.mods,"find_game",side_effect=AssertionError("unexpected target access")), \
             patch.object(dll_trial.subprocess,"run",side_effect=AssertionError("unexpected host execution")):
            result=dll_trial.trial(self.path,None)
        self.assertFalse(result["ok"])
        self.assertEqual(set(result),{"ok","message","details"})
        self.assertIn(sha256(raw).hexdigest(),result["details"][0])

    def test_isolation_failure_blocks_generation(self):
        from subprocess import CompletedProcess
        with patch.object(Path,"is_file",return_value=True), \
             patch.object(dll_trial.subprocess,"run",return_value=CompletedProcess([],1)) as run:
            with self.assertRaises(ValueError):
                dll_trial.generate(b"unused",self.path.parent)
            self.assertEqual(run.call_count,1)
