"""Build 45 regression tests: full-Mod conversion via the port library + trust handshake.

Every test is hermetic: HOME/NIGHTCITY_PORT_KIT are redirected to a temporary
directory, port discovery returns in-process ``PortSource`` objects, and CMake
(``compile_project``) and ZIP publishing (``publish``) are replaced with fakes.
Nothing is written outside the per-test TemporaryDirectory.
"""
import hashlib
import json
import os

os.environ["NIGHTCITY_LANG"] = "zh"  # assertions below use the Chinese UI strings

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))

import cp2077_mods as mods  # noqa: E402
import ai_port  # noqa: E402
import mod_export  # noqa: E402
import port_contract  # noqa: E402
import port_library  # noqa: E402

_FAKE_UUID = "11111111-1111-1111-1111-111111111111"
_EMPTY_SHA = hashlib.sha256(b"").hexdigest()
_ARCHIVE = b"RDAR" + b"\x00" * 12
_REDS = "public native func Hello() -> Void;\n"
_LABELS = {"builtin": "内置移植", "kit": "自定义工具包", "user": "用户移植"}


def _iface(sha, count):
    return {"algorithm": port_contract.SURFACE_ALGORITHM, "sha256": sha, "count": count}


def _dll_bytes(name="Foo"):
    return b"MZ-fake-windows-x64-dll-" + name.encode("utf-8")


def _dll_sha(name="Foo"):
    return hashlib.sha256(_dll_bytes(name)).hexdigest()


