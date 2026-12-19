"""Evaluation-only annotations from reading the run-1 union. Never imported by generation or safety."""
from collections import Counter
import json
from pathlib import Path
import re

from scripts.error_analysis import grade
from scripts.score import DEFAULT_BENCH, read_records
from orderpatch.core import score_one, parse_json
from orderpatch.safety import tokens

# Each case has one primary intervention. Secondary symptoms remain in error_analysis_run1.
CAUSES = {
    "ordinal dropped": "20 150 214 258 378 439 894 1039 1080 1087 1105 1176 1266 1346 748 1257 1010 1387 1333 200",
    "ordinal wrong": "203 224 248 494 520 1026 1058 1297 1394 927",
    "ordinal clarification": "73 240 401 616 791 902 978 1166",
    "carry amount/unit": "369 452 924 1051 1316 1320 615 934 656 1099 984 265 157 189 854 1086 1115",
    "decline": "376 466 488 532 592 652 1224 1309 1379 1435 926",
    "fractions": "187 402 421 424 539 643 703 808 947 1121 1363 1371 1296",
    "recognizer noise": "133 668 1186 1240 345 502 806 1201",
    "counts": "8 54 85 98 111 112 117 147 217 281 313 315 361 383 393 409 436 462 524 533 552 594 630 696 735 762 774 901 932 1023 1036 1057 1082 1089 1171 1204 1227 1249 1306 1317 1326 1348 1373 1378 1434 1475 25 936 564 851",
    "weak increment": "373 548 864 872 1425",
    "delta/total": "77 80 122 137 427 546 560 602 883 1169 1219 138 429 540 784 823 846 1162 499 1303",
    "list scope": "230 437 654 764 882 929 935 1006 1014 1053 1094 1195 1328 1428",
    "remove": "14 124 239 299 357 365 438 776 160 1187 82 260 417 267 390 780 1483 326 458 744 209",
    "repeat/cancel": "56 255 554 805 811 1287 1062 1093 1270 1330 1155 817 420 921 1410",
    "sold unit": "102 195 1438 179 181 237 274 327 349 406 415 889 1120 1353 1477 1469",
    "catalogue binding": "22 249 489 579 706 797 828 972 982 266 1419",
    "non-order": "87 144 229 428 589 699 765 843 878 887 1009 1103 1132 1145 1284 1339",
    "unresolved quantity": "173 447 1017 1119 1233 1280 1452 1453",
    "other blocker": "99 243 395 426 522 639 741 973",
}

# One annotation per active increment. Cases with several cues use one-based operation indices.
CUES = {
    "extra": "22.3 78 111 140 181 217 336 345 403 549.2 552 654 776 972 1094 1148 1220 1428 1435 1477 1489",
    "aur/और": "60 82.4 113 122 130 219 265 302 334 350 376 411 431 442 510 539 546 555 592 602 614 969 988 1014 1030 1097 1116 1137 1151 1195 1213 1285 1295 1317 1345 1419 1446",
    "jaasti": "77 138 499 1053 1328",
    "innu/ಇನ್ನೂ": "353 760 778 1134 1171 1270 1382",
    "hecchige": "270 797 819 909 1271",
    "innum/இன்னும்": "402 617 1048 1169 1257",
    "kooduthala": "50 474 1228",
    "ajun/अजून": "80 165 230 255 318 421 512 540 694 784 836 846 1260",
    "aanakhi/jaastiche": "382 448 730 798 1222 1244",
    "inko/ఇంకో": "61.2 117 137 266 393 823 886 914 1219",
    "adananga": "26 61.3 882 1366",
    "more/another": "119 359 626 689 690 1251 1304 1430",
    "add": "437 454 502 504 549.3 560 576 581 634 772 871 901 908 955 1006 1201 1239",
}


