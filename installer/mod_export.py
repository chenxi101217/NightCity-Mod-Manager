"""Offline input routing and complete Mac ZIP assembly. Never loads mod code."""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import cp2077_mods as mods
from i18n import tr
from dll_export import ROOT, BUILD
import dll_recovery
import runtime_cache
import port_library

# Only interface lines are retained. Never forward scripts or asset data to inference.
DECL = re.compile(rb'^\s*((?:(?:public|private|protected|final|static|abstract|native|cb|exec|persistent)\s+)+)'
                  rb'(func|class|struct|let|enum)\s+([A-Za-z_]\w*)')
HOOKS = {".asi", ".exe", ".bat", ".cmd", ".ps1", ".lnk", ".msi", ".vbs", ".sh", ".so"}


def interface(stream):
    for line in stream:
        m = DECL.match(line)
        if m and b"native" in m[1].split():
            declaration = line.split(b"//",1)[0].split(b"{",1)[0]
            yield m[2].decode(), sha256(b" ".join(declaration.split())).digest()


def overview(path):
    if path.suffix.lower() == ".dll":
        return "dll", [tr("单个 Windows DLL")]
    if path.suffix.lower() != ".zip":
        raise mods.ModError(tr("请选择 DLL 或 ZIP。"))
    with ZipFile(path) as z:
        members = mods.port_members(z)
        counts = Counter(Path(parts[-1]).suffix.lower() for _,parts in members)
        count = len(members)
        if not count:
            raise mods.ModError(tr("ZIP 中没有可用文件。"))
        if count == counts[".dll"] == 1:
            return "dll", [tr("ZIP 内只含一个 Windows DLL。")]
        lines = [tr("完整 Mod ZIP · 共 {n} 个文件").format(n=count)]
        lines.append("  ·  ".join(f"{n} × {ext[:20] or '—'}" for ext,n in sorted(counts.items())[:30]))
        if counts[".archive"] or counts[".xl"]:
            lines.append(tr("资源与 ArchiveXL → archive/Mac/mod"))
        if counts[".yaml"] or counts[".yml"]:
            lines.append(tr("插件内的 tweaks → r6/tweaks"))
        if counts[".reds"]:
            lines.append(tr("保留 REDscript 的目录结构，核对原生接口。"))
        if counts[".dll"]:
            lines.append(tr("原生组件需要匹配的 arm64 插件。完整 ZIP 不会发送给模型。"))
            for index,(member,parts) in enumerate((row for row in members if row[1][-1].lower().endswith(".dll")),1):
                if index>8:
                    break
                if member.file_size > dll_recovery.LIMIT:
                    continue
                try:
                    names = dict(dll_recovery.exports(z.read(member)))
                except ValueError:
                    lines.append(f"DLL {index} · "+tr("无法核对 Windows x64 导出表。"))
                    continue
                known = [name for name in ("Main","Query","Supports","Add") if name in names]
                lines.append(f"DLL {index} · x64 · "+(", ".join(known) or tr("未识别 RED4ext 入口。")))
        return "mod",lines


def direct_install_ready(path):
    try:
        target = Path(path) if isinstance(path, (str, os.PathLike)) else path
        count = 0
        seen = set()
        with ZipFile(target) as archive:
            files = archive.infolist()
            if (len(files) > 50_000
                    or any(info.file_size < 0 for info in files)
                    or sum(info.file_size for info in files) > 40 * 1024**3):
                return False
            for info in files:
                if info.is_dir():
                    continue
                parts = mods.relative_path(info.orig_filename)
                if "__MACOSX" in parts or parts[-1] == ".DS_Store" or parts[-1].startswith("._"):
                    continue
                if info.flag_bits & 1:
                    return False
                mode = info.external_attr >> 16
                if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
                    return False
                if (len(parts) < 4
                        or [p.lower() for p in parts[:3]] not in (
                            ["archive", "pc", "mod"], ["archive", "mac", "mod"])
                        or Path(parts[-1]).suffix.lower() != ".archive"):
                    return False
                key = mods.folded("/".join(["archive", "Mac", "mod", *parts[3:]]))
                if key in seen:
                    return False
                seen.add(key)
                with archive.open(info) as stream:
                    if stream.read(4) != b"RDAR":
                        return False
                count += 1
        if count < 1:
            return False
        pkg = mods.inspect(target)
        return bool(not pkg.errors and pkg.framework is None and len(pkg.members) == count)
    except Exception:
        return False


