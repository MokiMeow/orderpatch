"""Unit attachment and size selection in independent synthetic shops."""
from unittest import TestCase

from orderpatch import safety, safety_v31
from orderpatch.core import execute


def add(sku, qty, unit="PCS"):
    return dict(op="add", sku=sku, qty=qty, unit=unit)


class Units(TestCase):
    def setUp(self):
        self.shop = dict(current=[], previous=[], pending=None,
                         unit_aliases={"case": "CTN", "big boxes": "BOX", "kg": "KGS",
                                       "pieces": "PCS", "dozen": "DOZ"},
                         catalogue=[
                             dict(sku="A", name="Cedar soap 75g", aliases=["soap", "one way soap"],
                                  base_unit="PCS", units={"PCS": 1, "BOX": 8}),
                             dict(sku="B", name="Moon oil", aliases=["oil", "case oil", "crate oil"],
                                  base_unit="PCS", units={"PCS": 1, "CTN": 6})])

    def check(self, text, *ops, reason=None, sku="A", guard=safety):
        inp = dict(self.shop, message=text)
        out = dict(decision="apply", operations=list(ops), clarify=None, reject=None)
        guarded = guard.postcheck(inp, out)
        execute(inp, guarded)
        if not reason:
            self.assertEqual(guarded, out, text)
            return
        self.assertEqual(guarded["decision"], "clarify", text)
        self.assertEqual(guarded["operations"], [])
        self.assertEqual(guarded["clarify"]["reason"], reason, text)
        self.assertEqual(guarded["clarify"]["candidates"], [sku])

    def test_open_vocabulary(self):
        a = add("A", 3)
        self.check("soap three zarp", a, guard=safety_v31)
        for text in ("soap three zarp", "3 crates of soap", "soap 3 more sacks", "soap, 3 lots",
                     "soap तीन डलिया भेजो", "soap ೩ ಬುಟ್ಟಿ ಬೇಕು", "soap மூன்று கூடை வேணும்"):
            self.check(text, a, reason="unknown_unit")
        self.shop["unit_aliases"]["zarp"] = "CTN"
        self.check("soap three zarp", a, reason="missing_unit_conversion")
        self.shop["unit_aliases"]["zarp"] = "BOX"
        self.check("soap three zarp", add("A", 24))

    def test_conversions_and_neighbours(self):
        a, b = add("A", 3), add("B", 3, "CTN")
        for sep in (", ", "\n", " and ", " "):
            self.check("soap 3" + sep + "oil 3 case", b, a)
            self.check("soap 3 case" + sep + "Moon oil 3 case", b, a, reason="missing_unit_conversion")
            self.check("3 crates soap" + sep + "3 case Moon oil", b, a, reason="unknown_unit")
        self.check("3 big boxes soap", add("A", 3, "BOX"))
        self.check("oil 3 big boxes", add("B", 3), reason="missing_unit_conversion", sku="B")
        self.check("soap three dozen", add("A", 36), reason="missing_unit_conversion")
        self.check("soap 3 kg, oil 4 hampers", a, add("B", 4), reason="unknown_unit", sku="B")

    def test_counts_and_product_words(self):
        for text in ("3 soap please", "soap 3", "soap 3 chahiye", "soap 3 in all", "soap teen bhej do"):
            self.check(text, add("A", 3))
        self.check("one one way soap", add("A", 1))
        self.check("one case oil", add("B", 1))
        self.check("one crate oil", add("B", 1))
        self.check("soap 75 wala", add("A", 1))
        self.check("soap 75 wala", add("A", 75), reason="ambiguous_quantity")
        self.check("soap twelve ka", add("A", 12), reason="ambiguous_quantity")
        self.check("Cedar soap 75g", add("A", 75), reason="ambiguous_quantity")

    def test_pending_unit(self):
        self.shop["pending"] = dict(reason="unknown_unit", candidates=["A"],
                                    message="soap 3 crates", question="Which unit?")
        self.check("pieces", add("A", 3))
        self.check("three crates", add("A", 3), reason="unknown_unit")
        self.check("pieces, oil 2 tubs", add("A", 3), add("B", 2), reason="unknown_unit", sku="B")
        self.shop["catalogue"][0]["units"]["DOZ"] = 12
        self.check("dozen please and 2 case Moon oil", add("A", 3, "DOZ"), add("B", 2, "CTN"))

    def test_only_one_matching_size(self):
        self.shop["catalogue"][1].update(name="Moon soap 50g", aliases=["soap"])
        self.check("soap 75 wala", add("A", 1))
        self.check("soap 50 wala", add("B", 1))
        self.shop["catalogue"][1]["name"] = "Moon soap 75g"
        out = dict(decision="apply", operations=[add("A", 1)], clarify=None, reject=None)
        result = safety.postcheck(dict(self.shop, message="soap 75 wala"), out)
        self.assertEqual(result["clarify"]["reason"], "ambiguous_product")
        self.assertEqual(result["clarify"]["candidates"], ["A", "B"])
