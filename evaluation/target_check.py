"""Read a bounded target snapshot. Rehearse native transactions in a disposable root.

Production files are only ever read. The target executable is never launched or
copied. The staging root uses the test host's own Mach-O identity.
"""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import threading
from tempfile import TemporaryDirectory
from behavior_stage import NativeStage
from platform_evidence import EVENTS, recorded_events, routing
import xml.etree.ElementTree as ET

import cp2077_mods as mods
import runtime_cache
from input_oracle import CONTEXT, MAPPING, require, xml_value
from native import AREA, PINS, inspect_candidate


def snapshot(game):
    # Never treat DLL strings as arbitrary filenames on a user's computer.
    _, version = mods.check_game(game,"native")
    loader = mods.red4ext_info(game)
    verdict,_ = mods.support_verdict(version,loader)
    require(verdict=="ok" and loader["loader"]=="0.3.0", "Target loader or game identity mismatch")
    pins = {}
    for name,expected in PINS.items():
        rel = "red4ext/bin/"+("x64/" if name.endswith(".json") else "")+name
        path = mods.game_path(game,rel)
        require(path.is_file() and path.stat().st_size <= 2**20, "Missing loader component")
        pins[name] = mods.digest(path)
        require(pins[name]==expected,"Unexpected checker or address database")
    xml = {}
    for name in (CONTEXT,MAPPING):
        path = mods.game_path(game,"r6/config/"+name)
        require(path.is_file() and 0 < path.stat().st_size <= 8*2**20,"Missing or oversized target XML: "+name)
        data = path.read_bytes()
        require(b"\0" not in data and b"<!DOCTYPE" not in data and b"<!ENTITY" not in data,
                "Unsupported target XML: "+name)
        require(ET.fromstring(data).tag=="bindings","Unexpected target XML root")
        xml[name] = data
    return xml, {"game":version,"loader":loader,"pins":pins,
                 "source_sha256":{k:sha256(v).hexdigest() for k,v in xml.items()},
                 "records":{k:len(ET.fromstring(v)) for k,v in xml.items()}}


def resolve_fallback(inputs, xml):
    # Only use the already validated XML snapshot. A DLL literal can never
    # select another file on disk. Ambiguous source order requires review.
    pairs=[]
    for path in inputs:
        if not re.fullmatch(r"red4ext/plugins/[A-Za-z0-9_-]{1,80}/[A-Za-z0-9_-]{1,80}\.xml",path):
            continue
        name=Path(path).name
        primary="r6/config/"+name
        if name in xml and inputs.count(primary)==1 and inputs.index(primary)<inputs.index(path):
            pairs.append((name,path))
    require(len(pairs)==1,"Expected one unambiguous plugin-local backup binding")
    return pairs[0]


def transfer_candidate(root, stage, entries):
    # This synthetic root contains only a copy of our own ABI host.
    rel=stage.owner
    expected=stage.preview(root,entries)
    with redirect_stdout(StringIO()):
        baseline=runtime_cache.preview(root,stage.outputs)
        mods.install(root,entries,True,"native",expected,runtime_outputs=(rel,baseline))
    journal, = (p for p in (root/mods.STATE).glob("*/journal.json")
                if json.loads(p.read_text())["status"]=="installed"
                and any(row["path"] == rel for row in json.loads(p.read_text())["files"]))
    require(json.loads(journal.read_text())["status"]=="installed","Transaction not committed")
    installed = root/rel
    require(mods.digest(installed)==expected[0]["newHash"],"Candidate changed after copy")
    return installed,journal


