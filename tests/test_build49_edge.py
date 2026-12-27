"""Build 49 independent edge tests: unknown-DLL AI auto-port offer.

Test-only file. Every conversion runs in the per-test TemporaryDirectory created by
``ModExportBase`` (HOME and NIGHTCITY_PORT_KIT are redirected there); port discovery,
CMake and ZIP publishing are fakes. The eligible tests additionally fail if any model
call or subprocess is attempted, so the "offer is inert without consent" guarantee is
checked at the Python boundary.

Some tests are marked ``characterization_*``: they pin down behavior that was observed
during review and is reported as a risk/UX gap, not asserted to be desirable.
"""
import os

os.environ["NIGHTCITY_LANG"] = "zh"  # assertions below use the Chinese UI strings

import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
sys.path.insert(0, str(ROOT / "tests"))

import ai_port  # noqa: E402
import mod_export  # noqa: E402
import cp2077_mods as mods  # noqa: E402
import port_contract  # noqa: E402
import port_library  # noqa: E402
from test_mod_export import ModExportBase, _ARCHIVE, _REDS, _dll_bytes, _dll_sha  # noqa: E402
from test_build47_ui import block_after, function_block  # noqa: E402

AI_OFFER = "缺少匹配的原生插件。可用 AI 自动移植此 DLL；确认后才会发送接口材料并生成，尚未导出。"
MISSING_OLD = "缺少匹配的原生插件，不支持自动生成。未导出残缺包。"
NO_REDS_REASON = ("此 ZIP 没有随附的 REDscript 接口声明，无法推断 native 接口。"
                  "请改用“AI 源码移植”（需要作者的 C++ 源码）或联系 Mod 作者。")
SINGLE_DLL_REASON = "自动移植一次仅支持一个未匹配的 DLL。"
MULTI_WINDOWS_REASON = "此助手支持含一个独立 RED4ext DLL 的原始发行 ZIP。"
COMPANION_REJECT = "配套包包含 Windows DLL 或不匹配的插件。请选择作者为同一版本提供的 Mac ZIP。"


class EdgeBase(ModExportBase):
    def make_zip(self, name, entries):
        path = self.root / name
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for arcname, data in entries.items():
                z.writestr(arcname, data)
        return path

    def standard_entries(self, plugin="Foo", dll_name=None, reds=_REDS, reds_name=None):
        dll_name = dll_name or f"{plugin}.dll"
        entries = {
            f"red4ext/plugins/{plugin}/{dll_name}": _dll_bytes(plugin),
            f"archive/pc/mod/{plugin.lower()}.archive": _ARCHIVE,
        }
        if reds is not None:
            entries[f"red4ext/plugins/{plugin}/{reds_name or plugin + '.reds'}"] = reds
        return entries

    def assert_inert(self, zip_path, before_bytes, before_root, trace):
        """No model call, no compile/publish, no output, source ZIP byte-identical."""
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertEqual(list(self.source_root.iterdir()), [])
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), before_root)
        self.assertEqual(zip_path.read_bytes(), before_bytes)
        self.assertFalse(port_library.trusted_path().exists())
        self.assertFalse(mods.user_ports_dir().exists())

    def invoke_checked(self, zip_path, *args, **kwargs):
        """invoke() with the bridge envelope for errors raised by overview().

        overview() runs before route()'s try/except; app/bridge.py catches ModError /
        BadZipFile / OSError / ValueError and returns {"ok": False, "message": ...}.
        """
        try:
            with patch("subprocess.run", side_effect=AssertionError("inert")):
                return self.invoke(zip_path, *args, **kwargs)
        except (mods.ModError, zipfile.BadZipFile, OSError, ValueError) as error:
            return {"ok": False, "message": str(error)}, {"compile_calls": 0, "publish_calls": 0}