class ModExportBase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source_root = self.root / "source"
        self.source_root.mkdir()
        self.out = self.root / "out"
        self.out.mkdir()
        self.kit = self.root / "custom-kit"
        self.kit.mkdir()
        self._env = patch.dict(
            os.environ, {"HOME": str(self.root), "NIGHTCITY_PORT_KIT": ""}
        )
        self._env.start()
        self.addCleanup(self._env.stop)
        # Fail loudly instead of ever touching the real user's trust store.
        self.assertTrue(str(port_library.trusted_path()).startswith(str(self.root)))
        self.assertTrue(str(mods.user_ports_dir()).startswith(str(self.root)))

    # ---- fixtures -------------------------------------------------------

    def make_mod(self, name="Foo", *, reds=None):
        path = self.root / f"{name}-mod.zip"
        entries = {
            f"red4ext/plugins/{name}/{name}.dll": _dll_bytes(name),
            f"archive/pc/mod/{name.lower()}.archive": _ARCHIVE,
        }
        if reds is not None:
            entries[f"red4ext/plugins/{name}/{name}.reds"] = reds
        with zipfile.ZipFile(path, "w") as z:
            for arcname, data in entries.items():
                z.writestr(arcname, data)
        return path

    def make_source(
        self, kind, name="Foo", *, dll_sha=(), iface=None, label=None,
        root_name=None, digest=None, plugin=None, dylib=None,
    ):
        key = root_name or name
        root = (self.root / "ports" / kind / key).resolve()
        (root / "source").mkdir(parents=True, exist_ok=True)
        (root / "source" / "main.cpp").write_text(
            f"// {kind} {name} {key} source\nint main() {{ return 0; }}\n",
            encoding="utf-8",
        )
        if iface is None:
            iface = _iface(_EMPTY_SHA, 0)
        raw = {
            "schema": 2,
            "id": f"{kind}-{name}".lower(),
            "plugin": plugin or name,
            "mod": name,
            "mod_version": "1.0.0",
            "game_version": "2.5.0",
            "dylib": dylib or f"{name}.dylib",
            "dll_sha256": list(dll_sha),
            "match": {"dll_sha256": list(dll_sha), "interface": dict(iface)},
        }
        manifest = port_library.normalize_manifest(raw, root)
        (root / "manifest.json").write_text(
            json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if digest is None:
            digest = port_library.port_digest(root)
        kit = self.root / f"{kind}-kit"
        kit.mkdir(exist_ok=True)
        return port_library.PortSource(
            root=root, kind=kind, kit=kit, label=label or _LABELS[kind],
            manifest=manifest, digest=digest,
        )

    def tamper(self, source):
        """Modify the source tree in place and return the newly discovered source."""
        main = source.root / "source" / "main.cpp"
        main.write_text(main.read_text(encoding="utf-8") + "// tampered\n", encoding="utf-8")
        new_digest = port_library.port_digest(source.root)
        self.assertNotEqual(new_digest, source.digest)
        return port_library.PortSource(
            root=source.root, kind=source.kind, kit=source.kit, label=source.label,
            manifest=source.manifest, digest=new_digest,
        )

    def read_trust_store(self):
        return json.loads(port_library.trusted_path().read_text(encoding="utf-8"))

    # ---- invocation with all external side effects faked ----------------

    def invoke(self, mod_zip, sources=(), *, discover_error=None, compile_error=None, **extra):
        compiled = []
        published = []

        def fake_compile_project(port, tmp, trusted, kit=None):
            entry = {
                "port": dict(port), "tmp": Path(tmp), "trusted": trusted,
                "kit": kit, "path": None,
            }
            compiled.append(entry)
            if compile_error is not None:
                entry["failed"] = True
                raise compile_error
            built = Path(tmp) / port["dylib"]
            built.write_bytes(b"fake-built-arm64-dylib")
            entry["existed"] = built.is_file()
            entry["path"] = built
            return built

        def fake_publish(entries, folder, stem, tmp):
            folder = Path(folder)
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"{stem}.zip"
            target.write_bytes(b"PK-fake-published-zip")
            published.append({
                "entries": dict(entries), "folder": folder, "stem": stem,
                "tmp": Path(tmp), "target": target,
            })
            return target, {"red4ext"}

        request = {
            "zip": str(mod_zip), "command": "mod-export", "profile": "native",
            "source": str(self.source_root), "output": str(self.out),
        }
        request.update(extra)
        if discover_error is not None:
            discover = patch.object(
                mod_export.port_library, "discover_sources", side_effect=discover_error
            )
        else:
            discover = patch.object(
                mod_export.port_library, "discover_sources", return_value=list(sources)
            )
        with patch.object(mod_export, "target_uuid", return_value=_FAKE_UUID) as uuid_mock, \
                discover as discover_mock, \
                patch.object(mod_export, "compile_project", side_effect=fake_compile_project) as compile_mock, \
                patch.object(mod_export, "publish", side_effect=fake_publish) as publish_mock:
            result = mod_export.route(request)
        trace = {
            "compiled": compiled,
            "published": published,
            "compile_calls": compile_mock.call_count,
            "publish_calls": publish_mock.call_count,
            "discover_calls": [call.kwargs for call in discover_mock.call_args_list],
            "uuid_calls": uuid_mock.call_count,
        }
        return result, trace


class BuiltinConversionTest(ModExportBase):
    def test_builtin_trusted_match_compiles_and_publishes(self):
        sha = _dll_sha("Foo")
        src = self.make_source("builtin", "Foo", dll_sha=[sha])
        mod_zip = self.make_mod("Foo")

        result, trace = self.invoke(mod_zip, [src], portKit=str(self.kit))

        self.assertIs(result["ok"], True, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertEqual(result["message"], "已生成实验性完整 Mod ZIP，未自动安装。")
        self.assertNotIn("needsProjectTrust", result)

        # P2-8: success must carry a non-empty, accurate warning that this is
        # experimental and was not verified in-game or against Windows behavior.
        self.assertIsInstance(result.get("warnings"), list)
        self.assertTrue(result["warnings"], "warnings must be non-empty on success")
        warning = result["warnings"][0]
        self.assertIn("实验性", warning)
        self.assertIn("未进行 Windows 行为对照或游戏内加载验证", warning)
        self.assertIn("手动安装", warning)

        # request.portKit and the project root reach discovery
        self.assertEqual(
            trace["discover_calls"],
            [{"custom_kit": str(self.kit), "project_root": mod_export.ROOT}],
        )
        self.assertGreaterEqual(trace["uuid_calls"], 1)

        # Builtin is pre-trusted: compile_match -> compile_project(port, tmp, True, kit=...)
        self.assertEqual(trace["compile_calls"], 1)
        call = trace["compiled"][0]
        self.assertIs(call["trusted"], True)
        self.assertEqual(call["kit"], src.kit)
        self.assertEqual(call["port"]["plugin"], "Foo")
        self.assertEqual(call["port"]["dylib"], "Foo.dylib")
        self.assertEqual(call["port"]["dir"], str(src.root))
        self.assertEqual(call["port"]["id"], "builtin-foo")
        self.assertEqual(call["port"]["schema"], 2)
        self.assertEqual(call["path"].name, "Foo.dylib")
        self.assertTrue(call["existed"])

        # publish gets the untouched archive plus the compiled dylib replacing the DLL
        self.assertEqual(trace["publish_calls"], 1)
        pub = trace["published"][0]
        entries = pub["entries"]
        actual = "red4ext/plugins/Foo/Foo.dylib"
        key = mods.folded(actual)
        self.assertIn(key, entries)
        path, archive, member = entries[key]
        self.assertEqual(path, actual)
        self.assertIsNone(archive)
        self.assertEqual(Path(member), call["path"])
        self.assertIn("archive/mac/mod/foo.archive", entries)
        self.assertEqual(
            entries["archive/mac/mod/foo.archive"][0], "archive/Mac/mod/foo.archive"
        )
        self.assertFalse(any(k.endswith(".dll") for k in entries))
        self.assertEqual(pub["folder"], self.out)
        expected_stem = mod_zip.stem[:80] + "-Mac-Experimental-" + mod_export.BUILD
        self.assertEqual(pub["stem"], expected_stem)
        self.assertEqual(result["path"], str(self.out / f"{expected_stem}.zip"))
        self.assertTrue(Path(result["path"]).is_file())

        details = "\n".join(result["details"])
        self.assertIn("已通过移植库匹配并编译：Foo · 内置移植 · 摘要精确匹配", details)
        self.assertIn("检测到的依赖 · red4ext", details)
        self.assertIn(result["path"], details)

        # Builtin trust must not write a user trust entry.
        self.assertFalse(port_library.trusted_path().exists())
        self.assertEqual(port_library.trust_state(src), "trusted")

    def test_default_output_folder_is_source_mods(self):
        sha = _dll_sha("Foo")
        src = self.make_source("builtin", "Foo", dll_sha=[sha])
        mod_zip = self.make_mod("Foo")

        result, trace = self.invoke(mod_zip, [src], output=None)

        self.assertIs(result["ok"], True, result)
        expected_folder = self.source_root / "mods"
        self.assertEqual(trace["published"][0]["folder"], expected_folder)
        expected_stem = mod_zip.stem[:80] + "-Mac-Experimental-" + mod_export.BUILD
        self.assertEqual(result["path"], str(expected_folder / f"{expected_stem}.zip"))
        self.assertTrue(Path(result["path"]).is_file())

    def test_compile_failure_is_reported_and_nothing_published(self):
        sha = _dll_sha("Foo")
        src = self.make_source("builtin", "Foo", dll_sha=[sha])
        mod_zip = self.make_mod("Foo")

        result, trace = self.invoke(
            mod_zip, [src], compile_error=mods.ModError("cmake 配置失败（Foo）")
        )

        self.assertIs(result["ok"], False)
        self.assertEqual(result["inputKind"], "mod")
        self.assertEqual(result["message"], "移植项目编译失败（Foo）：cmake 配置失败（Foo）")
        self.assertNotIn("needsProjectTrust", result)
        self.assertNotIn("path", result)
        self.assertEqual(trace["compile_calls"], 1)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertFalse(port_library.trusted_path().exists())


class TrustHandshakeTest(ModExportBase):
    def test_untrusted_kit_and_user_ports_prompt_without_compiling(self):
        sha = _dll_sha("Foo")
        mod_zip = self.make_mod("Foo")
        for kind in ("kit", "user"):
            with self.subTest(kind=kind):
                label = _LABELS[kind]
                src = self.make_source(kind, "Foo", dll_sha=[sha])

                result, trace = self.invoke(mod_zip, [src])

                self.assertIs(result["ok"], False, result)
                self.assertEqual(result["inputKind"], "mod")
                self.assertIs(result["needsProjectTrust"], True)
                self.assertEqual(result["trustDigest"], src.digest)
                self.assertEqual(len(result["trustDigest"]), 64)
                self.assertEqual(result["trustLabel"], label)
                self.assertEqual(
                    result["message"],
                    f"找到匹配的移植（{label}），请确认来源可信后再编译。",
                )
                self.assertNotIn("path", result)
                details = "\n".join(result["details"])
                self.assertIn(f"发现移植来源 · {label} · {src.root}", details)
                self.assertEqual(
                    trace["discover_calls"],
                    [{"custom_kit": None, "project_root": mod_export.ROOT}],
                )
                self.assertEqual(trace["compile_calls"], 0)
                self.assertEqual(trace["publish_calls"], 0)
                self.assertEqual(list(self.out.iterdir()), [])
                self.assertFalse(port_library.trusted_path().exists())
                self.assertEqual(port_library.trust_state(src), "needs_trust")

    def test_retry_with_matching_digest_compiles_and_persists_trust(self):
        sha = _dll_sha("Foo")
        src = self.make_source("kit", "Foo", dll_sha=[sha])
        mod_zip = self.make_mod("Foo")

        first, first_trace = self.invoke(mod_zip, [src])
        self.assertIs(first["ok"], False)
        self.assertIs(first["needsProjectTrust"], True)
        self.assertEqual(first_trace["compile_calls"], 0)
        self.assertEqual(first_trace["publish_calls"], 0)
        self.assertFalse(port_library.trusted_path().exists())

        # Retry exactly like the UI: echo back trustDigest as portTrustSha256.
        second, second_trace = self.invoke(
            mod_zip, [src], portTrustSha256=first["trustDigest"]
        )

        self.assertIs(second["ok"], True, second)
        self.assertEqual(second["inputKind"], "mod")
        self.assertNotIn("needsProjectTrust", second)
        self.assertEqual(second_trace["compile_calls"], 1)
        self.assertEqual(second_trace["publish_calls"], 1)
        compiled = second_trace["compiled"][0]
        self.assertIs(compiled["trusted"], True)
        self.assertEqual(compiled["kit"], src.kit)
        self.assertEqual(compiled["port"]["dir"], str(src.root))
        pub = second_trace["published"][0]
        self.assertIn("red4ext/plugins/foo/foo.dylib", pub["entries"])
        self.assertEqual(second["path"], str(pub["target"]))
        details = "\n".join(second["details"])
        self.assertIn("已通过移植库匹配并编译：Foo · 自定义工具包 · 摘要精确匹配", details)

        # The one-shot digest was remembered in the temporary HOME only.
        trusted_file = port_library.trusted_path()
        self.assertTrue(trusted_file.is_file())
        self.assertTrue(str(trusted_file).startswith(str(self.root)))
        store = self.read_trust_store()
        self.assertEqual(
            store,
            {str(src.root): {"digest": src.digest, "label": "自定义工具包"}},
        )
        self.assertEqual(port_library.trust_state(src), "trusted")

        # Later conversions succeed from the saved entry without a token.
        third, third_trace = self.invoke(mod_zip, [src])
        self.assertIs(third["ok"], True, third)
        self.assertEqual(third_trace["compile_calls"], 1)
        self.assertEqual(third_trace["publish_calls"], 1)
        self.assertIs(third_trace["compiled"][0]["trusted"], True)
        self.assertEqual(self.read_trust_store(), store)

    def test_wrong_trust_token_still_prompts(self):
        sha = _dll_sha("Foo")
        src = self.make_source("kit", "Foo", dll_sha=[sha])
        mod_zip = self.make_mod("Foo")
        wrong = "f" * 64
        self.assertNotEqual(wrong, src.digest)

        result, trace = self.invoke(mod_zip, [src], portTrustSha256=wrong)

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertIs(result["needsProjectTrust"], True)
        self.assertEqual(result["trustDigest"], src.digest)
        self.assertEqual(result["trustLabel"], "自定义工具包")
        self.assertEqual(
            result["message"],
            "找到匹配的移植（自定义工具包），请确认来源可信后再编译。",
        )
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertFalse(port_library.trusted_path().exists())
        self.assertEqual(port_library.trust_state(src), "needs_trust")

    def test_changed_source_after_trust_prompts_again_and_needs_new_digest(self):
        sha = _dll_sha("Foo")
        src_v1 = self.make_source("kit", "Foo", dll_sha=[sha], root_name="Foo")
        mod_zip = self.make_mod("Foo")

        # Trust v1 through the one-shot digest.
        ok, ok_trace = self.invoke(mod_zip, [src_v1], portTrustSha256=src_v1.digest)
        self.assertIs(ok["ok"], True, ok)
        self.assertEqual(ok_trace["compile_calls"], 1)
        self.assertEqual(
            self.read_trust_store()[str(src_v1.root)]["digest"], src_v1.digest
        )

        # Source content changes after trust: digest changes for the same root.
        src_v2 = self.tamper(src_v1)
        self.assertEqual(src_v2.root, src_v1.root)

        prompted, prompt_trace = self.invoke(mod_zip, [src_v2])
        self.assertIs(prompted["ok"], False, prompted)
        self.assertEqual(prompted["inputKind"], "mod")
        self.assertIs(prompted["needsProjectTrust"], True)
        self.assertEqual(prompted["trustDigest"], src_v2.digest)
        self.assertEqual(prompted["trustLabel"], src_v2.label)
        self.assertEqual(
            prompted["message"],
            "移植源码在上次信任后发生了变化，请重新核对来源并确认信任。",
        )
        self.assertEqual(prompt_trace["compile_calls"], 0)
        self.assertEqual(prompt_trace["publish_calls"], 0)
        self.assertEqual(
            self.read_trust_store()[str(src_v1.root)]["digest"], src_v1.digest
        )

        # Stale token for v1 must not unlock v2 either.
        stale, stale_trace = self.invoke(
            mod_zip, [src_v2], portTrustSha256=src_v1.digest
        )
        self.assertIs(stale["ok"], False)
        self.assertIs(stale["needsProjectTrust"], True)
        self.assertEqual(stale["trustDigest"], src_v2.digest)
        self.assertEqual(
            stale["message"],
            "移植源码在上次信任后发生了变化，请重新核对来源并确认信任。",
        )
        self.assertEqual(stale_trace["compile_calls"], 0)
        self.assertEqual(stale_trace["publish_calls"], 0)

        # Only the new digest unlocks compilation and updates the saved trust.
        ok2, ok2_trace = self.invoke(
            mod_zip, [src_v2], portTrustSha256=src_v2.digest
        )
        self.assertIs(ok2["ok"], True, ok2)
        self.assertEqual(ok2_trace["compile_calls"], 1)
        self.assertEqual(ok2_trace["publish_calls"], 1)
        self.assertEqual(
            self.read_trust_store()[str(src_v1.root)]["digest"], src_v2.digest
        )


class MissingMatchTest(ModExportBase):
    MISSING = "缺少匹配的原生插件，不支持自动生成。未导出残缺包。"
    AI_OFFER = "缺少匹配的原生插件。可用 AI 自动移植此 DLL；确认后才会发送接口材料并生成，尚未导出。"

    def test_no_matching_source_returns_existing_incomplete_package_error(self):
        other = self.make_source("kit", "Other", dll_sha=[_dll_sha("Other")])
        mod_zip = self.make_mod("Foo")

        result, trace = self.invoke(mod_zip, [other])

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertEqual(result["message"], self.MISSING)
        self.assertNotIn("needsProjectTrust", result)
        self.assertNotIn("trustDigest", result)
        self.assertNotIn("trustLabel", result)
        self.assertNotIn("path", result)
        details = "\n".join(result["details"])
        self.assertIn("缺少匹配的原生插件：Foo（Foo.dll）。", result["details"])
        self.assertIn("缺少对应的 Mac 插件 · red4ext/plugins/Foo/Foo.dll", details)
        self.assertIn("选择作者为同一版本发布的 Mac ZIP", details)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertFalse(port_library.trusted_path().exists())

    def test_empty_sources_returns_missing_plugin_error(self):
        mod_zip = self.make_mod("Foo")

        result, trace = self.invoke(mod_zip, [])

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertEqual(result["message"], self.MISSING)
        details = "\n".join(result["details"])
        self.assertIn("缺少匹配的原生插件：Foo（Foo.dll）。", result["details"])
        self.assertIn("缺少对应的 Mac 插件 · red4ext/plugins/Foo/Foo.dll", details)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_digest_match_with_interface_mismatch_is_rejected(self):
        sha = _dll_sha("Foo")
        mod_zip = self.make_mod("Foo", reds=_REDS)
        # Even a pre-trusted builtin port is rejected when both sides declare an
        # interface and the digests disagree.
        src = self.make_source(
            "builtin", "Foo", dll_sha=[sha], iface=_iface("f" * 64, 1)
        )

        for extra in ({}, {"portTrustSha256": src.digest}):
            with self.subTest(extra=extra):
                result, trace = self.invoke(mod_zip, [src], **extra)
                self.assertIs(result["ok"], False, result)
                self.assertEqual(result["inputKind"], "mod")
                self.assertEqual(result["message"], self.AI_OFFER)
                self.assertNotIn("needsProjectTrust", result)
                self.assertEqual(
                    result["aiPort"],
                    {"eligible": True, "plugin": "Foo", "dll": "Foo.dll", "interfaces": 1,
                     "zipSha256": mods.digest(mod_zip),
                     "dlls": [{"plugin": "Foo", "dll": "Foo.dll", "interfaces": 1}]},
                )
                details = "\n".join(result["details"])
                self.assertIn("摘要匹配但接口不一致", details)
                self.assertIn("缺少对应的 Mac 插件 · red4ext/plugins/Foo/Foo.dll", details)
                self.assertIn("可尝试 AI 自动移植：Foo · 1 个 native 接口声明。", result["details"])
                self.assertIn("AI 生成与本地编译只做静态检查", details)
                self.assertEqual(trace["compile_calls"], 0)
                self.assertEqual(trace["publish_calls"], 0)
                self.assertEqual(list(self.out.iterdir()), [])
                self.assertFalse(port_library.trusted_path().exists())


    def test_bad_custom_kit_is_reported_and_falls_back_to_missing_plugin_error(self):
        mod_zip = self.make_mod("Foo")
        bad_kit = str(self.root / "missing-kit")

        result, trace = self.invoke(
            mod_zip, [], discover_error=port_library.PortError(
                "bad_kit", "移植工具包需要 ports 目录"
            ), portKit=bad_kit,
        )

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertEqual(result["message"], self.MISSING)
        details = "\n".join(result["details"])
        self.assertIn("无法读取移植工具包：移植工具包需要 ports 目录", details)
        self.assertIn("缺少对应的 Mac 插件 · red4ext/plugins/Foo/Foo.dll", details)
        self.assertEqual(
            trace["discover_calls"],
            [
                {"custom_kit": bad_kit, "project_root": mod_export.ROOT},
                {"custom_kit": None, "project_root": mod_export.ROOT, "use_env": False},
            ],
        )
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)

    def test_bad_custom_kit_falls_back_to_bundled_library(self):
        sha = _dll_sha("Foo")
        builtin = self.make_source("builtin", "Foo", dll_sha=[sha])
        mod_zip = self.make_mod("Foo")
        bad_kit = str(self.root / "missing-kit")
        calls = []

        def discover(custom_kit=None, project_root=None, use_env=True):
            calls.append({"custom_kit": custom_kit, "use_env": use_env})
            if custom_kit:
                raise port_library.PortError("bad_kit", "移植工具包需要 ports 目录")
            return [builtin]

        result, trace = self.invoke(mod_zip, discover_error=discover, portKit=bad_kit)
        self.assertIs(result["ok"], True, result)
        self.assertEqual(calls, [
            {"custom_kit": bad_kit, "use_env": True},
            {"custom_kit": None, "use_env": False},
        ])
        self.assertEqual(trace["compile_calls"], 1)
        details = "\n".join(result["details"])
        self.assertIn("无法读取移植工具包：移植工具包需要 ports 目录", details)
        self.assertIn("已通过移植库匹配并编译：Foo · 内置移植", details)

    def test_user_port_without_sdk_builds_with_bundled_sdk(self):
        sha = _dll_sha("Foo")
        src = self.make_source("user", "Foo", dll_sha=[sha])
        port = {**src.manifest, "dir": str(src.root), "dylib": src.manifest["dylib"]}
        calls = []
        built = self.root / "built.dylib"
        built.write_bytes(b"built")
        native = SimpleNamespace(workspace=lambda scratch: None, LOADER=self.root / "loader")

        def build(root, profile, port_arg, *, offline_tools=None, kit=None):
            calls.append({"kit": kit, "profile": profile, "offline_tools": offline_tools})
            return built

        with patch.object(mod_export, "_prepare_offline_tools"), \
                patch.dict(sys.modules, {"native": native}), \
                patch.object(mod_export.mods, "port_build", side_effect=build) as mocked:
            got = mod_export.compile_project(port, self.root / "tmp", True, kit=src.kit)
        self.assertEqual(got, built)
        self.assertEqual(calls[0]["kit"], None)
        self.assertEqual(mocked.call_count, 1)
        # A kit that really carries an SDK is still passed through.
        sdk_kit = self.root / "kit-with-sdk"
        (sdk_kit / "sdk" / "include").mkdir(parents=True)
        with patch.object(mod_export, "_prepare_offline_tools"), \
                patch.dict(sys.modules, {"native": native}), \
                patch.object(mod_export.mods, "port_build", side_effect=build):
            mod_export.compile_project(port, self.root / "tmp", True, kit=sdk_kit)
        self.assertEqual(calls[-1]["kit"], sdk_kit)


class AutoPortOfferTest(ModExportBase):
    """Build 49: unmatched single DLLs with declarations can be offered to the AI porting flow."""

    AI_OFFER = MissingMatchTest.AI_OFFER

    def test_unknown_dll_with_declarations_offers_ai_port_but_never_generates(self):
        mod_zip = self.make_mod("Foo", reds=_REDS)

        with patch.object(ai_port, "generate", side_effect=AssertionError("must not auto-generate")):
            result, trace = self.invoke(mod_zip, [])

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertEqual(result["message"], self.AI_OFFER)
        self.assertEqual(
            result["aiPort"],
            {"eligible": True, "plugin": "Foo", "dll": "Foo.dll", "interfaces": 1,
             "zipSha256": mods.digest(mod_zip),
             "dlls": [{"plugin": "Foo", "dll": "Foo.dll", "interfaces": 1}]},
        )
        details = "\n".join(result["details"])
        self.assertIn("可尝试 AI 自动移植：Foo · 1 个 native 接口声明。", result["details"])
        self.assertIn("AI 生成与本地编译只做静态检查，不证明 Windows 行为或游戏内加载。", result["details"])
        self.assertNotIn("path", result)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)

    def test_no_declarations_keeps_existing_message_and_marks_ineligible(self):
        result, trace = self.invoke(self.make_mod("Foo"), [])

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], MissingMatchTest.MISSING)
        self.assertIs(result["aiPort"]["eligible"], False)
        self.assertIn("没有随附的 REDscript 接口声明", result["aiPort"]["reason"])
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)

    def test_multiple_unmatched_dlls_are_not_offered_to_ai(self):
        path = self.root / "Multi-mod.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("red4ext/plugins/Foo/Foo.dll", _dll_bytes("Foo"))
            z.writestr("red4ext/plugins/Bar/Bar.dll", _dll_bytes("Bar"))
            z.writestr("red4ext/plugins/Foo/Foo.reds", _REDS)
            z.writestr("r6/scripts/Shared/Shared.reds", _REDS)
            z.writestr("archive/pc/mod/multi.archive", _ARCHIVE)

        result, trace = self.invoke(path, [])

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], MissingMatchTest.MISSING)
        self.assertIs(result["aiPort"]["eligible"], False)
        self.assertIn("Bar", result["aiPort"]["reason"])
        self.assertIn("REDscript", result["aiPort"]["reason"])
        self.assertIn("缺少对应的 Mac 插件", "\n".join(result["details"]))
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)

    def test_two_eligible_plugin_dlls_are_offered_inertly(self):
        path = self.root / "Two-plugins.zip"
        bar_reds = "module Bar\npublic native func BarA() -> Void;\npublic native func BarB() -> Int32;\n"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("red4ext/plugins/Foo/Foo.dll", _dll_bytes("Foo"))
            z.writestr("red4ext/plugins/Foo/Foo.reds", _REDS)
            z.writestr("red4ext/plugins/Bar/Bar.dll", _dll_bytes("Bar"))
            z.writestr("red4ext/plugins/Bar/scripts/Bar.reds", bar_reds)
            z.writestr("archive/pc/mod/two.archive", _ARCHIVE)

        with patch.object(ai_port, "generate", side_effect=AssertionError("must not auto-generate")):
            result, trace = self.invoke(path, [])

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["inputKind"], "mod")
        self.assertIn("可用 AI 自动移植这些 DLL（Foo, Bar）", result["message"])
        self.assertEqual(
            result["aiPort"],
            {
                "eligible": True,
                "plugin": "Foo, Bar",
                "dll": "Foo.dll, Bar.dll",
                "interfaces": 3,
                "zipSha256": mods.digest(path),
                "dlls": [
                    {"plugin": "Foo", "dll": "Foo.dll", "interfaces": 1},
                    {"plugin": "Bar", "dll": "Bar.dll", "interfaces": 2},
                ],
            },
        )
        details = "\n".join(result["details"])
        self.assertIn("共 2 个插件，3 个 native 接口声明", details)
        self.assertIn("Foo (1), Bar (2)", details)
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_exceeding_max_dll_limit_is_ineligible_with_clear_reason(self):
        path = self.root / "Five-plugins.zip"
        with zipfile.ZipFile(path, "w") as z:
            for idx in range(5):
                name = f"Plug{idx}"
                z.writestr(f"red4ext/plugins/{name}/{name}.dll", _dll_bytes(name))
                z.writestr(f"red4ext/plugins/{name}/{name}.reds", _REDS)
            z.writestr("archive/pc/mod/five.archive", _ARCHIVE)

        result, trace = self.invoke(path, [])

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], MissingMatchTest.MISSING)
        self.assertIs(result["aiPort"]["eligible"], False)
        self.assertIn(str(ai_port.MAX_AUTO_PORT_DLLS), result["aiPort"]["reason"])
        self.assertIn("5", result["aiPort"]["reason"])
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)

    def test_two_dlls_in_same_plugin_folder_are_ineligible(self):
        path = self.root / "Same-folder-two-dlls.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("red4ext/plugins/Foo/Foo.dll", _dll_bytes("Foo"))
            z.writestr("red4ext/plugins/Foo/Helper.dll", _dll_bytes("Helper"))
            z.writestr("red4ext/plugins/Foo/Foo.reds", _REDS)
            z.writestr("archive/pc/mod/same.archive", _ARCHIVE)

        result, trace = self.invoke(path, [])

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], MissingMatchTest.MISSING)
        self.assertIs(result["aiPort"]["eligible"], False)
        self.assertIn("Foo", result["aiPort"]["reason"])
        self.assertIn("多个 DLL", result["aiPort"]["reason"])
        self.assertEqual(trace["compile_calls"], 0)

    def test_non_plugin_dlls_and_redmod_keep_existing_rejection(self):
        for name, entries, expected in (
            ("top_red4ext", {"red4ext/RED4ext.dll": _dll_bytes("R"), "red4ext/plugins/Foo/Foo.reds": _REDS},
             "标准 RED4ext 插件目录"),
            ("engine_tool", {"engine/tools/tool.dll": _dll_bytes("T"), "red4ext/plugins/Foo/Foo.reds": _REDS},
             "标准 RED4ext 插件目录"),
            ("bin_x64", {"bin/x64/winmm.dll": _dll_bytes("W"), "red4ext/plugins/Foo/Foo.reds": _REDS},
             "不能迁移的运行时组件"),
        ):
            with self.subTest(name=name):
                path = self.root / f"{name}.zip"
                with zipfile.ZipFile(path, "w") as z:
                    for rel, raw in entries.items():
                        z.writestr(rel, raw)
                result, _ = self.invoke(path, [])
                self.assertIs(result["ok"], False, result)
                self.assertIn(expected, result["message"])
                self.assertNotIn("aiPort", result)

    def test_v3_surface_gating_rejects_commented_or_malformed_and_accepts_annotated_natives(self):
        # Plugin B only has block-commented native decl -> rejected
        commented = self.root / "Commented-B.zip"
        with zipfile.ZipFile(commented, "w") as z:
            z.writestr("red4ext/plugins/Foo/Foo.dll", _dll_bytes("Foo"))
            z.writestr("red4ext/plugins/Foo/Foo.reds", _REDS)
            z.writestr("red4ext/plugins/Bar/Bar.dll", _dll_bytes("Bar"))
            z.writestr("red4ext/plugins/Bar/Bar.reds", "/*\npublic native func Ghost() -> Void;\n*/\n")
            z.writestr("archive/pc/mod/c.archive", _ARCHIVE)
        res_comment, _ = self.invoke(commented, [])
        self.assertIs(res_comment["aiPort"]["eligible"], False)
        self.assertIn("Bar", res_comment["aiPort"]["reason"])

        # Plugin B has malformed/truncated native decl -> rejected even after analyze_zip PortError is caught
        malformed = self.root / "Malformed-B.zip"
        with zipfile.ZipFile(malformed, "w") as z:
            z.writestr("red4ext/plugins/Foo/Foo.dll", _dll_bytes("Foo"))
            z.writestr("red4ext/plugins/Foo/Foo.reds", _REDS)
            z.writestr("red4ext/plugins/Bar/Bar.dll", _dll_bytes("Bar"))
            z.writestr("red4ext/plugins/Bar/Bar.reds", "public native func Bad() ->\n")
            z.writestr("archive/pc/mod/m.archive", _ARCHIVE)
        res_bad, _ = self.invoke(malformed, [])
        self.assertIs(res_bad["ok"], False)
        self.assertIs(res_bad["aiPort"]["eligible"], False)
        self.assertIn("Bar.reds", res_bad["aiPort"]["reason"])

        # Plugin B uses @addMethod(Target) public native func -> accepted with v3 surface
        annotated = self.root / "Annotated-B.zip"
        with zipfile.ZipFile(annotated, "w") as z:
            z.writestr("red4ext/plugins/Foo/Foo.dll", _dll_bytes("Foo"))
            z.writestr("red4ext/plugins/Foo/Foo.reds", _REDS)
            z.writestr("red4ext/plugins/Bar/Bar.dll", _dll_bytes("Bar"))
            z.writestr("red4ext/plugins/Bar/Bar.reds",
                       "@addMethod(PlayerPuppet) public native func Method() -> Int32;\n")
            z.writestr("archive/pc/mod/a.archive", _ARCHIVE)
        res_ok, _ = self.invoke(annotated, [])
        self.assertIs(res_ok["aiPort"]["eligible"], True, res_ok)
        self.assertEqual(res_ok["aiPort"]["interfaces"], 2)

    def test_legacy_port_package_path_suppresses_ai_offer(self):
        result, trace = self.invoke(self.make_mod("Foo", reds=_REDS), [], aiOffer=False)

        self.assertIs(result["ok"], False, result)
        self.assertEqual(result["message"], MissingMatchTest.MISSING)
        self.assertNotIn("aiPort", result)
        self.assertIn("缺少对应的 Mac 插件", "\n".join(result["details"]))
        self.assertNotIn("AI 自动移植", "\n".join(result["details"]))
        self.assertEqual(trace["compile_calls"], 0)
        self.assertEqual(trace["publish_calls"], 0)

