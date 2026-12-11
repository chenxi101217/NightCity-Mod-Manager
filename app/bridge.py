"""JSON boundary between the SwiftUI window and the shared installer."""
from argparse import Namespace
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from tempfile import TemporaryFile
from zipfile import BadZipFile

import cp2077_mods as installer
from i18n import tr


RECOVERABLE = (installer.ModError, OSError, BadZipFile, ValueError, KeyError, RuntimeError, subprocess.SubprocessError)


def has_windows_components(package):
    for _, rel in package.members:
        suffix = PurePosixPath(rel).suffix.lower()
        if suffix in installer.WINDOWS_ONLY or rel.lower().startswith("bin/x64/plugins/"):
            return True
    return False


def catalog(source, imported, root=None, profile="crossover"):
    entries = {p: group for group, dirname in (("mod", "mods"), ("framework", "前置mods"), ("framework", "frameworks"))
               for p in installer.archives(source, (dirname,))}
    for path in imported:
        entries.setdefault(Path(path), "imported")
    if not entries:
        raise installer.ModError(tr("没有找到 ZIP。请选择包含“mods”和“前置mods”的来源文件夹，或添加 ZIP。"))
    packages = []
    for path, group in entries.items():
        state = "unknown"
        try:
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
        except RECOVERABLE as error:
            errors, needs, framework, title, state = [str(error)], [], None, path.stem, "invalid"
        packages.append({"path": str(path), "title": title, "group": group, "errors": errors,
                         "needs": needs, "framework": framework, "state": state})
    return packages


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
            data = json.loads(journal.read_text(encoding="utf-8"))
            records.append({
                "id": child.name,
                "status": data["status"],
                "date": datetime.fromtimestamp(journal.stat().st_mtime).isoformat(timespec="seconds"),
                "count": len(data["files"]),
                "files": [{"path": row["path"], "replace": row["old"] is not None} for row in data["files"]],
            })
    return sorted(records, key=lambda record: record["date"], reverse=True)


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


def execute(request, output):
    command, profile = request["command"], request["profile"]
    source = Path(request["source"])
    files = request.get("files", [])
    if command == "ai-search":
        import ai_port
        return ai_port.upstreams(request)
    if command == "scan":
        root = None
        try:
            root = installer.find_game(profile, Path(request["game"]) if request.get("game") else None)
        except RECOVERABLE:
            root = None
        return {"packages": catalog(source, files, root, profile), "message": tr("扫描完成")}
    if command == "port":
        action = request.get("portAction") or request.get("action")
        if action == "analyze":
            zip_path = Path(request["zip"])
            lookup = None
            if profile == "native" and (source / "mac-ports").is_dir():
                try:
                    lookup = installer.find_game(profile, Path(request["game"]) if request.get("game") else None)
                except RECOVERABLE:
                    pass
            code = installer.port_analyze(zip_path, lookup, source, profile)
            return {"ok": True, "port": {"action": "analyze", "code": code, "zip": str(zip_path),
                                         "lines": output.getvalue().splitlines()},
                    "message": tr("接口分析完成")}
    root = installer.find_game(profile, Path(request["game"]) if request.get("game") else None)
    if command in ("ai-propose", "ai-build"):
        import ai_port
        if profile != "native":
            raise installer.ModError(tr("请先选择 Steam Mac 原生版。"))
        if command == "ai-propose":
            return ai_port.propose(request, root)
        return ai_port.build(request, root, source)
    if command == "setup-native":
        installer.setup_native(root, source, profile)
        return {"message": output.getvalue().strip().splitlines()[-1], "report": version_report(root, profile),
                "history": history(root)}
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
        return {"ok": code == 0, "path": str(root), "history": history(root), "report": report,
                "message": tr("游戏与前置检查完成") if code == 0 else tr("请检查游戏和前置（见更新状态页）"),
                "details": details}
    if command == "status":
        code = installer.status(root, profile)
        return {"ok": True, "path": str(root), "report": report, "history": history(root),
                "status": output.getvalue().splitlines(), "message": tr("更新状态已刷新")}
    if command == "history":
        return {"history": history(root), "report": report, "message": tr("已刷新安装记录")}
    if command == "play":
        return launch(root, profile)
    if command == "rollback":
        installer.rollback(root, request["transaction"])
        return {"history": history(root), "message": tr("已回退所选安装")}
    if command == "reset":
        installer.reset(root)
        lines = output.getvalue().splitlines()
        return {"history": history(root), "report": report,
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
    if command == "plan":
        changes = installer.changes(root, entries)
        return {"order": order, "changes": [{"path": name, "replace": exists}
                                            for _, _, name, exists in changes],
                "warnings": warnings, "report": report,
                "message": tr("预览完成") if changes else tr("选中的文件已齐全")}
    installer.install(root, entries, request.get("replace", False), profile, request.get("expected", []))
    return {"history": history(root), "warnings": warnings, "report": report,
            "message": output.getvalue().strip().splitlines()[-1]}


def main():
    output = io.StringIO()
    try:
        request = json.loads(sys.stdin.read())
        with redirect_stdout(output):
            data = execute(request, output)
        result = {"ok": True, **data}
    except RECOVERABLE as error:
        result = {"ok": False, "message": str(error)}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
