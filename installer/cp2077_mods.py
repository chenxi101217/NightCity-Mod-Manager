#!/usr/bin/env python3
"""Night City Mod Manager CLI for Cyberpunk 2077 on macOS.

Detects game versions dynamically and supports extensible Mac ports under port-kit/ports.
"""

from i18n import tr

import argparse
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
import fcntl
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unicodedata
from uuid import UUID, uuid4
from zipfile import BadZipFile, ZipFile, ZipInfo
from zlib import crc32

# The user can override the default mod source folder.
SOURCE = Path.home() / "Documents" / "CyberpunkMods"
BOTTLES = Path.home() / "Library/Application Support/CrossOver/Bottles"
WIN_EXE = "bin/x64/Cyberpunk2077.exe"
MAC_APP = "Cyberpunk2077.app"
MAC_EXE = f"{MAC_APP}/Contents/MacOS/Cyberpunk2077"
WIN_REFERENCE_VERSION = (3, 0, 88, 46235)  # Displayed for reference only.
RED4EXT_URL = "https://github.com/codeman101/RED4ext-macos/releases"
REDSCRIPT_URL = "https://github.com/jac3km4/redscript/releases"
STATE = ".cp2077-mod-installer"

FRAMEWORKS = {
    "redscript": (("engine/tools/scc.exe", "engine/tools/scc_lib.dll"), ()),
    "red4ext": (("bin/x64/winmm.dll", "red4ext/RED4ext.dll"), ()),
    "cet": (("bin/x64/version.dll", "bin/x64/plugins/cyber_engine_tweaks.asi"), ()),
    "archivexl": (("red4ext/plugins/ArchiveXL/ArchiveXL.dll",), ("red4ext", "redscript")),
    "tweakxl": (("red4ext/plugins/TweakXL/TweakXL.dll",), ("red4ext", "redscript")),
    "codeware": (("red4ext/plugins/Codeware/Codeware.dll",), ("red4ext", "redscript")),
    "input-loader": (("red4ext/plugins/input_loader/input_loader.dll",), ("red4ext",)),
    "mod-settings": (("red4ext/plugins/mod_settings/mod_settings.dll",),
                     ("red4ext", "redscript")),
    "native-settings-ui": (("bin/x64/plugins/cyber_engine_tweaks/mods/nativeSettings/init.lua",),
                           ("cet",)),
    "virtual-atelier": (("r6/scripts/virtual-atelier-full/Version.reds",),
                        ("redscript", "codeware", "archivexl")),
}
MAC_MARKERS = {
    "redscript": ("engine/tools/scc",),
    "red4ext": ("red4ext/RED4ext.dylib", "launch_red4ext.sh"),
    **{name.lower(): (f"red4ext/plugins/{name}/{name}.dylib",)
       for name in ("Codeware", "ArchiveXL", "TweakXL")},
}
WINDOWS_ONLY = {".dll", ".exe", ".asi"}
LAYOUTS = tuple(name.split("/") for name in (
    "archive/pc/mod", "archive/Mac/mod", "r6/scripts", "r6/tweaks", "r6/input",
    "r6/config/redsUserHints", "r6/config/cybercmd", "r6/cache", "engine/tools",
    "engine/config/base", "engine/config/platform/pc", "red4ext/plugins", "red4ext", "bin/x64",
))
EXACT = {name.lower() for markers, _ in FRAMEWORKS.values() for name in markers} | {
    "bin/x64/license", "bin/x64/global.ini",
    "engine/config/base/scripts.ini", "engine/config/platform/pc/input_loader.ini",
    "engine/tools/scc", "r6/cache/inputcontexts.xml", "r6/cache/inputusermappings.xml",
    "red4ext/license.txt", "red4ext/third_party_licenses.txt",
}
SUBTREES = (
    "archive/pc/mod/", "archive/mac/mod/", "r6/scripts/", "r6/tweaks/", "r6/input/",
    "r6/config/redsuserhints/", "r6/config/cybercmd/", "red4ext/plugins/",
    "bin/x64/plugins/cyber_engine_tweaks/",
)


class ModError(Exception):
    pass


class DestinationConflict(ModError):
    def __init__(self, conflicts):
        self.conflicts = list(conflicts.values())
        super().__init__(tr("多个包写入同一个文件 {p0}").format(
            p0="\n".join(row["path"] + " ← " + ", ".join(Path(p).name for p in row["packages"])
                         for row in self.conflicts[:10])))


def progress(phase, completed, total):
    """Emit counts only. CLI output and the bridge response stay unchanged."""
    if not total or os.environ.get("NIGHTCITY_PROGRESS") != "1":
        return
    if completed in (0, total) or completed % max(1, total // 100) == 0:
        print(json.dumps(dict(phase=phase, completed=completed, total=total)), file=sys.stderr, flush=True)


class SetupConflict(ModError):
    """Existing framework files that the manager never installed would be replaced."""



@dataclass
class Package:
    path: Path
    members: list[tuple[ZipInfo, str]] = field(default_factory=list)
    framework: str | None = None
    needs: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)


def folded(name):
    return unicodedata.normalize("NFC", name).casefold()


def relative_path(name):
    name = name.replace("\\", "/")
    parts = name.split("/")
    if any(p in ("", ".", "..") or p.endswith((" ", ".")) or
           any(ord(c) < 32 or c in ':<>|"*?' for c in p) for p in parts):
        raise ModError(tr("不安全的路径 {p0}").format(p0=repr(name)))
    return parts


def payload_path(parts):
    for index in range(len(parts)):
        for prefix in LAYOUTS:
            length = len(prefix)
            if [p.lower() for p in parts[index:index + length]] != [p.lower() for p in prefix]:
                continue
            candidate = "/".join(prefix + parts[index + length:])
            lower = candidate.lower()
            if lower in EXACT or lower.startswith(SUBTREES):
                return candidate
    return None


PARTIAL_MARKER = "NIGHTCITY-INCOMPLETE.txt"
# English UI must not leak full-width Chinese punctuation between list items.
SEP_LIST = ", " if os.environ.get("NIGHTCITY_LANG", "zh").lower().startswith("en") else "、"
SEP_ERR = "; " if os.environ.get("NIGHTCITY_LANG", "zh").lower().startswith("en") else "；"


def inspect(path, *, identify_frameworks=True):
    return _inspect_members(path, identify_frameworks=identify_frameworks)


def _inspect_members(path, *, identify_frameworks=True, staged_paths=None, manual_export=False):
    """Scan ZIP names or a private, in-memory mapping of numbered staging slots.

    The regular archive entry point never reads a path mapping from the archive.
    """
    if staged_paths is not None and not isinstance(path, BytesIO):
        raise ModError(tr("预览后文件状态发生变化，请重新预览再安装。"))
    package = Package(path)
    with ZipFile(path) as archive:
        files = archive.infolist()
        if len(files) > 50_000 or sum(i.file_size for i in files) > 40 * 1024**3:
            raise ModError(tr("压缩包太大 {p0}").format(p0=path.name))
        if staged_paths is not None:
            if [info.orig_filename for info in files] != [f"slot-{i}.bin" for i in range(len(staged_paths))]:
                raise ModError(tr("预览后文件状态发生变化，请重新预览再安装。"))
        names = set()
        for index, info in enumerate(files):
            if info.is_dir():
                continue
            parts = relative_path(info.orig_filename if staged_paths is None else staged_paths[index])
            if "__MACOSX" in parts or parts[-1] == ".DS_Store" or parts[-1].startswith("._"):
                continue
            mode = stat.S_IFMT(info.external_attr >> 16)
            if mode not in (0, stat.S_IFREG) or info.flag_bits & 1:
                raise ModError(tr("{p0} 包含加密文件、符号链接或特殊文件").format(p0=path.name))
            lower = "/".join(parts).lower()
            if folded(parts[-1]) == folded(PARTIAL_MARKER):
                package.errors.append(tr("此包仅供移植使用，无法安装。"))
                continue
            target = payload_path(parts)
            if manual_export:
                from runtime_cache import ROUTE_PATH, ROUTE_BYTES
                if ("/".join(parts)==ROUTE_PATH and info.file_size==len(ROUTE_BYTES)
                        and archive.read(info)==ROUTE_BYTES):
                    target=ROUTE_PATH
            if staged_paths is not None:
                from runtime_cache import ROUTE_PATH
                if "/".join(parts) == ROUTE_PATH:
                    target = ROUTE_PATH
            if target is None:
                if not re.match(r"^(readme|license|changelog|credits|notice)(\.|$)", parts[-1], re.I):
                    package.errors.append(tr("无法识别安装位置 {p0}").format(p0=info.filename))
                continue
            key = folded(target)
            if key in names:
                raise ModError(tr("{p0} 有重复目标 {p1}").format(p0=path.name, p1=target))
            names.add(key)
            package.members.append((info, target))
            suffix = PurePosixPath(key).suffix
            if suffix == ".archive":
                with archive.open(info) as resource:
                    if resource.read(4) != b"RDAR":
                        package.errors.append(tr("无法识别 REDengine 资源头 {p0}").format(p0=target))
            if suffix == ".reds":
                package.needs.add("redscript")
                if info.file_size <= 512 * 1024:
                    source = archive.read(info).decode("utf-8", "replace")
                    if re.search(r"^\s*import\s+Codeware\.", source, re.M):
                        package.needs.add("codeware")
                    if re.search(r"^\s*import\s+ModSettings\b", source, re.M):
                        package.needs.add("mod-settings")
            if suffix == ".xl":
                package.needs.add("archivexl")
            if key.startswith("r6/tweaks/"):
                package.needs.add("tweakxl")
            if key.startswith("r6/input/"):
                package.needs.add("input-loader")
            if key.startswith("bin/x64/plugins/cyber_engine_tweaks/mods/"):
                package.needs.add("cet")
            if key.startswith("red4ext/plugins/") and suffix in (".dll", ".dylib"):
                package.needs.add("red4ext")
    for framework, (markers, deps) in (FRAMEWORKS.items() if identify_frameworks else ()):
        if all(folded(marker) in names for marker in markers):
            if package.framework:
                raise ModError(tr("{p0} 混装了多个前置，请使用各自的发行包").format(p0=path.name))
            package.framework = framework
            package.needs.update(deps)
            package.needs.discard(framework)
    if not package.members:
        package.errors.append(tr("没有找到可安装文件"))
    return package


def game_path(root, rel):
    path = root
    for part in relative_path(rel):
        path /= part
        if path.is_symlink():
            raise ModError(tr("游戏目录内检测到符号链接 {p0}").format(p0=path))
    return path


def find_game(profile, choice):
    if choice:
        root = choice.expanduser().resolve(strict=True)
        return root.parent if root.suffix.lower() == ".app" else root
    if profile == "crossover":
        candidates = sorted(BOTTLES.glob("*/drive_c/Program Files (x86)/Steam/"
                                         "steamapps/common/Cyberpunk 2077"))
        installed = [p for p in candidates if (p / WIN_EXE).is_file()]
    else:
        steam = Path.home() / "Library/Application Support/Steam"
        libraries = {steam}
        config = steam / "steamapps/libraryfolders.vdf"
        if config.is_file():
            libraries.update(Path(p) for p in re.findall(r'"path"\s+"([^"]+)"', config.read_text()))
        candidates = sorted(p / "steamapps/common/Cyberpunk 2077" for p in libraries)
        installed = [p for p in candidates if (p / MAC_EXE).is_file()]
    if len(installed) == 1:
        return installed[0].resolve()
    if not installed and len(candidates) == 1 and candidates[0].is_dir():
        return candidates[0].resolve()
    raise ModError(tr("没有找到唯一的游戏目录，请用 --game 指定"))


def windows_version(path):
    # VS_FIXEDFILEINFO lives in the PE resource section.
    with path.open("rb") as handle:
        header = handle.read(64)
        if len(header) < 64 or header[:2] != b"MZ":
            return None
        handle.seek(struct.unpack_from("<I", header, 60)[0])
        pe = handle.read(24)
        if len(pe) != 24 or pe[:4] != b"PE\0\0":
            return None
        machine, sections = struct.unpack_from("<HH", pe, 4)
        if machine != 0x8664 or sections > 96:
            return None
        handle.seek(struct.unpack_from("<H", pe, 20)[0], os.SEEK_CUR)
        entries = handle.read(sections * 40)
        for section in range(0, len(entries) - 39, 40):
            if entries[section:section + 8].rstrip(b"\0") != b".rsrc":
                continue
            size, offset = struct.unpack_from("<II", entries, section + 16)
            handle.seek(offset)
            resource = handle.read(min(size, 32 * 1024**2))
            match = re.search(rb"\xbd\x04\xef\xfe\x00\x00\x01\x00(.{8})", resource, re.S)
            if match:
                high, low = struct.unpack("<II", match.group(1))
                return high >> 16, high & 65535, low >> 16, low & 65535
    return None


def macho_uuid(path):
    """Read the uppercase LC_UUID from a thin arm64 Mach-O. Return None if unavailable."""
    try:
        with path.open("rb") as handle:
            header = handle.read(32)
            if len(header) < 32 or header[:4] != b"\xcf\xfa\xed\xfe":
                return None
            count = struct.unpack_from("<I", header, 16)[0]
            handle.seek(32)
            for _ in range(count):
                command = handle.read(8)
                if len(command) < 8:
                    return None
                kind, size = struct.unpack_from("<II", command)
                if kind == 0x1B and size >= 24:
                    return str(UUID(bytes=handle.read(16))).upper()
                handle.seek(size - 8, os.SEEK_CUR)
        return None
    except OSError:
        return None


