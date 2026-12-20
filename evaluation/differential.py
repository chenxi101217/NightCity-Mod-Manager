"""Check independent Windows observations after generation and native dispatch."""
from hashlib import sha256
import json
from pathlib import Path

from input_oracle import CASES, CONTEXT, MAPPING, SECOND, initial_files, require, tree

TRACE = Path(__file__).with_name("windows_trace.json")
PIN = "8ed9642d52df85a9ab23abd28ea6b666883504151822e82383fb3387694fcf07"
SUPPLEMENT = frozenset({"completed_exit_consumed", "existing_cache", "peer_registration",
                         "peer_traversal", "missing_cache_directory"})
SHARED = frozenset(CASES) - SUPPLEMENT
EVENTS = ["HOST", "API 0", "REG 0 001", "LOADED", "PRE_EXIT", "DONE", "UNLOADED"]


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inputs(name):
    content = initial_files(name)
    if name == "load_time_snapshot":
        content["late.xml"] = tree(SECOND)
    return digest(content)


def load_trace(dll_hash):
    require(TRACE.is_file() and not TRACE.is_symlink() and TRACE.stat().st_size <= 32768,
            "Missing Windows observations")
    data = TRACE.read_bytes()
    require(sha256(data).hexdigest() == PIN, "Changed Windows observations")
    trace = json.loads(data)
    require(trace["schema"] == 1 and trace["dll_sha256"] == dll_hash, "DLL identity mismatch")
    require(set(trace["cases"]) == SHARED and len(SHARED) == 13, "Incomplete Windows observations")
    for name, row in trace["cases"].items():
        require(row["events"] == EVENTS and row["input_sha256"] == inputs(name),
                "Windows trace inputs or lifecycle changed: " + name)
        require(set(row["outputs"]) == {CONTEXT, MAPPING}, "Incomplete output pair")
    return trace


def compare(trace, name, outputs):
    require(name in SHARED and set(outputs) == {CONTEXT, MAPPING}, "Unexpected comparison")
    observed = {key: digest(value) for key, value in outputs.items()}
    require(observed == trace["cases"][name]["outputs"], "Windows XML divergence: " + name)
    return observed


def check_report(trace, report):
    require(report["trace_sha256"] == PIN and set(report["matched"]) == SHARED,
            "Missing or stale cross-platform checks")
    for name in SHARED:
        require(report["matched"][name] == trace["cases"][name]["outputs"],
                "Cross-platform result mismatch: " + name)


SUPPLEMENT_PATH = TRACE.with_name("windows_extra.json")
SUPPLEMENT_PIN = "9ad239161c200fcae7d0c8d6f4fb4721074f4d3c8d1d2a86a0dbdde44d1da80a"
DIFFERENCES = frozenset({"missing_cache_directory", "peer_traversal"})


def extra_inputs(name):
    from input_oracle import OTHER
    files = initial_files(name)
    changes = {}
    if name == "existing_cache":
        files.update({"r6/cache/" + key: tree("<old/>") for key in (CONTEXT, MAPPING)})
        changes["r6/input/patch.xml"] = tree(OTHER)
    elif name == "completed_exit_consumed":
        changes["r6/input/edit.xml"] = tree(OTHER)
    return digest([name, files, changes])


def load_supplement(dll_hash):
    require(not SUPPLEMENT_PATH.is_symlink() and SUPPLEMENT_PATH.is_file()
            and SUPPLEMENT_PATH.stat().st_size < 32768, "Missing supplemental trace")
    data = SUPPLEMENT_PATH.read_bytes()
    require(sha256(data).hexdigest() == SUPPLEMENT_PIN, "Supplement integrity error")
    item = json.loads(data)
    require(item["dll_sha256"] == dll_hash and set(item["cases"]) == SUPPLEMENT,
            "Supplement does not match the selected DLL")
    for name, record in item["cases"].items():
        require(record["input_sha256"] == extra_inputs(name), "Supplemental inputs changed")
        require(len(record["runs"]) == (2 if name == "existing_cache" else 1), "Launch count changed")
    return item


def evaluate_extra(trace, name, first, restarts):
    require(name in SUPPLEMENT, "Unknown Windows comparison")
    windows = [row["outputs"] for row in trace["cases"][name]["runs"]]
    actual = [{key: digest(value) for key, value in state.items()} for state in [first, *restarts]]
    require(len(actual) == len(windows) and all(set(row) == {MAPPING, CONTEXT} for row in actual),
            "Incomplete Mac observation")
    # Keep narrower file access and directory recovery explicit. Do not count
    # either difference as a Windows match, even if the Mac contract passed.
    if name in DIFFERENCES:
        mappings, contexts = CASES[name][1:]
        from input_oracle import xml_value
        expected = {MAPPING: digest(xml_value(tree(mappings))), CONTEXT: digest(xml_value(tree(contexts)))}
        require(actual == [expected] and actual != windows, "Unexpected change to a platform difference")
        if name == "peer_traversal":
            require(windows[0][CONTEXT] == expected[CONTEXT], "Unrelated context change")
        else:
            require(windows == [{}], "Windows now produced a cache")
    else:
        require(actual == windows, "Supplemental Windows XML mismatch: " + name)
    return actual


def verify_extra_report(trace, report):
    require(report["extra_sha256"] == SUPPLEMENT_PIN and set(report["extra"]) == SUPPLEMENT,
            "Missing supplemental observations")
    require(report["differences"] == sorted(DIFFERENCES), "Missing platform differences")
    for name, runs in report["extra"].items():
        expected = [item["outputs"] for item in trace["cases"][name]["runs"]]
        if name in DIFFERENCES:
            from input_oracle import xml_value
            expected = [{k: digest(xml_value(tree(text))) for k, text in zip((MAPPING, CONTEXT), CASES[name][1:])}]
        require(runs == expected, "Stale supplemental observation")
