"""Reject unresolved or machine-specific libraries in the distributed app."""
from pathlib import Path
import subprocess
import sys

bundle = Path(sys.argv[1]).resolve()
resources = bundle / "Contents/Resources"
for relative in ("Runtime/bin/python3.14", "bridge.py", "ai_port.py", "cp2077_mods.py",
                 "i18n.py", "messages.en.json", "en.lproj/InfoPlist.strings",
                 "zh-Hans.lproj/InfoPlist.strings", "Licenses/LICENSE", "Licenses/NOTICE.md",
                 "Licenses/RED4ext-third-party.md", "Licenses/Python.txt", "Licenses/mpdecimal.txt",
                 "Licenses/xz-COPYING.txt", "Licenses/xz-0BSD.txt", "Licenses/zstd.txt",
                 "port-kit/ports/nightcitycheck/manifest.json",
                 "port-kit/ports/nightcitycheck/source/Check.cpp"):
    if not (resources / relative).is_file():
        raise SystemExit(f"Missing app resource: {relative}")
if {p.name for p in (resources / "port-kit/ports").iterdir()} != {"nightcitycheck"}:
    raise SystemExit("Unexpected contents in the distributed port kit")
if not (resources / "port-kit/sdk/include/RED4ext/RED4ext.hpp").is_file():
    raise SystemExit("Missing RED4ext SDK headers")
checked = 0
for binary in bundle.rglob("*"):
    if binary.suffix not in {".so", ".dylib"} and binary.name not in {"NightCity", "python3.14"}:
        continue
    if not binary.is_file():
        continue
    listing = subprocess.check_output(["otool", "-L", binary], text=True)
    for line in listing.splitlines()[1:]:
        lib = line.strip().split(" (", 1)[0]
        if lib.startswith(("/usr/lib/", "/System/Library/")):
            continue
        if lib.startswith("@rpath/libswift") and binary.name == "NightCity":
            continue  # Swift system runtime supplied by the deployment target.
        resolved = lib.replace("@loader_path/", str(binary.parent) + "/").replace(
            "@executable_path/", str(binary.parent) + "/")
        if not Path(resolved).is_file() or not Path(resolved).resolve().is_relative_to(bundle):
            raise SystemExit(f"Unresolved library in {binary.name}: {lib}")
    checked += 1
print(f"Verified dependencies for {checked} Mach-O files.")
