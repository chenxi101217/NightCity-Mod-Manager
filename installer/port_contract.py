"""REDscript native-surface parser (v3) and digesting, stdlib only.

This module has no project imports and never reads the network. It is the
authoritative contract between the port discovery/matching library and the
Build 45 integration.
"""

from collections.abc import Mapping
import hashlib
from zipfile import BadZipFile, ZipFile

# v3 accepts annotation-scoped members, bodyless/expression-bodied functions,
# importonly types and declarations without semicolons.  For sources using
# those forms the v3 interface digest differs from the v2 parser output.
SURFACE_ALGORITHM = "nightcity-native-surface/v3"

# Digest of the empty byte string; used for the count-0 summary.
_EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()

_MAX_TEXT_BYTES = 8 * 1024 * 1024          # per file
_MAX_ZIP_TEXT_BYTES = 4 * 1024 * 1024      # surface_from_zip total


class ContractError(ValueError):
    """Invalid, ambiguous or oversized redscript input."""


_MODIFIERS = frozenset({
    "public", "private", "protected", "final", "static", "abstract",
    "native", "cb", "exec", "persistent", "importonly",
})
_KINDS = frozenset({"func", "struct", "class", "enum", "let"})
_TYPE_KINDS = frozenset({"struct", "class", "enum"})


def normalize_redscript(text):
    """Strip BOM, normalise newlines, drop comments and collapse whitespace.

    String literals (double quoted, with backslash escapes) are preserved
    verbatim, so ``//``, ``/* */`` and whitespace inside them survive.
    """
    if not isinstance(text, str):
        raise ContractError("输入不是文本")
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            out.append('"')
            i += 1
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    out.append(ch)
                    out.append(text[i + 1])
                    i += 2
                    continue
                if ch == '"':
                    out.append('"')
                    i += 1
                    break
                out.append(ch)
                i += 1
            else:
                raise ContractError("字符串未闭合")
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            _push_space(out)
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            closed = False
            while i + 1 < n:
                if text[i] == "*" and text[i + 1] == "/":
                    i += 2
                    closed = True
                    break
                i += 1
            if not closed:
                raise ContractError("块注释未闭合")
            _push_space(out)
            continue
        if c.isspace():
            _push_space(out)
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out).strip()


def _push_space(out):
    if out and out[-1] != " ":
        out.append(" ")


def _atoms(text):
    """Tokenise normalised text; atoms are (kind, text, start, end)."""
    atoms = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        start = i
        if c == '"':
            i += 1
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if text[i] == '"':
                    i += 1
                    break
                i += 1
            atoms.append(("str", text[start:i], start, i))
            continue
        if c.isalpha() or c == "_":
            while i < n and (text[i].isalnum() or text[i] == "_"):
                i += 1
            atoms.append(("id", text[start:i], start, i))
            continue
        if c == "-" and i + 1 < n and text[i + 1] == ">":
            i += 2
            atoms.append(("punct", "->", start, i))
            continue
        if c.isspace():
            i += 1
            continue
        i += 1
        atoms.append(("punct", c, start, i))
    return atoms


def _skip_to_terminator(atoms, k, terminators, stop_at_declaration=False):
    """Advance from ``k`` to the next terminator at paren depth zero.

    Real-world REDscript omits semicolons between member declarations and
    allows declarations without a body (abstract methods).  When
    ``stop_at_declaration`` is set, a new declaration prefix or annotation at
    depth zero also ends the scan, so a declaration without a semicolon does
    not swallow the next member or the enclosing ``}``.
    """
    n = len(atoms)
    depth = 0
    while k < n:
        a = atoms[k]
        if a[0] == "punct":
            if a[1] in "([":
                depth += 1
            elif a[1] in ")]":
                depth -= 1
            elif depth == 0 and a[1] in terminators:
                return k
            elif stop_at_declaration and depth == 0 and a[1] == "@":
                return k
        elif (stop_at_declaration and depth == 0 and a[0] == "id"
              and a[1] in _MODIFIERS | _KINDS):
            if a[1] in _MODIFIERS and not _decl_start(atoms, k):
                # A run of modifiers with no declaration after it must not
                # make every token re-scan the rest of the file.
                j = k
                while (j < n and atoms[j][0] == "id"
                       and atoms[j][1] in _MODIFIERS):
                    j += 1
                k = j
                continue
            if _decl_start(atoms, k):
                return k
        k += 1
    return k


