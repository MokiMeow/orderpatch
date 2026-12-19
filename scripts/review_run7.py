"""Strict, paired OrderBench v0 regressions and guard replay for runs 5 and 7."""
from collections import Counter
import json
from pathlib import Path

from orderpatch import safety, safety_v31
from orderpatch.core import parse_json, score_one
from scripts.check_safety_v3 import gold_replay
from scripts.error_analysis import grade, group_roles
from scripts.score import DEFAULT_BENCH, read_records


def compare(cases, groups, a, b):
    before = {k: grade(c, a[k]) for k, c in cases.items()}
    after = {k: grade(c, b[k]) for k, c in cases.items()}
    lost = [k for k in cases if before[k].correct and not after[k].correct]
    print("Lost", len(lost), "gained", sum(not before[k].correct and after[k].correct for k in cases))
    errors, qty, invalid, changes = Counter(), Counter(), Counter(), Counter()
    for k in lost:
        case, g = cases[k], after[k]
        out = case["output"]
        if "invalid JSON" in g.errors:
            continue
        got = parse_json(b[k])
        if out["clarify"]:
            changes[out["clarify"]["reason"], (got["clarify"] or {}).get("reason", got["decision"]), g.pred] += 1
        if g.gold != "apply" or got["decision"] != "apply":
            continue
        errors[g.errors] += 1
        if g.pred == "invalid":
            invalid[score_one(case, b[k])["error"].split()[0]] += 1
        elif "wrong qty" in g.errors:
            ops = {op["sku"]: op for op in got["operations"] if "qty" in op}
            for op in out["operations"]:
                if "qty" not in op or op["sku"] not in ops:
                    continue
                other = ops[op["sku"]]
                if op["qty"] != other["qty"]:
                    qty[bool(op["qty"] % 1), bool(other["qty"] % 1)] += 1
                    print(k, "qty", op["qty"], other["qty"], op["unit"], case["split"])
    print("Raw apply losses", errors.total(), errors, invalid, "fractional (want, got)", qty)
    print("Clarification changes", changes)
    flips, members, sole = Counter(), Counter(), Counter()
    for name, roles in groups.items():
        was, now = [[k for k in roles if not grades[k].correct] for grades in (before, after)]
        flips[not was, not now] += 1
        if not was and now:
            members.update(roles[k] for k in now)
            if len(now) == 1:
                sole[roles[now[0]]] += 1
            print(name, [(k, roles[k], after[k].errors) for k in now])
    print("Group transitions", flips, "lost members", members, "sole", sole)


def benchmark(run, cases, groups, predictions):
    raw = {k: score_one(c, predictions[k]) for k, c in cases.items()}
    for guard in (None, safety_v31, safety):
        stats, held, correct = Counter(), Counter(), set()
        for k, case in cases.items():
            result = raw[k]
            if guard and result["pred_decision"] == "apply":
                inp, out = case["input"], parse_json(predictions[k])
                guarded = guard.postcheck(inp, out)
                if guarded != out:
                    held[guard.risk(inp, out)[0], result["correct"]] += 1
                    stats["lost"] += result["correct"]
                    result = score_one(case, json.dumps(guarded, ensure_ascii=False))
                    assert result["valid"]
                    stats["recovered"] += result["correct"]
            if result["correct"]:
                correct.add(k)
            stats["applies"] += result["pred_decision"] == "apply"
            stats["wrong"] += result["wrong_applied"]
            stats["invalid"] += not result["valid"]
        stats["exact"] = len(correct)
        stats["groups"] = sum(roles.keys() <= correct for roles in groups.values())
        print(run, guard.__name__ if guard else "raw", dict(stats), dict(held))


def main():
    cases = read_records(DEFAULT_BENCH)
    groups, partial = group_roles(cases)
    assert len(cases) == 1500 and len(groups) == 80 and not partial
    sources = []
    for run, directory in ((5, 5), (7, 8)):
        path = Path(f"runs/out_orderpatch-eval{directory}/op4b_run{run}.jsonl")
        raw = read_records(path, predictions=True)
        assert cases.keys() == raw.keys()
        sources.append(raw)
        benchmark(run, cases, groups, raw)
    compare(cases, groups, *sources)
    if sum(gold_replay(split, safety) for split in [*(f"dev_v{n}" for n in range(3, 8)), "train_v7"]):
        raise SystemExit("v3.2 held a correct apply")


if __name__ == "__main__":
    main()
