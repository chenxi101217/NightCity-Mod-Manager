"""Independent acceptance tests for a control-flow subset, never a plugin.

The registered SDK phases and counter expectations are derived from the pinned
MIT reference and header. The generator never receives this module.
"""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import native
if (native.ROOT/"installer").is_dir():
    sys.path.insert(0,str(native.ROOT/"installer"))
from lifecycle import write_probe

CASES={
    "registration": [],
    "inactive_phases": ["00","01","02","10","11","12","22","31","32"],
    "entry_shutdown": ["20","30"],
    "under_limit": ["20"]+["21"]*15,
    "at_limit": ["20"]+["21"]*16,
    "over_limit": ["20"]+["21"]*20+["30"],
    "direct_restart": ["20"]+["21"]*18+["30","20"]+["21"]*3,
    "direct_early_reentry": ["20","21","21","20","21","30"],
}


LOADER_CASES={
    "loader_reentry": ["20","21","21","20","21","30"],
    "loader_finished_callbacks": ["20","20","30","30"],
    "loader_update_retained": ["20"]+["21"]*18+["20","21"],
}


def expected(sequence,consume=False):
    trace=["REG 3 100","REG 2 110"]
    total=cursor=0
    flag=-1
    # The independently reviewed contract gives true for entry and shutdown,
    # false for update. Deduplicate completed phases, never the whole state.
    done=set()
    for message in sequence:
        if consume and message in done:
            continue
        if message in ("20","30"):
            done.add(message)
        if message=="20":
            flag=1
            cursor=0
            total+=1
            event=1
        elif message=="21":
            if cursor<16:
                cursor+=1
                total+=1
            event=2
        elif message=="30":
            flag=0
            event=0
        else:
            continue
        trace.append(f"EVENT {event} {int(event!=2)} F{flag} C{cursor}/{total}")
    return trace


def check_probe(work,proposal,raw_hash):
    cases=json.loads((native.ROOT/"evaluation/holdouts.json").read_text())["plugins"]
    matches=[row for row in cases if row["dll_sha256"]==raw_hash and row["split"]=="test-only"]
    if (len(matches)!=1 or matches[0]["oracle"]!="lifecycle-partial-v1" or
            proposal["evidence"]["sha256"]!=raw_hash or proposal.get("blocked")!="multiple-callbacks"):
        raise ValueError("No control-flow test contract")
    result={}
    with TemporaryDirectory(dir=native.AREA) as tmp:
        scratch=Path(tmp)
        # Rebuild in a fresh tree from validated integers and bundled code only.
        generated=scratch/"sources"
        write_probe(proposal["partial"],generated)
        for name in ("Registration.hpp","StateProbe.cpp","Events.inc"):
            path=work/"project"/name
            if path.is_symlink() or path.read_bytes()!=(generated/name).read_bytes():
                raise ValueError("State-machine project mismatch")
        probe=scratch/"StateProbe"
        native.run(*native.FLAGS,generated/"StateProbe.cpp","-o",probe)
        native.run("/usr/bin/codesign","--force","--sign","-",probe)
        native.run("/usr/bin/codesign","--verify","--strict",probe)
        if native.run("/usr/bin/lipo","-archs",probe)!="arm64":
            raise ValueError("Wrong probe architecture")
        digest=sha256(probe.read_bytes()).hexdigest()
        for name,sequence in {**CASES,**LOADER_CASES}.items():
            consume=name in LOADER_CASES
            run=subprocess.run([probe,"loader" if consume else "direct"],input="\n".join(sequence)+"\n",capture_output=True,text=True,
                               env={"HOME":tmp,"TMPDIR":tmp,"PATH":"/usr/bin:/bin"},cwd=tmp,timeout=6)
            result[name]=("pass" if run.returncode==0 and run.stdout.splitlines()==expected(sequence,consume) else "fail")
        if sha256(probe.read_bytes()).hexdigest()!=digest:
            raise ValueError("Probe modified during verification")
    return {"scope":"control-flow-only","package":None,"complete":False,
            "loader_semantics":"RED4ext-macos v0.3.0, modeled only",
            "loader_state_git_blob":"dd433b2b9039d99125250266dc7b2ef36c6a8e69",
            "loader_registration_git_blob":"1487a503f96fcdf97a148356ad6e54e9f99f41a0",
            "cases":result,"probe_sha256":digest,"input_sha256":raw_hash,
            "contract_sha256":sha256(Path(__file__).read_bytes()).hexdigest(),
            "unresolved":["resource requests and lifetime","texture changes","lighting changes","engine callbacks"]}


if __name__=="__main__":
    work=Path(sys.argv[1]).resolve(strict=True)
    if work.parent!=native.AREA or not work.name.startswith("generated-"):
        raise ValueError("Expected isolated generator output")
    raw_hash=sha256(Path(sys.argv[2]).read_bytes()).hexdigest()
    result=check_probe(work,json.loads((work/"proposal.json").read_text()),raw_hash)
    (work/"control-check.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)
    if set(result["cases"].values())!={"pass"}:
        raise SystemExit(1)
