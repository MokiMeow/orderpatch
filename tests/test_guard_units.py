"""Unit evidence must come from the amount on the requested line."""
import unittest

from orderpatch.safety import postcheck


class GuardUnitTests(unittest.TestCase):
    def check(self, message, *lines, reason=None, aliases=None, pending=None):
        catalogue = [
            dict(sku="R", name="Red flour", aliases=["flour", "लाल आटा"], base_unit="KGS",
                 units={"KGS": 1, "GMS": 0.001}),
            dict(sku="P", name="Pen", aliases=["कलम"], base_unit="PCS", units={"PCS": 1, "BOX": 8}),
        ]
        request = dict(message=message, catalogue=catalogue, unit_aliases=aliases or {},
                       current=[], previous=[], pending=pending)
        draft = dict(decision="apply", clarify=None, reject=None,
                     operations=[dict(op="add", sku=k, qty=q, unit=u) for k, q, u in lines])
        result = postcheck(request, draft)
        if reason is None:
            self.assertEqual(result, draft)
        else:
            self.assertEqual(result["decision"], "clarify")
            self.assertEqual(result["operations"], [])
            self.assertEqual(result["clarify"]["reason"], reason)

    def test_unit_belongs_to_count(self):
        for message in ("2 kilos flour aaj shaam pack kar dena", "flour, 2 kg", "2kg लाल आटा भेज देना",
                        "flour २ केजी", "do kilo flour", "2 flour after lunch"):
            with self.subTest(message=message):
                self.check(message, ("R", 2, "KGS"))
        self.check("3 pieces pen aur 250 grams flour bhej dena", ("P", 3, "PCS"), ("R", 0.25, "KGS"))

    def test_conversion_is_required_and_checked(self):
        self.check("2 kilos pen", ("P", 2, "PCS"), reason="missing_unit_conversion")
        self.check("flour 250 grams", ("R", 250, "KGS"), reason="ambiguous_quantity")
        self.check("2 boxes pen", ("P", 16, "PCS"))
        self.check("2 boxes pen", ("P", 2, "PCS"), aliases={"boxes": "PCS"})
        self.check("2 small bundles pen", ("P", 16, "PCS"), aliases={"small bundles": "BOX"})

    def test_unknown_unit_blocks_every_line(self):
        for message in ("pen 2 glugs", "2 glugs pen", "pen, 2 glugs", "कलम २ गठरी", "pen 2 glugs pcs"):
            with self.subTest(message=message):
                self.check(message, ("P", 2, "PCS"), reason="unknown_unit")
        self.check("2 kg flour, 2 glugs pen", ("R", 2, "KGS"), ("P", 2, "PCS"), reason="unknown_unit")

    def test_give_is_not_two(self):
        for message in ("pen do", "pen, do", "pen de do", "कलम दो", "कलम दे दो", "pen bhej do", "pen bhej dena"):
            with self.subTest(message=message):
                self.check(message, ("P", 2, "PCS"), reason="ambiguous_quantity")
        for message in ("pen do phir flour 2 kg", "pen de do aur flour 2", "pen bhej do aur flour 2"):
            with self.subTest(message=message):
                self.check(message, ("P", 2, "PCS"), ("R", 2, "KGS"), reason="ambiguous_quantity")
        self.check("do pen", ("P", 2, "PCS"))
        self.check("pen do boxes", ("P", 2, "BOX"))
        self.check("दो पीस कलम भेज दो", ("P", 2, "PCS"))
        self.check("pen do nahi 5 pieces", ("P", 5, "PCS"))
        self.check("flour do sau gram", ("R", 200, "GMS"))
        self.check("do", ("P", 2, "PCS"), pending=dict(message="pen", reason="ambiguous_quantity",
                                                      candidates=["P"], question="How many?"))

    def test_unread_amount_cannot_remove_an_absent_line(self):
        request = dict(message="take out several kg flour", current=[], previous=[], pending=None,
                       unit_aliases={"kg": "KGS"}, catalogue=[
                           dict(sku="R", name="Flour", aliases=[], base_unit="KGS", units={"KGS": 1})])
        draft = dict(decision="apply", clarify=None, reject=None, operations=[dict(op="remove", sku="R")])
        self.assertEqual(postcheck(request, draft)["decision"], "clarify")
