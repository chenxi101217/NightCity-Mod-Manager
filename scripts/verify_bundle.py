"""Reject unresolved or machine-specific libraries in the distributed app."""
from pathlib import Path
import subprocess
import sys

bundle = Path(sys.argv[1]).resolve()
resources = bundle / "Contents/Resources"
for relative in ("mod_library.py", "Runtime/lib/python3.14/lib-dynload/_sqlite3.cpython-314-darwin.so", "dll_export.py", "mod_export.py", "port_contract.py", "port_library.py", "PortTools/red4ext_plugin_check","PortTools/cyberpunk2077_addresses.json",
                 "Licenses/Input-Loader-MIT.txt","behavior_stage.py", "lifecycle.py", "evaluation/lifecycle_oracle.py", "behavior_runtime/Registration.hpp",
                 "behavior_runtime/StateProbe.cpp", "runtime_cache.py", "dll_trial.py", "behavior_project.py", "native_evidence.py", "behavior_model.py", "behavior_choices.py",
                 "behavior_runtime/Transform.hpp", "evaluation/native.py", "evaluation/host.cpp",
                 "evaluation/input_oracle.py", "evaluation/differential.py", "evaluation/windows_trace.json","evaluation/windows_extra.json", "evaluation/target_check.py", "evaluation/platform_evidence.py", "evaluation/run_candidate.py",
                 "evaluation/holdouts.json", "Runtime/lib/python3.14/lib-dynload/pyexpat.cpython-314-darwin.so",
                 "dll_recovery.py", "dll_prompt.py", "PortLite/dll-lite.safetensors",
                 "local_port.py", "port_model.py", "port_prompt.py", "PortLite/port-lite.safetensors",
                 "Runtime/lib/python3.14/mlx/lib/mlx.metallib", "Runtime/lib/python3.14/mlx/lib/libmlx.dylib",
                 "Runtime/lib/python3.14/mlx/core.cpython-314-darwin.so", "Runtime/lib/python3.14/tokenizers/tokenizers.abi3.so",
                 "Licenses/LOCAL_AI.md", "Licenses/MLX-MIT.txt", "Licenses/Apache-2.0.txt",
                 "Runtime/bin/python3.14", "bridge.py", "ai_port.py", "cp2077_mods.py",
                 "i18n.py", "messages.en.json", "en.lproj/InfoPlist.strings",
                 "zh-Hans.lproj/InfoPlist.strings", "Licenses/LICENSE", "Licenses/NOTICE.md",
                 "Licenses/RED4ext-third-party.md", "Licenses/Python.txt", "Licenses/mpdecimal.txt",
                 "Licenses/xz-COPYING.txt", "Licenses/xz-0BSD.txt", "Licenses/zstd.txt",
                 "port-kit/ports/nightcitycheck/manifest.json",
                 "port-kit/ports/nightcitycheck/source/Check.cpp",
                 "Licenses/RED4ext.txt", "Licenses/RED4ext-runtime-third-party.md"):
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
