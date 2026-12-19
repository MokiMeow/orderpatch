"""Regression cases for training generation. No frozen files required."""
import json
import random
import unittest
from unittest.mock import patch

from gen import build_v1 as builder, lang, scenarios_v1 as scenarios
from gen.pools import TRAIN_LANGS


class V1Tests(unittest.TestCase):
    def test_split_guard(self):
        banned = {"one two three four five six seven eight nine", "एक बोरी", "2 kg salt"}
        dup = builder.duplicate_check(banned)
        self.assertTrue(dup("one two three four five six seven eight nine ten"))
        self.assertFalse(dup("one two three four five six seven eight nine ten more"))
        self.assertTrue(dup(builder.norm("Salt, 2 KG!")))
        self.assertTrue(dup(builder.norm("एक बोरी।")))
        self.assertFalse(dup(builder.norm("एक डिब्बा")))
        # The second screen intentionally overfilters short vowel-only differences.
        self.assertNotEqual(builder.norm("एक बेर"), builder.norm("एक बोरी"))
        self.assertTrue(dup(builder.norm("एक बेर")))
        self.assertNotEqual(builder.norm("की"), builder.norm("का"))

    def test_counterfactual_agreement(self):
        for unit in ("box", "boxes"):
            self.assertEqual(lang._measure("en", "25", unit), "25 boxes")
            self.assertEqual(lang._measure("ta_roman", "oru", unit), "oru box")

    def test_pending_messages_guarded(self):
        self.assertEqual(list(builder.messages(dict(message="Yes", pending=dict(message="2 KG salt")))),
                         ["yes", "2 kg salt"])

    def test_non_multiple_quota(self):
        rows, _, _, have, target = builder.gen_rows(114, 11, set(), "t")
        self.assertEqual(len(rows), 114)
        self.assertEqual(have, target)
        self.assertEqual(have["counterfactual"], 15)
        for r in rows:
            if r["group"]:
                self.assertEqual(sum(x["group"] == r["group"] for x in rows), 5)

    def test_corrections_use_existing_line_in_sold_unit(self):
        rng = random.Random(7)
        directions = set()
        for tag in TRAIN_LANGS:
            shop = scenarios.make_shop(rng, "grocery", tag)
            item = shop["catalogue"][0]
            sku = item["sku"]
            for qty in (1, 10, 12, 24, 48):
                lines = [dict(sku=sku, qty=qty)]
                self.assertIsNone(scenarios._correction(shop, rng, tag, lines, {sku}))
                with patch.object(scenarios.R, "correction", wraps=scenarios.R.correction) as render:
                    op, text = scenarios._correction(shop, rng, tag, lines, set())
                _, ref, unit, old, new, direction, _ = render.call_args.args
                directions.add(direction)
                self.assertIn(ref, text)
                self.assertEqual(op["sku"], sku)
                self.assertEqual(op["unit"], shop["unit_aliases"][unit])
                factor = item["units"][op["unit"]]
                self.assertEqual(lang.parse_qty_hint(tag, old) * factor, qty)
                self.assertEqual(lang.parse_qty_hint(tag, new), op["qty"])
                self.assertNotEqual(op["qty"] * factor, qty)
        self.assertEqual(directions, {"increase", "decrease", "replace"})

    def test_decline_and_new_blocker(self):
        rows = builder.gen_rows(1000, 11, set(), "t")[0]
        declined = blocked = False
        for r in rows:
            if r["category"] != "multiturn":
                continue
            inp = json.loads(r["prompt"].split("INPUT:\n")[1])
            p = inp["pending"]
            out = json.loads(r["completion"])
            if inp["message"].startswith(lang._REPLIES[r["lang"]][7].split("{")[0]):
                skus = [op["sku"] for op in out["operations"]]
                self.assertTrue(skus)
                self.assertTrue(set(skus).isdisjoint(p["candidates"]))
                self.assertEqual(len(set(skus)), len(skus))
                declined |= len(skus) > 1
            if out["clarify"] and out["clarify"]["reason"] != p["reason"]:
                self.assertFalse(out["operations"])
                self.assertTrue(set(out["clarify"]["candidates"]).isdisjoint(p["candidates"]))
                blocked = True
        self.assertTrue(declined and blocked)

    def test_inflected_span_survives_noise(self):
        rng = random.Random(11)
        item = dict(kind="add", qty_s="एक", unit_s="pieces", ref="Brand")
        spans = scenarios.protected_items("hi_native", [item])
        self.assertIn("एक piece", spans)
        msg = "brand एक piece, नमक दो पेटियाँ भेज दो"
        variants = {scenarios.R.noisy("hi_native", msg, spans + ["नमक", "दो पेटियाँ"], rng, p=1)
                    for _ in range(30)}
        self.assertNotIn(msg, variants)
        for variant in variants:
            self.assertIn("brand एक piece, नमक दो पेटियाँ", variant)
