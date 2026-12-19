"""Offline paired analysis on OrderBench v0 only. No generation or runtime imports this ledger."""
from collections import Counter
from pathlib import Path
import re

from orderpatch import safety, safety_v1
from orderpatch.core import parse_json, score_one
from scripts.review_run1 import CAUSES as OLD, CUES
from scripts.score import DEFAULT_BENCH, read_records
from scripts.check_safety import compare, dev


# Primary intervention after reading each union member. Use a new label when the error changed.
CAUSES = {
    "ordinal dropped": "200 1266",
    "ordinal wrong": "150 248 439 748 978 984 1058 1087 1176 1257 1333 1346 1387 1394",
    "ordinal clarification": "73 401 902 1166",
    "carry amount/unit": "203 224 452 663 934 1010 1216",
    "decline": "1224 1435 1493",
    "fractions": "187 421 424 643 808 947 1004 1121 1169 1363 1371",
    "recognizer noise": "133 345 806 817 989 1201 1240 1247",
    "counts": "8 28 111 117 119 313 409 429 436 540 552 744 776 846 1249 1419 1462",
    "weak increment": "373 548 811 816 872 1425",
    "delta/total": "80 101 136 137 286 326 393 427 546 676 694 731 760 823 883 1170 1219",
    "list scope": "107 230 437 504 654 730 734 764 798 871 882 909 929 935 1006 1014 1053 1094 1114 1195 1222 1328 1428",
    "remove": "22 82 267 299 357 390 417 458 464 605 684 706 780 949 1162 1187 1236 1483",
    "repeat/cancel": "468 1062 1066 1171 1270 1330 1406 1446",
    "sold unit": "70 102 181 237 274 349 415 527 982 1120",
    "catalogue binding": "112 249 418 784 828 842 864 972 1338 1477",
    "non-order": "87 144 229 589 699 765 887 1077 1103 1284",
    "unresolved quantity": "447 1119 1233 1452 1453",
    "other blocker": "99 163 426 741 895 1312 1467 1472",
}
PATHS = ("kaggle_fast3/op4b_run1_fast", "out_orderpatch-eval2/op4b_run2")


def ledger(causes, records):
    labels = {}
    for name, ids in causes.items():
        for n in ids.split():
            key = f"OB{int(n):04}"
            assert key not in labels
            labels[key] = name
    union = {k for k, r in records.items() if r["wrong_applied"] or
             (r["gold_decision"] == "apply" and not r["correct"])}
    assert labels.keys() == union, labels.keys() ^ union
    return labels


def diagnostics(cases, preds, records):
    weak = set(re.findall(r"OB(\d{4})\.(\d+)", Path("docs/REVIEW_ASTRA_5.md").read_text(encoding="utf-8")))
    turns, swaps, errors, wrong_qty = Counter(), Counter(), Counter(), Counter()
    for key, case in cases.items():
        inp, ops, row = case["input"], case["output"]["operations"], records[key]
        if inp["pending"]:
            turns[inp["pending"]["reason"], row["correct"]] += 1
        if not row["valid"]:
            errors[row["gold_decision"], row["error"].split()[0]] += 1
        if not ops:
            continue
        live = {x["sku"] for x in inp["previous" if ops[0]["op"] == "repeat_previous" else "current"]}
        guess = parse_json(preds[key])["operations"] if row["valid"] and row["pred_decision"] == "apply" else []
        for j, op in enumerate(ops, 1):
            if "qty" not in op:
                continue
            same = [x for x in guess if "qty" in x and x["sku"] == op["sku"]]
            for x in same:
                if not row["correct"] and x["qty"] != op["qty"]:
                    wrong_qty[op["qty"], x["qty"]] += 1
            if op["sku"] not in live or op["op"] != "add":
                continue
            n = str(int(key[2:]))
            if (key[2:], str(j)) in weak:
                cue = "weak"
                if not row["correct"]:
                    print("Weak miss", key, j)
            else:
                cue, = [k for k, ids in CUES.items() if {n, f"{n}.{j}"} & set(ids.split())]
            swaps[cue, "total"] += 1
            swaps[cue, "set"] += any(x["op"] == "set" for x in same)
    print(turns, errors, wrong_qty.total(), wrong_qty.most_common(5))
    print({cue: (swaps[cue, "set"], swaps[cue, "total"]) for cue in [*CUES, "weak"]})


def review():
    cases = read_records(DEFAULT_BENCH)
    predictions = [read_records(Path(f"runs/{stem}.jsonl"), predictions=True) for stem in PATHS]
    assert all(p.keys() == cases.keys() for p in predictions)
    a, b = [{k: score_one(c, p[k]) for k, c in cases.items()} for p in predictions]
    old, new = ledger(OLD, a), ledger(CAUSES, b)
    print("strict paired", Counter((r["gold_decision"], a[k]["correct"], r["correct"]) for k, r in b.items()))
    print("union", len(old), len(new), len(old.keys() & new.keys()))
    print("cause, old, now, wrong writes, missed applies, old now exact, new regressions")
    for name in CAUSES:
        keys = [k for k in new if new[k] == name]
        prior = [k for k in old if old[k] == name]
        print(name, len(prior), len(keys), sum(b[k]["wrong_applied"] for k in keys),
              sum(b[k]["gold_decision"] == "apply" for k in keys),
              sum(b[k]["correct"] for k in prior), sum(a[k]["correct"] for k in keys))
    for p, rows in zip(predictions, (a, b)):
        diagnostics(cases, p, rows)
    for guard in (safety_v1, safety):
        print(guard.__name__)
        for version in (2, 3, 4):
            rate = dev(f"dev_v{version}", guard)
            if guard is safety and version in (2, 3):
                assert rate < .01
        for p in predictions:
            compare(cases, p, guard)


if __name__ == "__main__":
    review()