def plist_version(path):
    """Read the version from XML Info.plist without requiring the pyexpat module."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        for key in ("CFBundleShortVersionString", "CFBundleVersion"):
            match = re.search(rf"<key>{key}</key>\s*<string>([^<]*)</string>", text)
            if match and match.group(1).strip():
                return match.group(1).strip()
        return None
    except OSError:
        return None


def native_game_info(root):
    """Read the native bundle version and executable UUID."""
    version = plist_version(root / f"{MAC_APP}/Contents/Info.plist")
    return {"version": version, "uuid": macho_uuid(root / MAC_EXE)}


def red4ext_info(root):
    """Read the RED4ext-macos loader version and supported game version and UUID."""
    info = {"loader": None, "supported_version": None, "supported_uuid": None}
    version_file = root / "red4ext/VERSION"
    if version_file.is_file():
        info["loader"] = version_file.read_text(encoding="utf-8").strip()
    db = root / "red4ext/bin/x64/cyberpunk2077_addresses.json"
    if db.is_file():
        try:
            data = json.loads(db.read_text(encoding="utf-8"))
            info["supported_version"] = data.get("game_version")
            info["supported_uuid"] = str(data.get("uuid") or "").upper() or None
        except (ValueError, OSError):
            pass
    if info["supported_uuid"] is None:
        build = root / "red4ext/BUILD_INFO.json"
        if build.is_file():
            try:
                data = json.loads(build.read_text(encoding="utf-8"))
                info["loader"] = info["loader"] or str(data.get("version"))
                info["supported_version"] = data.get("game_version")
                info["supported_uuid"] = str(data.get("game_uuid") or "").upper() or None
            except (ValueError, OSError):
                pass
    return info


def support_verdict(game_info, red4ext):
    """Return the compatibility status and a localized message. The executable UUID determines compatibility."""
    if not red4ext["supported_uuid"]:
        return "missing", tr("未安装 RED4ext（或缺少地址库），Mod 无法加载")
    if game_info.get("uuid") and red4ext["supported_uuid"] != game_info["uuid"]:
        return "mismatch", (
            tr("RED4ext {p0} 支持游戏 {p1}，当前游戏 {p2}——版本不匹配，需等待 RED4ext 新版本").format(p0=red4ext['loader'] or tr("未知版本"), p1=red4ext['supported_version'] or tr("未知"), p2=game_info.get('version') or tr("未知版本")))
    return "ok", (tr("RED4ext {p0} 与游戏 {p1} 匹配").format(p0=red4ext['loader'] or '?', p1=game_info.get('version') or red4ext['supported_version'] or tr("未知")))


def state_file(state):
    return game_path(state, "state.json")


def read_state(state):
    path = state_file(state)
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def write_state(state, profile, game_info):
    data = read_state(state)
    data[profile] = {"uuid": game_info.get("uuid"), "version": game_info.get("version")}
    write_json(state_file(state), data)


def drift_message(state, profile, game_info):
    """Report a game version change since the last recorded install, or return None."""
    previous = read_state(state).get(profile) or {}
    if not previous or not game_info.get("uuid"):
        return None
    if previous.get("uuid") != game_info.get("uuid"):
        previous_text = previous.get("version") or tr("未知版本")
        return (tr("检测到游戏已更新：上次记录 {p0}，当前 {p1}。请先更新 RED4ext 等前置，重新下载适配新版游戏的 Mod，再重新安装。").format(p0=previous_text, p1=game_info.get('version') or tr("未知版本")))
    return None


def installed_plugins(root):
    plugins = {}
    base = root / "red4ext/plugins"
    if base.is_dir():
        for folder in sorted(p for p in base.iterdir() if p.is_dir()):
            dylibs = [p.name for p in sorted(folder.glob("*.dylib"))]
            plugins[folder.name] = dylibs
    return plugins


def injection_ready(root):
    """Check whether the native executable has the entitlements required by RED4ext."""
    binary = root / MAC_EXE
    if not binary.is_file():
        return False
    check = subprocess.run(["/usr/bin/codesign", "-d", "--entitlements", "-", "--xml", str(binary)],
                           capture_output=True, text=True, check=False)
    return check.returncode == 0 and "allow-unsigned-executable-memory" in check.stdout


def check_game(root, profile):
    """Validate the game installation and return its executable path and version information."""
    if profile == "crossover":
        binary = game_path(root, WIN_EXE)
        archives = root / "archive/pc/content"
        missing = []
        if not binary.is_file():
            missing.append(WIN_EXE)
        if not any(archives.glob("*.archive")):
            missing.append("archive/pc/content/*.archive")
        if missing:
            raise ModError(tr("游戏本体不完整。请先在 CrossOver 的 Steam 中安装或验证游戏。缺少 ")
                           + SEP_LIST.join(missing))
        version = windows_version(binary)
        info = {"version": ".".join(map(str, version)) if version else None, "uuid": None}
        return binary, info
    binary = game_path(root, MAC_EXE)
    if not binary.is_file():
        raise ModError(tr("缺少原生游戏主程序 {p0}；原生配置使用 Steam Mac 版（若 Steam 正在更新，请等待更新完成后再试）").format(p0=MAC_EXE))
    if platform.machine() != "arm64":
        raise ModError(tr("原生配置需要 Apple Silicon 和 arm64 Python"))
    info = native_game_info(root)
    if info["uuid"] is None:
        raise ModError(tr("无法读取游戏主程序 UUID；游戏可能正在更新中，请等待 Steam 更新完成"))
    return binary, info


def mac_dependency(root, name):
    markers = MAC_MARKERS.get(name)
    if not markers:
        raise ModError(tr("原生配置尚未验证前置 {p0}；可使用 CrossOver 配置").format(p0=name))
    for marker in markers:
        path = game_path(root, marker)
        if not path.is_file() or not path.stat().st_size:
            raise ModError(tr("缺少 Mac 前置 {p0} → {p1}。请在游戏版本下选择「首次配置 Mac 前置」，完成后重新预览。").format(p0=name, p1=marker))
        if marker.endswith(".dylib") or marker.endswith("/scc"):
            info = subprocess.run(["/usr/bin/file", "-b", str(path)], capture_output=True, text=True)
            if "Mach-O" not in info.stdout or "arm64" not in info.stdout:
                raise ModError(tr("前置缺少 macOS arm64 代码 {p0}").format(p0=marker))
        if marker.endswith((".sh", "/scc")) and not os.access(path, os.X_OK):
            raise ModError(tr("前置文件没有执行权限 {p0}").format(p0=marker))


# Upstream assets for the Steam Apple Silicon build. Keep URLs and hashes paired.
NATIVE_GAME_UUID = "7D7382D0-EADD-36F0-BA1C-CEBEC1D5BEBC"
NATIVE_RELEASES = (
    ("https://github.com/jac3km4/redscript/releases/download/v0.5.32/redscript-v0.5.32-macos.zip",
     "b9df6cc0144d786dff9590eb6db913d20744055ab694e52fc8c4584eaee39a8a", ""),
    ("https://github.com/codeman101/RED4ext-macos/releases/download/v0.3.0/RED4ext-macOS-arm64-0.3.0.zip",
     "135482a1c680de13bdb0b7b2d93b902faab1c6d98b5c61624826eea35f33dd1c", "RED4ext-macOS-arm64-0.3.0/"),
)
# Additional rollback destinations used exclusively by the verified native setup.
NATIVE_SETUP_PATHS = {
    MAC_EXE, "engine/tools/libscc_lib.dylib", "launch_modded.sh", "launch_red4ext.sh",
    "red4ext/BUILD_INFO.json", "red4ext/RED4ext.dylib", "red4ext/VERSION", "red4ext/config.ini",
    "red4ext/THIRD_PARTY_LICENSES.md", "red4ext/LICENSE.txt", "red4ext/bin/red4ext_plugin_check",
    "red4ext/bin/x64/cyberpunk2077_addresses.json", "red4ext/macos/scripts/codesign_macos.sh",
    "red4ext/macos/scripts/install_macos.sh", "red4ext/macos/scripts/red4ext_entitlements.plist",
}


UPSTREAM_API = {
    "redscript": "https://api.github.com/repos/jac3km4/redscript/releases/latest",
    "RED4ext-macos": "https://api.github.com/repos/codeman101/RED4ext-macos/releases/latest",
}


def pinned_framework_versions():
    """Tags of the framework packages this app release is pinned to."""
    pinned = {}
    for url, _checksum, _wrapper in NATIVE_RELEASES:
        name = url.rsplit("/", 1)[1]
        if name.startswith("redscript-"):
            pinned["redscript"] = name[len("redscript-"):].removesuffix("-macos.zip")
        elif name.startswith("RED4ext-macOS"):
            pinned["RED4ext-macos"] = name.rsplit("-", 1)[-1].removesuffix(".zip")
    return pinned


def upstream_versions():
    """Best-effort latest upstream releases; unreachable entries become None."""
    result = {}
    for name, api in UPSTREAM_API.items():
        run = subprocess.run(["/usr/bin/curl", "--disable", "--silent", "--fail", "--location",
                              "--connect-timeout", "5", "--max-time", "8",
                              "--header", "Accept: application/vnd.github+json", api],
                             capture_output=True, text=True)
        if run.returncode:
            result[name] = None
            continue
        try:
            data = json.loads(run.stdout)
            result[name] = {"tag": data.get("tag_name"), "url": data.get("html_url")}
        except (ValueError, AttributeError):
            result[name] = None
    return result


def native_setup_manifest(source):
    """Optional admin-provided package list (native-setup/manifest.json).
    Lets newer upstream frameworks be used without an app update."""
    path = source / "native-setup" / "manifest.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ModError(tr("native-setup/manifest.json 无法解析。")) from None
    packages = data.get("packages") if isinstance(data, dict) else None
    if not isinstance(packages, list) or not packages:
        raise ModError(tr("native-setup/manifest.json 缺少 packages 列表。"))
    plan = []
    for item in packages:
        if not isinstance(item, dict):
            raise ModError(tr("native-setup/manifest.json 的条目无效。"))
        name = item.get("file")
        checksum = item.get("sha256")
        wrapper = item.get("wrapper") or ""
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,120}\.zip", name) \
                or not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", checksum) \
                or not isinstance(wrapper, str):
            raise ModError(tr("native-setup/manifest.json 的条目无效。"))
        local = source / "native-setup" / name
        if not local.is_file():
            raise ModError(tr("native-setup 中缺少 {name}").format(name=name))
        plan.append((local, checksum.lower(), wrapper))
    declared_uuid = data.get("game_uuid")
    return plan, declared_uuid


def managed_framework_files(root):
    """Recorded content of active framework transactions, including older journals."""
    state = game_path(root, STATE)
    managed = {}
    if state.is_dir():
        for journal in state.glob("*/journal.json"):
            if not re.fullmatch("[0-9a-f]{32}", journal.parent.name):
                continue
            data = read_journal(game_path(state, journal.parent.name + "/journal.json"), metadata_only=True)
            if not data or data.get("status") != "installed":
                continue
            rows = [row for row in data.get("files", []) if isinstance(row, dict)]
            if not any(row.get("path") in (MAC_EXE, "launch_red4ext.sh") for row in rows):
                continue
            for row in rows:
                managed.setdefault(row.get("path"), set()).add(row.get("new"))
    return managed


def setup_tracked(root):
    return bool(managed_framework_files(root))


def setup_cache_dir():
    """Verified download cache so repeat setups do not hit the network again."""
    return Path.home() / "Library/Application Support/Night City Mod Manager AI/native-setup"


def download_release(url, target, label):
    """Download with resume support; returns True when target exists and is complete."""
    part = target.with_suffix(target.suffix + ".part")
    for attempt in (1, 2):
        args = ["/usr/bin/curl", "--disable", "--fail", "--silent", "--show-error", "--location",
                "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "20",
                "--max-time", "1800", "--speed-limit", "128", "--speed-time", "60",
                "--retry", "2", "--retry-delay", "2", "--continue-at", "-",
                "--write-out", "%{http_code}", "--output", str(part), url]
        run = subprocess.run(args, capture_output=True, text=True)
        if run.returncode == 0 and part.is_file():
            part.replace(target)
            return True
        # Range ignored or rejected. Restart only the unverified transfer.
        if run.returncode in (33, 36) or (run.returncode == 22 and (run.stdout or "").strip() == "416"):
            part.unlink(missing_ok=True)
        if attempt == 2:
            return False
        print(tr("下载中断，正在重试：{name}").format(name=label))
        print(tr("剩余部分会从断点继续。"))
    return False


def fetch_framework(url, destination, checksum, cache):
    """Keep interrupted transfers across launches, separate from verified ZIPs."""
    name = destination.name
    directory = cache or destination.parent
    transfer = directory / f".{name}.{checksum}.download"
    part = transfer.with_suffix(".download.part")
    lockfile = directory / ".downloads.lock"
    with os.fdopen(os.open(lockfile, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ModError(tr("另一个窗口正在下载前置包，请稍后重试。"))
        for item in (transfer, part):
            if item.is_symlink() or (item.exists() and (not item.is_file() or item.stat().st_nlink != 1)):
                raise ModError(tr("无法使用下载缓存，请检查目录：{path}").format(path=directory))
        if part.is_file() and digest(part) == checksum:
            part.replace(transfer)
        if not transfer.is_file() or digest(transfer) != checksum:
            transfer.unlink(missing_ok=True)
            if not download_release(url, transfer, name):
                if cache is None:
                    raise ModError(tr("下载中断且缓存不可写。请检查网络或使用离线包。"))
                raise ModError(tr("无法下载 {name}。可稍后重试（会从断点继续），或把发行 ZIP 放入"
                                  "来源目录的 native-setup 文件夹，或放入缓存目录：{cache}")
                               .format(name=name, cache=cache))
        if digest(transfer) != checksum:
            transfer.unlink()
            raise ModError(tr("前置包 SHA-256 不匹配：{name}。请重新获取该文件后重试。").format(name=name))
        if cache is None:
            transfer.replace(destination)
        else:
            transfer.replace(cache / name)
            shutil.copyfile(cache / name, destination)


def cache_verified_archive(archive, cached):
    if cached is None:
        return
    try:
        with tempfile.TemporaryDirectory(dir=cached.parent) as folder:
            staged = Path(folder) / "verified"
            shutil.copyfile(archive, staged)
            staged.replace(cached)
    except OSError:
        pass  # Caching a verified local ZIP is optional.


def setup_native(root, source, profile, takeover=False, trust_manifest=False):
    if profile != "native":
        raise ModError(tr("首次配置仅适用于 Steam Mac 原生版。"))
    binary, game = check_game(root, profile)
    manifest = native_setup_manifest(source) if trust_manifest else None
    if trust_manifest and manifest is None:
        raise ModError(tr("找不到选定的离线清单。"))
    if manifest is not None:
        plan, declared_uuid = manifest
        if declared_uuid and str(declared_uuid).upper() != str(game["uuid"]).upper():
            raise ModError(tr("离线清单声明游戏 UUID {p0}，当前游戏为 {p1}，不匹配。")
                           .format(p0=declared_uuid, p1=game["uuid"]))
        if not declared_uuid and game["uuid"] != NATIVE_GAME_UUID:
            raise ModError(tr("当前游戏 UUID 与支持版本不同。若离线清单中的前置已适配此游戏，"
                              "请在 native-setup/manifest.json 中填写 game_uuid。"))
    else:
        plan = None
        if game["uuid"] != NATIVE_GAME_UUID:
            raise ModError(tr("首次配置支持 Steam Mac 2.5.0，当前游戏 UUID 不匹配。"
                              "若上游已发布适配新游戏版的 Mac 前置，可在来源目录的 native-setup/ 中放入"
                              "两个前置 ZIP 和 manifest.json（含 packages 与 game_uuid）离线安装。"
                              "上游：{p0} · {p1}").format(p0=REDSCRIPT_URL, p1=RED4EXT_URL))
    with tempfile.TemporaryDirectory(prefix="nightcity-setup-") as temp:
        work = Path(temp)
        stage = work / "game"
        staged_binary = stage / MAC_EXE
        staged_binary.parent.mkdir(parents=True)
        shutil.copy2(binary, staged_binary)
        original_hash = digest(staged_binary)
        paths = []
        cache = setup_cache_dir()
        try:
            cache.mkdir(parents=True, exist_ok=True)
            if cache.is_symlink() or not os.access(cache, os.W_OK):
                cache = None
        except OSError:
            cache = None
        if plan is not None:
            print(tr("使用离线清单中的前置包（{count} 个）。").format(count=len(plan)))
            releases = [(None, checksum, wrapper, local) for local, checksum, wrapper in plan]
        else:
            releases = [(url, expected_hash, wrapper,
                         source / "native-setup" / url.rsplit("/", 1)[1])
                        for url, expected_hash, wrapper in NATIVE_RELEASES]
        total = len(releases)
        for index, (url, expected_hash, wrapper, offline) in enumerate(releases, 1):
            progress("frameworks", index - 1, total)
            name = Path(offline).name
            archive_path = work / name
            cached = cache / name if cache is not None else None
            if offline.is_file():
                print(tr("使用本地前置包（来源目录）：{name}").format(name=name))
                shutil.copyfile(offline, archive_path)
            elif url is None:
                raise ModError(tr("找不到选定的离线清单。"))
            elif cached is not None and not cached.is_symlink() and cached.is_file() and digest(cached) == expected_hash:
                print(tr("使用已缓存的前置包（无需下载）：{name}").format(name=name))
                shutil.copyfile(cached, archive_path)
            else:
                print(tr("正在下载前置包 {index}/{total}：{name}").format(index=index, total=total, name=name))
                print(tr("首次配置需要下载约 10–60 MB；下载支持断点续传，之后的配置会复用本地缓存。"))
                fetch_framework(url, archive_path, expected_hash, cache)
            if digest(archive_path) != expected_hash:
                raise ModError(tr("前置包 SHA-256 不匹配：{name}。请重新获取该文件后重试。").format(name=name))
            if offline.is_file():
                cache_verified_archive(archive_path, cached)
            with ZipFile(archive_path) as archive:
                for member in archive.infolist():
                    if member.is_dir():
                        continue
                    rel = member.filename.removeprefix(wrapper)
                    if rel == "INSTALL_MACOS.md":
                        continue
                    if rel not in NATIVE_SETUP_PATHS and payload_path(relative_path(rel)) != rel:
                        raise ModError(tr("无法识别安装位置 {p0}").format(p0=rel))
                    output = game_path(stage, rel)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as reader, output.open("xb") as writer:
                        shutil.copyfileobj(reader, writer)
                    output.chmod(0o755 if member.external_attr >> 16 & 0o111 else 0o644)
                    paths.append(rel)

        # Run the publisher's checked installer on a private copy. The game only
        # receives the completed files through the normal backup journal.
        print(tr("正在校验并准备游戏副本（需要签名，可能需要 1–3 分钟）…"))
        script = stage / "red4ext/macos/scripts/install_macos.sh"
        result = subprocess.run(["/bin/bash", str(script)], cwd=stage, capture_output=True, text=True,
                                env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"})
        if result.returncode or not injection_ready(stage):
            raise ModError(tr("前置配置未完成：{detail}").format(detail=(result.stderr or result.stdout)[-1500:]))
        for name in MAC_MARKERS:
            mac_dependency(stage, name)
        paths.append(MAC_EXE)
        conflicts = []
        managed = managed_framework_files(root)
        for rel in paths:
            if rel == MAC_EXE:
                continue
            staged = stage / rel
            target = game_path(root, rel)
            if staged.is_file() and target.exists():
                current = digest(target)
                if current != digest(staged) and current not in managed.get(rel, ()):
                    conflicts.append(rel)
        if conflicts and not takeover:
            raise SetupConflict(
                tr("检测到 {count} 个由其他方式安装的前置文件：\n{paths}\n"
                   "如要继续，选择“接管并替换”：管理器会先备份这些旧文件再替换，"
                   "完成后可在安装记录中回退到旧前置。")
                .format(count=len(conflicts), paths="\n".join(conflicts[:12])))
        if conflicts:
            print(tr("已接管 {count} 个现有前置文件（旧文件会备份，可回退）。").format(count=len(conflicts)))
        print(tr("正在写入游戏目录…"))
        archive_path = work / "setup.zip"
        with ZipFile(archive_path, "w") as archive:
            for rel in paths:
                archive.write(stage / rel, rel)
            entries = [(archive_path, info, info.filename) for info in archive.infolist()]
        # The UI sends SIGTERM to cancel preparation. Once game writes begin,
        # finish the journal and return the actual outcome to the caller.
        previous_handler = signal.signal(signal.SIGTERM, signal.SIG_IGN)
        try:
            install(root, entries, True, "native", setup_hash=original_hash, takeover=takeover)
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
        print(tr("Mac 前置已就绪。请预览要安装的 Mod。"))


def archives(source, folders):
    for folder in folders:
        directory = source / folder
        if directory.is_dir():
            yield from sorted(path for path in directory.iterdir()
                              if path.is_file() and path.suffix.lower() == ".zip")


def choose_packages(args, root, profile):
    chosen = [inspect(p.expanduser()) for p in args.zip_files]
    return resolve_packages(args, root, profile, chosen)


def resolve_packages(args, root, profile, chosen):
    for item in chosen:
        if item.errors:
            raise ModError(f"{item.path.name}：{SEP_ERR.join(item.errors)}")
    known = {}
    requested_frameworks = [item.framework for item in chosen if item.framework]
    if len(set(requested_frameworks)) != len(requested_frameworks):
        raise ModError(tr("同一个前置选择了多个 ZIP"))
    for path in archives(args.source, ("前置mods", "frameworks")):
        try:
            item = inspect(path)
        except (BadZipFile, ModError, OSError):
            continue  # Unselected invalid archives remain visible in the library.
        if item.framework and item.framework not in requested_frameworks:
            if profile == "native" and item.framework != "virtual-atelier":
                continue
            if item.framework in known:
                raise ModError(tr("找到多个前置压缩包 {p0}，请只保留一个匹配游戏版本的包").format(p0=item.framework))
            known[item.framework] = item
    for item in chosen:
        if item.framework:
            known[item.framework] = item
    ordered = []
    resolved = set()
    resolving = set()

    def require(name):
        if name in resolved:
            return
        if name in resolving:
            raise ModError(tr("前置存在循环依赖 {p0}").format(p0=name))
        resolving.add(name)
        if profile == "native" and name != "virtual-atelier":
            for prerequisite in FRAMEWORKS[name][1]:
                require(prerequisite)
            mac_dependency(root, name)
        else:
            if name not in known and profile == "crossover" and all(
                game_path(root, marker).is_file() and game_path(root, marker).stat().st_size
                for marker in FRAMEWORKS[name][0]
            ):
                for prerequisite in FRAMEWORKS[name][1]:
                    require(prerequisite)
                resolving.remove(name)
                resolved.add(name)
                return
            if name not in known:
                raise ModError(tr("缺少前置 ZIP {p0}。请放在“前置mods”目录中，或把该 ZIP 一并传入").format(p0=name))
            item = known[name]
            if item.errors:
                raise ModError(tr("前置 {p0}：{p1}").format(p0=name, p1='；'.join(item.errors)))
            for prerequisite in sorted(item.needs):
                require(prerequisite)
            ordered.append(item)
        resolving.remove(name)
        resolved.add(name)

    for name in args.require:
        require(name)
    for item in chosen:
        if item.framework:
            if profile == "native" and item.framework != "virtual-atelier":
                raise ModError(tr("原生模式请选择 Mac 前置 {p0}，见使用说明").format(p0=item.framework))
            require(item.framework)
        else:
            for name in sorted(item.needs):
                require(name)
            ordered.append(item)
    if profile == "native" and any(
        name.lower().startswith(("archive/pc/mod/", "archive/mac/mod/")) for item in ordered
        for _, name in item.members
    ):
        require("archivexl")
    return ordered


def plan(args, root):
    binary, game_info = check_game(root, args.profile)
    packages = choose_packages(args, root, args.profile)
    args.resolved_packages = packages
    return plan_destinations(args.profile, root, game_info, packages)


def plan_destinations(profile, root, game_info, packages):
    destinations = {}
    conflicts = {}
    print(tr("安装顺序 → ") + " → ".join(item.path.name for item in packages))
    if profile == "native":
        verdict, note = support_verdict(game_info, red4ext_info(root))
        if verdict != "ok":
            print(tr("注意：{p0}。现在可以照常安装文件，但安装后需等 RED4ext 更新才能在游戏中生效。").format(p0=note))
        else:
            print(tr("注意：{p0}。").format(p0=note))
    for item in packages:
        for info, rel in item.members:
            suffix = PurePosixPath(rel).suffix.lower()
            if profile == "native":
                if suffix in WINDOWS_ONLY or rel.lower().startswith("bin/x64/plugins/"):
                    raise ModError(
                        tr("{p0} 的核心组件是 Windows 版 RED4ext 插件 {p1}：原生 macOS 游戏无法加载 .dll/.exe/.asi。请改用作者发布的 macOS 版（.dylib，例如 Codeware/ArchiveXL/TweakXL 都有 Mac 构建）；若作者没有提供 Mac 版，此 Mod 只能配合 CrossOver 的 Windows 版游戏安装。").format(p0=item.path.name, p1=rel))
                # Native RED4ext plugins use dylibs. The loader checks compatibility when the game starts.
                if rel.lower().startswith("archive/pc/mod/"):
                    rel = "archive/Mac/mod/" + rel[len("archive/pc/mod/"):]
            elif suffix == ".dylib" or rel.lower().startswith("archive/mac/mod/"):
                raise ModError(tr("{p0} 是 Mac 原生包，不能装到 CrossOver").format(p0=item.path.name))
            key = folded(rel)
            if key in destinations:
                first, earlier, target = destinations[key]
                if (key not in conflicts and target == rel and first != item.path
                        and isinstance(first, Path) and isinstance(item.path, Path)
                        and earlier.file_size == info.file_size and earlier.CRC == info.CRC):
                    with ZipFile(first) as left, ZipFile(item.path) as right:
                        with left.open(earlier) as a, right.open(info) as b:
                            if stream_digest(a) == stream_digest(b):
                                continue
                conflict = conflicts.setdefault(key, {"path": target, "packages": [str(first)]})
                conflict["packages"].append(str(item.path))
            else:
                destinations[key] = item.path, info, rel
    if conflicts:
        raise DestinationConflict(conflicts)
    return destinations.values()


def stream_digest(handle):
    result = hashlib.sha256()
    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
        result.update(chunk)
    return result.hexdigest()


def digest(path):
    with path.open("rb") as handle:
        return stream_digest(handle)


def zip_match(path, info):
    if path.stat().st_size != info.file_size:
        return False
    checksum = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            checksum = crc32(chunk, checksum)
    return checksum == info.CRC


def package_state(root, package, profile):
    """Check size and CRC for all members, including large archives."""
    if package.errors or not package.members:
        return "invalid"
    present = 0
    differs = 0
    for info, rel in package.members:
        if profile == "native" and rel.lower().startswith("archive/pc/mod/"):
            rel = "archive/Mac/mod/" + rel[len("archive/pc/mod/"):]
        target = game_path(root, rel)
        if not target.is_file():
            continue
        if not zip_match(target, info):
            differs += 1
            continue
        present += 1
    if present == len(package.members):
        return "installed"
    if present or differs:
        return "updatable"
    return "available"


def changes(root, entries):
    pending = []
    for source, info, rel in entries:
        target = game_path(root, rel)
        if target.exists():
            if not target.is_file():
                raise ModError(tr("目标不是普通文件 {p0}").format(p0=target))
            if zip_match(target, info):
                continue
        pending.append((source, info, rel, target.exists()))
    return pending


def preview_row(source, rel, old, new):
    row = {"path": rel, "replace": old is not None, "newHash": new, "source": source.name}
    if old is not None:
        row["oldHash"] = old
    return row


def preview_changes(root, entries):
    result = []
    with ExitStack() as stack:
        packs = {}
        pending = changes(root, entries)
        progress("preview", 0, len(pending))
        for source, info, rel, exists in pending:
            if source not in packs:
                packs[source] = stack.enter_context(ZipFile(source))
            old = digest(game_path(root, rel)) if exists else None
            with packs[source].open(info) as member:
                result.append(preview_row(source, rel, old, stream_digest(member)))
            progress("preview", len(result), len(pending))
    return result


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    temp.replace(path)


@contextmanager
def lock(root):
    state = game_path(root, STATE)
    state.mkdir(exist_ok=True, mode=0o700)
    with game_path(state, "lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield state


UNFINISHED = ("pending", "rolling-back")


def restore_actions(root, transaction, data, projected=None):
    from runtime_cache import LOG_PATH, ROUTE_PATH, ROUTE_BYTES
    rows = data["files"]
    actions = []
    seen = set()
    for row in rows:
        rel = row["path"]
        if folded(rel) in seen:
            raise ModError(tr("回退记录包含无效安装位置 {p0}").format(p0=rel))
        seen.add(folded(rel))
        managed_extra = ((rel == LOG_PATH and row.get("runtime") == "xml-cache-v1")
                         or (rel == ROUTE_PATH and row.get("new") == hashlib.sha256(ROUTE_BYTES).hexdigest()))
        if not managed_extra and payload_path(relative_path(rel)) != rel and rel not in NATIVE_SETUP_PATHS:
            raise ModError(tr("回退记录包含无效安装位置 {p0}").format(p0=rel))
        if rel == MAC_EXE and not row.get("old"):
            raise ModError(tr("回退记录包含无效安装位置 {p0}").format(p0=rel))
        target = game_path(root, rel)
        backup = game_path(transaction, "backup/" + rel)
        if projected is not None:
            target = projected.get(folded(rel), target)
        current_hash = digest(target) if target is not None and target.exists() else None
        old_hash = row["old"]
        if old_hash is not None and (not backup.is_file() or digest(backup) != old_hash):
            raise ModError(tr("备份缺失或已改变 {p0}").format(p0=rel))
        runtime = row.get("runtime")
        if runtime is not None:
            import runtime_cache
            if runtime!="xml-cache-v1" or row["new"]!=transaction.name:
                runtime_cache.fail()
            if not runtime_cache.owns(target,transaction.name,rel,current_hash):
                if current_hash == old_hash:
                    continue
                runtime_cache.fail()
        elif current_hash == old_hash:
            continue
        elif current_hash != (None if row["new"] == "removed" and data.get("kind") == "management" else row["new"]):
            raise ModError(tr("文件在安装后已变化，已停止回退 {p0}").format(p0=rel))
        actions.append((rel, backup if old_hash else None, current_hash, old_hash, runtime))
        if projected is not None:
            projected[folded(rel)] = backup if old_hash else None
    return actions


def restore(root, transaction, data):
    import runtime_cache
    rows = data["files"]
    actions = restore_actions(root, transaction, data)
    journal = game_path(transaction, "journal.json")
    # A failed preflight must leave a completed installation untouched.
    write_json(journal, {**data, "status": "rolling-back"})
    progress("restore", 0, len(actions))
    for index, (rel, backup, current_hash, old_hash, runtime) in enumerate(reversed(actions), 1):
        if backup is not None:
            temp = game_path(transaction, "restore-tmp")
            if runtime or (rel.startswith("red4ext/plugins/") and rel.endswith(".dylib")
                           and any(row.get("runtime") for row in rows)):
                runtime_cache.copy_preserving_metadata(backup, temp)
            else:
                shutil.copy2(backup, temp)
            if digest(temp) != old_hash:
                raise ModError(tr("备份缺失或已改变 {p0}").format(p0=rel))
        target = game_path(root, rel)
        if ((current_hash is None and target.exists()) or
                (current_hash is not None and (not target.is_file() or digest(target) != current_hash))):
            raise ModError(tr("文件在安装后已变化，已停止回退 {p0}").format(p0=rel))
        if runtime and not runtime_cache.owns(target,transaction.name,rel,current_hash):
            runtime_cache.fail()
        if backup is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp.replace(target)
        progress("restore", index, len(actions))
    write_json(journal, {**data, "status": "rolled-back", "rolledBackAt": time.time()})


def read_journal(path, *, metadata_only=False):
    """Load one transaction journal; corrupted records are skipped instead of crashing."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    if not isinstance(data, dict) or data.get("status") not in (*UNFINISHED, "installed", "rolled-back"):
        return None
    rows = data.get("files")
    if not isinstance(rows, list) or not all(
            isinstance(row, dict) and isinstance(row.get("path"), str)
            and (metadata_only or ("old" in row and (row["old"] is None or isinstance(row["old"], str))))
            and isinstance(row.get("new"), str) for row in rows):
        return None
    return data


