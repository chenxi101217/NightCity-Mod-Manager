"""Localization regressions: every user-visible string must have an English counterpart."""
import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CJK = re.compile(r"[\u4e00-\u9fff]")
PLACEHOLDER = re.compile(r"\{[^}]+\}")


def python_templates():
    templates = {}
    for file in ("installer/mod_library.py", "installer/cp2077_mods.py", "installer/mod_export.py", "installer/ai_port.py", "installer/local_port.py", "installer/dll_recovery.py", "installer/dll_trial.py", "installer/runtime_cache.py", "app/bridge.py"):
        tree = ast.parse((ROOT / file).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "tr"):
                continue
            for arg in node.args[:1]:
                candidates = []
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    candidates = [arg.value]
                elif isinstance(arg, ast.IfExp):
                    candidates = [branch.value for branch in (arg.body, arg.orelse)
                                  if isinstance(branch, ast.Constant) and isinstance(branch.value, str)]
                for template in candidates:
                    templates.setdefault(template, file + ":" + str(node.lineno))
    return templates


class PythonCatalogTest(unittest.TestCase):
    def test_every_template_has_english(self):
        catalog = json.loads((ROOT / "installer/messages.en.json").read_text(encoding="utf-8"))
        missing = sorted(t for t in python_templates() if t not in catalog)
        self.assertEqual(missing, [], f"{len(missing)} templates lack an English translation")

    def test_translation_quality(self):
        catalog = json.loads((ROOT / "installer/messages.en.json").read_text(encoding="utf-8"))
        for chinese, english in catalog.items():
            self.assertIsInstance(english, str)
            self.assertTrue(english.strip(), chinese)
            self.assertIsNone(CJK.search(english), chinese)
            self.assertEqual(set(PLACEHOLDER.findall(chinese)), set(PLACEHOLDER.findall(english)),
                             f"placeholder mismatch: {chinese}")


class SwiftCatalogTest(unittest.TestCase):
    def swift_source(self):
        return (ROOT / "app/NightCity.swift").read_text(encoding="utf-8")

    def test_bilingual_pairs(self):
        source = self.swift_source()
        pairs = re.findall(
            r'tr\(\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+),\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)\)',
            source)
        self.assertGreater(len(pairs), 150)
        for chinese_part, english_part in pairs:
            english = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', english_part))
            self.assertTrue(english.strip(), chinese_part)
            self.assertIsNone(CJK.search(english), chinese_part)

    def test_fullwidth_separators_not_leaked(self):
        source = self.swift_source()
        self.assertNotIn('.joined(separator: "、")', source)
        self.assertNotIn('.joined(separator: "；")', source)


class BundleStringsTest(unittest.TestCase):
    def test_infoplist_strings_cover_both_languages(self):
        en = (ROOT / "app/en.lproj/InfoPlist.strings").read_text(encoding="utf-8")
        zh = (ROOT / "app/zh-Hans.lproj/InfoPlist.strings").read_text(encoding="utf-8")
        pattern = re.compile(r'"([^"]+)"\s*=\s*"([^"]*)";')
        en_keys = {key for key, _ in pattern.findall(en)}
        zh_keys = {key for key, _ in pattern.findall(zh)}
        self.assertEqual(en_keys, zh_keys)
        self.assertIn("NSDesktopFolderUsageDescription", en_keys)

    def test_usage_descriptions_present_in_plist(self):
        plist = (ROOT / "app/Info.plist").read_text(encoding="utf-8")
        self.assertIn("NSDesktopFolderUsageDescription", plist)
        self.assertIn("NSDocumentsFolderUsageDescription", plist)
        self.assertIn("NSDownloadsFolderUsageDescription", plist)


if __name__ == "__main__":
    unittest.main()
