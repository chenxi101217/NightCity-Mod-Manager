"""Compare the base model and the adapter on held-out micro tasks."""
from pathlib import Path
import json
import sys
import time

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "installer"))
from port_model import Decoder

EVAL = [
    ("DWORD pixelCount = 54;", "std::uint32_t pixelCount = 54;"),
    ("const BYTE tint = 12;", "const std::uint8_t tint = 12;"),
    ("ULONGLONG lastVisit{};", "std::uint64_t lastVisit{};"),
    ("WORD uiTheme;", "std::uint16_t uiTheme;"),
    ("static BOOL enabled = 0;", "static std::int32_t enabled = 0;"),
    ("UINT maxRows = 21;", "std::uint32_t maxRows = 21;"),
    ("LONGLONG pausedAt = 0;", "std::int64_t pausedAt = 0;"),
    ("Sleep(27);", "std::this_thread::sleep_for(std::chrono::milliseconds(27));"),
    ("Sleep(450);", "std::this_thread::sleep_for(std::chrono::milliseconds(450));"),
    ("auto parentPid = GetCurrentProcessId();", "auto parentPid = static_cast<std::uint32_t>(::getpid());"),
    ("const DWORD thisPid = GetCurrentProcessId();", "const std::uint32_t thisPid = static_cast<std::uint32_t>(::getpid());"),
    ("const auto elements = _countof(records);", "const auto elements = std::size(records);"),
    ("ZeroMemory(&palette, sizeof(palette));", "std::memset(&palette, 0, sizeof(palette));"),
    ("void __cdecl InitTheme() {", "void InitTheme() {"),
    ('__declspec(dllexport) int QueryVersion() {', '__attribute__((visibility("default"))) int QueryVersion() {'),
    ("const int columns = 31;", "KEEP"),
    ("auto rowCount = std::size(pixels);", "KEEP"),
    ("auto worker = GetCurrentThreadId();", "BLOCK"),
    ("auto fault = GetLastError();", "BLOCK"),
    ("HWND panel = nullptr;", "BLOCK"),
    ("auto library = GetModuleHandleW(nullptr);", "BLOCK"),
    ("DWORD GetFrameNumber() const {", "std::uint32_t GetFrameNumber() const {"),
    ("constexpr UINT kWidth = 128;", "constexpr std::uint32_t kWidth = 128;"),
    ("return GetCurrentProcessId();", "return static_cast<std::uint32_t>(::getpid());"),
    ("const auto n = _countof(menuLabels);", "const auto n = std::size(menuLabels);"),
]


if __name__ == "__main__":
    folder = root / ".local-ai"
    for split in ("train", "valid"):
        rows = (folder / "training/data" / (split + ".jsonl")).read_text().splitlines()
        assert not {json.loads(row)["messages"][1]["content"] for row in rows}.intersection(dict(EVAL))
    for label, adapter in [("base", None), ("tuned", Path(sys.argv[1]) if len(sys.argv) > 1 else root / "training/port-lite.safetensors")]:
        start = time.monotonic()
        model = Decoder(folder / "models/base", adapter)
        results = []
        for line, target in EVAL:
            prediction = model.predict(line)
            results.append(dict(line=line, target=target, prediction=prediction, exact=prediction == target))
            if prediction != target:
                print(label, line, repr(prediction[:160]), flush=True)
        print(label, sum(r["exact"] for r in results), "/", len(results), round(time.monotonic()-start, 2), "seconds", flush=True)
        (folder / "logs" / (label + ".json")).write_text(json.dumps(results, indent=2) + "\n")
        del model
