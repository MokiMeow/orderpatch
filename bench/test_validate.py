"""Business input and scorer boundary tests. No external data required."""
from copy import deepcopy
import json
import unittest

from orderpatch.validate import InvalidInput, validate_input
from scripts.score import score


def example():
    return {
        "business": {"id": "shop", "industry": "textiles"},
        "catalogue": [
            {"sku": "A", "name": "Red", "aliases": ["cloth"], "base_unit": "MTR",
             "units": {"MTR": 1, "ROLL10": 10}},
            {"sku": "B", "name": "Blue", "aliases": ["cloth"], "base_unit": "PCS",
             "units": {"PCS": 1}}],
        "unit_aliases": {"roll": "ROLL10", "peti": "CTN"},
        "current": [{"sku": "A", "qty": 2.5}],
        "previous": [{"sku": "A", "qty": 1}],
        "pending": {"reason": "ambiguous_product", "candidates": ["A", "B"], "question": "Which?"},
        "message": "Red",
    }


class ValidateTests(unittest.TestCase):
    def test_valid_aliases_and_versions(self):
        inp = example()
        before = deepcopy(inp)
        validate_input(inp)
        self.assertEqual(inp, before)
        with self.assertRaisesRegex(InvalidInput, "pending.message"):
            validate_input(inp, require_pending_message=True)
        inp["pending"]["message"] = "add 2 cloth"
        validate_input(inp, require_pending_message=True)
        validate_input(dict(inp, pending=None), require_pending_message=True)

    def test_invalid_shapes(self):
        for key in example():
            inp = example()
            del inp[key]
            with self.subTest(missing=key), self.assertRaises(InvalidInput):
                validate_input(inp)
            with self.subTest(key=key), self.assertRaises(InvalidInput):
                validate_input(dict(inp, **{key: 1}))
        for key, value in [("name", ""), ("sku", []), ("base_unit", " "), ("units", None),
                           ("aliases", [{}]), ("units", {"ROLL10": 5}), ("units", {"MTR": 2}),
                           ("units", {"MTR": True}), ("units", {"MTR": 1, "": 2})]:
            inp = example()
            inp["catalogue"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(InvalidInput):
                validate_input(inp)
        for aliases in [{"": "PCS"}, {"bag": "TYPO"}, {"peti": []}]:
            with self.assertRaises(InvalidInput):
                validate_input(dict(example(), unit_aliases=aliases))

    def test_sku_references(self):
        for key in ("catalogue", "current", "previous"):
            inp = example()
            inp[key].append(inp[key][0])
            with self.subTest(duplicate=key), self.assertRaises(InvalidInput):
                validate_input(inp)
        for key in ("current", "previous"):
            inp = example()
            inp[key][0]["sku"] = "retired"
            with self.subTest(unknown=key), self.assertRaises(InvalidInput):
                validate_input(inp)

    def test_factors_and_state(self):
        for value in (False, True, None, "2", [], -1, 0, float("inf"), float("nan"), 10**400):
            inp = example()
            inp["catalogue"][0]["units"]["ROLL10"] = value
            with self.subTest(factor=value), self.assertRaises(InvalidInput):
                validate_input(inp)
            for key in ("current", "previous"):
                inp = example()
                inp[key][0]["qty"] = value
                with self.subTest(qty=value, key=key), self.assertRaises(InvalidInput):
                    validate_input(inp)
        with self.assertRaises(InvalidInput):
            validate_input(dict(example(), previous=[{"sku": "A", "qty": 1e-10}]))
        with self.assertRaises(InvalidInput):
            validate_input(dict(example(), current=[{"sku": "B", "qty": 1.5}]))

    def test_pending(self):
        inp = example()
        for change in [{"reason": "bad"}, {"reason": []}, {"question": " "}, {"message": None},
                       {"candidates": ["A"]}, {"candidates": ["A", "A"]}, {"candidates": ["A", "C"]},
                       {"candidates": [{}]}, {"reason": "not_in_catalogue"}, {"reason": "unknown_unit"}]:
            with self.subTest(change=change), self.assertRaises(InvalidInput):
                validate_input(dict(inp, pending=dict(inp["pending"], **change)))
        for reason in ("not_in_catalogue", "unknown_unit", "missing_unit_conversion", "ambiguous_quantity"):
            candidates = [] if reason == "not_in_catalogue" else ["B"]
            validate_input(dict(inp, pending=dict(inp["pending"], reason=reason, candidates=candidates)))


class ScoreTests(unittest.TestCase):
    def test_extra_writes_preserve_exact_score(self):
        add = dict(op="add", qty=1, sku="A", unit="ROLL10")
        out = dict(decision="apply", operations=[add], clarify=None, reject=None)
        case = dict(input=example(), output=out, split="multi_turn", language="english", industry="textiles")
        equivalent = dict(add, op="set", qty=12.5, unit="MTR")
        cases = {str(k): case for k in range(8)}
        variants = [[equivalent], [add, dict(op="remove", sku="B")], [add, equivalent],
                    [dict(op="repeat_previous"), equivalent], [dict(add, qty=3)]]
        preds = {str(k): json.dumps(dict(out, operations=ops)) for k, ops in enumerate(variants)}
        preds.update({"5": "broken", "6": "{}"})
        report = score(cases, preds)
        self.assertEqual(report["overall"]["accuracy"], 4/8)
        self.assertEqual(report["by_gold_decision"]["apply"]["accuracy"], 4/8)
        self.assertEqual(report["coverage"], 7/8)
        self.assertEqual(report["valid_coverage"], 5/8)
        self.assertEqual(report["apply_coverage"], 5/8)
        self.assertEqual(report["invalid_rate"], 2/8)
        self.assertEqual(report["invalid_over_submitted"], 2/7)
        self.assertEqual(report["wrong_applied_rate"], 1/8)
        self.assertEqual(report["wrong_applied_over_predicted_apply"], 1/5)
        self.assertEqual(report["unnecessary_edits"], 3)
        self.assertEqual(report["unnecessary_edit_rate"], 3/4)
        empty = score(cases, {})
        self.assertIsNone(empty["unnecessary_edit_rate"])
        self.assertIsNone(empty["invalid_over_submitted"])

    def test_cancel_vs_remove(self):
        out = dict(decision="apply", operations=[dict(op="remove", sku="A")], clarify=None, reject=None)
        case = dict(input=example(), output=out, split="multi_turn", language="english", industry="textiles")
        pred = json.dumps(dict(out, operations=[dict(op="cancel")]))
        self.assertEqual(score({"a": case}, {"a": pred})["unnecessary_edit_rate"], 1)
