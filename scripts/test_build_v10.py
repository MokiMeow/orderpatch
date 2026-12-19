"""Offline unit checks and replay of the two emitted v10 files."""
import json
import unittest
from collections import Counter
from io import StringIO

from scripts import build_v10 as build
from scripts import check_v10_overlap as overlap


class Conversion(unittest.TestCase):
    def test_whole_order_dropped(self):
        for item, unit, reason in [("aloo", "inr", "INR"), ("unlisted", "kg", "unmapped"),
                                   ("anda", "pcs", "fractional")]:
            items = [dict(item="aloo", qty=2, unit="kg"), dict(item=item, qty=0.5, unit=unit)]
            with self.assertRaisesRegex(build.ob.Drop, reason):
                build.map_order(dict(src="dhai", message="test",
                                     gold=dict(items=items, needs_clarification=False)), {})

    def test_open_similarity(self):
        index = build.Messages(["bhaiya ek kilo aloo"])
        self.assertEqual(index.match("bhaiya ek kilo aloo"), "exact")
        self.assertEqual(index.match("Ek kilo aloo!"), "near")
        self.assertEqual(index.match("bhaiya ek kilo alooo"), "near")
        self.assertIsNone(index.match("chana dal"))

    def test_count_only_matches(self):
        src = StringIO(json.dumps(dict(id="dhai:sample-01", input=dict(message="same"))))
        _, hashes, prefixes = overlap.test_index(src)
        rows = [dict(id="dhai:sample-02", prompt=build.build_prompt(dict(message="other"))),
                dict(id="dhai:train-01", prompt=build.build_prompt(dict(message="same")))]
        self.assertEqual(overlap.counts(map(json.dumps, rows), hashes, prefixes), (2, 2, 1, 1))


class Exports(unittest.TestCase):
    def test_replay(self):
        seen, skus, shops, train = set(), set(), set(), set()
        with (build.ROOT / "bench/orderbench_open_v1_dev.jsonl").open(encoding="utf-8") as stream:
            cases = list(map(json.loads, stream))
        blocked = build.Messages(c["input"]["message"] for c in cases)
        labels = {s["name"] for c in cases for s in c["input"]["catalogue"] if s["sku"] in c["off_codes"]}
        for split in ("train", "dev"):
            base = {r["id"]: r for r in build.base(split)}
            old = Counter(json.loads(r["completion"])["decision"] for r in base.values())
            decisions = Counter()
            added = 0
            with (build.DATA / f"{split}_v10.jsonl").open(encoding="utf-8", newline="") as stream:
                for line in stream:
                    row = build.parse_json(line)
                    uid = row["id"]
                    self.assertNotIn(uid, seen)
                    seen.add(uid)
                    decision = build.check_row(row)
                    decisions[decision] += 1
                    inp = build.inputs(row)
                    msg = inp["message"]
                    if split == "train":
                        train.add(msg)
                    else:
                        self.assertNotIn(msg, train)
                    if uid in base:
                        self.assertEqual(base.pop(uid), row)
                        continue
                    added += 1
                    self.assertTrue(uid.startswith("dhai:"))
                    self.assertIsNone(blocked.match(msg))
                    self.assertEqual(row["category"], decision)
                    self.assertNotIn(inp["business"]["id"], shops)
                    shops.add(inp["business"]["id"])
                    cat = inp["catalogue"]
                    self.assertTrue(any(s["name"] in labels for s in cat))
                    self.assertTrue(skus.isdisjoint(s["sku"] for s in cat))
                    skus.update(s["sku"] for s in cat)
                    out = json.loads(row["completion"])
                    if decision == "clarify":
                        self.assertEqual(out["clarify"]["reason"], "ambiguous_quantity")
                        self.assertEqual(len(out["clarify"]["candidates"]), 1)
                    else:
                        self.assertIn(len(cat) - len(out["operations"]), range(8, 13))
            self.assertFalse(base)
            if split == "train":
                self.assertTrue(0 < added <= 4000)
                for key in old:
                    self.assertAlmostEqual(old[key] / sum(old.values()), decisions[key] / sum(decisions.values()),
                                           delta=0.025)
            else:
                self.assertEqual(added, 150)
