"""Score raw and guard-checked predictions on any bench file. Writes the guarded predictions next to the input.
python -B scripts/guard_eval.py --bench bench/fresh_v0.jsonl --pred runs/x.jsonl"""
import argparse
import json
from collections import Counter
from pathlib import Path

from orderpatch.core import InvalidOutput, parse_json, score_one
from orderpatch.safety import postcheck, risk

ap = argparse.ArgumentParser()
ap.add_argument("--bench", required=True)
ap.add_argument("--pred", nargs="+", required=True)
a = ap.parse_args()
cases = {json.loads(l)["id"]: json.loads(l) for l in open(a.bench, encoding="utf-8")}


def stats(preds):
    recs = [score_one(cases[k], preds[k]) for k in cases]
    n = len(recs)
    applies = sum(r["valid"] and r["pred_decision"] == "apply" for r in recs)
    wrong = sum(r["wrong_applied"] for r in recs)
    groups = {}
    for k, r in zip(cases, recs):
        g = cases[k].get("group")
        if g:
            groups.setdefault(g, []).append(r["correct"])
    return (f"exact {sum(r['correct'] for r in recs)}/{n} ({100*sum(r['correct'] for r in recs)/n:.1f}%)  "
            f"groups {sum(all(v) for v in groups.values())}/{len(groups)}  invalid {sum(not r['valid'] for r in recs)}  "
            f"wrong applied {wrong}/{n} ({100*wrong/n:.2f}%)  wrong/valid applies {wrong}/{applies}")


for path in a.pred:
    preds = {json.loads(l)["id"]: json.loads(l)["raw"] for l in open(path, encoding="utf-8")}
    assert preds.keys() == cases.keys(), path
    guarded, held = dict(preds), Counter()
    for k, case in cases.items():
        try:
            out = parse_json(preds[k])
            res = postcheck(case["input"], out)
        except InvalidOutput:
            continue
        if res != out:
            before = score_one(case, preds[k])["correct"]
            guarded[k] = json.dumps(res, ensure_ascii=False)
            held[risk(case["input"], out)[0], "lost" if before else "saved"] += 1
    out_path = Path(path).with_name(Path(path).stem + "_guarded.jsonl")
    with open(out_path, "w", encoding="utf-8", newline="") as g:
        for k in cases:
            g.write(json.dumps({"id": k, "raw": guarded[k]}, ensure_ascii=False) + "\n")
    print("==", path)
    print("  raw     ", stats(preds))
    print("  guarded ", stats(guarded))
    print("  held    ", dict(held))