def damaged_journals(state):
    if not state.is_dir():
        return []
    return sorted(child.name for child in state.iterdir()
                  if re.fullmatch("[0-9a-f]{32}", child.name)
                  and (child.is_symlink() or not child.is_dir()
                       or (child / "journal.json").is_symlink()
                       or read_journal(child / "journal.json") is None))


def require_readable_history(state):
    damaged = damaged_journals(state)
    if damaged:
        raise ModError(tr("安装记录损坏或缺失，请先检查备份：{ids}").format(ids=", ".join(damaged)))


def incomplete(state):
    pending = []
    for journal in state.glob("*/journal.json"):
        data = read_journal(journal)
        if data is not None and data.get("status") in UNFINISHED:
            pending.append(journal.parent.name)
    return pending


def install(root, entries, replace, profile="crossover", expected=None, setup_hash=None,
            takeover=False, runtime_outputs=None, packages=None):
    with lock(root) as state:
        require_readable_history(state)
        unfinished = incomplete(state)
        if unfinished:
            raise ModError(tr("存在未完成的安装，请先回退 ") + ", ".join(unfinished))
        pending = changes(root, entries)
        if expected is not None and (not isinstance(expected, list) or len(expected) != len(pending)):
            raise ModError(tr("预览后文件状态发生变化，请重新预览再安装。"))
        if runtime_outputs is not None:
            import runtime_cache
            if profile!="native" or setup_hash is not None or expected is None or not pending:
                runtime_cache.fail()
            if not replace and any(v is not None for v in runtime_outputs[1].values()):
                runtime_cache.fail()
        if setup_hash is not None:
            if digest(game_path(root, MAC_EXE)) != setup_hash:
                raise ModError(tr("预览后文件状态发生变化，请重新预览再安装。"))
            if not takeover:
                managed = managed_framework_files(root)
                for _, info, rel in entries:
                    target = game_path(root, rel)
                    if rel != MAC_EXE and target.exists() and (not zip_match(target, info) or
                            (info.external_attr >> 16 & 0o111 and not os.access(target, os.X_OK))):
                        if digest(target) not in managed.get(rel, ()):
                            raise SetupConflict(tr("已有不同的前置文件，请先核对：{path}").format(path=rel))
        conflicts = [rel for _, _, rel, exists in pending if exists]
        if conflicts and not replace:
            raise ModError(tr("已有不同文件。检查后可用 --replace 备份并替换\n") + "\n".join(conflicts))
        if not pending:
            print(tr("文件已齐全，无需写入"))
            return
        space = sum(info.file_size + ((root / rel).stat().st_size if exists else 0)
                    for _, info, rel, exists in pending)
        if shutil.disk_usage(state).free < space + 32 * 1024**2:
            raise ModError(tr("可用空间不足，无法暂存新文件和备份"))
        transaction = state / uuid4().hex
        transaction.mkdir()
        rows = []
        journal = transaction / "journal.json"
        try:
            with ExitStack() as stack:
                packs = {}
                progress("stage", 0, len(pending))
                for source, info, rel, exists in pending:
                    if source not in packs:
                        packs[source] = stack.enter_context(ZipFile(source))
                    staged = transaction / "stage" / rel
                    staged.parent.mkdir(parents=True, exist_ok=True)
                    with packs[source].open(info) as reader, staged.open("xb") as writer:
                        shutil.copyfileobj(reader, writer, 1024 * 1024)
                    target = game_path(root, rel)
                    if setup_hash is not None:
                        staged.chmod(0o755 if info.external_attr >> 16 & 0o111 else 0o644)
                    old_hash = None
                    if exists:
                        backup = transaction / "backup" / rel
                        backup.parent.mkdir(parents=True, exist_ok=True)
                        if runtime_outputs is not None and rel==runtime_outputs[0]:
                            runtime_cache.copy_preserving_metadata(target,backup)
                        else:
                            shutil.copy2(target, backup)
                        old_hash = digest(backup)
                        if setup_hash is not None and rel == MAC_EXE and old_hash != setup_hash:
                            raise ModError(tr("预览后文件状态发生变化，请重新预览再安装。"))
                    new_hash = digest(staged)
                    if expected is not None and expected[len(rows)] != preview_row(source, rel, old_hash, new_hash):
                        raise ModError(tr("预览后文件状态发生变化，请重新预览再安装。"))
                    rows.append({"path": rel, "old": old_hash, "new": new_hash})
                    progress("stage", len(rows), len(pending))
            reserved = runtime_cache.reserve(root,transaction,rows,runtime_outputs) if runtime_outputs is not None else []
            data = {"status": "pending", "files": rows+reserved, "createdAt": time.time(),
                    "kind": "frameworks" if setup_hash is not None else "mods",
                    "sources": [] if setup_hash is not None else list(dict.fromkeys(p[0].name for p in pending))}
            if packages and not runtime_outputs and setup_hash is None:
                import mod_library
                mod_library.record_install(root, state, data, profile, packages)
            if runtime_outputs is not None:
                runtime_cache.stamp(root,transaction,data,runtime_outputs)
            write_json(journal, data)
            print(tr("回退编号 {p0}").format(p0=transaction.name), flush=True)
            progress("commit", 0, len(rows))
            for index, row in enumerate(rows, 1):
                rel = row["path"]
                target = game_path(root, rel)
                if (digest(target) if target.exists() else None) != row["old"]:
                    raise ModError(tr("安装期间有其他程序修改了 {p0}").format(p0=rel))
                target.parent.mkdir(parents=True, exist_ok=True)
                (transaction / "stage" / rel).replace(target)
                progress("commit", index, len(rows))
            if profile == "native":
                _, info = check_game(root, profile)
                write_state(state, profile, info)
            write_json(journal, {**data, "status": "installed"})
        except (Exception, KeyboardInterrupt):
            if not journal.exists():
                shutil.rmtree(transaction)
            else:
                restore(root, transaction, data)
            raise
        print(tr("已安装 {p0} 个文件").format(p0=len(rows)))


