"""Offline Task 18 replay. Use only saved gold splits and OrderBench v0 run 2."""
from collections import Counter
import json
from pathlib import Path

from orderpatch import safety_v1, safety_v2, safety_v3
from orderpatch.core import parse_json, score_one
from scripts.score import DEFAULT_BENCH, read_records


def gold_replay(split, guard):
    held = Counter()
    applies = large = large_held = 0
    with Path(f"data/{split}.jsonl").open(encoding="utf-8", newline="") as stream:
        for line in stream:
            row = json.loads(line)
            out = parse_json(row["completion"])
            if out["decision"] != "apply":
                continue
            inp = parse_json(row["prompt"].split("INPUT:\n", 1)[1])
            applies += 1
            big = any(op.get("qty", 0) > 100 for op in out["operations"])
            large += big
            if guard.postcheck(inp, out) != out:
                held[guard.risk(inp, out)[0]] += 1
                large_held += big
    print(split, guard.__name__, f"held {held.total()}/{applies}, above 100 {large_held}/{large}", dict(held))
    return held.total()


def benchmark(run=2, guards=(("v1", safety_v1), ("v2", safety_v2), ("v3", safety_v3))):
    cases = read_records(DEFAULT_BENCH)
    predictions = read_records(Path(f"runs/out_orderpatch-eval{run}/op4b_run{run}.jsonl"), predictions=True)
    if cases.keys() != predictions.keys():
        raise ValueError(f"Run {run} prediction IDs differ from OrderBench v0")
    raw = {k: score_one(case, predictions[k]) for k, case in cases.items()}
    for name, guard in (("raw", None), *guards):
        held = Counter()
        stats = Counter()
        for key, case in cases.items():
            grade = raw[key]
            if guard and grade["valid"] and grade["pred_decision"] == "apply":
                inp = case["input"]
                out = parse_json(predictions[key])
                result = guard.postcheck(inp, out)
                if result != out:
                    code = guard.risk(inp, out)[0]
                    held[code, "lost" if grade["correct"] else "blocked"] += 1
                    grade = score_one(case, json.dumps(result, ensure_ascii=False))
                    if not grade["valid"]:
                        raise ValueError("Guard returned an invalid clarification")
                    stats["new_exact"] += grade["correct"]
            stats["exact"] += grade["correct"]
            stats["wrong"] += grade["wrong_applied"]
            stats["invalid"] += not grade["valid"]
            stats["apply"] += grade["pred_decision"] == "apply"
        print(name, len(cases), dict(stats), dict(sorted(held.items())))


if __name__ == "__main__":
    losses = 0
    for split in ("dev_v3", "dev_v4", "dev_v5", "train_v5"):
        gold_replay(split, safety_v2)
        held = gold_replay(split, safety_v3)
        if split.startswith("dev"):
            losses += held
    benchmark()
    if losses:
        raise SystemExit("v3 held a correct dev apply")
