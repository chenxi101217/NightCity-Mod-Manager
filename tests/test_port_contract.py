"""Unit tests for the REDscript native-surface parser (installer/port_contract.py)."""
import hashlib
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

import os
os.environ.setdefault("NIGHTCITY_LANG", "zh")

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "installer"))

import port_contract  # noqa: E402



class NormalizeTest(unittest.TestCase):
    def test_bom_and_newlines(self):
        text = "\ufeffpublic\r\nnative\rfunc Foo() -> Void;"
        self.assertEqual(
            port_contract.normalize_redscript(text),
            "public native func Foo() -> Void;",
        )

    def test_comments_removed(self):
        text = "a // line comment\nb /* block\ncomment */ c"
        self.assertEqual(port_contract.normalize_redscript(text), "a b c")

    def test_whitespace_collapsed(self):
        text = "a   \t\n  b\n\n c"
        self.assertEqual(port_contract.normalize_redscript(text), "a b c")

    def test_strings_preserved(self):
        text = 'x = "a//b" + "c/*d" /* real */'
        norm = port_contract.normalize_redscript(text)
        self.assertIn('"a//b"', norm)
        self.assertIn('"c/*d"', norm)
        self.assertNotIn("real", norm)

    def test_escaped_quotes_preserved(self):
        text = r'"say \"hi\" now"'
        self.assertEqual(port_contract.normalize_redscript(text), r'"say \"hi\" now"')

    def test_unterminated_string_raises(self):
        with self.assertRaises(port_contract.ContractError):
            port_contract.normalize_redscript('"unterminated')

    def test_unterminated_block_comment_raises(self):
        with self.assertRaises(port_contract.ContractError):
            port_contract.normalize_redscript("/* never closed")


class CollectSurfaceTest(unittest.TestCase):
    def test_native_func(self):
        recs = port_contract.collect_surface(
            "public native func LoadSavedData(type: CName) -> ref<IScriptable>;"
        )
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["kind"], "func")
        self.assertEqual(recs[0]["scope"], "")
        self.assertEqual(recs[0]["name"], "LoadSavedData")
        self.assertEqual(
            recs[0]["decl"], "func LoadSavedData(type: CName) -> ref<IScriptable>"
        )

    def test_modifier_order(self):
        text = (
            "cb native public func A() -> Void;\n"
            "private final static native func B() -> Int32;"
        )
        recs = port_contract.collect_surface(text)
        self.assertEqual({r["name"] for r in recs}, {"A", "B"})
        for r in recs:
            self.assertTrue(r["decl"].startswith("func "))

    def test_multiline_declaration(self):
        text = (
            "public native func Multi(\n"
            "    a: Int32,\n"
            "    b: String\n"
            ") -> Bool;"
        )
        recs = port_contract.collect_surface(text)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["decl"], "func Multi(a: Int32, b: String) -> Bool")

    def test_comments_and_strings_ignored(self):
        text = (
            "public native func Real() -> Void;\n"
            "// public native func InComment() -> Void;\n"
            "/*\npublic native func InBlock() -> Void;\n*/\n"
            'public native func Emit() -> Void; // trailing "public native func X() -> Void;"'
        )
        recs = port_contract.collect_surface(text)
        self.assertEqual([r["name"] for r in recs], ["Real", "Emit"])

    def test_non_native_members_ignored(self):
        text = (
            "public static func Helper() -> Int32 {\n"
            "  let self: Int32 = 1;\n"
            "  return self;\n"
            "}\n"
            "public native func Real() -> Void;"
        )
        recs = port_contract.collect_surface(text)
        self.assertEqual([r["name"] for r in recs], ["Real"])

    def test_native_type_and_members(self):
        text = (
            "public native struct SrvCallback {\n"
            "  public native let target: wref<IScriptable>;\n"
            "  public native let function: CName;\n"
            "}\n"
            "public native class SrvResponse {\n"
            "  public native func GetText() -> String;\n"
            "  public native let CelkovyPocetZhlednuti: Int32;\n"
            "}"
        )
        recs = port_contract.collect_surface(text)
        by_scope = {}
        for r in recs:
            by_scope.setdefault(r["scope"], []).append((r["kind"], r["name"], r["decl"]))
        self.assertEqual(by_scope[""][0], ("type", "SrvCallback", "struct SrvCallback"))
        self.assertEqual(by_scope[""][1], ("type", "SrvResponse", "class SrvResponse"))
        self.assertIn(
            ("let", "target", "SrvCallback.let target: wref<IScriptable>"),
            by_scope["SrvCallback"],
        )
        self.assertIn(
            ("func", "GetText", "SrvResponse.func GetText() -> String"),
            by_scope["SrvResponse"],
        )

    def test_duplicate_conflict_raises(self):
        text = (
            "public native func Foo() -> Int32;\n"
            "public native func Foo() -> String;"
        )
        with self.assertRaises(port_contract.ContractError):
            port_contract.collect_surface(text)

    def test_identical_duplicate_allowed(self):
        text = (
            "public native func Foo() -> Int32;\n"
            "public native func Foo() -> Int32;"
        )
        recs = port_contract.collect_surface(text)
        self.assertEqual(len(recs), 2)
        self.assertEqual(port_contract.summarize_surface(recs)["count"], 1)

    def test_oversized_raises(self):
        big = "x" * (8 * 1024 * 1024 + 1)
        with self.assertRaises(port_contract.ContractError):
            port_contract.collect_surface(big)

    def test_unclosed_block_raises(self):
        text = "public native struct X {\npublic native let a: Int32;"
        with self.assertRaises(port_contract.ContractError):
            port_contract.collect_surface(text)