def target_uuid():
    sys.path.insert(0,str(ROOT/"evaluation"))
    import native
    path = ROOT/"PortTools/cyberpunk2077_addresses.json"
    if not path.exists() and (ROOT/"installer").is_dir():
        path = ROOT/".local-ai/eval/loader"/path.name
    blob = path.read_bytes()
    if sha256(blob).hexdigest()!=native.PINS[path.name]:
        raise mods.ModError(tr("无法确认离线工具的目标版本。"))
    return json.loads(blob)["uuid"]


def layout(parts):
    parts,note = mods.redmod_targets(parts)
    if not parts:
        if note:
            raise mods.ModError(tr("包含不支持的 REDmod 运行时文件。"))
        return None
    ext = Path(parts[-1]).suffix.lower()
    if mods.folded(parts[-1])==mods.folded(mods.PARTIAL_MARKER):
        raise mods.ModError(tr("这是不完整的移植材料，请选择原始 ZIP。"))
    if ext==".dylib" and (parts[:2]!=["red4ext","plugins"] or len(parts)<4):
        raise mods.ModError(tr("Mac 插件必须位于 RED4ext 插件目录。"))
    if ext in HOOKS or parts[:2]==["bin","x64"]:
        raise mods.ModError(tr("存在不能迁移的运行时组件 {ext}。").format(
            ext=ext or "/".join(parts)))
    if ext==".dll" and (len(parts)!=4 or parts[:2]!=["red4ext","plugins"]):
        raise mods.ModError(tr("DLL 不在标准 RED4ext 插件目录，无法确认依赖关系。"))
    if parts[:3] == ["archive","pc","mod"]:
        parts = ["archive","Mac","mod",*parts[3:]]
    if (len(parts)>=5 and parts[:2]==["red4ext","plugins"] and parts[3].lower()=="tweaks"
            and ext in (".yaml",".yml")):
        parts = ["r6","tweaks",parts[2],*parts[4:]]
    if "/".join(parts)==runtime_cache.ROUTE_PATH:
        return runtime_cache.ROUTE_PATH
    target = mods.payload_path(parts)
    if not target and ext in (".archive",".xl") and len(parts)<=2:
        target = "archive/Mac/mod/"+parts[-1]
    if not target:
        if len(parts)>1 and parts[-2].casefold()=="licenses" and ext in (".txt",".md",""):
            return "LICENSE."+parts[-1]
        if re.match(r"^(readme|license|changelog|credits|notice)(\.|$)",parts[-1],re.I):
            return parts[-1]
        raise mods.ModError(tr("无法确定 {ext} 的安装位置，已停止打包。").format(ext=ext or "—"))
    return target


def inventory(archive):
    result = {}
    for info,parts in mods.port_members(archive):
        path = layout(parts)
        if path is None:
            continue
        if path==runtime_cache.ROUTE_PATH and (info.file_size!=len(runtime_cache.ROUTE_BYTES) or
                archive.read(info)!=runtime_cache.ROUTE_BYTES):
            raise mods.ModError(tr("平台路由与已知的 Mac 配置不一致。"))
        key = mods.folded(path)
        if key in result:
            raise mods.ModError(tr("多个文件映射到同一个 Mac 路径。"))
        result[key]=(path,archive,info)
    return result


def declarations(entries):
    found=Counter()
    for path,archive,info in entries.values():
        if path.lower().endswith(".reds"):
            if info.file_size>8<<20:
                raise mods.ModError(tr("脚本太大，无法核对接口。"))
            with archive.open(info) as stream:
                found.update(interface(stream))
    return found