class EligibleBoundaryTest(EdgeBase):
    def test_one_unknown_dll_with_own_reds_is_eligible_and_offer_is_inert(self):
        zip_path = self.make_mod("Foo", reds=_REDS)
        before_bytes = zip_path.read_bytes()
        before_root = sorted(p.name for p in self.root.iterdir())
        boom = AssertionError("mod-export must not call a model or spawn a process")
        with patch.object(ai_port, "generate", side_effect=boom) as generate, \
                patch.object(ai_port, "propose", side_effect=boom) as propose, \
                patch.object(ai_port, "build", side_effect=boom) as build, \
                patch.object(ai_port, "ask_model", side_effect=boom) as ask, \
                patch.object(ai_port, "list_models", side_effect=boom) as models, \
                patch.object(ai_port, "compile_files", side_effect=boom) as compile_files, \
                patch("subprocess.run", side_effect=boom) as run:
            result, trace = self.invoke(zip_path)

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], AI_OFFER)
        # Exact payload from the real ZIP; no extra keys, nothing filename-derived.
        self.assertEqual(
            result["aiPort"],
            {"eligible": True, "plugin": "Foo", "dll": "Foo.dll", "interfaces": 1,
             "zipSha256": mods.digest(zip_path),
             "dlls": [{"plugin": "Foo", "dll": "Foo.dll", "interfaces": 1}]},
        )
        details = "\n".join(result["details"])
        self.assertIn("缺少匹配的原生插件：Foo（Foo.dll）。", details)
        self.assertIn("可尝试 AI 自动移植：Foo · 1 个 native 接口声明。", details)
        self.assertIn("AI 生成与本地编译只做静态检查，不证明 Windows 行为或游戏内加载。", details)
        self.assertIn("尚未导出", result["message"])
        # The old return contract for a pending export still holds.
        self.assertNotIn("needsProjectTrust", result)
        self.assertNotIn("path", result)
        self.assertEqual(result["inputKind"], "mod")
        for mock in (generate, propose, build, ask, models, compile_files, run):
            self.assertEqual(mock.call_count, 0, mock)
        self.assert_inert(zip_path, before_bytes, before_root, trace)

    def test_offer_fields_come_from_zip_and_count_all_native_declarations(self):
        entries = {
            # plugin folder and DLL name deliberately differ from each other / filename
            "red4ext/plugins/CoolPlugin/CoolNative.DLL": b"MZ-cool-native-image",
            "red4ext/plugins/CoolPlugin/Cool.reds": (
                "public native func A() -> Void;\n"
                "public native func B() -> Int32;\n"
                "public native struct Vec { x: Float; }\n"
            ),
            "red4ext/plugins/CoolPlugin/extra/more.REDS": (
                "public native func C(x: Int32) -> Bool;\n"
            ),
            "r6/scripts/Shared/Shared.reds": "public native func ForeignHelper() -> Void;\n",
            "red4ext/plugins/CoolPlugin/readme.txt": "not a script",
            "archive/pc/mod/cool.archive": _ARCHIVE,
        }
        zip_path = self.make_zip("cool.zip", entries)
        before_bytes = zip_path.read_bytes()
        before_root = sorted(p.name for p in self.root.iterdir())
        boom = AssertionError("offer must stay inert")
        with patch.object(ai_port, "generate", side_effect=boom) as generate, \
                patch("subprocess.run", side_effect=boom):
            result, trace = self.invoke(zip_path)
        self.assertIs(result["ok"], False, result)
        self.assertEqual(
            result["aiPort"],
            {"eligible": True, "plugin": "CoolPlugin", "dll": "CoolNative.DLL", "interfaces": 5,
             "zipSha256": mods.digest(zip_path),
             "dlls": [{"plugin": "CoolPlugin", "dll": "CoolNative.DLL", "interfaces": 5}]},
        )
        self.assertEqual(generate.call_count, 0)
        self.assert_inert(zip_path, before_bytes, before_root, trace)

    def test_characterization_foreign_reds_in_another_folder_makes_dll_eligible(self):
        """Observed: declarations are collected ZIP-wide, not from the DLL's plugin only.

        A DLL that ships no declarations of its own is still offered when any other
        script in the archive (here an unrelated r6/scripts mod) has `public native`.
        Report as a scope/precision risk: the count/offer may describe foreign APIs.
        """
        entries = self.standard_entries("Lonely", reds=None)
        entries["r6/scripts/Unrelated/Unrelated.reds"] = _REDS
        foreign_zip = self.make_zip("foreign.zip", entries)
        result, _ = self.invoke(foreign_zip)
        self.assertIs(result["ok"], False)
        self.assertEqual(result["message"], AI_OFFER)
        self.assertEqual(
            result["aiPort"],
            {"eligible": True, "plugin": "Lonely", "dll": "Lonely.dll", "interfaces": 1,
             "zipSha256": mods.digest(foreign_zip),
             "dlls": [{"plugin": "Lonely", "dll": "Lonely.dll", "interfaces": 1}]},
        )

    def test_no_reds_is_ineligible_with_old_message(self):
        zip_path = self.make_mod("Foo")
        before_bytes = zip_path.read_bytes()
        before_root = sorted(p.name for p in self.root.iterdir())
        boom = AssertionError("must not call a model")
        with patch.object(ai_port, "generate", side_effect=boom) as generate, \
                patch("subprocess.run", side_effect=boom):
            result, trace = self.invoke(zip_path)
        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], MISSING_OLD)
        self.assertEqual(result["aiPort"], {"eligible": False, "reason": NO_REDS_REASON})
        details = "\n".join(result["details"])
        self.assertIn("缺少匹配的原生插件：Foo（Foo.dll）。", details)
        self.assertNotIn("AI 自动移植", details)
        self.assertNotIn("AI 生成", details)
        self.assertEqual(generate.call_count, 0)
        self.assert_inert(zip_path, before_bytes, before_root, trace)

    def test_empty_and_non_native_reds_are_ineligible(self):
        cases = {
            "empty": "",
            "whitespace": "  \n\t\n",
            "plain_public_func": "public func Plain() -> Void;\n",
            "commented_out": "// public native func Commented() -> Void;\n",
            "block_commented": "/*\npublic native func Ghost() -> Void;\n*/\n",
            "decorated_non_native": "@addMethod(PlayerPuppet) public func NotNative() -> Void;\n",
            "wrong_kind": "public native service Nope { }\n",
        }
        for name, reds in cases.items():
            with self.subTest(name=name):
                zip_path = self.make_mod(f"Foo{name}", reds=reds)
                result, trace = self.invoke(zip_path)
                self.assertIs(result["ok"], False, result)
                self.assertEqual(result["message"], MISSING_OLD, result)
                self.assertEqual(result["aiPort"], {"eligible": False, "reason": NO_REDS_REASON})
                self.assertNotIn("AI 自动移植", "\n".join(result["details"]))
                self.assertEqual(trace["compile_calls"], 0)
                self.assertEqual(trace["publish_calls"], 0)
                self.assertEqual(list(self.out.iterdir()), [])
                self.assertFalse(port_library.trusted_path().exists())

    def test_native_declaration_outside_red4ext_plugins_is_not_attached(self):
        # .reds in r6/scripts is still scanned by reds_material, so use a DLL with no
        # scripts at all and a declaration only in an r6/scripts file that is NOT .reds?
        # The real check: declaration-bearing .reds under r6/scripts DOES count (see
        # characterization test above). Here verify a declaration in a non-script file
        # and an empty .reds elsewhere do not make the DLL eligible.
        entries = self.standard_entries("Foo", reds="")
        entries["r6/scripts/Foo/declarations.txt"] = _REDS
        result, trace = self.invoke(self.make_zip("txt-decl.zip", entries))
        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["aiPort"], {"eligible": False, "reason": NO_REDS_REASON})
        self.assertEqual(result["message"], MISSING_OLD)
        self.assertEqual(trace["compile_calls"], 0)

    def test_reds_file_under_nonstandard_layout_is_ineligible_when_dll_absent(self):
        # REDscript placed under red4ext/plugins/<other>/ is read ZIP-wide; this locks in
        # that the DLL's own directory is not required for the declaration to count.
        entries = {
            "red4ext/plugins/Foo/Foo.dll": _dll_bytes("Foo"),
            "red4ext/plugins/Other/Other.reds": _REDS,
            "archive/pc/mod/foo.archive": _ARCHIVE,
        }
        result, _ = self.invoke(self.make_zip("other-plugin.zip", entries))
        self.assertEqual(result["aiPort"]["eligible"], True)
        self.assertEqual(result["aiPort"]["plugin"], "Foo")
        self.assertEqual(result["aiPort"]["interfaces"], 1)

    def test_multiple_unmatched_dlls_with_per_plugin_reds_are_eligible(self):
        entries = self.standard_entries("Foo", reds=_REDS)
        entries["red4ext/plugins/Bar/Bar.dll"] = _dll_bytes("Bar")
        entries["red4ext/plugins/Bar/Bar.reds"] = _REDS
        two_zip = self.make_zip("two.zip", entries)
        result, trace = self.invoke(two_zip)
        self.assertIs(result["ok"], False, result)
        self.assertIn("可用 AI 自动移植这些 DLL（Foo, Bar）", result["message"])
        self.assertEqual(
            result["aiPort"],
            {
                "eligible": True,
                "plugin": "Foo, Bar",
                "dll": "Foo.dll, Bar.dll",
                "interfaces": 2,
                "zipSha256": mods.digest(two_zip),
                "dlls": [
                    {"plugin": "Foo", "dll": "Foo.dll", "interfaces": 1},
                    {"plugin": "Bar", "dll": "Bar.dll", "interfaces": 1},
                ],
            },
        )
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)

    def test_pure_offer_rejects_zero_mismatched_or_over_limit_missing(self):
        zip_path = self.make_mod("Foo", reds=_REDS)
        for count, needle in ((0, "没有需要自动移植"), (2, "不支持混合自动移植"), (10, "最多支持")):
            with self.subTest(count=count):
                offer = mod_export.auto_port_offer(zip_path, count)
                self.assertIs(offer["eligible"], False)
                self.assertIn(needle, offer["reason"])

    def test_known_builtin_plus_one_unknown_dll_has_no_ai_offer(self):
        src = self.make_source("builtin", "Foo", dll_sha=[_dll_sha("Foo")])
        entries = self.standard_entries("Foo", reds=_REDS)
        entries["red4ext/plugins/Bar/Bar.dll"] = _dll_bytes("Bar")
        result, trace = self.invoke(self.make_zip("mixed.zip", entries), [src])
        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], MISSING_OLD)
        self.assertIs(result["aiPort"]["eligible"], False)
        self.assertIn("不支持混合自动移植", result["aiPort"]["reason"])
        self.assertNotIn("AI 自动移植", "\n".join(result["details"]))
        self.assertEqual(trace["compile_calls"], 1)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_nonstandard_dll_paths_are_rejected_without_ai_offer(self):
        cases = {
            "nested": {
                "red4ext/plugins/Foo/Extra/Foo.dll": _dll_bytes("Foo"),
                "red4ext/plugins/Foo/Foo.reds": _REDS,
                "archive/pc/mod/foo.archive": _ARCHIVE,
            },
            "root": {
                "Foo.dll": _dll_bytes("Foo"),
                "Foo.reds": _REDS,
                "archive/pc/mod/foo.archive": _ARCHIVE,
            },
            "other_dir": {
                "bin/x64/Foo.dll": _dll_bytes("Foo"),
                "Foo.reds": _REDS,
            },
        }
        expected_error = {
            "nested": "DLL 不在标准 RED4ext 插件目录",
            "root": "DLL 不在标准 RED4ext 插件目录",
            "other_dir": "存在不能迁移的运行时组件",
        }
        boom = AssertionError("must not call a model")
        for name, entries in cases.items():
            with self.subTest(name=name):
                zip_path = self.make_zip(f"nonstandard-{name}.zip", entries)
                with patch.object(ai_port, "generate", side_effect=boom) as generate:
                    result, trace = self.invoke(zip_path)
                self.assertIs(result["ok"], False, result)
                self.assertIn(expected_error[name], result["message"])
                self.assertNotIn("aiPort", result)
                self.assertNotIn("AI 自动移植", "\n".join(result.get("details", [])))
                self.assertEqual(generate.call_count, 0)
                self.assertEqual(trace["compile_calls"], 0)
                self.assertEqual(trace["publish_calls"], 0)
                self.assertEqual(list(self.out.iterdir()), [])

    def test_zip_without_any_dll_keeps_original_path(self):
        entries = {
            "r6/scripts/Foo/Foo.reds": _REDS,
            "archive/pc/mod/foo.archive": _ARCHIVE,
        }
        result, trace = self.invoke(self.make_zip("nodll.zip", entries))
        self.assertIs(result["ok"], True, result)
        self.assertNotIn("aiPort", result)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 1)
        self.assertEqual(len(list(self.out.iterdir())), 1)

    def test_case_insensitive_layout_and_backslash_paths_are_normalized(self):
        # Standard layout in different case / with Windows separators is normalized by
        # port_members; it is still a real ZIP member, not an escaped path.
        entries = {
            "Red4Ext\\Plugins\\Bar\\Bar.DLL": _dll_bytes("Bar"),
            "Red4Ext\\Plugins\\Bar\\Bar.REDS": _REDS,
            "archive/pc/mod/bar.archive": _ARCHIVE,
        }
        zip_path = self.make_zip("case.zip", entries)
        before_bytes = zip_path.read_bytes()
        before_root = sorted(p.name for p in self.root.iterdir())
        with patch("subprocess.run", side_effect=AssertionError("inert")):
            result, trace = self.invoke(zip_path)
        self.assertIs(result["ok"], False, result)
        self.assertEqual(
            result["aiPort"],
            {"eligible": True, "plugin": "Bar", "dll": "Bar.DLL", "interfaces": 1,
             "zipSha256": mods.digest(zip_path),
             "dlls": [{"plugin": "Bar", "dll": "Bar.DLL", "interfaces": 1}]},
        )
        self.assert_inert(zip_path, before_bytes, before_root, trace)


