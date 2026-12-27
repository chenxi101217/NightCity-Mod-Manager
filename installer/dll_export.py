"""Offline export of a constrained, signed plugin after its own host run."""
from hashlib import sha256
import os
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import runtime_cache
from i18n import tr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name == "installer" else HERE
LICENSES = ROOT/"licenses" if HERE.name == "installer" else ROOT/"Licenses"
BUILD = "3.0.0-rc.7-b55"


def input_xml(proposal, reference):
    """Select by observed behavior and bounded data paths, never by the input filename."""
    hypotheses = proposal.get("hypotheses", [])
    if len(hypotheses) != 1:
        return
    h = hypotheses[0]
    b = h["bindings"]
    fallback = Path(reference["dll"]).with_name("inputUserMappings.xml")
    if ((h["state"],h["event"]) != ("BaseInitialization","OnExit")
            or h["pattern"].get("operation") != "merge" or h["pattern"].get("format") != "xml"
            or b["directories"] != ["r6/input"] or b["extensions"] != [".xml"]
            or sorted(b["outputs"]) != sorted(runtime_cache.CACHE_PATHS)
            or sorted(b["inputs"]) != sorted(["r6/config/inputContexts.xml",
                                               "r6/config/inputUserMappings.xml",str(fallback)])
            or set(proposal["evidence"]["exports"]) != {"Query","Main","Supports","Add"}):
        return
    module = fallback.parent.name
    owner = str(fallback.with_name(module+".dylib"))
    return {"module":module, "owner":owner, "reference":reference["dll_sha256"],
            "text":{runtime_cache.ROUTE_PATH:runtime_cache.ROUTE_BYTES.decode(),
                    str(fallback.with_name("LocalOverrides.xml")):
                    '<?xml version="1.0" encoding="UTF-8"?>\n<bindings>\n'
                    '  <!-- Optional local records. Applied after the other XML inputs. -->\n</bindings>\n'}}


# A new behavior family can register its own selector and verifier. Never
# authorize unrelated code from a filename, a DLL digest or a model assertion.
PROFILES = {"xml-input-v1": input_xml}


def load_tools(native):
    native.LOADER.mkdir()
    for name, expected in native.PINS.items():
        source = ROOT/"PortTools"/name
        if not source.is_file() or source.is_symlink() or sha256(source.read_bytes()).hexdigest()!=expected:
            raise ValueError(tr("缺少已校验的离线检查工具。请使用完整预览版。"))
        target = native.LOADER/name
        target.write_bytes(source.read_bytes())
        target.chmod(0o600 if name.endswith(".json") else 0o700)


def instructions(meta, digest, exact):
    label = "Input Loader 0.2.3" if exact else "Compatible XML profile / Input Loader 0.2.3 reference"
    note = "" if exact else "The selected DLL differs from the recorded DLL. Only the shared XML contract was evaluated.\n"
    zh_note = "" if exact else "该 DLL 与录制的原版不同，仅核对了通用 XML 行为，不能证明其余功能一致。\n"
    files = "\n".join("- " + name for name in (meta["owner"],*meta["text"]))
    common = f"\n{files}\n\nSHA-256 · arm64 dylib\n\n{digest}\n"
    return {"README.md":f"""# {label} · Experimental Mac port · {BUILD}

This independent build requires Apple Silicon, the native Mac edition with matching r6/config XML files and a working RED4ext for macOS 0.3.0. It contains no Windows binary or game configuration data.

## Install and remove

1. Quit the game. Back up the three files listed below if present, both r6/cache input XML files and red4ext/logs/input_loader.log. Keep backups outside the installation. Remove conflicting input loaders and routes first.
2. Extract the ZIP separately. Merge the contents of red4ext and engine into the corresponding directories beside the game app. Do not replace entire folders. No manager journal is required.
3. The plugin reads inputContexts.xml and inputUserMappings.xml from r6/config. Keep those files intact. Put optional input XML under r6/input. LocalOverrides.xml is an optional final layer. The log records registration and cache writes.
4. To uninstall, quit first. Remove only the listed files. Restore the backups, or remove the generated inputContexts.xml and inputUserMappings.xml under r6/cache and the log if newly created. Keep other mods and r6/config intact.

## Known issues

The Mac host passed 18 cases. 16 matched recorded Windows behavior. This port creates a missing cache directory and rejects parent-relative peer paths. In-game loading and engine use of the generated XML were skipped. The status log is not proof of engine use. The plugin is locally signed and not notarized. The Windows archive's fallback mapping is not bundled. A valid local mapping is required on first use.
{note}
## Installed files
"""+common,
            "README.zh-CN.md":f"""# Input Loader · Mac 实验移植版 · {BUILD}

需要 Apple Silicon、原生 Mac 版、可用的 r6/config 配置和已正常工作的 macOS RED4ext 0.3.0。包内不含 Windows DLL 或游戏原始配置。

## 安装与卸载

1. 完全退出游戏。将下方列出的同名文件、r6/cache 中的两份输入 XML 和 red4ext/logs/input_loader.log 备份到安装目录以外。先处理其他输入加载器或重复的路由设置。
2. 将 ZIP 解压到单独的文件夹，把 red4ext 和 engine 里的内容分别合并到游戏应用旁边的同名目录。不要替换整个目录。手动版不需要管理器安装记录。
3. 保留 r6/config 内原有的 inputContexts.xml 和 inputUserMappings.xml。可选的输入 XML 放在 r6/input。LocalOverrides.xml 是最后合并的个人配置，默认不修改按键。日志会记录回调注册和缓存写入。
4. 卸载时先退出，移除下方三个文件并还原备份。若原先没有缓存或日志，只移除本插件新建的 r6/cache/inputContexts.xml、r6/cache/inputUserMappings.xml 和上述日志。保留其他 Mod 和 r6/config。

## 已知问题

Mac 宿主通过 18 项，16 项与 Windows 记录一致。Mac 会创建缺失的缓存目录，并拒绝其他插件通过上级目录读取文件。已跳过游戏内加载，不能凭日志确认引擎使用了缓存。插件仅本地签名，未经苹果公证。未附带 Windows 原包的备用映射，首次使用需要有效的本机配置。
{zh_note}
## 安装文件
"""+common}