def _decl_start(atoms, k):
    """Whether a complete declaration prefix begins at atom ``k``.

    This is deliberately shape-aware: an expression such as ``func as Item``
    or an identifier named ``func`` is not enough to start a declaration.
    """
    n = len(atoms)
    while k < n and atoms[k][0] == "punct" and atoms[k][1] == "@":
        q = k + 1
        if q >= n or atoms[q][0] != "id":
            return False
        if q + 1 < n and atoms[q + 1][1] == "(":
            depth = 0
            m = q + 1
            while m < n:
                if atoms[m][1] == "(":
                    depth += 1
                elif atoms[m][1] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                m += 1
            if m >= n:
                return False
            k = m + 1
        else:
            k = q + 1
    j = k
    while j < n and atoms[j][0] == "id" and atoms[j][1] in _MODIFIERS:
        j += 1
    if j >= n or atoms[j][0] != "id" or atoms[j][1] not in _KINDS:
        return False
    kind = atoms[j][1]
    if j + 1 >= n or atoms[j + 1][0] != "id":
        return False
    name = atoms[j + 1][1]
    if kind != "let" and name in _MODIFIERS | _KINDS:
        return False
    if kind == "func":
        return j + 2 < n and atoms[j + 2][1] == "("
    if kind == "let":
        return j + 2 < n and atoms[j + 2][1] == ":"
    return True


def _slice(norm, atoms, a, b):
    """Normalised text between atom ``a`` (exclusive end) and ``b`` (start)."""
    if a >= b:
        return ""
    end = atoms[b][2] if b < len(atoms) else len(norm)
    return norm[atoms[a][3]:end].strip()


def _scope_name(stack):
    for active, name in reversed(stack):
        if active:
            return name
    return ""


def _add(records, seen, kind, scope, name, decl):
    key = (scope, name)
    prev = seen.get(key)
    if prev is not None and prev != decl:
        where = f"{scope}.{name}" if scope else name
        raise ContractError(f"重复声明 {where} 与已有声明冲突")
    seen[key] = decl
    records.append({"kind": kind, "scope": scope, "name": name, "decl": decl})


def _valid_type(text):
    """A type may use nested generic/array/ref brackets but must close them."""
    depth = {"<": 0, "(": 0, "[": 0}
    pairs = {">": "<", ")": "(", "]": "["}
    for ch in text:
        if ch in depth:
            depth[ch] += 1
        elif ch in pairs:
            key = pairs[ch]
            depth[key] -= 1
            if depth[key] < 0:
                return False
    return not any(depth.values())


def _func_decl(norm, atoms, kind_idx, name, scope):
    n = len(atoms)
    k = kind_idx + 2
    if k >= n or atoms[k][1] != "(":
        raise ContractError(f"native 函数缺少参数列表：{name}")
    open_idx = k
    depth = 0
    m = k
    while m < n:
        a = atoms[m]
        if a[0] == "punct":
            if a[1] == "(":
                depth += 1
            elif a[1] == ")":
                depth -= 1
                if depth == 0:
                    break
        m += 1
    if m >= n or depth != 0:
        raise ContractError(f"native 函数参数未闭合：{name}")
    params = _slice(norm, atoms, open_idx, m)
    ret = ""
    r = m + 1
    if r < n and atoms[r][1] == "->":
        e = _skip_to_terminator(
            atoms, r + 1, {";", "{", "}", "="}, stop_at_declaration=True
        )
        # A declaration at end-of-file may legitimately have no trailing
        # semicolon; the surface summary still has all the information.
        ret = _slice(norm, atoms, r, min(e, n))
        if not ret or not _valid_type(ret):
            raise ContractError(f"native 函数返回类型不完整：{name}")
    prefix = f"{scope}." if scope else ""
    if ret:
        return f"{prefix}func {name}({params}) -> {ret}"
    return f"{prefix}func {name}({params})"


