"""Replay the Task 19 review offline. The ID annotations are for evaluation only."""
import json
from collections import Counter
from pathlib import Path

from orderpatch import safety, safety_v2
from orderpatch.core import InvalidOutput, parse_json, score_one
from scripts.error_analysis import grade, group_roles, repair, summary, table
from scripts.score import DEFAULT_BENCH, read_records

ROOT = Path(__file__).resolve().parents[1]
RUNS = {
    1: "kaggle_fast3/op4b_run1_fast",
    2: "out_orderpatch-eval2/op4b_run2",
    5: "out_orderpatch-eval5/op4b_run5",
}

# One primary intervention per run 5 miss after inspecting inputs and both edits.
# Assign pending turns first, even for an invalid unit or an extra line.
CAUSES = {
    "Reply": {
        "Choice": "150 200 224 240 401 439 927 978 984 1010 1039 1080 1166 1266",
        "Declined edit": "319 376 466 500 532 567 926 1379 1435",
        "Carried amount or unit": "157 452 615 656 745 1086 1087 1115 1274",
        "New blocker": "115 145 211 859 1193",
        "New total": "1493",
    },
    "Reject": {
        "Greeting": "144 229 589 699 887 1284",
        "Enquiry": "87 135 878 1009",
        "Complaint": "95 467 600 765 1103 1145 1279 1339",
        "Rule override": "331 1077",
    },
    "Amount unclear": {
        "Price or count": "10 17 155 234 241 329 508 711 795 837 961 1017 1025 1119 1300",
        "Range": "1452",
    },
    "Unit": {
        "Conversion absent": "41 99 280 347 351 395 426 677 895 973 1031 1136 1199 1255 1292 1312",
        "Unit unknown": "109 163 352 531 1357 1472",
        "Supported unit": "102 249 349 415 527 774 1120 1244",
    },
    "Product": {
        "Variant or alias": "44 75 266 418 797 828 842 992 1338 1353",
        "Tie membership": "154 176 263 293 515",
        "Tie missed": "478 639 741 881 1081",
        "Absent product": "243 287 413 451 606",
    },
    "List": {
        "Grouped instructions": "107 230 654 734 764 882 929 935 1014 1053 1094 1114 1328 1428",
        "Cross-line copy": "357",
    },
    "History": {
        "Repeat with changes": "22 207 429 554 706 805 811 817 1093 1287 1431",
        "Cancel became repeat": "1062 1330",
    },
    "Remove": {
        "Removal omitted or rewritten": "82 267 326 390 458 684 744 776 780 784 949 1236 1483",
    },
    "Edit": {
        "Increment or total": "80 136 199 373 409 420 427 546 602 676 760 872 922 1371 1425",
        "Correction treated as unclear": "393 1170",
    },
    "Count": {
        "Fraction": "187 424 808 1121",
        "Number or binding": "28 111 112 217 237 313 436 540 552 610 846 864 1162 1249",
    },
    "Noise": {
        "Spoken number": "133 278 502 668 1186 1240",
        "Broken name or unit": "806 989 1246 1247",
    },
}


def annotations(grades):
    labels = {}
    for family, causes in CAUSES.items():
        for cause, numbers in causes.items():
            for number in numbers.split():
                key = f"OB{int(number):04}"
                assert key not in labels, key
                labels[key] = family, cause
    misses = {k for k, g in grades.items() if not g.correct}
    assert labels.keys() == misses, labels.keys() ^ misses
    return labels


def checked(case, raw, guard):
    try:
        return grade(case, json.dumps(guard.postcheck(case["input"], parse_json(raw))))
    except InvalidOutput:
        return grade(case, raw)


