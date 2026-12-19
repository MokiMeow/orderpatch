"""Self-consistency over sampled answers, checked by the executor (and optionally the safety guard).

Input: prediction files whose lines have "raw" (greedy) and "samples" (list). For each case, every candidate is
parsed and executed against the request; invalid ones drop out. Candidates are grouped by what they would DO
(decision, final draft, clarify reason and candidates), and the most common outcome wins; ties go to the greedy
answer's group. Optional --min-agree: if the winner has fewer votes than this, answer with a clarification instead
(abstain), which trades accuracy for fewer wrong orders.

python -B scripts/vote.py --bench bench/orderbench_v0.jsonl --pred a.jsonl [b.jsonl] --out voted.jsonl
"""
import argparse
import json
from collections import Counter

from orderpatch.core import InvalidOutput, execute, parse_json


def outcome(inp, raw):
    try:
        out = parse_json(raw)
        res = execute(inp, out)
    except InvalidOutput:
        return None, None
    key = (res.decision, json.dumps(res.final, sort_keys=True) if res.decision == "apply" else None,
           res.clarify_reason, tuple(sorted(res.candidates or ())) if res.candidates is not None else None)
    return key, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", required=True)
    ap.add_argument("--pred", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-agree", type=int, default=0)
    a = ap.parse_args()
    cases = {json.loads(l)["id"]: json.loads(l) for l in open(a.bench, encoding="utf-8")}
    preds = {}
    for p in a.pred:
        for l in open(p, encoding="utf-8"):
            r = json.loads(l)
            preds[r["id"]] = r
    assert preds.keys() == cases.keys(), "prediction ids must match the bench"
    stats = Counter()
    with open(a.out, "w", encoding="utf-8", newline="") as g:
        for cid, case in cases.items():
            r = preds[cid]
            cands = [r["raw"], *r.get("samples", [])]
            groups, first = Counter(), {}
            greedy_key = None
            for i, raw in enumerate(cands):
                key, _ = outcome(case["input"], raw)
                if key is None:
                    continue
                if i == 0:
                    greedy_key = key
                groups[key] += 1
                first.setdefault(key, raw)
            if not groups:
                chosen = r["raw"]
                stats["all_invalid"] += 1
            else:
                top = max(groups.values())
                winners = [k for k, v in groups.items() if v == top]
                key = greedy_key if greedy_key in winners else winners[0]
                chosen = first[key]
                stats["changed" if key != greedy_key else "kept"] += 1
                if a.min_agree and top < a.min_agree and key[0] == "apply":
                    chosen = json.dumps({"decision": "clarify", "operations": [], "clarify": {
                        "reason": "ambiguous_quantity", "candidates": [], "question": "Please confirm the order."},
                        "reject": None})
                    stats["abstained"] += 1
            g.write(json.dumps({"id": cid, "raw": chosen}, ensure_ascii=False) + "\n")
    print(dict(stats))


if __name__ == "__main__":
    main()