def overlay(base, paired, expected):
    plugins={k for k in paired if k.endswith(".dylib")}
    if (not plugins or not plugins<=expected or any(k.endswith(".dll") for k in paired)):
        raise mods.ModError(tr("配套包包含 Windows DLL 或不匹配的插件。请选择作者为同一版本提供的 Mac ZIP。"))
    for k,row in paired.items():
        if k in base and k.endswith(".reds") and declarations({k:row})!=declarations({k:base[k]}):
            raise mods.ModError(tr("配套脚本的原生接口与原包不一致。"))
        if k not in base or k.endswith(".dylib") or "/" in k:
            base[k]=row


def pair_folder(source, digest):
    """Use the exact input bytes and SDK target. Never use the archive name as identity."""
    return source/"mac-ports"/target_uuid()/"by-dll"/digest


def require_single(entries):
    plugins=[k for k in entries if k.endswith(".dylib")]
    if (len(plugins)!=1 or len(plugins[0].split("/"))!=4 or
            any(k.endswith(".dll") for k in entries)):
        raise mods.ModError(tr("配对需要一个完整的 Mac ZIP，内含一个 RED4ext 原生插件，不能混入 Windows DLL。"))
    return plugins[0]


def register_single(path, companion, source):
    import dll_trial
    raw=dll_trial.read_one(path)
    if not dll_recovery.LOADER<=set(dict(dll_recovery.exports(raw))):
        raise mods.ModError(tr("缺少 RED4ext 入口，无法登记配对。"))
    digest=sha256(raw).hexdigest()
    dest=pair_folder(source,digest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as scratch:
        tmp=Path(scratch)
        stage=tmp/"pair"
        stage.mkdir()
        checked=stage/"mac.zip"
        shutil.copyfile(companion,checked)
        with ZipFile(checked) as z:
            entries=inventory(z)
            key=require_single(entries)
            validate_plugin(z,entries[key][2],tmp/"inspect.dylib")
            if z.testzip() is not None:
                raise mods.ModError(tr("配套包的内容校验失败。"))
        checksum=mods.digest(checked)
        (stage/"sha256").write_text(checksum,encoding="ascii")
        (stage/"pair.json").write_text(json.dumps({"dll":digest,"mac":checksum,"module":key}),encoding="utf-8")
        try:
            stage.rename(dest)
        except OSError:
            if not dest.is_dir() or (dest/"pair.json").read_bytes()!=(stage/"pair.json").read_bytes() or mods.digest(dest/"mac.zip")!=checksum:
                raise mods.ModError(tr("这个 DLL 已有不同的配对，未覆盖。"))
    return {"message":tr("已登记 DLL 内容与 Mac ZIP 的配对。未验证运行行为。"),
            "details":["SHA-256  "+digest,key,str(dest)]}


def saved_pair(source,digest,tmp,stack):
    location=pair_folder(source,digest)
    if not location.is_dir():
        return
    checked=tmp/(digest+".zip")
    mods.library_copy(location,checked)
    archive=stack.enter_context(ZipFile(checked))
    entries=inventory(archive)
    key=require_single(entries)
    record=json.loads((location/"pair.json").read_text(encoding="utf-8"))
    if record!={"dll":digest,"mac":mods.digest(checked),"module":key}:
        raise mods.ModError(tr("移植配对信息已改变，已停止复用。"))
    return key,entries


def validate_plugin(archive, member, binary):
    if member.file_size>256<<20:
        raise mods.ModError(tr("Mac 插件体积异常，已停止。"))
    with archive.open(member) as reader, binary.open("xb") as writer:
        shutil.copyfileobj(reader,writer)
    if not mods.valid_mac_plugin(binary):
        raise mods.ModError(tr("Mac 插件未通过 arm64、签名或 RED4ext 入口检查。"))


def matched_single(raw, request, output, lines):
    """An explicitly paired binary or source is a port, never a model verification."""
    digest=sha256(raw).hexdigest()
    source=Path(request["source"])
    with TemporaryDirectory(prefix="nc-single-") as scratch, ExitStack() as stack:
        tmp=Path(scratch)
        saved=saved_pair(source,digest,tmp,stack)
        if saved:
            key,entries=saved
            lines.append(tr("已按 DLL 摘要复用登记的 Mac 版本。"))
        else:
            sources=_discover_sources(request.get("portKit") or None,lines)
            projects=[source for source in sources
                      if getattr(source,"error",None) is None
                      and digest in (source.manifest.get("dll_sha256") or [])]
            if not projects:
                return None
            priority={"builtin":0,"kit":1,"user":2}
            projects.sort(key=lambda item:(priority.get(item.kind,3),str(item.root)))
            if len(projects)>1 and projects[0].kind==projects[1].kind:
                raise mods.ModError(tr("多个源码项目声明了相同的 DLL 摘要，无法安全选择。"))
            candidate=projects[0]
            state=port_library.trust_state(candidate,request.get("portTrustSha256"))
            if state!="trusted":
                message=(tr("移植源码在上次信任后发生了变化，请重新核对来源并确认信任。")
                         if state=="changed" else
                         tr("找到匹配的移植（{label}），请确认来源可信后再编译。").format(
                             label=candidate.label))
                raise TrustNeeded(message,trust_digest=candidate.digest,
                                  trust_label=candidate.label)
            if request.get("portTrustSha256")==candidate.digest:
                port_library.remember_trust(candidate)
            name=candidate.manifest["plugin"]
            library=candidate.manifest["dylib"]
            if not mods.valid_plugin_name(library) or not library.lower().endswith(".dylib"):
                raise mods.ModError(tr("移植项目的原生库文件名无效。"))
            port={**candidate.manifest,"dir":str(candidate.root),"dylib":library}
            lines.append(tr("发现本地项目")+" · "+str(candidate.root))
            built=compile_project(port,tmp,True,kit=candidate.kit)
            owner=f"red4ext/plugins/{name}/{library}"
            key=mods.folded(owner)
            entries={key:(owner,None,built)}
            lines.append(tr("已通过移植库匹配并编译：{plugin} · {label} · {tier}").format(
                plugin=name,label=candidate.label,tier=tr("摘要精确匹配")))
        lines.extend(["SHA-256  "+digest,key])
        target,needs=publish(entries,output,Path(key).stem+"-Mac-Manual-"+BUILD,tmp)
        if needs:
            lines.append(tr("检测到的依赖")+" · "+", ".join(needs))
        lines.extend([tr("仅核对文件布局及原生组件格式。未进行 Windows 行为对照或游戏内加载。请手动检查后安装。"),str(target)])
        return {"ok":True,"path":str(target),"inputKind":"dll","details":lines,
                "message":tr("已导出匹配的 Mac 移植。未自动安装，行为未经验证。"),
                "warnings":[tr("已生成实验性 Mac 包：仅完成文件布局、格式与静态匹配检查（含适用的原生编译检查），未进行 Windows 行为对照或游戏内加载验证，请自行评估后手动安装。")]}


class TrustNeeded(mods.ModError):
    def __init__(self,message,*,trust_digest="",trust_label=""):
        super().__init__(message)
        self.trust_digest=trust_digest
        self.trust_label=trust_label


def build_project(port, original, wanted, tmp, trusted):
    # Match an imported project by its declared DLL digest or by a nonempty
    # interface set. A same-named directory is never enough to run a build.
    path,archive,member = original
    if member.file_size>64<<20:
        return
    if mods.folded(port.get("dylib") or port["plugin"]+".dylib")!=Path(wanted).name:
        return
    pin = port.get("dll_sha256")
    if pin:
        if pin!=sha256(archive.read(member)).hexdigest():
            return
    else:
        expected=Counter()
        for file in (port["dir"]/"reference").rglob("*.reds"):
            if not file.is_symlink() and file.is_file() and file.stat().st_size<=8<<20:
                with file.open("rb") as f:
                    expected.update(interface(f))
        group=mods.folded(path.rsplit("/",1)[0])+"/"
        current=declarations({k:v for k,v in inventory(archive).items() if k.startswith(group)})
        if not expected or expected!=current:
            return
    return compile_project(port,tmp,trusted)


def _prepare_offline_tools(native):
    packaged=ROOT/"PortTools"
    if not ((packaged/"red4ext_plugin_check").is_file()
            and (packaged/"cyberpunk2077_addresses.json").is_file()):
        packaged=ROOT/".local-ai"/"eval"/"loader"
    native.LOADER.mkdir(parents=True,exist_ok=True)
    for name,expected in native.PINS.items():
        tool=packaged/name
        if (not tool.is_file() or tool.is_symlink()
                or sha256(tool.read_bytes()).hexdigest()!=expected):
            raise mods.ModError(tr("缺少已校验的离线检查工具。请使用完整预览版。"))
        target=native.LOADER/name
        target.write_bytes(tool.read_bytes())
        target.chmod(0o600 if name.endswith(".json") else 0o700)


def _discover_sources(custom_kit,lines):
    """Load the bundled library even when an optional custom kit is broken."""
    try:
        return port_library.discover_sources(custom_kit=custom_kit,project_root=ROOT)
    except port_library.PortError as error:
        lines.append(tr("无法读取移植工具包：{reason}").format(reason=str(error)))
        try:
            return port_library.discover_sources(
                custom_kit=None,project_root=ROOT,use_env=False)
        except port_library.PortError as fallback:
            lines.append(tr("无法读取移植工具包：{reason}").format(reason=str(fallback)))
            return []


def compile_project(port,tmp,trusted,kit=None):
    if not trusted:
        raise TrustNeeded(tr("找到接口或摘要匹配的本地源码项目。请核对来源，再选择“信任并编译项目”。"))
    sys.path.insert(0,str(ROOT/"evaluation"))
    import native
    native.workspace(tmp)
    _prepare_offline_tools(native)
    # Imported user ports live outside the kit and have no SDK of their own.
    # Only pass ``kit`` when it actually carries an SDK; otherwise port_build
    # falls back to the bundled (or NIGHTCITY_PORT_KIT) SDK.
    sdk=None
    if kit is not None:
        candidate=Path(kit).expanduser()
        if (candidate/"sdk/include").is_dir():
            sdk=candidate
    return mods.port_build(None,"native",port,offline_tools=native.LOADER,kit=sdk)


def compile_match(match,tmp):
    """Build a port-library match; trust was already checked by resolution."""
    port={**match.source.manifest,"dir":str(match.source.root),"dylib":match.dylib}
    return compile_project(port,tmp,True,kit=match.source.kit)


def publish(entries, folder, stem, tmp):
    if not folder.is_absolute() or folder.is_symlink():
        raise mods.ModError(tr("请选择有效的导出目录。"))
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".nc-port-",dir=folder) as work:
        output=Path(work)/"port.zip"
        with ZipFile(output,"x",compression=ZIP_DEFLATED,allowZip64=True) as result:
            for key,(path,archive,info) in entries.items():
                if key.endswith(".dll"):
                    raise mods.ModError(tr("仍有 Windows DLL，已停止打包。"))
                if archive is None:
                    result.write(info,path)
                else:
                    with archive.open(info) as read, result.open(path,"w",force_zip64=info.file_size>=2**31) as write:
                        shutil.copyfileobj(read,write,1024*1024)
        check=mods._inspect_members(output,identify_frameworks=False,manual_export=True)
        if check.errors:
            raise mods.ModError("\n".join(check.errors[:4]))
        with ZipFile(output) as z:
            for index,(member,rel) in enumerate(check.members):
                if rel.lower().endswith(".dylib"):
                    validate_plugin(z,member,tmp/f"native-{index}.dylib")
        for number in range(1,1001):
            name=stem+("" if number==1 else "-"+str(number))+".zip"
            try:
                os.link(output,folder/name)
                return folder/name, sorted(check.needs)
            except FileExistsError:
                continue
        raise mods.ModError(tr("请更换输出目录。"))