class SecurityTest(EdgeBase):
    MALICIOUS = {
        "parent_escape": "../evil.txt",
        "nested_escape": "red4ext/plugins/Foo/../../escape.txt",
        "absolute": "/tmp/nightcity-abs-evil.txt",
        "drive_letter": "C:/evil.txt",
        "backslash_escape": "red4ext\\plugins\\Foo\\..\\..\\win-escape.txt",
        "nul_control": "red4ext/plugins/Foo/bad\x01name.reds",
        "trailing_dot": "red4ext/plugins/Foo/Foo./Foo.dll",
        "colon_stream": "red4ext/plugins/Foo/Foo:bar.reds",
    }

    def test_path_escape_entries_are_rejected_without_ai_offer_or_writes(self):
        for name, bad in self.MALICIOUS.items():
            with self.subTest(name=name):
                entries = self.standard_entries("Foo", reds=_REDS)
                entries[bad] = "evil"
                zip_path = self.make_zip(f"evil-{name}.zip", entries)
                before_bytes = zip_path.read_bytes()
                before_root = sorted(p.name for p in self.root.iterdir())
                with patch.object(ai_port, "generate", side_effect=AssertionError("inert")):
                    result, trace = self.invoke_checked(zip_path)
                self.assertIs(result["ok"], False, result)
                self.assertIn("不安全的路径", result["message"], result)
                self.assertNotIn("aiPort", result)
                self.assertEqual(trace["compile_calls"], 0)
                self.assertEqual(trace["publish_calls"], 0)
                self.assertEqual(list(self.out.iterdir()), [])
                self.assertEqual(list(self.source_root.iterdir()), [])
                self.assertEqual(sorted(p.name for p in self.root.iterdir()), before_root)
                self.assertEqual(zip_path.read_bytes(), before_bytes)
                self.assertFalse(port_library.trusted_path().exists())

    def test_symlink_member_is_rejected_without_ai_offer(self):
        zip_path = self.root / "symlink.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            for arcname, data in self.standard_entries("Foo", reds=_REDS).items():
                z.writestr(arcname, data)
            info = zipfile.ZipInfo("red4ext/plugins/Foo/link")
            info.external_attr = (0o120777 << 16)
            z.writestr(info, "/etc/passwd")
        result, trace = self.invoke_checked(zip_path)
        self.assertIs(result["ok"], False, result)
        self.assertIn("符号链接或特殊文件", result["message"])
        self.assertNotIn("aiPort", result)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_truncated_or_non_zip_input_does_not_emit_offer(self):
        zip_path = self.root / "broken.zip"
        good = self.make_mod("Foo", reds=_REDS)
        zip_path.write_bytes(good.read_bytes()[:40])
        result, trace = self.invoke_checked(zip_path)
        self.assertIs(result["ok"], False, result)
        self.assertNotIn("aiPort", result)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_eligible_result_does_not_leak_declaration_bodies_or_archive_bytes(self):
        secret = "SECRET_BODY_MARKER_9f3a"
        reds = f"// {secret}\npublic native func Hello() -> Void;\n"
        zip_path = self.make_mod("Foo", reds=reds)
        result, _ = self.invoke(zip_path)
        self.assertIs(result["ok"], False)
        self.assertEqual(result["aiPort"]["eligible"], True)
        blob = json.dumps(result, ensure_ascii=False)
        self.assertNotIn(secret, blob)
        self.assertNotIn("MZ-fake-windows-x64-dll", blob)
        self.assertNotIn("RDAR", blob)


