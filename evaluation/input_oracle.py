"""Test-side contracts only. No code here is imported by the DLL generator.

The expected observations were written by hand from the MIT-licensed v0.2.3
reference. A successful simulated run does not certify in-game compatibility.
"""
from pathlib import Path
import json
import shutil
from hashlib import sha256
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from native import AREA, ROOT, build_candidate, build_host, inspect_candidate
import sys
from contextlib import redirect_stdout
from io import BytesIO, StringIO
if (ROOT/"installer").is_dir():
    sys.path.insert(0,str(ROOT/"installer"))
import runtime_cache
import cp2077_mods as mods


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def verify_holdout():
    row = json.loads((ROOT/"evaluation/holdouts.json").read_text())["plugins"][0]
    original = AREA/"reference"/row["asset"]
    require(sha256(original.read_bytes()).hexdigest() == row["archive_sha256"], "archive mismatch")
    with ZipFile(original) as z:
        blob = z.read(row["dll"])
        require("MIT License" in z.read(str(Path(row["dll"]).with_name("license.md"))).decode(), "license missing")
    require(sha256(blob).hexdigest() == row["dll_sha256"], "DLL digest mismatch")
    require((AREA/"inputs"/Path(row["dll"]).name).read_bytes() == blob, "unexpected DLL contents")
    return row["dll_sha256"]


def xml_value(data):
    def record(n):
        return (n.tag, sorted(n.attrib.items()), (n.text or "").strip(), [record(child) for child in n])
    return record(ET.fromstring(data))


def tree(children):
    return "<bindings>" + children + "</bindings>"


MAPPING = "inputUserMappings.xml"
CONTEXT = "inputContexts.xml"
SAMPLE = '<mapping name="Jump"><button id="A"/></mapping>'
SECOND = '<mapping name="Jump"><button id="B"/></mapping>'
KEEP = '<buttonGroup name="Keep"/>'
ACTION = '<context name="Camera"><action id="A"/></context>'
OTHER = '<context name="Camera"><action id="B"/></context>'
CASES = {
    "completed_exit_consumed": ({"r6/input/edit.xml":tree(SECOND)}, KEEP+SECOND, ACTION),
    "existing_cache": ({"r6/input/patch.xml":tree(SECOND)}, KEEP+SECOND, ACTION),
    "peer_registration": ({"red4ext/plugins/other/extra.xml":tree(SECOND),
                           "red4ext/plugins/fixture/extra.xml":tree(OTHER)}, KEEP+SECOND, ACTION),
    "peer_traversal": ({"red4ext/plugins/extra.xml":tree(SECOND)}, SAMPLE+KEEP, ACTION),
    "missing_cache_directory": ({"r6/input/mod.xml":tree(OTHER)}, SAMPLE+KEEP, OTHER),
    "relative_registration": ({"red4ext/plugins/fixture/extra.xml":tree(SECOND)}, KEEP+SECOND, ACTION),
    "nested_new_records": ({"r6/input/one/two/three.xml":tree('<mapping name="Fresh"><device id="K"/></mapping>')},
                           SAMPLE+KEEP+'<mapping name="Fresh"><device id="K"/></mapping>', ACTION),
    "duplicate_false": ({"r6/input/file.xml":tree('<context name="Camera" append="false"><action id="C"/></context>')},
                        SAMPLE+KEEP,'<context name="Camera" append="false"><action id="C"/></context>'),
    "multiple_appends": ({"r6/input/file.xml":tree('<mapping name="Jump" append="1"><button id="B"/></mapping>'
                         '<mapping name="Jump" append="true"><button id="C"/></mapping>')},
                         '<mapping name="Jump"><button id="A"/><button id="B"/><button id="C"/></mapping>'+KEEP,ACTION),
    "unchanged": ({}, SAMPLE+KEEP, ACTION),
    "nested_replace": ({"r6/input/a/b.xml":tree(SECOND+OTHER)}, KEEP+SECOND, OTHER),
    "append": ({"r6/input/mod.xml":tree('<mapping name="Jump" append="true"><button id="C"/></mapping>')},
               '<mapping name="Jump"><button id="A"/><button id="C"/></mapping>'+KEEP, ACTION),
    "routing": ({"r6/input/mod.xml":tree('<pairedAxes name="Axes"/><preset name="Profile"/><blend name="Zoom"/>'
                  '<hold name="Tap"/><multitap name="Twice"/><repeat name="Auto"/><toggle name="Switch"/>'
                  '<acceptedEvents name="Ready"/><unrelated name="Skip"/>')},
                SAMPLE+KEEP+'<pairedAxes name="Axes"/><preset name="Profile"/>',
                ACTION+'<blend name="Zoom"/><hold name="Tap"/><multitap name="Twice"/><repeat name="Auto"/>'
                       '<toggle name="Switch"/><acceptedEvents name="Ready"/>'),
    "ignore_other_files": ({"r6/input/mod.txt":tree(SECOND), "r6/input/not.xml":"<other/>",
                             "r6/unrelated.xml":tree(SECOND)}, SAMPLE+KEEP, ACTION),
    "same_name_other_element": ({"r6/input/a.xml":tree('<buttonGroup name="Jump"/>')},
                                SAMPLE+KEEP+'<buttonGroup name="Jump"/>', ACTION),
    "dynamic_after_folder": ({"r6/input/mod.xml":tree(SECOND), "extra.xml":tree(SAMPLE)}, KEEP+SAMPLE, ACTION),
    "invalid_original_fallback": ({"r6/config/"+MAPPING:"<bindings>",
                                    "red4ext/plugins/input_loader/"+MAPPING:tree(KEEP)}, KEEP, ACTION),
    "load_time_snapshot": ({}, SAMPLE+KEEP, ACTION),
}


