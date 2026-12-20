"""Compare the frozen and adapted rankers on a disjoint project, both orders."""
from hashlib import sha256
import json
import sys
from statement_pairs import ROOT, OUT, PROMPT, PROJECTS

sys.path.insert(0, str(ROOT / "installer"))
from behavior_choices import CHOICE_PROMPT, ChoiceDecoder


def measure(adapter, data):
    model = ChoiceDecoder(ROOT / ".local-ai/models/base", adapter, system=CHOICE_PROMPT)
    if PROMPT != CHOICE_PROMPT:
        raise ValueError("Classifier mismatch")
    summary = {"total": len(data) // 2, "correct": 0, "both_orders_correct": 0, "ties": 0}
    predictions = []
    for a, b in zip(data[::2], data[1::2], strict=True):
        if [a[-1]["content"], b[-1]["content"]] != ["A", "B"]:
            raise ValueError("Mismatched comparison")
        left, right = [row[1]["content"] for row in (a, b)]
        if left.split("\nA. ")[0] != right.split("\nA. ")[0]:
            raise ValueError("Different instructions in swap")
        first, second = [model.scores(prompt, "AB") for prompt in (left, right)]
        margin = (first[0] - first[1]) + (second[1] - second[0])
        predictions.append(1 if margin > 0 else 0 if margin == 0 else -1)
        summary["correct"] += int(margin > 0)
        summary["ties"] += int(margin == 0)
        summary["both_orders_correct"] += int(first[0] > first[1] and second[1] > second[0])
    return summary, predictions


if __name__ == "__main__":
    blob = (OUT / "held-out.jsonl").read_bytes()
    split = json.loads((OUT / "split.json").read_text())
    if split["test_only"] != PROJECTS[1] or sha256(blob).hexdigest() != split["test"]["file_sha256"]:
        raise ValueError("Held-out data changed")
    data = [json.loads(line)["messages"] for line in blob.splitlines()]
    adapter = OUT / "adapters/adapters.safetensors"
    report = {"split": split, "adapter_sha256": sha256(adapter.read_bytes()).hexdigest()}
    report["base"], base = measure(None, data)
    print("base", report["base"], flush=True)
    report["adapted"], adapted = measure(adapter, data)
    print("adapted", report["adapted"], flush=True)
    report["gains"] = sum(x < 1 and y == 1 for x, y in zip(base, adapted))
    report["losses"] = sum(x == 1 and y < 1 for x, y in zip(base, adapted))
    (OUT / "scores.json").write_text(json.dumps(report, indent=2) + "\n")
