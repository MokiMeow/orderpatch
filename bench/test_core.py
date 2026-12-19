"""Regression checks for the benchmark's model-output boundary."""
import json
import unittest

from orderpatch.core import InvalidOutput, execute, score_one

INPUT = {"catalogue": [{"sku": "A", "units": {"PCS": 1, "BOX": 12}},
                       {"sku": "B", "units": {"PCS": 1}}],
         "current": [{"sku": "A", "qty": 3}], "previous": [{"sku": "B", "qty": 2}]}
ADD = {"op": "add", "sku": "A", "qty": 1, "unit": "BOX"}
APPLY = dict(decision="apply", operations=[ADD], clarify=None, reject=None)
REJECT = dict(decision="reject", operations=[], clarify=None, reject={"reason": "not_an_order"})
QUESTION = dict(reason="ambiguous_product", candidates=["A", "B"], question="Which?")
CLARIFY = dict(decision="clarify", operations=[], clarify=QUESTION, reject=None)


class CoreTests(unittest.TestCase):
    def test_malformed_prediction(self):
        for bad in [dict(decision="reject"), dict(REJECT, reject={}), dict(REJECT, extra=1),
                    dict(REJECT, decision=[]), dict(CLARIFY, clarify="x"),
                    dict(CLARIFY, clarify=dict(QUESTION, reason={})),
                    dict(CLARIFY, operations=[ADD]), dict(APPLY, clarify=QUESTION)]:
            with self.subTest(bad=bad):
                self.assertFalse(score_one(dict(input=INPUT, output=REJECT), json.dumps(bad))["valid"])

    def test_bad_candidates(self):
        for changes in [dict(candidates=["A"]), dict(candidates=["A", "C"]),
                        dict(candidates=["A", 1]), dict(candidates=None), dict(question=" "),
                        dict(reason="not_in_catalogue")]:
            with self.subTest(changes=changes), self.assertRaises(InvalidOutput):
                execute(INPUT, dict(CLARIFY, clarify=dict(QUESTION, **changes)))

    def test_ops(self):
        for changes in [dict(op=[]), dict(sku=[]), dict(unit={}), dict(op="cancel"),
                        dict(qty=True), dict(qty=0), dict(qty=1e-12), dict(qty=10**400),
                        dict(qty=float("nan")), dict(qty=1e308), dict(qty=float("inf"))]:
            with self.subTest(changes=changes), self.assertRaises(InvalidOutput):
                execute(INPUT, dict(APPLY, operations=[dict(ADD, **changes)]))

    def test_json(self):
        case = dict(input=INPUT, output=REJECT)
        fence = chr(96) * 3
        fenced = fence + "json\n" + json.dumps(REJECT) + "\n" + fence
        self.assertTrue(score_one(case, fenced)["correct"])
        for raw in ["text" + fenced, '{"decision":"apply",' + json.dumps(REJECT)[1:],
                    "[" * 1500, "NaN", '{"qty":' + "9" * 5000 + "}"]:
            self.assertFalse(score_one(case, raw)["valid"])

    def test_equivalence(self):
        case = dict(input=INPUT, output=APPLY)
        pred = dict(APPLY, operations=[dict(ADD, op="set", qty=15, unit="PCS")])
        self.assertTrue(score_one(case, json.dumps(pred))["correct"])
        self.assertEqual(execute(INPUT, dict(APPLY, operations=[{"op": "repeat_previous"}, ADD])).final,
                         {"A": 12, "B": 2})
        case["output"] = CLARIFY
        pred = dict(CLARIFY, clarify=dict(QUESTION, candidates=["B", "A"], question="A or B?"))
        self.assertTrue(score_one(case, json.dumps(pred))["correct"])
