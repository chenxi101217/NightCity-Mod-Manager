"""JSON boundary between the SwiftUI window and the shared installer."""
from argparse import Namespace
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import os
import stat
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from tempfile import TemporaryFile, TemporaryDirectory
from zipfile import BadZipFile

import cp2077_mods as installer
import mod_library
from i18n import tr


RECOVERABLE = (installer.ModError, OSError, BadZipFile, ValueError, KeyError, RuntimeError, subprocess.SubprocessError)


def has_windows_components(package):
    for _, rel in package.members:
        suffix = PurePosixPath(rel).suffix.lower()
        if suffix in installer.WINDOWS_ONLY or rel.lower().startswith("bin/x64/plugins/"):
            return True
    return False


def receipt_path(path, create=False, digest=None, size=None):
    # A replacement at the same location must never inherit a verification claim.
    if size is None:
        size = path.stat().st_size
    if type(size) is not int or size < 0 or (digest is not None and not mod_library.identifier(digest)):
        return None
    directory = installer.setup_cache_dir().parent / "port-receipts" / str(size)
    if create:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if directory.is_dir() and not directory.is_symlink() and not directory.parent.is_symlink():
        return directory / ((digest or installer.digest(path)) + ".json")


def port_warning(path, digest=None, size=None):
    try:
        receipt = receipt_path(path, digest=digest, size=size)
        if not receipt or not receipt.is_file() or receipt.is_symlink() or receipt.stat().st_size > 512:
            return None
        info = json.loads(receipt.read_text(encoding="utf-8"))
        kind = info.get("kind") if isinstance(info, dict) else None
        if kind == "xml":
            return tr("实验性 XML 移植。宿主通过 18/18，Windows 对照一致 16/18。未验证游戏内加载。")
        if kind == "xml-variant":
            return tr("实验性 XML 移植。仅验证共用 XML 行为，其余功能及游戏内加载未验证。")
        if kind == "ai":
            note = tr("AI 移植仅通过本地编译和加载器检查，未验证 Windows 行为或游戏内加载。")
            if info.get("review"):
                note += " " + tr("生成时有待复核事项，请先核对移植项目。")
            return note
        if kind == "static":
            return tr("已生成实验性 Mac 包：仅完成文件布局、格式与静态匹配检查（含适用的原生编译检查），未进行 Windows 行为对照或游戏内加载验证，请自行评估后手动安装。")
    except (OSError, ValueError, RuntimeError):
        return tr("无法核对本地移植记录，请自行确认来源及兼容性。")
    return None


def save_port_receipt(request, data):
    command = request["command"]
    if not data.get("ok", True) or not data.get("path"):
        return
    if command not in ("dll-export", "mod-export", "ai-generate", "ai-build") and not (
            command == "port" and (request.get("portAction") or request.get("action")) == "package"):
        return
    path = Path(data["path"])
    if path.suffix.lower() != ".zip" or not path.is_file():
        return
    kind = "ai" if command.startswith("ai-") else data.get("verification", "static")
    try:
        receipt = receipt_path(path, create=True)
        if receipt is None:
            raise OSError()
        with TemporaryDirectory(dir=receipt.parent) as tmp:
            staged = Path(tmp) / "receipt.json"
            staged.write_text(json.dumps({"kind": kind, "review": bool(data.get("blockers"))}), encoding="utf-8")
            staged.replace(receipt)
    except (OSError, RuntimeError):
        data.setdefault("warnings", []).append(tr("无法保存移植提示。重新打开软件后，请自行核对验证范围。"))


def catalog(source, imported, root=None, profile="crossover"):
    entries = {p: group for group, dirname in (("mod", "mods"), ("framework", "前置mods"), ("framework", "frameworks"))
               for p in installer.archives(source, (dirname,))}
    for path in imported:
        entries.setdefault(Path(path), "imported")
    if not entries:
        return []
    packages = []
    installer.progress("scan", 0, len(entries))
    with mod_library.index() as db:
        for path, group in entries.items():
            try:
                row = mod_library.indexed(db, path, root, profile, group,
                                           lambda: scan_package(path, root, profile, group))
                if path.is_file():
                    row["portWarning"] = port_warning(path, row.get("modID"))
            except RECOVERABLE as error:
                row = dict(path=str(path), title=path.stem, group=group, errors=[str(error)],
                           needs=[], framework=None, state="invalid",
                           missingImport=group == "imported" and not path.is_file())
            packages.append(row)
            installer.progress("scan", len(packages), len(entries))
    return packages


