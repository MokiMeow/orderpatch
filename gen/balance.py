"""V2 quotas. Count words in the final customer turn, after noise and inflection."""
from collections import Counter

from gen.scenarios_v1 import REASONS


def bucket(message):
    n = len(message.split())
    return sum(n > limit for limit in (3, 6, 10, 15, 20))


def split(n, weights):
    """Round by cumulative share so the parts sum to n, including on small draws."""
    total = 0
    for weight in weights:
        yield round(n * (total + weight) / 100) - round(n * total / 100)
        total += weight
    assert total == 100


class Plan:
    """Reserve whole groups and pending turns first. Fill remaining cells with direct requests."""

    def __init__(self, n):
        clarify, apply, reject = split(n, [28, 61, 11])
        # Keep product ties common as in v0, with more unit and quantity problems than v0.
        counts = dict(zip(REASONS, split(clarify, [26, 20, 17, 19, 18]), strict=True))
        self.left = {reason: list(split(count, [6, 23, 22, 13, 10, 26]))
                     for reason, count in dict(counts, apply=apply).items()}
        self.rejects = reject
        self.short_direct = {key: (v[0] + 1) // 2 for key, v in self.left.items() if key != "apply"}
        self.groups = n // 50
        self.pending = round(n * .15)

    def request(self, rng):
        if self.groups:
            return "counterfactual", {"balanced": True}
        if self.pending:
            return "multiturn", {}
        need = {k: sum(v) for k, v in self.left.items()}
        need["reject"] = self.rejects
        key = rng.choices(list(need), list(need.values()))[0]
        if key == "reject":
            return key, {}
        size = rng.choices(range(6), self.left[key])[0]
        if key == "apply":
            return key, {"size": size}
        return "clarify", {"reason": key, "size": size}

    def accept(self, category, built):
        """Debit only after validation and split checks. A sibling group is indivisible."""
        cells = Counter()
        rejects = 0
        for inp, out in built:
            if out["decision"] == "reject":
                rejects += 1
            else:
                key = out["clarify"]["reason"] if out["clarify"] else "apply"
                cells[key, bucket(inp["message"])] += 1
        if rejects > self.rejects:
            return False
        for (key, b), count in cells.items():
            # Leave room for terse direct orders, even when pending replies are very short.
            reserve = self.short_direct.get(key, 0) if not b and category != "clarify" else 0
            if self.left[key][b] < count + reserve:
                return False
        for (key, b), count in cells.items():
            self.left[key][b] -= count
        self.rejects -= rejects
        self.groups -= category == "counterfactual"
        self.pending -= category == "multiturn"
        return True