def initial_files(name):
    files = CASES[name][0]
    return {"r6/config/"+MAPPING:tree(SAMPLE+KEEP), "r6/config/"+CONTEXT:tree(ACTION), **files}


def exercise(candidate, host, name, *, restarts=None, manual=None):
    _, mappings, contexts = CASES[name]
    with TemporaryDirectory(dir=AREA) as tmp:
        root = Path(tmp)
        cache = root/"r6/cache"
        if name!="missing_cache_directory":
            cache.mkdir(parents=True)
        initial = initial_files(name)
        if manual:
            initial = {k.replace("plugins/fixture/", "plugins/"+manual["module"]+"/"):v for k,v in initial.items()}
            initial.update(manual["text"])
        for rel, text in initial.items():
            out = root/rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text)
        if name=="existing_cache":
            for filename in (CONTEXT,MAPPING):
                (cache/filename).write_text(tree('<old/>'))
        previous = {p.name:p.read_bytes() for p in cache.glob("*")}
        def cache_intact():
            return {p.name:p.read_bytes() for p in cache.glob("*")}==previous
        # The test executable occupies the same relative slot as the target.
        # No external executable or environment switch authorizes the library.
        executable=root/mods.MAC_EXE
        executable.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(host,executable)
        host=executable
        if manual:
            owner=manual["owner"]
            (root/owner).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(candidate,root/owner)
        else:
            owner="red4ext/plugins/fixture/test.dylib"
            source=BytesIO()
            source.name="validation"
            with ZipFile(source,"w") as archive:
                archive.writestr("payload.bin",candidate.read_bytes())
                entries=[(source,archive.getinfo("payload.bin"),owner)]
            with redirect_stdout(StringIO()):
                expected=mods.preview_changes(root,entries)
                outputs=(owner,runtime_cache.preview(root,runtime_cache.CACHE_PATHS))
                mods.install(root,entries,True,"native",expected,runtime_outputs=outputs)
        staged=root/owner
        require(mods.digest(staged)==mods.digest(candidate),"copy mismatch")
        candidate=staged
        protected={path:mods.digest(path) for path in (root/mods.STATE).rglob("*") if path.is_file()}
        protected[host]=mods.digest(host)
        protected[staged]=mods.digest(staged)
        args = [host, candidate]
        if name.startswith("peer_"):
            peer = root/"red4ext/plugins/other/peer.dylib"
            peer.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(AREA/"peer.dylib",peer)
            args.append(peer)
        cwd = root/"unrelated"
        cwd.mkdir()
        # Each process gets fresh static state. The command channel never accepts a library from a ZIP.
        with subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, env={"HOME":tmp,"TMPDIR":tmp,"PATH":"/usr/bin:/bin"}) as p:
            try:
                import threading
                timer = threading.Timer(10, p.kill)
                timer.start()
                first = p.stdout.readline().strip()
                require(first == "REG 0 001", "expected BaseInitialization.OnExit, saw " + repr(first))
                require(p.stdout.readline().strip() == "LOADED", "extra registration or load failure")
                require(cache_intact(), "output created before callback")
                if name == "load_time_snapshot":
                    initial["r6/config/"+MAPPING] = tree(SECOND)
                    (root/"r6/config"/MAPPING).write_text(tree(SECOND))
                if name.startswith("peer_"):
                    print("peer", "../extra.xml" if name=="peer_traversal" else "extra.xml",file=p.stdin,flush=True)
                    require(p.stdout.readline().strip()=="DONE","peer registration failed")
                if name in ("dynamic_after_folder","relative_registration"):
                    print("path", root/"extra.xml" if name=="dynamic_after_folder" else "extra.xml", file=p.stdin, flush=True)
                    require(p.stdout.readline().strip()=="DONE", "Add did not return")
                for event in ("00","01","02"):
                    print(event, file=p.stdin, flush=True)
                    require(p.stdout.readline().strip()=="DONE", "callback failed: "+event)
                    if event != "02":
                        require(cache_intact(), "output before OnExit")
                observed = {}
                for target, contents in [(MAPPING,mappings),(CONTEXT,contexts)]:
                    output = cache/target
                    require(output.is_file() and not output.is_symlink(), "missing output "+target)
                    observed[target] = xml_value(output.read_bytes())
                    require(observed[target] == xml_value(tree(contents)), name+" mismatch: "+target)
                if name=="completed_exit_consumed":
                    stamps={file:(file.stat().st_ino,file.read_bytes()) for file in cache.iterdir()}
                    initial["r6/input/edit.xml"]=tree(OTHER)
                    (root/"r6/input/edit.xml").write_text(tree(OTHER))
                    print("02",file=p.stdin,flush=True)
                    require(p.stdout.readline().strip()=="DONE","Repeated event failed")
                    require(stamps=={file:(file.stat().st_ino,file.read_bytes()) for file in cache.iterdir()},
                            "A completed exit callback ran twice in the same loader session")
                print("unload", file=p.stdin, flush=True)
                require(p.stdout.readline().strip()=="UNLOADED" and p.wait(timeout=3)==0, "unload failed")
            finally:
                timer.cancel()
                if p.poll() is None:
                    p.kill()
        if name=="existing_cache":
            # A fresh host must replace stale results after the input changes.
            initial["r6/input/patch.xml"] = tree(OTHER)
            (root/"r6/input/patch.xml").write_text(tree(OTHER))
            again = subprocess.run([host,candidate],cwd=cwd,text=True,input="02\nunload\n",
                                   env={"HOME":tmp,"TMPDIR":tmp,"PATH":"/usr/bin:/bin"},
                                   capture_output=True,timeout=10)
            require(again.returncode==0 and again.stdout.splitlines()==["REG 0 001","LOADED","DONE","UNLOADED"],
                    "second launch failed")
            require(xml_value((cache/MAPPING).read_bytes())==xml_value(tree(SAMPLE+KEEP)), "stale mapping")
            require(xml_value((cache/CONTEXT).read_bytes())==xml_value(tree(OTHER)), "stale context")
            if restarts is not None:
                restarts.append({k:xml_value((cache/k).read_bytes()) for k in (CONTEXT,MAPPING)})
        require((root/"r6/input").is_dir(), "input directory not initialized")
        for rel, text in initial.items():
            require((root/rel).read_text()==text, "original changed: "+rel)
        written = {str(f.relative_to(root)) for f in root.rglob("*") if f.is_file()} - set(initial)
        for path,expected_hash in protected.items():
            require(mods.digest(path)==expected_hash,"Protected installer or host file changed")
            written.remove(str(path.relative_to(root)))
        if name.startswith("peer_"):
            written.remove("red4ext/plugins/other/peer.dylib")
        if manual:
            written.remove(runtime_cache.LOG_PATH)
        require(written=={"r6/cache/"+MAPPING, "r6/cache/"+CONTEXT}, "unexpected file changes")
        return observed


def evaluate(candidate, host):
    checks = inspect_candidate(candidate)
    for name in CASES:
        exercise(candidate, host, name)
    return {"abi_host": checks, "fixtures": list(CASES), "in_game": False}


if __name__ == "__main__":
    print("held-out DLL",verify_holdout())
    host = build_host()
    empty = AREA/"negative.dylib"
    print(build_candidate(ROOT/"port-kit/ports/nightcitycheck/source/Check.cpp", empty))
    try:
        exercise(empty, host, "unchanged")
    except ValueError as exc:
        require(str(exc).endswith("saw 'LOADED'"), str(exc))
        print("Negative control correctly rejected:",exc)
    else:
        raise RuntimeError("empty plugin passed the oracle")
