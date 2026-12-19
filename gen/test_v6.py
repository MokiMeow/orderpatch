"""Bare-count regressions with synthetic shops only."""
import json
import random
import unittest
from unittest.mock import patch

from gen import build_v6 as v6
from gen.build_v6 import L, S, v4, v5
from scripts.audit_v5 import word_counts


class BareTests(unittest.TestCase):
    def line(self, base, code, qty, **kwargs):
        product = dict(sku="S", base_unit=base)
        op = dict(sku="S", unit=code, qty=qty, op="add")
        item = dict(kind="add", more=False, qty_s=str(qty), unit_s="boxes", ref="soap")
        with patch.object(v6, "_line", return_value=(op, item)):
            return v6.line_intent(dict(catalogue=[product]), random.Random(0), "en", "add",
                                  rate=1, live=set(), **kwargs)

    def test_whole_count_uses_base(self):
        for base in v6.COUNTED:
            op, item = self.line(base, "BOX", 2)
            self.assertEqual((op["qty"], op["unit"], item["unit_s"]), (2, base, ""))
        for args in [("KGS", "BOX", 2), ("MTR", "BOX", 2), ("LTR", "BOX", 2), ("PCS", "BOX", .5)]:
            op, item = self.line(*args)
            self.assertEqual((op["qty"], op["unit"], item["unit_s"]), (args[2], "BOX", "boxes"))
        self.assertEqual(self.line("PCS", "BOX", 2, price=True)[1]["unit_s"], "boxes")

    def test_mixed_order(self):
        with v6.counts(v5.Sampler()):
            items = [dict(kind="add", qty_s="one", unit_s="", ref="air filter"),
                     dict(kind="add", qty_s="two", unit_s="", ref="plugs"),
                     dict(kind="add", qty_s="three", unit_s="box", ref="cables")]
            msg = S.R.order("en", items, random.Random(0))
            for text in ("an air filter", "two plugs", "three boxes of cables"):
                self.assertIn(text, msg)
            self.assertIn("an air filter", S.protected_items("en", items))
            self.assertEqual(v6.article("soap", random.Random(0)), "a")
            self.assertEqual(v6.article("one way switch", random.Random(0)), "a")

    def test_packet_and_hints_are_scoped(self):
        before = (S.R.order, S.line_intent, S.protected_items, L._HINTS, v4.CUES["en"], S.QUOTAS.copy())
        with v4.curriculum(), v6.counts(v5.Sampler()):
            for lang, words in v6.ONES.items():
                for word in words:
                    self.assertEqual(L.parse_qty_hint(lang, word), 1)
            for word in ("a", "an"):
                self.assertEqual(L.parse_qty_hint("en", word), 1)
            item = dict(kind="add", ref="tissue", qty_s="ek", unit_s="packet", packet=True)
            self.assertIn("ek tissue ka packet", S.R.order("mixed", [item], random.Random(1)))
        self.assertEqual(before, (S.R.order, S.line_intent, S.protected_items, L._HINTS, v4.CUES["en"], S.QUOTAS))

    def test_bare_evidence_is_per_sku(self):
        inp = dict(message="an air filter, 1 piece soap", unit_aliases={"piece": "PCS"}, pending=None)
        out = dict(operations=[dict(qty=1, unit="PCS", sku=sku) for sku in "AB"])
        row = dict(id="row", prompt="INPUT:\n" + json.dumps(inp), lang="en", completion=json.dumps(out))
        words, totals, _ = word_counts([row], {("row", "A"): "an", ("row", "Z"): "one"})
        self.assertEqual((words["en"][1], totals["en"][1]), (1, 2))
