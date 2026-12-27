"""First-time Mac framework setup: download cache, resume and progress."""
import hashlib
import json
import os
import signal
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "installer"))
os.environ.setdefault("NIGHTCITY_LANG", "zh")

import cp2077_mods as mods


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class DownloadReleaseTest(unittest.TestCase):
    def test_success_moves_part_file(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "pkg.zip"
            part = target.with_suffix(target.suffix + ".part")

            def fake_run(args, **kwargs):
                part.write_bytes(b"payload")
                return subprocess.CompletedProcess(args, 0, "", "")

            with patch.object(mods.subprocess, "run", side_effect=fake_run):
                self.assertTrue(mods.download_release("https://example.invalid/x.zip", target, "x.zip"))
            self.assertEqual(target.read_bytes(), b"payload")
            self.assertFalse(part.exists())

    def test_interrupted_download_survives_a_new_setup_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp) / "cache"
            cache.mkdir()
            checksum = hashlib.sha256(b"payload").hexdigest()
            url = "https://example.invalid/framework.zip"
            def interrupted(args, **kwargs):
                part = Path(args[args.index("--output") + 1])
                part.write_bytes(b"pay")
                return subprocess.CompletedProcess(args, 18, "", "interrupted")
            def resumed(args, **kwargs):
                part = Path(args[args.index("--output") + 1])
                self.assertIn("--continue-at", args)
                self.assertEqual(part.read_bytes(), b"pay")
                with part.open("ab") as out:
                    out.write(b"load")
                return subprocess.CompletedProcess(args, 0, "", "")
            with tempfile.TemporaryDirectory() as first, patch.object(mods.subprocess, "run", interrupted):
                with self.assertRaises(mods.ModError):
                    mods.fetch_framework(url, Path(first) / "framework.zip", checksum, cache)
            self.assertFalse((cache / "framework.zip").exists())
            with tempfile.TemporaryDirectory() as second, patch.object(mods.subprocess, "run", resumed):
                dest = Path(second) / "framework.zip"
                mods.fetch_framework(url, dest, checksum, cache)
                self.assertEqual(dest.read_bytes(), b"payload")
                self.assertEqual(sha(cache / dest.name), checksum)
                self.assertFalse(list(cache.glob("*.part")))

    def test_failure_returns_false(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "pkg.zip"
            failed = subprocess.CompletedProcess([], 1, "", "network down")
            with patch.object(mods.subprocess, "run", return_value=failed):
                self.assertFalse(mods.download_release("https://example.invalid/x.zip", target, "x.zip"))


class SetupCacheTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game_root = self.root / "Game"
        self.game_root.mkdir()
        self.binary = self.root / "CleanBinary"
        self.binary.write_bytes(b"fake-game-binary")
        self.source = self.root / "Source"
        self.source.mkdir()
        self.home = patch.dict(os.environ, {"HOME": str(self.root / "home")})
        self.home.start()
        self.addCleanup(self.home.stop)

        redscript = self.root / "redscript.zip"
        with zipfile.ZipFile(redscript, "w") as z:
            z.writestr("engine/tools/scc", "#!/bin/sh\n")
        red4ext = self.root / "red4ext.zip"
        with zipfile.ZipFile(red4ext, "w") as z:
            z.writestr("RED4ext-macOS-arm64-0.3.0/red4ext/RED4ext.dylib", b"dylib")
            z.writestr("RED4ext-macOS-arm64-0.3.0/red4ext/macos/scripts/install_macos.sh",
                       "#!/bin/bash\ntouch red4ext/RED4ext.dylib\n")
        self.releases = (
            (f"https://example.invalid/{redscript.name}", sha(redscript), ""),
            (f"https://example.invalid/{red4ext.name}", sha(red4ext), "RED4ext-macOS-arm64-0.3.0/"),
        )
        self.zips = {redscript.name: redscript, red4ext.name: red4ext}

    def run_setup(self, download=None, takeover=False, install_mock=None, game_uuid=None, trust_manifest=False):
        lines = []

        def download_hook(url, target, label):
            name = url.rsplit("/", 1)[1]
            Path(target).write_bytes(self.zips[name].read_bytes())
            return True

        patches = [
            patch.object(mods, "NATIVE_RELEASES", self.releases),
            patch.object(mods, "check_game", return_value=(self.binary, {"uuid": game_uuid or mods.NATIVE_GAME_UUID,
                                                                         "version": "2.5.0"})),
            patch.object(mods, "injection_ready", return_value=True),
            patch.object(mods, "mac_dependency", return_value=None),
            (patch.object(mods, "install", side_effect=install_mock) if install_mock is not None
             else patch.object(mods, "install")),
            patch.object(mods, "download_release", side_effect=download or download_hook),
            patch.object(mods, "digest", wraps=mods.digest),
            patch("builtins.print", lambda *args, **kwargs: lines.append(" ".join(map(str, args)))),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        mods.setup_native(self.game_root, self.source, "native", takeover=takeover, trust_manifest=trust_manifest)
        return lines

    def test_first_setup_downloads_then_caches(self):
        lines = self.run_setup()
        cache = mods.setup_cache_dir()
        for name in self.zips:
            self.assertTrue((cache / name).is_file(), name)
        self.assertTrue(any("下载" in line for line in lines))
        self.assertTrue(any("写入游戏目录" in line for line in lines))

    def test_second_setup_uses_cache_without_download(self):
        self.run_setup()
        def forbid_download(*args, **kwargs):
            raise AssertionError("second setup must not download again")
        lines = self.run_setup(download=forbid_download)
        self.assertTrue(any("缓存" in line for line in lines), lines)

    def test_bad_offline_copy_preserves_verified_cache(self):
        self.run_setup()
        offline = self.source / "native-setup"
        offline.mkdir(parents=True, exist_ok=True)
        (offline / "redscript.zip").write_bytes(b"bad copy")
        with self.assertRaises(mods.ModError):
            self.run_setup()
        self.assertEqual(sha(mods.setup_cache_dir() / "redscript.zip"), sha(self.zips["redscript.zip"]))

    def test_offline_folder_preferred(self):
        offline = self.source / "native-setup"
        offline.mkdir()
        for name, path in self.zips.items():
            (offline / name).write_bytes(path.read_bytes())
        lines = self.run_setup(download=lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no download")))
        self.assertTrue(any("本地前置包" in line for line in lines), lines)


if __name__ == "__main__":
    unittest.main()


class FrameworkStateTest(unittest.TestCase):
    """History explains framework state even when the manager did not install it."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game = self.root / "Game"
        self.game.mkdir()
        self.source = self.root / "Source"
        self.source.mkdir()
        sys.path.insert(0, str(ROOT / "app"))
        sys.path.insert(0, str(ROOT / "installer"))
        import bridge
        self.bridge = bridge

    def install_markers(self):
        for markers in mods.MAC_MARKERS.values():
            for rel in markers:
                path = self.game / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"x")

    def test_detects_external_setup(self):
        self.install_markers()
        state = self.bridge.framework_state(self.game, "native")
        self.assertEqual(state["missing"], [])
        self.assertEqual(len(state["installed"]), len(mods.MAC_MARKERS))
        self.assertFalse(state["tracked"])

    def test_detects_tracked_setup(self):
        self.install_markers()
        journal_dir = self.game / mods.STATE / "0123456789abcdef0123456789abcdef"
        journal_dir.mkdir(parents=True)
        (journal_dir / "journal.json").write_text(json.dumps({
            "status": "installed",
            "files": [{"path": mods.MAC_EXE, "old": None, "new": "abc"},
                      {"path": "launch_red4ext.sh", "old": None, "new": "abc"}]}), encoding="utf-8")
        state = self.bridge.framework_state(self.game, "native")
        self.assertTrue(state["tracked"])
        checks = {item["name"]: item for item in state["checks"]}
        self.assertEqual(checks["red4ext"]["origin"], "changed")
        self.assertEqual(checks["redscript"]["origin"], "external")
        self.assertTrue(checks["redscript"]["issue"])
        self.assertTrue(checks["red4ext"]["target"])

    def test_reports_missing_frameworks(self):
        state = self.bridge.framework_state(self.game, "native")
        self.assertTrue(state["missing"])


class SetupTakeoverTest(SetupCacheTest):
    """Frameworks installed outside the manager can be adopted, backed up and rolled back."""

    def make_conflict(self):
        target = self.game_root / "red4ext/RED4ext.dylib"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"older-framework-from-another-tool")
        return target

    def test_conflict_requires_adoption(self):
        self.make_conflict()
        with self.assertRaises(mods.SetupConflict) as caught:
            self.run_setup()
        self.assertIn("其他方式安装", str(caught.exception))
        self.assertIn("red4ext/RED4ext.dylib", str(caught.exception))

    def test_takeover_replaces_and_can_roll_back(self):
        self.make_conflict()
        recordings = []

        def recording_install(*args, **kwargs):
            recordings.append(kwargs)

        lines = self.run_setup(takeover=True, install_mock=recording_install)
        self.assertTrue(recordings, "install must run")
        self.assertTrue(recordings[-1].get("takeover"), "setup must pass takeover to install")
        self.assertTrue(any("接管" in line for line in lines))


class SetupKnownStateTest(SetupCacheTest):
    def test_setup_finishes_journal_after_cancellation_request(self):
        previous = signal.getsignal(signal.SIGTERM)
        def commit(*args, **kwargs):
            self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_IGN)
        self.run_setup(install_mock=commit)
        self.assertEqual(signal.getsignal(signal.SIGTERM), previous)


    def test_only_active_unchanged_framework_files_are_managed(self):
        rel = "red4ext/RED4ext.dylib"
        target = self.game_root / rel
        target.parent.mkdir(parents=True)
        target.write_bytes(b"previous-framework")
        journal = self.game_root / mods.STATE / ("a" * 32) / "journal.json"
        journal.parent.mkdir(parents=True)
        for status, recorded, allowed in (("installed", sha(target), True),
                                         ("rolled-back", sha(target), False),
                                         ("installed", "different", False)):
            journal.write_text(json.dumps({"status": status, "files": [
                {"path": mods.MAC_EXE, "new": "abc"}, {"path": rel, "new": recorded}]}))
            with self.subTest(status=status, recorded=recorded):
                if allowed:
                    self.run_setup()
                else:
                    with self.assertRaises(mods.SetupConflict):
                        self.run_setup()


class SetupManifestTest(SetupCacheTest):
    """Admin-provided offline manifest lets newer framework builds run without an app update."""

    def write_manifest(self, game_uuid=None, mutate=None):
        offline = self.source / "native-setup"
        offline.mkdir(exist_ok=True)
        packages = []
        for name, path in self.zips.items():
            (offline / name).write_bytes(path.read_bytes())
            wrapper = "" if name.startswith("redscript") else "RED4ext-macOS-arm64-0.3.0/"
            entry = {"file": name, "sha256": sha(path), "wrapper": wrapper}
            if mutate:
                mutate(entry)
            packages.append(entry)
        manifest = {"packages": packages}
        if game_uuid:
            manifest["game_uuid"] = game_uuid
        (offline / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_unselected_manifest_cannot_override_pins(self):
        self.write_manifest(mutate=lambda item: item.update(sha256="0" * 64))
        self.run_setup()

    def test_manifest_uses_local_packages_without_network(self):
        self.write_manifest()
        recordings = []
        lines = self.run_setup(trust_manifest=True, download=lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("manifest setup must not download")),
            install_mock=lambda *args, **kwargs: recordings.append(kwargs))
        self.assertTrue(recordings)
        self.assertTrue(any("离线清单" in line for line in lines), lines)

    def test_manifest_bad_game_uuid_rejected(self):
        self.write_manifest(game_uuid="11111111-1111-1111-1111-111111111111")
        with self.assertRaises(mods.ModError) as caught:
            self.run_setup(trust_manifest=True)
        self.assertIn("UUID", str(caught.exception))

    def test_manifest_allows_other_game_build(self):
        custom = "22222222-2222-2222-2222-222222222222"
        self.write_manifest(game_uuid=custom)
        self.run_setup(trust_manifest=True, game_uuid=custom,
                       download=lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no download")))

    def test_manifest_without_uuid_blocks_other_build(self):
        self.write_manifest()
        with self.assertRaises(mods.ModError):
            self.run_setup(trust_manifest=True, game_uuid="22222222-2222-2222-2222-222222222222")

    def test_manifest_bad_hash_rejected(self):
        self.write_manifest(mutate=lambda entry: entry.update({"sha256": "0" * 64}))
        with self.assertRaises(mods.ModError):
            self.run_setup(trust_manifest=True)


class UpstreamTest(unittest.TestCase):
    def test_pinned_versions(self):
        pinned = mods.pinned_framework_versions()
        self.assertEqual(pinned.get("redscript"), "v0.5.32")
        self.assertEqual(pinned.get("RED4ext-macos"), "0.3.0")

    def test_upstream_versions_success(self):
        payload = json.dumps({"tag_name": "v9.9.9", "html_url": "https://example.invalid/r"})
        run = subprocess.CompletedProcess([], 0, payload, "")
        with patch.object(mods.subprocess, "run", return_value=run):
            result = mods.upstream_versions()
        self.assertEqual(result["redscript"]["tag"], "v9.9.9")
        self.assertEqual(result["RED4ext-macos"]["tag"], "v9.9.9")

    def test_upstream_versions_offline(self):
        failed = subprocess.CompletedProcess([], 6, "", "could not resolve host")
        with patch.object(mods.subprocess, "run", return_value=failed):
            result = mods.upstream_versions()
        self.assertIsNone(result["redscript"])
        self.assertIsNone(result["RED4ext-macos"])
