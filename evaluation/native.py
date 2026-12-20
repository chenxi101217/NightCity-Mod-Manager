"""Native build and loader checks for project-owned, constrained C++ candidates only."""
from hashlib import sha256
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
AREA = ROOT/".local-ai/eval"
LOADER = AREA/"loader"
FLAGS = ["/usr/bin/clang++", "-arch", "arm64", "-std=c++20", "-DRED4EXT_PLATFORM_MACOS", "-DRED4EXT_HEADER_ONLY=",
         "-I"+str(ROOT/"port-kit/sdk/include"), "-O1"]
PINS = {"red4ext_plugin_check": "6e405e3742052e110ec3de99611098da43d966b94a27d349a74f733634c9d7dc",
        "cyberpunk2077_addresses.json": "496d31de37cdc3a6285b3f90db8d1d2150a3ef8c5c0f998dfff15f0b51c097c2"}


def workspace(scratch):
    """Called once before importing the test modules in an app bridge process."""
    global AREA, LOADER
    AREA = scratch.resolve(strict=True)
    LOADER = AREA/"loader"


def run(*args):
    proc = subprocess.run(args, cwd=AREA, text=True, capture_output=True, timeout=90,
                          env={"PATH": "/usr/bin:/bin", "TMPDIR": str(AREA), "HOME": str(AREA)})
    if proc.returncode:
        raise ValueError(f"{args[0]} failed {proc.returncode}: {(proc.stderr or proc.stdout)[-1100:]}")
    return proc.stdout.strip()


def build_host():
    host = AREA/"host"
    run(*FLAGS, ROOT/"evaluation/host.cpp", "-o", host)
    # A different signed module supplies a real dlopen handle to the host.
    build_candidate(ROOT/"port-kit/ports/nightcitycheck/source/Check.cpp",AREA/"peer.dylib")
    return host


def build_candidate(source, target, extras=()):
    run(*FLAGS, "-dynamiclib", "-fvisibility=hidden", source, *extras, "-o", target)
    run("/usr/bin/codesign", "--force", "--sign", "-", target)
    return inspect_candidate(target)


def inspect_candidate(target):
    if run("/usr/bin/lipo", "-archs", target) != "arm64":
        raise ValueError("Expected a thin arm64 dylib")
    run("/usr/bin/codesign", "--verify", "--strict", target)
    names = set(run("/usr/bin/nm", "-gUj", target).splitlines())
    if not {"_Query", "_Supports", "_Main"} <= names:
        raise ValueError("Missing RED4ext entry points")
    for name, digest in PINS.items():
        file = LOADER/name
        if file.is_symlink() or sha256(file.read_bytes()).hexdigest() != digest:
            raise ValueError("Unverified loader fixture: " + name)
    loader = run(LOADER/"red4ext_plugin_check", LOADER/"cyberpunk2077_addresses.json", target)
    # The pinned checker reports a separate address policy for plugins without loader lookups.
    ok = "OK " + str(target)
    notice = f"NOTE {target} carries its own address table; the database check does not apply"
    if loader.splitlines() not in ([ok], [notice, ok]):
        raise ValueError("Loader gate refused or reported exceptions: " + loader)
    return {"address_database": "not applicable" if notice in loader else "checked", "arch": "arm64", "signature": "ad-hoc", "loader": "0.3.0", "sha256": sha256(target.read_bytes()).hexdigest(),
            "exports": sorted(names & {"_Query", "_Supports", "_Main", "_Add"})}


if __name__ == "__main__":
    print(build_host())
    print(build_candidate(ROOT/"port-kit/ports/nightcitycheck/source/Check.cpp", AREA/"negative.dylib"))
