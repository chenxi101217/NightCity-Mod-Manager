"""Offline regressions for the maintenance panel."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "installer"), str(ROOT / "app")]
import bridge
import cp2077_mods as mods


class MaintenanceTest(unittest.TestCase):
    def test_release_order_and_channels(self):
        tags = ["v3.0.0-beta.9", "v3.0.0-rc.2", "v3.0.0-rc.10", "v3.0.0", "v3.1.0-alpha.1"]
        self.assertEqual(sorted(tags, key=bridge.release_key), tags)
        releases = [{"tag_name": tag} for tag in tags]
        releases += [{"tag_name": "v4.0.0", "draft": True}, {"tag_name": "v9.0.0/../../"},
                     {"tag_name": "v3.0.1", "prerelease": True}]
        run = subprocess.CompletedProcess([], 0, json.dumps(releases))
        with patch.object(bridge.subprocess, "run", return_value=run):
            check = {"currentVersion": "3.0.0-rc.3"}
            self.assertEqual(bridge.app_update(check)["releaseTag"], "v3.0.0")
            check["includeBeta"] = True
            self.assertEqual(bridge.app_update(check)["releaseTag"], tags[-1])
            check["currentVersion"] = "5.0.0"
            self.assertNotIn("releaseTag", bridge.app_update(check))
            run.returncode = 1
            with self.assertRaises(mods.ModError):
                bridge.app_update(check)

    def test_cache_cleanup_preserves_unverified_files_and_backups(self):
        with tempfile.TemporaryDirectory() as temp:
            game = Path(temp) / "game"
            cache = Path(temp) / "downloads"
            cache.mkdir()
            folder = game / mods.STATE / ("c" * 32)
            (folder / "backup").mkdir(parents=True)
            backup = folder / "backup" / "save"
            backup.write_bytes(b"keep")
            mods.write_json(folder / "journal.json", {"status": "installed", "files": []})
            config = {"profile": "crossover", "game": str(game)}
            digest = hashlib.sha256(b"keep").hexdigest()
            releases = [("https://example.org/" + n, digest, "") for n in ["good.zip", "changed.zip", "link.zip"]]
            (cache / "link.zip").symlink_to(backup)
            (cache / "good.zip").write_bytes(b"keep")
            (cache / "changed.zip").write_bytes(b"mine")
            (cache / "other.zip").write_bytes(b"keep")
            with patch.object(mods, "setup_cache_dir", return_value=cache), patch.object(mods, "NATIVE_RELEASES", releases):
                self.assertEqual(bridge.storage_report(config)["storage"], {"cache": 4, "backups": 4})
                self.assertEqual(bridge.storage_report(config, clear=True)["storage"], {"cache": 0, "backups": 4})
            self.assertEqual(backup.read_bytes(), b"keep")
            self.assertEqual(sorted(p.name for p in cache.iterdir()), ["changed.zip", "link.zip", "other.zip"])
