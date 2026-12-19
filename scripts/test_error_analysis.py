"""Run with python -B -m unittest scripts.test_error_analysis."""
import json
import unittest

from scripts.error_analysis import grade, group_roles, repair, report
from scripts.score import DEFAULT_BENCH, read_records, score


ADD = dict(op="add", sku="A", qty=1, unit="BOX")
SECOND = dict(ADD, sku="B")
QUESTION = dict(decision="clarify", operations=[], reject=None,
                clarify=dict(reason="ambiguous_product", candidates=["A", "B"], question="Which?"))


def apply(*ops):
    return dict(decision="apply", operations=list(ops), clarify=None, reject=None)


def case(output):
    items = [dict(sku=s, name=s, aliases=[], base_unit="PCS", units={"PCS": 1, "BOX": 12})
             for s in "ABC"]
    inp = dict(catalogue=items, current=[dict(sku="A", qty=3)], previous=[], pending=None,
               message="one box", business=dict(id="shop", industry="test"), unit_aliases={})
    return dict(input=inp, output=output, split="test", industry="test", language="english", script="roman")


class AnalysisTests(unittest.TestCase):
    def test_apply_labels_respect_execution(self):
        gold = case(apply(ADD, SECOND))
        equivalent = dict(ADD, op="set", unit="PCS", qty=15)
        self.assertTrue(grade(gold, json.dumps(apply(SECOND, equivalent))).correct)
        for ops, expected in [
            ([equivalent], {"missing line"}),
            ([ADD, SECOND, dict(ADD, sku="C")], {"extra line"}),
            ([SECOND, dict(ADD, sku="C")], {"wrong SKU"}),
            ([dict(ADD, op="set"), SECOND], {"wrong op (add vs set)"}),
            ([dict(ADD, qty=2), dict(SECOND, unit="PCS")], {"wrong qty", "wrong unit"}),
            ([ADD, SECOND, SECOND], {"extra line"}),
            ([dict(ADD, unit="bad")], {"schema violation"}),
        ]:
            with self.subTest(ops=ops):
                self.assertEqual(set(grade(gold, json.dumps(apply(*ops))).errors), expected)

    def test_matched_modes_diff_and_missing(self):
        cases = {"one": case(apply(ADD)), "two": case(QUESTION), "three": case(apply(ADD))}
        raw, ask = json.dumps(apply(ADD)), json.dumps(QUESTION)
        base = {"one": raw, "two": raw, "three": "bad json"}
        candidate = {"two": ask, "one": ask, "three": json.dumps(dict(decision="apply", operations=[ADD]))}
        md = report(cases, [("base", base), ("run", candidate)])
        strict, lenient = md.split("## Lenient")
        self.assertIn("| A | Strict | 1/3 (33.33%) | n/a | 1/3 (33.33%) | 0 | 1/3 (33.33%) | 1/2 (50.00%) |", md)
        self.assertIn("| script | roman | 1/3 (33.33%) | 2/3 (66.67%) |", lenient)
        self.assertIn("| invalid JSON | 1 | three |", strict)
        self.assertIn("| schema violation | 1 | three |", strict)
        self.assertIn("| Under-clarify (valid apply) | 1 | two |", strict)
        self.assertIn("| one | apply | clarify | over-clarify |", strict)
        self.assertIn("#### Regressions (1)", strict)
        self.assertIn("#### Gains (1)", strict)
        self.assertIn("#### Gains (2)", lenient)
        partial = report(cases, [("partial", {"one": raw})])
        self.assertIn("| missing prediction | 1 | three |", partial)
        self.assertIn("| apply | 1 | 0 | 0 | 0 | 1 |", partial)

    def test_group_roles_and_official_score(self):
        bench = read_records(DEFAULT_BENCH)
        group = next(c["group"] for c in bench.values() if c.get("group"))
        cases = {k: c for k, c in bench.items() if c.get("group") == group}
        roles = group_roles(cases)[0][group]
        self.assertEqual(set(roles.values()), {"apply smaller pack", "apply larger pack",
                         "ambiguous_product", "missing_unit_conversion", "not_in_catalogue"})
        preds = {k: json.dumps(c["output"]) for k, c in cases.items()}
        key = next(k for k in roles if roles[k] == "missing_unit_conversion")
        preds[key] = "prefix " + preds[key]
        md = report(cases, [("sample", preds)])
        self.assertIn("| missing_unit_conversion | 1 | 1 | 1 | invalid JSON (1) |", md)
        for mode, raw in [("Strict", preds), ("Lenient", {k: repair(v) for k, v in preds.items()})]:
            stats = score(cases, raw)
            exact, groups = stats["overall"], stats["counterfactual_groups"]
            self.assertIn(f"| A | {mode} | {exact['correct']}/5 ({exact['accuracy']:.2%}) | "
                          f"{groups['correct']}/1 ({groups['accuracy']:.2%}) |", md)
        smoke = report(cases, [("part", {key: preds[key]})], submitted_only=True)
        self.assertIn("Scored 1 of 5 cases. Excluded 1 incomplete", smoke)
        self.assertIn("No complete groups.", smoke)

    def test_bad_inputs(self):
        cases = {"a": case(apply(ADD)), "b": case(QUESTION)}
        with self.assertRaisesRegex(ValueError, "no predictions"):
            report(cases, [("empty", {})])
        with self.assertRaisesRegex(ValueError, "unknown"):
            report(cases, [("bad", {"c": ""})])
        with self.assertRaisesRegex(ValueError, "identical"):
            report(cases, [("x", {"a": ""}), ("y", {"b": ""})], submitted_only=True)
        with self.assertRaisesRegex(ValueError, "missing"):
            report(cases, [("x", {"a": ""})], require_complete=True)
        malformed = '{"decision":"apply","operations":1}'
        self.assertEqual(grade(cases["a"], repair(malformed)).errors, ("schema violation",))


if __name__ == "__main__":
    unittest.main()
