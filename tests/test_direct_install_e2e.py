"""End-to-end isolated bridge tests for pure-archive original ZIP direct install."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIRECT_HINT = "纯资源包（.archive）：无需重打包，可直接进入 Mac 安装预览。"
STALE_PREVIEW_ERROR = "预览后文件状态发生变化，请重新预览再安装。"
FRAMEWORK_ZIPS = ("redscript-v0.5.32-macos.zip", "RED4ext-macOS-arm64-0.3.0.zip")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_zip(path: Path, members: list[tuple[str, bytes]], *, compression: int = ZIP_DEFLATED) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", compression=compression) as archive:
        for arcname, payload in members:
            archive.writestr(arcname, payload)
    return path


def transaction_dirs(game: Path) -> set[str]:
    state = game / ".cp2077-mod-installer"
    if not state.is_dir():
        return set()
    return {entry.name for entry in state.iterdir() if re.fullmatch(r"[0-9a-f]{32}", entry.name)}


def invoke_bridge(home: Path, request: dict, *, lang: str = "zh") -> dict:
    tmp_dir = home / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ,
        HOME=str(home),
        TMPDIR=str(tmp_dir),
        NIGHTCITY_LANG=lang,
        PYTHONPATH=str(ROOT / "installer"),
    )
    python, bridge = Path(sys.executable), ROOT / "app/bridge.py"
    if os.environ.get("TEST_APP"):
        resources = Path(os.environ["TEST_APP"]).resolve() / "Contents/Resources"
        env.pop("PYTHONPATH", None)
        env["PYTHONHOME"] = str(resources / "Runtime")
        python, bridge = resources / "Runtime/bin/python3.14", resources / "bridge.py"
    run = subprocess.run(
        [str(python), "-B", "-s", "-S", str(bridge)],
        input=json.dumps(request),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(run.stdout)


@unittest.skipUnless(
    os.getenv("NIGHTCITY_CLEAN_EXECUTABLE") and os.getenv("NIGHTCITY_FRAMEWORK_ZIPS"),
    "set the clean executable and offline framework paths to run this test",
)
class DirectInstallE2ETest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "Home"
        self.home.mkdir()
        self.game = self.root / "Game"
        self.source = self.root / "Source"
        self.offline = self.source / "native-setup"
        self.offline.mkdir(parents=True)
        self.downloads = self.root / "Downloads"
        self.downloads.mkdir()

        self.clean_source = Path(os.environ["NIGHTCITY_CLEAN_EXECUTABLE"])
        clean_before = self.clean_source.stat()
        self.clean_source_meta = (clean_before.st_size, clean_before.st_mtime_ns)
        self.addCleanup(self._assert_clean_fixture_untouched)

        self.exe = self.game / "Cyberpunk2077.app/Contents/MacOS/Cyberpunk2077"
        self.exe.parent.mkdir(parents=True)
        shutil.copy2(self.clean_source, self.exe)
        self.original_exe_sha = sha256_file(self.exe)

        framework_dir = Path(os.environ["NIGHTCITY_FRAMEWORK_ZIPS"])
        for name in FRAMEWORK_ZIPS:
            shutil.copyfile(framework_dir / name, self.offline / name)

    def _assert_clean_fixture_untouched(self):
        after = self.clean_source.stat()
        self.assertEqual(
            (after.st_size, after.st_mtime_ns),
            self.clean_source_meta,
            "clean executable fixture metadata must never change",
        )

    def call(self, command: str, **fields) -> dict:
        request = {
            "command": command,
            "game": str(self.game),
            "profile": "native",
            "source": str(self.source),
            **fields,
        }
        return invoke_bridge(self.home, request)

    def list_zips(self) -> list[str]:
        return sorted(str(p) for p in self.root.rglob("*") if p.suffix.lower() == ".zip")

    def test_direct_archive_preview_install_rollback_and_reset(self):
        existing_target = self.game / "archive/Mac/mod/wardrobe.archive"
        old_bytes = b"RDARold_wardrobe_v1"
        existing_target.parent.mkdir(parents=True, exist_ok=True)
        existing_target.write_bytes(old_bytes)

        overwrite_bytes = b"RDARnew_wardrobe_v2_updated"
        fresh_bytes = b"RDARnew_accessory_v1"
        mod_zip = write_zip(
            self.downloads / "pure_wardrobe_pc.zip",
            [
                ("archive/pc/mod/wardrobe.archive", overwrite_bytes),
                ("Archive\\PC\\Mod\\sub\\accessory.archive", fresh_bytes),
            ],
        )

        # Native plan before setup-native must fail because Mac frameworks are missing.
        self.assertFalse(self.call("plan", files=[str(mod_zip)])["ok"])

        setup = self.call("setup-native")
        self.assertTrue(setup["ok"], setup)
        self.assertNotEqual(sha256_file(self.exe), self.original_exe_sha)
        self.assertEqual(len(setup["history"]), 1)
        setup_id = setup["history"][0]["id"]
        self.assertEqual(setup["history"][0]["kind"], "frameworks")
        self.assertEqual(setup["history"][0]["status"], "installed")

        zip_sha_before = sha256_file(mod_zip)
        zip_mtime_before = mod_zip.stat().st_mtime_ns
        zips_before = self.list_zips()

        overview = self.call("mod-overview", zip=str(mod_zip))
        self.assertTrue(overview["ok"], overview)
        self.assertEqual(overview["inputKind"], "mod")
        self.assertIs(overview["directInstall"], True)
        self.assertEqual(overview["details"][-1], DIRECT_HINT)
        self.assertEqual(sha256_file(mod_zip), zip_sha_before)
        self.assertEqual(mod_zip.stat().st_mtime_ns, zip_mtime_before)
        self.assertEqual(self.list_zips(), zips_before)

        scan = self.call("scan", files=[str(mod_zip)])
        self.assertTrue(scan["ok"], scan)
        self.assertEqual(len(scan["packages"]), 1)
        pkg = scan["packages"][0]
        self.assertEqual(pkg["path"], str(mod_zip))
        self.assertEqual(pkg["errors"], [])
        self.assertEqual(pkg["group"], "imported")
        self.assertIsNone(pkg["framework"])
        self.assertIn("archivexl", pkg["needs"])
        self.assertEqual(pkg["state"], "updatable")

        plan = self.call("plan", files=[str(mod_zip)])
        self.assertTrue(plan["ok"], plan)
        self.assertEqual(plan["order"], [mod_zip.name])
        self.assertEqual(len(plan["changes"]), 2)
        for row in plan["changes"]:
            self.assertTrue(row["path"].startswith("archive/Mac/mod/"), row)
            self.assertNotIn("\\", row["path"])
        by_path = {row["path"]: row for row in plan["changes"]}
        self.assertEqual(
            set(by_path),
            {"archive/Mac/mod/wardrobe.archive", "archive/Mac/mod/sub/accessory.archive"},
        )
        self.assertEqual(
            by_path["archive/Mac/mod/wardrobe.archive"],
            {
                "path": "archive/Mac/mod/wardrobe.archive",
                "replace": True,
                "oldHash": sha256_bytes(old_bytes),
                "newHash": sha256_bytes(overwrite_bytes),
                "source": mod_zip.name,
            },
        )
        self.assertEqual(
            by_path["archive/Mac/mod/sub/accessory.archive"],
            {
                "path": "archive/Mac/mod/sub/accessory.archive",
                "replace": False,
                "newHash": sha256_bytes(fresh_bytes),
                "source": mod_zip.name,
            },
        )
        self.assertEqual(sha256_file(mod_zip), zip_sha_before)
        self.assertEqual(mod_zip.stat().st_mtime_ns, zip_mtime_before)
        self.assertEqual(self.list_zips(), zips_before)

        installed = self.call(
            "install",
            files=[str(mod_zip)],
            expected=plan["changes"],
            replace=True,
        )
        self.assertTrue(installed["ok"], installed)

        fresh_target = self.game / "archive/Mac/mod/sub/accessory.archive"
        self.assertTrue(fresh_target.is_file())
        self.assertEqual(fresh_target.read_bytes(), fresh_bytes)
        self.assertEqual(existing_target.read_bytes(), overwrite_bytes)
        self.assertEqual(sha256_file(mod_zip), zip_sha_before)
        self.assertEqual(mod_zip.stat().st_mtime_ns, zip_mtime_before)
        self.assertEqual(self.list_zips(), zips_before)

        hist = self.call("history")
        self.assertTrue(hist["ok"], hist)
        self.assertEqual(len(hist["history"]), 2)
        mods_record = next(r for r in hist["history"] if r["kind"] == "mods")
        setup_record = next(r for r in hist["history"] if r["kind"] == "frameworks")
        self.assertEqual(setup_record["id"], setup_id)
        self.assertEqual(setup_record["status"], "installed")
        self.assertEqual(mods_record["status"], "installed")
        self.assertEqual(mods_record["sources"], [mod_zip.name])
        self.assertEqual(mods_record["count"], 2)
        self.assertCountEqual(
            mods_record["files"],
            [
                {"path": "archive/Mac/mod/wardrobe.archive", "replace": True},
                {"path": "archive/Mac/mod/sub/accessory.archive", "replace": False},
            ],
        )

        backup_file = (
            self.game
            / ".cp2077-mod-installer"
            / mods_record["id"]
            / "backup/archive/Mac/mod/wardrobe.archive"
        )
        self.assertTrue(backup_file.is_file())
        self.assertEqual(backup_file.read_bytes(), old_bytes)

        self.assertEqual(
            self.call("scan", files=[str(mod_zip)])["packages"][0]["state"],
            "installed",
        )
        self.assertEqual(self.call("plan", files=[str(mod_zip)])["changes"], [])

        rolled = self.call("rollback", transaction=mods_record["id"])
        self.assertTrue(rolled["ok"], rolled)
        self.assertFalse(fresh_target.exists())
        self.assertEqual(existing_target.read_bytes(), old_bytes)

        hist_after_rb = self.call("history")
        self.assertTrue(hist_after_rb["ok"], hist_after_rb)
        mods_after_rb = next(r for r in hist_after_rb["history"] if r["id"] == mods_record["id"])
        setup_after_rb = next(r for r in hist_after_rb["history"] if r["id"] == setup_id)
        self.assertEqual(mods_after_rb["status"], "rolled-back")
        self.assertIsNotNone(mods_after_rb["rolledBackAt"])
        self.assertEqual(setup_after_rb["status"], "installed")
        self.assertTrue(hist_after_rb["frameworks"]["tracked"])
        self.assertEqual(hist_after_rb["frameworks"]["missing"], [])
        self.assertNotEqual(sha256_file(self.exe), self.original_exe_sha)

        reset = self.call("reset")
        self.assertTrue(reset["ok"], reset)
        self.assertEqual(sha256_file(self.exe), self.original_exe_sha)
        self.assertFalse((self.game / "launch_red4ext.sh").exists())
        self.assertFalse((self.game / "red4ext/RED4ext.dylib").exists())
        self.assertEqual(existing_target.read_bytes(), old_bytes)
        self.assertEqual(sha256_file(mod_zip), zip_sha_before)
        self.assertEqual(mod_zip.stat().st_mtime_ns, zip_mtime_before)
        self.assertEqual(self.list_zips(), zips_before)

    def test_replaced_zip_with_same_length_payload_invalidates_preview(self):
        existing_target = self.game / "archive/Mac/mod/wardrobe.archive"
        existing_target.parent.mkdir(parents=True, exist_ok=True)
        existing_target.write_bytes(b"RDARold_1234")

        mod_zip = write_zip(
            self.downloads / "swap_same_len.zip",
            [
                ("archive/pc/mod/wardrobe.archive", b"RDARnew_AAAA"),
                ("archive/pc/mod/fresh.archive", b"RDARadd_BBBB"),
            ],
            compression=ZIP_STORED,
        )
        zip_size_before = mod_zip.stat().st_size
        zip_sha_before = sha256_file(mod_zip)

        setup = self.call("setup-native")
        self.assertTrue(setup["ok"], setup)
        setup_id = setup["history"][0]["id"]

        plan = self.call("plan", files=[str(mod_zip)])
        self.assertTrue(plan["ok"], plan)
        expected = plan["changes"]

        # Rewrite the original ZIP in-place with same-length different-content archive payload.
        write_zip(
            mod_zip,
            [
                ("archive/pc/mod/wardrobe.archive", b"RDARnew_AAAA"),
                ("archive/pc/mod/fresh.archive", b"RDARadd_CCCC"),
            ],
            compression=ZIP_STORED,
        )
        self.assertEqual(mod_zip.stat().st_size, zip_size_before)
        # Prove the payload really changed; size alone would not catch a same-length replacement.
        self.assertNotEqual(sha256_file(mod_zip), zip_sha_before)

        rejected = self.call(
            "install",
            files=[str(mod_zip)],
            expected=expected,
            replace=True,
        )
        self.assertFalse(rejected["ok"], rejected)
        self.assertEqual(rejected["message"], STALE_PREVIEW_ERROR)
        self.assertEqual(existing_target.read_bytes(), b"RDARold_1234")
        self.assertFalse((self.game / "archive/Mac/mod/fresh.archive").exists())
        self.assertEqual([r["id"] for r in self.call("history")["history"]], [setup_id])
        self.assertEqual(transaction_dirs(self.game), {setup_id})

    def test_modified_destination_with_same_length_invalidates_preview(self):
        existing_target = self.game / "archive/Mac/mod/wardrobe.archive"
        existing_target.parent.mkdir(parents=True, exist_ok=True)
        existing_target.write_bytes(b"RDARold_1111")

        mod_zip = write_zip(
            self.downloads / "dest_drift.zip",
            [
                ("archive/pc/mod/wardrobe.archive", b"RDARnew_2222"),
                ("archive/pc/mod/fresh.archive", b"RDARadd_3333"),
            ],
        )

        setup = self.call("setup-native")
        self.assertTrue(setup["ok"], setup)
        setup_id = setup["history"][0]["id"]

        plan = self.call("plan", files=[str(mod_zip)])
        self.assertTrue(plan["ok"], plan)
        expected = plan["changes"]

        # Modify destination after preview with identical byte length (12 bytes) but different content.
        # Detection must not depend on mtime changing inside one filesystem timestamp tick.
        existing_target.write_bytes(b"RDARold_9999")
        self.assertEqual(existing_target.stat().st_size, 12)
        self.assertNotEqual(existing_target.read_bytes(), b"RDARold_1111")

        rejected = self.call(
            "install",
            files=[str(mod_zip)],
            expected=expected,
            replace=True,
        )
        self.assertFalse(rejected["ok"], rejected)
        self.assertEqual(rejected["message"], STALE_PREVIEW_ERROR)
        self.assertEqual(existing_target.read_bytes(), b"RDARold_9999")
        self.assertFalse((self.game / "archive/Mac/mod/fresh.archive").exists())
        self.assertEqual([r["id"] for r in self.call("history")["history"]], [setup_id])
        self.assertEqual(transaction_dirs(self.game), {setup_id})

    def test_unconfirmed_or_unapproved_overwrite_is_rejected(self):
        existing_target = self.game / "archive/Mac/mod/wardrobe.archive"
        existing_target.parent.mkdir(parents=True, exist_ok=True)
        existing_target.write_bytes(b"RDARold_base")

        mod_zip = write_zip(
            self.downloads / "guard_checks.zip",
            [
                ("archive/pc/mod/wardrobe.archive", b"RDARnew_over"),
                ("archive/pc/mod/fresh.archive", b"RDARnew_item"),
            ],
        )

        setup = self.call("setup-native")
        self.assertTrue(setup["ok"], setup)
        setup_id = setup["history"][0]["id"]

        plan = self.call("plan", files=[str(mod_zip)])
        self.assertTrue(plan["ok"], plan)
        expected = plan["changes"]

        for label, extra in (
            ("missing_expected", {"replace": True}),
            ("none_expected", {"expected": None, "replace": True}),
            ("empty_expected", {"expected": [], "replace": True}),
        ):
            with self.subTest(case=label):
                rejected = self.call("install", files=[str(mod_zip)], **extra)
                self.assertFalse(rejected["ok"], rejected)
                self.assertEqual(rejected["message"], STALE_PREVIEW_ERROR)

        for label, extra in (
            ("replace_false", {"expected": expected, "replace": False}),
            ("replace_omitted", {"expected": expected}),
        ):
            with self.subTest(case=label):
                rejected = self.call("install", files=[str(mod_zip)], **extra)
                self.assertFalse(rejected["ok"], rejected)
                self.assertIn("已有不同文件", rejected["message"])
                self.assertIn("archive/Mac/mod/wardrobe.archive", rejected["message"])

        self.assertEqual(existing_target.read_bytes(), b"RDARold_base")
        self.assertFalse((self.game / "archive/Mac/mod/fresh.archive").exists())
        self.assertEqual([r["id"] for r in self.call("history")["history"]], [setup_id])
        self.assertEqual(transaction_dirs(self.game), {setup_id})


class DirectInstallBridgeProbeTest(unittest.TestCase):
    def test_mixed_zip_is_not_direct_install_via_bridge(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            home = root / "Home"
            home.mkdir()
            source = root / "Source"
            source.mkdir()

            cases = (
                (
                    "valid_mixed_redscript",
                    [
                        ("archive/pc/mod/a.archive", b"RDARmixed_asset"),
                        ("r6/scripts/foo.reds", b"public func MixedHello() -> Void {}\n"),
                    ],
                    True,
                ),
                (
                    "unmapped_scripts_member",
                    [
                        ("archive/pc/mod/a.archive", b"RDARmixed_asset"),
                        ("scripts/foo.reds", b"public func MixedHello() -> Void {}\n"),
                    ],
                    False,
                ),
            )
            for label, members, expected_ok in cases:
                with self.subTest(case=label):
                    mixed_zip = write_zip(root / f"{label}.zip", members)
                    sha_before = sha256_file(mixed_zip)
                    mtime_before = mixed_zip.stat().st_mtime_ns
                    res = invoke_bridge(
                        home,
                        {
                            "command": "mod-overview",
                            "profile": "native",
                            "source": str(source),
                            "zip": str(mixed_zip),
                        },
                    )
                    self.assertIs(res["ok"], expected_ok, res)
                    self.assertEqual(res["inputKind"], "mod")
                    self.assertIs(res["directInstall"], False)
                    self.assertNotIn(DIRECT_HINT, res.get("details", []))
                    self.assertEqual(sha256_file(mixed_zip), sha_before)
                    self.assertEqual(mixed_zip.stat().st_mtime_ns, mtime_before)

    @unittest.skipUnless(
        os.getenv("NIGHTCITY_SONGBIRD_ZIP") and Path(os.environ["NIGHTCITY_SONGBIRD_ZIP"]).is_file(),
        "set NIGHTCITY_SONGBIRD_ZIP to run the read-only real Songbird bridge check",
    )
    def test_real_songbird_fixture_mod_overview_is_direct_and_read_only(self):
        songbird = Path(os.environ["NIGHTCITY_SONGBIRD_ZIP"])
        before = songbird.stat()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            home = root / "Home"
            home.mkdir()
            source = root / "Source"
            source.mkdir()
            res = invoke_bridge(
                home,
                {
                    "command": "mod-overview",
                    "profile": "native",
                    "source": str(source),
                    "zip": str(songbird),
                },
            )
            created_zips = [p for p in root.rglob("*") if p.suffix.lower() == ".zip"]
            self.assertEqual(created_zips, [])

        after = songbird.stat()
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["inputKind"], "mod")
        self.assertIs(res["directInstall"], True)
        self.assertEqual(res["details"][-1], DIRECT_HINT)
        self.assertEqual(after.st_size, before.st_size)
        self.assertEqual(after.st_mtime_ns, before.st_mtime_ns)


if __name__ == "__main__":
    unittest.main()
