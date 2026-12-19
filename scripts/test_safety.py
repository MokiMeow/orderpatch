"""Handwritten examples with unrelated shops. Run with python -m unittest scripts.test_safety."""
from copy import deepcopy
import unittest

from orderpatch.core import execute, InvalidOutput
from orderpatch.safety import postcheck


def edit(qty, sku="A", op="set"):
    return dict(op=op, qty=qty, sku=sku, unit="BOX")


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.inp = dict(current=[dict(sku="A", qty=8)], previous=[dict(sku="B", qty=5)],
                        pending=None, unit_aliases={"boxes": "BOX", "box": "BOX", "pieces": "PCS"},
                        catalogue=[dict(sku=sku, name=name, aliases=[name, "ink"],
                                        base_unit="PCS", units={"PCS": 1, "BOX": 4})
                                   for sku, name in [("A", "Lake ink 12"), ("B", "Sky ink")]])

    def check(self, msg, *ops, hold=True):
        inp = dict(self.inp, message=msg)
        out = dict(decision="apply", operations=list(ops), clarify=None, reject=None)
        original = deepcopy((inp, out))
        guarded = postcheck(inp, out)
        self.assertEqual(original, (inp, out))
        self.assertEqual(execute(inp, guarded).decision, "clarify" if hold else "apply")
        self.assertEqual(guarded["operations"], [] if hold else list(ops))
        self.assertEqual(postcheck(inp, guarded), guarded)
        return guarded

    def test_numeric_evidence(self):
        self.check("Lake ink 12 boxes", edit(12))
        self.check("Lake ink 12 three boxes", edit(2))
        self.check("Lake ink 12 one and a half boxes", edit(1))
        self.check("Lake ink 12 one and a half boxes", edit(1.5), hold=False)
        self.check("Lake ink 12 -3 boxes", edit(3))
        self.check("Lake ink 12 ೨.೫ boxes", edit(2.5), hold=False)
        self.check("Lake ink 12 ಮೂರು boxes", edit(3), hold=False)
        self.check("Lake ink 12 இரண்டு boxes", edit(2), hold=False)
        self.check("Lake ink 12 three pieces", edit(3))
        self.check("Lake ink 12 two or three boxes", edit(2))

    def test_multiple_lines(self):
        msg = "Lake ink 12 four boxes total, Sky ink 6 boxes"
        self.check(msg, edit(4), edit(6, "B"), hold=False)
        self.check(msg, edit(6), edit(4, "B"))
        self.check(msg, edit(4))
        self.check(msg, edit(4), edit(4, "B"))
        self.check("Lake ink 12 four boxes total, Sky ink 6 more boxes", edit(4), edit(6, "B", "add"), hold=False)

    def test_increment_scope(self):
        self.check("Lake ink 12 jaasti two boxes", edit(2))
        self.check("Lake ink 12 three more boxes", edit(3, op="add"), hold=False)
        self.check("Lake ink 12 three boxes total", edit(3, op="add"))
        self.check("repeat previous order, Sky ink two extra boxes", {"op": "repeat_previous"}, edit(2, "B"))

    def test_ordinal_in_display_order(self):
        self.inp["pending"] = dict(reason="ambiguous_product", candidates=["A", "B"],
                                   question="Seven boxes. Sky ink or Lake ink 12?")
        self.check("first one", edit(7, "B", "add"), hold=False)
        self.check("option one", edit(1, "B"))
        self.check("second", edit(7), hold=False)
        self.check("third", edit(7))
        self.check("thanks", edit(7))
        self.check("first one", edit(7))

    def test_answer_overrides_pending(self):
        self.inp["pending"] = dict(reason="ambiguous_quantity", candidates=["A"],
                                   message="Lake ink 12 six or seven boxes", question="Make it six boxes?")
        self.check("yes", edit(6), hold=False)
        self.check("eight boxes", edit(6))
        self.check("eight boxes", edit(8), hold=False)
        self.check("no, instead Sky ink four boxes", edit(6), edit(4, "B"))

    def test_no_write(self):
        self.check("hello", {"op": "cancel"})
        self.check("morning", {"op": "repeat_previous"})
        self.check("price of Sky ink two boxes", edit(2, "B"))
        self.check("Lake ink 12", {"op": "remove", "sku": "A"})
        self.check("cancel Lake ink 12", {"op": "cancel"})
        self.check("cancel everything", {"op": "cancel"}, hold=False)
        self.check("remove Lake ink 12", {"op": "remove", "sku": "A"}, hold=False)
        self.assertEqual(self.check("ink four boxes", edit(4))["clarify"]["candidates"], ["A", "B"])

    def test_invalid_is_never_repaired(self):
        with self.assertRaises(InvalidOutput):
            self.check("hello", edit(2, "missing"))
        out = dict(decision="reject", operations=[], clarify=None, reject={"reason": "not_an_order"})
        self.assertIs(postcheck(dict(self.inp, message="hello"), out), out)
