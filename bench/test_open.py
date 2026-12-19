"""Offline checks for the frozen public split and, when available, its inputs."""
import hashlib
import itertools
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import open_build as ob
from orderpatch.core import execute
from orderpatch.validate import validate_input

SHA256 = "4cd1986d65687440f0a55414598dec473e16ad4586a200bc0e9d8ff968f0691b"
COUNTS = {ob.DHAI: 198, ob.ADITYA: 195, ob.KV: 48}


class TestOpen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ob.DEST.read_bytes()
        cls.rows = [json.loads(line) for line in cls.data.decode("utf-8").splitlines()]

    def test_frozen_hash(self):
        self.assertTrue(self.data.endswith(b"\n"))
        self.assertNotIn(b"\r", self.data)
        self.assertEqual(hashlib.sha256(self.data).hexdigest(), SHA256)
        self.assertEqual(ob.CHECKSUM.read_text(encoding="ascii"), f"{SHA256}  {ob.DEST.name}\n")

    def test_format_and_execution(self):
        self.assertEqual(Counter(r["source"] for r in self.rows), COUNTS)
        self.assertEqual(len({r["id"] for r in self.rows}), len(self.rows))
        self.assertEqual(Counter(r["output"]["decision"] for r in self.rows),
                         {"apply": 342, "clarify": 70, "reject": 29})
        for r in self.rows:
            with self.subTest(uid=r["id"]):
                self.assertTrue(r["id"].startswith(r["source"] + ":"))
                self.assertEqual(r["license"], ob.SOURCES[r["source"]])
                self.assertEqual(r["split"], "open_v1")
                self.assertIsNone(r["group"])
                self.assertIs(r["needs_human_review"], True)
                self.assertIn(r["script"], ("native", "roman", "mixed"))
                self.assertIn(r["language"], ("english", "hindi", "code_mixed"))
                inp, gold = r["input"], r["output"]
                self.assertEqual(r["industry"], "grocery")
                self.assertEqual(inp["business"]["industry"], r["industry"])
                self.assertEqual((inp["current"], inp["previous"], inp["pending"]), ([], [], None))
                validate_input(inp, require_pending_message=True)
                result = execute(inp, gold)
                self.assertEqual(result.decision, gold["decision"])
                self.assertTrue(r["off_codes"])
                self.assertIn("ODbL", r["catalogue_source"])
                self.assertLessEqual(set(r["off_codes"]), {s["sku"] for s in inp["catalogue"]})
                if result.decision == "clarify":
                    self.assertEqual(result.clarify_reason, "ambiguous_quantity")
                    self.assertEqual(len(result.candidates), 1)
                    self.assertEqual(gold["operations"], [])

    def test_deduplication(self):
        messages = [r["input"]["message"] for r in self.rows]
        self.assertEqual(len(set(messages)), len(messages))
        signatures = list(map(ob.fingerprint, messages))
        self.assertFalse(any(ob.similar(x, y) for x, y in itertools.combinations(signatures, 2)))
        self.assertTrue(ob.similar(ob.fingerprint("Bhaiya, 1 kg atta!"), ob.fingerprint("1 kg ATTA")))
        self.assertTrue(ob.similar(ob.fingerprint("please send two packets of sugar tomorrow"),
                                   ob.fingerprint("please send two packets of sugr tomorrow")))


@unittest.skipUnless((ob.ROOT / "external/dhai/messages.jsonl").is_file(), "source snapshots absent")
class TestConversion(unittest.TestCase):
    def test_rebuild(self):
        rows, drops = ob.build()
        self.assertEqual(ob.serialize(rows), ob.DEST.read_bytes())
        ids = {r["id"] for r in rows}
        self.assertFalse(ids.intersection(drops))
        self.assertEqual(len(ids) + len(drops), 880)
        self.assertEqual(Counter(r["id"].split(":")[1].split("-")[0] for r in rows
                                 if r["source"] == ob.DHAI),
                         {"same_style": 66, "new_items": 66, "new_phrasing": 66})
        self.assertEqual(sum("INR" in reason for reason in drops.values()), 99)
        self.assertEqual(sum("labelled kg" in reason for reason in drops.values()), 29)
        self.assertEqual(sum("near duplicate" in reason for reason in drops.values()), 6)

    def test_source_fidelity(self):
        original = {src + ":" + r["id"]: r for src in ob.SOURCES
                    for r in ob.records(src + "/messages.jsonl")}
        products = {p["code"]: p for p in ob.records("openfoodfacts_in/products.jsonl")}
        codes = {"kg": "KGS", "g": "GMS", "ml": "MLT", "l": "LTR", "litre": "LTR",
                 "dozen": "DOZ", "piece": "PCS", "pcs": "PCS", "pack": "PAC",
                 "packet": "PAC", "bottle": "BTL"}
        for line in ob.DEST.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            src = original[row["id"]]
            with self.subTest(uid=row["id"]):
                self.assertEqual(src["message"], row["input"]["message"])
                gold = src["gold"]
                items = gold if src["src"] == ob.KV else gold["items"]
                cat = {s["sku"]: s for s in row["input"]["catalogue"]}
                self.assertIn(len(cat) - len(items), range(6, 13))
                for key, code in row["off_codes"].items():
                    p = products[code]
                    self.assertIn(p["quantity"], cat[key]["name"])
                    self.assertTrue(any(b.strip().casefold() in cat[key]["name"].casefold()
                                        for b in p["brands"].split(",") if b.strip()))
                targets = []
                for item in items:
                    if "sku_id" in item:
                        self.assertIn(item["name"], cat[item["sku_id"]]["aliases"])
                        targets.append(item["sku_id"])
                    else:
                        alias = item["item"].replace("_", " ")
                        matches = [k for k, v in cat.items() if alias in v["aliases"]]
                        self.assertEqual(len(matches), 1)
                        targets.append(matches[0])
                out = row["output"]
                if not items:
                    self.assertEqual(out["decision"], "reject")
                elif isinstance(gold, dict) and gold.get("needs_clarification"):
                    first = next(j for j, item in enumerate(items) if item["qty"] is None)
                    self.assertEqual(out["clarify"]["candidates"], [targets[first]])
                else:
                    self.assertEqual(out["operations"], [
                        dict(op="add", sku=key, qty=item["qty"], unit=codes[item["unit"]])
                        for key, item in zip(targets, items)])
                    result = execute(row["input"], out)
                    for key, item in zip(targets, items):
                        factor = {"dozen": 12, "g": .001, "ml": .001}.get(item["unit"], 1)
                        self.assertAlmostEqual(result.final[key], item["qty"] * factor)


if __name__ == "__main__":
    unittest.main()
