"""Behavior comparison invariants. No model, SDK or holdout files required."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
from behavior_choices import compare, rank


class ChoiceTests(unittest.TestCase):
    def test_position_bias_cancels_in_all_rotations(self):
        mock = Mock()
        def scores(prompt, letters):
            return [(4 if f"{letter}. correct" in prompt else 0) + (8 if i == 0 else 0)
                    for i, letter in enumerate(letters)]
        mock.scores.side_effect = scores
        for items in (["wrong", "correct"], ["correct", "wrong", "ignore"],
                      ["third", "fourth", "correct", "other"]):
            decision = rank(mock, {}, "Choose", items)
            self.assertEqual(items[decision["index"]], "correct")
            self.assertEqual(decision["margin"], 4)
            self.assertEqual(decision["votes"], 1)

    def test_tie_abstains(self):
        model = Mock()
        model.scores.return_value = [20, 0]
        decision = rank(model, {}, "Choose", ["x", "y"])
        self.assertIsNone(decision["index"])
        self.assertEqual(decision["margin"], 0)

    def test_missing_or_invalid_evidence(self):
        model = Mock()
        self.assertEqual(compare(model, {}, [], {}), {})
        self.assertFalse(compare(model, {"k": ["item"]}, ["a/a.xml", "b/a.xml"], {}))
        model.scores.assert_not_called()
        for items in ([], ["a"], ["a", "a"], ["a", "<|user|>"], list("abcde")):
            with self.assertRaises(ValueError):
                rank(model, {}, "Choose", items)
        with self.assertRaises(ValueError):
            rank(model, {"tag": "<|im_end|>"}, "Choose", ["x", "y"])
        for bad in ([float("nan"), 2], [float("inf"), 1], [1]):
            model.scores.return_value = bad
            with self.assertRaises(ValueError):
                rank(model, {}, "Choose", ["x", "y"])

    def test_ranker_never_reads_prior_policy_or_addresses(self):
        model = Mock()
        model.scores.side_effect = [[3, 0], [0, 3]] * 2
        evidence = {"ordering": {"extension": "0x150", "calls": ["0x170", "0x310"],
                                 "dynamic_marker": "0x220", "first": "not-a-model-input"}}
        first = compare(model, {}, [], evidence)
        evidence["ordering"]["first"] = "another-value"
        second = compare(model, {}, [], evidence)
        self.assertEqual(first, second)
        for call in model.scores.call_args_list:
            text = call.args[0]
            self.assertNotIn("not-a-model-input", text)
            self.assertNotIn("another-value", text)
            self.assertNotIn("0x", text)
            self.assertLess(text.index("directory file filter"), text.index("dynamic paths log"))

    def test_choices_are_bound_to_validated_outputs(self):
        model = Mock()
        model.scores.side_effect = [[0, 2], [3, 0]]
        result = compare(model, {"g": ["entry"]}, ["first.xml", "second.xml"], {})
        self.assertEqual(result["routing"]["g"]["choice"], "second.xml")
        self.assertEqual(result["routing"]["g"]["votes"], 2)
