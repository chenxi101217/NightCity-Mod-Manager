"""Validate the two local samples and export digests, never the Windows binaries."""
from extra_capture import EXE, PEER, LAB, HERE, digest as raw_digest, require
from capture import DLL_HASH
from differential import SUPPLEMENT, extra_inputs, digest
import json

if __name__ == "__main__":
    first = json.loads((LAB/"extra.first.json").read_text())
    second = json.loads((LAB/"extra.json").read_text())
    require(first == second and set(first) == SUPPLEMENT, "Capture mismatch")
    report = {"dll_sha256": DLL_HASH, "host_sha256": EXE, "peer_sha256": PEER,
              "sources": {file:raw_digest((HERE/file).read_bytes())
                          for file in ("fixture.c","additional.c","peer.c")}, "cases": {}}
    for name, records in first.items():
        runs = [{"events": row["events"], "outputs": {k:digest(v) for k,v in row["outputs"].items()}}
                for row in records]
        report["cases"][name] = {"input_sha256":extra_inputs(name), "runs":runs}
    blob = (json.dumps(report,indent=2,sort_keys=True)+"\n").encode()
    (LAB/"windows_extra.json").write_bytes(blob)
    print(raw_digest(blob))
