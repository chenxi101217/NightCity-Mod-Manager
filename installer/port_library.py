"""Port discovery, matching and trust for Build 45.

Stdlib + ``cp2077_mods`` only; no Swift/UI imports, no network. Together with
:mod:`port_contract` this is the surface the Build 45 integration consumes.
"""

from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
from zipfile import BadZipFile, ZipFile

import cp2077_mods as mods
import port_contract

_HERE = Path(__file__).resolve().parent
# In a checkout modules live in installer/; in the app bundle they are copied to
# Contents/Resources directly. Resolve the kit next to whichever layout is in use.
BUILTIN_KIT = (_HERE.parent if _HERE.name == "installer" else _HERE) / "port-kit"

_DLL_MAX = 512 * 1024 * 1024
_TEXT_MAX = 8 * 1024 * 1024
_DIGEST_RE = re.compile(r"[0-9a-fA-F]{64}\Z")
# Build 45-50 manifests used the v2 parser.  An unversioned interface pre-dates
# explicit algorithms, so treat it as v2 rather than as the current parser.
_LEGACY_SURFACE_ALGORITHM = "nightcity-native-surface/v2"
_KIND_PRIORITY = {"builtin": 0, "kit": 1, "user": 2}
# Trust is bound to the whole project tree. Only Finder metadata is ignored;
# build inputs under a nested build/ directory (or any other file CMake may
# read) must still invalidate a previously granted trust.
_SKIP_PARTS = frozenset({".DS_Store"})


