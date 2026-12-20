"""Build an in-memory native deployment plan without emitting an installable ZIP.

Only the package scanner can assign destinations. The file-like source contains
numbered slots, which are unrecognized as a mod when opened on their own.
"""
from argparse import Namespace
from contextlib import redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import PurePosixPath
import re
from zipfile import ZipFile

import cp2077_mods as mods
import runtime_cache


def module_path(fallback):
    match = re.fullmatch(r"red4ext/plugins/([A-Za-z0-9_-]{1,80})/[A-Za-z0-9_-]{1,80}\.xml", fallback)
    if not match:
        raise ValueError("Ambiguous module directory")
    return str(PurePosixPath(fallback).with_name(match[1] + ".dylib"))


class NativeStage:
    """Verified bytes and intended names. Never consult a user-supplied manifest."""

    def __init__(self, binary, approved_hash, fallback, snapshot, snapshot_hash, *, platform_trial=False):
        self.owner = module_path(fallback)
        if binary.is_symlink() or not binary.is_file() or not 0 < binary.stat().st_size <= runtime_cache.LIMIT:
            raise ValueError("Invalid candidate file")
        payload = binary.read_bytes()
        if (not 0 < len(snapshot) <= runtime_cache.LIMIT or sha256(payload).hexdigest()!=approved_hash
                or sha256(snapshot).hexdigest()!=snapshot_hash):
            raise ValueError("Staging contents differ from verified bytes")
        self.paths = (self.owner, fallback)
        self.hashes = (approved_hash, snapshot_hash)
        contents = [payload, snapshot]
        self.outputs = runtime_cache.CACHE_PATHS
        if platform_trial:
            if PurePosixPath(self.owner).stem != PurePosixPath(runtime_cache.LOG_PATH).stem:
                raise ValueError("No verified platform contract for this module")
            self.paths += (runtime_cache.ROUTE_PATH,)
            self.hashes += (sha256(runtime_cache.ROUTE_BYTES).hexdigest(),)
            contents.append(runtime_cache.ROUTE_BYTES)
            self.outputs = runtime_cache.OUTPUTS
        self.source = BytesIO()
        self.source.name = "native-verification"
        with ZipFile(self.source, "w") as archive:
            for index, content in enumerate(contents):
                archive.writestr(f"slot-{index}.bin",content)
        self.source_hash = sha256(self.source.getbuffer()).digest()

    def scan(self):
        if sha256(self.source.getbuffer()).digest()!=self.source_hash:
            raise ValueError("Staging source changed")
        package = mods._inspect_members(self.source, staged_paths=self.paths)
        if (package.errors or package.framework or package.needs!={"red4ext"}
                or tuple(rel for _,rel in package.members)!=self.paths):
            raise ValueError("Native package scan rejected the proposed layout")
        return package

    def preflight(self, target, empty_source):
        """Use the installed target for read-only support and dependency checks."""
        package = self.scan()
        _, identity = mods.check_game(target,"native")
        verdict,_ = mods.support_verdict(identity,mods.red4ext_info(target))
        if verdict!="ok":
            raise ValueError("Target and loader identity differ")
        args=Namespace(source=empty_source,require=[])
        packages=mods.resolve_packages(args,target,"native",[package])
        with redirect_stdout(StringIO()):
            entries=list(mods.plan_destinations("native",target,identity,packages))
            preview=mods.preview_changes(target,entries)
        if (len(entries)!=len(self.paths) or any(src is not self.source for src,_,_ in entries)
                or tuple(p for _,_,p in entries)!=self.paths):
            raise ValueError("Destination conflict or unplanned dependency")
        # A size and CRC match in ordinary preview is insufficient here.
        existing=[]
        for rel in (*self.paths,*sorted(self.outputs)):
            path=mods.game_path(target,rel)
            if path.exists():
                if not path.is_file() or path.stat().st_size>runtime_cache.LIMIT:
                    raise ValueError("Unsupported existing destination")
                existing.append((rel,mods.digest(path)))
        for rel,expected in zip(self.paths,self.hashes):
            row=next((r for r in preview if r["path"]==rel),None)
            if row is None:
                if (rel,expected) not in existing:
                    raise ValueError("Preview omitted different contents")
            elif row["newHash"]!=expected:
                raise ValueError("Preview content mismatch")
        return entries,{"paths":list(self.paths),"needs":sorted(package.needs),
                        "existing":existing,"changes":len(preview)}

    def preview(self, root, entries):
        self.scan()
        if (tuple(p for _,_,p in entries)!=self.paths or any(src is not self.source for src,_,_ in entries)):
            raise ValueError("Staging destinations changed")
        expected=mods.preview_changes(root,entries)
        if [(r["path"],r["newHash"]) for r in expected]!=list(zip(self.paths,self.hashes)):
            raise ValueError("Staging digest mismatch")
        return expected
