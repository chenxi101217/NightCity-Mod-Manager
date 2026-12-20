"""Use the Windows compiler backend on original, side-effect-free functions."""
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
from dll_prompt import SYSTEM

LLVM = Path(os.getenv("LLVM_BIN", "/opt/homebrew/opt/llvm@21/bin"))
WORK = ROOT / ".local-ai/training/dll"
DATA = WORK / "data"


def compile_cases(label, formulas, flags="-O2"):
    WORK.mkdir(parents=True, exist_ok=True)
    c, obj = WORK / (label + ".c"), WORK / (label + ".obj")
    c.write_text("".join(f"__declspec(dllexport) unsigned Sample{i:04d}(unsigned x,unsigned y) "
                         f"{{return {formula};}}\n" for i, formula in enumerate(formulas)))
    subprocess.run([LLVM / "clang", "--target=x86_64-pc-windows-msvc", flags, "-c", c, "-o", obj], check=True)
    listing = subprocess.check_output([LLVM / "llvm-objdump", "-d", "--x86-asm-syntax=intel",
                                      "--no-print-imm-hex", "--no-show-raw-insn", obj], text=True)
    pairs = []
    for number, tail in re.findall(r"<Sample(\d+)>:\n(.*?)(?=\n\n|\Z)", listing, re.S):
        ops = []
        for row in tail.splitlines():
            if ":" not in row:
                continue
            op = " ".join(row.split(":", 1)[1].split())
            ops.append(op)
            if op == "ret":
                break
        assert ops[-1] == "ret", ops
        pairs.append(("; ".join(ops), formulas[int(number)]))
    assert len(pairs) == len(formulas)
    return pairs


def generate():
    DATA.mkdir(parents=True, exist_ok=True)
    formulas = []
    for n in range(11, 127):
        formulas.extend([f"x+{n}", f"x-{n}", f"x^{n}", f"x|{n}", f"x&{n}", str(n),
                         f"x*4+{n}", f"x*{n}", f"(x+{n})^{n+1}"])
    formulas += [f"x{op}{n}" for op in ("<<", ">>") for n in range(4, 32)]
    formulas += ["x", "y", "~x", "-x", "x+y", "x-y", "x*y", "x^y", "x|y", "x&y"]
    compiled = dict(compile_cases("train", formulas))
    for n in range(10, 226, 4):
        compiled[f"mov eax, dword ptr [rcx + {n}]; ret"] = "BLOCK"
        compiled[f"call {n}; ret"] = "BLOCK"
    rows = list(compiled.items())
    random.Random(335).shuffle(rows)
    train, valid = rows[80:], rows[:80]
    for label, pairs in [("train", train), ("valid", valid)]:
        samples = [{"messages": [{"role":"system","content":SYSTEM}, {"role":"user","content":x},
                                 {"role":"assistant","content":y}]} for x, y in pairs]
        (DATA / (label + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in samples))
        print(label, len(samples))
    print("First examples", train[:3])


if __name__ == "__main__":
    generate()