def _let_decl(norm, atoms, kind_idx, name, scope):
    n = len(atoms)
    k = kind_idx + 2
    if k >= n or atoms[k][1] != ":":
        raise ContractError(f"native let 缺少类型：{name}")
    e = _skip_to_terminator(
        atoms, k + 1, {";", "}", "="}, stop_at_declaration=True
    )
    typ = _slice(norm, atoms, k, e)
    if not typ or not _valid_type(typ):
        raise ContractError(f"native let 类型不完整：{name}")
    prefix = f"{scope}." if scope else ""
    return f"{prefix}let {name}: {typ}"


def collect_surface(text):
    """Return one record per native declaration, in source order."""
    if not isinstance(text, str):
        raise ContractError("输入不是文本")
    if len(text.encode("utf-8")) > _MAX_TEXT_BYTES:
        raise ContractError("输入超过 8 MiB 上限")
    norm = normalize_redscript(text)
    atoms = _atoms(norm)

    records = []
    seen = {}
    stack = []  # (active: bool, name: str)
    pending = None  # (expected kind, target) from @addField / @addMethod
    i, n = 0, len(atoms)
    while i < n:
        a = atoms[i]
        if a[0] == "punct" and a[1] == "@":
            q = i + 1
            if q >= n or atoms[q][0] != "id":
                pending = None
                i += 1
                continue
            annotation = atoms[q][1]
            end = q + 1
            target = None
            if q + 1 < n and atoms[q + 1][1] == "(":
                depth = 0
                m = q + 1
                while m < n:
                    t = atoms[m][1]
                    if t == "(":
                        depth += 1
                    elif t == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    m += 1
                if m >= n:
                    raise ContractError(f"注解未闭合：@{annotation}")
                end = m + 1
                if annotation in ("addField", "addMethod"):
                    candidate = _slice(norm, atoms, q + 1, m).split(",", 1)[0].strip()
                    if candidate and all(ch.isalnum() or ch in "._<>" for ch in candidate):
                        target = candidate
            if annotation == "addField":
                pending = ("let", target) if target else None
            elif annotation == "addMethod":
                pending = ("func", target) if target else None
            i = end
            continue
        if a[0] == "punct" and a[1] in "([":
            pending = None
            # Parenthesised expressions are not declaration contexts.  Keep a
            # depth counter so a keyword argument such as ``func as Item`` is
            # never mistaken for a declaration.
            depth = 0
            while i < n:
                b = atoms[i]
                if b[0] == "punct" and b[1] in "([":
                    depth += 1
                elif b[0] == "punct" and b[1] in ")]":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
            continue
        if a[0] == "punct" and a[1] == "}":
            pending = None
            if stack:
                stack.pop()
            i += 1
            continue
        if a[0] == "punct" and a[1] == "{":
            pending = None
            stack.append((False, ""))
            i += 1
            continue
        if a[0] != "id":
            pending = None
            i += 1
            continue

        mods = set()
        j = i
        while j < n and atoms[j][0] == "id" and atoms[j][1] in _MODIFIERS:
            mods.add(atoms[j][1])
            j += 1
        if not (j < n and atoms[j][0] == "id" and atoms[j][1] in _KINDS):
            pending = None
            i = j if j > i else i + 1
            continue

        kind = atoms[j][1]
        name = atoms[j + 1][1] if j + 1 < n and atoms[j + 1][0] == "id" else None
        if name is None or (kind != "let" and name in _MODIFIERS | _KINDS):
            # A bare keyword used as an expression (for example a local
            # variable named ``func``) or a malformed prefix such as
            # ``func native`` is not a declaration.
            pending = None
            # Skip the whole modifier/kind run instead of re-scanning its
            # suffix from the next token (which made repeated modifiers
            # quadratic).
            i = j + 1
            continue
        is_native = "native" in mods
        inert = any(not active for active, _ in stack)
        scope = _scope_name(stack)
        if pending is not None and pending[0] == kind and pending[1] and not inert and not scope:
            scope = pending[1]
        pending = None

        if kind in _TYPE_KINDS:
            # ``importonly`` types declare a native surface even though the
            # keyword is not spelled ``native``.
            at_module = (not inert and (is_native or "importonly" in mods)
                         and name is not None and scope == "")
            if at_module:
                _add(records, seen, "type", "", name, f"{kind} {name}")
            k = j + 2 if name is not None else j + 1
            k = _skip_to_terminator(
                atoms, k, {"{", ";", "}"}, stop_at_declaration=True
            )
            if k < n and atoms[k][1] == "{":
                stack.append((at_module, name or ""))
                k += 1
            i = k
            continue

        if kind == "func":
            if not inert and is_native and name is not None:
                _add(records, seen, "func", scope, name,
                     _func_decl(norm, atoms, j, name, scope))
            k = j + 2 if name is not None else j + 1
            k = _skip_to_terminator(
                atoms, k, {";", "{", "}", "="}, stop_at_declaration=True
            )
            if k < n and atoms[k][1] == "{":
                stack.append((False, ""))
                k += 1
            elif k < n and atoms[k][1] == "=":
                k = _skip_to_terminator(
                    atoms, k + 1, {";", "}"}, stop_at_declaration=True
                )
            i = k
            continue

        if kind == "let":
            if not inert and is_native and name is not None:
                _add(records, seen, "let", scope, name,
                     _let_decl(norm, atoms, j, name, scope))
            k = j + 2 if name is not None else j + 1
            k = _skip_to_terminator(
                atoms, k, {";", "}", "="}, stop_at_declaration=True
            )
            i = k
            continue

        i += 1

    if stack:
        raise ContractError("块未闭合")
    return records


