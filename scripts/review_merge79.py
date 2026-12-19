"""Strict error counts on the frozen v0 bench and its 7+9 predictions only."""
from collections import Counter
import json
from pathlib import Path

from orderpatch.core import parse_json, score_one
from orderpatch.safety import postcheck
from scripts.error_analysis import grade, group_roles, summary
from scripts.score import read_records


def main():
    cases = read_records(Path("bench/orderbench_v0.jsonl"))
    raw = read_records(Path("runs/out_orderpatch-eval12/op4b_merge79.jsonl"), predictions=True)
    groups, partial = group_roles(cases)
    assert len(cases) == 1500 and raw.keys() == cases.keys()
    assert len(groups) == 80 and not partial
    for guarded in (False, True):
        grades, errors, reasons, invalid = {}, Counter(), Counter(), Counter()
        hits, totals = Counter(), Counter()
        for key, case in cases.items():
            answer = raw[key]
            g = grade(case, answer)
            if guarded and g.pred == "apply":
                answer = json.dumps(postcheck(case["input"], parse_json(answer)), ensure_ascii=False)
                g = grade(case, answer)
            grades[key] = g
            reason = (case["output"]["clarify"] or {}).get("reason")
            for label in (case["split"], case["language"], reason or g.gold):
                totals[label] += 1
                hits[label] += g.correct
            if g.correct:
                continue
            errors[g.gold, g.pred, g.errors] += 1
            if g.pred == "invalid":
                invalid[score_one(case, answer)["error"].split()[0]] += 1
            if reason:
                reasons[reason, score_one(case, answer)["pred_reason"] or g.pred] += 1
            if g.pred == "apply" and (guarded or "wrong op (add vs set)" in g.errors):
                print(key, case["input"]["message"], case["output"]["operations"],
                      parse_json(answer)["operations"])
        failed = Counter(role for roles in groups.values() for k, role in roles.items()
                         if not grades[k].correct)
        print("guarded" if guarded else "raw", summary(grades, groups))
        print("misses", errors, invalid, reasons, "failed members", failed)
        print({k: (hits[k], totals[k]) for k in totals})


if __name__ == "__main__":
    main()
