"""Compile a restricted hypothesis into a review-only native evaluation project.

The model cannot supply code, build flags, symbol names beyond reviewed ABI
contracts or arbitrary files. No package writer is available in this module.
"""
import json
from pathlib import Path
import re
from shutil import copyfile

from native_evidence import STATES, PHASES

OPS = {"append","replace","append_children","ignore"}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def quote(s):
    check(isinstance(s,str) and re.fullmatch(r"[A-Za-z0-9_./-]{1,160}",s)
          and not s.startswith("/") and all(p not in ("",".","..") for p in s.split("/")),
          "Unsupported literal")
    return json.dumps(s)


def group_match(tags, files):
    # Transparent name-based heuristic. It does not imply the routing is correct.
    def words(path):
        return {s.casefold().removesuffix("s") for s in
                re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])",Path(path).stem)}
    matches = [path for path in files if any(t.casefold().removesuffix("s") in words(path) for t in tags)]
    return matches[0] if len(matches)==1 else None


def project(proposal, folder):
    evidence = proposal["evidence"]
    check(len(proposal["hypotheses"])==len(evidence["registration_candidates"])==1,
          "One observed callback required")
    h = proposal["hypotheses"][0]
    reg = evidence["registration_candidates"][0]
    check((reg["state"],reg["event"])==(h["state"],h["event"]), "Inconsistent callback")
    pattern, schema, policy, bindings = (h[k] for k in ("pattern","schema","policy","bindings"))
    policy = dict(policy)
    adjustments = {}
    if order:=reg.get("ordering"):
        check(order["first"] in ("dynamic","directory"),"Unsupported ordering")
        adjustments["first"] = {"original":policy["first"],"evidence":order}
        policy["first"] = order["first"]
    if mutation:=reg.get("mutation"):
        check(mutation["worker"]==reg["ordering"]["worker"],"Conflicting workers")
        adjustments["duplicate"] = {"original":policy["duplicate"],"evidence":mutation,
                                      "hypothesis":"replace"}
        policy["duplicate"] = "replace"
    check(pattern["operation"]=="merge" and pattern["format"]=="xml", "Unsupported transformation")
    check(type(pattern["recursive"]) is bool and policy["first"] in ("dynamic","directory"),
          "Unknown traversal policy")
    check(policy["unrecognized"]=="ignore" and policy["duplicate"] in OPS and policy["when_true"] in OPS,
          "Unknown record policy")
    check(len(bindings["directories"])==1 and bindings["extensions"]==[".xml"], "Ambiguous scan")
    directory, = bindings["directories"]
    check(directory in reg["strings"].values() and ".xml" in reg["strings"].values(),"Scan evidence missing")
    fields = [schema[k] for k in ("root","key","option")]
    check(len(set(fields))==3 and all(t in bindings["tokens"] for t in fields),"Unbound XML fields")
    outputs = bindings["outputs"]
    check(outputs and set(outputs).isdisjoint(bindings["inputs"]) and len(set(outputs))==len(outputs),
          "Conflicting destination")
    check(all(path in evidence["path_hints"] for path in outputs + bindings["inputs"]), "Missing path evidence")
    groups = bindings["groups"]
    assignments = {}
    for key,tags in groups.items():
        check(tags==reg["constant_groups"][key]["strings"], "Invalid constants")
        inferred = h["routing"].get(key)
        lexical = group_match(tags,outputs)
        dest = lexical or inferred
        check(dest in outputs,"Ambiguous route")
        assignments[key] = {"model":inferred,"lexical":lexical,"selected":dest}
    routes = []
    for dest in outputs:
        sources = [p for p in bindings["inputs"] if Path(p).name==Path(dest).name]
        tags = [tag for k,v in assignments.items() if v["selected"]==dest for tag in groups[k]]
        check(tags and sources,"No record types or original for an output")
        routes.append("{"+array(sources)+","+quote(dest)+","+array(tags)+"}")
    optional = set(evidence["exports"])-{"Main","Query","Supports"}
    check(optional in (set(),{"Add"}),"Extra exports with unresolved ABI")
    extra = ""
    if optional:
        check(h["export_hints"]["Add"].get("argument")=="wide_path","Unknown extra argument")
        extra = 'RED4EXT_C_EXPORT void RED4EXT_CALL Add(RED4ext::v1::PluginHandle h, const wchar_t* p) { nc::enqueue(h,p); }'
    parameters = [str(STATES.index(h["state"])),str(PHASES.index(h["event"])),quote(directory),quote(".xml"),
                  str(pattern["recursive"]).lower(),str(policy["first"]=="dynamic").lower(),
                  *map(quote,fields),"Action::"+policy["duplicate"],"Action::"+policy["when_true"],
                  "{"+",".join(routes)+"}"]
    body = ('#include "Transform.hpp"\nnamespace nc {\nconst Plan& plan() {\n'
            '    static const Plan value{\n        '+',\n        '.join(parameters)+'\n    };\n'
            '    return value;\n}\n}\n'+extra+'\n')
    folder.mkdir(exist_ok=False)
    for header in ("Transform.hpp","Registration.hpp"):
        copyfile(Path(__file__).parent/"behavior_runtime"/header,folder/header)
    (folder/"Candidate.cpp").write_text(body)
    record = {"input_sha256":evidence["sha256"], "model":proposal["model"],"hypothesis":h,
              "assignment_heuristic":assignments, "binary_heuristics":adjustments,"stage":"evaluation-only",
              "limitations":["ABI hypotheses","source order as fallback order","module-relative paths",
                             "managed activation required","no live game verification","no package authorization"]}
    (folder/"evidence.json").write_text(json.dumps(record,indent=2)+"\n")
    return folder/"Candidate.cpp"


def array(items):
    return "{"+",".join(map(quote,items))+"}"
