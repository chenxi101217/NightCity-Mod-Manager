"""Disable post-inference overrides, regenerate the project and rerun native tests."""
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from input_oracle import AREA, require, verify_holdout
import behavior_project
from reference_xml import reference_cases
from run_candidate import verify


@contextmanager
def without_overrides(proposal):
    # The model has already seen observations derived from the instructions.
    # Only the three downstream decisions are removed in this experiment.
    raw = deepcopy(proposal)
    event, = raw["evidence"]["registration_candidates"]
    event.pop("ordering", None)
    event.pop("mutation", None)
    with patch.object(behavior_project, "group_match", return_value=None):
        yield raw


def compare(folder):
    folder = Path(folder).resolve(strict=True)
    require(folder.parent == AREA and folder.name.startswith("generated-"), "Unexpected run")
    proposal = json.loads((folder / "proposal.json").read_text())
    require(proposal["evidence"]["sha256"] == verify_holdout(), "Incorrect split")
    result = {"comparisons": proposal["hypotheses"][0].get("comparisons", {}),
              "post_inference_overrides": False, "package": None}
    with TemporaryDirectory(dir=AREA) as temp, without_overrides(proposal) as plain:
        work = Path(temp)
        try:
            source = behavior_project.project(plain, work / "project")
        except ValueError as exc:
            return {**result, "blocked_before_compile": str(exc)}
        result["same_native_source"] = source.read_bytes() == (folder / "project/Candidate.cpp").read_bytes()
        result["source_sha256"] = sha256(source.read_bytes()).hexdigest()
        verified = verify(work, plain)
        result["observations"] = verified["observations"]
        if set(result["observations"].values()) == {"pass"}:
            result["archive"] = reference_cases(work / "candidate.dylib", AREA / "host", plain,
                                                verified["build"]["sha256"])
    return result


if __name__ == "__main__":
    print(json.dumps(compare(sys.argv[1]), indent=2))
