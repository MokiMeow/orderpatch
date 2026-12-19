"""Offline Task 26 replay on saved gold applies and OrderBench v0 runs 5 and 7."""
from collections import Counter
import json
from pathlib import Path

from orderpatch import safety, safety_v33
from orderpatch.numerals import tokens
from scripts.check_safety_v3 import gold_replay
from scripts.check_safety_v33 import benchmark

SPLITS = ("train_v8", *(f"dev_v{i}" for i in range(3, 9)))


def coverage():
    forms, tags = set(), Counter()
    for split in SPLITS:
        with Path(f"data/{split}.jsonl").open(encoding="utf-8", newline="") as stream:
            for line in stream:
                row = json.loads(line)
                inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
                forms.update(inp["unit_aliases"])
                forms.update(code for item in inp["catalogue"] for code in item["units"])
                out = json.loads(row["completion"])
                if split == "train_v8" and out["decision"] == "apply":
                    noise = row.get("noise", [])
                    tags.update(noise)
                    tags["edited"] += bool(noise)
                    tags["long"] += sum("sku" in op for op in out["operations"]) >= 4
                    if "joined" in noise and not safety_v33.risk(inp, out):
                        raise ValueError(f"Expected a v3.3 hold on joined row {row['id']}")
    print("Training apply coverage", dict(tags))
    for form in sorted(forms):
        units = {" ".join(tokens(form)): "TEST"}
        for number in ("2", "1.5", "1/2"):
            if safety.measure_tokens(number + form, units) != tokens(number + " " + form):
                raise ValueError(f"Failed to split {number}{form}")
    print(len(forms), "distinct aliases and codes passed for integers, decimals and halves")


if __name__ == "__main__":
    coverage()
    losses = 0
    for split in (*SPLITS, "pair_dev_v8"):
        gold_replay(split, safety_v33)
        losses += gold_replay(split, safety)
    benchmark((("v3.3", safety_v33), ("v3.4", safety)))
    if losses:
        raise SystemExit("v3.4 held a correct gold apply")
