"""Provision pinned offline evaluation assets without extracting archive paths."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from native import AREA, ROOT, LOADER, PINS


def checked(data, expected):
    if sha256(data).hexdigest() != expected:
        raise ValueError("Artifact digest does not match its pin")
    return data


def prepare(original, loader):
    case = json.loads((ROOT/"evaluation/holdouts.json").read_text())["plugins"][0]
    release = checked(original.read_bytes(),case["archive_sha256"])
    checked(loader.read_bytes(),"135482a1c680de13bdb0b7b2d93b902faab1c6d98b5c61624826eea35f33dd1c")
    from io import BytesIO
    with ZipFile(BytesIO(release)) as z:
        dll = checked(z.read(case["dll"]),case["dll_sha256"])
    for folder in [AREA/"inputs",AREA/"reference",LOADER]:
        folder.mkdir(parents=True,exist_ok=True)
    (AREA/"reference"/case["asset"]).write_bytes(release)
    (AREA/"inputs"/Path(case["dll"]).name).write_bytes(dll)
    with ZipFile(AREA/"inputs/only.zip","w",compression=ZIP_DEFLATED) as out:
        out.writestr("some/random_name.DLL",dll)
    with ZipFile(loader) as z:
        for name,digest in PINS.items():
            matches = [item for item in z.namelist() if item.endswith("/"+name)]
            if len(matches)!=1:
                raise ValueError("Ambiguous loader fixture")
            dest = LOADER/name
            dest.write_bytes(checked(z.read(matches[0]),digest))
            dest.chmod(0o755 if name=="red4ext_plugin_check" else 0o644)


def prepare_observations(directory):
    from io import BytesIO
    for row in json.loads((ROOT/"evaluation/holdouts.json").read_text())["plugins"]:
        if row["oracle"] not in ("observations-only","lifecycle-partial-v1") or row["split"]!="test-only":
            continue
        release=checked((directory/row["asset"]).read_bytes(),row["archive_sha256"])
        with ZipFile(BytesIO(release)) as z:
            dll=checked(z.read(row["dll"]),row["dll_sha256"])
        (AREA/"inputs"/row["fixture"]).write_bytes(dll)


if __name__=="__main__":
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
    if len(sys.argv)==4:
        prepare_observations(Path(sys.argv[3]))