def rollback(root, transaction_id):
    if not re.fullmatch("[0-9a-f]{32}", transaction_id):
        raise ModError(tr("回退编号格式无效"))
    with lock(root) as state:
        transaction = game_path(state, transaction_id)
        journal = game_path(transaction, "journal.json")
        data = read_journal(journal)
        if data is None:
            raise ModError(tr("回退记录损坏或不可读，请检查备份。"))
        unfinished = incomplete(state)
        if unfinished and transaction_id not in unfinished:
            raise ModError(tr("存在未完成的安装，请先回退 ") + ", ".join(unfinished))
        if data["status"] != "rolled-back":
            if "library" in data and data["status"] == "installed":
                import mod_library
                mod_library.check_latest(state, transaction_id)
            restore(root, transaction, data)
        print(tr("已回退 {p0}").format(p0=transaction_id))


def doctor(root, profile):
    print(tr("游戏目录 → {p0}").format(p0=root))
    okay = True
    game_info = {"version": None, "uuid": None}
    try:
        binary, game_info = check_game(root, profile)
        if profile == "native":
            uuid_short = str(game_info["uuid"])[:13]
            print(tr("游戏版本 → {p0}（UUID {p1}…）").format(p0=game_info['version'] or tr("未知"), p1=uuid_short))
            verdict, note = support_verdict(game_info, red4ext_info(root))
            print(tr("RED4ext 支持 → {p0}").format(p0=note))
            if verdict != "ok":
                okay = False
            state = game_path(root, STATE)
            if state.is_dir():
                drift = drift_message(state, profile, game_info)
                if drift:
                    print(drift)
                    okay = False
            if not injection_ready(root):
                print(tr("游戏二进制未配置 RED4ext 注入（Steam 更新后会重置）。请重新运行 red4ext/macos/scripts/install_macos.sh 后再启动。"))
                okay = False
        else:
            version = game_info["version"]
            print(tr("游戏可执行文件 → {p0}").format(p0=version or tr("版本未知")))
            if version and version != ".".join(map(str, WIN_REFERENCE_VERSION)):
                print(tr("提示：参考版本为 {p0}，若已更新请一并更新瓶内 RED4ext/redscript 等前置").format(p0='.'.join(map(str, WIN_REFERENCE_VERSION))))
    except ModError as error:
        print(error)
        okay = False
    choices = MAC_MARKERS if profile == "native" else {n: v[0] for n, v in FRAMEWORKS.items()}
    for name, markers in choices.items():
        missing = [m for m in markers if not game_path(root, m).is_file()]
        print(f"{name} → " + (tr("缺 ") + ", ".join(missing) if missing else tr("找到关键文件")))
    if profile == "crossover" and (root / "bin/bin/x64/version.dll").is_file():
        print(tr("检测到 CET 放在 bin/bin/x64；加载器需要 bin/x64/version.dll"))
    return 0 if okay else 2


