"""Native rehearsal must use the regular scanner without creating a distributable mod."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
import cp2077_mods as mods
from behavior_stage import NativeStage, module_path


class StageTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "target"
        self.root.mkdir()
        self.binary = self.root.parent / "candidate"
        self.binary.write_bytes(b"test data")
        self.fallback = "red4ext/plugins/Example_2/Settings.xml"
        self.snapshot = b"<test/>"
        self.stage = NativeStage(self.binary, mods.digest(self.binary), self.fallback,
                                 self.snapshot, sha256(self.snapshot).hexdigest())
        self.addCleanup(self.stage.source.close)
        self.enterContext(patch.object(mods, "check_game", return_value=(None, {"uuid": "test"})))
        self.loader = self.enterContext(patch.object(mods, "red4ext_info", return_value={
            "supported_uuid": "test", "loader": "fixture", "supported_version": "test"}))

    def plan(self):
        return self.stage.preflight(self.root, self.root.parent / "empty")

    def test_read_only_package_plan(self):
        with patch.object(mods, "mac_dependency") as check:
            entries, plan = self.plan()
            check.assert_called_once_with(self.root, "red4ext")
        self.assertEqual(plan["paths"], ["red4ext/plugins/Example_2/Example_2.dylib", self.fallback])
        self.assertEqual(plan["changes"], 2)
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse(mods.inspect(self.stage.source).members)
        self.stage.source.seek(0)
        self.stage.source.write(b"X")
        with self.assertRaisesRegex(ValueError, "source changed"):
            self.stage.preview(self.root, entries)

    def test_missing_dependency_and_mismatched_loader(self):
        with self.assertRaises(mods.ModError):
            self.plan()
        self.loader.return_value["supported_uuid"] = "other"
        with self.assertRaisesRegex(ValueError, "identity"):
            self.plan()

    def test_paths_cannot_be_supplied_by_an_archive(self):
        disk = self.root.parent / "source.zip"
        disk.write_bytes(self.stage.source.getvalue())
        with self.assertRaises(mods.ModError):
            mods._inspect_members(disk, staged_paths=self.stage.paths)
        source = BytesIO()
        with ZipFile(source, "w") as archive:
            archive.writestr("slot-1.bin", b"x")
            archive.writestr("slot-0.bin", b"y")
        with self.assertRaises(mods.ModError):
            mods._inspect_members(source, staged_paths=self.stage.paths)
        with self.assertRaises(ValueError):
            module_path("red4ext/plugins/../Settings.xml")

    def test_stale_snapshot_or_candidate(self):
        for binary_hash, xml_hash in [("bad", sha256(self.snapshot).hexdigest()),
                                      (mods.digest(self.binary), "bad")]:
            with self.assertRaisesRegex(ValueError, "verified bytes"):
                NativeStage(self.binary, binary_hash, self.fallback, self.snapshot, xml_hash)

    @patch.object(mods, "mac_dependency")
    def test_existing_file_requires_strong_digest(self, _):
        path = self.root / self.stage.owner
        path.parent.mkdir(parents=True)
        path.write_bytes(self.binary.read_bytes())
        self.assertEqual(self.plan()[1]["changes"], 1)
        path.write_bytes(b"different")
        with patch.object(mods, "zip_match", return_value=True):
            with self.assertRaisesRegex(ValueError, "omitted"):
                self.plan()
        self.assertEqual(path.read_bytes(), b"different")

    @patch.object(mods, "mac_dependency")
    def test_symlink_parent_rejected(self, _):
        (self.root / "red4ext").symlink_to(self.root.parent, target_is_directory=True)
        with self.assertRaises(mods.ModError):
            self.plan()

    def test_managed_platform_files_are_private_to_the_trial(self):
        import runtime_cache as cache
        with self.assertRaises(ValueError):
            NativeStage(self.binary, mods.digest(self.binary), self.fallback, self.snapshot,
                        sha256(self.snapshot).hexdigest(), platform_trial=True)
        stage = NativeStage(self.binary, mods.digest(self.binary), "red4ext/plugins/input_loader/inputUserMappings.xml",
                            self.snapshot, sha256(self.snapshot).hexdigest(), platform_trial=True)
        self.addCleanup(stage.source.close)
        stage.scan()
        self.assertEqual(stage.paths[-1], cache.ROUTE_PATH)
        self.assertEqual(stage.outputs, cache.CACHE_PATHS | {cache.LOG_PATH})
        ordinary = self.root.parent/"ordinary.zip"
        with ZipFile(ordinary,"w") as archive:
            archive.writestr(cache.ROUTE_PATH, cache.ROUTE_BYTES)
            archive.writestr(cache.LOG_PATH, b"external")
        self.assertFalse(mods.inspect(ordinary).members)
