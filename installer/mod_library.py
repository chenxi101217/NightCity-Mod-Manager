"""ZIP index and reversible sets of managed files. The index is never a write authority."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import time
from uuid import uuid4
from zipfile import ZipFile

import cp2077_mods as mods
from i18n import current_language, tr


def fingerprint(path):
    try:
        entry = path.stat()
        return [entry.st_dev, entry.st_ino, entry.st_size, entry.st_mtime_ns, entry.st_ctime_ns]
    except FileNotFoundError:
        return None


@contextmanager
def index():
    """Best effort only. An absent, locked or damaged index must not block a scan."""
    db = None
    try:
        folder = mods.setup_cache_dir().parent
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        file = folder / "library-v1.sqlite"
        if not file.is_symlink() and not folder.is_symlink():
            db = sqlite3.connect(file, timeout=0.12)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("CREATE TABLE IF NOT EXISTS packages (path TEXT PRIMARY KEY, meta TEXT)")
    except (OSError, sqlite3.Error):
        if db:
            db.close()
        db = None
    try:
        yield db
    finally:
        if db:
            try:
                db.commit()
            except sqlite3.Error:
                pass
            db.close()


def destination(rel, edition):
    if edition == "native" and rel.lower().startswith("archive/pc/mod/"):
        return "archive/Mac/mod/" + rel[len("archive/pc/mod/"):]
    return rel


def manageable(paths, framework=None):
    protected = {mods.folded(rel) for group in mods.MAC_MARKERS.values() for rel in group}
    protected.update(mods.EXACT)
    return bool(paths) and not framework and all(
        mods.folded(p) not in protected and mods.payload_path(mods.relative_path(p)) == p
        and mods.folded(p).startswith(mods.SUBTREES) for p in paths)


def target_stats(root, paths):
    return [fingerprint(mods.game_path(root, rel)) for rel in paths] if root else []


def indexed(db, path, root, edition, group, inspect_one):
    stamp = fingerprint(path)
    key = [stamp, str(root), edition, group, current_language()]
    if db and stamp:
        try:
            result = db.execute("SELECT meta FROM packages WHERE path=?", (str(path),)).fetchone()
            if result:
                meta = json.loads(result[0])
                if meta["key"] == key and meta["targets"] == target_stats(root, meta["paths"]):
                    return meta["row"]
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, mods.ModError):
            pass
    row, package = inspect_one()
    if not stamp or row["errors"]:
        return row
    paths = [destination(rel, edition) for _, rel in package.members]
    row.update(modID=mods.digest(path), size=stamp[2], fileCount=len(paths),
               manageable=manageable(paths, package.framework))
    if db and fingerprint(path) == stamp:
        try:
            payload = dict(key=key, row=row, paths=paths, targets=target_stats(root, paths))
            db.execute("INSERT OR REPLACE INTO packages VALUES(?,?)", (str(path), json.dumps(payload)))
        except (OSError, sqlite3.Error, mods.ModError):
            pass
    return row


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def invalid():
    raise mods.ModError(tr("文件归属记录无效。请先检查操作记录和备份。"))


def changed():
    raise mods.ModError(tr("预览后文件状态发生变化，请重新预览再安装。"))


def identifier(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def live(state):
    """The last committed journal owns the inventory. Rolling it back reveals its predecessor."""
    records = []
    for record in mods.history_entries(state):
        if record["status"] != "installed":
            continue
        key = record["id"]
        data = mods.read_journal(mods.game_path(state, key + "/journal.json"))
        if not data:
            invalid()
        stamp = data.get("createdAt")
        records.append((stamp if isinstance(stamp, (int, float)) else record["mtime"], key, data))
    return sorted(records, key=lambda row: row[:2])


def check_latest(state, key):
    if next((k for _, k, d in reversed(live(state)) if "library" in d), None) != key:
        raise mods.ModError(tr("请先回退更新的管理操作，或在 Mod 管理中单独停用此包。"))


def active(lib):
    return [item for item in lib["items"] if item["active"]]


def ownership(lib):
    owners = {}
    for item in active(lib):
        for rel, digest in item["files"].items():
            owners.setdefault(rel, []).append((item, digest))
    return owners


def inventory(records, edition):
    for _, _, record in reversed(records):
        if "library" not in record:
            continue
        lib = record["library"]
        if lib.get("edition") != edition:
            raise mods.ModError(tr("游戏目录的管理记录属于另一种游戏模式。请检查设置。"))
        seen = set()
        for item in lib["items"]:
            if not isinstance(item, dict) or type(item.get("active")) is not bool:
                invalid()
            if not (type(item.get("size")) is int and item["size"] >= 0
                    and isinstance(item.get("files"), dict) and len(item["files"]) == item.get("fileCount")
                    and isinstance(item.get("name"), str) and "/" not in item["name"]
                    and isinstance(item.get("needs"), list) and all(n in mods.FRAMEWORKS for n in item["needs"])
                    and all(isinstance(item.get(f), (int, float)) for f in ("installed", "updated"))):
                invalid()
            if not identifier(item["id"]) or item["id"] in seen or not manageable(item["files"]):
                invalid()
            seen.add(item["id"])
            if any(not identifier(value) for value in item["files"].values()):
                invalid()
        if set(lib["bases"]) != set(ownership(lib)):
            invalid()
        if any(h is not None and not identifier(h) for h in lib["bases"].values()):
            invalid()
        return lib
    return dict(edition=edition, items=[], bases={})


def summary(lib):
    return [{k: v for k, v in item.items() if k != "files"} for item in lib["items"]]


def describe(package, edition, now):
    path = package.path
    if package.errors or not isinstance(path, Path):
        return None
    members = [(info, destination(rel, edition)) for info, rel in package.members]
    if not manageable([rel for info, rel in members], package.framework):
        return None
    before = fingerprint(path)
    files = {}
    with ZipFile(path) as archive:
        for info, rel in members:
            with archive.open(info) as reader:
                files[rel] = mods.stream_digest(reader)
    key = mods.digest(path)
    if not before or before != fingerprint(path) or len(files) != len(members):
        changed()
    needs = set(package.needs)
    if edition == "native" and any(f.lower().startswith("archive/mac/mod/") for f in files):
        needs.add("archivexl")
    return dict(id=key, name=path.name, active=True, files=files, fileCount=len(files),
                needs=sorted(needs), size=before[2], installed=now, updated=now)


def current(root, rel):
    path = mods.game_path(root, rel)
    if path.exists() and not path.is_file():
        raise mods.ModError(tr("目标不是普通文件 {p0}").format(p0=path))
    return mods.digest(path) if path.is_file() else None


def external(rel):
    raise mods.ModError(tr("文件已在外部修改或移走，已保留现状：{path}").format(path=rel))


def record_install(root, state, data, edition, packages):
    incoming = [m for pkg in packages if (m := describe(pkg, edition, data["createdAt"]))]
    if not incoming:
        return
    lib = inventory(live(state), edition)
    previous = ownership(lib)
    spelling = {mods.folded(p): p for p in previous}
    items = {item["id"]: item for item in lib["items"]}
    bases = dict(lib["bases"])
    rows = {row["path"]: row for row in data["files"]}
    tracked = []
    for item in incoming:
        if not any(rel in rows or rel in previous for rel in item["files"]):
            continue
        tracked.append(item)
        for rel, digest in item["files"].items():
            if spelling.setdefault(mods.folded(rel), rel) != rel:
                raise mods.ModError(tr("目标路径仅大小写或编码不同，无法安全切换。"))
            row = rows.get(rel)
            old = row["old"] if row else current(root, rel)
            if (row["new"] if row else old) != digest:
                changed()
            if rel in previous and previous[rel][-1][1] != old:
                external(rel)
            bases.setdefault(rel, old)
        earlier = items.pop(item["id"], None)
        if earlier:
            item["installed"] = earlier["installed"]
        items[item["id"]] = item
    if not tracked:
        return
    incoming = tracked
    data.update(library=dict(edition=edition, items=list(items.values()), bases=bases),
                affected=list(dict.fromkeys(item["id"] for item in incoming)),
                autoPoint=len(incoming) > 1 or any(row["old"] for row in rows.values()))
    data["sources"] = list(dict.fromkeys(data["sources"] + [i["name"] for i in incoming]))


def dependency_check(root, item, edition):
    seen = set()
    def require(name):
        if name in seen:
            return
        seen.add(name)
        if name not in mods.FRAMEWORKS:
            invalid()
        for other in mods.FRAMEWORKS[name][1]:
            require(other)
        if edition == "native" and name != "virtual-atelier":
            mods.mac_dependency(root, name)
        elif not all(mods.game_path(root, rel).is_file() and mods.game_path(root, rel).stat().st_size
                     for rel in mods.FRAMEWORKS[name][0]):
            raise mods.ModError(tr("缺少前置 {name}，请先通过安装预览配置依赖。").format(name=name))
    for name in item["needs"]:
        require(name)


def backup_map(state, records):
    sources = {}
    for _, key, data in records:
        if data.get("kind") == "frameworks":
            continue
        for row in data["files"]:
            if row["old"]:
                sources[row["path"], row["old"]] = (key, row["path"])
    return sources


def get_backup(state, ref, expected):
    key, rel = ref
    path = mods.game_path(state, key + "/backup/" + rel)
    if not path.is_file() or mods.digest(path) != expected:
        raise mods.ModError(tr("备份缺失或已改变 {p0}").format(p0=rel))
    return path


def checkpoints(state, records, edition):
    empty = dict(edition=edition, items=[], bases={})
    snapshots = {"empty": empty}
    previous = empty
    result = {}
    for stamp, key, data in records:
        if "library" not in data:
            continue
        if data.get("autoPoint"):
            result[key] = (stamp, "", previous)
        snapshots[key] = previous = data["library"]
    folder = mods.game_path(state, "points")
    if folder.is_dir():
        for f in folder.glob("*.json"):
            if f.is_symlink() or not re.fullmatch("[0-9a-f]{32}", f.stem):
                continue
            try:
                row = json.loads(f.read_text())
                if row["edition"] == edition:
                    result[f.stem] = (f.stat().st_mtime, str(row["name"]), snapshots.get(row["snapshot"]))
            except (OSError, KeyError, ValueError, TypeError):
                continue
    return result


def point_rows(points):
    rows = []
    for key, (stamp, name, lib) in points.items():
        rows.append(dict(id=key, name=name, time=stamp, available=lib is not None,
                         files=sorted(ownership(lib)) if lib else [],
                         names=[item["name"] for item in active(lib)] if lib else []))
    return sorted(rows, key=lambda row: row["time"], reverse=True)


def save_point(state, records, edition, name):
    if not name.strip() or len(name) > 120:
        raise mods.ModError(tr("请填写恢复点名称。"))
    ref = next((key for _, key, data in reversed(records) if "library" in data), "empty")
    folder = mods.game_path(state, "points")
    folder.mkdir(mode=0o700, exist_ok=True)
    mods.write_json(folder / (uuid4().hex + ".json"), dict(name=name, snapshot=ref, edition=edition))


def obsolete(state):
    """Only regular, byte-verified backups of completed rollbacks can be reclaimed."""
    for row in mods.history_entries(state):
        if row["status"] != "rolled-back":
            continue
        key = row["id"]
        data = mods.read_journal(mods.game_path(state, key + "/journal.json"))
        if data and data["status"] == "rolled-back":
            for file in data["files"]:
                if file["old"]:
                    path = mods.game_path(state, key + "/backup/" + file["path"])
                    if path.is_file() and path.stat().st_nlink == 1 and mods.digest(path) == file["old"]:
                        yield key, file["path"], file["old"], path


def available_sources(request, ids, root):
    """Resolve only the ZIPs passed by the local library. Shared manifests never supply paths."""
    edition = request["profile"]
    result = {}
    for raw in request.get("files", []):
        path = Path(raw)
        if not path.is_file() or path.suffix.lower() != ".zip":
            continue
        key = mods.digest(path)
        if key not in ids or key in result:
            continue
        package = mods.inspect(path)
        item = describe(package, edition, 0)
        if not item or item["id"] != key:
            changed()
        # Reuse the same platform checks as normal installation.
        mods.plan_destinations(edition, root, mods.native_game_info(root) if edition == "native" else {}, [package])
        result[key] = (item, path, {destination(rel, edition): info for info, rel in package.members})
    return result


def resolve_set(root, records, lib, request, points):
    edition = request["profile"]
    action = request["action"]
    items = {m["id"]: m for m in lib["items"]}
    ids = request.get("ids", [])
    if not isinstance(ids, list) or not all(identifier(k) for k in ids) or len(set(ids)) != len(ids):
        invalid()
    wanted = [i["id"] for i in active(lib)]
    restore = None
    if action == "restore":
        ref = request.get("point")
        restore = points.get(ref, (None, None, None))[2]
        if restore is None:
            raise mods.ModError(tr("恢复点引用的记录已回退，无法再恢复。"))
        items = {i["id"]: i for i in restore["items"]}
        wanted = [i["id"] for i in active(restore)]
    elif action == "switch":
        wanted = ids
    elif action in ("disable", "enable", "uninstall") and len(ids) == 1:
        key = ids[0]
        if action == "enable":
            if key in wanted:
                changed()
            wanted.append(key)
        else:
            if key not in items or (action == "disable" and key not in wanted):
                changed()
            wanted = [other for other in wanted if other != key]
            if action == "uninstall":
                items.pop(key)
    else:
        invalid()
    sources = available_sources(request, set(wanted) - items.keys(), root) if set(wanted) - items.keys() else {}
    for key in wanted:
        if key not in items:
            if key not in sources:
                raise mods.ModError(tr("找不到匹配的 ZIP。请重新导入相同版本：{id}").format(id=key[:12]))
            items[key] = sources[key][0]
    selected = [dict(items[k], active=True) for k in wanted]
    disabled = [dict(i, active=False) for k, i in items.items() if k not in wanted]
    target = dict(edition=edition, items=disabled + selected, bases={})
    if restore is not None:
        target["items"] = restore["items"]
    inventory([(0, "", {"library": dict(target, bases=dict.fromkeys(ownership(target)))})], edition)
    return target, sources


def switch_plan(root, state, records, lib, request, points):
    target, sources = resolve_set(root, records, lib, request, points)
    before, after = ownership(lib), ownership(target)
    paths = sorted(before.keys() | after.keys())
    if len(set(map(mods.folded, paths))) != len(paths):
        raise mods.ModError(tr("目标路径仅大小写或编码不同，无法安全切换。"))
    backups = backup_map(state, records)
    previous = {m["id"] for m in active(lib)}
    for item in active(target):
        if item["id"] not in previous:
            dependency_check(root, item, request["profile"])
    changes, problems, payloads = [], [], {}
    for rel in paths:
        old = before.get(rel, [])
        new = after.get(rel, [])
        was = old[-1][1] if old else None
        now = new[-1][1] if new else None
        if (request["action"] in ("switch", "enable") and len({h for _, h in new}) > 1
                and [(m["id"], h) for m, h in new] != [(m["id"], h) for m, h in old]):
            problems.append(dict(path=rel, packages=[m["name"] for m, _ in new],
                                 owners=[m["id"] for m, _ in new], reason="collision"))
            continue
        # An unrelated edit must not prevent a single, independent toggle.
        if old == new and request["action"] in ("enable", "disable", "uninstall"):
            target["bases"][rel] = lib["bases"][rel]
            continue
        actual = current(root, rel)
        if old and actual != was:
            problems.append(dict(path=rel, packages=[m["name"] for m, _ in old],
                                 owners=[m["id"] for m, _ in old], reason="external"))
            continue
        base = lib["bases"][rel] if old else actual
        if new:
            target["bases"][rel] = base
        desired = now if new else base
        if desired == actual:
            continue
        if desired:
            owner = new[-1][0]["id"] if new else None
            if owner in sources:
                _, archive, members = sources[owner]
                payloads[rel] = (archive, members[rel])
            else:
                ref = backups.get((rel, desired))
                if not ref:
                    raise mods.ModError(tr("备份缺失或已改变 {p0}").format(p0=rel))
                payloads[rel] = (get_backup(state, ref, desired), None)
        changes.append(dict(path=rel, old=actual, new=desired or "removed",
                            source=(new or old)[-1][0]["name"]))
    if not problems:
        for item in active(target):
            if item["id"] not in previous and all(
                    rel not in before and target["bases"][rel] == digest
                    for rel, digest in item["files"].items()):
                raise mods.ModError(tr("相同文件已存在，但没有归属记录。请先核对旧版安装或手动安装：{name}").format(name=item["name"]))
    ids = {m["id"] for m in active(target)} ^ previous
    ids |= {m["id"] for m in lib["items"]} ^ {m["id"] for m in target["items"]}
    names = sorted({m["name"] for m in lib["items"] + target["items"] if m["id"] in ids})
    if not names and changes:
        names = sorted({c["source"] for c in changes})
    token = signature([str(root), [key for _, key, _ in records], lib, target, changes, problems, request["action"]])
    return target, payloads, changes, problems, token, sorted(ids), names


def commit(root, state, target, payloads, changes, ids, names, action):
    now = time.time()
    for item in target["items"]:
        if not item["installed"]:
            item["installed"] = now
        if item["id"] in ids:
            item["updated"] = now
    tx = state / uuid4().hex
    tx.mkdir(mode=0o700)
    journal = tx / "journal.json"
    data = dict(status="pending", kind="management", operation=action, files=changes,
                sources=names, affected=ids, library=target, createdAt=now, autoPoint=True)
    try:
        need = sum((path.stat().st_size if info is None else info.file_size) for path, info in payloads.values())
        need += sum(mods.game_path(root, row["path"]).stat().st_size for row in changes if row["old"])
        if shutil.disk_usage(state).free < need + 32 * 1024**2:
            raise mods.ModError(tr("空间不足，无法暂存文件及备份。"))
        for row in changes:
            rel = row["path"]
            if row["old"]:
                backup = mods.game_path(tx, "backup/" + rel)
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(mods.game_path(root, rel), backup)
                if mods.digest(backup) != row["old"]:
                    changed()
            if row["new"] == "removed":
                continue
            stage = mods.game_path(tx, "stage/" + rel)
            stage.parent.mkdir(parents=True, exist_ok=True)
            source, info = payloads[rel]
            if info is None:
                shutil.copy2(source, stage)
            else:
                with ZipFile(source) as pack, pack.open(info) as stream, stage.open("xb") as out:
                    shutil.copyfileobj(stream, out, 1024 * 1024)
            if mods.digest(stage) != row["new"]:
                changed()
        mods.write_json(journal, data)
        for i, row in enumerate(changes, 1):
            rel = row["path"]
            path = mods.game_path(root, rel)
            if current(root, rel) != row["old"]:
                changed()
            if row["new"] == "removed":
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                mods.game_path(tx, "stage/" + rel).replace(path)
            mods.progress("commit", i, len(changes))
        mods.write_json(journal, dict(data, status="installed"))
    except (Exception, KeyboardInterrupt):
        if journal.exists():
            mods.restore(root, tx, data)
        else:
            shutil.rmtree(tx)
        raise


def inspect_mod(root, lib, request):
    key = request["ids"][0]
    if not identifier(key):
        invalid()
    item = next((m for m in lib["items"] if m["id"] == key), None)
    if not item:
        resolved = available_sources(request, {key}, root)
        if key not in resolved:
            changed()
        item = resolved[key][0]
    all_owners = ownership(lib)
    rows = []
    for rel, sha in sorted(item["files"].items()):
        owners = all_owners.get(rel, [])
        actual = current(root, rel)
        status = "absent" if not actual else "external"
        if owners and actual != owners[-1][1]:
            status = "changed"
        elif owners and actual != sha:
            status = "shadowed"
        elif actual == sha:
            status = "shared" if len(owners) > 1 else "match"
        rows.append(dict(path=rel, status=status, owners=[m["name"] for m, _ in owners],
                         replaces=bool(lib["bases"].get(rel)), hash=sha, actual=actual))
    return dict(contents=rows, message=tr("已核对文件归属。"))


def conflicts(root, lib, request):
    available = {item["id"]: item for item in active(lib)}
    providers = {}
    for raw in request["files"]:
        path = Path(raw)
        if not path.is_file():
            continue
        package = mods.inspect(path)
        if package.framework:
            providers.setdefault(package.framework, {})[mods.digest(path)] = path.name
            continue
        item = describe(package, request["profile"], 0)
        if item:
            available.setdefault(item["id"], item)
    issues = []
    def report(path, reason, owners):
        issues.append(dict(path=path, reason=reason, owners=[i["id"] for i in owners],
                           packages=[i["name"] for i in owners]))
    for name, builds in providers.items():
        if len(builds) > 1:
            issues.append(dict(path=name, reason="version", owners=[], packages=list(builds.values())))
    for rel, group in ownership(lib).items():
        if current(root, rel) != group[-1][1]:
            report(rel, "external", [m for m, _ in group])
    paths, scripts, deps = {}, {}, {}
    for item in available.values():
        for rel, digest in item["files"].items():
            paths.setdefault(mods.folded(rel), []).append((item, digest, rel))
            if rel.lower().endswith(".reds"):
                scripts.setdefault(mods.folded(Path(rel).name), []).append((item, rel))
        for name in item["needs"]:
            deps.setdefault(name, []).append(item)
    for group in paths.values():
        if len(group) > 1:
            same = len({(sha, rel) for _, sha, rel in group}) == 1
            report(group[0][2], "shared" if same else "collision", [m for m, _, _ in group])
    for name, group in scripts.items():
        if len({mods.folded(p) for _, p in group}) > 1 and len({m["id"] for m, _ in group}) > 1:
            report(name, "script", [m for m, _ in group])
    for name, group in deps.items():
        try:
            dependency_check(root, {"needs": [name]}, request["profile"])
        except (mods.ModError, OSError):
            report(name, "dependency", group)
    return dict(issues=issues, message=tr("已对比已启用的 Mod 和文件库中的候选包。"))


def route(root, request):
    edition = request["profile"]
    operation = request["command"]
    if edition not in ("native", "crossover") or not request.get("game"):
        raise mods.ModError(tr("请先检查游戏目录。"))
    state = mods.game_path(root, mods.STATE)
    if operation in ("library-info", "library-conflicts", "library-points"):
        records = live(state)
        lib = inventory(records, edition)
        if operation == "library-info":
            return inspect_mod(root, lib, request)
        if operation == "library-conflicts":
            return conflicts(root, lib, request)
        return dict(points=point_rows(checkpoints(state, records, edition)),
                    reclaim=sum(p.stat().st_size for *_, p in obsolete(state)),
                    message=tr("已核对恢复点。"))
    mods.check_game(root, edition)
    with mods.lock(root) as state:
        mods.require_readable_history(state)
        if mods.incomplete(state):
            raise mods.ModError(tr("存在未完成的安装，请先回退 ") + ", ".join(mods.incomplete(state)))
        records = live(state)
        lib = inventory(records, edition)
        if operation == "library-save":
            for rel, group in ownership(lib).items():
                if current(root, rel) != group[-1][1]:
                    external(rel)
            save_point(state, records, edition, request.get("label", ""))
            return dict(message=tr("恢复点已保存。"))
        if operation not in ("library-plan", "library-apply"):
            invalid()
        action = request["action"]
        if action == "cleanup":
            files = list(obsolete(state))
            rows = [dict(path=key + "/" + rel, old=h, new="removed", source=key[:8])
                    for key, rel, h, p in files]
            token = signature([str(root), rows])
            if operation == "library-plan":
                return dict(delta=rows, token=token, affected=[], issues=[],
                            message=tr("仅清理已回退记录的备份，保留记录、恢复点和活动备份。"))
            if request.get("token") != token or any(mods.digest(p) != h for _, _, h, p in files):
                changed()
            for key, rel, h, p in files:
                if mods.game_path(state, key + "/backup/" + rel) != p or p.stat().st_nlink != 1:
                    changed()
                p.unlink()
            return dict(message=tr("已清理不再使用的备份。"))
        target, payloads, rows, issues, token, ids, names = switch_plan(
            root, state, records, lib, request, checkpoints(state, records, edition))
        if operation == "library-plan":
            receipts = [(m["id"], m["size"]) for m in active(target) if m["id"] in ids]
            return dict(delta=rows, token=token, issues=issues, affected=names, checkReceipts=receipts,
                        message=tr("请先解决冲突。") if issues else
                        tr("请核对变更。原始 ZIP 不会被删除。"))
        if not request.get("token") or request["token"] != token or issues or not (ids or rows):
            changed()
        commit(root, state, target, payloads, rows, ids, names, action)
        return dict(message=tr("管理操作已完成。可在操作记录中回退。"))
