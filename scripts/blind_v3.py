"""Prepare a blind packet from new training rows only. No model calls or scoring."""
from collections import Counter, defaultdict
import json
import random

from gen.build_v3 import read, save
from orderpatch.core import execute
from orderpatch.validate import validate_input

QUOTAS = {"counterfactual": 8, "multiturn": 80, "apply": 80, "clarify": 60, "reject": 20}


def export(version=3, stratify=None):
    old = {row["id"] for row in read(f"train_v{version-1}")}
    rng = random.Random(4100 + version)
    buckets = defaultdict(lambda: defaultdict(list))
    groups = defaultdict(list)
    for row in read(f"train_v{version}"):
        if row["id"] in old:
            continue
        if row["group"]:
            groups[row["group"]].append(row)
            continue
        inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
        out = json.loads(row["completion"])
        reason = (out["clarify"] or inp["pending"] or {}).get("reason")
        variant = reason or (out["operations"][0]["op"] if out["operations"] else None)
        if stratify:
            variant = stratify(row, variant)
        buckets[row["category"]][row["lang"], variant].append(row)
    batch = []
    for group in rng.sample(sorted(groups), QUOTAS["counterfactual"]):
        assert len(groups[group]) == 5
        batch.extend(groups[group])
    for category, cells in buckets.items():
        for rows in cells.values():
            rng.shuffle(rows)
        need = QUOTAS[category]
        while need:
            keys = [k for k, rows in cells.items() if rows]
            assert keys
            rng.shuffle(keys)
            for k in keys[:need]:
                batch.append(cells[k].pop())
                need -= 1
    rng.shuffle(batch)
    key = []
    for j, row in enumerate(batch):
        inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
        out = json.loads(row["completion"])
        validate_input(inp)
        execute(inp, out)
        indic = any("\u0900" <= c <= "\u0cff" for c in inp["message"])
        roman = any(c.isascii() and c.isalpha() for c in inp["message"])
        key.append(dict(id=f"BX{j:03}", split=row["category"], group=row["group"],
                        industry=row["industry"], language=row["lang"],
                        script=("mixed" if roman else "native") if indic else "roman",
                        needs_human_review=False, input=inp, output=out, source_id=row["id"]))
    assert len(key) == len({x["source_id"] for x in key}) == 280
    packet = [{"id": row["id"], "input": row["input"]} for row in key]
    save(f"blind{version}_key", key)
    save(f"blind{version}_inputs", packet)
    assert read(f"blind{version}_inputs") == packet and read(f"blind{version}_key") == key
    print(Counter(x["split"] for x in key), Counter(x["language"] for x in key))


if __name__ == "__main__":
    export()