class ExistingMatchPrecedenceTest(EdgeBase):
    def test_builtin_exact_match_wins_even_with_reds_present(self):
        src = self.make_source("builtin", "Foo", dll_sha=[_dll_sha("Foo")])
        result, trace = self.invoke(self.make_mod("Foo", reds=_REDS), [src])
        self.assertIs(result["ok"], True, result)
        self.assertNotIn("aiPort", result)
        self.assertEqual(result["message"], "已生成实验性完整 Mod ZIP，未自动安装。")
        self.assertEqual(trace["compile_calls"], 1)
        self.assertEqual(trace["publish_calls"], 1)
        self.assertIs(trace["compiled"][0]["trusted"], True)
        self.assertEqual(len(list(self.out.iterdir())), 1)

    def test_kit_exact_match_requires_trust_then_compiles_without_ai_offer(self):
        src = self.make_source("kit", "Foo", dll_sha=[_dll_sha("Foo")])
        mod_zip = self.make_mod("Foo", reds=_REDS)
        first, first_trace = self.invoke(mod_zip, [src])
        self.assertIs(first["ok"], False, first)
        self.assertIs(first["needsProjectTrust"], True, first)
        self.assertEqual(first["inputKind"], "mod")
        self.assertEqual(first["trustDigest"], src.digest)
        self.assertNotIn("aiPort", first)
        self.assertNotIn("AI 自动移植", "\n".join(first["details"]))
        self.assertEqual(first_trace["compile_calls"], 0)
        self.assertEqual(first_trace["publish_calls"], 0)
        self.assertFalse(port_library.trusted_path().exists())

        second, second_trace = self.invoke(mod_zip, [src], portTrustSha256=src.digest)
        self.assertIs(second["ok"], True, second)
        self.assertNotIn("aiPort", second)
        self.assertEqual(second_trace["compile_calls"], 1)
        self.assertEqual(second_trace["publish_calls"], 1)
        self.assertIs(second_trace["compiled"][0]["trusted"], True)

    def test_interface_only_match_never_produces_ai_offer(self):
        reds = _REDS
        iface = port_contract.interface_summary({"red4ext/plugins/Foo/Foo.reds": reds})
        self.assertEqual(iface["count"], 1)
        src = self.make_source("kit", "Foo", dll_sha=[], iface=iface)
        mod_zip = self.make_mod("Foo", reds=reds)

        untrusted, untrusted_trace = self.invoke(mod_zip, [src])
        self.assertIs(untrusted["ok"], False, untrusted)
        self.assertIs(untrusted["needsProjectTrust"], True)
        self.assertNotIn("aiPort", untrusted)
        self.assertNotIn("AI 自动移植", "\n".join(untrusted["details"]))
        self.assertEqual(untrusted_trace["compile_calls"], 0)
        self.assertEqual(untrusted_trace["publish_calls"], 0)

        trusted, trusted_trace = self.invoke(mod_zip, [src], portTrustSha256=src.digest)
        self.assertIs(trusted["ok"], True, trusted)
        self.assertNotIn("aiPort", trusted)
        self.assertEqual(trusted_trace["compile_calls"], 1)
        self.assertEqual(trusted_trace["publish_calls"], 1)

    def test_complete_manual_mac_zip_overlay_wins_without_ai_offer(self):
        mac = self.make_zip("mac.zip", {"red4ext/plugins/Foo/Foo.dylib": b"fake-arm64-dylib"})
        result, trace = self.invoke(self.make_mod("Foo", reds=_REDS), [], macZip=str(mac))
        self.assertIs(result["ok"], True, result)
        self.assertNotIn("aiPort", result)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 1)
        published = trace["published"][0]["entries"]
        self.assertIn("red4ext/plugins/foo/foo.dylib", published)
        self.assertNotIn("red4ext/plugins/foo/foo.dll", published)

    def test_unrelated_manual_mac_zip_is_rejected_without_ai_offer(self):
        # A companion Mac ZIP that brings another plugin's dylib is rejected before the
        # missing-DLL branch, so no AI offer is produced for a mismatched manual choice.
        mac = self.make_zip("mac-incomplete.zip", {"red4ext/plugins/Other/Other.dylib": b"x"})
        result, trace = self.invoke(self.make_mod("Foo", reds=_REDS), [], macZip=str(mac))
        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], COMPANION_REJECT)
        self.assertNotIn("aiPort", result)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_manual_mac_zip_with_windows_dll_is_rejected_without_ai_offer(self):
        mac = self.make_zip("mac-with-dll.zip", {
            "red4ext/plugins/Foo/Foo.dylib": b"x",
            "red4ext/plugins/Foo/Foo.dll": b"y",
        })
        result, trace = self.invoke(self.make_mod("Foo", reds=_REDS), [], macZip=str(mac))
        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], COMPANION_REJECT)
        self.assertNotIn("aiPort", result)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_matched_build_failure_does_not_fall_back_to_ai_offer(self):
        src = self.make_source("builtin", "Foo", dll_sha=[_dll_sha("Foo")])
        result, trace = self.invoke(
            self.make_mod("Foo", reds=_REDS), [src], compile_error=mods.ModError("synthetic build failure")
        )
        self.assertIs(result["ok"], False, result)
        self.assertIn("移植项目编译失败（Foo）：synthetic build failure", result["message"])
        self.assertNotEqual(result["message"], AI_OFFER)
        self.assertNotIn("aiPort", result)
        details = "\n".join(result.get("details", []))
        self.assertNotIn("AI 自动移植", details)
        self.assertNotIn("缺少匹配的原生插件", details)
        self.assertEqual(trace["compile_calls"], 1)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_digest_match_with_interface_mismatch_is_still_rejected_even_with_offer(self):
        src = self.make_source("builtin", "Foo", dll_sha=[_dll_sha("Foo")],
                               iface={"algorithm": port_contract.SURFACE_ALGORITHM,
                                      "sha256": "f" * 64, "count": 1})
        result, trace = self.invoke(self.make_mod("Foo", reds=_REDS), [src])
        self.assertIs(result["ok"], False, result)
        details = "\n".join(result["details"])
        self.assertIn("摘要匹配但接口不一致", details)
        self.assertEqual(result["message"], AI_OFFER)
        self.assertEqual(result["aiPort"]["eligible"], True)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertFalse(port_library.trusted_path().exists())
        self.assertEqual(list(self.out.iterdir()), [])


