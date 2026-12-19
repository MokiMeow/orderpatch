"""Small v9 checks with generated shops only."""
from collections import Counter
from copy import deepcopy
import json
from unittest import TestCase

from gen.balance import Plan
from gen.focus_v9 import NEW, reserve
from gen.noise_v8 import unpack
from orderpatch.prompt import build_prompt
from scripts.audit_v9 import focus


class FocusTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = Plan(750)
        cls.rows = reserve(cls.plan, "ninedev", 192, set())

    def test_plan_and_scripts(self):
        bare = {}
        focus(self.rows, bare, "dev")
        self.assertTrue(bare)
        self.assertEqual(Counter(r["lang"] for r in self.rows), dict.fromkeys(NEW, 15))
        self.assertEqual(sum(map(sum, self.plan.left.values())) + self.plan.rejects, 750 - len(self.rows))
        self.assertEqual(self.plan.pending, 112 - 16)
        self.assertEqual(self.rows, reserve(Plan(750), "ninedev", 192, set()))

    def test_audit_detects_wrong_label(self):
        for role in ("first", "tie", "absent", "add", "set", "bare"):
            with self.subTest(role=role):
                rows = deepcopy(self.rows)
                row = next(r for r in rows if r["variant"] == role)
                out = json.loads(row["completion"])
                if role == "first":
                    op = out["operations"][0]
                    op["sku"], = set(unpack(row)["pending"]["candidates"]) - {op["sku"]}
                elif role in ("tie", "absent"):
                    out["clarify"]["candidates"] = [unpack(row)["catalogue"][0]["sku"]]
                elif role == "bare":
                    out["operations"][0]["qty"] += 1
                else:
                    out["operations"][0]["op"] = "add" if role == "set" else "set"
                row["completion"] = json.dumps(out, ensure_ascii=False)
                with self.assertRaises(AssertionError):
                    focus(rows, {}, "dev")

    def test_audit_detects_swapped_display(self):
        rows = deepcopy(self.rows)
        first = next(r for r in rows if r["variant"] == "first")
        shop = unpack(first)["business"]
        for row in rows:
            inp = unpack(row)
            if inp["business"] != shop:
                continue
            pending = inp["pending"]
            names = {p["sku"]: p["name"] for p in inp["catalogue"]}
            a, b = (names[k] for k in pending["candidates"])
            pending["question"] = pending["question"].replace(a, "@").replace(b, a).replace("@", b)
            row["prompt"] = build_prompt(inp)
        with self.assertRaises(AssertionError):
            focus(rows, {}, "dev")
