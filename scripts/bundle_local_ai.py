"""Bundle only the two native inference dependencies. Training stays outside the app."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "installer"))
from dll_recovery import ADAPTER_SHA as DLL_SHA
from local_port import ADAPTER_SHA, available

resources = Path(sys.argv[1])
stdlib = resources / "Runtime/lib/python3.14"
site = root / ".local-ai/venv/lib/python3.14/site-packages"
for package, version in (("mlx", "0.32.5"), ("mlx_metal", "0.32.5"), ("tokenizers", "0.23.3")):
    if not (site / f"{package}-{version}.dist-info/METADATA").is_file():
        raise SystemExit(f"Missing {package} {version}. See docs/LOCAL_AI.md.")
for filename in ("local_port.py", "port_prompt.py", "port_model.py", "port_contract.py", "port_library.py", "dll_recovery.py", "dll_prompt.py",
                 "native_evidence.py", "lifecycle.py", "behavior_model.py", "behavior_choices.py", "behavior_project.py", "behavior_stage.py", "runtime_cache.py", "dll_trial.py", "dll_export.py", "mod_export.py"):
    shutil.copy2(root / "installer" / filename, resources / filename)
shutil.copytree(root/"installer/behavior_runtime",resources/"behavior_runtime")
(resources/"evaluation").mkdir()
for filename in ("native.py","lifecycle_oracle.py","input_oracle.py","differential.py","windows_trace.json","windows_extra.json","target_check.py","platform_evidence.py","run_candidate.py","host.cpp","holdouts.json"):
    shutil.copy2(root/"evaluation"/filename,resources/"evaluation"/filename)
# Ship only the pinned offline checker and its database, never the game or a plugin.
from zipfile import ZipFile
sys.path.insert(0, str(root/"evaluation"))
from native import PINS
tools = resources/"PortTools"
tools.mkdir()
offline = os.environ.get("NIGHTCITY_FRAMEWORK_ZIPS")
for name, expected in PINS.items():
    if offline:
        with ZipFile(Path(offline)/"RED4ext-macOS-arm64-0.3.0.zip") as archive:
            rel = "x64/" if name.endswith(".json") else ""
            content = archive.read("RED4ext-macOS-arm64-0.3.0/red4ext/bin/"+rel+name)
    else:
        content = (root/".local-ai/eval/loader"/name).read_bytes()
    if sha256(content).hexdigest() != expected:
        raise SystemExit("Unverified checker dependency: "+name)
    (tools/name).write_bytes(content)

model = resources / "PortLite"
model.mkdir()
adapter = root / "training/port-lite.safetensors"
if sha256(adapter.read_bytes()).hexdigest() != ADAPTER_SHA:
    raise SystemExit("Unverified adapter")
shutil.copy2(adapter, model / adapter.name)
dll_adapter = root / "training/dll-lite.safetensors"
if dll_adapter.is_symlink() or sha256(dll_adapter.read_bytes()).hexdigest() != DLL_SHA:
    raise SystemExit("Unverified DLL adapter")
shutil.copy2(dll_adapter, model / dll_adapter.name)
if os.getenv("NIGHTCITY_INCLUDE_WEIGHTS", "1") == "1":
    base = root / ".local-ai/models/base"
    if not available(base, verify=True):
        raise SystemExit("Missing or invalid weights. See docs/LOCAL_AI.md or set NIGHTCITY_INCLUDE_WEIGHTS=0.")
    for filename in ("tokenizer.json", "model.safetensors"):
        shutil.copy2(base / filename, model / filename)

lib = stdlib / "mlx/lib"
lib.mkdir(parents=True)
shutil.copy2(site / "mlx/lib/mlx.metallib", lib)
for name in ("mlx/lib/libjaccl.dylib", "mlx/lib/libmlx.dylib", "mlx/core.cpython-314-darwin.so",
             "tokenizers/tokenizers.abi3.so"):
    target = stdlib / name
    target.parent.mkdir(exist_ok=True)
    shutil.copy2(site / name, target)
    args = []
    if target.name == "libmlx.dylib":
        args = ["-id", "@loader_path/libmlx.dylib", "-change", "@rpath/libjaccl.dylib", "@loader_path/libjaccl.dylib"]
    elif target.name == "libjaccl.dylib":
        args = ["-id", "@loader_path/libjaccl.dylib"]
    elif target.name.startswith("core."):
        args = ["-change", "@rpath/libmlx.dylib", "@loader_path/lib/libmlx.dylib"]
    else:
        args = ["-id", "@loader_path/tokenizers.abi3.so"]
    subprocess.run(["install_name_tool", *args, target], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", target], check=True)
# The Rust extension supplies the tokenizer. No hub clients or Python packages are imported.
(stdlib / "tokenizers/__init__.py").write_text("from .tokenizers import Tokenizer\n")
for filename in ("_reprlib_fix.py", "__array_api_info.py"):
    shutil.copy2(site / "mlx" / filename, stdlib / "mlx" / filename)