def status(root, profile):
    print(tr("游戏目录 → {p0}").format(p0=root))
    binary, game_info = check_game(root, profile)
    if profile == "native":
        print(tr("游戏版本 → {p0}（UUID {p1}）").format(p0=game_info['version'] or tr("未知"), p1=game_info['uuid']))
        red4ext = red4ext_info(root)
        verdict, note = support_verdict(game_info, red4ext)
        marker = {"ok": "✅", "mismatch": "❌", "missing": "⚠️"}[verdict]
        print(tr("RED4ext → {p0} · 支持游戏 {p1} · {p2} {p3}").format(p0=red4ext['loader'] or tr("未安装"), p1=red4ext['supported_version'] or tr("未知"), p2=marker, p3=note))
        state = game_path(root, STATE)
        if state.is_dir():
            drift = drift_message(state, profile, game_info)
            if drift:
                print(tr("版本漂移 → {p0}").format(p0=drift))
        if not injection_ready(root):
            print(tr("注入配置 → 游戏二进制未配置 RED4ext 注入（Steam 更新后会自动重置）。请重新运行 red4ext/macos/scripts/install_macos.sh 后再启动。"))
        pinned = pinned_framework_versions()
        upstream = upstream_versions()
        print(tr("Mac 前置上游 →"))
        for name, api in UPSTREAM_API.items():
            latest = upstream.get(name)
            if latest is None or not latest.get("tag"):
                print(f"  {name} → " + tr("无法连接 GitHub（离线时可忽略），本应用锁定 {p0}")
                      .format(p0=pinned.get(name, tr("未知"))))
            else:
                tag = latest["tag"]
                if pinned.get(name) and tag.strip().lstrip("v") != str(pinned[name]).strip().lstrip("v"):
                    print(f"  {name} → " + tr("上游最新 {p0}（本应用锁定 {p1}）")
                          .format(p0=tag, p1=pinned.get(name, tr("未知"))))
                else:
                    print(f"  {name} → " + tr("最新 {p0}（与本应用锁定一致）").format(p0=tag))
        if verdict != "ok":
            print(tr("缺少适配当前游戏版本的 Mac 前置时：请等待上游作者发布，或让维护者在 "
                     "native-setup/manifest.json 中提供适配包；在就绪前请暂缓更新游戏版本。"))
        print(tr("前置文件 →"))
        for name, markers in MAC_MARKERS.items():
            missing = [m for m in markers if not game_path(root, m).is_file()]
            print(f"  {name} → " + (tr("缺 ") + ", ".join(missing) if missing else tr("就位")))
        plugins = installed_plugins(root)
        if plugins:
            print(tr("已装插件 →"))
            for name, dylibs in plugins.items():
                print(tr("已装插件 {p0} → {p1}").format(
                    p0=name, p1=", ".join(sorted(Path(d).name for d in dylibs)) if dylibs else tr("无 dylib")))
        records = history_entries(state)
        installed = [r for r in records if r["status"] == "installed"]
        print(tr("安装记录 → {p0} 笔已安装（reset 可全部回退）").format(p0=len(installed)))
        if verdict == "mismatch":
            print(tr("下一步 → 1) 等待或下载新 RED4ext-macos：") + RED4EXT_URL)
            print(tr("         2) 重新下载适配新版本的 redscript：") + REDSCRIPT_URL)
            print(tr("         3) 重新下载新版 Mod ZIP 后，用安装器安装（选择“备份并替换”）"))
            print(tr("         4) 原生插件型 Mod需等待对应新版 .dylib"))
        elif verdict == "missing":
            print(tr("下一步 → 按使用说明安装 RED4ext-macos 与 redscript 前置"))
        else:
            print(tr("下一步 → 版本匹配，可正常安装和启动"))
        return 0 if verdict == "ok" else 2
    print(tr("游戏可执行文件 → {p0}").format(p0=game_info['version'] or tr("版本未知")))
    print(tr("下一步 → 在 CrossOver 瓶内更新游戏后，同步更新 RED4ext/redscript 等前置 ZIP 再安装"))
    return 0


def history_entries(state):
    records = []
    if not state.is_dir():
        return records
    for child in state.iterdir():
        if not re.fullmatch("[0-9a-f]{32}", child.name):
            continue
        journal = game_path(state, child.name + "/journal.json")
        if journal.is_file():
            data = read_journal(journal)
            if data is None:
                continue
            records.append({"id": child.name, "status": data.get("status", "unknown"),
                            "mtime": journal.stat().st_mtime,
                            "count": len(data["files"])})
    records.sort(key=lambda record: record["mtime"], reverse=True)
    return records


def reset(root):
    with lock(root) as state:
        require_readable_history(state)
        targets = []
        for record in history_entries(state):
            if record["status"] == "rolled-back":
                continue
            transaction = game_path(state, record["id"])
            data = read_journal(game_path(transaction, "journal.json"))
            if not data:
                raise ModError(tr("回退记录损坏或不可读，请检查备份。"))
            stamp = data.get("createdAt")
            if not isinstance(stamp, (int, float)) or not 0 < stamp < 253402214400:
                stamp = record["mtime"]
            targets.append((data["status"] in UNFINISHED, stamp, transaction, data))
        if not targets:
            print(tr("没有需要回退的安装记录"))
            return
        targets.sort(key=lambda row: row[:2], reverse=True)
        # A newer install can have overwritten an older one. Simulate the entire
        # chain using its backups before changing even the first journal.
        projected = {}
        for _, _, transaction, data in targets:
            restore_actions(root, transaction, data, projected)
        for _, _, transaction, data in targets:
            restore(root, transaction, data)
    print(tr("已全部回退 {p0} 笔安装，游戏目录已恢复到未安装状态").format(p0=len(targets)))


# Mac porting engine.
# Each project has a manifest under port-kit/ports. ZIPs can be repackaged without
# a matching port project, but rebuilding a dylib requires its native source.

def port_kit():
    custom = os.environ.get("NIGHTCITY_PORT_KIT")
    if custom:
        kit = Path(custom).expanduser()
        if (kit / "ports").is_dir() and (kit / "sdk/include").is_dir():
            return kit.resolve()
        raise ModError(tr("移植工具包需要 ports 和 sdk/include 目录。"))
    here = Path(__file__).resolve().parent
    for candidate in (here / "port-kit", here.parent / "port-kit"):
        if (candidate / "ports").is_dir():
            return candidate
    raise ModError(tr("未找到移植工具包 port-kit（缺少 ports/ 目录）"))


def user_ports_dir():
    """Ports imported by the user (shared port projects work without any AI service)."""
    return Path.home() / "Library/Application Support/Night City Mod Manager AI/port-kit/ports"


def valid_plugin_name(name):
    """Plugin names become folder names; reject anything that could escape it."""
    return isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}", name) is not None


def find_ports(kit):
    """Load port manifests and index them by case-folded plugin name.
    Bundled ports are scanned first; user-imported ports override same-named entries.
    Internal fields (plugin, dir) always win over manifest contents."""
    ports = {}
    for folder in (kit / "ports", user_ports_dir()):
        for manifest in sorted(folder.glob("*/manifest.json")):
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            if not isinstance(data, dict):
                continue
            plugin = data.get("plugin")
            if valid_plugin_name(plugin):
                ports[plugin.casefold()] = {**data, "plugin": plugin, "dir": manifest.parent}
    return ports


def _archive_name(archive):
    """Display name for a ZipFile; in-memory archives may have no filename."""
    filename = getattr(archive, "filename", None)
    return Path(filename).name if filename else "ZIP"


def port_members(archive):
    members = archive.infolist()
    if len(members) > 50_000 or sum(m.file_size for m in members) > 40 * 1024**3:
        raise ModError(tr("压缩包太大 {p0}").format(p0=_archive_name(archive)))
    files = []
    seen = set()
    for member in members:
        if member.is_dir():
            continue
        parts = relative_path(member.orig_filename)
        if "__MACOSX" in parts or parts[-1].startswith("._") or parts[-1] == ".DS_Store":
            continue
        key = folded("/".join(parts))
        if key in seen:
            raise ModError(tr("{p0} 有重复目标 {p1}").format(p0=_archive_name(archive), p1=key))
        seen.add(key)
        if member.flag_bits & 1 or stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG):
            raise ModError(tr("{p0} 包含加密文件、符号链接或特殊文件").format(p0=member.filename))
        files.append((member, parts))
    # Detect a REDmod wrapper before root prefixes are normalised.  A wrapper
    # that also contains ``r6/...`` siblings would otherwise be split into
    # several unrelated top-level trees before the check.
    files = _redmod_wrapped_members(files, _archive_name(archive))
    # Use the same game-relative paths for analysis, extraction and installation.
    normalized = []
    seen.clear()
    roots = {prefix[0].lower() for prefix in LAYOUTS}
    for member, parts in files:
        for index, component in enumerate(parts[:-1]):
            if component.lower() in roots and any(
                [p.lower() for p in parts[index:index + len(prefix)]] == [p.lower() for p in prefix]
                for prefix in LAYOUTS
            ):
                parts = parts[index:]
                for prefix in LAYOUTS:
                    if [p.lower() for p in parts[:len(prefix)]] == [p.lower() for p in prefix]:
                        parts = prefix + parts[len(prefix):]
                        break
                break
        key = folded("/".join(parts))
        if key in seen:
            raise ModError(tr("{p0} 有重复目标 {p1}").format(p0=_archive_name(archive), p1=key))
        seen.add(key)
        normalized.append((member, parts))
    return normalized


def _redmod_payload(parts):
    """Whether a wrapper-relative path is a recognisable REDmod payload."""
    if not parts:
        return False
    head = folded(parts[0])
    suffix = Path(parts[-1]).suffix.lower()
    if len(parts) == 1:
        return suffix in (".archive", ".xl")
    if head == "archives":
        return suffix in (".archive", ".xl")
    if head == "tweaks":
        return suffix in (".yaml", ".yml", ".tweak", ".json")
    if head == "scripts":
        return suffix in (".script", ".reds")
    if head == "r6":
        return (len(parts) >= 3
                and folded(parts[1]) in {"scripts", "tweaks", "input", "config", "cache"}
                and suffix not in WINDOWS_ONLY and suffix not in UNSUPPORTED_HINT)
    if head in {"engine", "user", "custom"}:
        return (suffix not in WINDOWS_ONLY and suffix not in UNSUPPORTED_HINT
                and suffix not in {".py", ".sh", ".pl", ".rb", ".js", ".ts", ".lua"})
    return False


def _redmod_wrapped_members(normalized, archive_name):
    """Rewrite a REDmod ZIP whose top level is the mod folder itself.

    REDmod authors often publish ``MyMod/info.json`` with ``scripts/`` and
    ``tweaks/`` beside it instead of the canonical ``mods/MyMod/...``.
    ``redmod_targets`` only understands the canonical shape, so accept the
    common wrapper form in memory.  A wrapper around an already canonical
    ``wrapper/mods/MyMod/...`` layout is unwrapped too.
    """
    if not normalized:
        return normalized
    tops = {folded(parts[0]) for _, parts in normalized if parts}
    if len(tops) != 1:
        return normalized
    only = next(iter(tops))
    known = {folded(prefix[0]) for prefix in LAYOUTS} | {
        REDMOD_ROOT, "r6", "engine", "red4ext", "archive", "bin", "user",
    }
    if only in known:
        return normalized
    has_info = False
    nested_mods = False
    payload = False
    for _, parts in normalized:
        if not parts or folded(parts[0]) != only:
            continue
        if len(parts) == 2 and folded(parts[1]) == "info.json":
            has_info = True
        if _redmod_payload(parts[1:]):
            payload = True
        if (len(parts) == 4 and folded(parts[1]) == REDMOD_ROOT
                and folded(parts[3]) == "info.json"):
            nested_mods = True
    # ``info.json`` alone is too weak: many non-REDmod archives contain one.
    # Require at least one recognisable REDmod payload beside it.
    if not ((has_info and payload) or nested_mods):
        return normalized
    if nested_mods:
        rewritten = [(member, parts[1:]) for member, parts in normalized]
    else:
        rewritten = [(member, [REDMOD_ROOT, parts[0], *parts[1:]])
                     for member, parts in normalized]
    result = []
    seen = set()
    for member, parts in rewritten:
        if not parts:
            raise ModError(tr("{p0} 中有同名文件与目录冲突").format(p0=archive_name))
        key = folded("/".join(parts))
        if key in seen:
            raise ModError(tr("{p0} 有重复目标 {p1}").format(p0=archive_name, p1=key))
        seen.add(key)
        result.append((member, parts))
    return result


