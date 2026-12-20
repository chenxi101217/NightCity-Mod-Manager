"""Exercise a manager transaction on an executable-only copy and a separate ABI host.
The copied game binary is never launched. Never resolve an installed game or a save path.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import native
from native import ROOT
sys.path.insert(0, str(ROOT / "installer"))
import cp2077_mods as mods
import runtime_cache as cache
from behavior_project import project
from behavior_stage import NativeStage


def transaction(folder, proposal, clean, source):
    # All imports that capture native.AREA must happen after workspace selection.
    from target_check import rehearse, transfer_candidate, snapshot
    from input_oracle import require, tree, MAPPING, CONTEXT, SAMPLE, ACTION, KEEP
    from platform_evidence import routing
    from differential import SUPPLEMENT
    from input_oracle import exercise

    root = folder / "executable-only"
    binary = root / mods.MAC_EXE
    binary.parent.mkdir(parents=True)
    original = mods.digest(clean)
    shutil.copyfile(clean, binary)
    require(not binary.samefile(clean) and mods.digest(binary)==original, "Not an independent copy")
    offline = folder / "source/native-setup"
    offline.mkdir(parents=True)
    for filename in ("redscript-v0.5.32-macos.zip", "RED4ext-macOS-arm64-0.3.0.zip"):
        shutil.copyfile(source / filename, offline / filename)
    with redirect_stdout(StringIO()):
        mods.setup_native(root, offline.parent, "native")
    framework, = (root/mods.STATE).glob("*/journal.json")
    require(mods.digest(binary)!=original, "Framework setup did not change the test copy")
    config = root / "r6/config"
    config.mkdir(parents=True, exist_ok=True)
    for name, content in [(MAPPING, SAMPLE+KEEP), (CONTEXT, ACTION)]:
        (config/name).write_text(tree(content))
    xml, data = snapshot(root)
    native.LOADER.mkdir()
    for filename in native.PINS:
        sub = "x64" if filename.endswith(".json") else ""
        shutil.copy2(root/"red4ext/bin"/sub/filename, native.LOADER/filename)
    src = project(proposal,folder/"project")
    sdk = Path(native.run("/usr/bin/xcrun","--show-sdk-path"))
    candidate = folder/"candidate.dylib"
    meta = native.build_candidate(src,candidate,("-I"+str(sdk/"usr/include/libxml2"),"-lxml2"))
    host = native.build_host()
    inputs = proposal["hypotheses"][0]["bindings"]["inputs"]
    from target_check import resolve_fallback
    key, fallback = resolve_fallback(inputs,xml)
    stage = NativeStage(candidate,meta["sha256"],fallback,xml[key],data["source_sha256"][key],
                        platform_trial=True)
    entries, plan = stage.preflight(root,folder/"empty")
    installed, journal = transfer_candidate(root,stage,entries)
    binding = subprocess.check_output(["/usr/bin/xattr","-p",cache.PLAN,installed],text=True).splitlines()
    identity = lambda p: f"{p.stat().st_dev}:{p.stat().st_ino}"
    require(binding[:7] == [journal.parent.name, identity(root),identity(binary),mods.MAC_EXE,stage.owner,
                             meta["sha256"],mods.digest(journal)],"Transaction binding mismatch")
    require(routing(root)["status"]=="referenced", "Missing Mac platform references")
    require(native.inspect_candidate(installed)==meta,"Installed image mismatch")
    with redirect_stdout(StringIO()):
        mods.rollback(root,journal.parent.name)
    require(not any((root/p).exists() for p in (*stage.paths,*stage.outputs)), "Failed trial rollback")
    # The signed fixture host receives its own transaction, never a copied binding.
    result = rehearse(root,host,candidate,meta["sha256"],inputs)
    with redirect_stdout(StringIO()):
        mods.rollback(root,framework.parent.name)
    require(mods.digest(binary)==original==mods.digest(clean), "Executable restore mismatch")
    import differential
    original_trace = differential.load_trace(proposal["evidence"]["sha256"])
    recorded = {"trace_sha256": differential.PIN, "matched": {}}
    for case in sorted(differential.SHARED):
        recorded["matched"][case] = differential.compare(original_trace, case, exercise(candidate, host, case))
    differential.check_report(original_trace, recorded)
    trace = differential.load_supplement(proposal["evidence"]["sha256"])
    outputs = {"extra_sha256": differential.SUPPLEMENT_PIN, "extra": {},
               "differences": sorted(differential.DIFFERENCES)}
    for name in sorted(SUPPLEMENT):
        restarts = []
        observed = exercise(candidate, host, name, restarts=restarts)
        outputs["extra"][name] = differential.evaluate_extra(trace, name, observed, restarts)
    differential.verify_extra_report(trace, outputs)
    outputs["matched"] = sorted(SUPPLEMENT - differential.DIFFERENCES)
    return {"snapshot":"executable copy and synthetic XML", "manager_binding_verified":True,
            "installed_image":meta,"platform_ini":cache.ROUTE_PATH,"runtime_log":cache.LOG_PATH,
            "fresh_host_transactions":result["native_transactions"],"host_rollbacks":result["rollbacks"],
            "rejected_bindings":result["activation_rejections"],"trial_routing":result["trial_routing"],
            "log_observed":result["trial_log"],"executable_restored":True,
            "game_started":False,"engine_consumption_verified":False,
            "previous_windows_recordings":recorded,"supplement":outputs}


def main():
    clean = Path(os.environ["NIGHTCITY_CLEAN_EXECUTABLE"])
    source = Path(os.environ["NIGHTCITY_FRAMEWORK_ZIPS"])
    if (not clean.is_absolute() or clean.resolve()!=clean or clean.parent.name!="clean-fixture"
            or clean.name!="Cyberpunk2077.orig" or clean.stat().st_nlink!=1
            or not source.is_absolute() or source.resolve()!=source or source.name!="qa-offline"):
        raise ValueError("Provide only standalone clean-fixture and qa-offline inputs")
    area = native.AREA
    run = json.loads((area/"audit-round9.json").read_text())["runs"][0]["run"]
    proposal = json.loads((area/run/"proposal.json").read_text())
    record = json.loads((ROOT/"evaluation/holdouts.json").read_text())["plugins"][0]
    if proposal["evidence"]["sha256"] != record["dll_sha256"]:
        raise ValueError("Wrong development holdout")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        native.workspace(folder)
        report = transaction(folder,proposal,clean,source)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