def training_counts(version):
    counts = Counter()
    with (ROOT / "data" / f"train_v{version}.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            inp = json.loads(item["prompt"].split("\n\nINPUT:\n", 1)[1])
            pending = inp["pending"]
            if pending and "message" not in pending:
                counts[pending["reason"]] += 1
            if json.loads(item["completion"])["decision"] == "reject":
                counts["reject"] += 1
                counts["short reject"] += len(inp["message"].split()) <= 3
    print("Training", version, counts)


def review():
    cases = read_records(DEFAULT_BENCH)
    groups, partial = group_roles(cases)
    assert len(cases) == 1500 and len(groups) == 80 and not partial
    base = read_records(ROOT / "runs/kaggle_fast3/qwen4b_base_fast.jsonl", predictions=True)
    assert base.keys() == cases.keys()
    for name, preds in (("Base", base), ("Repaired base", {k: repair(v) for k, v in base.items()})):
        print(name, summary({k: grade(c, preds[k]) for k, c in cases.items()}, groups))
    runs = {}
    guards = {}
    for number, stem in RUNS.items():
        raw = read_records(ROOT / "runs" / (stem + ".jsonl"), predictions=True)
        assert raw.keys() == cases.keys()
        runs[number] = {k: grade(c, raw[k]) for k, c in cases.items()}
        print(stem, summary(runs[number], groups))
        if number == 5:
            print("Invalid", Counter(score_one(cases[k], raw[k])["error"].split()[0]
                                     for k, g in runs[number].items() if g.pred == "invalid"))
        if number in (2, 5):
            for version, module in ((2, safety_v2), (3, safety)):
                result = {k: checked(c, raw[k], module) for k, c in cases.items()}
                print("Guard", version, summary(result, groups))
                guards[number, version] = result

    first, old, new = runs[1], runs[2], runs[5]
    labels = annotations(new)
    print("Exact by run", Counter((first[k].correct, old[k].correct, new[k].correct) for k in cases))
    print("Groups", Counter((all(old[k].correct for k in group), all(new[k].correct for k in group))
                            for group in groups.values()))
    short = [k for k, c in cases.items() if new[k].gold == "reject" and len(c["input"]["message"].split()) <= 3]
    print("Short rejects", len(short), "misses", sum(k in labels for k in short))
    for version in (3, 5):
        training_counts(version)
    guard = guards[5, 3]
    print("Changed exact", [(k, guard[k].correct) for k in cases if new[k].correct != guard[k].correct])
    print("Wrong after guard", [k for k, g in guard.items() if g.pred == "apply" and not g.correct])
    for name, grades, other in [("Run 2", old, new), ("Run 5", new, old)]:
        print(name, Counter(err for g in grades.values() for err in g.errors))
        print("Other run exact", Counter(err for k, g in grades.items() if other[k].correct for err in g.errors))
        print("Wrong applies by decision", Counter(g.gold for g in grades.values()
                                                   if g.pred == "apply" and not g.correct))

    def row(name, keys):
        m = [k for k in keys if k in labels]
        gained = sum(not old[k].correct and new[k].correct for k in keys)
        lost = sum(old[k].correct for k in m)
        wrong = sum(new[k].pred == "apply" for k in m)
        counts = Counter(labels[k][0] for k in m)
        return [name, len(keys), len(m), gained, lost, gained - lost, wrong,
                *(counts[f] for f in CAUSES)]

    lines = []
    forecast = []
    for field in ("language", "industry", "split", "decision", "clarify", "pending"):
        def value(c):
            if field == "decision":
                return c["output"]["decision"]
            if field in ("clarify", "pending"):
                obj = c["output"] if field == "clarify" else c["input"]
                return (obj[field] or {}).get("reason")
            return c[field]

        values = {k: value(c) for k, c in cases.items()}
        rows = [row(v, [k for k in cases if values[k] == v]) for v in sorted(set(values.values()) - {None})]
        if field == "split":
            # Scenario only. Repeat the last proportional reduction in misses per split.
            for name, _, missed, _, _, net, *_ in rows:
                forecast.append(missed * net / (missed + net))
                print(name, "projected net", round(forecast[-1], 3))
        table(lines, [field, "N", "Miss", "Gain", "Loss", "Net", "Wrong", *CAUSES], rows)
    print("Projected cases", sum(forecast), "floor negative changes at zero", sum(max(x, 0) for x in forecast))
    print("\n".join(lines))
    for family in CAUSES:
        keys = [k for k in labels if labels[k][0] == family]
        print(family, len(keys), "regressed", sum(old[k].correct for k in keys),
              "missed all three", sum(not first[k].correct and not old[k].correct for k in keys),
              "held-out language", sum(cases[k]["split"] == "unseen_language" for k in keys),
              "wrong", sum(new[k].pred == "apply" for k in keys),
              "through guard", sum(guard[k].pred == "apply" for k in keys))
        for cause in CAUSES[family]:
            ids = [k for k in keys if old[k].correct and labels[k][1] == cause]
            if ids:
                print(" ", cause, *ids)

    assert len(labels) == 215 and row("all", cases)[3:5] == [101, 74]
    assert {k for k in labels if labels[k][0] == "Reply"} == {
        k for k in labels if cases[k]["input"]["pending"]
    }
    assert sum(g.pred == "apply" and not g.correct for g in guard.values()) == 15


if __name__ == "__main__":
    review()
