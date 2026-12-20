"""Capture the five additional cases in a fresh disposable CrossOver prefix."""
from pathlib import Path
import json
import subprocess
from tempfile import TemporaryDirectory
from capture import LAB, HERE, CX, checked_fixture, digest, require, initial_files, xml_value, tree, MAPPING, CONTEXT, EXCLUDED
from input_oracle import OTHER

EXE = "f3998eb23e9d6f89724b0a9e3518b36f08ccf85a46d3e9eaedcf4d15be5e7f68"
PEER = "14ac1bfe5651ca12c7990c389639b40b0b6947d4f71d7a1561f0bc039d2f2ea5"


def read(path):
    require(path.resolve() == path and path.is_file() and path.stat().st_size < 65536, "Invalid output")
    data = path.read_bytes()
    require(b"<!DOCTYPE" not in data and b"<!ENTITY" not in data, "Unexpected declaration")
    return xml_value(data)


def capture(scratch, name, exe, peer, dll):
    disk = scratch / "bottles/Compare/drive_c"
    require(disk.resolve(strict=True) == disk, "Private prefix required")
    target = disk / "NCTrial"
    files = initial_files(name)
    if name == "existing_cache":
        files.update({"r6/cache/"+k:tree("<old/>") for k in (CONTEXT,MAPPING)})
    if name == "completed_exit_consumed":
        files["mutated.xml"] = tree(OTHER)
    with TemporaryDirectory(dir=scratch) as temp:
        stage = Path(temp) / "trial"
        for rel, text in files.items():
            path = stage / rel.replace("plugins/fixture/", "plugins/input_loader/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        for rel in ("red4ext/plugins/input_loader", "red4ext/logs", "bin/x64"):
            (stage/rel).mkdir(parents=True, exist_ok=True)
        if name != "missing_cache_directory":
            (stage/"r6/cache").mkdir(exist_ok=True)
        if name.startswith("peer_"):
            path = stage/"red4ext/plugins/other/Peer.dll"
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(peer)
            (stage/"peer.fixture").touch()
            if name == "peer_traversal":
                (stage/"parent.fixture").touch()
        if name == "existing_cache":
            (stage/"old.fixture").touch()
        (stage/"bin/x64/ExtraHost.exe").write_bytes(exe)
        (stage/"red4ext/plugins/input_loader/input_loader.dll").write_bytes(dll)
        (stage/"run.fixture").touch()
        require(not target.exists() and not target.is_symlink(), "Test location occupied")
        stage.rename(target)
        observations = []
        try:
            for launch in range(2 if name == "existing_cache" else 1):
                if launch:
                    (target/"events.txt").rename(target/"first.txt")
                    for f in ("before-context.xml","before-map.xml"):
                        (target/f).rename(target/("old-"+f))
                    (target/"r6/input/patch.xml").write_text(tree(OTHER))
                result = subprocess.run(["/bin/bash",scratch/"launch.sh",CX/"wine","--bottle","Compare","--wait",
                                         r"C:\NCTrial\bin\x64\ExtraHost.exe"],capture_output=True,timeout=35)
                path = target/"events.txt"
                require(path.is_file() and not path.is_symlink() and path.stat().st_size < 256, "No transcript")
                events = path.read_text().splitlines()
                require(result.returncode == 0 and events[:4] == ["HOST","API 0","REG 0 001","LOADED"]
                        and events[-1]=="UNLOADED" and "DONE" in events, str(events))
                outputs = {k:read(target/"r6/cache"/k) for k in (CONTEXT,MAPPING) if (target/"r6/cache"/k).exists()}
                require(len(outputs)==2 or (not outputs and name=="missing_cache_directory"), "Partial results")
                if name=="existing_cache":
                    prior = {CONTEXT:read(target/"before-context.xml"), MAPPING:read(target/"before-map.xml")}
                    expected = observations[-1]["outputs"] if launch else {k:xml_value(tree("<old/>")) for k in outputs}
                    require(prior==expected, "Pre-dispatch cache changed")
                if name=="completed_exit_consumed":
                    require(read(target/"first-context.xml")==outputs[CONTEXT] and
                            read(target/"first-map.xml")==outputs[MAPPING], "Changed during simulated removal")
                observations.append({"events":events,"outputs":outputs})
            return observations
        finally:
            if target.is_dir() and not target.is_symlink():
                target.rename(stage)


def main():
    scratch = Path((LAB/"temp-root").read_text().strip()).resolve(strict=True)
    require(scratch.parent == Path("/private/tmp") and scratch.name.startswith("nc-oracle.")
            and scratch.stat().st_mode & 0o077 == 0, "Scratch location")
    wrapper = scratch/"launch.sh"
    require(not wrapper.is_symlink() and wrapper.read_bytes()==(HERE/"launch.sh").read_bytes(), "Sandbox mismatch")
    probe = """import errno,socket,sys
try: open(sys.argv[1],"rb")
except PermissionError: pass
else: raise RuntimeError("Home is readable")
with socket.socket() as s:
    assert s.connect_ex(("127.0.0.1",1)) in (errno.EACCES,errno.EPERM)
"""
    import sys
    subprocess.run(["/bin/bash",wrapper,sys.executable,"-I","-B","-S","-c",probe,HERE/"fixture.c"],check=True)
    _,dll=checked_fixture()
    exe=(LAB/"ExtraHost.exe").read_bytes()
    peer=(LAB/"Peer.dll").read_bytes()
    require(digest(exe)==EXE and digest(peer)==PEER, "Fixture digest mismatch")
    report={}
    for name in sorted(EXCLUDED):
        report[name]=capture(scratch,name,exe,peer,dll)
        print(name,len(report[name]),list(report[name][0]["outputs"]),flush=True)
    (LAB/"extra.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    main()
