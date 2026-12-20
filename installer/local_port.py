"""NightCity Port Lite. Generate a reviewable diff without touching source files."""
import difflib
import os
from pathlib import Path
import re
import subprocess
import tempfile

import cp2077_mods as mods
from i18n import tr
from port_prompt import MODEL_ID

HERE = Path(__file__).resolve().parent
BASE = "Qwen2.5-Coder-1.5B-Instruct-4bit"
REV = "b3252a2f97102b1fb1571fec2c9b27219a8536be"
HASHES = {
    "model.safetensors": ("daeab4764fb420d161721791cf2e509e2de81a7af4223646e7bed2bf82c57b58", 868628559),
    "tokenizer.json": ("a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf", 7031673),
}
ADAPTER_SHA = "7fc73482b11d28ceb9dc5dd273586db6ebaa5e76daf0fabbd0329c0072ecdb51"
MAX_LINES = 128


def store():
    return Path.home() / "Library/Application Support/Night City Mod Manager AI/Models" / REV


def available(folder, verify=False):
    return not folder.is_symlink() and all(
        not p.is_symlink() and p.is_file() and p.stat().st_size == size
        and (not verify or mods.digest(p) == sha)
        for name, (sha, size) in HASHES.items() for p in [folder / name])


def paths():
    bundled = HERE / "PortLite"
    if (HERE.parent / "training" / "port-lite.safetensors").is_file() and HERE.name == "installer":
        return HERE.parent / ".local-ai/models/base", HERE.parent / "training/port-lite.safetensors"
    return (bundled if available(bundled) else store()), bundled / "port-lite.safetensors"