def publish(folder, files, stem):
    # The finished file becomes visible only after the archive is closed and checked.
    if not folder.is_absolute() or not folder.is_dir() or folder.is_symlink():
        raise ValueError(tr("请选择现有的导出文件夹。"))
    with tempfile.TemporaryDirectory(prefix=".nc-export-",dir=folder) as temp:
        stage = Path(temp)/"finished.zip"
        with ZipFile(stage,"x",compression=ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name,data)
        with ZipFile(stage) as archive:
            if archive.testzip() or set(archive.namelist())!=set(files) or any(
                    archive.read(name)!=data for name,data in files.items()):
                raise ValueError(tr("压缩包校验失败，未导出。"))
        for number in range(1,1001):
            target = folder/(stem+("" if number==1 else "-"+str(number))+".zip")
            try:
                os.link(stage,target)
                return target
            except FileExistsError:
                continue
        raise ValueError(tr("同名导出文件过多，请更换文件夹。"))


def export(work, proposal, rows, destination, details):
    import native
    from run_candidate import verify
    from input_oracle import CASES
    import differential
    options = [profile for row in rows if row.get("oracle") in PROFILES
               if (profile:=PROFILES[row["oracle"]](proposal,row))]
    if len(options)!=1:
        return {"ok":False, "message":tr("已生成候选，但没有匹配且可独立验证的行为规范。未打包。"), "details":details}
    meta = options[0]
    load_tools(native)
    result = verify(work, proposal, manual=meta)
    checks = result["observations"]
    failed = [name+" · "+value for name,value in checks.items() if value!="pass"]
    if failed or set(checks)!=set(CASES) or len(checks)!=18:
        return {"ok":False, "message":tr("行为对照存在差异。未生成安装包。"),"details":details+failed}
    comparison = result["windows_comparison"]
    differential.check_report(differential.load_trace(meta["reference"]),comparison)
    differential.verify_extra_report(differential.load_supplement(meta["reference"]),comparison)
    binary = (work/"candidate.dylib").read_bytes()
    digest = sha256(binary).hexdigest()
    if digest != result["build"]["sha256"] or "_Add" not in result["build"]["exports"]:
        raise ValueError(tr("生成结果与输入 DLL 不一致，已停止。"))
    exact = meta["reference"] == proposal["evidence"]["sha256"]
    files = {meta["owner"]:binary, **{name:text.encode() for name,text in meta["text"].items()}}
    for name, text in instructions(meta,digest,exact).items():
        files[name] = text.encode()
    for name in ("LICENSE","RED4ext.txt","RED4ext-third-party.md","Input-Loader-MIT.txt"):
        files["Licenses/"+name] = (LICENSES/name).read_bytes()
    stem = "Input-Loader-0.2.3" if exact else "XML-Input-"+proposal["evidence"]["sha256"][:10]
    target = publish(destination,files,stem+"-Mac-arm64-Experimental-"+BUILD)
    if not exact:
        details.append(tr("输入版本与参考 DLL 不同。只验证了共用的 XML 行为，其他功能未知。"))
    details.extend([tr("Mac 宿主通过 18/18 项，与 Windows 参考记录一致 16 项。"),
                    tr("另有两项差异。Mac 会创建缺失的缓存目录，并拒绝其他插件通过上级目录读取文件。"),
                    tr("已跳过游戏内加载。安装、卸载和已知问题见包内说明。"),str(target)])
    return {"verification":"xml" if exact else "xml-variant", "message":tr("已导出实验性 Mac Mod，未自动安装。"),"path":str(target),"details":details}