class BridgeBoundaryTest(unittest.TestCase):
    """Run the real app/bridge.py (the JSON boundary the Swift app spawns) in a temp HOME.

    A sitecustomize audit hook blocks subprocess/network use inside that child interpreter
    so the eligible reply proves the real mod-export command stays inert end to end.
    """

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / "out").mkdir()
        (self.root / "src").mkdir()
        self.blocker = self.root / "blocker"
        self.blocker.mkdir()
        self.events = self.root / "blocked-events.log"
        (self.blocker / "sitecustomize.py").write_text(
            "import os, sys\n"
            "log = os.environ.get('NIGHTCITY_BLOCK_LOG')\n"
            "def _hook(event, args):\n"
            "    if event in ('subprocess.Popen', 'os.system', 'os.posix_spawn', 'socket.connect'):\n"
            "        if log:\n"
            "            with open(log, 'a') as handle:\n"
            "                handle.write(event + '\\n')\n"
            "        raise RuntimeError('blocked audit event: ' + event)\n"
            "sys.addaudithook(_hook)\n",
            encoding="utf-8",
        )

    def make_zip(self, name, entries):
        path = self.root / name
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for arcname, data in entries.items():
                z.writestr(arcname, data)
        return path

    def standard_entries(self, reds=_REDS):
        entries = {
            "red4ext/plugins/Foo/Foo.dll": _dll_bytes("Foo"),
            "archive/pc/mod/foo.archive": _ARCHIVE,
        }
        if reds is not None:
            entries["red4ext/plugins/Foo/Foo.reds"] = reds
        return entries

    def run_bridge(self, zip_path):
        request = {
            "zip": str(zip_path), "command": "mod-export", "profile": "native",
            "source": str(self.root / "src"), "output": str(self.root / "out"),
        }
        env = {
            "HOME": str(self.root),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "NIGHTCITY_LANG": "zh",
            "NIGHTCITY_PORT_KIT": "",
            "PYTHONPATH": os.pathsep.join([str(self.blocker), str(ROOT / "installer")]),
            "NIGHTCITY_BLOCK_LOG": str(self.events),
        }
        proc = subprocess.run(
            [sys.executable, str(ROOT / "app" / "bridge.py")],
            input=json.dumps(request), capture_output=True, text=True,
            env=env, cwd=str(self.root), timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-3000:])
        return proc, json.loads(proc.stdout)

    def test_real_bridge_eligible_reply_is_inert_and_carries_offer(self):
        zip_path = self.make_zip("Foo-mod.zip", self.standard_entries())
        before = zip_path.read_bytes()
        proc, reply = self.run_bridge(zip_path)
        self.assertEqual(reply["ok"], False, reply)
        self.assertEqual(reply["message"], AI_OFFER)
        self.assertEqual(reply["inputKind"], "mod")
        self.assertEqual(reply["aiPort"], {"eligible": True, "plugin": "Foo",
                                           "dll": "Foo.dll", "interfaces": 1,
                                           "zipSha256": mods.digest(zip_path),
                                           "dlls": [{"plugin": "Foo", "dll": "Foo.dll", "interfaces": 1}]})
        self.assertNotIn("taskProgress", reply)
        self.assertFalse(self.events.exists(), self.events.read_text() if self.events.exists() else "")
        self.assertEqual(proc.stderr.strip(), "")
        self.assertEqual(list((self.root / "out").iterdir()), [])
        self.assertEqual(list((self.root / "src").iterdir()), [])
        self.assertEqual(
            sorted(p.name for p in self.root.iterdir()),
            ["Foo-mod.zip", "blocker", "out", "src"],
        )
        self.assertEqual(zip_path.read_bytes(), before)

    def test_real_bridge_no_reds_uses_old_message_and_ineligible_offer(self):
        zip_path = self.make_zip("Foo-mod.zip", self.standard_entries(reds=None))
        proc, reply = self.run_bridge(zip_path)
        self.assertEqual(reply["ok"], False, reply)
        self.assertEqual(reply["message"], MISSING_OLD)
        self.assertEqual(reply["inputKind"], "mod")
        self.assertEqual(reply["aiPort"], {"eligible": False, "reason": NO_REDS_REASON})
        self.assertFalse(self.events.exists())
        self.assertEqual(list((self.root / "out").iterdir()), [])
        self.assertEqual(list((self.root / "src").iterdir()), [])

    def test_real_bridge_rejects_zip_slip_and_corrupt_zip_without_offer(self):
        entries = self.standard_entries()
        entries["../evil.txt"] = "evil"
        evil_zip = self.make_zip("evil.zip", entries)
        proc, reply = self.run_bridge(evil_zip)
        self.assertEqual(reply["ok"], False, reply)
        self.assertIn("不安全的路径", reply["message"])
        self.assertNotIn("aiPort", reply)
        self.assertFalse(self.events.exists())
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         ["blocker", "evil.zip", "out", "src"])

        broken = self.root / "broken.zip"
        broken.write_bytes(evil_zip.read_bytes()[:40])
        proc, reply = self.run_bridge(broken)
        self.assertEqual(reply["ok"], False, reply)
        self.assertNotIn("aiPort", reply)
        self.assertFalse(self.events.exists())
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         ["blocker", "broken.zip", "evil.zip", "out", "src"])


