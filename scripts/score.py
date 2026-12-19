"""Score raw OrderPatch outputs by ID, with the executor as the only grade source."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from orderpatch.core import CLARIFY_REASONS, parse_json, score_one
from orderpatch.validate import validate_input

DEFAULT_BENCH = ROOT / "bench" / "orderbench_v0.jsonl"


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key in JSONL record")
    return obj


def read_records(path, *, predictions=False):
    records = {}
    with path.open(encoding="utf-8-sig") as stream:
        for i, line in enumerate(stream, 1):
            try:
                row = json.loads(line, object_pairs_hook=unique_fields)
                if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
                    raise ValueError("expected an object with a nonempty string id")
                key = row["id"]
                if key in records:
                    raise ValueError(f"duplicate id {key!r}")
                if predictions and not isinstance(row.get("raw"), str):
                    raise ValueError("raw must be a string")
                records[key] = row["raw"] if predictions else row
            except (ValueError, RecursionError) as exc:
                raise ValueError(f"{path} line {i}: {exc}") from exc
    return records


def ratio(num, den):
    return num / den if den else None


def accuracy(grades):
    n = len(grades)
    correct = sum(grades)
    return dict(n=n, correct=correct, accuracy=ratio(correct, n))


def counts(hits, predicted, gold):
    return dict(true_positive=hits, predicted=predicted, gold=gold,
                precision=ratio(hits, predicted), recall=ratio(hits, gold))


def edit_counts(operations):
    """Count line writes and whole-order operations separately, ignoring units and order."""
    return Counter(("line", op["sku"]) if "sku" in op else ("order", op["op"])
                   for op in operations)


def group_size_for(stem):
    # Only the two older sets have known fixed group sizes. For the independent
    # confirmation set use the membership in the complete, frozen file.
    return {"fresh_v0": 3, "fresh_v1": None}.get(stem, 5)


def score(cases, predictions, *, group_size=5):
    if not cases:
        raise ValueError("empty benchmark")
    unknown = predictions.keys() - cases.keys()
    if unknown:
        raise ValueError(f"{len(unknown)} unknown prediction ids, including {min(unknown)!r}")
    dimensions = {field: defaultdict(list) for field in ("split", "industry", "language", "gold_decision")}
    groups = defaultdict(list)
    exact, gold, predicted, hits, reasons = [], Counter(), Counter(), Counter(), Counter()
    applied = wrong = invalid_json = schema = missing = unnecessary = 0
    for key, case in cases.items():
        validate_input(case["input"])
        rec = score_one(case, predictions.get(key, ""))
        correct = rec["correct"]
        exact.append(correct)
        for field, buckets in dimensions.items():
            buckets[rec[field] if field == "gold_decision" else case[field]].append(correct)
        group = case.get("group")
        if case["split"] == "counterfactual":
            if not group:
                raise ValueError(f"no counterfactual group for {key}")
            groups[group].append(correct)
        elif group is not None:
            raise ValueError(f"unexpected group on {key}")
        if key not in predictions:
            missing += 1
        elif rec["invalid_json"]:
            invalid_json += 1
        elif not rec["valid"]:
            schema += 1
        applied += rec["pred_decision"] == "apply"
        wrong += rec["wrong_applied"]
        if correct and rec["pred_decision"] == "apply":
            writes = edit_counts(parse_json(predictions[key])["operations"])
            unnecessary += bool(writes - edit_counts(case["output"]["operations"]))
        target = (case["output"]["clarify"] or {}).get("reason")
        guess = rec["pred_reason"]
        if target:
            gold[target] += 1
        if guess:
            predicted[guess] += 1
            reasons[guess] += guess == target
            hits[guess] += correct

    for group, members in groups.items():
        if group_size is not None and len(members) != group_size:
            raise ValueError(f"group {group} has {len(members)} members, expected {group_size}")
    n = len(cases)
    submitted = n - missing
    invalid = invalid_json + schema
    correct_applies = applied - wrong
    report = dict(overall=accuracy(exact),
                  counterfactual_groups=accuracy([all(v) for v in groups.values()]),
                  submitted=submitted, coverage=submitted / n, valid_coverage=(submitted - invalid) / n,
                  invalid=invalid, invalid_rate=invalid / n, invalid_over_submitted=ratio(invalid, submitted),
                  predicted_apply=applied, apply_coverage=applied / n, wrong_applied=wrong,
                  wrong_applied_rate=wrong / n, wrong_applied_over_predicted_apply=ratio(wrong, applied),
                  correct_applies=correct_applies, unnecessary_edits=unnecessary,
                  unnecessary_edit_rate=ratio(unnecessary, correct_applies),
                  invalid_json=invalid_json, invalid_json_rate=invalid_json / n,
                  invalid_schema=schema, invalid_schema_rate=schema / n, missing=missing,
                  clarify=counts(sum(hits.values()), sum(predicted.values()), sum(gold.values())),
                  clarify_by_reason={}, reason_only={})
    for reason in sorted(CLARIFY_REASONS):
        report["clarify_by_reason"][reason] = counts(hits[reason], predicted[reason], gold[reason])
        report["reason_only"][reason] = counts(reasons[reason], predicted[reason], gold[reason])
    for field, buckets in dimensions.items():
        report["by_" + field] = {k: accuracy(v) for k, v in sorted(buckets.items())}
    return report


def pct(value):
    return "n/a" if value is None else f"{value:.2%}"


def print_report(report):
    print(f"{'Exact match':29} {'Correct':>8} {'Total':>8} {'Accuracy':>10}")

    def row(label, stats):
        print(f"{label:29} {stats['correct']:8} {stats['n']:8} {pct(stats['accuracy']):>10}")

    row("Overall", report["overall"])
    row("Counterfactual groups", report["counterfactual_groups"])
    for field in ("gold_decision", "split", "industry", "language"):
        print(f"\nBy {field}")
        for name, stats in report["by_" + field].items():
            row(name, stats)
    print(f"\n{'Clarify (exact candidates)':29} {'Hits':>5} {'Pred':>5} {'Gold':>5} {'Precision':>10} {'Recall':>9}")
    for reason, stats in {"All": report["clarify"], **report["clarify_by_reason"]}.items():
        print(f"{reason:29} {stats['true_positive']:5} {stats['predicted']:5} {stats['gold']:5} "
              f"{pct(stats['precision']):>10} {pct(stats['recall']):>9}")
    n = report["overall"]["n"]
    print(f"\nPrediction coverage          {report['submitted']}/{n}  {pct(report['coverage'])}")
    print(f"Valid prediction coverage    {report['submitted'] - report['invalid']}/{n}  {pct(report['valid_coverage'])}")
    print(f"Valid apply coverage         {report['predicted_apply']}/{n}  {pct(report['apply_coverage'])}")
    print(f"Invalid / all                {report['invalid']}/{n}  {pct(report['invalid_rate'])}")
    print(f"Invalid / submitted          {report['invalid']}/{report['submitted']}  "
          f"{pct(report['invalid_over_submitted'])}")
    print(f"Unneeded edits / exact apply {report['unnecessary_edits']}/{report['correct_applies']}  "
          f"{pct(report['unnecessary_edit_rate'])}")
    print(f"Wrong applied / all          {report['wrong_applied']}/{n}  {pct(report['wrong_applied_rate'])}")
    print(f"Wrong applied / valid apply  {report['wrong_applied']}/{report['predicted_apply']}  "
          f"{pct(report['wrong_applied_over_predicted_apply'])}")
    for key in ("invalid_json", "invalid_schema"):
        print(f"{key:28} {report[key]}/{n}  {pct(report[key + '_rate'])}")
    print(f"Missing predictions          {report['missing']}/{n}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH)
    parser.add_argument("--group-size", type=int, help="members per counterfactual group (v0: 5, fresh v0: 3)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pred", type=Path, help="JSONL with id and raw string fields")
    mode.add_argument("--self-test", action="store_true", help="score serialized gold outputs")
    parser.add_argument("--report", "--out", type=Path, help="destination for the JSON report")
    args = parser.parse_args()
    dest = args.report or Path("self_test_report.json" if args.self_test else "score_report.json")
    try:
        for source in (args.bench, args.pred):
            if source and (source.resolve() == dest.resolve() or dest.exists() and dest.samefile(source)):
                raise ValueError("report path would overwrite an input")
        cases = read_records(args.bench)
        if args.self_test:
            predictions = {k: json.dumps(v["output"], ensure_ascii=False, allow_nan=False)
                           for k, v in cases.items()}
        else:
            predictions = read_records(args.pred, predictions=True)
        group_size = args.group_size if args.group_size is not None else group_size_for(args.bench.stem)
        if group_size is None and len(cases) != 300:
            raise ValueError("expected the complete 300-case confirmation set")
        report = score(cases, predictions, group_size=group_size)
        report["self_test"] = args.self_test
        if args.self_test:
            groups = report["counterfactual_groups"]
            if report["overall"]["accuracy"] != 1 or groups["correct"] != groups["n"]:
                raise AssertionError("gold predictions did not score 100%")
        with dest.open("w", encoding="utf-8", newline="") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
        print_report(report)
        print(f"\nJSON report written to {dest}")
    except (KeyError, ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
