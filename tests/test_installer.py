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
            expected_files = [{"path": str(path.relative_to(self.game)), "replace": replace}
                              for path, replace in ((self.first, True), (self.second, False))]
            self.assertCountEqual(next(r for r in history if r["id"] == active)["files"], expected_files)
            self.assertTrue(self.call(verb, lang, transaction=active)["ok"])
            rolled = next(r for r in self.call("history", lang)["history"] if r["id"] == active)
            self.assertEqual(rolled["status"], "rolled-back")
            self.assertCountEqual(rolled["files"], expected_files)
            self.assertEqual(self.first.read_bytes(), b"RDARold")
            self.assertFalse(self.second.exists())

    def test_port_warning_tracks_content_across_processes_and_renames(self):
        with patch.dict(os.environ, {"HOME": str(self.source.parent)}):
            result = self.call("mod-export", profile="native", zip=str(self.pack),
                               output=str(self.source / "out"))
            self.assertTrue(result["ok"], result.get("message"))
            renamed = Path(result["path"]).rename(self.source / "moved.zip")
            def row(lang):
                reply = self.call("scan", lang, profile="native", files=[str(renamed)])
                return next(p for p in reply["packages"] if p["path"] == str(renamed))
            self.assertIn("experimental", row("en")["portWarning"].lower())
            self.assertIn("实验性", row("zh")["portWarning"])
            original = renamed.read_bytes()
            renamed.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            self.assertIsNone(row("en")["portWarning"])
            renamed.unlink()
            self.assertTrue(row("en")["missingImport"])

    def apply_set(self, action, ids=(), **options):
        fields = dict(action=action, ids=list(ids), **options)
        plan = self.call("library-plan", **fields)
        self.assertTrue(plan["ok"], plan)
        self.assertFalse(plan["issues"], plan)
        result = self.call("library-apply", token=plan["token"], **fields)
        self.assertTrue(result["ok"], result)
        return plan

    def test_individual_toggle_shared_files_and_restore_point(self):
        other = self.pack.with_name("Other.zip")
        with ZipFile(other, "w") as archive:
            archive.writestr("archive/pc/mod/metro.archive", b"RDARtest")
            archive.writestr("archive/pc/mod/other.archive", b"RDARmore")
        opts = dict(files=[str(self.pack), str(other)])
        plan = self.call("plan", **opts)
        self.assertEqual(len(plan["changes"]), 3)
        self.assertTrue(self.call("install", **opts, expected=plan["changes"], replace=True)["ok"])
        keys = [mods.digest(p) for p in (self.pack, other)]
        info = self.call("library-info", ids=keys[:1])
        self.assertIn("shared", {f["status"] for f in info["contents"]})
        self.assertTrue(self.call("library-save", label="My selection")["ok"])
        point = next(p for p in self.call("library-points")["points"] if p["name"])
        self.assertEqual(len(point["files"]), 3)
        self.pack.unlink()
        other.unlink()
        self.assertEqual(len(self.apply_set("disable", keys[:1])["delta"]), 1)
        self.assertEqual(self.first.read_bytes(), b"RDARold")
        self.assertTrue(self.second.exists())
        self.apply_set("enable", keys[:1])
        self.assertEqual(self.first.read_bytes(), b"RDARnew")
        self.apply_set("uninstall", keys[1:])
        self.assertTrue(self.second.exists())
        self.assertFalse(self.first.with_name("other.archive").exists())
        self.apply_set("switch", [])
        self.assertFalse(self.second.exists())
        self.apply_set("restore", point=point["id"])
        self.assertTrue(self.first.with_name("other.archive").exists())
        self.assertTrue(self.call("reset")["ok"])
        self.assertEqual(self.first.read_bytes(), b"RDARold")
        self.assertFalse(self.second.exists())
        self.assertTrue(self.call("library-points")["reclaim"])
        self.apply_set("cleanup")
        self.assertEqual(self.call("library-points")["reclaim"], 0)
        self.assertTrue(self.call("history")["history"])

    def test_profile_does_not_claim_existing_unmanaged_files(self):
        self.first.write_bytes(b"RDARnew")
        self.second.write_bytes(b"RDARtest")
        result = self.call("library-plan", action="switch", ids=[mods.digest(self.pack)])
        self.assertFalse(result["ok"])
        self.assertFalse(self.call("scan")["managed"])
        self.assertEqual(self.first.read_bytes(), b"RDARnew")
        self.assertEqual(self.second.read_bytes(), b"RDARtest")

    def test_port_warning_survives_disabled_mod_and_removed_zip(self):
        with patch.dict(os.environ, {"HOME": str(self.source.parent)}):
            key = mods.digest(self.pack)
            folder = mods.setup_cache_dir().parent / "port-receipts" / str(self.pack.stat().st_size)
            folder.mkdir(parents=True)
            (folder / (key + ".json")).write_text(json.dumps({"kind": "static"}))
            self.apply_set("switch", [key])
            self.apply_set("disable", [key])
            self.pack.unlink()
            row = self.call("scan", files=[])["managed"][0]
            self.assertIn("experimental", row["portWarning"].lower())
            review = self.call("library-plan", "zh", action="enable", ids=[key], files=[])
            self.assertIn("实验性", review["warnings"][0])
            self.assertFalse(self.second.exists())

    def test_cleanup_preserves_changed_backup(self):
        self.apply_set("switch", [mods.digest(self.pack)])
        self.assertTrue(self.call("reset")["ok"])
        backup = next((self.game / mods.STATE).glob("*/backup/archive/pc/mod/lights.archive"))
        backup.write_bytes(b"changed")
        review = self.call("library-plan", action="cleanup")
        self.assertEqual(review["delta"], [])
        self.assertEqual(self.call("library-points")["reclaim"], 0)
        self.assertEqual(backup.read_bytes(), b"changed")

    def test_preview_binds_zip_files_and_external_edits(self):
        ids = [mods.digest(self.pack)]
        self.apply_set("switch", ids)
        review = self.call("library-plan", action="disable", ids=ids)
        self.first.write_bytes(b"RDARext")
        blocked = self.call("library-apply", action="disable", ids=ids, token=review["token"])
        self.assertFalse(blocked["ok"])
        self.assertEqual(self.first.read_bytes(), b"RDARext")
        self.assertTrue(self.second.is_file())
        conflicts = self.call("library-conflicts")["issues"]
        self.assertEqual(conflicts[0]["reason"], "external")
        self.first.write_bytes(b"RDARnew")
        self.apply_set("disable", ids)
        last = next(row for row in self.call("history")["history"] if row.get("operation") == "disable")
        self.assertTrue(self.call("rollback", transaction=last["id"])["ok"])
        self.assertEqual(self.second.read_bytes(), b"RDARtest")
        self.assertTrue(self.call("scan")["managed"][0]["active"])
        self.assertFalse(self.call("library-plan", action="switch", ids=["a"*64])["ok"])

    def test_switch_conflicts_and_changed_zip(self):
        other = self.pack.with_name("Other.zip")
        with ZipFile(other, "w") as archive:
            archive.writestr("archive/pc/mod/lights.archive", b"RDARother")
        fields = dict(action="switch", ids=[mods.digest(self.pack), mods.digest(other)],
                      files=[str(self.pack), str(other)])
        plan = self.call("library-plan", **fields)
        self.assertEqual(plan["issues"][0]["reason"], "collision")
        self.assertFalse(self.call("library-apply", token=plan["token"], **fields)["ok"])
        fields["ids"].pop()
        plan = self.call("library-plan", **fields)
        self.pack.write_bytes(other.read_bytes())
        self.assertFalse(self.call("library-apply", token=plan["token"], **fields)["ok"])
        self.assertEqual(self.first.read_bytes(), b"RDARold")
        self.assertFalse(self.second.exists())

    def test_changed_destination_same_length_invalidates_preview(self):
        plan = self.call("plan")["changes"]
        self.first.write_bytes(b"RDARxyz")
        for expected in [None, plan]:
            self.assertFalse(self.call("install", expected=expected, replace=True)["ok"])
        self.assertEqual(self.first.read_bytes(), b"RDARxyz")
        self.assertFalse(self.second.exists())
        self.assertEqual(self.call("history")["history"], [])

    def test_changed_archive_same_length_invalidates_preview(self):
        plan = self.call("plan")["changes"]
        with ZipFile(self.pack, "w") as archive:
            archive.writestr("archive/pc/mod/lights.archive", b"RDARnew")
            archive.writestr("archive/pc/mod/metro.archive", b"RDARedit")
        self.assertFalse(self.call("install", expected=plan, replace=True)["ok"])
        self.assertFalse(self.second.exists())
        self.assertEqual(self.first.read_bytes(), b"RDARold")
        self.assertEqual(self.call("history")["history"], [])

    def test_conflict_report_lists_all_sources_and_targets(self):
        other = self.pack.with_name("Other.zip")
        with ZipFile(other, "w") as archive:
            archive.writestr("archive/pc/mod/Lights.archive", b"RDARa")
            archive.writestr("archive/pc/mod/metro.archive", b"RDARb")
        result = self.call("plan", files=[str(self.pack), str(other)])
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["collisions"]), 2)
        for collision in result["collisions"]:
            self.assertCountEqual(collision["packages"], [str(self.pack), str(other)])
        self.assertEqual(self.first.read_bytes(), b"RDARold")
        self.assertFalse(self.second.exists())

    def test_progress_stream_keeps_json_response_intact(self):
        with patch.dict(os.environ, NIGHTCITY_PROGRESS="1"):
            self.assertTrue(self.call("scan")["ok"])
            plan = self.call("plan")
            self.assertTrue(self.call("install", expected=plan["changes"], replace=True)["ok"])

    def test_large_file_scan_checks_content(self):
        data = b"RDAR" + bytes(16 * 1024 * 1024)
        with ZipFile(self.pack, "w") as archive:
            archive.writestr("archive/pc/mod/lights.archive", data)
        self.first.write_bytes(data)
        self.assertEqual(self.call("scan")["packages"][0]["state"], "installed")
        with self.first.open("r+b") as dest:
            dest.seek(-1, 2)
            dest.write(b"x")
        self.assertEqual(self.call("scan")["packages"][0]["state"], "updatable")

    def test_rollback_resumes_after_interruption(self):
        plan = self.call("plan")["changes"]
        record = self.call("install", expected=plan, replace=True)["history"][0]
        self.assertEqual(record["sources"], [self.pack.name])
        backup_copy = mods.shutil.copy2

        def interrupt_copy(src, dest, *args, **kwargs):
            if Path(dest).name == "restore-tmp":
                raise KeyboardInterrupt()
            return backup_copy(src, dest, *args, **kwargs)

        with patch.object(mods.shutil, "copy2", side_effect=interrupt_copy):
            with self.assertRaises(KeyboardInterrupt):
                mods.rollback(self.game, record["id"])
        self.assertEqual(self.call("history")["history"][0]["status"], "rolling-back")
        self.assertFalse(self.call("install", expected=self.call("plan")["changes"], replace=True)["ok"])
        done = self.call("rollback", transaction=record["id"])["history"][0]
        self.assertEqual(done["status"], "rolled-back")
        self.assertEqual(done["date"], record["date"])
        self.assertIsNotNone(done["rolledBackAt"])
        self.assertEqual(done["sources"], [self.pack.name])
        self.assertEqual(self.first.read_bytes(), b"RDARold")
        self.assertFalse(self.second.exists())

    def test_reset_preflights_older_backups_and_overlapping_writes(self):
        first = self.call("install", expected=self.call("plan")["changes"], replace=True)["history"][0]
        with ZipFile(self.pack, "w") as archive:
            archive.writestr("archive/pc/mod/lights.archive", b"RDARthird")
        self.assertTrue(self.call("install", expected=self.call("plan")["changes"], replace=True)["ok"])
        backup = self.game / mods.STATE / first["id"] / "backup" / self.first.relative_to(self.game)
        backup.write_bytes(b"unexpected")
        before = self.call("history")["history"]
        self.assertFalse(self.call("reset")["ok"])
        self.assertEqual(self.first.read_bytes(), b"RDARthird")
        self.assertEqual(self.call("history")["history"], before)
        backup.write_bytes(b"RDARold")
        self.assertTrue(self.call("reset")["ok"])
        self.assertEqual(self.first.read_bytes(), b"RDARold")
        self.assertFalse(self.second.exists())

    def test_legacy_pending_journal_and_invalid_record(self):
        record = self.call("install", expected=self.call("plan")["changes"], replace=True)["history"][0]
        state = self.game / mods.STATE
        path = state / record["id"] / "journal.json"
        mods.write_json(path, {"status": "pending", "files": json.loads(path.read_text())["files"]})
        other = state / ("f" * 32)
        other.mkdir()
        mods.write_json(other / "journal.json", {"status": "installed", "files": [None]})
        report = self.call("history")
        self.assertEqual(report["damagedRecords"], [other.name])
        self.assertFalse(self.call("reset")["ok"])
        old = report["history"]
        self.assertEqual(len(old), 1)
        self.assertEqual(old[0]["sources"], [])
        self.assertTrue(self.call("rollback", transaction=record["id"])["ok"])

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
            archive.writestr("Museum-1.0/red4ext/plugins/Museum/", b"")
            archive.writestr("Museum-1.0/red4ext/plugins/Museum/sub/legacy.DLL", b"sample")
            archive.writestr("Museum-1.0/red4ext/plugins/Museum/Tweaks/map.yaml", "example: true")
        analysis = self.call("port", portAction="analyze", zip=str(plugin_zip))
        self.assertEqual(analysis["port"]["code"], 1)
        result = self.call("port", portAction="package", zip=str(plugin_zip))
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["port"]["complete"])
        self.assertIsNone(result["port"]["output"])
        self.assertFalse((self.source / "mods/incomplete").exists())
        result = self.call("port", portAction="package", zip=str(plugin_zip), exportPartial=True)
        output = Path(result["port"]["output"])
        self.assertEqual(output.parent.name, "incomplete")
        self.assertFalse(self.call("plan", files=[str(output)])["ok"])
        with ZipFile(output) as archive:
            self.assertIn("r6/tweaks/Museum/map.yaml", archive.namelist())
            self.assertFalse(any(n.lower().endswith(".dll") for n in archive.namelist()))

    @unittest.skipUnless(os.getenv("NIGHTCITY_FRAMEWORK_ZIPS"), "requires a native release fixture")
    def test_mixed_release_reuses_verified_native_counterpart(self):
        release = Path(os.environ["NIGHTCITY_FRAMEWORK_ZIPS"]) / "RED4ext-macOS-arm64-0.3.0.zip"
        folder = "red4ext/plugins/ArchiveXL/"
        with ZipFile(release) as archive:
            library = archive.read("RED4ext-macOS-arm64-0.3.0/" + folder + "ArchiveXL.dylib")
        for title, native, extra in (("paired", library, False), ("invalid", b"fixture", False),
                                      ("missing-helper", library, True)):
            source = self.source / (title + ".zip")
            with ZipFile(source, "w") as archive:
                archive.writestr(folder + "ArchiveXL.dll", b"windows fixture")
                archive.writestr(folder + "ArchiveXL.dylib", native)
                if extra:
                    archive.writestr(folder + "helper.dll", b"windows helper fixture")
            result = self.call("port", portAction="package", zip=str(source), profile="native")
            if title == "paired":
                self.assertTrue(result["ok"], result)
                with ZipFile(result["port"]["output"]) as output:
                    self.assertEqual(output.read(folder + "ArchiveXL.dylib"), library)
                    self.assertNotIn(folder + "ArchiveXL.dll", output.namelist())
            else:
                self.assertFalse(result["ok"], result)
                self.assertIsNone(result["port"]["output"])

    def test_failed_native_build_is_not_installable(self):
        from contextlib import redirect_stdout
        from io import StringIO
        source = self.source / "wrapped.zip"
        with ZipFile(source, "w") as archive:
            archive.writestr("release/red4ext/plugins/NightCityCheck/NightCityCheck.dll", b"fixture")
        with patch.object(mods, "port_build", side_effect=OSError("checker unavailable")), redirect_stdout(StringIO()):
            output, complete = mods.port_package(source, self.source / "mods", self.game, "native", export_partial=True)
        self.assertFalse(complete)
        self.assertTrue(mods.inspect(output).errors)
        self.assertFalse(self.call("plan", files=[str(output)])["ok"])

    def test_tweak_collision_and_deduplication(self):
        source = self.source / "tweaks.zip"
        target = "r6/tweaks/Museum/options.yaml"
        options = dict(portAction="package", zip=str(source), exportPartial=True)
        for data in (b"other", b"same"):
            with ZipFile(source, "w") as archive:
                archive.writestr("wrapper/red4ext/plugins/Museum/Tweaks/options.yaml", b"same")
                archive.writestr("wrapper/" + target, data)
            result = self.call("port", **options)
            if data == b"other":
                self.assertIn(target, result["message"])
                self.assertNotIn("port", result)
            else:
                with ZipFile(result["port"]["output"]) as archive:
                    self.assertEqual(archive.read(target), b"same")
                    self.assertEqual(archive.namelist().count(target), 1)

    def test_fresh_crossover_dependencies(self):
        source = self.source / "mod.zip"
        with ZipFile(source, "w") as archive:
            archive.writestr("r6/tweaks/metro.yaml", "QA: true")
        files = [str(source)]
        self.assertFalse(self.call("plan", files=files)["ok"])
        folder = self.source / "frameworks"
        folder.mkdir()
        for name in ("tweakxl", "redscript", "red4ext"):
            with ZipFile(folder / (name + ".zip"), "w") as archive:
                for marker in mods.FRAMEWORKS[name][0]:
                    archive.writestr(marker, b"fixture")
        plan = self.call("plan", files=files)
        self.assertTrue(plan["ok"], plan)
        self.assertEqual(plan["order"][-2:], ["tweakxl.zip", source.name])
        self.assertCountEqual(plan["order"][:2], ["redscript.zip", "red4ext.zip"])
        self.assertTrue(self.call("install", files=files, expected=plan["changes"])["ok"])
        folder.rename(self.source / "stored")
        self.assertEqual(self.call("plan", files=files)["changes"], [])
        self.assertTrue(self.call("reset")["ok"])
        self.assertFalse((self.game / "r6/tweaks/metro.yaml").exists())

    @unittest.skipUnless(sys.platform == "darwin" and mods.platform.machine() == "arm64", "Apple Silicon only")
    def test_native_setup_rejects_unsupported_game_and_bad_download(self):
        from struct import pack
        from uuid import UUID
        binary = self.game / mods.MAC_EXE
        binary.parent.mkdir(parents=True)
        def fixture(uuid):
            header = pack("<8I", 0xfeedfacf, 0x100000c, 0, 2, 1, 24, 0, 0)
            binary.write_bytes(header + pack("<2I", 0x1b, 24) + UUID(uuid).bytes)
        fixture("11111111-1111-1111-1111-111111111111")
        self.assertIn("UUID", self.call("setup-native", profile="native")["message"])
        fixture(mods.NATIVE_GAME_UUID)
        original = binary.read_bytes()
        folder = self.source / "native-setup"
        folder.mkdir()
        (folder / "redscript-v0.5.32-macos.zip").write_bytes(b"wrong")
        self.assertIn("SHA-256", self.call("setup-native", profile="native")["message"])
        self.assertEqual(binary.read_bytes(), original)
        self.assertFalse((self.game / mods.STATE).exists())

    def test_loose_archive_and_invalid_resource(self):
        source = self.source / "Metro.zip"
        options = dict(portAction="package", zip=str(source))
        with ZipFile(source, "w") as archive:
            archive.writestr("Metro-v2/metro.archive", b"RDARfixture")
            archive.writestr("Metro-v2/metro.archive.xl", b"fixture")
        result = self.call("port", **options)
        self.assertTrue(result["ok"], result)
        with ZipFile(result["port"]["output"]) as archive:
            self.assertEqual(archive.read("archive/Mac/mod/metro.archive"), b"RDARfixture")
            self.assertEqual(archive.read("archive/Mac/mod/metro.archive.xl"), b"fixture")
        with ZipFile(source, "w") as archive:
            archive.writestr("metro.archive", b"invalid")
        self.assertFalse(self.call("port", **options)["ok"])

    @unittest.skipUnless(os.getenv("NIGHTCITY_FRAMEWORK_ZIPS"), "requires native framework fixtures")
    def test_release_library_reuses_two_standalone_plugins(self):
        from struct import pack
        from uuid import UUID
        binary = self.game / mods.MAC_EXE
        binary.parent.mkdir(parents=True)
        header = pack("<8I", 0xfeedfacf, 0x100000c, 0, 2, 1, 24, 0, 0) + pack("<2I", 0x1b, 24)
        binary.write_bytes(header + UUID(mods.NATIVE_GAME_UUID).bytes)
        upstream = Path(os.environ["NIGHTCITY_FRAMEWORK_ZIPS"]) / "RED4ext-macOS-arm64-0.3.0.zip"
        def make_zip(name, contents):
            path = self.source / name
            with ZipFile(path, "w") as archive:
                for filename, data in contents.items():
                    archive.writestr(filename, data)
            return path
        def action(verb, archive, **options):
            return self.call("port", profile="native", zip=str(archive), portAction=verb, **options)
        combined = {}
        expected = {}
        with ZipFile(upstream) as release:
            for name in ("ArchiveXL", "TweakXL"):
                folder = "red4ext/plugins/" + name + "/"
                dll, dylib = folder + name + ".dll", folder + name + ".dylib"
                win = {dll: b"windows test fixture", folder + "settings.json": b"v1"}
                mac = {dylib: release.read("RED4ext-macOS-arm64-0.3.0/" + dylib),
                       folder + "settings.json": b"mac-v1"}
                original = make_zip(name + "-windows.zip", win)
                counterpart = make_zip(name + "-mac.zip", mac)
                wrong = make_zip("Wrong.zip", {"red4ext/plugins/Other/Other.dylib": mac[dylib]})
                self.assertFalse(action("register", original, macZip=str(wrong))["ok"])
                invalid = make_zip("Invalid.zip", {dylib: b"invalid dylib"})
                self.assertFalse(action("register", original, macZip=str(invalid))["ok"])
                registered = action("register", original, macZip=str(counterpart))
                self.assertTrue(registered["ok"], registered)
                self.assertTrue(action("register", original, macZip=str(counterpart))["ok"])
                whole = action("package", original)
                self.assertTrue(whole["ok"], whole)
                with ZipFile(whole["port"]["output"]) as built, ZipFile(counterpart) as paired:
                    self.assertEqual(
                        {i.filename: built.read(i) for i in built.infolist()},
                        {i.filename: paired.read(i) for i in paired.infolist()},
                    )
                combined.update(win)
                expected.update(mac)
        combined["archive/pc/mod/museum.archive"] = b"RDARunchanged"
        collection = make_zip("Museum.zip", {"Museum-1.0/" + p: v for p, v in combined.items()})
        result = action("package", collection)
        self.assertTrue(result["ok"], result)
        with ZipFile(result["port"]["output"]) as archive:
            for path, data in expected.items():
                self.assertEqual(archive.read(path), data)
            self.assertEqual(archive.read("archive/Mac/mod/museum.archive"), b"RDARunchanged")
            self.assertFalse(any(p.endswith(".dll") for p in archive.namelist()))
        for path in ("red4ext/plugins/TweakXL/TweakXL.dll", "red4ext/plugins/ArchiveXL/settings.json"):
            changed = make_zip("Updated.zip", {**combined, path: b"different"})
            self.assertFalse(action("package", changed)["ok"])
        # The pairing target comes from the pinned offline tool metadata, not
        # from the disposable game fixture's executable UUID.
        entry = next((self.source / "mac-ports").rglob("mac.zip"))
        entry.write_bytes(b"changed")
        self.assertIn("checksum", action("package", collection)["message"])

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