class CrossSourceTrustTest(ModExportBase):
    def test_stored_trust_does_not_bleed_to_another_root_or_kind(self):
        sha = _dll_sha("Foo")
        # Same digest and manifest payload, different root and kind.
        src_a = self.make_source(
            "kit", "Foo", dll_sha=[sha], root_name="Foo-A", digest="a" * 64
        )
        src_b = self.make_source(
            "user", "Foo", dll_sha=[sha], root_name="Foo-B", digest="a" * 64,
            label="用户移植",
        )
        self.assertNotEqual(src_a.root, src_b.root)
        self.assertEqual(src_a.digest, src_b.digest)
        mod_zip = self.make_mod("Foo")

        first, first_trace = self.invoke(
            mod_zip, [src_a], portTrustSha256=src_a.digest
        )
        self.assertIs(first["ok"], True, first)
        self.assertEqual(first_trace["compile_calls"], 1)
        store = self.read_trust_store()
        self.assertEqual(set(store), {str(src_a.root)})

        # Source A's saved trust must not authorize source B.
        second, second_trace = self.invoke(mod_zip, [src_b])
        self.assertIs(second["ok"], False, second)
        self.assertEqual(second["inputKind"], "mod")
        self.assertIs(second["needsProjectTrust"], True)
        self.assertEqual(second["trustDigest"], src_b.digest)
        self.assertEqual(second["trustLabel"], "用户移植")
        self.assertEqual(
            second["message"],
            "找到匹配的移植（用户移植），请确认来源可信后再编译。",
        )
        self.assertEqual(second_trace["compile_calls"], 0)
        self.assertEqual(second_trace["publish_calls"], 0)
        self.assertEqual(self.read_trust_store(), store)
        self.assertEqual(port_library.trust_state(src_b), "needs_trust")

        # B needs its own approval, which then records only B's root.
        third, third_trace = self.invoke(
            mod_zip, [src_b], portTrustSha256=src_b.digest
        )
        self.assertIs(third["ok"], True, third)
        self.assertEqual(third_trace["compile_calls"], 1)
        self.assertEqual(third_trace["compiled"][0]["port"]["dir"], str(src_b.root))
        self.assertEqual(
            set(self.read_trust_store()), {str(src_a.root), str(src_b.root)}
        )

    def test_token_for_another_source_does_not_trust_this_source(self):
        sha = _dll_sha("Foo")
        src_a = self.make_source("kit", "Foo", dll_sha=[sha], root_name="Foo-A")
        src_b = self.make_source("kit", "Foo", dll_sha=[sha], root_name="Foo-B")
        self.assertNotEqual(src_a.digest, src_b.digest)
        mod_zip = self.make_mod("Foo")

        # Approving A (its digest) while only B is present must still prompt for B.
        first, first_trace = self.invoke(
            mod_zip, [src_b], portTrustSha256=src_a.digest
        )
        self.assertIs(first["ok"], False, first)
        self.assertIs(first["needsProjectTrust"], True)
        self.assertEqual(first["trustDigest"], src_b.digest)
        self.assertNotEqual(first["trustDigest"], src_a.digest)
        self.assertEqual(first["trustLabel"], "自定义工具包")
        self.assertEqual(first_trace["compile_calls"], 0)
        self.assertEqual(first_trace["publish_calls"], 0)
        self.assertFalse(port_library.trusted_path().exists())

        # B with its own digest succeeds and stores only B.
        second, second_trace = self.invoke(
            mod_zip, [src_b], portTrustSha256=src_b.digest
        )
        self.assertIs(second["ok"], True, second)
        self.assertEqual(second_trace["compile_calls"], 1)
        self.assertEqual(
            self.read_trust_store(),
            {str(src_b.root): {"digest": src_b.digest, "label": "自定义工具包"}},
        )

        # A still prompts without its own token.
        third, third_trace = self.invoke(mod_zip, [src_a])
        self.assertIs(third["ok"], False, third)
        self.assertIs(third["needsProjectTrust"], True)
        self.assertEqual(third["trustDigest"], src_a.digest)
        self.assertEqual(third_trace["compile_calls"], 0)
        self.assertEqual(third_trace["publish_calls"], 0)


