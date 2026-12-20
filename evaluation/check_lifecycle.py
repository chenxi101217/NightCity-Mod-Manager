"""Exercise real output and reject incorrect boundaries, callbacks and project tampering."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from lifecycle_oracle import check_probe
import native
from lifecycle import write_probe


def verify(work, dll):
    work=work.resolve(strict=True)
    if work.parent!=native.AREA or not work.name.startswith("generated-"):
        raise ValueError("Unknown trial directory")
    proposal=json.loads((work/"proposal.json").read_text())
    digest=sha256(dll.read_bytes()).hexdigest()
    passed=check_probe(work,proposal,digest)
    if set(passed["cases"].values())!={"pass"} or passed["complete"] or passed["package"] is not None:
        raise ValueError("Positive partial trace failed")
    negative={}
    for case in ("lower-bound","upper-bound","shared-flag","update-return","altered-project"):
        sample=deepcopy(proposal)
        graph=sample["partial"]
        if case=="lower-bound":
            graph["counters"][0]["limit"]-=1
        elif case=="upper-bound":
            graph["counters"][0]["limit"]+=1
        elif case=="shared-flag":
            graph["flags"][0]["values"][0]=1
        elif case=="update-return":
            graph["returns"][graph["counters"][0]["step"]]=True
        with TemporaryDirectory(dir=native.AREA) as tmp:
            root=Path(tmp)
            write_probe(graph,root/"project")
            if case=="altered-project":
                (root/"project/Events.inc").write_text("// changed")
                try:
                    check_probe(root,sample,digest)
                except ValueError as exc:
                    if str(exc)!="State-machine project mismatch":
                        raise
                    negative[case]="rejected before compilation"
                    continue
                raise ValueError("Accepted mutated project")
            result=check_probe(root,sample,digest)
            failed=[k for k,v in result["cases"].items() if v=="fail"]
            if not failed:
                raise ValueError("Uncaught mutation: "+case)
            negative[case]=failed
    return {"observed":passed,"negative_controls":negative}


if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
