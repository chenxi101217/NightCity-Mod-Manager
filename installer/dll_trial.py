"""Per-request offline analysis with an optional manual export. No live installation."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import cp2077_mods as mods
import dll_recovery
from i18n import tr
from native_evidence import LLVM

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name=="installer" else HERE
SUITE = ROOT/"evaluation"


def read_one(path):
    blobs = list(dll_recovery.inputs(path))
    if len(blobs)!=1:
        raise ValueError(tr("行为验证只接受一个 DLL，或仅包含该 DLL 的 ZIP。"))
    if path.suffix.casefold()==".zip":
        with ZipFile(path) as archive:
            if len(mods.port_members(archive))!=1:
                raise ValueError(tr("行为验证只接受一个 DLL，或仅包含该 DLL 的 ZIP。"))
    return blobs[0][1]


def generate(raw,work):
    if not all((LLVM/name).is_file() for name in ("llvm-readobj","llvm-objdump")):
        raise ValueError(tr("行为验证需要 Homebrew LLVM 21 和 Xcode 命令行工具。"))
    # No test data, installation path, URL, credentials or source text enters the prompt.
    env={"HOME":str(Path.home()),"PATH":"/usr/bin:/bin","TMPDIR":str(work),
         "HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1","TOKENIZERS_PARALLELISM":"false"}
    flags=["-B","-s"]
    if (HERE/"Runtime").is_dir():
        env["PYTHONHOME"]=str(HERE/"Runtime")
        flags.append("-S")
    denied=[SUITE,ROOT/"training",ROOT/".local-ai/eval",ROOT/".local-ai/win-compare",ROOT/".local-ai/training",ROOT/".git",Path.home()/"Desktop"/"NightCity-Mod-Manager-3.0.0-rc.5-AI"]
    profile="(version 1)(allow default)(deny network*)(deny file-read* "+ " ".join(
        f'(subpath (param "DENY{i}"))' for i in range(len(denied)))+")"
    cmd=["/usr/bin/sandbox-exec"]
    for i,path in enumerate(denied):
        cmd.extend(["-D",f"DENY{i}={path}"])
    cmd.extend(["-p",profile,sys.executable,*flags])
    probe = subprocess.run([*cmd,"-c","import sys\ntry:open(sys.argv[1],'rb')\n"
                            "except PermissionError:sys.exit(0)\nsys.exit(1)",SUITE/"input_oracle.py"],
                           cwd=work,env=env,capture_output=True,timeout=12)
    if probe.returncode:
        raise ValueError(tr("无法隔离行为测试文件，已停止生成。"))
    result = subprocess.run([*cmd,HERE/"behavior_model.py",work/"project","--trial"],input=raw,
                            env=env,cwd=work,capture_output=True,timeout=150)
    if result.returncode and b"Base model verification failed" in result.stderr:
        raise ValueError(tr("请先下载并校验本地模型，或重新安装完整预览版。"))
    if result.returncode or len(result.stdout)>2**21:
        raise ValueError(tr("无法从该 DLL 得到完整的行为规格。需要可识别的回调、参数和文件操作，或匹配的源码。"))
    proposal = json.loads(result.stdout)
    if proposal["evidence"]["sha256"]!=sha256(raw).hexdigest():
        raise ValueError(tr("生成结果与输入 DLL 不一致，已停止。"))
    return proposal


def trial(path,game_path, *, export_to=None, raw=None):
    if raw is None:
        raw=read_one(path)
    if not raw:
        raise ValueError(tr("行为验证只接受一个 DLL，或仅包含该 DLL 的 ZIP。"))
    input_hash=sha256(raw).hexdigest()
    # A fresh bridge process owns one temporary workspace. The DLL never reaches dlopen.
    with tempfile.TemporaryDirectory(prefix="nightcity-trial-") as temp:
        area=Path(temp).resolve()
        work=area/"generated-session"
        work.mkdir()
        details=["SHA-256  "+input_hash]
        if export_to is not None:
            names = sorted(name for name,_ in dll_recovery.exports(raw))
            details.append(tr("导出函数") + " · " + (", ".join(names[:16]) or "—"))
            details.extend(dll_recovery.references(raw))
            missing = sorted({"Main","Supports","Query"}-set(names))
            if missing:
                return {"ok":False, "message":tr("缺少 RED4ext 入口，无法生成插件。"),
                        "details":details+["RED4ext · "+", ".join(missing)]}
        try:
            proposal=generate(raw,work)
        except (ValueError, subprocess.TimeoutExpired) as error:
            if export_to is None:
                raise
            return {"ok":False, "message":str(error) if isinstance(error,ValueError) else
                    tr("本地分析超时，未导出文件。"),"details":details}
        for event in proposal["evidence"]["registration_candidates"]:
            details.append(f'{event["state"]}.{event["event"]}')
        # Select an independent oracle only AFTER synthesis, by exact test-family digest.
        rows=json.loads((SUITE/"holdouts.json").read_text())["plugins"]
        matches=[row for row in rows if row["dll_sha256"]==input_hash and row["split"]=="test-only"]
        if "blocked" in proposal:
            reason=proposal["blocked"]
            if reason=="missing-callback":
                details.append(tr("Main、Query 和 Supports 只描述插件入口。脚本原生函数需要对应实现，完整包请使用完整 Mod 转换。"))
                message=tr("未识别到受支持的游戏状态回调。还需确认插件入口和接口参数。未生成安装包。")
            elif reason=="multiple-callbacks":
                details.append(tr("状态计数不能替代引擎操作。还需要核对每个回调的副作用、资源所有权和 Windows 对照记录。"))
                count=len(proposal["evidence"]["registration_candidates"])
                message=tr("识别到 {count} 个回调。缺少可验证的共享状态或独立测试。未生成安装包。").format(count=count)
                if (proposal.get("partial") and len(matches)==1 and
                        matches[0].get("oracle")=="lifecycle-partial-v1"):
                    sys.path.insert(0,str(SUITE))
                    import native
                    native.workspace(area)
                    from lifecycle_oracle import check_probe
                    report=check_probe(work,proposal,input_hash)
                    cases=report["cases"]
                    failures=[k for k,v in cases.items() if v!="pass"]
                    message=tr("识别到 {count} 个回调，状态测试通过 {passed}/{total} 项。插件行为尚不完整，未生成安装包。").format(count=count,passed=len(cases)-len(failures),total=len(cases))
                    details.append(tr("状态测试存在差异，不能确认回调行为。") if failures else tr("已核对回调分组、共享标志和计数上限。直接调用可重置计数。按 Mac 加载器 0.3.0 的调度规则模拟时，已完成的进入回调不会再次执行。"))
                    details.extend(failures)
                    details.append(tr("尚未还原资源加载与释放、纹理替换、光照变化和引擎交互。"))
                    details.append(tr("此结果来自指令和控制流分析，未使用模型推断，也未加载 Windows DLL。"))
            elif reason=="missing-scan":
                message=tr("已识别回调，但缺少 XML 目录扫描的证据。当前无法验证其他类型的文件操作。未生成安装包。")
            else:
                raise ValueError(tr("生成结果与输入 DLL 不一致，已停止。"))
            return {"ok":False,"message":message,"details":details}
        if export_to is not None:
            sys.path.insert(0,str(SUITE))
            import native
            native.workspace(area)
            from dll_export import export
            try:
                return export(work,proposal,rows,export_to,details)
            except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
                return {"ok":False,"message":tr("候选编译、验证或导出失败。未自动安装。"),
                        "details":details+[str(exc)[:480]]}
        if len(matches)!=1 or matches[0].get("oracle")!="xml-input-v1":
            return {"ok":False,"message":tr("已生成候选项目，但此版本没有独立行为测试。已丢弃候选，未打包。"),
                    "details":details}
        sys.path.insert(0,str(SUITE))
        import native
        native.workspace(area)
        from target_check import snapshot,rehearse
        from run_candidate import verify
        game=mods.find_game("native",Path(game_path) if game_path else None)
        try:
            snapshot(game)
        except (ValueError,OSError) as exc:
            raise ValueError(tr("请核对 Mac 游戏目录、输入配置和 RED4ext 0.3.0 检查工具。")) from exc
        native.LOADER.mkdir()
        for name,expected in native.PINS.items():
            rel="red4ext/bin/"+("x64/" if name.endswith(".json") else "")+name
            source=mods.game_path(game,rel)
            blob=source.read_bytes()
            if sha256(blob).hexdigest()!=expected:
                raise ValueError(tr("请核对 Mac 游戏目录、输入配置和 RED4ext 0.3.0 检查工具。"))
            copy=native.LOADER/name
            copy.write_bytes(blob)
            copy.chmod(0o600 if name.endswith(".json") else 0o700)
        result=verify(work,proposal)
        tests=result["observations"]
        errors=[key for key,value in tests.items() if value!="pass"]
        details.append(tr("已检查 arm64、签名、入口导出与加载器依赖。"))
        if errors:
            details.extend(errors)
            return {"ok":False,"message":tr("行为对照存在差异。未生成安装包。"),"details":details}
        checked = result["windows_comparison"]
        matched = len(checked["matched"]) + len(set(checked["extra"]) - set(checked["differences"]))
        details.append(tr("其中 {count} 项还与原始 Windows DLL 在 CrossOver 测试宿主中的实测记录一致，覆盖回调注册、写入时机及两份 XML。").format(count=matched))
        details.append(tr("另有两项差异。Mac 会创建缺失的缓存目录，并拒绝其他插件通过上级目录读取文件。"))
        details.append(tr("已跳过游戏内加载。对照测试不启动游戏，也不在本机运行用户提供的 DLL。"))
        record=json.loads((work/"project/evidence.json").read_text())
        target=rehearse(game,area/"host",work/"candidate.dylib",result["build"]["sha256"],
                        record["hypothesis"]["bindings"]["inputs"])
        details.append(tr("已核对 RED4ext 依赖和目标路径，预计变更 {count} 个文件。").format(
            count=target["preflight"]["changes"]))
        details.extend(target["preflight"]["paths"])
        details.append(tr("在临时目录完成首次安装、覆盖、两次回退和配置副本比对。"))
        details.append(tr("临时安装已验证 Mac 路由配置和 input_loader.log，回退后已清理。"))
        trace = target["trace"]
        if trace["source"] == "recorded":
            details.append(tr("测试宿主回放了本机日志中的 {count} 次状态转换。").format(count=trace["transitions"]))
        else:
            details.append(tr("缺少完整的单次运行记录，测试宿主使用了模拟状态序列。"))
        details.append(tr("两份缓存只在 BaseInitialization.OnExit 时更新。尚未验证游戏内回调。"))
        route = target["routing"]
        if route["status"] == "absent":
            details.append(tr("检查了 {count} 个 Mac 平台配置文件，没找到指向这两份缓存的设置。").format(
                count=route["files_checked"]))
        elif route["status"] == "referenced":
            details.append(tr("Mac 平台配置引用了两份缓存，尚未确认游戏实际读取它们。"))
        elif route["status"] == "unreadable":
            details.append(tr("无法完整读取 Mac 平台配置，缓存路径仍待核实。"))
        else:
            details.append(tr("Mac 平台配置中的缓存路径不完整或存在冲突。"))
        details.append(tr("已拦截 {count} 种无效安装状态。回退后，已加载的回调也无法再写入缓存。").format(count=len(target["activation_rejections"])))
        details.append(tr("原始 XML 记录共 {count} 条。").format(count=sum(target["records"].values())))
        changed=[key for key,entry in record["assignment_heuristic"].items() if entry["selected"]!=entry["model"]]
        details.append(tr("后置规则更改了模型的 {groups} 个文件分组和 {rules} 项行为判断。").format(
            groups=len(changed), rules=sum(
                item["original"] != (item["evidence"]["first"] if key == "first" else item["hypothesis"])
                for key, item in record["binary_heuristics"].items())))
        comparisons = record["hypothesis"].get("comparisons", {})
        decisions = list(comparisons.get("routing", {}).values()) + [
            comparisons[key] for key in ("first", "duplicate") if key in comparisons]
        if decisions:
            details.append(tr("模型比较了 {count} 组候选项，输入证据来自指令分析。交换选项位置时，{unstable} 组的首选项发生变化。").format(
                count=len(decisions), unstable=sum(item["votes"] != item["rotations"] for item in decisions)))
        details.append(tr("缓存回退与外部修改保护已通过。已验证本地备用 XML，主文件与副本均损坏时拒绝加载。尚未确认平台会读取缓存。临时库已丢弃。"))
        return {"message":tr("Mac 测试通过 {passed}/{total} 项，与 Windows 一致 {matched} 项。未生成安装包。").format(
                passed=len(tests),total=len(tests),matched=matched),"details":details}
