"""Cross-platform comparison controls. No DLL execution or external tools."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "evaluation"), str(ROOT / "installer")]
import differential as diff
from input_oracle import CASES, CONTEXT, MAPPING, tree, xml_value


class ComparisonTest(unittest.TestCase):
    def setUp(self):
        self.dll = json.loads((ROOT / "evaluation/holdouts.json").read_text())["plugins"][0]["dll_sha256"]
        self.trace = diff.load_trace(self.dll)

    def test_scope_and_host_identity(self):
        self.assertEqual(self.trace["host_source_sha256"],
                         sha256((ROOT / "evaluation/windows/fixture.c").read_bytes()).hexdigest())
        self.assertEqual(len(diff.SHARED), 13)
        self.assertEqual(len(diff.SUPPLEMENT), 5)
        self.assertEqual(diff.SHARED | diff.SUPPLEMENT, set(CASES))
        with self.assertRaises(ValueError):
            diff.load_trace("0" * 64)

    def test_recorded_xml_matches_contract(self):
        for name in diff.SHARED:
            with self.subTest(name=name):
                _, mapping, context = CASES[name]
                outputs = {MAPPING: xml_value(tree(mapping)), CONTEXT: xml_value(tree(context))}
                diff.compare(self.trace, name, outputs)
                outputs[MAPPING] = xml_value(tree('<mapping name="wrong"/>'))
                with self.assertRaisesRegex(ValueError, "divergence"):
                    diff.compare(self.trace, name, outputs)

    def test_missing_output_and_wrong_case(self):
        with self.assertRaises(ValueError):
            diff.compare(self.trace, "append", {})
        with self.assertRaises(ValueError):
            diff.compare(self.trace, "existing_cache", {MAPPING: (), CONTEXT: ()})

    def test_changed_input_is_not_a_match(self):
        with patch.object(diff, "initial_files", return_value={"other.xml": "<bindings/>"}):
            with self.assertRaisesRegex(ValueError, "inputs or lifecycle"):
                diff.load_trace(self.dll)

    def test_absent_or_changed_capture(self):
        with TemporaryDirectory() as temp, patch.object(diff, "TRACE", Path(temp) / "fake.json"):
            with self.assertRaisesRegex(ValueError, "Missing"):
                diff.load_trace(self.dll)
            altered = deepcopy(self.trace)
            altered["cases"]["append"]["events"][2] = "REG 0 100"
            blob = json.dumps(altered).encode()
            diff.TRACE.write_bytes(blob)
            with self.assertRaisesRegex(ValueError, "Changed"):
                diff.load_trace(self.dll)
            with patch.object(diff, "PIN", sha256(blob).hexdigest()):
                with self.assertRaisesRegex(ValueError, "lifecycle"):
                    diff.load_trace(self.dll)

    def test_audit_rejects_partial_or_modified_reports(self):
        matched = {name: deepcopy(row["outputs"]) for name, row in self.trace["cases"].items()}
        report = {"trace_sha256": diff.PIN, "matched": matched}
        diff.check_report(self.trace, report)
        matched["append"][MAPPING] = "0" * 64
        with self.assertRaisesRegex(ValueError, "mismatch"):
            diff.check_report(self.trace, report)
        matched.pop("append")
        with self.assertRaisesRegex(ValueError, "Missing"):
            diff.check_report(self.trace, report)

    def test_supplement_source_and_identity(self):
        extra = diff.load_supplement(self.dll)
        for name, expected in extra["sources"].items():
            self.assertEqual(sha256((ROOT/"evaluation/windows"/name).read_bytes()).hexdigest(), expected)
        with self.assertRaises(ValueError):
            diff.load_supplement("0"*64)
        with patch.object(diff, "SUPPLEMENT_PIN", "0"*64), self.assertRaises(ValueError):
            diff.load_supplement(self.dll)

    def test_platform_differences_are_never_matches(self):
        from input_oracle import SAMPLE, KEEP, OTHER
        trace = diff.load_supplement(self.dll)
        report = {"extra_sha256": diff.SUPPLEMENT_PIN, "extra": {}, "differences": sorted(diff.DIFFERENCES)}
        for name in sorted(diff.SUPPLEMENT):
            _, mapping, context = CASES[name]
            first = {MAPPING:xml_value(tree(mapping)), CONTEXT:xml_value(tree(context))}
            restart = []
            if name == "existing_cache":
                with self.assertRaises(ValueError):
                    diff.evaluate_extra(trace, name, first, [])
                restart = [{MAPPING:xml_value(tree(SAMPLE+KEEP)), CONTEXT:xml_value(tree(OTHER))}]
                with self.assertRaises(ValueError):
                    diff.evaluate_extra(trace, name, first, [first])
            actual = diff.evaluate_extra(trace, name, first, restart)
            report["extra"][name] = actual
            expected = [row["outputs"] for row in trace["cases"][name]["runs"]]
            self.assertEqual(actual != expected, name in {"missing_cache_directory", "peer_traversal"})
        diff.verify_extra_report(trace, report)
        report["differences"] = []
        with self.assertRaises(ValueError):
            diff.verify_extra_report(trace, report)
        report["differences"] = sorted(diff.DIFFERENCES)
        report["extra"]["existing_cache"].pop()
        with self.assertRaises(ValueError):
            diff.verify_extra_report(trace, report)
