"""Shared sampling, file formats and per-case scoring for the synthetic modality tests."""
import json
import random
from collections import defaultdict
from pathlib import Path

from orderpatch.core import score_one
from orderpatch.validate import validate_input
from scripts.score import DEFAULT_BENCH, accuracy, read_records


def sample_cases(n, bench=DEFAULT_BENCH, seed=11):
    groups = defaultdict(list)
    for row in read_records(bench).values():
        if row["split"] != "multi_turn" and row["input"]["pending"] is None:
            groups[row["language"], row["script"], row["output"]["decision"]].append(row)
    total = sum(map(len, groups.values()))
    if not len(groups) <= n <= total:
        raise ValueError(f"need {len(groups)} to {total} cases for stratification")
    # One per observed cell, then fill the largest shortfall from proportional allocation.
    quota = dict.fromkeys(sorted(groups), 1)
    for _ in range(n - len(groups)):
        k = max((k for k in quota if quota[k] < len(groups[k])),
                key=lambda k: n * len(groups[k]) - total * quota[k])
        quota[k] += 1
    rng = random.Random(seed)
    rows = [r for k, count in quota.items() for r in rng.sample(groups[k], count)]
    rng.shuffle(rows)
    return rows


def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")


def report(path, data):
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    path.write_text(text + "\n", encoding="utf-8", newline="")
    print(text, flush=True)


def exact(rows, path):
    # Individual cases may include partial counterfactual groups. No group accuracy here.
    preds = read_records(Path(path), predictions=True)
    if set(preds) != {r["id"] for r in rows} or len(rows) != len(preds) or not rows:
        raise ValueError("expected exactly one prediction per selected ID")
    grades, by_language, by_source = [], defaultdict(list), defaultdict(list)
    for row in rows:
        validate_input(row["input"])
        grade = score_one(row, preds[row["id"]])
        grades.append(grade)
        by_language[row["language"]].append(grade["correct"])
        by_source[row.get("source", "bench")].append(grade["correct"])
    return dict(overall=accuracy([g["correct"] for g in grades]),
                by_language={k: accuracy(v) for k, v in sorted(by_language.items())},
                by_source={k: accuracy(v) for k, v in sorted(by_source.items())},
                invalid=sum(not g["valid"] for g in grades),
                wrong_applied=sum(g["wrong_applied"] for g in grades))
