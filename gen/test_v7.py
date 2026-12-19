"""Small checks for family quotas and the exact Jaccard threshold."""
from collections import Counter
import random
from unittest import TestCase

from gen import build_v7 as v7
from scripts.audit_v7 import families


class ContrastTests(TestCase):
    def test_reserve(self):
        old = v7.builder.Plan
        with v7.v6.counts(v7.v5.Sampler()), v7.reserve(750, 8, 8023, "test", set()) as rows:
            families(rows, {}, set(), 8)
            plan = v7.builder.Plan(750 - len(rows))
            counts = Counter(r["category"] for r in rows)
            self.assertEqual(counts["clarify"], 40)
            self.assertEqual(sum(plan.left["apply"]) + counts["apply"], 458)
            self.assertEqual(plan.groups, 15)
            self.assertEqual(plan.pending, 112)
        self.assertIs(v7.builder.Plan, old)

    def test_index_matches_exhaustive(self):
        rng = random.Random(723)
        vocab = list(map(str, range(90)))
        for n in (8, 9, 10, 19, 20, 23, 29, 30):
            samples = [rng.sample(vocab, n) for _ in range(15)]
            match = v7.builder._token_check(" ".join(s) for s in samples)
            for words in samples:
                for delta in range(5):
                    for query in (words[delta:], words + vocab[:delta], words[delta:] + vocab[:delta]):
                        expected = any(10 * len(set(query) & set(s)) >= 9 * len(set(query) | set(s))
                                       for s in samples)
                        self.assertEqual(match(" ".join(query)), expected)