def zip_plugin_dirs(zip_path):
    with ZipFile(zip_path) as archive:
        dirs = set()
        for info, parts in port_members(archive):
            if len(parts) >= 3 and parts[0].lower() == "red4ext" and parts[1].lower() == "plugins":
                dirs.add(parts[2])
    return dirs


NATIVE_DECL = re.compile(
    r"^(?P<mods>(?:(?:public|private|protected|final|static|abstract|native|cb|exec|persistent)\s+)+)"
    r"(?P<kind>func|struct|class|let|enum)\s+(?P<name>[A-Za-z_]\w*)"
)


def parse_native_surface(text, source_name):
    """Extract native functions, structs, classes, fields and enums from redscript.

    REDscript permits other modifiers on native declarations (for example
    ``public static native func`` or ``public abstract native class``).  Match
    the same modifier-aware shape as ``mod_export.interface`` so overview and
    AI eligibility cannot disagree about a ZIP's declarations.
    """
    surface = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        match = NATIVE_DECL.match(stripped)
        modifiers = match.group("mods").split() if match else []
        # Keep the existing contract: only public native declarations describe
        # an interface this tooling can port.  Extra modifiers such as static or
        # abstract are now accepted alongside public + native.
        if not match or "public" not in modifiers or "native" not in modifiers:
            continue
        surface.append({
            "kind": match.group("kind"),
            "name": match.group("name"),
            "decl": re.sub(r"\s+", " ", stripped),
            "file": source_name,
            "line": number,
        })
    return surface


def zip_surface_for_plugin(zip_path, plugin):
    surface = []
    with ZipFile(zip_path) as archive:
        for info, parts in port_members(archive):
            if not info.filename.lower().endswith(".reds"):
                continue
            if len(parts) < 4 or parts[0].lower() != "red4ext" or parts[1].lower() != "plugins" \
                    or parts[2].lower() != plugin.lower():
                continue
            text = archive.read(info).decode("utf-8", "replace")
            surface.extend(parse_native_surface(text, info.filename))
    return surface


def reference_surface_for(port):
    surface = []
    reference = port["dir"] / "reference"
    if reference.is_dir():
        for reds in sorted(reference.glob("*.reds")):
            surface.extend(parse_native_surface(reds.read_text(encoding="utf-8"), reds.name))
    return surface


def diff_surface(current, reference):
    """Return the severity and differences. Levels 0, 1 and 2 mean match, additions and breaking changes."""
    ref_map = {(e["kind"], e["name"]): e for e in reference}
    current_map = {(e["kind"], e["name"]): e for e in current}
    added = [e for key, e in current_map.items() if key not in ref_map]
    removed = [e for key, e in ref_map.items() if key not in current_map]
    changed = [(ref_map[key], current_map[key]) for key in ref_map
               if key in current_map and ref_map[key]["decl"] != current_map[key]["decl"]]
    level = 2 if (removed or changed) else (1 if added else 0)
    return level, added, removed, changed


def port_analyze(zip_path, root=None, source=None, profile="native"):
    matches = library_matches(zip_path, source, root, profile) if root else {}
    if "" in matches:
        print(tr("已登记完整 Mac 发行包，生成时会校验并复用。"))
        return 0
    kit = port_kit()
    ports = find_ports(kit)
    plugin_dirs = zip_plugin_dirs(zip_path)
    if not plugin_dirs:
        with ZipFile(zip_path) as archive:
            if any(Path(parts[-1]).suffix.lower() in WINDOWS_ONLY for _, parts in port_members(archive)):
                print(tr("找到 Windows 组件，需移植后才能在 Mac 上使用。"))
                return 1
        print(tr("该 ZIP 不含 red4ext 插件目录（纯资源/脚本类 Mod 无需转换，可直接安装）"))
        return 0
    overall = 0
    for name in sorted(plugin_dirs):
        if folded(name) in matches:
            print(tr("移植库中找到相同的插件内容：{name}").format(name=name))
            continue
        port = ports.get(name.casefold())
        if port is None:
            print(tr("插件 {name} 缺少移植源码。打包时将检查原始 ZIP 是否自带配套的 Mac 插件。").format(name=name))
            overall = max(overall, 1)
            continue
        current = zip_surface_for_plugin(zip_path, name)
        reference = reference_surface_for(port)
        level, added, removed, changed = diff_surface(current, reference)
        print(tr("插件 {p0}（移植项目 {p1}，对应版本 {p2}）→ 新版接口 {p3} 项 / 清单 {p4} 项").format(p0=name, p1=port['plugin'], p2=port.get('mod_version', tr("未知")), p3=len(current), p4=len(reference)))
        for entry in added:
            print(tr("  新增 {p0} {p1} ← {p2}:{p3}").format(p0=entry['kind'], p1=entry['name'], p2=entry['file'], p3=entry['line']))
        for entry in removed:
            print(tr("  移除 {p0} {p1}（原 {p2}）").format(p0=entry['kind'], p1=entry['name'], p2=entry['file']))
        for old, current_item in changed:
            print(tr("  变化 {p0} {p1}：\n    旧 {p2}\n    新 {p3}").format(p0=old['kind'], p1=old['name'], p2=old['decl'], p3=current_item['decl']))
        if level == 0:
            print(tr("  结论：接口一致 → 可直接自动转换（重打包 + 重建 dylib）。"))
        elif level == 1:
            print(tr("  新接口尚未实现。可导出移植包；补全源码后再生成可安装版本。"))
        else:
            print(tr("  结论：接口有破坏性变化，自动转换只能完成打包；dylib 需要修改源码后重建。"))
        overall = max(overall, level)
    return overall


def port_build(root, profile, port, *, offline_tools=None, kit=None):
    if profile != "native":
        raise ModError(tr("dylib 重建仅适用于 Steam Mac 原生配置"))
    kit = Path(kit).expanduser().resolve() if kit is not None else port_kit()
    if not (kit / "sdk" / "include").is_dir():
        raise ModError(tr("移植工具包缺少 SDK：{path}").format(path=kit / "sdk"))
    cmake = shutil.which("cmake") or shutil.which("cmake", path="/opt/homebrew/bin:/usr/local/bin")
    if not cmake:
        raise ModError(tr("缺少 CMake。请安装 CMake 和 Xcode 命令行工具。"))
    port_dir = Path(port["dir"]).resolve()
    source_dir = port_dir / "source"
    if not source_dir.resolve().is_relative_to(port_dir):
        raise ModError(tr("移植项目源码目录不合法：{path}").format(path=source_dir))
    dylib_name = Path(str(port.get("dylib") or f"{port['plugin']}.dylib")).name
    # Build in Application Support so the signed app bundle stays intact.
    build_dir = (Path.home() / "Library/Application Support/Cyberpunk2077-Mac-Mod-Manager/port-build"
                 / port["plugin"] / hashlib.sha256(os.fsencode(source_dir)).hexdigest()[:12]).resolve()
    configure = subprocess.run(
        [cmake, "-S", str(source_dir), "-B", str(build_dir), "-DCMAKE_BUILD_TYPE=Release",
         f"-DRED4EXT_SDK_DIR={kit / 'sdk'}"], capture_output=True, text=True)
    if configure.returncode:
        raise ModError(tr("cmake 配置失败（{p0}）：\n").format(p0=port['plugin']) + configure.stderr[-2000:])
    compile_run = subprocess.run([cmake, "--build", str(build_dir), "-j8"],
                                 capture_output=True, text=True)
    if compile_run.returncode:
        raise ModError(tr("编译失败（{p0} 源码需按新版适配）：\n").format(p0=port['plugin'])
                       + (compile_run.stderr or compile_run.stdout)[-4000:])
    dylib = build_dir / dylib_name
    if not dylib.is_file():
        raise ModError(tr("编译完成但未找到 {p0}").format(p0=dylib_name))
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(dylib)], check=True,
                   capture_output=True, text=True)
    checker = (offline_tools / "red4ext_plugin_check" if offline_tools is not None
               else game_path(root, "red4ext/bin/red4ext_plugin_check"))
    database = (offline_tools / "cyberpunk2077_addresses.json" if offline_tools is not None
                else game_path(root, "red4ext/bin/x64/cyberpunk2077_addresses.json"))
    gate = subprocess.run([str(checker), str(database),
                           str(dylib)], capture_output=True, text=True)
    if gate.returncode or "OK" not in gate.stdout:
        raise ModError(tr("重建的 {p0} 未通过装载器门禁：RED4ext 地址库与当前游戏版本不匹配，请先安装适配新版游戏的 RED4ext 发布，再重试").format(p0=dylib_name))
    print(tr("已重建 {p0} → {p1}（已签名并通过装载器门禁）").format(p0=dylib_name, p1=dylib))
    return dylib


def supplied_mac_plugin(folder, removed):
    """Accept a paired top-level DLL only with its matching native plugin in the same release."""
    if len(removed) != 1:
        return None
    windows = Path(removed[0])
    if windows.parent != Path(".") or windows.suffix.lower() != ".dll":
        return None
    if not folder.is_dir():
        return None
    native = next((p for p in folder.iterdir() if folded(p.name) == folded(windows.stem + ".dylib")), None)
    if native is None or not native.is_file():
        return None
    return native if valid_mac_plugin(native) else None


def valid_mac_plugin(native):
    # Inspect the arm64 slice and its RED4ext entry points without loading mod code.
    header = subprocess.run(["/usr/bin/otool", "-arch", "arm64", "-hv", str(native)], capture_output=True, text=True)
    exports = subprocess.run(["/usr/bin/nm", "-arch", "arm64", "-gUj", str(native)], capture_output=True, text=True)
    signature = subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(native)], capture_output=True)
    if (header.returncode or "DYLIB" not in header.stdout.split() or exports.returncode or signature.returncode
            or not {"_Query", "_Main", "_Supports"} <= set(exports.stdout.splitlines())):
        return False
    return True


def content_key(archive, members):
    """Fingerprint install paths and bytes, independently of compression and ZIP order."""
    result = hashlib.sha256()
    for info, path in sorted(members, key=lambda row: folded(row[1])):
        with archive.open(info) as reader:
            checksum = hashlib.sha256()
            for chunk in iter(lambda: reader.read(1024 * 1024), b""):
                checksum.update(chunk)
        result.update(folded(path).encode("utf-8") + b"\0" + checksum.digest())
    return result.hexdigest()


def register_port(windows, mac, source, root, profile, *, target_uuid=None):
    if profile != "native":
        raise ModError(tr("请先选择 Steam Mac 原生版。"))
    if target_uuid:
        game = {"uuid": target_uuid}
    else:
        _, game = check_game(root, profile)
    original = inspect(windows, identify_frameworks=False)
    if original.errors:
        raise ModError("\n".join(original.errors))
    with ZipFile(windows) as archive:
        key = content_key(archive, original.members)
    required = {folded(path[:-4] + ".dylib") for _, path in original.members
                if folded(path).startswith("red4ext/plugins/") and path.lower().endswith(".dll")}
    if not required:
        raise ModError(tr("原始包中没有可配对的 RED4ext DLL。"))
    library = source / "mac-ports" / game["uuid"]
    library.mkdir(parents=True, exist_ok=True)
    entry = library / key
    with tempfile.TemporaryDirectory(dir=library) as temp:
        staged = Path(temp) / "entry"
        staged.mkdir()
        copy = staged / "mac.zip"
        shutil.copyfile(mac, copy)
        package = inspect(copy)
        if package.errors:
            raise ModError("\n".join(package.errors))
        with ZipFile(copy) as archive:
            native_paths = {folded(path) for _, path in package.members}
            if not required <= native_paths:
                raise ModError(tr("Mac 包缺少对应插件：{names}").format(names=", ".join(sorted(required - native_paths))))
            for info, path in package.members:
                lower = folded(path)
                if Path(lower).suffix in WINDOWS_ONLY or lower.startswith("bin/x64/plugins/"):
                    raise ModError(tr("登记需要完整的 Mac 发行包。"))
                if lower in required:
                    native = Path(temp) / "check.dylib"
                    with archive.open(info) as reader, native.open("wb") as writer:
                        shutil.copyfileobj(reader, writer)
                    if not valid_mac_plugin(native):
                        raise ModError(tr("Mac 插件未通过架构、签名或入口检查：{path}").format(path=path))
        plugin_root = next(iter(required)).rsplit("/", 1)[0] + "/"
        if all(folded(path).startswith(plugin_root) for _, path in package.members + original.members):
            (staged / "standalone").touch()
        checksum = digest(copy)
        (staged / "sha256").write_text(checksum, encoding="ascii")
        try:
            staged.rename(entry)
        except OSError:
            if not entry.is_dir() or (entry / "sha256").read_text().strip() != checksum or digest(entry / "mac.zip") != checksum:
                raise ModError(tr("此版本已有不同的移植记录：{path}").format(path=entry))
    print(tr("配套 Mac 发行包已登记，之后会自动匹配。"))


