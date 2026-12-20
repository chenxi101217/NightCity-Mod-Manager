"""Developer-only test of full-size XML fixtures after isolated synthesis."""
from contextlib import redirect_stdout
from io import StringIO
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from input_oracle import AREA, ROOT, CONTEXT, MAPPING, mods, require, verify_holdout, xml_value
from behavior_stage import NativeStage
from platform_evidence import BINDINGS, EVENTS, references
from target_check import replay, resolve_fallback, transfer_candidate


def reference_cases(candidate, host, proposal, digest):
    require(proposal["evidence"]["sha256"] == verify_holdout(), "Wrong test fixture")
    row = json.loads((ROOT / "evaluation/holdouts.json").read_text())["plugins"][0]
    with ZipFile(AREA / "reference" / row["asset"]) as archive:
        originals = {name: archive.read("r6/cache/" + name) for name in (MAPPING, CONTEXT)}
        ini, = [item for item in archive.namelist() if item.endswith(".ini")]
        bindings = list(references(archive.read(ini).decode("utf-8-sig")))
        require(len(bindings) == 2 and dict(bindings) == BINDINGS, "Unexpected PC fixture bindings")
        inputs = proposal["hypotheses"][0]["bindings"]["inputs"]
        name, relative = resolve_fallback(inputs, originals)
        fallback = archive.read(relative)
        require(name == MAPPING and fallback == originals[name], "Unexpected reference fallback")
    stage = NativeStage(candidate, digest, relative, fallback, sha256(fallback).hexdigest())
    report = {}
    for case in ("archive_baseline", "archive_replace", "archive_append_with_fallback"):
        with TemporaryDirectory(dir=AREA) as folder:
            root = Path(folder)
            executable = root / mods.MAC_EXE
            executable.parent.mkdir(parents=True)
            shutil.copy2(host, executable)
            expected = {key: ET.fromstring(blob) for key, blob in originals.items()}
            config = root / "r6/config"
            config.mkdir(parents=True)
            for key, blob in originals.items():
                if key != MAPPING or case != "archive_append_with_fallback":
                    (config / key).write_bytes(blob)
            if case != "archive_baseline":
                changes = ET.Element("bindings")
                for key, tag, child in ((MAPPING, "mapping", "button"), (CONTEXT, "context", "action")):
                    tree = expected[key]
                    node = next(n for n in tree if n.tag == tag and n.get("name") and len(n))
                    require(sum(n.tag == tag and n.get("name") == node.get("name") for n in tree) == 1,
                            "Test requires a unique original record")
                    update = ET.SubElement(changes, tag, name=node.get("name"))
                    ET.SubElement(update, child, id="NC_fixture")
                    if case == "archive_replace":
                        tree.remove(node)
                        tree.append(update)
                    else:
                        update.set("append", "true")
                        ET.SubElement(node, child, id="NC_fixture")
                patch = root / "r6/input/fixtures/test.xml"
                patch.parent.mkdir(parents=True)
                ET.ElementTree(changes).write(patch)
            entries = [(stage.source, info, path) for info, path in stage.scan().members]
            staged, journal = transfer_candidate(root, stage, entries)
            replay(root, executable, staged, EVENTS)
            for key, tree in expected.items():
                result = (root / "r6/cache" / key).read_bytes()
                require(xml_value(result) == xml_value(ET.tostring(tree)), f"{case} differs in {key}")
            with redirect_stdout(StringIO()):
                mods.rollback(root, journal.parent.name)
            require(not staged.exists() and not (root / relative).exists()
                    and all(not (root / "r6/cache" / key).exists() for key in originals),
                    "Reference rollback mismatch")
            report[case] = "pass"
    stage.source.close()
    return {"cases": report, "records": {key: len(ET.fromstring(blob)) for key, blob in originals.items()},
            "fixture_settings_only": True, "windows_execution": False}
