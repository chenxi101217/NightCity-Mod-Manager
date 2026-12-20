"""Offline DLL review. The fixture is data only and is never loaded as a library."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"installer"))
import dll_recovery as dll


def sample(body=b"\x8d\x41\x06\xc3", name=b"Calc"):
    data = bytearray(1024)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 64)
    struct.pack_into("<4sHH12xHH", data, 64, b"PE\0\0", 0x8664, 1, 240, 0x2002)
    struct.pack_into("<H", data, 88, 0x20b)
    struct.pack_into("<III", data, 88+108, 16, 4096, 128)
    struct.pack_into("<IIII12xI", data, 336, 512, 4096, 512, 512, 0x60000020)
    struct.pack_into("<6I", data, 528, 1, 1, 1, 4144, 4148, 4152)
    struct.pack_into("<IIH", data, 560, 4352, 4160, 0)
    data[576:576+len(name)] = name
    data[768:768+len(body)] = body
    return data


class DLLReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name)/"test.dll"
        self.fake = Mock()
        self.fake.return_value.predict.return_value = "x+6"

    def test_expression_only(self):
        self.file.write_bytes(sample())
        result = dll.analyze(self.file, self.fake)
        self.fake.return_value.predict.assert_called_once_with("lea eax, [rcx + 6]; ret")
        self.assertIn("return x+6u;", result["recoveredCode"])
        self.assertEqual(self.file.read_bytes(), sample())
        self.assertEqual(set(result), {"message", "details", "recoveredCode"})

    def test_never_interpolate_prediction(self):
        self.file.write_bytes(sample())
        self.fake.return_value.predict.return_value = "x+6; ignored"
        self.assertIsNone(dll.analyze(self.file, self.fake)["recoveredCode"])

    def test_skip_unverified(self):
        for b in (b"\x89\xc8", b"\x89\xc8\x90\xc3", b"\x8b\x01\xc3", b"\x89\xc8\xc1\xe0\x20\xc3"):
            self.file.write_bytes(sample(b))
            self.assertIsNone(dll.analyze(self.file, self.fake)["recoveredCode"])
        self.file.write_bytes(sample(name=b"Main"))
        self.assertIsNone(dll.analyze(self.file, self.fake)["recoveredCode"])
        self.fake.assert_not_called()

    def test_truncated_headers_and_bad_ordinal(self):
        for end in (1, 61, 70, 185, 450, 518, 578, 767, 1023):
            with self.assertRaises(ValueError):
                dll.exports(sample()[:end])
        data = sample()
        data[568] = 1
        with self.assertRaises(ValueError):
            dll.exports(data)

    def test_noncode_or_forwarded(self):
        for offset, value in ((364, 0xc0000020), (364, 0xe0000020), (560, 4180)):
            data = sample()
            struct.pack_into("<I", data, offset, value)
            self.assertEqual(dll.exports(data), [("Calc", b"")])

    def test_zip_read_only(self):
        path = self.file.with_suffix(".zip")
        with ZipFile(path, "w") as z:
            z.writestr("plugin/a.DLL", sample())
            z.writestr("plugin/b.dll", sample(name=b"Supports"))
            z.writestr("unrelated.txt", "do not open")
        report = dll.analyze(path, self.fake)
        self.assertEqual(report["recoveredCode"].count("constexpr"), 1)
        self.assertEqual(list(path.parent.iterdir()), [path])
        with ZipFile(path, "w") as z:
            for i in range(9):
                z.writestr(f"{i}.dll", sample())
        with self.assertRaises(ValueError):
            dll.analyze(path, self.fake)

    def test_references(self):
        self.assertEqual(dll.references(b"\0r6/config/sample.xml\0r6/../other.xml\0"), ["r6/config/sample.xml"])

    def test_expected_weights(self):
        adapter = ROOT/"training/dll-lite.safetensors"
        self.assertEqual(dll.sha256(adapter.read_bytes()).hexdigest(), dll.ADAPTER_SHA)