def library_matches(windows, source, root, profile, *, target_uuid=None):
    """Prefer a whole-release match. Reuse standalone plugin releases inside other mods."""
    if profile != "native" or source is None or not (source / "mac-ports").is_dir():
        return {}
    uuid = target_uuid or native_game_info(root).get("uuid")
    if not uuid or not (library := source / "mac-ports" / uuid).is_dir():
        return {}
    package = inspect(windows, identify_frameworks=False)
    if package.errors:
        return {}
    with ZipFile(windows) as archive:
        whole = library / content_key(archive, package.members)
        if whole.is_dir():
            return {"": whole}
        groups = {}
        for member, path in package.members:
            parts = path.split("/")
            if len(parts) >= 4 and parts[:2] == ["red4ext", "plugins"]:
                groups.setdefault(folded(parts[2]), []).append((member, path))
        matches = {}
        for name, members in groups.items():
            if not any(path.lower().endswith(".dll") for _, path in members):
                continue
            entry = library / content_key(archive, members)
            if (entry / "standalone").is_file():
                matches[name] = entry
        return matches


def library_copy(entry, dest):
    shutil.copyfile(entry / "mac.zip", dest)
    if digest(dest) != (entry / "sha256").read_text(encoding="ascii").strip():
        raise ModError(tr("移植库文件的 SHA-256 已变化：{path}").format(path=entry))


def organize_loose_archives(stage):
    """Only infer a layout for one flat set of archives and its matching XL sidecars."""
    assets = [p for p in stage.rglob("*") if p.is_file()
              and not re.match(r"^(readme|license|changelog|credits|notice)(\.|$)", p.name, re.I)]
    if not assets or len({p.parent for p in assets}) != 1:
        return
    parent = assets[0].parent.relative_to(stage).parts
    if len(parent) > 1 or (parent and folded(parent[0]) in {folded(layout[0]) for layout in LAYOUTS}):
        return
    if any(payload_path(list(p.relative_to(stage).parts)) is not None for p in assets):
        return
    archives = {folded(p.name) for p in assets if p.suffix.lower() == ".archive"}
    if not archives or any(folded(p.name) not in archives and
                           not (p.suffix.lower() == ".xl" and folded(p.stem) in archives) for p in assets):
        return
    target = stage / "archive/Mac/mod"
    target.mkdir(parents=True, exist_ok=True)
    for asset in assets:
        asset.rename(target / asset.name)
    print(tr("已整理独立资源文件到 archive/Mac/mod。"))


REDMOD_ROOT = "mods"
NOISE_NAMES = ("info.json", "preview.png", "readme.md", "readme.txt", "license", "license.txt",
               "changelog.md", "changelog.txt", "credits.md", "credits.txt", "notice.txt")
UNSUPPORTED_HINT = (".exe", ".bat", ".cmd", ".ps1", ".lnk", ".msi", ".vbs")


def redmod_targets(parts):
    """Map a REDmod (mods/<name>/...) path to its macOS equivalent.
    Returns (new_parts, note); new_parts None means the file is dropped."""
    if not parts or folded(parts[0]) != REDMOD_ROOT or len(parts) < 2:
        return parts, ""
    mod_name = parts[1]
    rest = parts[2:]
    if not rest:
        return None, ""
    lower = [p.lower() for p in rest]
    if lower[0] == "archives":
        name = rest[-1]
        if Path(name).suffix.lower() not in (".archive", ".xl"):
            return None, tr("  无法识别 REDmod 资源格式 → {p0}").format(p0="/".join(rest))
        target = ["archive", "pc", "mod", *rest[1:]]
        return target, tr("  REDmod 资源 → archive/pc/mod/{p0}").format(p0="/".join(rest[1:]))
    if lower[0] == "tweaks":
        return ["r6", "tweaks", mod_name, *rest[1:]], tr("  REDmod tweaks → r6/tweaks/{p0}").format(p0=mod_name)
    if lower[0] == "scripts":
        return ["r6", "scripts", mod_name, *rest[1:]], tr("  REDmod 脚本 → r6/scripts/{p0}").format(p0=mod_name)
    if lower[0] == "r6":
        return rest, tr("  REDmod r6 文件 → {p0}").format(p0="/".join(rest))
    if lower[0] in ("engine", "user", "custom"):
        return rest, tr("  REDmod {p0} 文件 → {p1}").format(p0=lower[0], p1="/".join(rest))
    if lower[0] in ("audio", "bin", "sound", "sounds", "video", "autotest", "modloader",
                    "scripts_old", "packages"):
        return None, tr("  REDmod {p0} 目录仅支持 Windows 运行时，已跳过").format(p0=lower[0])
    if rest[-1].lower() in NOISE_NAMES or rest[-1].lower().endswith(".xl"):
        if rest[-1].lower().endswith(".xl"):
            return ["archive", "pc", "mod", rest[-1]], tr("  REDmod .xl → archive/pc/mod/{p0}").format(p0=rest[-1])
        return None, ""
    if Path(rest[-1]).suffix.lower() in WINDOWS_ONLY:
        return None, tr("  跳过 Windows 组件 → {p0}").format(p0="/".join(rest))
    return rest, tr("  REDmod 附加文件 → {p0}").format(p0="/".join(rest))


def mac_ready(zip_path):
    """True when the ZIP is already in a macOS-installable layout and needs no repackaging."""
    roots = {prefix[0].lower() for prefix in LAYOUTS}
    payloads = 0
    try:
        with ZipFile(zip_path) as archive:
            for member, parts in port_members(archive):
                original = relative_path(member.orig_filename)
                if "__MACOSX" in original or original[-1].startswith("._") or original[-1] == ".DS_Store":
                    return False
                if parts != original:
                    return False  # wrapper folders need re-rooting
                suffix = Path(parts[-1]).suffix.lower()
                if suffix in WINDOWS_ONLY or suffix in UNSUPPORTED_HINT:
                    return False
                if parts and folded(parts[0]) == REDMOD_ROOT:
                    return False
                if parts[:2] == ["red4ext", "plugins"]:
                    return False
                if suffix in (".archive", ".xl"):
                    if len(parts) > 2 and parts[0].lower() in roots and (
                            [p.lower() for p in parts[:3]] == ["archive", "pc", "mod"]
                            or [p.lower() for p in parts[:3]] == ["archive", "mac", "mod"]):
                        payloads += 1
                        continue
                    return False  # archives outside a known archive folder
                if len(parts) > 1 and parts[0].lower() not in roots and parts[0].lower() not in (
                        "r6", "engine", "red4ext", "archive", "bin", "user"):
                    return False
                if parts[-1].lower() in NOISE_NAMES:
                    continue
                payloads += 1
    except (OSError, ModError):
        return False
    return payloads > 0


def mod_classify(zip_path, source=None, root=None, profile="native"):
    """Print a compatibility report for any mod archive. Returns 0 when fully convertible."""
    ports = find_ports(port_kit())
    lines = []
    counts = {"archive": 0, "xl": 0, "reds": 0, "tweak": 0, "redmod": 0, "plugin": 0,
              "windows": 0, "unsupported": 0, "other": 0}
    plugins = set()
    skipped_runtime = False
    with ZipFile(zip_path) as archive:
        for member, parts in port_members(archive):
            suffix = Path(parts[-1]).suffix.lower()
            name = parts[-1]
            if parts[:2] == ["red4ext", "plugins"] and len(parts) >= 3:
                plugins.add(parts[2])
                counts["plugin"] += 1
                continue
            if folded(parts[0]) == REDMOD_ROOT:
                target, note = redmod_targets(parts)
                if target is None and note:
                    skipped_runtime = True
                if suffix == ".archive":
                    counts["archive"] += 1
                elif suffix == ".xl":
                    counts["xl"] += 1
                elif suffix in (".yaml", ".yml"):
                    counts["tweak"] += 1
                elif suffix == ".reds":
                    counts["reds"] += 1
                else:
                    counts["redmod"] += 1
                continue
            if suffix in (".archive", ".xl"):
                counts["archive" if suffix == ".archive" else "xl"] += 1
            elif suffix == ".reds":
                counts["reds"] += 1
            elif suffix in (".yaml", ".yml"):
                counts["tweak"] += 1
            elif suffix in UNSUPPORTED_HINT:
                counts["unsupported"] += 1
            elif suffix in WINDOWS_ONLY:
                counts["windows"] += 1
            else:
                counts["other"] += 1
    found = []
    if counts["archive"]:
        found.append(tr("{count} 个资源包（archives，可在 Mac 直接使用）").format(count=counts["archive"]))
    if counts["xl"]:
        found.append(tr("{count} 个 ArchiveXL 配置").format(count=counts["xl"]))
    if counts["reds"]:
        found.append(tr("{count} 个 REDscript 脚本（Mac 原生支持）").format(count=counts["reds"]))
    if counts["tweak"]:
        found.append(tr("{count} 个 tweak 配置（TweakXL，Mac 原生支持）").format(count=counts["tweak"]))
    if counts["redmod"]:
        found.append(tr("{count} 个 REDmod 附加文件（会尽量转换为 Mac 布局）").format(count=counts["redmod"]))
    if counts["other"]:
        found.append(tr("{count} 个其他数据文件").format(count=counts["other"]))
    missing, unsupported = [], []
    for name in sorted(plugins):
        port = ports.get(name.casefold())
        if port is None:
            missing.append(name)
        else:
            found.append(tr("原生插件 {name}（已有 Mac 移植项目）").format(name=name))
    if skipped_runtime:
        unsupported.append(tr("此 REDmod 包含无法移植的运行时文件。"))
    if counts["windows"]:
        unsupported.append(tr("{count} 个 Windows 仅有文件会被移除").format(count=counts["windows"]))
    if counts["unsupported"]:
        unsupported.append(tr("{count} 个 Windows 安装器/脚本文件（EXE/BAT/PS1 等），无法在 Mac 运行").format(count=counts["unsupported"]))
    if counts["archive"] or counts["reds"] or counts["tweak"] or counts["xl"]:
        lines.append(tr("✓ 可直接转换：") + SEP_LIST.join(found))
    elif found:
        lines.append(tr("包含：") + SEP_LIST.join(found))
    if missing:
        unsupported.append(tr("缺少 Mac 移植的原生插件：{names}（可用 AI 生成，或导入别人分享的移植项目）").format(
            names=", ".join(missing)))
    lines.extend("✗ " + item for item in unsupported)
    if not found:
        lines.append(tr("✗ 没有识别到可用的 Mod 内容（可能是压缩包损坏或不是游戏 Mod）。"))
    verdict = not unsupported and (counts["archive"] or counts["reds"] or counts["tweak"] or counts["xl"])
    lines.append(tr("结论：此 Mod 可以直接转换为 Mac 版。") if verdict
                 else tr("结论：需要额外处理（见上方说明）；纯 Windows 二进制补丁类 Mod 无法在 Mac 使用。"))
    for line in lines:
        print(line)
    return 0 if verdict else 1


