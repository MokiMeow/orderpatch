"""Small, offline checks for the v5 sampler and its word count audit."""
import json
import random
import unittest

from gen import build_v5 as v5
from scripts.audit_v5 import word_counts


class QuantityTests(unittest.TestCase):
    def test_spellings_round_trip_and_are_scoped(self):
        before = v5.L._HINTS, v5.S.amount, v5.B.pick_qty, v5.S.make_shop, v5.builder.Plan
        with v5.v4.curriculum(), v5.quantities(v5.Sampler()):
            for lang in v5.TRAIN_LANGS:
                for n in (*range(1, 201), .25, .5, 1.5, 2.5, 3.5):
                    for word in v5.WORDS[lang][n]:
                        self.assertFalse(any(c.isdigit() for c in word))
                        self.assertEqual(v5.L.parse_qty_hint(lang, word), n, (lang, word))
        self.assertEqual(before, (v5.L._HINTS, v5.S.amount, v5.B.pick_qty, v5.S.make_shop, v5.builder.Plan))

    def test_accepted_counts_only(self):
        sampler = v5.Sampler()
        with v5.quantities(sampler):
            sampler.shop(random.Random(91), "grocery", "en")
            plan = v5.builder.Plan(750)
            pair = ({"message": "send two boxes"}, {"decision": "apply", "clarify": None,
                                                    "operations": [{"qty": 2}]})
            self.assertFalse(plan.accept("apply", [pair] * 100))
            self.assertFalse(sampler.counts["en"])
            self.assertTrue(plan.accept("apply", [pair]))
            self.assertEqual(sampler.counts["en"], {2: 1})

    def test_divisibility(self):
        rng = random.Random(905)
        sampler = v5.Sampler()
        with v5.v4.curriculum(), v5.quantities(sampler):
            sampler.shop(rng, "grocery", "en")
            for base, code, factor in (("PCS", "BOX", 3), ("PCS", "BOX", 6), ("LTR", "CTN", 10.8),
                                       ("LTR", "BTL", .9), ("KGS", "KGS", 1)):
                item = dict(base_unit=base, units={code: factor})
                draws = [v5.S.amount(item, code, rng) for _ in range(80)]
                if base == "PCS":
                    self.assertTrue(all(q * factor % 1 == 0 for q in draws))
                self.assertEqual(any(q % 1 for q in draws), base == "KGS" or factor == 6)

    def test_only_complete_visible_amounts(self):
        inp = dict(message="twenty one boxes, 1 box, five packets, two boxes, two boxes",
                   pending=None, unit_aliases={"box": "BOX", "boxes": "BOX", "packets": "PAC"})
        out = dict(operations=[dict(qty=q, unit="BOX") for q in (1, 2, 5, 20, 21)])
        row = dict(lang="en", prompt="INPUT:\n" + json.dumps(inp), completion=json.dumps(out))
        words, _, _ = word_counts([row])
        self.assertEqual(words["en"], {21: 1, 2: 1})
