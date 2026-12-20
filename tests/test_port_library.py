"""Unit tests for port discovery/matching/trust (installer/port_library.py)."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import os
os.environ.setdefault("NIGHTCITY_LANG", "zh")

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "installer"))

import cp2077_mods as mods  # noqa: E402
import port_contract  # noqa: E402
import port_library  # noqa: E402

_DLL_SHA = hashlib.sha256(b"neutral DLL fixture").hexdigest()
_IFACE_SHA = hashlib.sha256(b"neutral interface fixture").hexdigest()
_EMPTY_SHA = hashlib.sha256(b"").hexdigest()


def _iface(sha, count):
    return {"algorithm": port_contract.SURFACE_ALGORITHM, "sha256": sha, "count": count}


class PortLibraryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self._env = patch.dict(
            os.environ, {"HOME": str(self.root), "NIGHTCITY_PORT_KIT": ""}
        )
        self._env.start()
        self.addCleanup(self._env.stop)

    def _make_source(self, kind, name, dll_sha=(), iface=None):
        root = self.root / "ports" / name
        root.mkdir(parents=True, exist_ok=True)
        (root / "manifest.json").write_text(json.dumps({"plugin": name}), encoding="utf-8")
        dll = list(dll_sha)
        if iface is None:
            iface = _iface(_EMPTY_SHA, 0)
        manifest = {
            "schema": 2,
            "plugin": name,
            "dylib": f"{name}.dylib",
            "id": name.lower(),
            "dll_sha256": dll,
            "match": {"dll_sha256": dll, "interface": iface},
        }
        return port_library.PortSource(
            root=root, kind=kind, kit=self.root / "kit", label="测试",
            manifest=manifest, digest="d" * 64,
        )

    def _need(self, dll_sha=_DLL_SHA, iface=None):
        if iface is None:
            iface = _iface(_EMPTY_SHA, 0)
        return port_library.PortNeed(
            plugin_dir="Foo", dll_name="Foo.dll", dll_sha256=dll_sha,
            dll_size=1, interface=iface,
        )

    # ---- normalize_manifest ----

    def test_normalize_v1(self):
        p = self.root / "ports" / "test-plugin"
        p.mkdir(parents=True)
        raw = {
            "plugin": "TestPlugin", "mod": "Test", "mod_version": "1.0.0",
            "game_version": "2.5.0", "dylib": "TestPlugin.dylib",
        }
        m = port_library.normalize_manifest(raw, p)
        self.assertEqual(m["schema"], 1)
        self.assertEqual(m["plugin"], "TestPlugin")
        self.assertEqual(m["id"], "test-plugin")
        self.assertEqual(m["dll_sha256"], [])
        self.assertEqual(m["match"]["interface"]["count"], 0)

    def test_normalize_v2(self):
        p = self.root / "ports" / "test-plugin"
        p.mkdir(parents=True)
        raw = {
            "schema": 2, "id": "my-id", "plugin": "TestPlugin", "mod": "Test",
            "mod_version": "1.0.0", "game_version": "2.5.0",
            "dylib": "TestPlugin.dylib", "dll_sha256": [_DLL_SHA],
            "match": {"dll_sha256": [_DLL_SHA], "interface": _iface(_IFACE_SHA, 19)},
        }
        m = port_library.normalize_manifest(raw, p)
        self.assertEqual(m["schema"], 2)
        self.assertEqual(m["id"], "my-id")
        self.assertEqual(m["dll_sha256"], [_DLL_SHA])
        self.assertEqual(m["match"]["interface"]["count"], 19)

    def test_normalize_derives_interface_from_reference(self):
        p = self.root / "ports" / "p"
        (p / "reference").mkdir(parents=True)
        (p / "reference" / "Lib.reds").write_text(
            "public native func Foo() -> Void;", encoding="utf-8"
        )
        raw = {"plugin": "P", "dylib": "P.dylib"}
        m = port_library.normalize_manifest(raw, p)
        self.assertEqual(m["match"]["interface"]["count"], 1)

    def test_normalize_invalid(self):
        p = self.root / "ports" / "p"
        p.mkdir(parents=True)
        for bad in (
            {"plugin": "../bad", "dylib": "P.dylib"},
            {"plugin": "P", "dylib": "a/b.dylib"},
            {"plugin": "P", "dylib": "P.dylib", "dll_sha256": ["nothex"]},
            {"plugin": "P", "dylib": "P.dylib", "schema": 9},
        ):
            with self.assertRaises(port_library.PortError) as ctx:
                port_library.normalize_manifest(bad, p)
            self.assertEqual(ctx.exception.code, "invalid_manifest")

    # ---- port_digest ----

    def test_port_digest_stable_and_skips(self):
        p = self.root / "port"
        (p / "source").mkdir(parents=True)
        (p / "manifest.json").write_text('{"plugin":"X"}', encoding="utf-8")
        (p / "source" / "Main.cpp").write_text("int main;", encoding="utf-8")
        (p / ".DS_Store").write_bytes(b"junk")
        (p / "__pycache__").mkdir()
        (p / "__pycache__" / "x.pyc").write_bytes(b"cache")
        d1 = port_library.port_digest(p)
        self.assertEqual(len(d1), 64)
        self.assertEqual(d1, port_library.port_digest(p))
        (p / "source" / "Main.cpp").write_text("int main; // changed", encoding="utf-8")
        self.assertNotEqual(d1, port_library.port_digest(p))

    def test_port_digest_covers_build_inputs(self):
        # A nested build/ file can be read by CMake; it must invalidate trust.
        p = self.root / "port-build-inputs"
        (p / "source" / "build").mkdir(parents=True)
        (p / "source" / "main.cpp").write_text("int main;", encoding="utf-8")
        d1 = port_library.port_digest(p)
        (p / "source" / "build" / "extra.cpp").write_text("int extra;", encoding="utf-8")
        self.assertNotEqual(d1, port_library.port_digest(p))
        (p / "source" / ".DS_Store").write_bytes(b"finder metadata")
        d2 = port_library.port_digest(p)
        self.assertEqual(d2, port_library.port_digest(p))

    # ---- trust ----

    def test_trust_states(self):
        src = port_library.PortSource(
            root=self.root / "ports" / "p", kind="user", kit=self.root / "port-kit",
            label="用户移植", manifest={}, digest="a" * 64,
        )
        self.assertEqual(port_library.trust_state(src), "needs_trust")
        self.assertFalse(port_library.is_trusted(src))
        port_library.remember_trust(src)
        self.assertTrue(port_library.is_trusted(src))
        self.assertEqual(port_library.trust_state(src), "trusted")

        changed = port_library.PortSource(
            root=self.root / "ports" / "p", kind="user", kit=self.root / "port-kit",
            label="用户移植", manifest={}, digest="b" * 64,
        )
        self.assertEqual(port_library.trust_state(changed), "changed")
        self.assertTrue(port_library.is_trusted(changed, trust_digest="b" * 64))
        self.assertEqual(port_library.trust_state(changed, "b" * 64), "trusted")

        builtin = port_library.PortSource(
            root=self.root / "ports" / "b", kind="builtin", kit=self.root / "port-kit",
            label="内置移植", manifest={}, digest="",
        )
        self.assertTrue(port_library.is_trusted(builtin))
        self.assertEqual(port_library.trust_state(builtin), "trusted")

        self.assertTrue(str(port_library.trusted_path()).startswith(str(self.root)))

    # ---- resolve ----

    def test_exact_beats_interface(self):
        need = self._need(iface=_iface(_IFACE_SHA, 5))
        exact = self._make_source("kit", "ExactKit", dll_sha=[_DLL_SHA], iface=_iface(_IFACE_SHA, 5))
        iface = self._make_source("user", "IfaceUser", iface=_iface(_IFACE_SHA, 5))
        r = port_library.resolve(need, [iface, exact])
        self.assertEqual(r.match.source, exact)
        self.assertEqual(r.match.tier, "exact")
        self.assertEqual(r.match.target, "red4ext/plugins/Foo/ExactKit.dylib")

    def test_interface_match(self):
        need = self._need(dll_sha="a" * 64, iface=_iface(_IFACE_SHA, 5))
        src = self._make_source("user", "IfaceUser", iface=_iface(_IFACE_SHA, 5))
        r = port_library.resolve(need, [src])
        self.assertIsNotNone(r.match)
        self.assertEqual(r.match.tier, "interface")

    def test_interface_mismatch_rejected(self):
        need = self._need(iface=_iface(_IFACE_SHA, 5))
        src = self._make_source("user", "Mismatch", dll_sha=[_DLL_SHA], iface=_iface("f" * 64, 5))
        r = port_library.resolve(need, [src])
        self.assertFalse(r.ok)
        self.assertEqual(r.reason, "no_port")
        self.assertIn("接口不一致", r.message)

    def test_exact_match_accepts_other_surface_algorithm(self):
        need = self._need(iface=_iface(_IFACE_SHA, 5))
        legacy = self._make_source(
            "builtin", "Legacy", dll_sha=[_DLL_SHA],
            iface={"algorithm": "nightcity-native-surface/v2",
                   "sha256": "e" * 64, "count": 5},
        )
        r = port_library.resolve(need, [legacy])
        self.assertTrue(r.ok)
        self.assertEqual(r.match.tier, "exact")

    def test_interface_match_requires_same_surface_algorithm(self):
        need = self._need(dll_sha="a" * 64, iface=_iface(_IFACE_SHA, 5))
        legacy = self._make_source(
            "user", "Legacy", iface={"algorithm": "nightcity-native-surface/v2",
                                      "sha256": _IFACE_SHA, "count": 5},
        )
        r = port_library.resolve(need, [legacy])
        self.assertFalse(r.ok)
        self.assertEqual(r.reason, "no_port")

    def test_unversioned_interface_is_treated_as_v2(self):
        p = self.root / "ports" / "test-plugin"
        p.mkdir(parents=True)
        raw = {"plugin": "TestPlugin", "dylib": "TestPlugin.dylib",
               "match": {"interface": {"sha256": "a" * 64, "count": 1}}}
        m = port_library.normalize_manifest(raw, p)
        self.assertEqual(m["match"]["interface"]["algorithm"],
                         "nightcity-native-surface/v2")

    def test_no_port(self):
        need = self._need()
        src = self._make_source("user", "Other")
        r = port_library.resolve(need, [src])
        self.assertFalse(r.ok)
        self.assertEqual(r.reason, "no_port")
        self.assertIn("Foo", r.message)

    def test_kind_priority_builtin_first(self):
        need = self._need()
        user = self._make_source("user", "User", dll_sha=[_DLL_SHA])
        kit = self._make_source("kit", "Kit", dll_sha=[_DLL_SHA])
        builtin = self._make_source("builtin", "Builtin", dll_sha=[_DLL_SHA])
        r = port_library.resolve(need, [user, kit, builtin])
        self.assertEqual(r.match.source, builtin)
        self.assertTrue(r.ok)
        self.assertEqual(r.reason, "matched")
        self.assertEqual(
            [c.kind for c in r.candidates], ["builtin", "kit", "user"]
        )

    def test_trust_confirmation_flow(self):
        need = self._need()
        src = self._make_source("user", "User", dll_sha=[_DLL_SHA])
        r1 = port_library.resolve(need, [src])
        self.assertFalse(r1.ok)
        self.assertEqual(r1.reason, "needs_trust")
        self.assertTrue(r1.needs_trust)
        self.assertEqual(r1.trust_digest, src.digest)
        r2 = port_library.resolve(need, [src], trust_digest=src.digest)
        self.assertTrue(r2.ok)
        self.assertEqual(r2.reason, "matched")
        self.assertTrue(r2.match.trusted)
        r3 = port_library.resolve(need, [src])
        self.assertTrue(r3.ok)

    def test_resolve_changed(self):
        need = self._need()
        src = self._make_source("user", "User", dll_sha=[_DLL_SHA])
        port_library.remember_trust(src)
        changed = port_library.PortSource(
            root=src.root, kind="user", kit=src.kit, label=src.label,
            manifest=src.manifest, digest="e" * 64,
        )
        r = port_library.resolve(need, [changed])
        self.assertFalse(r.ok)
        self.assertEqual(r.reason, "changed")

    # ---- discover_sources ----

    def test_discover_sources_kinds_and_order(self):
        up = mods.user_ports_dir()
        (up / "userport").mkdir(parents=True)
        (up / "userport" / "manifest.json").write_text(
            json.dumps({"plugin": "UserPort", "dylib": "UserPort.dylib"}), encoding="utf-8"
        )
        proot = self.root / "proj"
        (proot / "port-kit" / "ports" / "bport").mkdir(parents=True)
        (proot / "port-kit" / "ports" / "bport" / "manifest.json").write_text(
            json.dumps({"plugin": "BPort", "dylib": "BPort.dylib"}), encoding="utf-8"
        )
        sources = port_library.discover_sources(project_root=proot)
        self.assertEqual(sources[0].kind, "builtin")
        self.assertEqual(sources[0].root.name, "bport")
        kinds = {s.kind for s in sources}
        self.assertIn("user", kinds)
        self.assertTrue(all(s.error is None for s in sources))

    def test_discover_invalid_manifest_error_set(self):
        up = mods.user_ports_dir()
        (up / "badport").mkdir(parents=True)
        (up / "badport" / "manifest.json").write_text(
            '{"plugin": "../bad"}', encoding="utf-8"
        )
        sources = port_library.discover_sources(project_root=self.root / "empty")
        bad = [s for s in sources if s.root.name == "badport"]
        self.assertEqual(len(bad), 1)
        self.assertIsNotNone(bad[0].error)
        self.assertEqual(bad[0].digest, "")

    def test_discover_bad_kit(self):
        with self.assertRaises(port_library.PortError) as ctx:
            port_library.discover_sources(custom_kit=self.root / "missing-kit")
        self.assertEqual(ctx.exception.code, "bad_kit")

    def test_discover_skips_hidden_staging_and_symlink_dirs(self):
        up = mods.user_ports_dir()
        for name in (".staging-foo-abc", ".backup-foo-def", "realport"):
            folder = up / name
            folder.mkdir(parents=True)
            (folder / "manifest.json").write_text(
                json.dumps({"plugin": "RealPort" if name == "realport" else "Ghost",
                            "dylib": "RealPort.dylib" if name == "realport" else "Ghost.dylib"}),
                encoding="utf-8",
            )
        (up / "linkdir").symlink_to(up / "realport", target_is_directory=True)
        sources = port_library.discover_sources(project_root=self.root / "empty")
        self.assertEqual([s.root.name for s in sources], ["realport"])

    def test_discover_rejects_symlink_inside_port(self):
        up = mods.user_ports_dir()
        folder = up / "symport"
        (folder / "source").mkdir(parents=True)
        (folder / "source" / "main.cpp").write_text("int main;", encoding="utf-8")
        (folder / "source" / "link.cpp").symlink_to("main.cpp")
        (folder / "manifest.json").write_text(
            json.dumps({"plugin": "SymPort", "dylib": "SymPort.dylib"}), encoding="utf-8"
        )
        sources = port_library.discover_sources(project_root=self.root / "empty")
        bad = [s for s in sources if s.root.name == "symport"]
        self.assertEqual(len(bad), 1)
        self.assertIsNotNone(bad[0].error)
        self.assertIn("符号链接", bad[0].error)
        self.assertEqual(bad[0].digest, "")


if __name__ == "__main__":
    unittest.main()
