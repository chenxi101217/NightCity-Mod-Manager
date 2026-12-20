"""Transactional ownership for the generated XML runtime.

The app authorizes exact target paths, captures the baseline under the
installer lock, and writes a per-transaction plan to the staged module.
A receipt is attached to the new file before each atomic rename.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from i18n import tr

PLAN = "io.nightcity.cache-plan.v2"
RECEIPT = "io.nightcity.cache-write.v1"
CACHE_PATHS = frozenset({"r6/cache/inputContexts.xml", "r6/cache/inputUserMappings.xml"})
# Only the managed rehearsal requests this optional file and route.
LOG_PATH = "red4ext/logs/input_loader.log"
ROUTE_PATH = "engine/config/platform/mac/input_loader.ini"
ROUTE_BYTES = (b'[Player/Input]\nInputContextFile = "cache/inputContexts.xml"\n'
               b'InputMappingFile = "cache/inputUserMappings.xml"\n')
OUTPUTS = CACHE_PATHS | {LOG_PATH}
LIMIT = 8 << 20


def fail():
    from cp2077_mods import ModError
    raise ModError(tr("运行时缓存的来源或内容已改变，操作已停止。请核对缓存和安装记录。"))


def preview(root, paths):
    from cp2077_mods import digest, game_path
    paths = list(paths)
    if not paths or len(paths)!=len(set(paths)) or not set(paths)<=OUTPUTS:
        fail()
    state={}
    for rel in paths:
        path=game_path(root,rel)
        if path.exists() and (not path.is_file() or path.stat().st_size>LIMIT):
            fail()
        state[rel]=digest(path) if path.exists() else None
    return state


def stamp(root, transaction, data, request):
    """Seal the staged library to this installation before the atomic commit.

    A pending or rolled-back journal cannot match the expected final bytes.
    The manager is the only writer of the journal and takes its exclusive lock.
    """
    from cp2077_mods import MAC_EXE, digest, game_path
    owner, baseline = request
    token = transaction.name
    binary = game_path(transaction, "stage/" + owner)
    executable = game_path(root, MAC_EXE)
    if (not re.fullmatch("[a-f0-9]{32}", token) or not baseline or not set(baseline)<=OUTPUTS
            or not re.fullmatch(r"red4ext/plugins/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.dylib", owner)
            or not executable.is_file() or not binary.is_file() or binary.stat().st_size>LIMIT
            or any(v is not None and not re.fullmatch("[a-f0-9]{64}",v) for v in baseline.values())):
        fail()
    if LOG_PATH in baseline and (set(baseline) != OUTPUTS or Path(owner).stem != Path(LOG_PATH).stem):
        fail()
    binary_digest = digest(binary)
    if not any(r["path"]==owner and r["new"]==binary_digest for r in data["files"]):
        fail()
    journal = json.dumps({**data, "status":"installed"}, ensure_ascii=False, indent=2).encode("utf-8")
    if len(journal)>LIMIT:
        fail()
    def identity(path):
        info = path.stat()
        return f"{info.st_dev}:{info.st_ino}"
    lines = [token, identity(root), identity(executable), MAC_EXE, owner, binary_digest,
             sha256(journal).hexdigest()]
    lines.extend(k+"\t"+(v or "-") for k,v in sorted(baseline.items()))
    plan = ("\n".join(lines)+"\n").encode("ascii")
    if len(plan)>1024:
        fail()
    result=subprocess.run(["/usr/bin/xattr","-wx",PLAN,plan.hex(),binary],
                          capture_output=True,timeout=5)
    if result.returncode:
        fail()
    # Filesystems that do not preserve extended attributes must fail closed.
    verify=subprocess.run(["/usr/bin/xattr","-px",PLAN,binary],capture_output=True,timeout=5)
    if verify.returncode or bytes.fromhex(verify.stdout.decode("ascii"))!=plan:
        fail()


def copy_preserving_metadata(source,destination):
    if destination.is_symlink():
        fail()
    # shutil.copy2 on macOS does not preserve a previous owner's extended attributes.
    result=subprocess.run(["/bin/cp","-p",source,destination],capture_output=True,timeout=10)
    if result.returncode:
        fail()


def reserve(root,transaction,rows,request):
    from cp2077_mods import game_path, digest
    owner,baseline=request
    if (not owner.startswith("red4ext/plugins/") or not owner.endswith(".dylib")
            or not any(r["path"]==owner for r in rows)
            or any(r["path"].casefold() in {s.casefold() for s in baseline} for r in rows)
            or preview(root,baseline)!=baseline):
        fail()
    token=transaction.name
    reserved=[]
    for rel,old in sorted(baseline.items()):
        if old is not None:
            backup=game_path(transaction,"backup/"+rel)
            backup.parent.mkdir(parents=True,exist_ok=True)
            copy_preserving_metadata(game_path(root,rel),backup)
            if digest(backup)!=old:
                fail()
        reserved.append({"path":rel,"old":old,"new":token,"runtime":"xml-cache-v1"})
    return reserved


def owns(path,token,rel,current):
    if rel not in OUTPUTS or not re.fullmatch("[a-f0-9]{32}",token):
        fail()
    if current is None:
        return False
    if not path.is_file() or path.is_symlink() or path.stat().st_size>LIMIT:
        fail()
    proc=subprocess.run(["/usr/bin/xattr","-px",RECEIPT,path],capture_output=True,timeout=5)
    if proc.returncode:
        return False
    try:
        marker=bytes.fromhex(proc.stdout.decode("ascii"))
    except ValueError:
        return False
    return marker==(token+"|"+rel+"|"+current).encode("ascii")
