"""Compare two isolated runs and inventory deployment gaps. No install side effects."""
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from input_oracle import verify_holdout, require, CASES
from native import ROOT, AREA, inspect_candidate
import differential


def audit(paths):
    expected = verify_holdout()
    trace = differential.load_trace(expected)
    extra = differential.load_supplement(expected)
    runs = []
    for work in paths:
        work = Path(work).resolve(strict=True)
        require(work.parent == AREA and work.name.startswith("generated-"), "Unknown result directory")
        result = json.loads((work/"observations.json").read_text())
        proposal = json.loads((work/"proposal.json").read_text())
        require(proposal["evidence"]["sha256"]==expected, "Input digest mismatch")
        require(result["checks"]["host_sha256"]==hashlib.sha256((ROOT/"evaluation/host.cpp").read_bytes()).hexdigest(),
                "Host changed. Re-run the native suite.")
        require(result["checks"]["oracle_sha256"]==hashlib.sha256((ROOT/"evaluation/input_oracle.py").read_bytes()).hexdigest(),
                "Oracle changed. Re-run the native suite.")
        require(result["package"] is None and not result["game_tested"], "Unexpected test scope")
        require(result["game_load"] == "skipped", "Unexpected verification mode")
        differential.check_report(trace, result["windows_comparison"])
        differential.verify_extra_report(extra, result["windows_comparison"])
        require(not list(work.rglob("*.zip")), "Unexpected package")
        require((ROOT/"installer/behavior_runtime/Transform.hpp").read_bytes()==(work/"project/Transform.hpp").read_bytes(),
                "Runtime changed since this test")
        require(set(result["observations"])==set(CASES), "Incomplete case coverage")
        require(all(v=="pass" for v in result["observations"].values()), "Behavior mismatch")
        require((ROOT/"installer/behavior_runtime/Registration.hpp").read_bytes()==
                (work/"project/Registration.hpp").read_bytes(), "Registration runtime changed")
        metadata = inspect_candidate(work/"candidate.dylib")
        require(all(result["build"].get(k)==v for k,v in metadata.items()), "Native artifact changed")
        hashes = {}
        for name in ("Candidate.cpp","Transform.hpp","Registration.hpp","evidence.json"):
            content = (work/"project"/name).read_bytes()
            require(content==(work/"rechecked"/name).read_bytes(), "Project mismatch")
            hashes[name] = hashlib.sha256(content).hexdigest()
        require(hashes["Candidate.cpp"]==result["build"]["project_sha256"], "Generated source changed")
        reference = json.loads((work/"reference-check.json").read_text())
        require(reference["cases"] == {key: "pass" for key in
                ("archive_baseline", "archive_replace", "archive_append_with_fallback")},
                "Reference XML coverage incomplete")
        require(reference["windows_execution"] is False, "Unexpected test scope")
        runs.append({"run":work.name,"reference":reference,"project":hashes,"artifact":metadata,"cases":result["observations"]})
    require(len({r["run"] for r in runs})==2 and runs[0]["project"]==runs[1]["project"],
            "Need two independent builds with matching projects")
    row = json.loads((ROOT/"evaluation/holdouts.json").read_text())["plugins"][0]
    with ZipFile(AREA/"reference"/row["asset"]) as archive:
        extras = {i.filename:i.file_size for i in archive.infolist() if not i.is_dir() and i.filename!=row["dll"]}
    return {"windows_trace_sha256":differential.PIN, "extra_sha256":differential.SUPPLEMENT_PIN,
            "matched_windows_cases":sorted(set(CASES)-differential.DIFFERENCES),
            "differences":sorted(differential.DIFFERENCES),
            "game_load":"skipped", "dll":expected,"distinct_plugins":1,"runs":runs,"original_external_files":extras,
            "scope":"Native SDK host and recorded Windows fixture. Game launch skipped. No publication.",
            "package":None,"blockers":["A matching manager transaction and host identity are required. Live deployment remains unverified.",
                "Mac routing is unverified. A local fallback snapshot requires a valid initial configuration.",
                "The Mac runtime creates missing cache directories and rejects parent-relative peer input.",
                "Live cache ownership and rollback have only been tested in a disposable directory."]}


if __name__=="__main__":
    report = audit(sys.argv[1:])
    print(json.dumps(report,indent=2))
