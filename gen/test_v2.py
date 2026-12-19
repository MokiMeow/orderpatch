"""Run-2 checks on a new draw. No saved data or tokenizer needed."""
from collections import Counter, defaultdict
import json
import random
import unittest
from unittest.mock import patch

from gen import build_v1, lang, scenarios_v1 as scenarios
from gen.pools import TRAIN_INDUSTRIES, TRAIN_LANGS
from scripts.audit_v1 import check_group


class V2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = build_v1.gen_rows(1500, 37, set(), "t", v2=True)[0]
        cls.rows = [(r, json.loads(r["prompt"].split("INPUT:\n", 1)[1]), json.loads(r["completion"]))
                    for r in rows]

    def test_final_turn_balance(self):
        counts, lengths, short = Counter(), defaultdict(Counter), set()
        for row, inp, out in self.rows:
            counts[out["decision"]] += 1
            if out["decision"] == "reject":
                continue
            key = out["clarify"]["reason"] if out["clarify"] else "apply"
            n = len(inp["message"].split())
            lengths[key][sum(n > b for b in (3, 6, 10, 15, 20))] += 1
            if n <= 3 and row["category"] == "clarify":
                short.add(key)
        self.assertEqual(counts, dict(apply=915, clarify=420, reject=165))
        self.assertEqual(short, set(scenarios.REASONS))
        for key in ["apply", *scenarios.REASONS]:
            total = sum(lengths[key].values())
            for b, pct in enumerate([6, 23, 22, 13, 10, 26]):
                self.assertAlmostEqual(lengths[key][b], total * pct / 100, delta=1)

    def test_group_marks_require_a_live_target(self):
        rng = random.Random(43)
        marked = extended = 0
        for _ in range(100):
            tag = rng.choice(TRAIN_LANGS)
            shop = scenarios.make_shop(rng, rng.choice(TRAIN_INDUSTRIES), tag)
            with patch.object(scenarios.R, "order", wraps=scenarios.R.order) as render:
                rows = scenarios.scen_counterfactual(shop, rng, tag, balanced=True)
            if not rows:
                continue
            group = [(scenarios.B.build_input(s, st, msg), o) for st, msg, o, s in rows]
            check_group(group)
            msg = rows[0][1].casefold()
            line = render.call_args.args[1][0]
            applies = [(i, o["operations"]) for i, o in group if o["operations"]]
            extended += len(applies[0][1]) > 1
            live = [ops[0] for i, ops in applies if ops[0]["sku"] in {x["sku"] for x in i["current"]}]
            if line.get("more"):
                marked += 1
                self.assertTrue(live)
                self.assertTrue(all(op["op"] == "add" for op in live))
                m = lang._measure(tag, line["qty_s"], line["unit_s"])
                self.assertTrue(any(t.format(p=line["ref"], m=m).casefold() in msg for t in lang.MORE[tag]))
            else:
                self.assertTrue(all(op["op"] == "set" for op in live))
        self.assertGreater(extended, 0)
        self.assertGreater(marked, 0)

    def test_order_text_and_unique_ranges(self):
        found = set()
        for row, inp, out in self.rows:
            self.assertTrue(scenarios.valid_wording(inp, row["lang"]))
            if row["category"] != "apply":
                continue
            for mark in scenarios.range_names(row["lang"]):
                if mark in inp["message"]:
                    product, = [x for x in inp["catalogue"] if mark in x["aliases"]]
                    op, = [o for o in out["operations"] if o.get("sku") == product["sku"]]
                    if "qty" in op:
                        self.assertIn(op["unit"], product["units"])
                        found.add(row["lang"])
        self.assertGreaterEqual(len(found), 6)

    def test_wording_in_both_turns(self):
        for msg in ("change to tea 5 pieces", "2 pieces of tea for tomorrow", "kal ke liye tea"):
            for a, b in ((msg, "yes"), ("yes", msg)):
                inp = dict(current=[], message=a, pending=dict(message=b))
                self.assertFalse(scenarios.valid_wording(inp, "mixed"))


if __name__ == "__main__":
    unittest.main()
