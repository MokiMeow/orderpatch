"""Strict offline comparison. Retain raw invalid responses, never score repaired JSON."""
from collections import Counter
import json
from pathlib import Path

from orderpatch.core import InvalidOutput, parse_json, score_one
from orderpatch import safety
from scripts.score import read_records, score, DEFAULT_BENCH


def dev(split, guard=safety):
    held = Counter()
    applies = 0
    for key, row in read_records(Path(f"data/{split}.jsonl")).items():
        inp = parse_json(row["prompt"].split("INPUT:\n", 1)[1])
        gold = parse_json(row["completion"])
        applies += gold["decision"] == "apply"
        checked = guard.postcheck(inp, gold)
        if checked != gold:
            code = guard.risk(inp, gold)[0]
            held[code] += 1
            print(key, code, inp["message"].replace("\n", " / "))
    print(split, sum(held.values()), "/", applies, held)
    return sum(held.values()) / applies


def compare(cases, predictions, guard=safety):
    held = Counter()
    checked = predictions.copy()
    for key, case in cases.items():
        inp = case["input"]
        raw = predictions[key]
        try:
            out = parse_json(raw)
            result = guard.postcheck(inp, out)
        except InvalidOutput:
            continue
        if result != out:
            rec = score_one(case, raw)
            checked[key] = json.dumps(result, ensure_ascii=False)
            after = score_one(case, checked[key])
            assert after["valid"]
            held[guard.risk(inp, out)[0], "lost" if rec["correct"] else "saved"] += 1
    print(held)
    for name, rows in (("raw", predictions), ("guarded", checked)):
        report = score(cases, rows)
        print(name, {k: report[k] for k in ("overall", "counterfactual_groups", "invalid", "predicted_apply",
                                           "wrong_applied", "correct_applies", "clarify")})
    return checked


if __name__ == "__main__":
    if max(dev("dev_v2"), dev("dev_v3")) >= .01:
        raise SystemExit("Failed dev hold budget")
    cases = read_records(DEFAULT_BENCH)
    for stem in ("qwen4b_base", "op4b_run1"):
        preds = read_records(Path(f"runs/kaggle_fast3/{stem}_fast.jsonl"), predictions=True)
        assert cases.keys() == preds.keys()
        compare(cases, preds)
