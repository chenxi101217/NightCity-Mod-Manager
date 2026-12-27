"""Exercise the real journal on temporary data. No DLL is loaded."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
import cp2077_mods as mods
import runtime_cache as cache


@unittest.skipUnless(sys.platform == "darwin", "Uses macOS file attributes")
class RuntimeCacheTest(unittest.TestCase):
    rel = "r6/cache/inputContexts.xml"
    owner = "red4ext/plugins/Trial/Candidate.dylib"

    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        host = self.root / mods.MAC_EXE
        host.parent.mkdir(parents=True)
        host.write_bytes(b"fixture host")
        self.file = self.root / self.rel
        self.file.parent.mkdir(parents=True)
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(mods, "check_game", return_value=(None, {})))

    def stage(self, payload=b"first", baseline=None):
        zip_path = self.root / "stage.zip"
        with ZipFile(zip_path, "w") as z:
            z.writestr("payload.bin", payload)
            entries = [(zip_path, z.getinfo("payload.bin"), self.owner)]
        if baseline is None:
            baseline = cache.preview(self.root, [self.rel])
        mods.install(self.root, entries, True, "native", mods.preview_changes(self.root, entries),
                     runtime_outputs=(self.owner, baseline))
        return self.attr(self.root / self.owner, cache.PLAN).splitlines()[0]

    def attr(self, path, name):
        return subprocess.check_output(["/usr/bin/xattr", "-p", name, path], text=True).strip()

    def mark(self, token, rel=None):
        marker = "|".join((token, rel or self.rel, mods.digest(self.file)))
        subprocess.run(["/usr/bin/xattr", "-w", cache.RECEIPT, marker, self.file], check=True)

    def test_unknown_duplicate_and_symlink(self):
        for paths in ([], [self.rel]*2, ["r6/config/inputContexts.xml"]):
            with self.assertRaises(mods.ModError):
                cache.preview(self.root, paths)
        self.file.symlink_to(self.root / "missing")
        with self.assertRaises(mods.ModError):
            cache.preview(self.root, [self.rel])

    def test_stale_preview(self):
        old = cache.preview(self.root, [self.rel])
        self.file.write_bytes(b"new")
        with self.assertRaises(mods.ModError):
            self.stage(baseline=old)
        self.assertFalse((self.root / self.owner).exists())
        self.assertEqual(self.file.read_bytes(), b"new")
        self.assertFalse(list((self.root / mods.STATE).glob("*/journal.json")))

    def test_missing_foreign_or_stale_receipt_blocks_whole_rollback(self):
        token = self.stage()
        self.file.write_bytes(b"data")
        for mode in ("absent", "foreign", "path", "content"):
            if mode == "foreign":
                self.mark("f"*32)
            elif mode == "path":
                self.mark(token, "r6/cache/inputUserMappings.xml")
            elif mode == "content":
                self.mark(token)
                self.file.write_bytes(b"edited")
            with self.assertRaises(mods.ModError):
                mods.rollback(self.root, token)
            self.assertEqual((self.root / self.owner).read_bytes(), b"first")
            journal = self.root / mods.STATE / token / "journal.json"
            self.assertEqual(json.loads(journal.read_text())["status"], "installed")
        self.mark(token)
        mods.rollback(self.root, token)
        self.assertFalse(self.file.exists())

    def test_nested_upgrade_restores_previous_plan_and_receipt_for_identical_bytes(self):
        first = self.stage()
        self.file.write_bytes(b"same bytes")
        self.mark(first)
        second = self.stage(b"second")
        self.assertNotEqual(first, second)
        self.mark(second)
        mods.rollback(self.root, second)
        self.assertTrue(self.attr(self.root / self.owner, cache.PLAN).startswith(first))
        self.assertTrue(cache.owns(self.file, first, self.rel, mods.digest(self.file)))
        mods.rollback(self.root, first)
        self.assertFalse(self.file.exists())
        self.assertFalse((self.root / self.owner).exists())

    def test_bulk_rollback_projects_metadata_for_identical_bytes(self):
        first = self.stage()
        self.file.write_bytes(b"same bytes")
        self.mark(first)
        second = self.stage(b"second")
        self.mark(second)
        mods.reset(self.root)
        self.assertFalse(self.file.exists())
        self.assertFalse((self.root / self.owner).exists())
        for token in (first, second):
            journal = self.root / mods.STATE / token / "journal.json"
            self.assertEqual(json.loads(journal.read_text())["status"], "rolled-back")

    def test_never_run_leaves_preexisting_file_untouched(self):
        self.file.write_bytes(b"external")
        before = self.file.stat().st_ino
        mods.rollback(self.root, self.stage())
        self.assertEqual(self.file.stat().st_ino, before)
