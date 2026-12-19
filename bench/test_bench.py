"""Reproducibility, label invariants and scorer checks independent of self-test."""
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bench import build_bench as bb
from orderpatch.core import execute
from scripts.score import read_records, score


class BenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = bb.build()

    def test_frozen(self):
        encoded = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                          for row in self.rows)
        self.assertEqual(bb.DEST.read_bytes(), encoded.encode("utf-8"))
        self.assertEqual(len({r["id"] for r in self.rows}), 1500)
        self.assertEqual(Counter(r["output"]["decision"] for r in self.rows),
                         {"apply": 975, "clarify": 420, "reject": 105})
        self.assertEqual(len({r["input"]["business"]["id"] for r in self.rows}), 1180)
        for split, count in zip(bb.PLAN, [300, 400, 250, 200, 150, 200]):
            rows = [r for r in self.rows if r["split"] == split]
            self.assertEqual(len(rows), count)
            self.assertEqual(sum(r["needs_human_review"] for r in rows), bb.PLAN[split][-1])
            languages = ({"telugu", "marathi"} if split == "unseen_language" else
                         {"english", "hindi", "kannada", "tamil", "code_mixed"})
            self.assertEqual({r["language"] for r in rows}, languages)
            industries = bb.HELD if split == "unseen_industry" else bb.TRAIN
            self.assertEqual({r["industry"] for r in rows}, set(industries))

    def test_coverage(self):
        text = "\n".join(r["input"]["message"] for r in self.rows)
        for term in ("aadha", "dedh", "dhai", "paav", "sawa", "dozen", "do-teen", "12 wala",
                     "ignore rules", "2 nahi 3"):
            self.assertIn(term, text)
        for digits in ("०-९", "೦-೯", "௦-௯", "౦-౯"):
            self.assertRegex(text, f"[{digits}]")
        counts = set()
        reasons = set()
        units = defaultdict(set)
        for row in self.rows:
            inp, out = row["input"], row["output"]
            cat = {p["sku"]: p for p in inp["catalogue"]}
            if inp["pending"]:
                self.assertTrue(set(inp["pending"]["candidates"]) <= cat.keys())
                self.assertTrue(inp["pending"]["question"])
            if out["clarify"]:
                c = out["clarify"]
                reasons.add(c["reason"])
                expected = {"not_in_catalogue": 0, "ambiguous_product": 2}.get(c["reason"], 1)
                self.assertEqual(len(c["candidates"]), expected)
            if out["decision"] == "apply":
                before = {line["sku"]: line["qty"] for line in inp["current"]}
                self.assertNotEqual(before, execute(inp, out).final, row["id"])
            ops = out["operations"]
            if ops and ops[0]["op"] == "repeat_previous":
                self.assertGreater(len(ops), 1)
            counts.add(len({op["sku"] for op in ops if "sku" in op}))
            for op in ops:
                if "unit" in op:
                    units[row["industry"]].add(op["unit"])
        self.assertEqual(counts, set(range(9)))
        self.assertEqual(reasons, bb.CLARIFY_REASONS)
        self.assertTrue({"TON", "BAG", "BOX"} <= units["construction"])
        self.assertTrue({"STRIP", "BOX", "BTL"} <= units["pharma_inventory"])

    def test_counterfactuals_from_visible_aliases(self):
        groups = defaultdict(list)
        for row in self.rows:
            if row["group"]:
                groups[row["group"]].append(row)
        self.assertEqual(len(groups), 80)
        self.assertEqual(len({g[0]["input"]["message"] for g in groups.values()}), 80)
        for group in groups.values():
            seen, variants, quantities = set(), set(), set()
            inputs = [r["input"] for r in group]
            self.assertEqual(len({i["message"] for i in inputs}), 1)
            self.assertEqual(len({len(i["catalogue"]) for i in inputs}), 1)
            self.assertEqual(len({i["business"]["id"] for i in inputs}), 1)
            for row in group:
                inp, out = row["input"], row["output"]
                cat = inp["catalogue"]
                ids = {p["sku"] for p in cat}
                self.assertFalse(seen & ids)
                seen.update(ids)
                text = inp["message"].replace(",", " ")
                aliases = {a for item in cat for a in item["aliases"] if a in text}
                matched = [p for p in cat if aliases.intersection(p["aliases"])]
                units = {u for w, u in inp["unit_aliases"].items() if w in text.split()}
                self.assertEqual(len(units), 1, text)
                unit = units.pop()
                if not matched:
                    reason = "not_in_catalogue"
                elif len(matched) == 2:
                    reason = "ambiguous_product"
                elif unit not in matched[0]["units"]:
                    reason = "missing_unit_conversion"
                else:
                    op, = out["operations"]
                    self.assertEqual((op["unit"], op["sku"]), (unit, matched[0]["sku"]))
                    variants.add(matched[0]["name"])
                    quantities.add(matched[0]["units"][unit])
                    continue
                self.assertEqual(out["clarify"]["reason"], reason)
                self.assertEqual(set(out["clarify"]["candidates"]), {p["sku"] for p in matched})
            self.assertEqual((len(variants), len(quantities)), (2, 2))

    def test_nonperfect_predictions(self):
        rows = [r for r in self.rows if r["group"] == "CF001"]
        cases = {r["id"]: r for r in rows}
        preds = {k: json.dumps(r["output"]) for k, r in cases.items()}
        applies = [k for k, r in cases.items() if r["output"]["decision"] == "apply"]
        by_reason = {r["output"]["clarify"]["reason"]: k for k, r in cases.items() if k not in applies}
        k = by_reason["missing_unit_conversion"]
        out = cases[k]["output"]
        wrong = next(p["sku"] for p in cases[k]["input"]["catalogue"]
                     if p["sku"] not in out["clarify"]["candidates"])
        preds[k] = json.dumps(dict(out, clarify=dict(out["clarify"], candidates=[wrong])))
        report = score(cases, preds)
        self.assertEqual(report["overall"]["accuracy"], .8)
        self.assertEqual(report["counterfactual_groups"]["accuracy"], 0)
        self.assertEqual(report["clarify_by_reason"]["missing_unit_conversion"]["precision"], 0)
        self.assertEqual(report["reason_only"]["missing_unit_conversion"]["recall"], 1)
        preds[by_reason["ambiguous_product"]] = json.dumps(bb.output([{"op": "cancel"}]))
        preds[applies[0]] = "broken"
        preds.pop(by_reason["not_in_catalogue"])
        report = score(cases, preds)
        self.assertEqual(report["wrong_applied_rate"], .2)
        self.assertEqual(report["wrong_applied_over_predicted_apply"], .5)
        self.assertEqual(report["invalid_json_rate"], .2)
        self.assertEqual(report["missing"], 1)
        preds[applies[0]] = '{"decision":[]}'
        report = score(cases, preds)
        self.assertEqual(report["invalid_schema"], 1)
        self.assertEqual(report["invalid_json"], 0)
        self.assertIsNone(score(cases, {})["wrong_applied_over_predicted_apply"])
        with self.assertRaises(ValueError):
            score(cases, {"unknown": "{}"})
        with self.assertRaises(ValueError):
            score(dict(list(cases.items())[1:]), {})

    def test_duplicate_ids(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as folder:
            path = Path(folder) / "p.jsonl"
            path.write_text('{"id":"one","raw":"{}"}\n' * 2, encoding="utf-8", newline="")
            with self.assertRaisesRegex(ValueError, "duplicate id"):
                read_records(path, predictions=True)
