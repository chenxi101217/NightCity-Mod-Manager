"""Generalization and refusal cases for compiler-derived control flow."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"installer"))
from lifecycle import recover, render, grouped, control


class StateTest(unittest.TestCase):
    def setUp(self):
        self.image=Mock(base=0,mutable_regions=[(0x900,0x950)])
        self.image.follow.side_effect=lambda addr:addr
        self.events=[dict(call="0x60",target="0x100",state="Initialization",event="OnEnter"),
                     dict(call="0x60",target="0x200",state="Initialization",event="OnUpdate")]
        self.bodies={
            0x100:{0x100:"call 0x880",0x105:"mov dword ptr [rip + 0x800], 0x0 # 0x910",
                   0x10f:"mov al, 0x1",0x111:"ret"},
            0x200:{0x200:"mov r9d, dword ptr [rip + 0x709] # 0x910",0x207:"cmp r9d, 0x7",
                   0x20b:"jae 0x218",0x20d:"call 0x880",0x212:"inc dword ptr [rip + 0x6f8] # 0x910",
                   0x218:"xor eax, eax",0x21a:"ret"}}
        self.image.function.side_effect=self.bodies.__getitem__

    def extract(self):
        return recover(self.image,self.events)

    def test_distinct_limit_and_single_registration(self):
        spec=self.extract()
        self.assertEqual(spec["registrations"],[{"stage":1,"callbacks":[0,1,-1]}])
        self.assertEqual(spec["returns"],[True,False])
        self.assertIn("Counter{0,1,7}",render(spec))
        self.assertFalse(spec["complete"])

    def test_inconsistent_branch_increment_target_and_return(self):
        for site,insn in [(0x207,"cmp r9d, 0x0"),(0x207,"cmp r9d, 0x1001"),
                          (0x20b,"jae 0x212"),(0x20b,"jae 0x200"),(0x20b,"jae 0x777"),
                          (0x212,"inc dword ptr [rip + 0x70c] # 0x924"),
                          (0x20d,"call 0x888"),(0x218,"mov al, cl")]:
            with self.subTest(insn=insn):
                original=self.bodies[0x200][site]
                self.bodies[0x200][site]=insn
                self.assertIsNone(self.extract())
                self.bodies[0x200][site]=original

    def test_reset_must_dominate_return(self):
        self.bodies[0x100]={0x100:"jne 0x10f",0x102:"call 0x880",
                            0x107:"mov dword ptr [rip + 0x800], 0x0 # 0x910",
                            0x10f:"mov al, 0x1",0x111:"ret"}
        self.assertIsNone(self.extract())

    def test_writable_data_only(self):
        for regions in ([],[(0x90f,0x913)],[(0x900,0x920),(0x900,0x940)]):
            self.image.mutable_regions=regions
            self.assertIsNone(self.extract())

    def test_duplicated_registration_phase(self):
        with self.assertRaises(ValueError):
            grouped(self.events+[self.events[0]])

    def test_codegen_rejects_text_unknown_or_alias(self):
        original=self.extract()
        for value in ("7};",8.0,True,0,65536):
            spec=deepcopy(original)
            spec["counters"][0]["limit"]=value
            with self.assertRaises(ValueError):
                render(spec)
        for slots in [[0,0,-1],[0,2,-1],[-1,-1,-1]]:
            spec=deepcopy(original)
            spec["registrations"][0]["callbacks"]=slots
            with self.assertRaises(ValueError):
                render(spec)
        original["returns"][1]=None
        with self.assertRaises(ValueError):
            render(original)

    def test_unresolved_jump_has_no_guaranteed_effect(self):
        self.assertIsNone(control(self.image,{1:"jmp rax",2:"ret"}))