def invoke(root,host,candidate,expected_exit=0):
    cwd=root/"unrelated"
    cwd.mkdir(exist_ok=True)
    result=subprocess.run([host,candidate],cwd=cwd,input="00\n01\n02\nunload\n",text=True,
                          env={"HOME":str(root),"TMPDIR":str(root),"PATH":"/usr/bin:/bin"},
                          capture_output=True,timeout=15)
    if expected_exit:
        expected=[] if expected_exit==6 else ["REG 0 001","LOADED","DONE","DONE"]
        require(result.returncode==expected_exit and result.stdout.splitlines()==expected,
                "Unexpected host failure mode")
        return
    require(result.returncode==0 and result.stdout.splitlines()==[
        "REG 0 001","LOADED","DONE","DONE","DONE","UNLOADED"],"Native lifecycle failed")


def probe_fallback(root,host,staged,primary,backup,data):
    # These paths refer exclusively to the current disposable transaction.
    cache={root/path:(root/path).read_bytes() for path in runtime_cache.CACHE_PATHS}
    def exercise(code=0):
        before={p:p.stat().st_ino for p in cache}
        invoke(root,host,staged,code)
        require(all((p.stat().st_ino==inode)==bool(code) for p,inode in before.items()),
                "A successful callback must replace both outputs and a failed load must leave both intact")
        require(all(path.read_bytes()==content for path,content in cache.items()),
                "Changed output during fallback verification")
    require(primary.read_bytes()==backup.read_bytes()==data,"Backup snapshot mismatch")
    try:
        # Ensure that a different, valid backup cannot silently replace the primary.
        backup.write_bytes(b"<bindings/>")
        exercise()
        backup.write_bytes(data)
        primary.unlink()
        exercise()
        primary.write_bytes(b"<bindings>")
        exercise()
        backup.write_bytes(b"<broken>")
        exercise(6)
    finally:
        primary.write_bytes(data)
        backup.write_bytes(data)


def cache_snapshot(root):
    result={}
    for rel in runtime_cache.CACHE_PATHS:
        path=mods.game_path(root,rel)
        result[rel]=(path.stat().st_ino,mods.digest(path)) if path.exists() else None
    return result