def fetch():
    """User-triggered optional download for the small distribution. No project input."""
    dest = store()
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    if dest.is_symlink():
        raise mods.ModError(tr("模型目录不能是符号链接。"))
    for name, (sha, size) in HASHES.items():
        final = dest / name
        if not final.is_symlink() and final.is_file() and mods.digest(final) == sha:
            continue
        with tempfile.TemporaryDirectory(dir=dest) as temp:
            part = Path(temp) / name
            for base in (f"https://huggingface.co/mlx-community/{BASE}/resolve/{REV}/",
                         f"https://modelscope.cn/models/mlx-community/{BASE}/resolve/master/"):
                result = subprocess.run(["/usr/bin/curl", "--disable", "--fail", "--silent", "--location",
                                         "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "10",
                                         "--max-time", "900", "--max-filesize", str(size), "--output", str(part), base + name],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if result.returncode == 0 and part.is_file() and part.stat().st_size == size and mods.digest(part) == sha:
                    part.replace(final)
                    break
            else:
                raise mods.ModError(tr("模型下载失败或校验未通过。请检查网络后重试。"))
    return status(verify=True)


def status(verify=False):
    folder, adapter = paths()
    ready = available(folder, verify) and adapter.is_file() and not adapter.is_symlink() and mods.digest(adapter) == ADAPTER_SHA
    return {"localReady": ready, "message": tr("离线模型已就绪。") if ready else tr("未找到完整的离线模型。")}


def load_model():
    folder, adapter = paths()
    if not status(verify=True)["localReady"]:
        raise mods.ModError(tr("模型文件缺失或校验不一致。请重新获取模型或重新解压应用。"))
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    from port_model import Decoder
    try:
        return Decoder(folder, adapter)
    except (ImportError, RuntimeError, ValueError, OSError) as exc:
        raise mods.ModError(tr("本地推理引擎不可用，请检查 Apple Silicon 和 Metal 支持。")) from exc


# Validate model output against a narrow set of substitutions. A model response
# must preserve every other token, including names, punctuation and literals.
TYPES = {"DWORD": "std::uint32_t", "WORD": "std::uint16_t", "BYTE": "std::uint8_t",
         "UINT": "std::uint32_t", "BOOL": "std::int32_t", "ULONGLONG": "std::uint64_t",
         "LONGLONG": "std::int64_t"}
TYPE_RE = re.compile(r"\b(" + "|".join(TYPES) + r")\b")
CANDIDATE = re.compile(r"\b(?:Sleep|GetCurrentProcessId|ZeroMemory|_countof|__cdecl|__declspec)\b")
UNSUPPORTED = re.compile(r"\b(?:HWND|HINSTANCE|HANDLE|HMODULE|HRESULT|WINAPI|__stdcall|"
                         r"GetCurrentThreadId|GetLastError|GetModuleHandle[AW]?|LoadLibrary[AW]?|"
                         r"GetProcAddress|VirtualAlloc|CreateFile[AW]?|MessageBox[AW]?|"
                         r"GetTickCount(?:64)?|QueryPerformance\w+|GetAsyncKeyState|_WIN32|_WIN64)\b")
WINDOWS_HEADER = re.compile(r'^\s*#\s*include\s*[<"]windows\.h[>"]\s*$', re.I)


def validate(line, proposal):
    if proposal in ("KEEP", "BLOCK", "") or "\n" in proposal or len(proposal) > 512:
        return None
    headers = set()
    expected = line
    if TYPE_RE.search(line):
        expected = TYPE_RE.sub(lambda m: TYPES[m[1]], expected)
        headers.add("cstdint")
    if "GetCurrentProcessId()" in line:
        expected = re.sub(r"(?<![\w.:>])GetCurrentProcessId\(\)", "static_cast<std::uint32_t>(::getpid())", expected)
        headers.update(("cstdint", "unistd.h"))
    if m := re.fullmatch(r"Sleep\(([1-9]\d{0,7})\);", line):
        expected = f"std::this_thread::sleep_for(std::chrono::milliseconds({m[1]}));"
        headers.update(("chrono", "thread"))
    if m := re.fullmatch(r"ZeroMemory\(&(\w+),\s*sizeof\(\1\)\);", line):
        expected = f"std::memset(&{m[1]}, 0, sizeof({m[1]}));"
        headers.add("cstring")
    if "_countof(" in line:
        expected = re.sub(r"(?<![\w.:>])_countof\((\w+)\)", r"std::size(\1)", expected)
        headers.add("iterator")
    expected = expected.replace("__cdecl ", "").replace("__declspec(dllexport)", '__attribute__((visibility("default")))')
    if expected != proposal or expected == line or CANDIDATE.search(proposal) or TYPE_RE.search(proposal):
        return None
    return headers


def _active_lines(text):
    """Mask comments and quoted literals without moving line or column offsets."""
    pattern = re.compile(r"""//[^\r\n]*|/\*.*?(?:\*/|\Z)|"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'""", re.S)
    masked = pattern.sub(lambda m: re.sub(r"[^\r\n]", " ", m[0]), text)
    return masked.splitlines(keepends=True)


def plan_lines(files):
    targets, blocked = [], []
    for path, text in files.items():
        active = _active_lines(text)
        if 'R"' in text or re.search(r"\\\r?\n", text):
            if TYPE_RE.search(text) or CANDIDATE.search(text) or UNSUPPORTED.search(text):
                blocked.append(path)
            continue
        for index, (raw, code) in enumerate(zip(text.splitlines(keepends=True), active)):
            line = code.strip()
            if not line or WINDOWS_HEADER.fullmatch(raw):
                continue
            if not (UNSUPPORTED.search(line) or TYPE_RE.search(line) or CANDIDATE.search(line)):
                continue
            # A trailing comment can be retained verbatim. Skip mixed code and strings.
            if (UNSUPPORTED.search(line) or line.startswith("#") or len(line) > 256
                    or not raw.lstrip().startswith(line) or any(x in line for x in ('"', "'", "<|"))):
                blocked.append(f"{path}:{index+1}")
                continue
            targets.append((path, index, line))
    return targets, blocked


def preview(files, factory=None):
    targets, blocked = plan_lines(files)
    unique = list(dict.fromkeys(line for _, _, line in targets))
    if len(unique) > MAX_LINES:
        raise mods.ModError(tr("待分析的代码行超过 128 行。请选择更小的源码目录。"))
    lines = {name: text.splitlines(keepends=True) for name, text in files.items()}
    headers = {}
    answers = {}
    if unique:
        mods.progress("local-model", 0, len(unique))
        model = (factory or load_model)()
        for n, line in enumerate(unique, 1):
            answers[line] = model.predict(line)
            mods.progress("local-model", n, len(unique))
    changes = 0
    for name, i, line in targets:
        proposal = answers[line]
        required = validate(line, proposal)
        if required is None:
            blocked.append(f"{name}:{i+1}")
            continue
        lines[name][i] = lines[name][i].replace(line, proposal, 1)
        headers.setdefault(name, set()).update(required)
        changes += 1
    revised = dict(files)
    for name, includes in headers.items():
        body = lines[name]
        if not blocked:
            active = _active_lines(files[name])
            body = [s for i, s in enumerate(body)
                    if not (WINDOWS_HEADER.fullmatch(s) and active[i].lstrip().startswith("#"))]
        eol = "\r\n" if "\r\n" in files[name] else "\n"
        additions = "".join(f"#include <{header}>{eol}" for header in sorted(includes)
                            if f"#include <{header}>" not in files[name])
        revised[name] = additions + "".join(body)
    chunks = []
    for name in sorted(files):
        for part in difflib.unified_diff(files[name].splitlines(True), revised[name].splitlines(True),
                                         "a/" + name, "b/" + name):
            chunks.append(part if part.endswith("\n") else part + "\n\\ No newline at end of file\n")
    diff = "".join(chunks)
    return revised, diff, changes, blocked


def propose(request, root=None):
    import ai_port
    if not request.get("sourceFolder"):
        raise mods.ModError(tr("请选择插件的 C++ 源码目录。"))
    if root is not None and request.get("zip"):
        _, _, original, _, _, fingerprint, _ = ai_port.context({**request, "aiDraft": None}, root)
    else:
        original = ai_port.project(Path(request["sourceFolder"]))
        fingerprint = None
    for name in original:
        if "/".join(mods.relative_path(name)) != name:
            raise mods.ModError(tr("不安全的路径 {p0}").format(p0=repr(name)))
    revised, diff, count, blocked = preview(original)
    result = {"message": tr("本地模型建议修改 {n} 行。请审阅差异，原文件保持不变。").format(n=count),
              "details": [diff] if diff else [], "blockers": blocked, "localModel": MODEL_ID}
    if blocked:
        result["message"] = tr("建议修改 {n} 行，另有 {m} 处需要人工检查。未生成可编译草稿。").format(n=count, m=len(blocked))
    elif count == 0:
        result["message"] = tr("未找到轻量模型支持的改动。此结果不能证明插件兼容。")
    elif fingerprint:
        result["aiDraft"] = {"fingerprint": fingerprint, "files": revised}
    return result
