"""Generic evidence regression checks. No holdout, GPU or game is required."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"installer"))
from native_evidence import registration, unlink_evidence, ordering_evidence
from behavior_project import group_match, quote, project


class EvidenceTest(unittest.TestCase):
    def test_call_context_and_wrong_state(self):
        # Exercise a different register allocation, event phase and stack layout.
        image = Mock(base=0)
        image.entries = {"Main":1}
        image.base = 0
        image.follow.side_effect = lambda x:x
        image.literals.return_value = {}
        rows = dict(enumerate((
            "mov r12, r8", "mov rdi, rcx", "sub rsp, 0x70", "xor ebx, ebx",
            "lea r10, [rip + 0x10] # 0x200", "mov qword ptr [rsp + 0x20], rbx",
            "mov qword ptr [rsp + 0x28], r10", "mov qword ptr [rsp + 0x30], rbx",
            "lea r8, [rsp + 0x20]", "mov rax, qword ptr [r12 + 0x18]", "mov edx, 0x2",
            "mov rcx, rdi", "mov r9, qword ptr [rax]", "call r9", "ret"),1))
        image.function.side_effect = lambda start: rows if start==1 else {}
        calls,_ = registration(image)
        self.assertEqual([(c["state"],c["event"]) for c in calls],[("Running","OnUpdate")])
        rows[10] = "mov rax, qword ptr [r12 + 0x10]"
        self.assertEqual(registration(image)[0],[])

    def test_reciprocal_writes_must_clear_both_links(self):
        lines = ["mov rdx, qword ptr [rcx + 0x10]", "mov r8, qword ptr [rcx + 0x20]",
                 "mov qword ptr [r8 + 0x10], rdx", "mov qword ptr [rdx + 0x20], r8",
                 "xor eax, eax","mov qword ptr [rcx + 0x10], rax","mov qword ptr [rcx + 0x20], rax"]
        self.assertTrue(unlink_evidence(dict(enumerate(lines))))
        self.assertFalse(unlink_evidence(dict(enumerate(lines[:-1]))))

    def test_no_guess_from_ambiguous_names(self):
        self.assertEqual(group_match(["option"],["a.xml","userOptions.xml"]),"userOptions.xml")
        self.assertIsNone(group_match(["option"],["oldOptions.xml","newOptions.xml"]))
        self.assertIsNone(group_match(["item"],["unknown.xml"]))

    def test_no_arbitrary_literals(self):
        for raw in ["../x","/absolute","x//y","./script","data\nbad",'a"b','x\\evil',"a/../b"]:
            with self.assertRaises(ValueError):
                quote(raw)

    def test_no_registration_no_project(self):
        with self.assertRaises(ValueError):
            project({"hypotheses":[],"evidence":{"registration_candidates":[]}},None)

    def test_no_ordering_from_strings_alone(self):
        event = {"target":"0x50","strings":{"0x1":".json","0x3":"dynamic data"},
                 "constant_groups":{"a":{"referenced_by":["0x70"]}}}
        image = Mock()
        image.function.return_value = {}
        self.assertIsNone(ordering_evidence(image,event))

    def test_order_requires_a_unique_worker_and_allows_either_sequence(self):
        image = Mock()
        image.base = 0
        image.follow.side_effect = lambda addr: addr
        image.function.return_value = {2: "call 0x70", 5: "call 0x70"}
        event = {"target": "0x50", "strings": {"0x1": "dynamic data", "0x4": ".json"},
                 "constant_groups": {"a": {"referenced_by": ["0x70", "0x80"]}}}
        self.assertEqual(ordering_evidence(image, event)["first"], "dynamic")
        event["strings"] = {"0x1": ".json", "0x4": "dynamic data"}
        self.assertEqual(ordering_evidence(image, event)["first"], "directory")
        image.function.return_value.update({3: "call 0x80", 6: "call 0x80"})
        self.assertIsNone(ordering_evidence(image, event))