def add_surface(lines, entries):
    surface=declarations(entries)
    if surface:
        kinds=Counter()
        for (kind,_),count in surface.items():
            kinds[kind]+=count
        lines.append(tr("脚本原生声明")+" · "+", ".join(f"{n} {k}" for k,n in sorted(kinds.items())))


def auto_port_offer(path, missing_count):
    """Describe whether unmatched Windows DLL(s) may be offered for explicit AI porting.

    This only reads the ZIP and never contacts a model. All normal port lookups
    have already failed before the caller asks. Eligibility requires 1..limit
    unmatched standalone RED4ext plugin DLLs where every plugin ships parseable
    REDscript native declarations.
    """
    import ai_port
    limit = ai_port.MAX_AUTO_PORT_DLLS
    if missing_count < 1:
        return {"eligible": False, "reason": tr("没有需要自动移植的未匹配 DLL。")}
    if missing_count > limit:
        return {"eligible": False,
                "reason": tr("自动移植一次最多支持 {limit} 个未匹配的 DLL（当前有 {count} 个）。").format(
                    limit=limit, count=missing_count)}
    pin_dir = None
    try:
        pin_dir, pinned, zip_sha = ai_port._pin_archive(Path(path))
        items = ai_port.reds_materials(pinned, max_dlls=limit, expected_count=missing_count)
    except (mods.ModError, OSError, ValueError) as error:
        return {"eligible": False, "reason": str(error)}
    finally:
        if pin_dir is not None:
            shutil.rmtree(pin_dir, ignore_errors=True)
    dlls = [{"plugin": dll[2], "dll": dll[-1], "interfaces": len(surface)}
            for dll, surface, _, _ in items]
    if len(dlls) == 1:
        first = dlls[0]
        return {"eligible": True, "plugin": first["plugin"], "dll": first["dll"],
                "interfaces": first["interfaces"], "zipSha256": zip_sha, "dlls": dlls}
    return {"eligible": True,
            "plugin": ", ".join(item["plugin"] for item in dlls),
            "dll": ", ".join(item["dll"] for item in dlls),
            "interfaces": sum(item["interfaces"] for item in dlls),
            "zipSha256": zip_sha,
            "dlls": dlls}


