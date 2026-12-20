"""Developer-only differential test. No user-supplied binary paths or game files."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from input_oracle import (AREA, CASES, CONTEXT, MAPPING, ROOT, SECOND, initial_files,
                          require, tree, verify_holdout, xml_value)

LAB = ROOT / ".local-ai/win-compare"
CX = Path.home() / "Applications/CrossOver.app/Contents/SharedSupport/CrossOver/bin"
HOST_HASH = "6c8958a0e6b4d5f9c89ace653c488f8663d25c4d0a27fd59e846d65d4f6f2f5d"
DLL_HASH = "33a57a4bacfe8a677de98b8fe338e0d9ddb184b851b6bd48587641d3423c9394"
TRACE = ["HOST", "API 0", "REG 0 001", "LOADED", "PRE_EXIT", "DONE", "UNLOADED"]
EXCLUDED = {"completed_exit_consumed", "existing_cache", "peer_registration", "peer_traversal",
            "missing_cache_directory"}


def digest(data):
    return sha256(data).hexdigest()


def checked_fixture():
    require(verify_holdout() == DLL_HASH, "Unexpected test plugin")
    row = json.loads((HERE.parent / "holdouts.json").read_text())["plugins"][0]
    with ZipFile(AREA / "reference" / row["asset"]) as src:
        dll = src.read(row["dll"])
    exe = (LAB / "FixtureHost.exe").read_bytes()
    require(digest(exe) == HOST_HASH and digest(dll) == DLL_HASH, "Fixture integrity error")
    return exe, dll


def invoke(scratch, name, exe, dll):
    wrapper = scratch / "launch.sh"
    require(not wrapper.is_symlink() and wrapper.read_bytes() == (HERE / "launch.sh").read_bytes(),
            "Sandbox profile mismatch")
    disk = scratch / "bottles/Compare/drive_c"
    require(disk.resolve(strict=True) == disk, "The test prefix must be private")
    target = disk / "NCTrial"
    originals = initial_files(name)
    if name == "load_time_snapshot":
        originals["late.xml"] = tree(SECOND)
    with TemporaryDirectory(dir=scratch) as temp:
        work = Path(temp) / "fresh"
        work.mkdir()
        for rel, text in originals.items():
            path = work / rel.replace("plugins/fixture/", "plugins/input_loader/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        for rel in ("r6/cache", "red4ext/plugins/input_loader", "red4ext/logs", "bin/x64"):
            (work / rel).mkdir(exist_ok=True, parents=True)
        (work / "bin/x64/FixtureHost.exe").write_bytes(exe)
        (work / "red4ext/plugins/input_loader/input_loader.dll").write_bytes(dll)
        (work / "run.fixture").touch()
        require(not target.exists() and not target.is_symlink(), "Occupied test location")
        work.rename(target)
        try:
            proc = subprocess.run(["/bin/bash", wrapper, CX / "wine", "--bottle", "Compare", "--wait",
                                   r"C:\NCTrial\bin\x64\FixtureHost.exe"],
                                  capture_output=True, timeout=25)
            events = target / "events.txt"
            require(events.is_file() and not events.is_symlink() and events.stat().st_size <= 128,
                    "Missing fixture transcript")
            transcript = events.read_text().splitlines()
            require(proc.returncode == 0 and transcript == TRACE,
                    f"Host failed at {name}: {transcript!r}, exit {proc.returncode}")
            outputs = {}
            for key in (CONTEXT, MAPPING):
                path = target / "r6/cache" / key
                require(path.resolve() == path and path.is_file() and path.stat().st_size <= 65536,
                        f"Expected generated XML for {name} / {key}")
                data = path.read_bytes()
                require(b"<!DOCTYPE" not in data and b"<!ENTITY" not in data, "Unsafe output")
                outputs[key] = xml_value(data)
            return {"events": transcript, "outputs": outputs,
                    "input_sha256": digest(json.dumps(originals, sort_keys=True, separators=(",", ":")).encode())}
        finally:
            if target.is_dir() and not target.is_symlink():
                target.rename(work)


def main():
    scratch = Path((LAB / "temp-root").read_text().strip()).resolve(strict=True)
    require(scratch.parent == Path("/private/tmp") and scratch.name.startswith("nc-oracle.")
            and scratch.stat().st_mode & 0o077 == 0, "Expected a private scratch root")
    exe, dll = checked_fixture()
    guard = scratch / "launch.sh"
    require(not guard.is_symlink() and guard.read_bytes() == (HERE / "launch.sh").read_bytes(),
            "Unknown sandbox launcher")
    probe = """import errno, socket, sys
try: open(sys.argv[1], "rb")
except PermissionError: pass
else: raise RuntimeError("User directory must not be readable")
with socket.socket() as s:
    try: s.connect(("127.0.0.1", 1))
    except OSError as err:
        if err.errno not in (errno.EACCES, errno.EPERM): raise
    else: raise RuntimeError("TCP must be denied")
"""
    subprocess.run(["/bin/bash", guard, sys.executable, "-B", "-S", "-I", "-c", probe, ROOT / "README.md"],
                   check=True, timeout=10)
    samples = {}
    for name in sorted(set(CASES) - EXCLUDED):
        samples[name] = invoke(scratch, name, exe, dll)
        print(name, "captured", flush=True)
    output = {"schema": 1, "dll_sha256": DLL_HASH, "host_sha256": HOST_HASH,
              "host_source_sha256": digest((HERE / "fixture.c").read_bytes()),
              "environment": "CrossOver 26.3.0, Win64 SDK test host, no game",
              "cases": samples}
    (LAB / "capture.json").write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
