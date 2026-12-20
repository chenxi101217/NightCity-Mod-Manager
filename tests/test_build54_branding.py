"""Build 54 guardrails: the visible app name no longer contains "AI".

Internal identifiers (bundle ID and Application Support directory) intentionally
remain stable so existing preferences, models and caches are not lost.
"""
import plistlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class VisibleAppNameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.swift = (ROOT / "app/NightCity.swift").read_text(encoding="utf-8")
        cls.plist = plistlib.loads((ROOT / "app/Info.plist").read_bytes())
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        cls.readme_zh = (ROOT / "README.zh-CN.md").read_text(encoding="utf-8")

    def test_swift_app_name(self):
        self.assertIn('private let appName = "Night City Mod Manager"', self.swift)
        self.assertNotIn("Night City Mod Manager · AI", self.swift)
        self.assertNotIn("Night City Mod Manager AI", self.swift)

    def test_bundle_display_and_name(self):
        for key in ("CFBundleDisplayName", "CFBundleName"):
            self.assertEqual(self.plist[key], "Night City Mod Manager Preview")
        self.assertNotIn(" AI", self.plist["CFBundleDisplayName"])
        self.assertNotIn(" AI", self.plist["CFBundleName"])

    def test_localized_display_names(self):
        for locale in ("en", "zh-Hans"):
            text = (ROOT / f"app/{locale}.lproj/InfoPlist.strings").read_text(encoding="utf-8")
            self.assertIn('"CFBundleDisplayName" = "Night City Mod Manager Preview";', text)
            self.assertNotIn("AI Preview", text)

    def test_build_number_is_54(self):
        self.assertEqual(self.plist["CFBundleVersion"], "54")
        dll_export = (ROOT / "installer/dll_export.py").read_text(encoding="utf-8")
        self.assertIn('BUILD = "3.0.0-rc.6-b54"', dll_export)
        self.assertIn("Build 54", self.readme)
        self.assertIn("构建 54", self.readme_zh)

    def test_packaging_uses_new_bundle_name(self):
        for rel in ("app/build.sh", "scripts/package_release.sh", "scripts/test_isolated.sh"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("Night City Mod Manager Preview.app", text, rel)
            self.assertNotIn("Night City Mod Manager AI Preview.app", text, rel)

    def test_docs_use_new_app_name(self):
        for rel in ("README.md", "README.zh-CN.md", "docs/RELEASE.md",
                    "docs/LOCAL_AI.md", "evaluation/README.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("Night City Mod Manager AI Preview.app", text, rel)
            self.assertNotIn("Night City Mod Manager · AI", text, rel)

    def test_internal_identifiers_unchanged(self):
        # Changing these would make existing preferences, caches and ports disappear.
        self.assertEqual(self.plist["CFBundleIdentifier"],
                         "io.github.cp2077-mac-mod-manager.nightcity.aipreview.rc6")
        for rel in ("installer/cp2077_mods.py", "installer/local_port.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("Night City Mod Manager AI", text, rel)


if __name__ == "__main__":
    unittest.main()
