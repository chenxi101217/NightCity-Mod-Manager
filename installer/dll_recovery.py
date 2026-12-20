"""Offline, read-only Windows x64 export review. Never load a DLL or evaluate model text."""
from hashlib import sha256
from pathlib import Path
import re
import struct
from zipfile import ZipFile

from i18n import tr
from dll_prompt import SYSTEM

ADAPTER_SHA = "57f5a2d93970dc7214992871dcaf3a175baa8bc49dc62fd5bdd8f4db93c74dcf"
LIMIT = 64 << 20
MAX_INFERENCES = 64
LOADER = {"Main", "Query", "Supports"}


def load_model():
    import local_port
    folder, source = local_port.paths()
    adapter = source.with_name("dll-lite.safetensors")
    if (adapter.is_symlink() or not adapter.is_file() or local_port.mods.digest(adapter) != ADAPTER_SHA
            or not local_port.available(folder, True)):
        raise ValueError(tr("请先下载并校验本地模型，或重新安装完整预览版。"))
    from port_model import Decoder
    return Decoder(folder, adapter, system=SYSTEM)


def exports(data):
    """Bounded PE reader. Map only unambiguous file-backed section ranges."""
    def check(condition):
        if not condition:
            raise ValueError(tr("无法读取此 DLL。仅支持结构完整、导出表较小的 Windows x64 DLL。"))

    def read(fmt, pos):
        check(0 <= pos <= len(data) - struct.calcsize("<" + fmt))
        return struct.unpack_from("<" + fmt, data, pos)

    check(data[:2] == b"MZ")
    nt, = read("I", 60)
    check(nt >= 64 and data[nt:nt+4] == b"PE\0\0")
    arch, count, size, flags = read("HH12xHH", nt + 4)
    opt = nt + 24
    check(arch == 0x8664 and flags & 0x2000 and 1 <= count <= 96 and size >= 120)
    check(read("H", opt)[0] == 0x20B and read("I", opt+108)[0] >= 1)
    start, length = read("II", opt+112)
    end = opt + size + 40 * count
    check(end <= len(data))
    segments = []
    for pos in range(opt+size, end, 40):
        virtual, base, raw, offset, attr = read("IIII12xI", pos+8)
        if not virtual:
            virtual = raw
        check(base >= end and base + virtual <= 2**32)
        check(not raw or (offset >= end and offset + raw <= len(data)))
        check(all(base + virtual <= a or base >= b for a, b, *_ in segments))
        segments.append((base, base+virtual, min(virtual, raw), offset, attr))

    def span(rva, minimum, maximum=None, code=False):
        for base, _, available, offset, attr in segments:
            delta = rva - base
            if 0 <= delta <= available - minimum:
                if code and (not attr & 0x20000000 or attr & 0x80000000):
                    return b""
                pos = offset + delta
                return data[pos:pos+min(available-delta, maximum or minimum)]
        check(False)

    if not start and not length:
        return []
    check(length >= 40 and start + length <= 2**32)
    first, total, named, funcs, names, indices = struct.unpack_from("<6I", span(start, 40), 16)
    check(0 < total <= 512 and named <= 512)
    table = struct.unpack(f"<{total}I", span(funcs, total*4))
    labels = {}
    if named:
        addresses = struct.unpack(f"<{named}I", span(names, named*4))
        for i, ptr in zip(struct.unpack(f"<{named}H", span(indices, named*2)), addresses):
            raw = span(ptr, 1, 256)
            check(i < total and b"\0" in raw and table[i])
            name = raw.split(b"\0", 1)[0].decode("ascii", "replace")
            labels.setdefault(i, []).append(re.sub(r"[^A-Za-z0-9_?@.$-]", "_", name)[:96])
    result = []
    for i, address in enumerate(table):
        if not address:
            continue
        code = b""
        if not start <= address < start + length:
            code = span(address, 1, 24, True)
            # A single direct linker thunk, resolved only within this image.
            if code[:1] == b"\xe9" and len(code) >= 5:
                dest = address + 5 + int.from_bytes(code[1:5], "little", signed=True)
                code = b"" if start <= dest < start+length else span(dest, 1, 24, True)
        result.append(("/".join(labels.get(i, [f"#{first+i}"])), code))
    return result


def decode(b):
    """Recognize complete register-only leaf patterns through RET, never prefixes alone."""
    for raw, asm, expr in (
        ("89c8", "mov eax, ecx", "x"), ("89d0", "mov eax, edx", "y"),
        ("8d0411", "lea eax, [rcx + rdx]", "x+y"), ("31c0", "xor eax, eax", "0"),
        ("33c0", "xor eax, eax", "0"),
        ("89c8f7d0", "mov eax, ecx; not eax", "~x"), ("89c8f7d8", "mov eax, ecx; neg eax", "-x"),
    ):
        if b.startswith(bytes.fromhex(raw + "c3")):
            return asm + "; ret", expr
    for raw, op, sym in (("29d0", "sub", "-"), ("0fafc2", "imul", "*"), ("31d0", "xor", "^"),
                         ("21d0", "and", "&"), ("09d0", "or", "|")):
        if b.startswith(bytes.fromhex("89c8" + raw + "c3")):
            return f"mov eax, ecx; {op} eax, edx; ret", "x" + sym + "y"
    if b[:1] == b"\xb8" and b[5:6] == b"\xc3":
        n = int.from_bytes(b[1:5], "little")
        return f"mov eax, {n}; ret", str(n)
    if b[:2] in (b"\x8d\x41", b"\x8d\x81") and len(b) >= 3:
        end = 3 if b[1] == 65 else 6
        n = int.from_bytes(b[2:end], "little", signed=True)
        asm = f"lea eax, [rcx {'+' if n >= 0 else '-'} {abs(n)}]"
        expr = f"x{n:+}"
        if b[end:end+1] == b"\xc3":
            return asm + "; ret", expr
        if b[end:end+2] == b"\x83\xf0" and b[end+3:end+4] == b"\xc3" and b[end+2] < 128:
            return f"{asm}; xor eax, {b[end+2]}; ret", f"({expr})^{b[end+2]}"
    if b[:3] == b"\x8d\x04\x8d" and b[7:8] == b"\xc3":
        n = int.from_bytes(b[3:7], "little")
        return f"lea eax, [4*rcx + {n}]; ret", f"x*4+{n}"
    if b[:2] == b"\x6b\xc1" and b[3:4] == b"\xc3" and b[2] < 128:
        return f"imul eax, ecx, {b[2]}; ret", f"x*{b[2]}"
    if b[:2] == b"\x89\xc8" and b[5:6] == b"\xc3":
        for raw, op, sym, limit in (("83f0","xor","^",128), ("83c8","or","|",128),
                                    ("83e0","and","&",128), ("c1e0","shl","<<",32), ("c1e8","shr",">>",32)):
            if b[2:4] == bytes.fromhex(raw) and b[4] < limit:
                return f"mov eax, ecx; {op} eax, {b[4]}; ret", f"x{sym}{b[4]}"
    return None