def review():
    cases = read_records(DEFAULT_BENCH)
    pred = read_records(Path("runs/kaggle_fast3/op4b_run1_fast.jsonl"), predictions=True)
    records = {k: score_one(c, pred[k]) for k, c in cases.items()}
    union = {k for k, r in records.items() if r["wrong_applied"] or
             (r["gold_decision"] == "apply" and not r["correct"])}
    seen = set()
    for name, ids in CAUSES.items():
        keys = [f"OB{int(n):04}" for n in ids.split()]
        assert len(keys) == len(set(keys)) and not seen.intersection(keys)
        seen.update(keys)
        print(name, len(keys), sum(records[k]["wrong_applied"] for k in keys),
              sum(records[k]["gold_decision"] == "apply" for k in keys), *keys[:3])
    assert seen == union, seen ^ union
    weak = set(re.findall(r"OB(\d{4})\.(\d+)", Path("docs/REVIEW_ASTRA_5.md").read_text(encoding="utf-8")))
    assert len(weak) == 36
    counts = Counter()
    turns, confusions, amounts, schema = Counter(), Counter(), Counter(), Counter()
    swaps = set()
    reverse, fresh = [], []
    for key, case in cases.items():
        inp, ops = case["input"], case["output"]["operations"]
        g = grade(case, pred[key])
        if inp["pending"]:
            turns[inp["pending"]["reason"], g.correct] += 1
        if (case["output"]["clarify"] or {}).get("reason") == "ambiguous_quantity":
            confusions[records[key]["pred_reason"] or g.pred, g.correct] += 1
        if g.gold == "apply" and g.pred == "invalid":
            schema[records[key]["error"].split()[0]] += 1
        if not ops:
            continue
        active = {x["sku"] for x in inp["previous" if ops[0]["op"] == "repeat_previous" else "current"]}
        predicted = parse_json(pred[key])["operations"] if g.pred == "apply" else []
        for j, op in enumerate(ops, 1):
            if "qty" not in op:
                continue
            for x in predicted:
                if ("wrong qty" in g.errors and "qty" in x and x["sku"] == op["sku"]
                        and x["qty"] != op["qty"]):
                    amounts[op["qty"], x["qty"]] += 1
            changed = any(x.get("sku") == op["sku"] and "qty" in x and x["op"] != op["op"] for x in predicted)
            if op["sku"] not in active or op["op"] != "add":
                if changed and "wrong op (add vs set)" in g.errors:
                    (reverse if op["sku"] in active else fresh).append((key, j))
                continue
            n = str(int(key[2:]))
            if (key[2:], str(j)) in weak:
                cue = "weak"
                if not g.correct:
                    print("weak miss", key, j, changed, g.errors)
            else:
                cue, = [k for k, ids in CUES.items() if {n, f"{n}.{j}"} & set(ids.split())]
            counts[cue, "total"] += 1
            if changed:
                swaps.add(key)
                counts[cue, "set"] += 1
    for cue in [*CUES, "weak"]:
        print(cue, counts[cue, "total"], counts[cue, "set"])
    print("swaps", len(swaps), reverse, fresh)
    print(turns, confusions, schema, "wrong amounts", amounts.total(), amounts.most_common(5))
    assert sum(n for (_, label), n in counts.items() if label == "total") == 192
    for version in (2, 3):
        freq, ops = Counter(), Counter()
        for row in read_records(Path(f"data/train_v{version}.jsonl")).values():
            inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
            edits = json.loads(row["completion"])["operations"]
            ops.update(x.get("qty", x["op"]) for x in edits)
            if (inp["pending"] or {}).get("reason") == "ambiguous_product" and len(edits) > 1:
                ops["choice plus edit"] += 1
            for msg in (inp["message"], (inp["pending"] or {}).get("message", "")):
                freq.update(set(tokens(msg)))
        print(version, {k: ops[k] for k in (3, 4, 6, 7, 8, 9, 10, 12, "remove", "choice plus edit")})
        print(version, {w: freq[w] for w in "jaasti ಜಾಸ್ತಿ ajun inko innu innum aath moonu naalku ombattu elu nau saat aaru pannendu".split()})


if __name__ == "__main__":
    review()