def summarize_surface(records):
    """Digest and count the unique declarations (set semantics)."""
    decls = sorted({r["decl"] for r in records})
    payload = "\n".join(decls).encode("utf-8")
    return {
        "algorithm": SURFACE_ALGORITHM,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "count": len(decls),
    }


def interface_summary(reds):
    """Combine records from a mapping of path -> text/bytes into one summary."""
    records = []
    seen = {}
    for path, content in reds.items():
        if isinstance(content, bytes):
            text = content.decode("utf-8", "replace")
        elif isinstance(content, str):
            text = content
        else:
            raise ContractError(f"非文本内容：{path}")
        for rec in collect_surface(text):
            key = (rec["scope"], rec["name"])
            prev = seen.get(key)
            if prev is not None and prev != rec["decl"]:
                where = f"{rec['scope']}.{rec['name']}" if rec["scope"] else rec["name"]
                raise ContractError(f"声明 {where} 在多个文件中冲突")
            if prev is None:
                seen[key] = rec["decl"]
                records.append(rec)
    return summarize_surface(records)


def _safe_parts(name):
    if "\x00" in name:
        raise ContractError(f"不安全的路径：{name!r}")
    name = name.replace("\\", "/")
    if name.startswith("/"):
        raise ContractError(f"不安全的绝对路径：{name!r}")
    parts = name.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ContractError(f"不安全的路径：{name!r}")
    return parts


def surface_from_zip(zip_path, plugin_dir):
    """Summarise every ``*.reds`` under ``red4ext/plugins/<plugin_dir>/``."""
    texts = {}
    total = 0
    try:
        with ZipFile(zip_path) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                parts = _safe_parts(info.filename)
                if len(parts) < 4:
                    continue
                if parts[0].lower() != "red4ext" or parts[1].lower() != "plugins":
                    continue
                if parts[2].lower() != plugin_dir.lower():
                    continue
                if not parts[-1].lower().endswith(".reds"):
                    continue
                if info.file_size > _MAX_TEXT_BYTES:
                    raise ContractError(f"REDscript 文件过大：{info.filename}")
                data = z.read(info)
                total += len(data)
                if total > _MAX_ZIP_TEXT_BYTES:
                    raise ContractError("REDscript 总量超过 4 MiB")
                texts["/".join(parts)] = data.decode("utf-8", "replace")
    except ContractError:
        raise
    except (BadZipFile, OSError, ValueError) as exc:
        raise ContractError(f"无法读取 ZIP：{exc}") from None
    return interface_summary(texts)