def render(index, expression):
    expr = re.sub(r"\d+", lambda m: m[0]+"u", expression)
    return (f"constexpr std::uint32_t recovered_{index}(std::uint32_t x, std::uint32_t y) noexcept "
            f"{{ return {expr}; }}")


def inputs(path):
    error = tr("请选择单个 DLL 或含 1 至 8 个 DLL 的 ZIP。DLL 合计不得超过 64 MiB。")
    if not path.is_file() or path.is_symlink():
        raise ValueError(error)
    if path.suffix.lower() == ".dll" and path.stat().st_size <= LIMIT:
        with path.open("rb") as f:
            data = f.read(LIMIT+1)
        if len(data) <= LIMIT:
            yield path.name, data
            return
    if path.suffix.lower() != ".zip" or path.stat().st_size > 512 << 20:
        raise ValueError(error)
    # Limit central directory allocations before opening a ZIP.
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 65557))
        tail = stream.read(65557)
        marker = tail.rfind(b"PK\x05\x06")
        if marker < 0 or marker + 22 > len(tail) or (marker >= 20 and tail[marker-20:marker-16] == b"PK\x06\x07"):
            raise ValueError(error)
        count, directory_size = struct.unpack_from("<HI", tail, marker+10)
        if count > 20000 or directory_size > 4 << 20:
            raise ValueError(error)
    with ZipFile(path) as archive:
        members = [m for m in archive.infolist() if m.filename.lower().endswith(".dll")]
        if not 1 <= len(members) <= 8 or sum(m.file_size for m in members) > LIMIT:
            raise ValueError(error)
        for member in members:
            if member.flag_bits & 1 or member.compress_type not in (0, 8):
                raise ValueError(error)
            yield member.filename, archive.read(member)


def references(data):
    """Extract only bounded game-relative config literals as hints. Never open these paths."""
    found = []
    for match in re.finditer(rb"(?:^|\x00)((?:r6|red4ext|engine|archive|mods)[/\\][A-Za-z0-9_./\\-]{1,148}\.(?:xml|ini|json|toml|yaml|yml))(?=\x00)", data, re.I):
        item = match[1].decode("ascii").replace("\\", "/")
        if ".." not in item and item not in found:
            found.append(item)
        if len(found) == 12:
            break
    return found


def analyze(path, factory=load_model):
    details, code = [], []
    model = None
    total = attempts = 0
    for filename, data in inputs(Path(path)):
        digest = sha256(data).hexdigest()
        details.append(re.sub(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "_", filename)[-180:])
        details.append("SHA-256  " + digest)
        rows = exports(data)
        hints = references(data)
        if hints:
            details.append(tr("可能关联的配置文件（仅根据字符串判断，未读取文件）"))
            details.extend("  " + hint for hint in hints)
        if not rows:
            details.append(tr("没有导出函数，无法判断内部逻辑。"))
        total += len(rows)
        for name, body in rows:
            pair = decode(body)
            if LOADER.intersection(name.split("/")):
                reason = tr("加载接口，不计入功能恢复。")
                if name == "Supports" and pair and pair[1].isdigit():
                    reason += " API = " + pair[1]
            elif not pair:
                reason = tr("包含未支持的指令或非代码导出，需要源码。")
            elif attempts >= MAX_INFERENCES:
                reason = tr("已达到本次推理上限。")
            else:
                if model is None:
                    model = factory()
                asm, expected = pair
                attempts += 1
                if model.predict(asm) != expected:
                    reason = tr("模型结果未通过指令核对，已舍弃。")
                else:
                    index = len(code)
                    reason = f"recovered_{index} → {expected}"
                    code.append(f"// SHA-256 {digest} | {name}\n" + render(index, expected))
            details.append(f"{name}  ·  {reason}")
    message = tr("共 {total} 个导出项，模型核对通过 {matched}/{tried} 个候选。未生成可安装插件。").format(
        total=total, matched=len(code), tried=attempts)
    if not attempts:
        message = tr("共 {total} 个导出项，没有可核对的计算函数。未启动模型，未生成插件。").format(total=total)
    if not code:
        details.append(tr("请寻找同版本源码或作者发布的 Mac 版本。"))
    return {"message": message, "details": details, "recoveredCode":
            ("// Review only. ECX = x, EDX = y, low 32 bits of EAX only. ABI unknown.\n"
             "#include <cstdint>\n\n" + "\n\n".join(code) + "\n") if code else None}
