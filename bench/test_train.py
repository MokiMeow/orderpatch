"""Check training generation separately from the frozen benchmark."""
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gen import build_train
from gen.pools import LABELS
from orderpatch.core import execute
from orderpatch.validate import validate_input


class TrainingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = []
        with TemporaryDirectory(dir=Path(__file__).parent) as folder:
            dest = Path(folder) / "generated.jsonl"
            args = ["build_train.py", "--out", str(dest), "--n", "600", "--seed", "7"]
            with patch("sys.argv", args), redirect_stdout(StringIO()):
                build_train.main()
            with dest.open(encoding="utf-8") as stream:
                for line in stream:
                    row = json.loads(line)
                    inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
                    cls.rows.append((row, inp, json.loads(row["completion"])))

    def test_business_and_gold(self):
        self.assertEqual(len(self.rows), 600)
        saw_bottle = saw_fraction = False
        for row, inp, out in self.rows:
            validate_input(inp, require_pending_message=True)
            result = execute(inp, out)
            if result.decision == "apply":
                self.assertNotEqual(result.final, {x["sku"]: x["qty"] for x in inp["current"]})
            for item in inp["catalogue"]:
                units = item["units"]
                self.assertTrue(set(units) <= set(inp["unit_aliases"].values()))
                if item["name"].endswith("900ml") and "BTL" in units:
                    self.assertEqual(units["BTL"], 0.9)
                    saw_bottle = True
                qty = result.final.get(item["sku"], 0)
                if item["base_unit"] in {"PCS", "PAC", "SET", "BTL"}:
                    self.assertEqual(qty % 1, 0)
                elif qty % 1:
                    saw_fraction = True
        self.assertTrue(saw_bottle and saw_fraction)

    def test_questions(self):
        scripts = {"hi_native": "[\u0900-\u097f]", "kn_native": "[\u0c80-\u0cff]",
                   "ta_native": "[\u0b80-\u0bff]"}
        for row, inp, out in self.rows:
            for clarification in (out["clarify"], inp["pending"]):
                if clarification:
                    self.assertTrue(clarification["question"].endswith("?"))
                    if row["lang"] in scripts:
                        self.assertRegex(clarification["question"], scripts[row["lang"]])

    def test_groups_from_visible_catalogues(self):
        groups = defaultdict(list)
        for row, inp, out in self.rows:
            if row["group"]:
                groups[row["group"]].append((inp, out))
        self.assertTrue(groups)
        for group in groups.values():
            self.assertEqual(len({inp["message"] for inp, _ in group}), 1)
            self.assertEqual(len({len(inp["catalogue"]) for inp, _ in group}), 1)
            message = group[0][0]["message"]
            alias, = [a for a in LABELS if a in message]
            factors, seen, decisions = set(), set(), Counter()
            for inp, out in group:
                items = inp["catalogue"]
                skus = {item["sku"] for item in items}
                self.assertTrue(skus.isdisjoint(seen))
                seen.update(skus)
                matches = [item for item in items if alias in item["aliases"]]
                if out["decision"] == "apply":
                    decisions["apply"] += 1
                    op, = out["operations"]
                    item, = matches
                    self.assertEqual(item["sku"], op["sku"])
                    factors.add(item["units"][op["unit"]])
                else:
                    c = out["clarify"]
                    decisions[c["reason"]] += 1
                    self.assertEqual(c["candidates"], sorted(item["sku"] for item in matches))
                    if c["reason"] == "missing_unit_conversion":
                        unit = group[0][1]["operations"][0]["unit"]
                        self.assertNotIn(unit, matches[0]["units"])
            self.assertEqual(len(factors), 2)
            self.assertEqual(decisions, {"apply": 2, "ambiguous_product": 1,
                                         "missing_unit_conversion": 1, "not_in_catalogue": 1})