class RealWorldSyntaxTest(unittest.TestCase):
    """Syntax seen in ArchiveXL, TweakXL and Codeware REDscript sources."""

    def test_members_without_semicolons(self):
        text = (
            "public native class A {\n"
            "  public native func Foo() -> Void\n"
            "  public native let x: Int32\n"
            "  public native func Bar() -> String\n"
            "}"
        )
        recs = port_contract.collect_surface(text)
        self.assertEqual(
            [(r["kind"], r["scope"], r["name"]) for r in recs],
            [("type", "", "A"), ("func", "A", "Foo"),
             ("let", "A", "x"), ("func", "A", "Bar")],
        )
        self.assertEqual(recs[1]["decl"], "A.func Foo() -> Void")
        self.assertEqual(recs[2]["decl"], "A.let x: Int32")

    def test_bodyless_and_expression_bodied_functions(self):
        text = (
            "public static func A() -> Void\n"
            "public static func B() -> Bool = true\n"
            "public abstract class Helper {\n"
            "  public abstract func Apply() -> Void\n"
            "  public func Ok() -> Bool = true\n"
            "}\n"
            "public native func After() -> Void;"
        )
        self.assertEqual(
            [r["name"] for r in port_contract.collect_surface(text)], ["After"]
        )

    def test_add_field_and_add_method_scope(self):
        text = (
            "public native class Target { public native let x: Int32; }\n"
            "@addField(Target)\npublic native let y: Int32\n"
            "@addMethod(Target)\npublic native func Ext() -> Void\n"
        )
        recs = port_contract.collect_surface(text)
        by_scope = {}
        for r in recs:
            by_scope.setdefault(r["scope"], []).append((r["kind"], r["name"]))
        self.assertIn(("let", "y"), by_scope["Target"])
        self.assertIn(("func", "Ext"), by_scope["Target"])
        self.assertNotIn(("let", "y"), by_scope[""])

    def test_importonly_type_has_native_surface(self):
        text = (
            "public importonly class A {\n"
            "  public native let x: Int32;\n"
            "  public final static native func Make() -> Void\n"
            "}"
        )
        recs = port_contract.collect_surface(text)
        self.assertEqual(
            [(r["kind"], r["scope"], r["name"]) for r in recs],
            [("type", "", "A"), ("let", "A", "x"), ("func", "A", "Make")],
        )
        self.assertEqual(recs[2]["decl"], "A.func Make() -> Void")

    def test_keyword_named_local_does_not_swallow_declarations(self):
        text = (
            "public native func IsDefined(value: Variant) -> Bool;\n"
            "public static func Check(value: Variant) -> Bool {\n"
            "  let func = value.GetClassOf();\n"
            "  return IsDefined(func);\n"
            "}\n"
            "public native func After() -> Void;"
        )
        self.assertEqual(
            [r["name"] for r in port_contract.collect_surface(text)],
            ["IsDefined", "After"],
        )

    def test_annotation_scope_survives_other_annotations_and_matches_declaration_kind(self):
        text = (
            "@addField(Target) @if(ModuleExists(\"X\")) native let y: Int32;\n"
            "@addField(Target) native func F();\n"
            "@addMethod(Target) native class A { public native func C(); }\n"
        )
        recs = port_contract.collect_surface(text)
        self.assertIn(
            ("let", "Target", "y"),
            [(r["kind"], r["scope"], r["name"]) for r in recs],
        )
        self.assertIn(
            ("func", "", "F"),
            [(r["kind"], r["scope"], r["name"]) for r in recs],
        )
        self.assertIn(
            ("type", "", "A"),
            [(r["kind"], r["scope"], r["name"]) for r in recs],
        )
        self.assertIn(
            ("func", "A", "C"),
            [(r["kind"], r["scope"], r["name"]) for r in recs],
        )

    def test_keyword_named_locals_in_anonymous_block_are_skipped_by_shape(self):
        text = (
            "func Test(){ let func = something; let t = IsDefined(func as Item); }\n"
            "native func X();"
        )
        self.assertEqual(
            [r["name"] for r in port_contract.collect_surface(text)], ["X"]
        )

    def test_expression_body_does_not_swallow_following_declaration(self):
        text = "func Get(func: Int32) -> Int32 = func\nnative func Next() -> Int32;"
        self.assertEqual(
            [r["name"] for r in port_contract.collect_surface(text)], ["Next"]
        )

    def test_incomplete_types_after_arrow_or_colon_raise(self):
        for text in (
            "public native func F() ->",
            "public native func F() -> ref<Item",
            "public native let x:",
            "public native let x: ref<Item",
        ):
            with self.subTest(text=text):
                with self.assertRaises(port_contract.ContractError):
                    port_contract.collect_surface(text)

    def test_unclosed_annotation_raises(self):
        with self.assertRaises(port_contract.ContractError):
            port_contract.collect_surface("@a(" * 4000)

    def test_repeated_modifiers_terminate_linearly(self):
        start = time.monotonic()
        self.assertEqual(port_contract.collect_surface("native " * 4000 + "func"), [])
        self.assertLess(time.monotonic() - start, 2.0)


