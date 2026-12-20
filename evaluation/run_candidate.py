"""Build a constrained candidate; test it after the generator has exited."""
import json
from pathlib import Path
import sys
import hashlib

from native import AREA, ROOT, build_candidate, build_host, run
from input_oracle import CASES, exercise, verify_holdout

if (ROOT/"installer").is_dir():
    sys.path.insert(0,str(ROOT/"installer"))
from behavior_project import project
import differential


def main():
    work = Path(sys.argv[1]).resolve(strict=True)
    if work.parent!=AREA or not work.name.startswith("generated-"):
        raise ValueError("Isolated evaluation directory required")
    proposal = json.loads((work/"proposal.json").read_text())
    if proposal["evidence"]["sha256"] != verify_holdout():
        raise ValueError("Wrong evaluation split")
    result=verify(work,proposal)
    print(result["build"])
    print(result["observations"])
    if any(x!="pass" for x in result["observations"].values()):
        raise SystemExit(1)
    # The app has no reference archive. Only the developer runner evaluates it.
    from reference_xml import reference_cases
    reference = reference_cases(work/"candidate.dylib", AREA/"host", proposal, result["build"]["sha256"])
    (work/"reference-check.json").write_text(json.dumps(reference, indent=2)+"\n")
    print(reference)


def verify(work,proposal, *, manual=None):
    # Reconstruct independently before executing any native code. Compile only
    # the trusted reconstruction and ensure that the isolated output is identical.
    source = project(proposal,work/"rechecked")
    for name in ("Candidate.cpp","Transform.hpp","Registration.hpp","evidence.json"):
        if (source.parent/name).read_bytes()!=(work/"project"/name).read_bytes():
            raise ValueError("Generated project bytes disagree: "+name)
    sdk = Path(run("/usr/bin/xcrun","--show-sdk-path"))
    binary = work/"candidate.dylib"
    options = ["-I"+str(sdk/"usr/include/libxml2"), "-lxml2"]
    if manual:
        options.extend(['-DNC_MANUAL_PORT="'+manual["module"]+'"', "-Wl,-install_name,@rpath/"+manual["module"]+".dylib"])
    metadata = build_candidate(source,binary,options)
    metadata["project_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    host = build_host()
    reference = manual["reference"] if manual else proposal["evidence"]["sha256"]
    trace = differential.load_trace(reference)
    extra = differential.load_supplement(reference)
    comparisons = {"trace_sha256": differential.PIN, "matched": {},
                   "extra_sha256": differential.SUPPLEMENT_PIN, "extra": {},
                   "differences": sorted(differential.DIFFERENCES)}
    observations = {}
    for case in CASES:
        try:
            restarts = []
            outputs = exercise(binary, host, case, restarts=restarts, manual=manual)
            if case in differential.SHARED:
                comparisons["matched"][case] = differential.compare(trace, case, outputs)
            else:
                comparisons["extra"][case] = differential.evaluate_extra(extra, case, outputs, restarts)
            observations[case] = "pass"
        except Exception as err:
            observations[case] = "failed: " + str(err)[:180]
    if set(observations.values()) == {"pass"}:
        differential.check_report(trace, comparisons)
        differential.verify_extra_report(extra, comparisons)
    result = {"windows_comparison": comparisons, "game_load": "skipped", "checks":{"host_sha256":hashlib.sha256((ROOT/"evaluation/host.cpp").read_bytes()).hexdigest(),
                        "completed_exit_consumed":"same process, second dispatch after input mutation",
                        "existing_cache":"two clean process starts, changed input between runs",
                        "oracle_sha256":hashlib.sha256((ROOT/"evaluation/input_oracle.py").read_bytes()).hexdigest()},
              "build":metadata,"observations":observations,"game_tested":False,"package":None}
    (work/"observations.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


if __name__=="__main__":
    main()