def scan_package(path, root, profile, group):
    state = "unknown"
    package = installer.inspect(path)
    errors = package.errors
    needs = set(package.needs)
    if profile == "native" and any(rel.lower().startswith(("archive/pc/mod/", "archive/mac/mod/"))
                                   for _, rel in package.members):
        needs.add("archivexl")
    needs = sorted(needs)
    framework = package.framework
    title = path.stem
    if errors:
        state = "invalid"
    elif profile == "native" and has_windows_components(package):
        state = "invalid"
        errors = [tr("原生模式无法安装：包含 Windows 组件（.dll/.exe/.asi）。Windows 前置包无需安装，依赖由游戏目录内的 Mac 前置满足；Windows 版 Mod 请改用其 macOS 版本。")]
    elif profile == "crossover" and any(
        rel.lower().endswith(".dylib") or rel.lower().startswith("archive/mac/mod/")
        for _, rel in package.members
    ):
        state, errors = "invalid", [tr("Mac 原生安装包无法安装到 CrossOver。")]
    elif root is not None:
        state = installer.package_state(root, package, profile)
    return dict(path=str(path), title=title, group=group, errors=errors, needs=needs,
                framework=framework, state=state), package


def history(root):
    state = installer.game_path(root, installer.STATE)
    records = []
    if not state.is_dir():
        return records
    for child in state.iterdir():
        if not re.fullmatch("[0-9a-f]{32}", child.name):
            continue
        journal = installer.game_path(state, child.name + "/journal.json")
        if journal.is_file():
            data = installer.read_journal(journal)
            if data is None:
                continue
            def date(key, fallback=None):
                stamp = data.get(key)
                if isinstance(stamp, (int, float)) and 0 < stamp < 253402214400:
                    return datetime.fromtimestamp(stamp).isoformat(timespec="seconds")
                return fallback

            names = data.get("sources", [])
            records.append({
                "id": child.name,
                "kind": "frameworks" if data.get("kind") == "frameworks" else "mods",
                "operation": data.get("operation"), "affectedIDs": data.get("affected"),
                "sources": [Path(n).name for n in names if isinstance(n, str)] if isinstance(names, list) else [],
                "rolledBackAt": date("rolledBackAt"),
                "status": data["status"],
                "date": date("createdAt", datetime.fromtimestamp(journal.stat().st_mtime).isoformat(timespec="seconds")),
                "count": len(data["files"]),
                "files": [{"path": row["path"], "replace": row["old"] is not None,
                           **({"removed": True} if row["new"] == "removed" else {})} for row in data["files"]],
            })
    return sorted(records, key=lambda record: record["date"], reverse=True)


def framework_state(root, profile):
    """Current framework status plus whether this manager recorded the setup."""
    if profile != "native":
        return None
    installed, missing, checks = [], [], []
    managed = installer.managed_framework_files(root)
    pins = installer.pinned_framework_versions()
    for name, markers in installer.MAC_MARKERS.items():
        paths = [installer.game_path(root, marker) for marker in markers]
        present = all(path.is_file() for path in paths)
        (installed if present else missing).append(name)
        issue = None
        origin = "external" if present else "missing"
        try:
            if present:
                tracked = [(rel, path) for rel, path in zip(markers, paths) if rel in managed]
                if any(installer.digest(path) not in managed[rel] for rel, path in tracked):
                    origin = "changed"
                elif tracked:
                    origin = "managed" if len(tracked) == len(paths) else "mixed"
            installer.mac_dependency(root, name)
        except RECOVERABLE as error:
            issue = str(error)
        checks.append({"name": name, "origin": origin, "issue": issue,
                       "target": pins.get("RED4ext-macos" if name == "red4ext" else name)})
    return {"installed": sorted(installed), "missing": sorted(missing),
            "tracked": bool(managed), "checks": checks}


