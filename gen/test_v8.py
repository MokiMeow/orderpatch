"""Small synthetic regression checks for v8. No benchmark files."""
from copy import deepcopy
import json
import random
from unittest import TestCase

from gen import lists_v8, noise_v8
from gen.balance import bucket
from orderpatch.prompt import build_prompt
from scripts.audit_v8 import bindings, pairs


class V8Tests(TestCase):
    def test_opposites_survive_shuffle_and_detect_bad_binding(self):
        rows = lists_v8.reserve("test", 8025, set(), 72, 8)
        random.Random(12).shuffle(rows)
        pairs(rows, 72, {}, {})
        row = next(r for r in rows if r.get("error_class") == "binding")
        bad = deepcopy(row)
        out = json.loads(bad["completion"])
        out["operations"][0]["qty"] += 1
        bad["completion"] = json.dumps(out)
        with self.assertRaises(AssertionError):
            bindings(bad, {}, {})

    def test_compact_preserves_line_evidence(self):
        rows = lists_v8.reserve("test", 800, set(), 0, 120)
        joined, bare = {}, {}
        for i, row in enumerate(rows):
            inp = noise_v8.unpack(row)
            msg, tags = noise_v8.compact(inp, row["lang"], random.Random(i))
            bindings(dict(row, prompt=build_prompt(dict(inp, message=msg))), bare, joined)
            self.assertNotIn("dhai", msg.split())
        self.assertTrue(joined and bare)

    def test_no_repeat_note_with_edits_or_without_history(self):
        row = dict(lang="mixed", category="apply")
        repeat = dict(op="repeat_previous")
        edit = dict(op="remove", sku="A")
        for previous, ops in [([], [repeat]), ([edit], [repeat, edit]), ([edit], [repeat])]:
            inp = dict(message="last wala order repeat karo", pending=None, previous=previous)
            options = noise_v8.candidates(row, inp, dict(operations=ops), random.Random(9), False)
            self.assertEqual(any("same as last time" in text for text, _ in options),
                             bool(previous) and ops == [repeat])

    def test_seeded_selection_and_exclusions(self):
        rows = []
        for i in range(100):
            inp = dict(message=f"hello sir please send item {i}", pending=None, previous=[], current=[])
            rows.append(dict(id=str(i), lang="en", group=None, category="reject", prompt=build_prompt(inp),
                             completion=json.dumps(dict(operations=[]))))
        rows[0]["group"] = "five"
        rows[1]["contrast"] = "bare"
        rows[2]["pair"] = "p"
        clean = deepcopy(rows)
        first = noise_v8.augment(rows, 10, set())
        self.assertEqual(rows, clean)
        self.assertEqual(first, noise_v8.augment(rows, 10, set()))
        self.assertNotEqual(first, noise_v8.augment(rows, 11, set()))
        self.assertEqual(first[:3], rows[:3])
        self.assertEqual(sum("voice" in r.get("noise", []) for r in first), 5)
        self.assertEqual(sum("noise" in r for r in first), 25)
        for old, new in zip(rows, first):
            a, b = map(noise_v8.unpack, (old, new))
            self.assertEqual(bucket(a.pop("message")), bucket(b.pop("message")))
            self.assertEqual(a, b)
            self.assertEqual(old["completion"], new["completion"])