class InterfaceTierTest(ModExportBase):
    def test_interface_compatible_match_is_labelled_and_trust_gated(self):
        reds = _REDS
        iface = port_contract.interface_summary(
            {"red4ext/plugins/Foo/Foo.reds": reds}
        )
        self.assertEqual(iface["count"], 1)
        # No exact DLL digest: match is by native interface only.
        src = self.make_source("kit", "Foo", dll_sha=[], iface=iface)
        mod_zip = self.make_mod("Foo", reds=reds)

        first, first_trace = self.invoke(mod_zip, [src])
        self.assertIs(first["ok"], False, first)
        self.assertIs(first["needsProjectTrust"], True)
        self.assertEqual(first["trustDigest"], src.digest)
        self.assertEqual(first["trustLabel"], "自定义工具包")
        self.assertEqual(first_trace["compile_calls"], 0)

        second, second_trace = self.invoke(
            mod_zip, [src], portTrustSha256=src.digest
        )
        self.assertIs(second["ok"], True, second)
        self.assertEqual(second_trace["compile_calls"], 1)
        self.assertEqual(second_trace["publish_calls"], 1)
        details = "\n".join(second["details"])
        self.assertIn(
            "已通过移植库匹配并编译：Foo · 自定义工具包 · "
            "接口兼容匹配（尚未用该 DLL 摘要验证）",
            details,
        )
        entries = second_trace["published"][0]["entries"]
        self.assertIn("red4ext/plugins/foo/foo.dylib", entries)
        self.assertEqual(
            entries["red4ext/plugins/foo/foo.reds"][0],
            "red4ext/plugins/Foo/Foo.reds",
        )


if __name__ == "__main__":
    unittest.main()
