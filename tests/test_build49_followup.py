"""Build 49 follow-up: real-mod verification fixes.

* REDscript native declarations may carry ``static`` / ``abstract`` modifiers.
  The overview parser already counted them, but the parser used for AI
  eligibility required the literal prefix ``public native``.  That made
  ArchiveXL report six declarations in the overview and "no declarations" in
  the AI offer.  Both parsers must agree.
* ``bin/x64/LICENSE`` has no extension; the runtime-component error used to
  interpolate an empty extension.
"""
import sys
import os
os.environ["NIGHTCITY_LANG"] = "zh"  # assertions below use the Chinese UI strings
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))

import cp2077_mods as mods  # noqa: E402
import mod_export  # noqa: E402


ARCHIVEXL_REDS = """
module ArchiveXL
public abstract native class ArchiveXL {
    public static native func GetBodyType(puppet: wref<GameObject>) -> CName
    public static native func EnableGarmentOffsets()
    public static native func DisableGarmentOffsets()
    public static native func Require(version: String) -> Bool
    public static native func Version() -> String
}
"""


class NativeModifierParserTest(unittest.TestCase):
    def test_static_and_abstract_native_declarations_are_parsed(self):
        surface = mods.parse_native_surface(ARCHIVEXL_REDS, "ArchiveXL.Global.reds")
        self.assertEqual([(e["kind"], e["name"]) for e in surface], [
            ("class", "ArchiveXL"),
            ("func", "GetBodyType"),
            ("func", "EnableGarmentOffsets"),
            ("func", "DisableGarmentOffsets"),
            ("func", "Require"),
            ("func", "Version"),
        ])
        self.assertEqual(surface[1]["decl"],
                         "public static native func GetBodyType(puppet: wref<GameObject>) -> CName")

    def test_non_native_and_plain_declarations_are_not_counted(self):
        text = "\n".join([
            "public static func NotNative() -> Void",
            "public class Plain {}",
            "public native let value: Int32;",
        ])
        surface = mods.parse_native_surface(text, "x.reds")
        self.assertEqual([(e["kind"], e["name"]) for e in surface], [("let", "value")])


class ArchiveXLEligibilityTest(unittest.TestCase):
    def test_archivexl_shaped_zip_is_offered_with_all_six_declarations(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "archivexl-shaped.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("red4ext/plugins/ArchiveXL/ArchiveXL.dll", b"MZ-fake-windows-dll")
                z.writestr("red4ext/plugins/ArchiveXL/Scripts/ArchiveXL.Global.reds", ARCHIVEXL_REDS)
            offer = mod_export.auto_port_offer(path, 1)
            expected_sha = mods.digest(path)
        self.assertEqual(offer,
                         {"eligible": True, "plugin": "ArchiveXL",
                          "dll": "ArchiveXL.dll", "interfaces": 6,
                          "zipSha256": expected_sha,
                          "dlls": [{"plugin": "ArchiveXL", "dll": "ArchiveXL.dll", "interfaces": 6}]})

    def test_overview_and_offer_count_identical_declarations(self):
        # Both sides must see the same declarations; earlier ArchiveXL gave 6 vs 0.
        self.assertEqual(len(mods.parse_native_surface(ARCHIVEXL_REDS, "x.reds")), 6)


class RuntimeComponentMessageTest(unittest.TestCase):
    def test_bin_x64_file_without_extension_names_the_component(self):
        with self.assertRaises(mods.ModError) as caught:
            mod_export.layout(["bin", "x64", "LICENSE"])
        message = str(caught.exception)
        self.assertIn("不能迁移的运行时组件", message)
        self.assertIn("bin/x64/LICENSE", message)
        self.assertNotIn("组件 。", message)

    def test_bin_x64_file_with_extension_still_reports_extension(self):
        with self.assertRaises(mods.ModError) as caught:
            mod_export.layout(["bin", "x64", "red4ext.dll"])
        self.assertIn(".dll", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
