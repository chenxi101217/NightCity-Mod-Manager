"""Generate original, deterministic line pairs. No user projects are ingested."""
import json
from pathlib import Path
import random
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "installer"))
from port_prompt import SYSTEM

TYPES = {"DWORD": "std::uint32_t", "WORD": "std::uint16_t", "BYTE": "std::uint8_t",
         "UINT": "std::uint32_t", "BOOL": "std::int32_t", "ULONGLONG": "std::uint64_t",
         "LONGLONG": "std::int64_t"}
NAMES = "index offset stamp epoch count key frame phase scale rate entries size width height slot flags state limit page bytes mask seed status total length capacity delta threshold output stride".split()


def samples(names, seed):
    rng = random.Random(seed)
    for i, name in enumerate(names):
        n = rng.randint(2, 5000)
        for key, value in TYPES.items():
            line = rng.choice([f"{key} {name} = {n % 99};", f"const {key} {name} = {n % 79};",
                               f"{key} {name}{{}};", f"{key} {name};", f"static {key} {name} = 0;",
                               f"{key} {name} = 0;", f"{key} read_{name}() {{", f"{key} {name} = 1;"])
            yield line, line.replace(key, value)
        yield f"Sleep({n});", f"std::this_thread::sleep_for(std::chrono::milliseconds({n}));"
        yield f"auto {name} = GetCurrentProcessId();", f"auto {name} = static_cast<std::uint32_t>(::getpid());"
        yield f"const DWORD {name} = GetCurrentProcessId();", f"const std::uint32_t {name} = static_cast<std::uint32_t>(::getpid());"
        yield f"const auto {name} = _countof({name}List);", f"const auto {name} = std::size({name}List);"
        yield f"ZeroMemory(&{name}, sizeof({name}));", f"std::memset(&{name}, 0, sizeof({name}));"
        yield f"__declspec(dllexport) int {name}() {{", f'__attribute__((visibility("default"))) int {name}() {{'
        yield f"void __cdecl {name}() {{", f"void {name}() {{"
        yield f"auto {name} = std::size(items);", "KEEP"
        yield f"const int {name} = {n};", "KEEP"
        yield f"auto {name} = GetModuleHandleW(nullptr);", "BLOCK"
        yield f"auto {name} = GetCurrentThreadId();", "BLOCK"
        yield f"auto {name} = GetLastError();", "BLOCK"
        yield f"HWND {name} = nullptr;", "BLOCK"


def write(folder, label, pairs):
    rows = [{"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": x},
                           {"role": "assistant", "content": y}]} for x, y in pairs]
    (folder / (label + ".jsonl")).write_text("".join(json.dumps(v) + "\n" for v in rows))
    print(label, len(rows))


if __name__ == "__main__":
    folder = root / ".local-ai/training/data"
    folder.mkdir(exist_ok=True, parents=True)
    train = list(samples(NAMES, 193))
    valid = list(samples(["cursor", "balance", "badge"], 237))
    assert set(dict(train)).isdisjoint(dict(valid))
    random.Random(79).shuffle(train)
    write(folder, "train", train)
    write(folder, "valid", valid)
