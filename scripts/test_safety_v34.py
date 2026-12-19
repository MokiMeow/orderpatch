"""Joined measures in independent shops, including contradictory model proposals."""
from copy import deepcopy
from unittest import TestCase

from orderpatch import safety, safety_v33
from orderpatch.core import execute
from orderpatch.validate import validate_input
from scripts.test_safety_v32 import add
from scripts.test_safety_v33 import product


class JoinedMeasures(TestCase):
    def setUp(self):
        eggs = product("E", "eggs", base="PCS")
        eggs["units"].update(DOZ=12, BOX=30)
        self.shop = dict(
            business=dict(id="X", industry="grocery"), current=[], previous=[], pending=None,
            unit_aliases={"kg": "KGS", "kgs": "KGS", "kilograms": "KGS",
                          "litres": "LTR", "ml": "MLT", "pkt": "PAC", "packets": "PAC",
                          "big boxes": "BOX", "किलो": "KGS", "ಕೆಜಿ": "KGS", "கிலோ": "KGS",
                          "కిలో": "KGS", "dozen": "DOZ", "दर्जन": "DOZ", "डब्बे": "BOX"},
            catalogue=[eggs, product("R", "rice", base="KGS"), product("O", "oil", base="LTR"),
                       product("J", "juice", base="MLT"), product("T", "tea")])

    def check(self, msg, *ops, issue=None):
        inp = dict(self.shop, message=msg)
        validate_input(inp)
        out = dict(decision="apply", operations=list(ops), clarify=None, reject=None)
        original = deepcopy((inp, out))
        result = safety.postcheck(inp, out)
        self.assertEqual((inp, out), original)
        execute(inp, result)
        self.assertEqual(safety.risk(inp, out), issue, msg)
        if issue:
            self.assertEqual(result["decision"], "clarify")
            self.assertEqual(result["operations"], [])
        else:
            self.assertIs(result, out)
        return inp, out

    def test_mixed_list(self):
        inp, out = self.check("rice 22kgs, 500ml juice, oil 5ltr\n12pcs eggs and tea 3pkt",
                              add("T", 3, "PAC"), add("E", 12), add("O", 5, "LTR"),
                              add("R", 22, "KGS"), add("J", 500, "MLT"))
        self.assertIsNotNone(safety_v33.risk(inp, out))
        self.check("rice 2kg and oil 5litres", add("R", 5, "KGS"), add("O", 2, "LTR"),
                   issue=("clause_amount", ["R"]))

    def test_script_case_and_fraction(self):
        for text, qty in (("1.5kg", 1.5), ("1/2kg", .5), ("¾kg", .75), ("1 1/4kg", 1.25),
                          ("२किलो", 2), ("೩ಕೆಜಿ", 3), ("4கிலோ", 4), ("5కిలో", 5),
                          ("6KILOGRAMS", 6), ("1,500KGS", 1500)):
            with self.subTest(text=text):
                self.check(f"rice {text}", add("R", qty, "KGS"))
                self.check(f"{text} rice", add("R", qty + 1, "KGS"), issue=("clause_amount", ["R"]))

    def test_units_and_conversions(self):
        for unit in ("doz", "dozen", "दर्जन"):
            self.check(f"eggs 2{unit}", add("E", 2, "DOZ"))
            self.check(f"2{unit} eggs", add("E", 24))
            self.check(f"eggs 2{unit}", add("E", 2), issue=("clause_amount", ["E"]))
        self.check("eggs 3big boxes", add("E", 90))
        self.check("eggs ३डब्बे", add("E", 90))
        self.check("eggs 2kg, rice 2kg", add("E", 2), add("R", 2, "KGS"),
                   issue=("missing_unit_conversion", ["E"]))
        self.check("rice 2kgextra", add("R", 2, "KGS"), issue=("unbound_quantity", ["R"]))
        # v3.5: standard unit words (packs = PAC) are read even when the shop did not alias them.
        self.check("tea 3packs", add("T", 3, "PAC"))
        self.shop["unit_aliases"]["packs"] = "BOX"
        self.check("eggs 3packs", add("E", 90))

    def test_ranges(self):
        for msg in ("rice 2-3kg", "1.5-2kgs rice", "rice 2kg-3kg", "rice 2kg or 3kg",
                    "rice १-२किलो", "rice 1/2-3/4kg"):
            with self.subTest(msg=msg):
                self.check(msg, add("R", 2, "KGS"), issue=("range", ["R"]))
        self.check("eggs 2-3doz", add("E", 3, "DOZ"), issue=("range", ["E"]))
        self.shop["catalogue"].append(product("F", "Flour 3kg", "flour"))
        self.check("2-3kg flour", add("F", 2, "PAC"), issue=("range", ["F"]))

    def test_correction_and_heading(self):
        self.shop["current"] = [dict(sku="R", qty=1)]
        total = dict(op="set", sku="R", qty=4, unit="KGS")
        self.check("rice 2kg, sorry, 4kg total", total)
        self.check("rice 2kg, sorry, 4kg total", dict(total, qty=2), issue=("clause_amount", ["R"]))
        self.check("extra: rice 4kg", total, issue=("increment", ["R"]))
        self.check("extra: rice 4kg", add("R", 4, "KGS"))

    def test_pending(self):
        self.shop["pending"] = dict(reason="ambiguous_quantity", candidates=["R"],
                                    question="rice 3kg?", message="rice 2kg or 3kg")
        self.check("yes", add("R", 3, "KGS"))
        self.check("yes", add("R", 2, "KGS"), issue=("updated_quantity", ["R"]))
        self.check("4kg", add("R", 4, "KGS"))
        self.check("4kg", add("R", 3, "KGS"), issue=("updated_quantity", ["R"]))
        self.shop["pending"].update(reason="ambiguous_product", candidates=["T", "R"],
                                    message="classic 3pkt", question="rice or tea?")
        self.check("second", add("T", 3, "PAC"))

    def test_pending_range_needs_a_choice(self):
        pending = dict(reason="ambiguous_quantity", candidates=["R"],
                       message="rice 2-3kg", question="How much rice?")
        self.shop["pending"] = pending
        for qty in (2, 3):
            self.check("yes", add("R", qty, "KGS"), issue=("range", ["R"]))
        self.check("3kg", add("R", 3, "KGS"))
        pending["question"] = "rice 2kg?"
        self.check("yes", add("R", 2, "KGS"))
        self.check("yes", add("R", 3, "KGS"), issue=("updated_quantity", ["R"]))

    def test_catalogue_sizes_and_skus(self):
        self.shop["catalogue"].extend([product("F", "White flour 500g", "flour"),
                                       product("G", "White flour 1kg", "flour"),
                                       product("X2KG", "2kgplus")])
        self.check("1/2kg flour 2packets", add("F", 2, "PAC"))
        self.check("flour 1kg", add("G", 1, "PAC"))
        self.check("White flour 500g", add("F", 500, "PAC"), issue=("unbound_quantity", ["F"]))
        self.check("X2KG 2pkt", add("X2KG", 2, "PAC"))
        self.check("2kgplus 2pkt", add("X2KG", 2, "PAC"))
