"""Build 46 regression tests: pure-resource archive direct-install preview.

All synthetic archives live in the per-test TemporaryDirectory managed by
ModExportBase. Real fixture tests only read the two sample ZIPs and verify
their size/mtime never change; they skip when the samples are absent.
"""
import io
import os

os.environ["NIGHTCITY_LANG"] = "zh"  # assertions below use the Chinese UI strings

import stat  # noqa: E402
import struct  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402
import zipfile  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402
from unittest.mock import patch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.test_mod_export import ModExportBase  # noqa: E402
import mod_export  # noqa: E402

RDAR = b"RDAR" + b"\x00" * 28
HINT = "纯资源包（.archive）：无需重打包，可直接进入 Mac 安装预览。"
_REDS = "public native func Hello() -> Void;\n"
SONGBIRD = Path(os.environ.get("NIGHTCITY_SONGBIRD_ZIP") or ROOT / ".local-ai/eval/songbird.zip")
MIXED_SAMPLE = Path(os.environ.get("NIGHTCITY_SAMPLE_ZIP") or ROOT / ".local-ai/eval/multifile-sample.zip")


class _Unseekable(io.RawIOBase):
    """File wrapper that makes zipfile emit data descriptors (flag bit 3)."""

    def __init__(self, handle):
        self._handle = handle

    def writable(self):
        return True

    def write(self, data):
        return self._handle.write(data)

    def flush(self):
        self._handle.flush()

    def seekable(self):
        return False

    def tell(self):
        raise OSError("not seekable")


class DirectPreviewBase(ModExportBase):
    def make_zip(self, name, files, *, dirs=(), compression=zipfile.ZIP_DEFLATED):
        path = self.root / name
        if isinstance(files, dict):
            files = list(files.items())
        with zipfile.ZipFile(path, "w", compression) as archive:
            for directory in dirs:
                info = zipfile.ZipInfo(directory if directory.endswith("/") else directory + "/")
                info.external_attr = (stat.S_IFDIR | 0o755) << 16
                archive.writestr(info, b"")
            for arcname, data in files:
                archive.writestr(arcname, data)
        return path

    def make_raw_zip(self, name, entries):
        """entries: list of (ZipInfo, data) for symlink/encrypted/regular modes."""
        path = self.root / name
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for info, data in entries:
                archive.writestr(info, data)
        return path

    def make_data_descriptor_zip(self, name, files):
        path = self.root / name
        with open(path, "wb") as raw:
            with zipfile.ZipFile(_Unseekable(raw), "w", zipfile.ZIP_DEFLATED) as archive:
                for arcname, data in files:
                    archive.writestr(arcname, data)
        return path