def with_history(root, profile):
    return {"history": history(root), "frameworks": framework_state(root, profile),
            "damagedRecords": installer.damaged_journals(installer.game_path(root, installer.STATE))}


def version_report(root, profile):
    """Return structured version and compatibility data for the Updates panel."""
    report = {"profile": profile, "verdict": "unknown"}
    try:
        binary, info = installer.check_game(root, profile)
        report["gameVersion"] = info.get("version") or tr("未知")
        report["gameUuid"] = info.get("uuid")
        if profile == "native":
            red4ext = installer.red4ext_info(root)
            verdict, note = installer.support_verdict(info, red4ext)
            report["red4extVersion"] = red4ext["loader"]
            report["supportedVersion"] = red4ext["supported_version"] or tr("未知")
            report["verdict"] = verdict
            report["verdictNote"] = note
            state = installer.game_path(root, installer.STATE)
            if state.is_dir():
                drift = installer.drift_message(state, profile, info)
                if drift:
                    report["drift"] = drift
        else:
            report["verdict"] = "ok"
    except RECOVERABLE as error:
        report["error"] = str(error)
        report["verdict"] = "unknown"
    return report


def launch(root, profile):
    # The game and Wine can write directly to stdout, so keep their output separate from JSON.
    with TemporaryFile() as logs:
        run = subprocess.run(
            [sys.executable, "-B", "-s", str(Path(installer.__file__).resolve()), "--profile", profile,
             "--game", str(root), "play"], stdout=logs, stderr=subprocess.STDOUT, check=False)
        if run.returncode:
            logs.seek(max(0, logs.tell() - 12_000))
            detail = logs.read().decode("utf-8", "replace").strip()
            raise installer.ModError(detail or tr("启动程序退出（状态 {p0}）").format(p0=run.returncode))
    return {"message": tr("启动命令已结束")}


def storage_report(request, clear=False):
    """Count tracked backups. Only verified, pinned downloads are eligible for cleanup."""
    cache = installer.setup_cache_dir()
    cache_size = backups = 0
    known = False
    if cache.is_dir() and not cache.is_symlink() and not cache.parent.is_symlink():
        for url, expected, _ in installer.NATIVE_RELEASES:
            candidate = cache / url.rsplit("/", 1)[-1]
            try:
                entry = candidate.lstat()
                if not stat.S_ISREG(entry.st_mode) or installer.digest(candidate) != expected:
                    continue
                if clear:
                    current = candidate.lstat()
                    if (current.st_ino, current.st_dev, current.st_ctime_ns) == (
                            entry.st_ino, entry.st_dev, entry.st_ctime_ns):
                        candidate.unlink()
                        continue
                cache_size += entry.st_size
            except FileNotFoundError:
                continue
    try:
        root = installer.find_game(request["profile"], Path(request["game"]) if request.get("game") else None)
        state = installer.game_path(root, installer.STATE)
        for record in installer.history_entries(state):
            folder = installer.game_path(state, record["id"] + "/backup")
            if folder.is_dir():
                for base, _, files in os.walk(folder, followlinks=False):
                    for name in files:
                        entry = (Path(base) / name).lstat()
                        if stat.S_ISREG(entry.st_mode):
                            backups += entry.st_size
        known = True
    except RECOVERABLE:
        pass
    return {"storage": {"cache": cache_size, "backups": backups if known else None},
            "message": tr("已清理已验证的下载缓存。") if clear else tr("已刷新存储用量。")}


def release_key(tag):
    if not isinstance(tag, str):
        return None
    match = re.fullmatch(r"v?([0-9]{1,8})\.([0-9]{1,8})\.([0-9]{1,8})(?:-(alpha|beta|rc)\.([0-9]{1,8}))?", tag)
    if not match:
        return None
    major, minor, patch, stage, number = match.groups()
    return int(major), int(minor), int(patch), ("alpha", "beta", "rc", None).index(stage), int(number or 0)