def convert(path, request, lines):
    source=Path(request["source"])
    folder=Path(request["output"]) if request.get("output") else source/"mods"
    with TemporaryDirectory(prefix="nc-full-mod-") as scratch, ExitStack() as stack:
        tmp=Path(scratch)
        archive=stack.enter_context(ZipFile(path))
        entries=inventory(archive)
        required={key[:-4]+".dylib":entries.pop(key) for key in list(entries) if key.endswith(".dll")}
        add_surface(lines,entries)
        if required:
            matches={} if request.get("macZip") else mods.library_matches(
                path,source,None,"native",target_uuid=target_uuid())
            replacements=[]
            if request.get("macZip"):
                replacements.append(Path(request["macZip"]))
            else:
                for i,entry in enumerate(matches.values()):
                    checked=tmp/f"paired-{i}.zip"
                    mods.library_copy(entry,checked)
                    replacements.append(checked)
            for replacement in replacements:
                mac=stack.enter_context(ZipFile(replacement))
                overlay(entries,inventory(mac),required.keys())
            if replacements:
                lines.append(tr("已匹配配套的 Mac 发行包。"))
        for key,(original,package,member) in required.items():
            if key in entries or member.file_size>dll_recovery.LIMIT:
                continue
            with package.open(member) as reader:
                digest=sha256()
                for chunk in iter(lambda:reader.read(1024*1024),b""):
                    digest.update(chunk)
            saved=saved_pair(source,digest.hexdigest(),tmp,stack)
            if saved:
                owner,paired=saved
                if owner!=key:
                    lines.append(tr("已登记的 DLL 目标目录不一致，未自动合并。"))
                    continue
                # A component may supply its own plugin assets. Do not replace
                # the surrounding release's settings or add unrelated mods.
                prefix=owner.rsplit("/",1)[0]+"/"
                for rel,entry in paired.items():
                    if rel==owner or rel.startswith(prefix) or rel==runtime_cache.ROUTE_PATH:
                        if rel not in entries:
                            entries[rel]=entry
                        elif rel.endswith(".reds") and declarations({rel:entry})!=declarations({rel:entries[rel]}):
                            raise mods.ModError(tr("配套脚本的原生接口与原包不一致。"))
                    elif "/" in rel:
                        raise mods.ModError(tr("配对插件还依赖共享文件，请为完整 Mod 指定配套的 Mac 包。"))
                    else:
                        notice="NOTICE."+Path(owner).stem+"."+entry[0]
                        entries.setdefault(mods.folded(notice),(notice,entry[1],entry[2]))
                lines.append(tr("按 DLL 摘要匹配独立插件")+" · "+key)
        missing=[]
        try:
            needs=port_library.analyze_zip(path)
        except port_library.PortError as error:
            needs=[]
            lines.append(tr("无法识别原生组件目录：{reason}").format(reason=str(error)))
        # Match each Windows DLL against the portable source library. Exact
        # digest matches win; interface-only matches are labelled honestly.
        pending=[(mods.folded(f"red4ext/plugins/{need.plugin_dir}/{Path(need.dll_name).stem}.dylib"),need)
                 for need in needs]
        pending=[(key,need) for key,need in pending if key in required and key not in entries]
        if pending:
            sources=_discover_sources(request.get("portKit") or None,lines)
            resolutions=[]
            blocked=None
            for key,need in pending:
                try:
                    resolved=port_library.resolve(
                        need,sources,trust_digest=request.get("portTrustSha256"))
                except port_library.PortError as error:
                    lines.append(tr("移植匹配失败：{reason}").format(reason=str(error)))
                    continue
                resolutions.append((key,resolved))
                if resolved.needs_trust:
                    blocked=resolved
                    break
            if blocked is not None:
                match=blocked.match
                lines.append(tr("发现移植来源")+" · "+match.source.label+" · "+str(match.source.root))
                lines.append(str(blocked.message))
                message=(tr("移植源码在上次信任后发生了变化，请重新核对来源并确认信任。")
                         if blocked.reason=="changed" else
                         tr("找到匹配的移植（{label}），请确认来源可信后再编译。").format(
                             label=match.source.label))
                return {"ok":False,"message":message,"details":lines,"inputKind":"mod",
                        "needsProjectTrust":True,"trustDigest":blocked.trust_digest,
                        "trustLabel":match.source.label}
            for key,resolved in resolutions:
                if not resolved.ok:
                    lines.append(str(resolved.message))
                    continue
                match=resolved.match
                try:
                    built=compile_match(match,tmp)
                except (mods.ModError,OSError,ValueError) as error:
                    raise mods.ModError(tr("移植项目编译失败（{plugin}）：{error}").format(
                        plugin=match.source.manifest.get("plugin",""),error=str(error)))
                actual=match.target
                newkey=mods.folded(actual)
                if newkey!=key:
                    required.pop(key,None)
                if newkey in entries and newkey!=key:
                    raise mods.ModError(tr("移植目标与已有文件冲突：{path}").format(path=actual))
                entries[newkey]=(actual,None,built)
                lines.append(tr("已通过移植库匹配并编译：{plugin} · {label} · {tier}").format(
                    plugin=match.source.manifest.get("plugin",""),label=match.source.label,
                    tier=(tr("摘要精确匹配") if match.tier=="exact"
                          else tr("接口兼容匹配（尚未用该 DLL 摘要验证）"))))
        for key,original in required.items():
            if key in entries:
                continue
            missing.append(original[0])
        if missing:
            lines.append(tr("缺少对应的 Mac 插件")+" · "+", ".join(missing[:12]))
            lines.append(tr("DLL 入口无法证明脚本原生函数的实现。只移除 DLL 会使依赖它的脚本失效。"))
            lines.append(tr("选择作者为同一版本发布的 Mac ZIP，或导入可信源码项目。没有移植时，需要实现原生接口并验证回调与资源生命周期。"))
            offer=auto_port_offer(path,len(missing)) if request.get("aiOffer", True) else None
            if offer is not None and offer["eligible"]:
                items=offer.get("dlls") or []
                if len(items)>1:
                    summary=", ".join(f"{item['plugin']} ({item['interfaces']})" for item in items)
                    lines.append(tr("可尝试 AI 自动移植（共 {n} 个插件，{count} 个 native 接口声明）：{plugins}。").format(
                        n=len(items),count=offer["interfaces"],plugins=summary))
                    lines.append(tr("AI 生成与本地编译只做静态检查，不证明 Windows 行为或游戏内加载。"))
                    message=tr("缺少匹配的原生插件。可用 AI 自动移植这些 DLL（{plugins}）；确认后才会发送接口材料并生成，尚未导出。").format(
                        plugins=", ".join(item["plugin"] for item in items))
                else:
                    lines.append(tr("可尝试 AI 自动移植：{plugin} · {count} 个 native 接口声明。").format(
                        plugin=offer["plugin"],count=offer["interfaces"]))
                    lines.append(tr("AI 生成与本地编译只做静态检查，不证明 Windows 行为或游戏内加载。"))
                    message=tr("缺少匹配的原生插件。可用 AI 自动移植此 DLL；确认后才会发送接口材料并生成，尚未导出。")
            else:
                message=tr("缺少匹配的原生插件，不支持自动生成。未导出残缺包。")
            result={"ok":False,"message":message,"details":lines}
            if offer is not None:
                result["aiPort"]=offer
            return result
        if request.get("macZip") and not required:
            raise mods.ModError(tr("原始 ZIP 没有需要配对的 DLL。"))
        stem=path.stem[:80]+"-Mac-Experimental-"+BUILD
        target,needs=publish(entries,folder,stem,tmp)
        if needs:
            lines.append(tr("检测到的依赖")+" · "+", ".join(needs))
        lines.append(tr("仅核对文件布局及原生组件格式。未进行 Windows 行为对照或游戏内加载。请手动检查后安装。"))
        lines.append(str(target))
        return {"ok":True,"path":str(target),"details":lines,
                "message":tr("已生成实验性完整 Mod ZIP，未自动安装。"),
                "warnings":[tr("已生成实验性 Mac 包：仅完成文件布局、格式与静态匹配检查（含适用的原生编译检查），未进行 Windows 行为对照或游戏内加载验证，请自行评估后手动安装。")]}