class DirectInstallReadyTest(DirectPreviewBase):
    # ---- positive cases ------------------------------------------------

    def test_accepts_pc_mod_archive(self):
        path = self.make_zip("pc.zip", [("archive/pc/mod/foo.archive", RDAR + b"payload")])
        self.assertIs(mod_export.direct_install_ready(path), True)
        self.assertIs(mod_export.direct_install_ready(str(path)), True)

    def test_accepts_mac_mod_archive(self):
        path = self.make_zip("mac.zip", [("archive/Mac/mod/foo.archive", RDAR + b"payload")])
        self.assertIs(mod_export.direct_install_ready(path), True)

    def test_accepts_mixed_case_and_deep_subdirectory(self):
        path = self.make_zip("deep.zip", [
            ("Archive/PC/Mod/Sub/Dir/Foo.ARCHIVE", RDAR + b"a"),
            ("archive/MAC/mod/another/deep/bar.Archive", RDAR + b"b"),
        ])
        self.assertIs(mod_export.direct_install_ready(path), True)

    def test_accepts_multiple_distinct_archives(self):
        path = self.make_zip("multi.zip", [
            ("archive/pc/mod/foo.archive", RDAR + b"one"),
            ("archive/pc/mod/sub/bar.archive", RDAR + b"two"),
            ("archive/Mac/mod/extra.archive", RDAR + b"three"),
        ])
        self.assertIs(mod_export.direct_install_ready(path), True)

    def test_accepts_directory_entries_and_macos_metadata(self):
        archive = zipfile.ZipInfo("archive/pc/mod/foo.archive")
        archive.external_attr = (stat.S_IFREG | 0o644) << 16
        path = self.make_raw_zip("clean.zip", [
            (archive, RDAR + b"payload"),
        ])
        # Add explicit directory entries and junk metadata that must be ignored.
        with zipfile.ZipFile(path, "a") as z:
            for directory in ("archive/", "archive/pc/", "archive/pc/mod/", "__MACOSX/"):
                info = zipfile.ZipInfo(directory)
                info.external_attr = (stat.S_IFDIR | 0o755) << 16
                z.writestr(info, b"")
            z.writestr("__MACOSX/archive/pc/mod/foo.archive", b"not rdar at all")
            z.writestr("__MACOSX/archive/pc/mod/._foo.archive", b"not rdar")
            z.writestr("archive/pc/mod/._foo.archive", b"not rdar")
            z.writestr("archive/pc/mod/.DS_Store", b"not rdar")
            z.writestr(".DS_Store", b"not rdar")
            z.writestr("._root", b"not rdar")
        self.assertIs(mod_export.direct_install_ready(path), True)

    def test_accepts_data_descriptor_member(self):
        path = self.make_data_descriptor_zip("descriptor.zip", [
            ("archive/pc/mod/foo.archive", RDAR + b"payload"),
        ])
        with zipfile.ZipFile(path) as archive:
            info = archive.infolist()[0]
            self.assertTrue(info.flag_bits & 8, info.flag_bits)
            self.assertFalse(info.flag_bits & 1, info.flag_bits)
        self.assertIs(mod_export.direct_install_ready(path), True)

    def test_accepts_archive_with_only_four_byte_rdar_header(self):
        path = self.make_zip("minimal.zip", [("archive/pc/mod/foo.archive", b"RDAR")])
        self.assertIs(mod_export.direct_install_ready(path), True)

    # ---- negative cases: extra effective members -----------------------

    def test_rejects_extra_effective_members(self):
        cases = {
            "reds": ("r6/scripts/foo.reds", _REDS.encode()),
            "xl": ("archive/pc/mod/foo.xl", b"<xl/>"),
            "xl_uppercase": ("archive/pc/mod/foo.XL", b"<xl/>"),
            "dll": ("red4ext/plugins/Foo/Foo.dll", b"MZ-fake"),
            "yaml": ("r6/tweaks/foo.yaml", b"foo: 1\n"),
            "README": ("README.md", b"# hi\n"),
            "exe": ("tool.exe", b"MZ-fake"),
        }
        for label, (arcname, data) in cases.items():
            with self.subTest(label=label):
                path = self.make_zip(f"extra-{label}.zip", [
                    ("archive/pc/mod/foo.archive", RDAR + b"payload"),
                    (arcname, data),
                ])
                self.assertIs(mod_export.direct_install_ready(path), False)

    def test_metadata_does_not_mask_an_extra_effective_member(self):
        path = self.make_zip("extra-exe.zip", [
            ("archive/pc/mod/foo.archive", RDAR + b"payload"),
            ("bin/x64/plugins/evil.exe", b"MZ-fake"),
            ("__MACOSX/archive/pc/mod/foo.archive", b"not rdar"),
        ])
        self.assertIs(mod_export.direct_install_ready(path), False)

    # ---- negative cases: layout / content ------------------------------

    def test_rejects_archive_outside_allowed_roots(self):
        cases = {
            "bare_root_archive": [("foo.archive", RDAR)],
            "three_segments_pc": [("archive/pc/foo.archive", RDAR)],
            "three_segments_mac": [("archive/Mac/foo.archive", RDAR)],
            "wrong_tail_directory": [("archive/pc/content/foo.archive", RDAR)],
            "wrapper_directory": [("wrapper/archive/pc/mod/foo.archive", RDAR)],
            "redmod_directory": [("mods/Foo/archives/foo.archive", RDAR)],
            "redmod_with_wrapper": [("mods/Foo/archives/sub/foo.archive", RDAR)],
        }
        for label, files in cases.items():
            with self.subTest(label=label):
                path = self.make_zip(f"layout-{label}.zip", files)
                self.assertIs(mod_export.direct_install_ready(path), False)

    def test_rejects_empty_or_directory_only_zips(self):
        empty = self.root / "empty.zip"
        with zipfile.ZipFile(empty, "w"):
            pass
        self.assertIs(mod_export.direct_install_ready(empty), False)
        dirs_only = self.root / "dirs-only.zip"
        with zipfile.ZipFile(dirs_only, "w") as archive:
            for directory in ("archive/", "archive/pc/", "archive/pc/mod/"):
                archive.writestr(zipfile.ZipInfo(directory), b"")
        self.assertIs(mod_export.direct_install_ready(dirs_only), False)

    def test_rejects_only_metadata_and_directories(self):
        path = self.make_zip("metadata-only.zip", [
            ("__MACOSX/archive/pc/mod/foo.archive", RDAR),
            ("archive/pc/mod/.DS_Store", b"junk"),
            ("archive/pc/mod/._foo.archive", RDAR),
        ], dirs=("archive/", "archive/pc/", "archive/pc/mod/"))
        self.assertIs(mod_export.direct_install_ready(path), False)

    def test_rejects_non_rdar_headers(self):
        cases = {
            "text": b"XXXX" + b"\x00" * 12,
            "rust": b"rust" + b"\x00" * 12,
            "short": b"RDA",
            "empty": b"",
            "offset_by_one": b"\x00RDAR" + b"\x00" * 8,
        }
        for label, data in cases.items():
            with self.subTest(label=label):
                path = self.make_zip(f"header-{label}.zip", [("archive/pc/mod/foo.archive", data)])
                self.assertIs(mod_export.direct_install_ready(path), False)

    def test_rejects_pc_mac_name_conflicts(self):
        cases = {
            "exact": [
                ("archive/pc/mod/foo.archive", RDAR),
                ("archive/Mac/mod/foo.archive", RDAR),
            ],
            "casefold": [
                ("archive/pc/mod/Sub/Foo.archive", RDAR),
                ("archive/Mac/mod/sub/foo.archive", RDAR),
            ],
            "same_root_duplicate": [
                ("archive/pc/mod/sub/foo.archive", RDAR),
                ("archive/pc/mod/Sub/Foo.archive", RDAR),
            ],
        }
        for label, files in cases.items():
            with self.subTest(label=label):
                path = self.make_zip(f"conflict-{label}.zip", files)
                self.assertIs(mod_export.direct_install_ready(path), False)

    def test_rejects_symlink_member(self):
        info = zipfile.ZipInfo("archive/pc/mod/foo.archive")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        path = self.make_raw_zip("symlink.zip", [(info, RDAR)])
        with zipfile.ZipFile(path) as archive:
            self.assertTrue(stat.S_ISLNK(archive.infolist()[0].external_attr >> 16))
        self.assertIs(mod_export.direct_install_ready(path), False)

    def test_rejects_encrypted_member(self):
        # zipfile clears caller-supplied flag bits on write, so set bit 0
        # (encrypted) in both the local header and the central directory.
        path = self.make_zip("encrypted.zip", [("archive/pc/mod/foo.archive", RDAR)])
        blob = bytearray(path.read_bytes())
        local = blob.index(b"PK\x03\x04")
        central = blob.index(b"PK\x01\x02")
        for offset in (local + 6, central + 8):
            flags = struct.unpack_from("<H", blob, offset)[0]
            struct.pack_into("<H", blob, offset, flags | 1)
        path.write_bytes(bytes(blob))
        with zipfile.ZipFile(path) as archive:
            self.assertTrue(archive.infolist()[0].flag_bits & 1)
        self.assertIs(mod_export.direct_install_ready(path), False)

    def test_rejects_path_traversal_member(self):
        path = self.make_zip("traversal.zip", [
            ("archive/pc/mod/foo.archive", RDAR),
            ("archive/pc/mod/../evil.archive", RDAR),
        ])
        self.assertIs(mod_export.direct_install_ready(path), False)

    # ---- negative cases: invalid inputs must not raise -----------------

    def test_bad_inputs_return_false_without_raising(self):
        missing = self.root / "does-not-exist.zip"
        self.assertIs(mod_export.direct_install_ready(missing), False)
        self.assertIs(mod_export.direct_install_ready(str(missing)), False)
        corrupt = self.root / "corrupt.zip"
        corrupt.write_bytes(b"this is not a zip file at all")
        self.assertIs(mod_export.direct_install_ready(corrupt), False)
        valid = self.make_zip("truncate-source.zip", [("archive/pc/mod/foo.archive", RDAR + b"x" * 64)])
        truncated = self.root / "truncated.zip"
        truncated.write_bytes(valid.read_bytes()[:32])
        self.assertIs(mod_export.direct_install_ready(truncated), False)
        directory = self.root / "dir.zip"
        directory.mkdir()
        self.assertIs(mod_export.direct_install_ready(directory), False)
        for weird in (None, 123, object()):
            self.assertIs(mod_export.direct_install_ready(weird), False)

    def test_inspect_guards_errors_framework_and_member_count(self):
        path = self.make_zip("inspect.zip", [("archive/pc/mod/foo.archive", RDAR)])
        member = object()
        cases = {
            "errors": SimpleNamespace(errors=["bad"], framework=None, members=[member]),
            "framework": SimpleNamespace(errors=[], framework="red4ext", members=[member]),
            "member_count_low": SimpleNamespace(errors=[], framework=None, members=[]),
            "member_count_high": SimpleNamespace(errors=[], framework=None, members=[member, member]),
        }
        for label, package in cases.items():
            with self.subTest(label=label):
                with patch.object(mod_export.mods, "inspect", return_value=package):
                    self.assertIs(mod_export.direct_install_ready(path), False)
        with patch.object(mod_export.mods, "inspect", return_value=SimpleNamespace(
                errors=[], framework=None, members=[member])):
            self.assertIs(mod_export.direct_install_ready(path), True)