def app_update(request):
    current = release_key(request.get("currentVersion"))
    if current is None:
        raise installer.ModError(tr("无法识别当前应用版本。"))
    run = subprocess.run(["/usr/bin/curl", "--disable", "--silent", "--fail", "--connect-timeout", "5",
                          "--max-time", "15", "--max-filesize", "4194304",
                          "https://api.github.com/repos/chenxi101217/NightCity-Mod-Manager/releases?per_page=100"],
                         capture_output=True, text=True)
    try:
        releases = json.loads(run.stdout) if not run.returncode else None
    except ValueError:
        releases = None
    if not isinstance(releases, list):
        raise installer.ModError(tr("GitHub 查询失败，请检查网络或稍后重试。"))
    matches = []
    for entry in releases:
        if not isinstance(entry, dict) or entry.get("draft"):
            continue
        tag = entry.get("tag_name")
        key = release_key(tag)
        if not key or ((entry.get("prerelease") or key[3] != 3) and request.get("includeBeta") is not True):
            continue
        matches.append((key, tag))
    if not matches:
        return {"message": tr("当前更新通道暂无可用版本。")}
    key, tag = max(matches)
    if key <= current:
        return {"message": tr("当前通道未发现更高版本。")}
    return {"message": tr("发现应用新版本 {tag}").format(tag=tag), "releaseTag": tag}


