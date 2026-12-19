"""Read-only replay of the two saved OrderBench v0 runs and six gold splits."""
from collections import Counter
import json
from pathlib import Path

from orderpatch import safety_v32, safety_v33
from orderpatch.core import parse_json, score_one
from scripts.check_safety_v3 import gold_replay
from scripts.score import DEFAULT_BENCH, read_records


def benchmark(guards=(("v3.2", safety_v32), ("v3.3", safety_v33))):
    cases = read_records(DEFAULT_BENCH)
    for run, directory in ((5, 5), (7, 8)):
        path = Path(f"runs/out_orderpatch-eval{directory}/op4b_run{run}.jsonl")
        preds = read_records(path, predictions=True)
        if len(cases) != 1500 or preds.keys() != cases.keys():
            raise ValueError(f"Incomplete replay for run {run}")
        raw = {k: score_one(c, preds[k]) for k, c in cases.items()}
        for label, guard in (("raw", None), *guards):
            stats, losses = Counter(), {}
            for k, case in cases.items():
                grade = raw[k]
                if guard and grade["valid"] and grade["pred_decision"] == "apply":
                    out = parse_json(preds[k])
                    checked = guard.postcheck(case["input"], out)
                    if checked != out:
                        if grade["correct"]:
                            losses[k] = guard.risk(case["input"], out)[0]
                        grade = score_one(case, json.dumps(checked, ensure_ascii=False))
                        if not grade["valid"]:
                            raise ValueError(f"Invalid clarification for {k}")
                stats["exact"] += grade["correct"]
                stats["wrong"] += grade["wrong_applied"]
                stats["applies"] += grade["valid"] and grade["pred_decision"] == "apply"
                stats["invalid"] += not grade["valid"]
            print(run, label, dict(stats), "correct held", len(losses), losses)


if __name__ == "__main__":
    benchmark()
    if sum(gold_replay(s, safety_v33) for s in [*(f"dev_v{i}" for i in range(3, 8)), "train_v7"]):
        raise SystemExit("Guard held a correct gold apply")