def route(request):
    path=Path(request["zip"])
    kind,lines=overview(path)
    command=request["command"]
    if command=="register-single":
        if kind!="dll":
            return {"ok":False,"inputKind":kind,"message":tr("完整 Mod 请使用“登记配套 Mac ZIP”。"),"details":lines}
        return register_single(path,Path(request["macZip"]),Path(request["source"]))
    if command=="mod-overview":
        if kind=="mod":
            try:
                with ZipFile(path) as archive:
                    entries=inventory(archive)
                    add_surface(lines,entries)
            except mods.ModError as error:
                return {"inputKind":kind,"ok":False,"message":str(error),"details":lines,"directInstall":False}
        direct=bool(kind=="mod" and request.get("profile","native")=="native" and direct_install_ready(path))
        if direct:
            lines.append(tr("纯资源包（.archive）：无需重打包，可直接进入 Mac 安装预览。"))
        return {"ok":True,"message":lines[0],"details":lines,"inputKind":kind,"directInstall":direct}
    if kind=="dll":
        import dll_trial
        if command=="dll-trial":
            return dll_trial.trial(path,request.get("game"))
        output=Path(request["output"]) if request.get("output") else Path(request["source"])/"mods"
        if not output.exists():
            output.mkdir(parents=True)
        raw=dll_trial.read_one(path)
        try:
            match=matched_single(raw,request,output,lines)
            if match is not None:
                return match
        except (mods.ModError,OSError,ValueError) as error:
            result={"ok":False,"message":str(error),"inputKind":"dll","details":lines,
                    "needsProjectTrust":isinstance(error,TrustNeeded)}
            if isinstance(error,TrustNeeded):
                result["trustDigest"]=error.trust_digest
                result["trustLabel"]=error.trust_label
            return result
        result=dll_trial.trial(path,None,export_to=output,raw=raw)
        result["inputKind"]="dll"
        result["details"]=lines+result.get("details",[])
        return result
    if command=="dll-trial":
        return {"ok":False,"inputKind":"mod","message":tr("这是完整 Mod。请到「转换 Mod ZIP」选择它，无需单独提取 DLL。"),"details":lines}
    if command=="dll-export":
        lines.insert(0,tr("检测到多文件输入，已切换到完整 Mod 转换。"))
    try:
        result=convert(path,request,lines)
    except TrustNeeded as error:
        result={"ok":False,"message":str(error),"details":lines,"needsProjectTrust":True,
                "trustDigest":error.trust_digest,"trustLabel":error.trust_label}
    except (mods.ModError,OSError,ValueError) as error:
        result={"ok":False,"message":str(error),"details":lines}
    return {**result,"inputKind":"mod"}