class PortError(Exception):
    """Raised for invalid ports, kits or archives."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


@dataclass
class PortSource:
    root: Path
    kind: str            # "builtin" | "kit" | "user"
    kit: Path
    label: str           # "内置移植" / "自定义工具包" / "用户移植"
    manifest: dict
    digest: str
    error: str | None = None


@dataclass
class PortNeed:
    plugin_dir: str
    dll_name: str
    dll_sha256: str
    dll_size: int
    interface: dict


@dataclass
class PortMatch:
    need: PortNeed
    source: PortSource
    tier: str            # "exact" | "interface"
    dylib: str
    trusted: bool
    target: str          # "red4ext/plugins/<plugin_dir>/<dylib>"


@dataclass
class Resolution:
    need: PortNeed
    ok: bool
    reason: str          # matched|no_port|needs_trust|changed|invalid_manifest|ambiguous
    match: PortMatch | None = None
    candidates: list = field(default_factory=list)
    needs_trust: bool = False
    trust_digest: str = ""
    message: str = ""


def port_digest(root):
    """SHA-256 over every file in the tree, sorted by POSIX relative path.

    Symlinks are included by their link target (sources containing symlinks
    are rejected by ``_make_source``); directories are not hashed.
    """
    root = Path(root)
    entries = []
    for path in root.rglob("*"):
        parts = path.relative_to(root).parts
        if any(p in _SKIP_PARTS for p in parts):
            continue
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            entries.append((rel, b"L\0" + os.readlink(path).encode("utf-8", "surrogateescape")))
        elif path.is_file():
            entries.append((rel, b"F\0" + path.read_bytes()))
    entries.sort(key=lambda e: e[0])
    h = hashlib.sha256()
    for rel, data in entries:
        h.update(rel.encode("utf-8") + b"\0" + data)
    return h.hexdigest()


def _valid_dylib(name):
    return (
        isinstance(name, str)
        and name.lower().endswith(".dylib")
        and name != ".dylib"
        and "/" not in name
        and "\\" not in name
        and ".." not in name
        and not name.startswith("/")
    )


def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")
    return s or "port"


def _normalize_digests(value):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise PortError("invalid_manifest", "dll_sha256 必须是字符串或列表")
    out = []
    for d in value:
        if not isinstance(d, str) or not _DIGEST_RE.fullmatch(d):
            raise PortError("invalid_manifest", f"dll_sha256 摘要无效：{d!r}")
        out.append(d.lower())
    return out


def _normalize_interface(iface):
    alg = iface.get("algorithm", _LEGACY_SURFACE_ALGORITHM)
    sha = iface.get("sha256")
    cnt = iface.get("count")
    if not isinstance(alg, str):
        raise PortError("invalid_manifest", "interface.algorithm 无效")
    if not isinstance(sha, str) or not _DIGEST_RE.fullmatch(sha):
        raise PortError("invalid_manifest", "interface.sha256 无效")
    if not isinstance(cnt, int) or cnt < 0:
        raise PortError("invalid_manifest", "interface.count 无效")
    return {"algorithm": alg, "sha256": sha.lower(), "count": cnt}


def _empty_interface():
    return {
        "algorithm": port_contract.SURFACE_ALGORITHM,
        "sha256": hashlib.sha256(b"").hexdigest(),
        "count": 0,
    }


def _compute_reference_interface(root):
    ref = root / "reference"
    texts = {}
    if ref.is_dir():
        for p in sorted(ref.rglob("*.reds")):
            if p.is_file() and not p.is_symlink():
                texts[p.relative_to(ref).as_posix()] = p.read_bytes()
    return port_contract.interface_summary(texts)


def normalize_manifest(raw, root):
    """Normalise a legacy v1 or v2 manifest into a uniform dict."""
    if not isinstance(raw, dict):
        raise PortError("invalid_manifest", "manifest 不是 JSON 对象")
    data = dict(raw)

    schema = data.get("schema", 1)
    if schema not in (1, 2):
        raise PortError("invalid_manifest", f"未知的 schema：{schema}")

    plugin = data.get("plugin")
    if not mods.valid_plugin_name(plugin):
        raise PortError("invalid_manifest", f"plugin 名称无效：{plugin!r}", plugin=plugin)

    dylib = data.get("dylib")
    if not _valid_dylib(dylib):
        raise PortError("invalid_manifest", f"dylib 文件名无效：{dylib!r}", dylib=dylib)

    pid = data.get("id") if schema == 2 else None
    if not (isinstance(pid, str) and pid.strip()):
        pid = _slug(root.name)

    digests = _normalize_digests(data.get("dll_sha256"))
    match_raw = data.get("match")
    if isinstance(match_raw, dict) and "dll_sha256" in match_raw:
        digests = _normalize_digests(match_raw.get("dll_sha256"))

    iface = _empty_interface()
    if isinstance(match_raw, dict) and isinstance(match_raw.get("interface"), dict):
        iface = _normalize_interface(match_raw["interface"])
    else:
        ref_iface = _compute_reference_interface(root)
        if ref_iface.get("count", 0) > 0:
            iface = ref_iface

    out = dict(data)
    out["schema"] = schema
    out["plugin"] = plugin
    out["dylib"] = dylib
    out["id"] = pid
    out["dll_sha256"] = list(digests)
    out["match"] = {"dll_sha256": list(digests), "interface": dict(iface)}
    return out


def _make_source(root, kind, kit, label):
    manifest_path = root / "manifest.json"
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return PortSource(root=root, kind=kind, kit=kit, label=label,
                          manifest={}, digest="", error=f"manifest 无法读取：{exc}")
    try:
        manifest = normalize_manifest(raw, root)
    except (PortError, ValueError) as exc:
        return PortSource(root=root, kind=kind, kit=kit, label=label,
                          manifest={}, digest="", error=str(exc))
    # A symlink can make the digested tree differ from what CMake reads (or
    # point outside the project). Imported ports never contain them.
    try:
        if any(path.is_symlink() for path in root.rglob("*")):
            return PortSource(root=root, kind=kind, kit=kit, label=label,
                              manifest=manifest, digest="",
                              error="移植项目包含符号链接，已拒绝。")
    except OSError as exc:
        return PortSource(root=root, kind=kind, kit=kit, label=label,
                          manifest=manifest, digest="", error=f"摘要失败：{exc}")
    try:
        digest = port_digest(root)
    except OSError as exc:
        return PortSource(root=root, kind=kind, kit=kit, label=label,
                          manifest=manifest, digest="", error=f"摘要失败：{exc}")
    return PortSource(root=root, kind=kind, kit=kit, label=label,
                      manifest=manifest, digest=digest, error=None)


def discover_sources(custom_kit=None, project_root=None, *, use_env=True):
    """Discover builtin, custom-kit and user ports, deduped and sorted."""
    if project_root is None:
        project_root = BUILTIN_KIT.parent
    else:
        project_root = Path(project_root)

    result = []
    seen_roots = set()

    def add(ports_dir, kind, kit, label):
        if not ports_dir.is_dir():
            return
        for folder in sorted(ports_dir.iterdir(), key=lambda p: mods.folded(p.name)):
            # Hidden entries include ai_port import leftovers (.staging-*,
            # .backup-*) and must never be treated as installed ports.
            if folder.name.startswith(".") or folder.is_symlink() or not folder.is_dir():
                continue
            root = folder.resolve()
            if root in seen_roots:
                continue
            seen_roots.add(root)
            result.append(_make_source(root, kind, kit, label))

    builtin_kit = project_root / "port-kit"
    add(builtin_kit / "ports", "builtin", builtin_kit, "内置移植")

    custom = custom_kit or (os.environ.get("NIGHTCITY_PORT_KIT") if use_env else None)
    if custom:
        kit = Path(custom).expanduser()
        if not (kit / "ports").is_dir():
            raise PortError("bad_kit", "移植工具包需要 ports 目录")
        add((kit / "ports").resolve(), "kit", kit.resolve(), "自定义工具包")

    add(mods.user_ports_dir(), "user", mods.user_ports_dir().parent, "用户移植")
    return result


def trusted_path():
    return mods.user_ports_dir().parent / "trusted.json"


def _load_trust():
    try:
        data = json.loads(trusted_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_trust(data):
    p = trusted_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".trusted-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def is_trusted(source, trust_digest=None):
    if source.kind == "builtin":
        return True
    if trust_digest and trust_digest == source.digest:
        return True
    entry = _load_trust().get(str(source.root))
    return isinstance(entry, dict) and entry.get("digest") == source.digest


def remember_trust(source):
    data = _load_trust()
    data[str(source.root)] = {"digest": source.digest, "label": source.label}
    _write_trust(data)


def trust_state(source, trust_digest=None):
    if source.kind == "builtin":
        return "trusted"
    if trust_digest and trust_digest == source.digest:
        return "trusted"
    entry = _load_trust().get(str(source.root))
    if isinstance(entry, dict) and entry.get("digest") == source.digest:
        return "trusted"
    if isinstance(entry, dict) and entry.get("digest"):
        return "changed"
    return "needs_trust"


def _hash_stream(z, info):
    if info.file_size > _DLL_MAX:
        raise PortError("oversized", f"DLL 过大：{info.filename}")
    h = hashlib.sha256()
    with z.open(info) as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _plugin_interface(z, reds_members):
    texts = {}
    for info, parts in reds_members:
        if info.file_size > _TEXT_MAX:
            raise PortError("oversized", f"REDscript 文件过大：{'/'.join(parts)}")
        texts["/".join(parts)] = z.read(info).decode("utf-8", "replace")
    return port_contract.interface_summary(texts)


def analyze_zip(zip_path):
    """Return the RED4ext plugins found in a validated ZIP."""
    needs = []
    seen = set()
    try:
        with ZipFile(zip_path) as z:
            members = mods.port_members(z)
            dll_infos = []
            reds_by_plugin = {}
            for info, parts in members:
                low = parts[-1].lower()
                if low.endswith(".dll"):
                    if (len(parts) != 4
                            or parts[0].lower() != "red4ext"
                            or parts[1].lower() != "plugins"):
                        raise PortError(
                            "unsupported_dll",
                            f"DLL 不在标准 RED4ext 插件目录：{'/'.join(parts)}",
                        )
                    dll_infos.append((info, parts))
                elif (low.endswith(".reds") and len(parts) >= 4
                        and parts[0].lower() == "red4ext"
                        and parts[1].lower() == "plugins"):
                    reds_by_plugin.setdefault(mods.folded(parts[2]), []).append((info, parts))

            interface_cache = {}

            def iface_for(key):
                if key not in interface_cache:
                    interface_cache[key] = _plugin_interface(z, reds_by_plugin.get(key, []))
                return interface_cache[key]

            for info, parts in dll_infos:
                plugin_dir = parts[2]
                dll_name = parts[3]
                target = f"red4ext/plugins/{plugin_dir}/{dll_name}"
                key = mods.folded(target)
                if key in seen:
                    raise PortError("duplicate_dll", f"重复的 DLL 目标：{target}")
                seen.add(key)
                needs.append(PortNeed(
                    plugin_dir=plugin_dir,
                    dll_name=dll_name,
                    dll_sha256=_hash_stream(z, info),
                    dll_size=info.file_size,
                    interface=iface_for(mods.folded(plugin_dir)),
                ))
    except PortError:
        raise
    except (BadZipFile, OSError, ValueError) as exc:
        raise PortError("bad_archive", f"无法读取 ZIP：{exc}") from None
    needs.sort(key=lambda n: (mods.folded(n.plugin_dir), mods.folded(n.dll_name)))
    return needs


def resolve(need, sources, trust_digest=None):
    """Resolve one PortNeed against candidate sources."""
    valid = [s for s in sources if getattr(s, "error", None) is None]
    exact = []
    interface = []
    mismatch = False

    for s in valid:
        m = s.manifest or {}
        dll_sha = m.get("dll_sha256") or []
        if need.dll_sha256 in dll_sha:
            iface = (m.get("match") or {}).get("interface") or {}
            need_iface = need.interface or {}
            # A v2 interface digest is not comparable with a v3 one: the v3
            # parser records annotation scopes and more native forms.  An exact
            # DLL match still counts when only the algorithm changed; the
            # interface tier below already requires the current algorithm.
            if (iface.get("count", 0) > 0
                    and need_iface.get("count", 0) > 0
                    and iface.get("algorithm") == need_iface.get("algorithm")
                    and iface.get("sha256") != need_iface.get("sha256")):
                mismatch = True
                continue
            exact.append(s)
        iface = (m.get("match") or {}).get("interface") or {}
        if (iface.get("algorithm") == port_contract.SURFACE_ALGORITHM
                and iface.get("count", 0) > 0
                and iface.get("sha256") == (need.interface or {}).get("sha256")
                and s not in interface):
            interface.append(s)

    tier = "exact" if exact else ("interface" if interface else None)
    pool = exact or interface
    if not pool:
        if mismatch:
            message = (f"缺少匹配的原生插件：{need.plugin_dir}（{need.dll_name}）"
                       f"——摘要匹配但接口不一致。")
        else:
            message = f"缺少匹配的原生插件：{need.plugin_dir}（{need.dll_name}）。"
        return Resolution(need=need, ok=False, reason="no_port", message=message)

    pool = sorted(pool, key=lambda s: (_KIND_PRIORITY.get(s.kind, 3), str(s.root)))
    source = pool[0]
    dylib = source.manifest.get("dylib")
    match = PortMatch(
        need=need,
        source=source,
        tier=tier,
        dylib=dylib,
        trusted=False,
        target=f"red4ext/plugins/{need.plugin_dir}/{dylib}",
    )

    if source.kind == "builtin":
        state = "trusted"
    else:
        state = trust_state(source, trust_digest)
        if state == "trusted" and trust_digest and trust_digest == source.digest:
            remember_trust(source)

    if state == "trusted":
        match.trusted = True
        return Resolution(need=need, ok=True, reason="matched",
                          match=match, candidates=pool)

    reason = "changed" if state == "changed" else "needs_trust"
    return Resolution(
        need=need, ok=False, reason=reason, match=match, candidates=pool,
        needs_trust=True, trust_digest=source.digest,
        message=f"找到匹配的移植（{source.label}），请确认来源可信后再使用。",
    )


def resolve_zip(zip_path, sources, trust_digest=None):
    """Resolve every plugin in a ZIP."""
    return [resolve(need, sources, trust_digest) for need in analyze_zip(zip_path)]