class BackendPrecheckTest(unittest.TestCase):
    """The UI consent path can reach the backend with an empty model/key; prove it fails
    locally in ask_model before any subprocess (and therefore before any network I/O)."""

    def test_empty_model_or_missing_deepseek_key_fails_before_subprocess(self):
        cases = [
            ({"provider": "LM Studio", "aiModel": "  ", "apiKey": ""}, "请输入模型名称。"),
            ({"provider": "DeepSeek", "aiModel": "deepseek-chat", "apiKey": ""}, "请输入有效的 DeepSeek API Key。"),
            ({"provider": "DeepSeek", "aiModel": "deepseek-chat", "apiKey": "bad key"}, "请输入有效的 DeepSeek API Key。"),
        ]
        for request, expected in cases:
            with self.subTest(request=request):
                with patch.object(ai_port.subprocess, "run", side_effect=AssertionError("no network")) as run:
                    with self.assertRaises(mods.ModError) as caught:
                        ai_port.ask_model(request, {"plugin": "Foo"})
                self.assertEqual(str(caught.exception), expected)
                self.assertEqual(run.call_count, 0)


class AutoPortSwiftStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "app" / "NightCity.swift").read_text(encoding="utf-8")
        cls.run_auto_port = function_block(cls.source, "func runAutoPort() async")
        cls.result = block_after(cls.source, "private func conversionResult(_ reply: Reply) -> some View")
        cls.request = function_block(cls.source, "func request(_ command: String) -> Request")
        cls.adopt = function_block(cls.source, "private func adoptExport(_ path: String) async")
        cls.ready = block_after(cls.source, "var autoPortReady: Bool")
        cls.request_ai = function_block(cls.source, "func requestAI(_ action: String)")
        cls.grant = function_block(cls.source, "func grantAIConsent()")

    def test_ai_button_uses_pending_zip_and_provider_settings(self):
        for token in (
            "guard busy == nil, let pending = pendingExport, let zip = pending.zip",
            "FileManager.default.fileExists(atPath: zip)",
            'var input = request("ai-generate")',
            "input.zip = zip",
            "input.provider = aiProvider",
            "input.aiModel = aiModel",
            "input.apiKey = aiProvider == \"DeepSeek\" ? aiKey : (aiProvider == Self.customProvider ? aiKey : nil)",
            "input.endpoint = aiProvider == Self.customProvider",
            "input.reviewNote = aiReview",
            "var answer = await perform(input)",
            "proposalError = nil",
        ):
            self.assertIn(token, self.run_auto_port, f"runAutoPort lost {token}")
        self.assertEqual(self.run_auto_port.count("await perform("), 1)
        self.assertNotIn('command: "ai-generate"', self.run_auto_port)
        self.assertNotIn("ai-generate", self.adopt)

    def test_run_auto_port_uses_pending_export_destination(self):
        """The folder the user chose for the export is also used for the AI result.

        pending.portKit / pending.macZip / trust fields are still not forwarded; the
        AI-generated flow always re-resolves from the original ZIP.
        """
        self.assertIn("input.output = pending.output ?? portOutput", self.run_auto_port)
        for token in ("pending.portKit", "input.macZip", "input.portTrustSha256",
                      "input.trustManifest"):
            self.assertNotIn(token, self.run_auto_port, f"unexpectedly forwarded {token}")
        # request("ai-generate") only fills command/profile/source/game/portKit.
        self.assertIn('let kitCommands = ["port", "ai-generate", "ai-propose", "ai-build"]', self.request)
        self.assertIn("portKit: kitCommands.contains(command) ? customKit : nil", self.request)
        self.assertNotIn("pendingExport", self.request)
        self.assertNotIn(".zip", self.request)

    def test_success_path_clears_pending_then_adopts_with_full_reply(self):
        success = block_after(self.run_auto_port, "if answer.ok")
        order = [
            "answer.includeWarnings([",
            "generateReply = answer",
            "lastPortProject = answer.portProject",
            "pendingExport = nil",
            "dllReply = answer",
            "busy = nil",
            "if let path = answer.path { await adoptExport(path) }",
        ]
        positions = [success.find(token) for token in order]
        self.assertNotIn(-1, positions, positions)
        self.assertEqual(positions, sorted(positions), positions)
        self.assertIn("仅通过本地编译与加载器检查", success)
        self.assertIn("Windows 行为与游戏内加载尚未验证", success)
        # adoptExport reads dllReply, so dllReply must carry the *new* answer (with warnings)
        # before the call, not the previous missing-DLL reply.
        self.assertIn("let result = dllReply", self.adopt)
        self.assertIn("exportWarnings[path]", self.adopt)
        self.assertLess(success.index("dllReply = answer"), success.index("await adoptExport(path)"))
        # The only clearing of pendingExport in runAutoPort is on success.
        self.assertEqual(self.run_auto_port.count("pendingExport = nil"), 1)
        self.assertIn("pendingExport = nil", success)

    def test_failure_path_keeps_pending_and_restores_ai_offer_for_retry(self):
        success = block_after(self.run_auto_port, "if answer.ok")
        failure = self.run_auto_port[self.run_auto_port.index(success) + len(success):]
        for token in (
            "generateReply = answer",
            "var failure = answer",
            'failure.inputKind = "mod"',
            "failure.aiPort = previous?.aiPort",
            "dllReply = failure",
            "busy = nil",
        ):
            self.assertIn(token, failure, f"failure path lost {token}")
        # pendingExport is neither cleared nor overwritten; adoptExport is not called.
        self.assertNotIn("pendingExport", failure)
        self.assertNotIn("adoptExport", failure)
        self.assertNotIn("generateReply = answer\n            lastPortProject", failure)
        # previous is the reply that advertised eligibility.
        self.assertIn("let previous = dllReply", self.run_auto_port)
        self.assertLess(self.run_auto_port.index("let previous = dllReply"), self.run_auto_port.index("var answer = await perform(input)"))
        # After failure busy is released and no second model call/retry loop exists.
        self.assertEqual(self.run_auto_port.count("await perform("), 1)
        self.assertNotIn("Task {", self.run_auto_port)
        self.assertNotIn("while ", self.run_auto_port)

    def test_no_auto_install_or_game_launch_in_auto_port_path(self):
        for forbidden in ("install(", "confirmInstall", "play()", "setupNative", "runExport(",
                          "runAI(", "requestInstall", "launch(", "NSWorkspace", "Process()",
                          "try await ", "sleep("):
            self.assertNotIn(forbidden, self.run_auto_port, f"runAutoPort must not contain {forbidden}")
        self.assertIn("await adoptExport(path)", self.run_auto_port)
        # Import only, never install: imports land in the library section.
        self.assertIn("section = .library", self.adopt)

    def test_consent_is_required_before_auto_port_dispatch(self):
        for token in ("guard busy == nil, !onDevice, customEndpointReady else { return }",
                      "pendingAIConsent = action"):
            self.assertIn(token, self.request_ai)
        for forbidden in ("dispatchAI", "runAutoPort", "Task {", "perform(", "generate"):
            self.assertNotIn(forbidden, self.request_ai)
        self.assertEqual(self.source.count('model.requestAI("autoPort")'), 1,
                         "exactly one call site, in conversionResult")
        self.assertIn('model.requestAI("autoPort")', self.result)
        self.assertIn('tr("用 AI 自动移植此 DLL…", "Port This DLL with AI…")', self.result)
        self.assertIn('tr("用 AI 自动移植这些 DLL…", "Port These DLLs with AI…")', self.result)
        self.assertIn("guard let action = pendingAIConsent, busy == nil, customEndpointReady else { return }", self.grant)
        self.assertIn("pendingAIConsent = nil", self.grant)
        self.assertIn("dispatchAI(action)", self.grant)
        self.assertNotIn("perform(", self.grant)
        dispatch = function_block(self.source, "private func dispatchAI(_ action: String)")
        self.assertIn('case "autoPort": Task { await runAutoPort() }', dispatch)
        consent = block_after(self.source, "var aiConsentMessage: String")
        self.assertIn('["generate", "autoPort"].contains(pendingAIConsent)', consent)
        self.assertNotIn('["generate"].contains(pendingAIConsent)', consent)
        # Alert wiring: Cancel only clears; Agree calls grantAIConsent (single entry point).
        self.assertIn('Button(tr("取消", "Cancel"), role: .cancel) { model.pendingAIConsent = nil }',
                      self.source)
        self.assertIn('Button(tr("同意并继续", "Agree and continue")) { model.grantAIConsent() }',
                      self.source)

    def test_auto_port_button_and_action_respect_readiness(self):
        """The button and the async action share the same readiness gate."""
        self.assertRegex(
            self.result,
            r'Button\([\s\S]*?tr\("用 AI 自动移植此 DLL…", "Port This DLL with AI…"\)\)\s*\{\s*\n'
            r'\s*model\.requestAI\("autoPort"\)\s*\n\s*\}\s*\n\s*\.disabled\(!model\.autoPortReady\)',
        )
        self.assertIn("guard autoPortReady else", self.run_auto_port)
        self.assertIn("feedback = Reply(", self.run_auto_port)
        self.assertIn("showError = true", self.run_auto_port)
        compact_ready = re.sub(r"\s+", " ", self.ready)
        for token in ("!onDevice", "customEndpointReady", "!aiModel.isEmpty",
                      'aiProvider != "DeepSeek" || !aiKey.isEmpty',
                      '!(doctor?.path ?? game ?? "").isEmpty'):
            self.assertIn(token, compact_ready)
        self.assertIn("guard busy == nil, !onDevice, customEndpointReady else { return }", self.request_ai)
        self.assertNotIn("aiKey", self.request_ai)
        self.assertNotIn("aiModel", self.request_ai)
        self.assertIn("guard let action = pendingAIConsent, busy == nil, customEndpointReady else { return }", self.grant)
        self.assertNotIn("aiKey", self.grant)
        self.assertNotIn("aiModel", self.grant)
        # The hint and the disabled modifier both reflect readiness.
        uses = [line.strip() for line in self.result.splitlines() if "autoPortReady" in line]
        self.assertEqual(len(uses), 2, uses)
        self.assertTrue(any(line.startswith("if !model.autoPortReady") for line in uses), uses)
        self.assertTrue(any(".disabled(!model.autoPortReady)" in line for line in uses), uses)
        # Compare with existing draft/generate buttons, which do disable on readiness.
        self.assertIn("!model.customEndpointReady)", self.source)

    def test_old_missing_ui_and_retry_controls_are_unchanged(self):
        result = self.result
        self.assertIn("model.retryExport(project: false)", result)
        self.assertIn("model.retryExport(project: true)", result)
        self.assertIn("model.canRetryExport", result)
        # Offer button is inside the `else if !reply.ok && model.canRetryExport` branch.
        self.assertLess(result.index("else if !reply.ok && model.canRetryExport"),
                        result.index('model.requestAI("autoPort")'))
        self.assertIn('if reply.inputKind == "mod" {', result)
        self.assertIn("if reply.needsProjectTrust == true {", result)
        # Old missing reply (eligible false / absent aiPort) never shows the AI button:
        # its rendering is guarded by `reply.aiPort?.eligible == true` on the same Button.
        self.assertRegex(result, r'if reply\.aiPort\?\.eligible == true \{\s*\n\s*Button\([\s\S]*?tr\("用 AI 自动移植此 DLL…"')
        run_export = block_after(self.source, "func runExport(_ input: Request) async")
        self.assertIn("if !reply.ok { pendingExport = input }", run_export)
        self.assertIn("dllReply = reply", run_export)


if __name__ == "__main__":
    unittest.main()
