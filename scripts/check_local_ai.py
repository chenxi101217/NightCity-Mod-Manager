"""Run real offline inference inside the signed app with disposable source files."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile

app = Path(sys.argv[1]).resolve()
resources = app / "Contents/Resources"
runtime = resources / "Runtime"
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    sample = home / "Example.cpp"
    original = ("#include <Windows.h>\nint main() {\n"
                "    DWORD pixelCount = 54;\n    Sleep(27);\n"
                "    auto parentPid = GetCurrentProcessId();\n"
                "    return pixelCount > 0 && parentPid > 0 ? 0 : 1;\n}\n")
    sample.write_text(original)

    def call(command, lang):
        request = dict(command=command, profile="native", source=tmp, sourceFolder=tmp)
        env = {"PATH": "/usr/bin:/bin", "HOME": tmp, "TMPDIR": tmp, "PYTHONHOME": str(runtime),
               "NIGHTCITY_LANG": lang, "NIGHTCITY_PROGRESS": "1"}
        run = subprocess.run([runtime / "bin/python3.14", "-B", "-s", "-S", resources / "bridge.py"],
                             cwd=tmp, env=env, input=json.dumps(request), text=True,
                             capture_output=True, timeout=90)
        if run.returncode:
            raise SystemExit(run.stderr[-1800:] or run.stdout[-1000:])
        result = json.loads(run.stdout)
        if not result["ok"]:
            raise SystemExit(str(result) + run.stderr[-1500:])
        print(result["message"])
        return result

    assert call("local-model-status", "en")["localReady"]
    diff = call("local-preview", "zh")
    assert not diff["blockers"] and "aiDraft" not in diff, diff
    assert sample.read_text() == original
    patch = diff["details"][0]
    print(patch)
    assert "std::uint32_t pixelCount = 54;" in patch
    assert "milliseconds(27)" in patch and "getpid()" in patch
    subprocess.run(["/usr/bin/git", "apply", "--check", "-"], cwd=tmp, input=patch, text=True, check=True)
    subprocess.run(["/usr/bin/git", "apply", "-"], cwd=tmp, input=patch, text=True, check=True)
    subprocess.run(["/usr/bin/clang++", "-std=c++20", "-fsyntax-only", sample], cwd=tmp, check=True)
    sample.write_text("DWORD pixelCount = 54;\nauto fault = GetLastError();\n")
    blocked = call("local-preview", "en")
    assert "Example.cpp:2" in blocked["blockers"] and "aiDraft" not in blocked
    print("Verified standalone offline inference, patch application, C++ syntax and refusal to build incomplete work.")