def port_package(zip_path, output_dir, root, profile, export_partial=False, source=None):
    """Repackage a ZIP for Mac, rebuilding dylibs when matching projects are available.
    Return the generated ZIP path and its completeness status."""
    matches = library_matches(zip_path, source, root, profile)
    if "" in matches:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        output = output_dir / (Path(zip_path).stem + tr(" Mac 原生版 (自动转换).zip"))
        with tempfile.TemporaryDirectory(dir=output_dir) as temp:
            checked = Path(temp) / "verified.zip"
            library_copy(matches[""], checked)
            checked.replace(output)
        print(tr("已匹配完整 Mac 发行包 → {path}").format(path=output))
        return output, True
    if mac_ready(zip_path):
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        output = output_dir / (Path(zip_path).stem + tr(" Mac 原生版 (自动转换).zip"))
        with tempfile.TemporaryDirectory(dir=output_dir) as temp:
            checked = Path(temp) / "verified.zip"
            shutil.copy2(zip_path, checked)
            candidate = inspect(checked)
            if candidate.errors:
                raise ModError("\n".join(candidate.errors))
            checked.replace(output)
        print(tr("纯资源/脚本 Mod，无需转换，直接生成 Mac 版安装包 → {path}").format(path=output))
        return output, True
    kit = port_kit()
    ports = find_ports(kit)
    plugin_dirs = zip_plugin_dirs(zip_path)
    with tempfile.TemporaryDirectory(prefix="port-package-") as temp:
        partial = False
        removed_plugins = {}
        staging = Path(temp) / "contents"
        staging.mkdir()
        reused = set()
        for name, entry in matches.items():
            checked = Path(temp) / "verified.zip"
            library_copy(entry, checked)
            replacement = inspect(checked)
            prefix = f"red4ext/plugins/{name}/"
            if replacement.errors or not all(folded(path).startswith(prefix) for _, path in replacement.members):
                continue  # Releases with shared files require a whole-package match.
            with ZipFile(checked) as native:
                for info, path in replacement.members:
                    target = staging / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with native.open(info) as reader, target.open("xb") as writer:
                        shutil.copyfileobj(reader, writer)
            reused.add(name)
            print(tr("已从移植库匹配插件：{name}").format(name=name))
        with ZipFile(zip_path) as archive:
            for member, parts in port_members(archive):
                if len(parts) >= 4 and parts[:2] == ["red4ext", "plugins"] and folded(parts[2]) in reused:
                    continue
                mapped, note = redmod_targets(parts)
                if mapped is None:
                    if note:
                        print(note)
                        partial = True
                    continue
                if note:
                    print(note)
                    parts = mapped
                if folded(parts[-1]) == folded(PARTIAL_MARKER):
                    partial = True
                    print(tr("请重新选择作者发布的原始 ZIP。不完整包已缺少原始组件。"))
                    continue
                suffix = Path(parts[-1]).suffix.lower()
                if suffix in WINDOWS_ONLY or suffix in UNSUPPORTED_HINT:
                    if suffix in UNSUPPORTED_HINT or len(parts) < 4 or parts[:2] != ["red4ext", "plugins"]:
                        partial = True
                    else:
                        removed_plugins.setdefault(folded(parts[2]), []).append("/".join(parts[3:]))
                    print(tr("  移除 Windows 组件 → {p0}").format(p0="/".join(parts)))
                    continue
                destination = staging.joinpath(*parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                try:
                    writer_handle = destination.open("xb")
                except FileExistsError:
                    raise ModError(tr("多个 Mod 文件映射到同一目标：{path}").format(
                        path="/".join(parts))) from None
                with archive.open(member) as reader, writer_handle as writer:
                    shutil.copyfileobj(reader, writer)
        organize_loose_archives(staging)
        plugins_root = staging / "red4ext/plugins"
        moved_files = []
        if plugins_root.is_dir():
            for folder in sorted(p for p in plugins_root.iterdir() if p.is_dir()):
                if folded(folder.name) in reused:
                    continue
                tweaks = next((p for p in folder.iterdir() if p.is_dir() and folded(p.name) == "tweaks"), None)
                if tweaks:
                    target = staging / "r6/tweaks" / folder.name
                    target.mkdir(parents=True, exist_ok=True)
                    for yaml in sorted(p for p in tweaks.iterdir() if p.is_file() and p.suffix.lower() in (".yaml", ".yml")):
                        moved_files.append(str((target / yaml.name).relative_to(staging)))
                        destination = next((p for p in target.iterdir() if folded(p.name) == folded(yaml.name)), None)
                        if destination is None:
                            yaml.rename(target / yaml.name)
                        elif destination.is_file() and digest(yaml) == digest(destination):
                            yaml.unlink()
                        else:
                            raise ModError(tr("迁移冲突，两份文件内容不同：{path}").format(path=destination.relative_to(staging)))
                    if not any(tweaks.iterdir()):
                        tweaks.rmdir()
        for file in moved_files:
            print(tr("  迁移 tweaks → {p0}").format(p0=file))
        for name in sorted(plugin_dirs):
            if folded(name) in reused:
                continue
            port = ports.get(name.casefold())
            removed = removed_plugins.get(folded(name), [])
            if supplied_mac_plugin(plugins_root / name, removed):
                print(tr("已核对并保留包内配套的 arm64 Mac 插件：{name}").format(name=name))
                continue
            if port is None and any((plugins_root / name).glob("*.dylib")) and not removed:
                print(tr("检测到现有 Mac 插件，保留原文件：{name}").format(name=name))
                continue
            if port is None:
                partial = True
                print(tr("缺少 {name} 的可用 Mac 插件。请选择该 Mod 对应版本的 Mac 发行包，或使用包含其移植源码的工具包。").format(name=name))
                continue
            current = zip_surface_for_plugin(zip_path, name)
            reference = reference_surface_for(port)
            level, added, removed, changed = diff_surface(current, reference)
            if level == 2:
                partial = True
                print(tr("插件 {p0} → 接口有破坏性变化，本次包不含 dylib，请按分析报告更新源码").format(p0=name))
                continue
            if level == 1:
                partial = True
                print(tr("  新接口尚未实现。可导出移植包；补全源码后再生成可安装版本。"))
            if profile == "native":
                try:
                    built = port_build(root, profile, port)
                    destination = staging / "red4ext/plugins" / name / Path(built).name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(built, destination)
                    print(tr("  放入重建的 {p0}").format(p0=Path(built).name))
                except (ModError, OSError, subprocess.SubprocessError) as error:
                    partial = True
                    print(tr("dylib 重建未完成（{p0}）：{p1}").format(p0=name, p1=error))
            else:
                partial = True
                print(tr("插件 {p0} → CrossOver 配置不重建 dylib（Windows 组件由原版包提供）").format(p0=name))
        output_dir = Path(output_dir)
        suffix = tr(" Mac 原生版 (自动转换).zip")
        if partial and not export_partial:
            print(tr("转换未完成，未生成安装包。"))
            return None, False
        if partial:
            output_dir /= "incomplete"
            suffix = ".incomplete.zip"
            (staging / PARTIAL_MARKER).write_text("Incomplete port. See the conversion report.\n", encoding="utf-8")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_zip = output_dir / (Path(zip_path).stem + suffix)
        with tempfile.TemporaryDirectory(dir=output_dir) as out:
            completed = Path(out) / "package.zip"
            subprocess.run(["/usr/bin/ditto", "-c", "-k", "--norsrc", str(staging), str(completed)],
                           check=True, capture_output=True, text=True)
            if not partial:
                candidate = inspect(completed)
                if candidate.errors:
                    raise ModError("\n".join(candidate.errors))
                if any(folded(rel).startswith("bin/x64/plugins/") for _, rel in candidate.members):
                    raise ModError(tr("此包包含仅适用于 Windows 的插件目录。"))
            completed.replace(output_zip)
    print(tr("仅生成不完整移植包 → {p0}" if partial else "已生成 Mac 版安装包 → {p0}").format(p0=output_zip))
    return output_zip, not partial


def play(root, profile, game_args):
    binary, game_info = check_game(root, profile)
    if profile == "native":
        verdict, note = support_verdict(game_info, red4ext_info(root))
        if verdict != "ok":
            raise ModError(note)
        mac_dependency(root, "red4ext")
        mac_dependency(root, "redscript")
        return subprocess.call([str(root / "launch_red4ext.sh"), *game_args], cwd=root)
    wine = next((app / "Contents/SharedSupport/CrossOver/bin/wine" for app in
                 (Path("/Applications/CrossOver.app"), Path.home() / "Applications/CrossOver.app")
                 if (app / "Contents/SharedSupport/CrossOver/bin/wine").is_file()), None)
    if not wine:
        raise ModError(tr("找不到 CrossOver 命令行启动器"))
    bottle = next((p.parent.name for p in root.parents if p.name == "drive_c"), None)
    if not bottle:
        raise ModError(tr("游戏目录须位于 CrossOver 瓶子的 drive_c 下才能使用 play"))
    env = os.environ.copy()
    overrides = []
    for framework, proxy in (("cet", "version"), ("red4ext", "winmm")):
        markers = FRAMEWORKS[framework][0]
        if (binary.parent / (proxy + ".dll")).is_file():
            if not all(game_path(root, p).is_file() for p in markers):
                raise ModError(tr("发现不完整的前置 {framework}，请用 doctor 查看缺的文件").format(framework=framework))
            overrides.append(proxy)
    if overrides:
        env["WINEDLLOVERRIDES"] = ";".join(filter(None, (
            env.get("WINEDLLOVERRIDES"), ",".join(overrides) + "=n,b",
        )))
    env["SteamAppId"] = "1091500"
    env["SteamGameId"] = "1091500"
    return subprocess.call([str(wine), "--bottle", bottle, "--cx-app", str(binary), *game_args],
                           cwd=binary.parent, env=env)


def main():
    cli = argparse.ArgumentParser(description=tr("Night City Mod Manager · Cyberpunk 2077（macOS）"))
    cli.add_argument("--source", type=Path, default=SOURCE, help=tr("包含“mods”和“前置mods”的目录"))
    cli.add_argument("--game", type=Path, help=tr("游戏根目录，可省略以自动查找"))
    cli.add_argument("--profile", choices=("crossover", "native"), default="crossover")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("scan", help=tr("扫描 ZIP 文件和前置依赖"))
    commands.add_parser("doctor", help=tr("检查游戏、版本与前置文件"))
    commands.add_parser("status", help=tr("游戏版本与前置兼容性总览（更新时用）"))
    commands.add_parser("reset", help=tr("回退全部安装，恢复到未安装状态"))
    for verb, help_text in (("plan", tr("预览文件变更")), ("install", tr("安装选定 Mod"))):
        sub = commands.add_parser(verb, help=help_text)
        sub.add_argument("zip_files", type=Path, nargs="+", help=tr("要安装的 Mod ZIP 路径"))
        sub.add_argument("--require", choices=FRAMEWORKS, default=[], action="append",
                         help=tr("按 Mod 作者文档补充前置，可重复使用"))
        if verb == "install":
            sub.add_argument("--replace", action="store_true", help=tr("备份并替换内容不同的已有文件"))
    setup = commands.add_parser("setup-native", help=tr("首次配置 Steam Mac 前置"))
    setup.add_argument("--trust-manifest", action="store_true", help=tr("使用已核实来源的离线前置清单"))
    setup.add_argument("--takeover", action="store_true", help=tr("备份并替换现有前置"))
    commands.add_parser("rollback", help=tr("按编号回退安装")).add_argument("id")
    commands.add_parser("play", help=tr("在 Steam 登录后从安装器启动")).add_argument(
        "game_args", nargs=argparse.REMAINDER)
    port = commands.add_parser("port", help=tr("Mac 移植工具（新版 Mod 的版本转换）"))
    port_actions = port.add_subparsers(dest="port_action", required=True)
    port_actions.add_parser("classify", help=tr("识别任意 Mod 的内容类型与 Mac 兼容性")).add_argument(
        "zip_path", type=Path)
    port_actions.add_parser("analyze", help=tr("分析新版 Mod 的原生接口差异")).add_argument(
        "zip_path", type=Path)
    register = port_actions.add_parser("register", help=tr("登记配套 Mac ZIP"))
    register.add_argument("zip_path", type=Path)
    register.add_argument("mac_zip", type=Path)
    package = port_actions.add_parser("package", help=tr("机械重打包生成 Mac 版 ZIP（可自动重建 dylib）"))
    package.add_argument("zip_path", type=Path)
    package.add_argument("--export-partial", action="store_true", help=tr("允许导出未完成的移植材料"))
    package.add_argument("--output", type=Path, help=tr("输出目录，默认来源目录的 mods 子目录"))
    port_actions.add_parser("build", help=tr("用内置移植源码为本机游戏版本重建 dylib")).add_argument(
        "plugin", nargs="?")
    args = cli.parse_args()
    try:
        if args.command == "scan":
            paths = list(archives(args.source, ("mods", "前置mods", "frameworks")))
            if not paths:
                raise ModError(tr("没有发现 Mod ZIP {p0}").format(p0=args.source))
            for path in paths:
                package = inspect(path)
                if package.errors:
                    print(f"{path.name} → {SEP_ERR.join(package.errors)}")
                    continue
                reasons = ", ".join(sorted(package.needs)) or tr("未从包中识别出额外框架")
                print(tr("{p0} → {p1} 文件，{p2}").format(p0=path.name, p1=len(package.members), p2=reasons))
            return 0
        if args.command == "port" and args.port_action == "classify":
            return mod_classify(args.zip_path, args.source, None, args.profile)
        if args.command == "port" and args.port_action == "analyze":
            lookup = None
            if args.profile == "native" and (args.source / "mac-ports").is_dir():
                try:
                    lookup = find_game(args.profile, args.game)
                except (ModError, OSError):
                    pass
            return port_analyze(args.zip_path, lookup, args.source, args.profile)
        root = find_game(args.profile, args.game)
        if args.command == "setup-native":
            setup_native(root, args.source, args.profile, takeover=args.takeover, trust_manifest=args.trust_manifest)
            return 0
        if args.command == "doctor":
            return doctor(root, args.profile)
        if args.command == "status":
            return status(root, args.profile)
        if args.command == "reset":
            reset(root)
            return 0
        if args.command == "port":
            if args.port_action == "register":
                register_port(args.zip_path, args.mac_zip, args.source, root, args.profile)
                return 0
            if args.port_action == "build":
                ports = find_ports(port_kit())
                plugin = args.plugin
                if plugin is None:
                    if len(ports) == 1:
                        plugin = next(iter(ports))
                    else:
                        raise ModError(tr("请指定插件名：") + SEP_LIST.join(sorted(ports)))
                port = ports.get(plugin.casefold())
                if port is None:
                    raise ModError(tr("port-kit/ports 中没有 {p0} 的移植项目").format(p0=plugin))
                port_build(root, args.profile, port)
                return 0
            _, complete = port_package(args.zip_path, args.output or args.source / "mods", root, args.profile, args.export_partial, args.source)
            return 0 if complete else 1
        if args.command == "rollback":
            rollback(root, args.id)
            return 0
        if args.command == "play":
            return play(root, args.profile, args.game_args)
        entries = plan(args, root)
        if args.command == "plan":
            pending = changes(root, entries)
            for _, _, rel, exists in pending:
                print((tr("替换时需备份 ") if exists else tr("新增 ")) + rel)
            print(tr("{p0} 个文件需要写入").format(p0=len(pending)))
        else:
            install(root, entries, args.replace, args.profile)
        return 0
    except (ModError, OSError, BadZipFile, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        print(tr("检查失败 → {p0}").format(p0=error), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(tr("已取消"), file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
