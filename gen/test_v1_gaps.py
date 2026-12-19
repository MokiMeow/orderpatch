"""Generator regressions independent of the frozen benchmark and saved splits."""
from collections import Counter
from copy import deepcopy
import random
import unittest
from unittest.mock import patch

from gen import build_v1, lang, scenarios_v1 as scenarios
from gen.pools import TRAIN_LANGS, TRAIN_INDUSTRIES, UNIT_WORDS, product_spec
from orderpatch.core import execute


class GeneratorTests(unittest.TestCase):
    def test_range_agreement(self):
        self.assertEqual(lang._measure("en", "five or seven", "bag"), "five or seven bags")
        self.assertEqual(lang._measure("en", "a few", "box"), "a few boxes")
        self.assertEqual(lang._measure("en", "one", "pcs"), "one piece")

    def test_line_amounts_follow_the_active_draft(self):
        rng = random.Random(22)
        for tag in TRAIN_LANGS:
            biz = scenarios.make_shop(rng, "electrical", tag)
            sku = biz["catalogue"][0]["sku"]
            seen = set()
            for live in (set(), {sku}):
                for _ in range(20):
                    op, item = scenarios.line_intent(biz, rng, tag, "add", live=live, among={sku})
                    text = lang.render_order(tag, [item], rng)
                    measure = lang._measure(tag, item["qty_s"], item["unit_s"])
                    explicit = any(t.format(m=measure, p=item["ref"]) in text for t in lang.MORE[tag])
                    self.assertEqual(op["op"], "add" if explicit or not live else "set")
                    seen.add((bool(live), op["op"]))
            self.assertEqual(seen, {(False, "add"), (True, "add"), (True, "set")})

    def test_saleable_quarters(self):
        rng = random.Random(41)
        for factor in (1, 3, 6, 12):
            product = dict(base_unit="PCS", units={"BOX": factor})
            values = {scenarios.amount(product, "BOX", rng) for _ in range(500)}
            self.assertTrue(all((q * factor) % 1 == 0 for q in values))
            self.assertEqual(.25 in values, factor % 4 == 0)
            self.assertEqual(.5 in values, factor % 2 == 0)
        for base in ("MTR", "LTR", "KGS"):
            product = dict(base_unit=base, units={base: 1})
            values = {scenarios.amount(product, base, rng) for _ in range(500)}
            self.assertTrue({.25, 1.25, 1.75} <= values)
        oil = dict(base_unit="LTR", units={"LTR": 1, "BTL": .9, "CTN": 9.9})
        for code in ("CTN", "BTL"):
            self.assertTrue(all(scenarios.amount(oil, code, rng) % 1 == 0 for _ in range(500)))

    def test_pack_errors_are_product_specific(self):
        rng = random.Random(45)
        hits = Counter()
        for industry in TRAIN_INDUSTRIES:
            for tag in TRAIN_LANGS:
                biz = scenarios.make_shop(rng, industry, tag)
                for reason in ("unknown_unit", "missing_unit_conversion", "ambiguous_quantity"):
                    for _ in range(12):
                        result = scenarios._problem_line(biz, rng, tag, reason)
                        if not result:
                            continue
                        item, out, prob = result
                        product = scenarios.item_by(biz["catalogue"], prob["skus"][0])
                        self.assertEqual(out["clarify"]["candidates"], [product["sku"]])
                        if reason == "unknown_unit":
                            self.assertNotIn(item["unit_s"], biz["unit_aliases"])
                            self.assertTrue(any(item["unit_s"] in UNIT_WORDS[u] for u in product["units"]))
                        elif reason == "missing_unit_conversion":
                            code = biz["unit_aliases"][item["unit_s"]]
                            self.assertIn(code, product_spec(industry, product)[2])
                            self.assertNotIn(code, product["units"])
                        elif lang.parse_qty_hint(tag, item.get("qty_s", "")) == .5:
                            self.assertEqual(product["units"][prob["unit"]] % 2, 1)
                            self.assertNotIn(product["base_unit"], ("KGS", "LTR", "MTR"))
                        else:
                            continue
                        hits[reason] += 1
        self.assertEqual(len(hits), 3)

    def test_price_requires_a_separate_amount(self):
        rng = random.Random(4)
        found = set()
        for _ in range(100):
            biz = scenarios.make_shop(rng, "grocery", "mixed")
            item, out, prob = scenarios._problem_line(biz, rng, "mixed", "ambiguous_quantity")
            if "qty_s" in item:
                continue
            product = scenarios.item_by(biz["catalogue"], prob["skus"][0])
            self.assertEqual(out["clarify"]["reason"], "ambiguous_quantity")
            self.assertIn(item["ref"], product["aliases"])
            op, counted = scenarios.line_intent(biz, rng, "mixed", "add", live=set(),
                                                among=prob["skus"], price=True)
            self.assertEqual(op["sku"], product["sku"])
            self.assertEqual(op["qty"], lang.parse_qty_hint("mixed", counted["qty_s"]))
            found.add(item["ref"])
        self.assertTrue({"10 wala biscuit", "5 rupee wala biscuit"} <= found)

    def test_shared_noise_and_clean_verbs(self):
        rng = random.Random(9)
        biz = scenarios.make_shop(rng, "grocery", "ta_native")
        with patch.object(scenarios.R, "noisy", side_effect=lambda tag, msg, spans, rng: "வந்து " + msg) as noise:
            rows = scenarios.scen_counterfactual(biz, rng, "ta_native")
        self.assertEqual(noise.call_count, 1)
        self.assertEqual(len(rows), 5)
        self.assertEqual(len({row[1] for row in rows}), 1)
        self.assertTrue(rows[0][1].startswith("வந்து "))
        for _ in range(50):
            msg = scenarios.R.noisy("hi_native", "भैया तेल भिजवा देना", ["तेल"], rng, p=1)
            self.assertIn("भिजवा", msg)
            self.assertEqual(msg.count("भैया"), 1)

    def test_pending_outcomes_and_legacy_context(self):
        rng = random.Random(83)
        decisions, starts = set(), set()
        for _ in range(350):
            tag = rng.choice(TRAIN_LANGS)
            biz = scenarios.make_shop(rng, rng.choice(TRAIN_INDUSTRIES), tag)
            result = scenarios.scen_multiturn(biz, rng, tag)
            if not result:
                continue
            st, msg, out = result
            inp = scenarios.B.build_input(biz, st, msg)
            snapshot = deepcopy(inp)
            decision = execute(inp, out).decision
            self.assertEqual(inp, snapshot)
            if decision == "reject":
                self.assertFalse(out["operations"])
            if out["operations"]:
                starts.add(out["operations"][0]["op"])
            legacy = "message" not in st["pending"]
            if legacy:
                self.assertEqual(list(build_v1.messages(inp))[1], build_v1.norm(st["pending"]["question"]))
            decisions.add((legacy, decision))
        self.assertEqual(starts, {"set", "add", "remove"})
        self.assertEqual(len(decisions), 6)


if __name__ == "__main__":
    unittest.main()