def execute(request, output):
    command, profile = request["command"], request["profile"]
    source = Path(request["source"])
    files = request.get("files", [])
    if command in ("storage", "clear-cache"):
        return storage_report(request, clear=command == "clear-cache")
    if command in ("dll-export", "dll-trial", "mod-export", "mod-overview", "register-single"):
        import mod_export
        return mod_export.route(request)
    if command == "dll-preview":
        import mod_export
        kind,lines = mod_export.overview(Path(request["zip"]))
        if kind == "mod":
            return {"inputKind":kind,"message":lines[0],"details":lines}
        import dll_recovery
        return dll_recovery.analyze(Path(request["zip"]))
    if command == "app-update":
        return app_update(request)
    if command in ("local-model-status", "local-model-download", "local-preview"):
        import local_port
        if command == "local-model-status":
            return local_port.status(verify=True)
        if command == "local-model-download":
            return local_port.fetch()
        root = None
        if request.get("zip") and profile == "native":
            root = installer.find_game(profile, Path(request["game"]) if request.get("game") else None)
        return local_port.propose(request, root)
    if command == "ai-search":
        import ai_port
        return ai_port.upstreams(request)
    if command == "ai-models":
        import ai_port
        return ai_port.list_models(request)
    if command == "scan":
        root = None
        try:
            root = installer.find_game(profile, Path(request["game"]) if request.get("game") else None)
        except RECOVERABLE:
            root = None
        packages = catalog(source, files, root, profile)
        managed = []
        if root:
            records = mod_library.live(installer.game_path(root, installer.STATE))
            managed = mod_library.summary(mod_library.inventory(records, profile))
            for item in managed:
                item["portWarning"] = port_warning(None, item["id"], item["size"])
        if not packages and not managed:
            return {"ok": False, "packages": [],
                    "message": tr("没有找到 ZIP。请选择包含“mods”和“前置mods”的来源文件夹，或添加 ZIP。")}
        return {"packages": packages, "managed": managed, "message": tr("扫描完成")}
    if command == "port":
        action = request.get("portAction") or request.get("action")
        if action in ("import", "export"):
            import ai_port
            if action == "import":
                return ai_port.import_port(request)
            return ai_port.export_port(request)
        if profile == "native" and action == "package" and not request.get("exportPartial"):
            import mod_export
            # The legacy "port package" panel has no AI auto-port button, so it
            # keeps the old missing-plugin wording and does not advertise an
            # action the visible UI cannot perform.
            result = mod_export.route({**request,"command":"mod-export","aiOffer":False})
            result["port"] = {"action":"package","output":result.get("path"),
                              "lines":result.get("details",[])+[result["message"]],
                              "complete":bool(result.get("path")), "zip":request["zip"]}
            return result
        if profile == "native" and action == "register":
            import mod_export
            if mod_export.overview(Path(request["zip"]))[0]=="dll":
                answer=mod_export.route({**request,"command":"register-single"})
                return {**answer,"port":{"action":action,"lines":[answer["message"],*answer.get("details",[])]}}
            installer.register_port(Path(request["zip"]),Path(request["macZip"]),source,None,profile,
                                    target_uuid=mod_export.target_uuid())
            lines = output.getvalue().splitlines()
            return {"port":{"action":action,"lines":lines},"message":lines[-1]}
        if action == "classify" and profile == "native":
            import mod_export
            return mod_export.route({**request,"command":"mod-overview"})
        if action == "classify":
            zip_path = Path(request["zip"])
            code = installer.mod_classify(zip_path, source, None, profile)
            return {"ok": code == 0,
                    "port": {"action": "classify", "code": code, "zip": str(zip_path),
                             "lines": output.getvalue().splitlines()},
                    "message": tr("此 Mod 可以直接转换为 Mac 版。") if code == 0
                    else tr("需要额外处理，见报告。")}
        if action == "analyze":
            zip_path = Path(request["zip"])
            lookup = None
            code = installer.port_analyze(zip_path, lookup, source, profile)
            return {"ok": True, "port": {"action": "analyze", "code": code, "zip": str(zip_path),
                                         "lines": output.getvalue().splitlines()},
                    "message": tr("接口分析完成")}
    root = installer.find_game(profile, Path(request["game"]) if request.get("game") else None)
    if command.startswith("library-"):
        result = mod_library.route(root, request)
        if "checkReceipts" in result:
            warnings = []
            for key, size in result.pop("checkReceipts"):
                warning = port_warning(None, key, size)
                if warning and warning not in warnings:
                    warnings.append(warning)
            result["warnings"] = warnings
        return result
    if command in ("ai-propose", "ai-build", "ai-generate"):
        import ai_port
        if profile != "native":
            raise installer.ModError(tr("请先选择 Steam Mac 原生版。"))
        if command == "ai-propose":
            return ai_port.propose(request, root)
        if command == "ai-build":
            return ai_port.build(request, root, source)
        return ai_port.generate(request, root, source)
    if command == "setup-native":
        takeover = request.get("takeover") is True
        try:
            installer.setup_native(root, source, profile, takeover=takeover,
                                   trust_manifest=request.get("trustManifest") is True)
        except installer.SetupConflict as conflict:
            return {"ok": False, "conflict": True, "message": str(conflict)}
        lines = output.getvalue().strip().splitlines()
        return {"message": lines[-1] if lines else tr("Mac 前置已就绪。"),
                "details": lines, "report": version_report(root, profile), **with_history(root, profile)}
    report = version_report(root, profile)
    if command == "port":
        action = request.get("portAction") or request.get("action")
        zip_path = Path(request["zip"])
        if action == "register":
            installer.register_port(zip_path, Path(request["macZip"]), source, root, profile)
            lines = output.getvalue().splitlines()
            return {"port": {"action": action, "lines": lines}, "message": lines[-1]}
        if action == "package":
            output_dir = Path(request.get("output") or (source / "mods"))
            result_zip, complete = installer.port_package(zip_path, output_dir, root, profile,
                                                           request.get("exportPartial") is True, source)
            return {"ok": complete, "port": {"action": "package", "complete": complete, "output": str(result_zip) if result_zip else None,
                                         "lines": output.getvalue().splitlines()},
                    "message": tr("已生成 {p0}" if complete else "仅生成不完整移植包 → {p0}").format(p0=result_zip.name) if result_zip else tr("转换未完成，未生成安装包。")}
        if action == "build":
            ports = installer.find_ports(installer.port_kit())
            name = request.get("plugin") or (next(iter(ports)) if len(ports) == 1 else "")
            if name.casefold() not in ports:
                raise installer.ModError(tr("请指定插件名：") + ", ".join(sorted(ports)))
            installer.port_build(root, profile, ports[name.casefold()])
            lines = output.getvalue().splitlines()
            return {"ok": True, "message": lines[-1] if lines else tr("重建完成")}
        raise installer.ModError(tr("未知移植操作"))
    if command == "doctor":
        code = installer.doctor(root, profile)
        details = output.getvalue().splitlines()[1:]
        return {"ok": code == 0, "path": str(root), **with_history(root, profile), "report": report,
                "message": tr("游戏与前置检查完成") if code == 0 else tr("请检查游戏和前置（见更新状态页）"),
                "details": details}
    if command == "status":
        code = installer.status(root, profile)
        return {"ok": True, "path": str(root), "report": report, **with_history(root, profile),
                "status": output.getvalue().splitlines(), "message": tr("更新状态已刷新")}
    if command == "history":
        return {"report": report, "message": tr("已刷新安装记录"), **with_history(root, profile)}
    if command == "play":
        return launch(root, profile)
    if command == "rollback":
        transaction = request.get("transaction")
        if not isinstance(transaction, str) or not re.fullmatch("[0-9a-f]{32}", transaction):
            raise installer.ModError(tr("未指定要回退的安装记录。"))
        installer.rollback(root, transaction)
        return {"message": tr("已回退所选安装"), **with_history(root, profile)}
    if command == "reset":
        installer.reset(root)
        lines = output.getvalue().splitlines()
        return {"report": report, **with_history(root, profile),
                "message": lines[-1] if lines else tr("已重置")}
    if command not in ("plan", "install"):
        raise installer.ModError(tr("未知操作"))
    if not files:
        raise installer.ModError(tr("请先选择要安装的 Mod"))
    required = request.get("required", [])
    if any(name not in installer.FRAMEWORKS for name in required):
        raise installer.ModError(tr("存在未识别的前置名称"))
    args = Namespace(profile=profile, source=source, zip_files=[Path(p) for p in files],
                     require=required)
    entries = installer.plan(args, root)
    lines = output.getvalue().splitlines()
    order = lines[0].removeprefix(tr("安装顺序 → ")).split(" → ") if lines else []
    warnings = [line.removeprefix(tr("注意：")) for line in lines[1:] if line.startswith(tr("注意："))]
    for filename in files:
        warning = port_warning(Path(filename))
        if warning and warning not in warnings:
            warnings.append(warning)
    if command == "plan":
        changes = installer.preview_changes(root, entries)
        return {"order": order, "changes": changes,
                "warnings": warnings, "report": report,
                "message": tr("预览完成") if changes else tr("选中的文件已齐全")}
    expected = request.get("expected")
    if not isinstance(expected, list):
        raise installer.ModError(tr("预览后文件状态发生变化，请重新预览再安装。"))
    installer.install(root, entries, request.get("replace", False), profile, expected, packages=args.resolved_packages)
    return {"warnings": warnings, "report": report, **with_history(root, profile),
            "message": output.getvalue().strip().splitlines()[-1]}


def main():
    output = io.StringIO()
    try:
        request = json.loads(sys.stdin.read())
        with redirect_stdout(output):
            data = execute(request, output)
            save_port_receipt(request, data)
        result = {"ok": True, **data}
    except installer.DestinationConflict as error:
        result = {"ok": False, "message": tr("文件冲突，请取消选择冲突的包，然后重新预览。"),
                  "collisions": error.conflicts}
    except RECOVERABLE as error:
        if isinstance(error, OSError) and not isinstance(error, installer.ModError):
            result = {"ok": False, "message": tr("文件或目录访问失败：{detail}").format(detail=error)}
        else:
            result = {"ok": False, "message": str(error)}
    except Exception as error:  # never show a raw traceback in the window
        import traceback
        traceback.print_exc(file=sys.stderr)
        result = {"ok": False, "message": tr("操作失败：{detail}").format(detail=error)}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