class SummarizeTest(unittest.TestCase):
    def test_empty(self):
        s = port_contract.summarize_surface([])
        self.assertEqual(s["count"], 0)
        self.assertEqual(s["sha256"], hashlib.sha256(b"").hexdigest())

    def test_dedup_and_determinism(self):
        recs = [
            {"kind": "func", "scope": "", "name": "A", "decl": "func A() -> Void"},
            {"kind": "func", "scope": "", "name": "B", "decl": "func B() -> Void"},
            {"kind": "func", "scope": "", "name": "A", "decl": "func A() -> Void"},
        ]
        s1 = port_contract.summarize_surface(recs)
        self.assertEqual(s1["count"], 2)
        s2 = port_contract.summarize_surface(list(reversed(recs)))
        self.assertEqual(s1["sha256"], s2["sha256"])

    def test_interface_summary_multi_file(self):
        reds = {
            "A.reds": "public native func A() -> Void;",
            "B.reds": "public native func B() -> Void;",
        }
        s = port_contract.interface_summary(reds)
        self.assertEqual(s["count"], 2)
        self.assertEqual(s["algorithm"], port_contract.SURFACE_ALGORITHM)

    def test_interface_summary_conflict(self):
        reds = {
            "A.reds": "public native func F() -> Int32;",
            "B.reds": "public native func F() -> String;",
        }
        with self.assertRaises(port_contract.ContractError):
            port_contract.interface_summary(reds)


class SurfaceFromZipTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_plugin_scoped_only(self):
        zpath = self.root / "s.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("red4ext/plugins/Foo/Scripts/A.reds", "public native func Foo() -> Void;")
            z.writestr("red4ext/plugins/Bar/Scripts/B.reds", "public native func Bar() -> Void;")
            z.writestr("archive/pc/mod/X.reds", "public native func X() -> Void;")
        s = port_contract.surface_from_zip(zpath, "Foo")
        self.assertEqual(s["count"], 1)

    def test_no_reds(self):
        zpath = self.root / "s.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("red4ext/plugins/Foo/Foo.dll", b"\x00\x01")
        s = port_contract.surface_from_zip(zpath, "Foo")
        self.assertEqual(s["count"], 0)
        self.assertEqual(s["sha256"], hashlib.sha256(b"").hexdigest())

    def test_traversal_rejected(self):
        zpath = self.root / "s.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("../evil.reds", "public native func Evil() -> Void;")
        with self.assertRaises(port_contract.ContractError):
            port_contract.surface_from_zip(zpath, "Foo")


if __name__ == "__main__":
    unittest.main()
