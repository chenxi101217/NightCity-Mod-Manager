"""Evaluate held-out x64 exports. Compile only our own fixtures and checked expressions."""
import json
import os
from pathlib import Path
import subprocess
import sys

from dll_examples import ROOT, WORK, DATA, compile_cases
from dll_recovery import decode, exports, render, load_model, SYSTEM
import local_port
from port_model import Decoder


def main():
    formulas = []
    for n in (3, 6, 8, 10, 127, 137, 219, 301):
        formulas.extend([f"x+{n}", f"x-{n}", f"x^{n}", f"x&{n}", f"x|{n}", str(n),
                         f"x*4+{n}", f"x*{n}", f"(x+{n})^{n+1}"])
    formulas += ["x<<3", "x>>2", "x>y?x:y", "x==y", "x/y", "x%y", "x*x+y", "x?y:2"]
    pairs = compile_cases("heldout", formulas)
    used = {json.loads(row)["messages"][1]["content"]
            for split in ("train", "valid") for row in (DATA/(split+".jsonl")).read_text().splitlines()}
    assert not used.intersection(asm for asm, _ in pairs)
    zig = Path(os.getenv("ZIG", ROOT/".local-ai/toolchain/ziglang/zig"))
    dll = WORK/"heldout.dll"
    subprocess.run([zig, "lld-link", "/dll", "/noentry", "/nodefaultlib",
                    "/out:"+str(dll), WORK/"heldout.obj"], check=True)
    rows = exports(dll.read_bytes())
    assert len(rows) == len(pairs)
    candidates = []
    for name, body in rows:
        i = int(name.removeprefix("Sample"))
        pair = decode(body)
        if pair:
            assert pair == pairs[i], (name, pair, pairs[i])
            candidates.append((i, *pair))
    print("exports", len(rows), "verified patterns", len(candidates), flush=True)
    assert len(candidates) >= 35
    for tag, factory in [("baseline", lambda: Decoder(local_port.paths()[0], None, system=SYSTEM)),
                         ("trained", load_model)]:
        model = factory()
        matched = [(i, expr) for i, asm, expr in candidates if model.predict(asm) == expr]
        print(tag, len(matched), "/", len(candidates), flush=True)
        del model
    assert matched
    code = ["#include <cstdint>", "#include <cassert>"]
    for i, expr in matched:
        code.append(render(i, expr))
    code.append("int main(){unsigned values[]={0u,1u,2u,127u,255u,0x7fffffffu,0x80000000u,0xffffffffu};"
                "for(unsigned x:values)for(unsigned y:values){")
    for i, _ in matched:
        code.append(f"assert(recovered_{i}(x,y) == ({formulas[i]}));")
    code.append("}}")
    cpp = WORK/"differential.cpp"
    cpp.write_text("\n".join(code))
    subprocess.run(["/usr/bin/clang++", "-std=c++20", cpp, "-o", WORK/"differential"], check=True)
    subprocess.run([WORK/"differential"], check=True)
    print("boundary checks passed",len(matched)*64)


if __name__ == "__main__":
    main()