def replay(root, host, staged, events):
    """Observe both outputs after each SDK transition, including unload."""
    require(events == EVENTS, "Unexpected state transition sequence")
    cwd = root / "unrelated"
    cwd.mkdir(exist_ok=True)
    env = {"HOME": str(root), "TMPDIR": str(root), "PATH": "/usr/bin:/bin"}
    prior = cache_snapshot(root)
    with subprocess.Popen([host, staged], cwd=cwd, text=True, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        timer = threading.Timer(15, proc.kill)
        timer.start()
        try:
            require(proc.stdout.readline() == "REG 0 001\n" and proc.stdout.readline() == "LOADED\n",
                    "Unexpected callback registration")
            require(cache_snapshot(root) == prior, "Premature cache write during registration")
            for event in events:
                proc.stdin.write(event + "\n")
                proc.stdin.flush()
                require(proc.stdout.readline() == "DONE\n", "Incomplete callback dispatch")
                current = cache_snapshot(root)
                changed = {p for p in current if current[p] != prior[p]}
                expected = runtime_cache.CACHE_PATHS if event == "02" else set()
                require(changed == expected and all(current[p] is not None for p in changed),
                        "Unexpected cache write timing at " + event)
                prior = current
            output, _ = proc.communicate("unload\n", timeout=5)
            require(proc.returncode == 0 and output == "UNLOADED\n" and prior == cache_snapshot(root),
                    "Unexpected output or cache change at unload")
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def probe_binding(root,host,staged,journal):
    """Try plausible stale copies in the disposable installation. No foreign code runs."""
    before=cache_snapshot(root)
    pristine=journal.read_bytes()
    checks=[]
    def deny(name,exe=host,plugin=staged):
        invoke(root,exe,plugin,6)
        require(cache_snapshot(root)==before,"Rejected module changed the cache")
        checks.append(name)
    with mods.lock(root):
        deny("transaction_busy")
    unregistered=staged.with_name("unregistered.dylib")
    shutil.copyfile(staged,unregistered)
    deny("no_binding",plugin=unregistered)
    unregistered.unlink()
    runtime_cache.copy_preserving_metadata(staged,unregistered)
    deny("relocated_library",plugin=unregistered)
    unregistered.unlink()
    saved_host=host.with_suffix(".original")
    host.rename(saved_host)
    try:
        shutil.copy2(saved_host,host)
        deny("replaced_host")
    finally:
        saved_host.replace(host)
    try:
        for status in ("pending","rolling-back","rolled-back"):
            mods.write_json(journal,{**json.loads(pristine),"status":status})
            deny(status)
        journal.write_bytes(pristine+b"\n")
        deny("edited_journal")
        journal.unlink()
        deny("no_journal")
    finally:
        journal.write_bytes(pristine)
    return checks


def revoke_after_load(root,host,staged,journal):
    """Roll back between SDK registration and dispatch. The loaded image must stop."""
    env={"HOME":str(root),"TMPDIR":str(root),"PATH":"/usr/bin:/bin"}
    with subprocess.Popen([host,staged],cwd=root/"unrelated",text=True,env=env,stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        timer=threading.Timer(12,proc.kill)
        timer.start()
        try:
            require(proc.stdout.readline().strip()=="REG 0 001" and proc.stdout.readline().strip()=="LOADED",
                    "No registered callback before revocation")
            with redirect_stdout(StringIO()):
                mods.rollback(root,journal.parent.name)
            before=cache_snapshot(root)
            out,_=proc.communicate("02\nunload\n",timeout=5)
            require(proc.returncode==9 and not out and cache_snapshot(root)==before,
                    "Already loaded module wrote after rollback")
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def rehearse(game,host,candidate,approved_hash,inputs):
    xml,info = snapshot(game)
    transitions = recorded_events(game)
    platform = routing(game)
    name_for_backup,backup_rel=resolve_fallback(inputs,xml)
    require(inspect_candidate(candidate)["sha256"]==approved_hash,"Candidate changed after behavior tests")
    with TemporaryDirectory(dir=AREA) as tmp:
        root=Path(tmp)
        executable=root/mods.MAC_EXE
        executable.parent.mkdir(parents=True)
        shutil.copy2(host,executable)
        host=executable
        for name,data in xml.items():
            path=root/"r6/config"/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
        stage=NativeStage(candidate,approved_hash,backup_rel,xml[name_for_backup],
                          info["source_sha256"][name_for_backup], platform_trial=True)
        entries,plan=stage.preflight(game,root/"empty-source")
        backup=mods.game_path(root,backup_rel)
        primary=mods.game_path(root,"r6/config/"+name_for_backup)
        # Both first installation and replacement must be reversible.
        for replace in (False,True):
            previous=b"previous disposable artifact"
            previous_file=mods.game_path(root,stage.owner)
            if replace:
                previous_file.write_bytes(previous)
                backup.parent.mkdir(parents=True,exist_ok=True)
                backup.write_bytes(b"prior fallback")
                (root/runtime_cache.LOG_PATH).write_bytes(b"prior log")
                (root/runtime_cache.ROUTE_PATH).write_bytes(b"prior route")
                for rel in runtime_cache.CACHE_PATHS:
                    (root/rel).write_bytes(b"prior cache")
            staged,journal=transfer_candidate(root,stage,entries)
            require(inspect_candidate(staged)["sha256"]==approved_hash,"Installed candidate failed integrity")
            require(routing(root)["status"] == "referenced", "Missing platform settings in trial")
            if not replace:
                binding_checks=probe_binding(root,host,staged,journal)
            sample=root/"r6/input/nested/change.xml"
            if replace:
                sample.parent.mkdir(parents=True,exist_ok=True)
                sample.write_text('<bindings><mapping name="NC_Trial_12"/><context name="NC_Trial_12"/></bindings>')
            replay(root, host, staged, transitions or EVENTS)
            log = mods.game_path(root, runtime_cache.LOG_PATH)
            require(log.is_file() and "cache-written" in log.read_text(), "Missing runtime log")
            for name,data in xml.items():
                original=ET.fromstring(data)
                if replace:
                    ET.SubElement(original,"mapping" if name==MAPPING else "context",name="NC_Trial_12")
                output=mods.game_path(root,"r6/cache/"+name)
                require(xml_value(output.read_bytes())==xml_value(ET.tostring(original)),
                        "Target configuration changed unexpectedly: "+name)
                require((root/"r6/config"/name).read_bytes()==data,"Staged source changed")
            probe_fallback(root,host,staged,primary,backup,xml[name_for_backup])
            if replace:
                log_data = log.read_bytes()
                log.write_bytes(b"external edit")
                try:
                    with redirect_stdout(StringIO()):
                        mods.rollback(root, journal.parent.name)
                except mods.ModError:
                    pass
                else:
                    raise ValueError("External log modification accepted")
                require(log.read_bytes()==b"external edit" and mods.digest(staged)==approved_hash
                        and json.loads(journal.read_text())["status"]=="installed", "Log conflict modified files")
                log.write_bytes(log_data)
                changed=root/"r6/cache"/MAPPING
                saved=changed.read_bytes()
                changed.write_bytes(b"external edit")
                old_inodes={p:(root/p).stat().st_ino for p in runtime_cache.CACHE_PATHS}
                invoke(root,host,staged,9)
                require(all((root/p).stat().st_ino==ino for p,ino in old_inodes.items()),
                        "Partial cache update after an external change")
                require(changed.read_bytes()==b"external edit","Runtime overwrote an external edit")
                try:
                    with redirect_stdout(StringIO()):
                        mods.rollback(root,journal.parent.name)
                except mods.ModError:
                    pass
                else:
                    raise ValueError("External modification accepted")
                require(changed.read_bytes()==b"external edit" and mods.digest(staged)==approved_hash
                        and json.loads(journal.read_text())["status"]=="installed","Preflight changed files")
                changed.write_bytes(saved)
            revoke_after_load(root,host,staged,journal)
            for rel in runtime_cache.CACHE_PATHS:
                require(((root/rel).read_bytes()==b"prior cache" if replace else not (root/rel).exists()),
                        "Runtime cache rollback mismatch")
            for path, prior in [(log, b"prior log"), (root/runtime_cache.ROUTE_PATH, b"prior route")]:
                require((path.read_bytes()==prior if replace else not path.exists()), "Platform rollback mismatch")
            require(json.loads(journal.read_text())["status"]=="rolled-back","Incomplete rollback")
            require((backup.read_bytes()==b"prior fallback" if replace else not backup.exists()),
                    "Fallback rollback mismatch")
            require((staged.read_bytes()==previous if replace else not staged.exists()),"Rollback mismatch")
            if replace:
                staged.unlink()
        _,final_plan=stage.preflight(game,root/"empty-source")
        require(plan==final_plan,"Target destinations changed during validation")
        stage.source.close()
    after,after_info=snapshot(game)
    require(platform == routing(game) and transitions == recorded_events(game), "Platform evidence changed")
    require(xml==after and info==after_info,"Target was modified during rehearsal")
    return {**info, "trial_routing": "referenced", "trial_log": True, "routing": platform, "trace": {
                "source": "recorded" if transitions else "synthetic",
                "transitions": len(transitions or EVENTS), "writes_only_on_base_exit": True,
                "frame_updates_recorded": False, "live_dispatch_verified": False},
            "preflight":plan,"test_host_executable":True,"native_transactions":2,"rollbacks":2,
            "original_config_unchanged":True,"actual_game_execution":False,
            "activation_rejections":binding_checks,"loaded_callback_revoked":True,
            "local_backup_verified":True,"invalid_pair_refused":True,
            "cache_files_managed_by_installer":True,"external_cache_edit_protected":True}
