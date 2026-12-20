"""Reduce two matching local captures to a portable, non-executable test contract."""
import json
from pathlib import Path
from hashlib import sha256

from capture import LAB, DLL_HASH, HOST_HASH, TRACE, HERE, require
from differential import SHARED, digest, inputs


def summarize(first, second):
    for run in (first, second):
        require(run["dll_sha256"] == DLL_HASH and run["host_sha256"] == HOST_HASH,
                "Changed test identity")
        require(run["host_source_sha256"] == sha256((HERE / "fixture.c").read_bytes()).hexdigest(),
                "Changed test source")
        require(run["schema"] == 1 and set(run["cases"]) == SHARED, "Missing trace cases")
    out = {k: v for k, v in second.items() if k != "cases"}
    out["cases"] = {}
    for key in sorted(SHARED):
        left, right = first["cases"][key], second["cases"][key]
        require(left["events"] == right["events"] == TRACE, "Registration or timing changed")
        require(left["outputs"] == right["outputs"], "Unstable original DLL output")
        require(right["input_sha256"] == inputs(key), "Wrong fixture inputs")
        out["cases"][key] = {"events": right["events"], "input_sha256": right["input_sha256"],
                             "outputs": {k: digest(v) for k, v in right["outputs"].items()}}
    return out


if __name__ == "__main__":
    result = summarize(json.loads((LAB / "capture.first.json").read_text()),
                       json.loads((LAB / "capture.json").read_text()))
    blob = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    (LAB / "windows_trace.json").write_bytes(blob)
    print(sha256(blob).hexdigest())