class ModOverviewRouteTest(DirectPreviewBase):
    def overview_route(self, path, **extra):
        request = {"command": "mod-overview", "zip": str(path)}
        request.update(extra)
        return mod_export.route(request)

    def test_native_pure_archive_reports_direct_install_and_hint(self):
        self.assertEqual(mod_export.tr(HINT), HINT)
        for label, arcname in (
            ("pc", "archive/pc/mod/foo.archive"),
            ("mac", "archive/Mac/mod/foo.archive"),
        ):
            with self.subTest(label=label):
                path = self.make_zip(f"pure-{label}.zip", [(arcname, RDAR + b"payload")])
                kind, lines = mod_export.overview(path)
                self.assertIsInstance(kind, str)
                self.assertIsInstance(lines, list)
                self.assertEqual(kind, "mod")
                self.assertEqual(lines[0], "完整 Mod ZIP · 共 1 个文件")
                self.assertIn("资源与 ArchiveXL → archive/Mac/mod", lines)
                for profile in (None, "native"):
                    extra = {} if profile is None else {"profile": profile}
                    result = self.overview_route(path, **extra)
                    self.assertIs(result["ok"], True, result)
                    self.assertEqual(result["inputKind"], "mod")
                    self.assertIs(result["directInstall"], True)
                    self.assertEqual(result["details"][-1], HINT)
                    self.assertEqual(result["message"], result["details"][0])
                    self.assertEqual(result["message"], "完整 Mod ZIP · 共 1 个文件")
                    # Original overview lines remain intact ahead of the hint.
                    self.assertEqual(result["details"][:-1], lines)

    def test_mixed_zip_is_not_direct_install_and_has_no_hint(self):
        path = self.make_zip("mixed.zip", [
            ("archive/pc/mod/foo.archive", RDAR + b"payload"),
            ("red4ext/plugins/Foo/Foo.dll", b"MZ-fake-windows-x64-dll-Foo"),
            ("r6/scripts/foo.reds", _REDS.encode()),
        ])
        self.assertIs(mod_export.direct_install_ready(path), False)
        result = self.overview_route(path, profile="native")
        self.assertIs(result["ok"], True, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertIs(result["directInstall"], False)
        self.assertNotIn(HINT, result["details"])
        self.assertNotIn(HINT, result["message"])

    def test_crossover_profile_is_not_direct_install(self):
        path = self.make_zip("pure-crossover.zip", [("archive/pc/mod/foo.archive", RDAR)])
        self.assertIs(mod_export.direct_install_ready(path), True)
        result = self.overview_route(path, profile="crossover")
        self.assertIs(result["ok"], True, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertIs(result["directInstall"], False)
        self.assertNotIn(HINT, result["details"])
        self.assertNotIn(HINT, result["message"])

    def test_single_dll_file_and_single_dll_zip_are_not_direct_install(self):
        dll = self.root / "Foo.dll"
        dll.write_bytes(b"MZ-fake-windows-x64-dll-Foo")
        result = self.overview_route(dll, profile="native")
        self.assertIs(result["ok"], True, result)
        self.assertEqual(result["inputKind"], "dll")
        self.assertIs(result["directInstall"], False)
        self.assertEqual(result["details"], ["单个 Windows DLL"])
        self.assertNotIn(HINT, result["details"])

        single_zip = self.make_zip("single-dll.zip", [("Foo.dll", b"MZ-fake-windows-x64-dll-Foo")])
        self.assertEqual(
            mod_export.overview(single_zip), ("dll", ["ZIP 内只含一个 Windows DLL。"])
        )
        result = self.overview_route(single_zip, profile="native")
        self.assertIs(result["ok"], True, result)
        self.assertEqual(result["inputKind"], "dll")
        self.assertIs(result["directInstall"], False)
        self.assertNotIn(HINT, result["details"])

    def test_mod_overview_failure_branch_still_has_direct_install_false(self):
        cases = {
            "exe": ("tool.exe", b"MZ-fake", "不能迁移的运行时组件"),
            "unknown": ("payload.bin", b"\x00\x01", "无法确定"),
        }
        for label, (arcname, data, fragment) in cases.items():
            with self.subTest(label=label):
                path = self.make_zip(f"fail-{label}.zip", [
                    ("archive/pc/mod/foo.archive", RDAR),
                    (arcname, data),
                ])
                self.assertIs(mod_export.direct_install_ready(path), False)
                result = self.overview_route(path, profile="native")
                self.assertIs(result["ok"], False, result)
                self.assertEqual(result["inputKind"], "mod")
                self.assertIs(result["directInstall"], False)
                self.assertIn(fragment, result["message"])
                self.assertNotIn(HINT, result["details"])

    def test_overview_signature_and_legacy_fields_unchanged(self):
        archive = self.make_zip("sig.zip", [("archive/pc/mod/foo.archive", RDAR)])
        overview = mod_export.overview(archive)
        self.assertIsInstance(overview, tuple)
        self.assertEqual(len(overview), 2)
        kind, lines = overview
        self.assertEqual(kind, "mod")
        self.assertEqual(lines[0], "完整 Mod ZIP · 共 1 个文件")
        self.assertEqual(lines[1], "1 × .archive")
        self.assertEqual(lines[2], "资源与 ArchiveXL → archive/Mac/mod")
        result = self.overview_route(archive, profile="native")
        for key in ("ok", "message", "details", "inputKind", "directInstall"):
            self.assertIn(key, result)
        self.assertEqual(result["message"], lines[0])
        self.assertEqual(result["details"][:-1], lines)

    def test_mod_export_legacy_path_still_succeeds_for_pure_archive_zip(self):
        path = self.make_zip("legacy-export.zip", [("archive/pc/mod/foo.archive", RDAR + b"payload")])
        result, trace = self.invoke(path, [])
        self.assertIs(result["ok"], True, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertEqual(result["message"], "已生成实验性完整 Mod ZIP，未自动安装。")
        self.assertEqual(trace["publish_calls"], 1)
        self.assertEqual(trace["compile_calls"], 0)
        published = trace["published"][0]
        self.assertEqual(published["folder"], self.out)
        entry = published["entries"]["archive/mac/mod/foo.archive"]
        self.assertEqual(entry[0], "archive/Mac/mod/foo.archive")
        self.assertEqual(Path(result["path"]).parent, self.out)
        self.assertTrue(Path(result["path"]).is_file())
        self.assertNotIn(HINT, result["details"])


class RealFixtureReadOnlyTest(unittest.TestCase):
    def assert_read_only(self, path, expected):
        before = path.stat()
        result = mod_export.direct_install_ready(path)
        after = path.stat()
        self.assertIs(result, expected)
        self.assertEqual(after.st_size, before.st_size)
        self.assertEqual(after.st_mtime_ns, before.st_mtime_ns)

    @unittest.skipUnless(SONGBIRD.is_file(), f"真实 Songbird fixture 不存在：{SONGBIRD}")
    def test_real_songbird_pure_archive_is_direct_install_ready(self):
        self.assert_read_only(SONGBIRD, True)
        before = SONGBIRD.stat()
        result = mod_export.route({
            "command": "mod-overview", "zip": str(SONGBIRD), "profile": "native",
        })
        after = SONGBIRD.stat()
        self.assertIs(result["ok"], True, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertIs(result["directInstall"], True)
        self.assertEqual(result["details"][-1], HINT)
        self.assertEqual(after.st_size, before.st_size)
        self.assertEqual(after.st_mtime_ns, before.st_mtime_ns)

    @unittest.skipUnless(MIXED_SAMPLE.is_file(), f"真实 混合 ZIP 不存在：{MIXED_SAMPLE}")
    def test_real_mixed_zip_is_not_direct_install_ready(self):
        self.assert_read_only(MIXED_SAMPLE, False)


if __name__ == "__main__":
    unittest.main()
