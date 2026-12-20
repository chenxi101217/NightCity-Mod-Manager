"""The test host must not accept arbitrary source paths or stale output."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"evaluation"),str(ROOT/"installer")]
import target_check


class LocalFallbackTest(unittest.TestCase):
    def test_generic_pair_uses_only_validated_filenames(self):
        src="r6/config/layout.xml"
        dest="red4ext/plugins/Example_2/layout.xml"
        xml={"layout.xml":b"example"}
        self.assertEqual(target_check.resolve_fallback([src,dest],xml),("layout.xml",dest))
        for paths in ([dest,src], [src,dest,dest], [src,dest,"red4ext/plugins/Other/layout.xml"],
                      [src,src,dest], [src,dest.replace("Example_2","..")],
                      [src,"/"+dest], [src,dest.replace("layout","other")],
                      [src,dest.replace("Example_2","Extra/depth")]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                target_check.resolve_fallback(paths,xml)

    def test_stale_output_cannot_pass_as_success(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            primary=root/"a.xml"
            backup=root/"b.xml"
            for p in (primary,backup):
                p.write_bytes(b"<bindings/>")
            for rel in target_check.runtime_cache.CACHE_PATHS:
                path=root/rel
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b"stale")
            with patch.object(target_check,"invoke"), self.assertRaises(ValueError):
                target_check.probe_fallback(root,None,None,primary,backup,b"<bindings/>")
            self.assertEqual(backup.read_bytes(),primary.read_bytes())
