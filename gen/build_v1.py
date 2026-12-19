"""Quota-driven builder with dev split and dedup against the frozen benchmark.

python -B gen/build_v1.py --n 8000 --dev 500 --seed 11 --out data/train_v1.jsonl --dev-out data/dev_v1.jsonl
python -B gen/build_v1.py --v2 --n 12000 --dev 750 --seed 11 --out data/train_v2.jsonl --dev-out data/dev_v2.jsonl
Every row: validate_input (strict v0.2 except explicit legacy turns) + core.execute on the gold.
Dev rows come from separate shops and seeds (no shared business or counterfactual group with train).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from orderpatch.core import execute  # noqa: E402
from orderpatch.validate import validate_input  # noqa: E402
from gen import build_train as B  # noqa: E402
from gen import scenarios_v1 as S  # noqa: E402
from gen.balance import Plan  # noqa: E402
from orderpatch.prompt import PROMPT_VERSION, build_prompt  # noqa: E402
from gen.pools import TRAIN_INDUSTRIES, TRAIN_LANGS  # noqa: E402


def norm(msg: str) -> str:
    msg = unicodedata.normalize("NFKC", msg).casefold()
    # Python's \w discards Indic vowel signs and viramas.
    text = "".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " " for c in msg)
    return " ".join(text.split())


def duplicate_check(banned):
    # Retain the old word boundaries as a second, conservative leakage screen.
    unicode_match = _token_check(banned)
    legacy_match = _token_check(re.sub(r"[^\w\s]", " ", m) for m in banned)
    return lambda m: unicode_match(m) or legacy_match(re.sub(r"[^\w\s]", " ", m))


def _token_check(banned):
    """Index by token count. Jaccard cannot exceed the smaller/larger size ratio."""
    by_size = {}
    for msg in banned:
        words = frozenset(msg.split())
        by_size.setdefault(len(words), set()).add(words)
    # At Jaccard >= .90 at most floor(n/10) query words may be missing.
    # One of the rarest floor(n/10)+1 must occur, even for long orders.
    index = {}
    for size, sets in by_size.items():
        if size >= 9:
            for other in sets:
                for word in other:
                    index.setdefault(word, []).append(other)

    def duplicate(msg):
        words = frozenset(msg.split())
        n = len(words)
        if words in by_size.get(n, ()):
            return True
        if n < 9:
            return False
        for word in sorted(words, key=lambda w: len(index.get(w, ())))[:n // 10 + 1]:
            for other in index.get(word, ()):
                if 19 * len(words & other) >= 9 * (n + len(other)):
                    return True
        return False

    return duplicate


def bench_messages(path="bench/orderbench_v0.jsonl"):
    out = set()
    with open(path, encoding="utf-8", newline="") as f:
        for line in f:
            r = json.loads(line)
            out.add(norm(r["input"]["message"]))
            if r["input"].get("pending"):
                out.add(norm(r["input"]["pending"].get("question", "")))
                out.add(norm(r["input"]["pending"].get("message", "")))
    return out


def messages(inp):
    yield norm(inp["message"])
    if inp["pending"]:
        p = inp["pending"]
        yield norm(p["message"] if "message" in p else p["question"])


def split_messages(rows):
    return {m for row in rows for m in messages(json.loads(row["prompt"].split("INPUT:\n", 1)[1]))}


def previous_split(name):
    """Keep both dev sets usable for comparing runs. Never rewrite the run-1 files."""
    with open(f"data/{name}_v1.jsonl", encoding="utf-8", newline="") as stream:
        return split_messages(map(json.loads, stream))


def gen_rows(n, seed, banned, tag, *, v2=False):
    rng = random.Random(seed)
    plan = Plan(n) if v2 else None
    duplicate = duplicate_check(banned)
    target = {k: round(n * share) for k, (_, share) in S.QUOTAS.items()}
    target["counterfactual"] -= target["counterfactual"] % 5
    target["apply"] += n - sum(target.values())
    have = {k: 0 for k in target}
    rows, stats, tries, dropped_dup = [], {}, 0, 0
    while sum(have.values()) < n and tries < n * 40:
        tries += 1
        options = {}
        if plan:
            cat, options = plan.request(rng)
        else:
            need = [k for k in target if have[k] < target[k]]
            cat = rng.choice(need)
        fn = S.QUOTAS[cat][0]
        ind = rng.choice(TRAIN_INDUSTRIES)
        lang = rng.choice(TRAIN_LANGS)
        biz = S.make_shop(rng, ind, lang)
        if len(biz["catalogue"]) < 8:
            continue
        if plan:
            S.add_short_names(biz, rng, lang)
        r = fn(biz, rng, lang, **options)
        if not r:
            continue
        items = r if isinstance(r, list) else [(r[0], r[1], r[2], biz)]
        if not plan and have[cat] + len(items) > target[cat] and cat == "counterfactual":
            continue
        gid = f"{tag}g{tries}" if isinstance(r, list) else None
        built = []
        ok = True
        for st, msg, out, b in items:
            inp = B.build_input(b, st, msg)
            if plan and not S.valid_wording(inp, lang):
                ok = False
                break
            if any(duplicate(m) for m in messages(inp)):
                dropped_dup += 1
                ok = False
                break
            try:
                validate_input(inp, require_pending_message=not st.get("legacy"))
                res = execute(inp, out)
            except Exception:
                ok = False
                break
            if res.decision == "apply":
                before = {x["sku"]: float(x["qty"]) for x in inp["current"]}
                if res.final == before:
                    ok = False
                    break
            built.append((inp, out))
        if not ok or (plan and not plan.accept(cat, built)):
            continue
        for inp, out in built:
            reason = (out.get("clarify") or {}).get("reason")
            key = (cat, out["decision"], reason, "pending" if inp["pending"] else "-",
                   "hist" if (inp["current"] or inp["previous"]) else "nohist")
            stats[key] = stats.get(key, 0) + 1
            row = {"prompt": build_prompt(inp), "completion": json.dumps(out, ensure_ascii=False, separators=(",", ":")),
                   "category": cat, "industry": ind, "lang": lang, "group": gid, "prompt_version": PROMPT_VERSION}
            row["id"] = hashlib.sha1((tag + row["prompt"] + row["completion"]).encode()).hexdigest()[:12]
            rows.append(row)
        have[cat] += len(built)
    if len(rows) != n:
        raise RuntimeError(f"short {tag} build: {have}, remaining {vars(plan) if plan else target}")
    rng.shuffle(rows)
    return rows, stats, dropped_dup, have, target if not plan else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int)
    ap.add_argument("--dev", type=int)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--v2", action="store_true", help="balance reasons and message lengths")
    ap.add_argument("--out")
    ap.add_argument("--dev-out")
    a = ap.parse_args()
    if a.n is None:
        a.n = 12000 if a.v2 else 8000
    if a.dev is None:
        a.dev = 750 if a.v2 else 500
    if a.n < 1 or a.dev < 0:
        ap.error("--n must be positive and --dev nonnegative")
    version = "v2" if a.v2 else "v1"
    a.out = a.out or f"data/train_{version}.jsonl"
    a.dev_out = a.dev_out or f"data/dev_{version}.jsonl"
    banned = bench_messages()
    train_banned = banned | previous_split("dev") if a.v2 else banned
    train, stats, dup, have, _ = gen_rows(a.n, a.seed, train_banned, "t", v2=a.v2)
    seen = split_messages(train)
    if a.v2:
        seen.update(previous_split("train"))
    dev, dstats, ddup, _, _ = gen_rows(a.dev, a.seed + 1000, banned | seen, "d", v2=a.v2)
    os.makedirs("data", exist_ok=True)
    for path, rows in ((a.out, train), (a.dev_out, dev)):
        with open(path, "w", encoding="utf-8", newline="") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"train {len(train)} ({have}), dropped dup {dup}")
    print(f"dev {len(dev)}, dropped dup {ddup}")
    dec = {}
    for k, v in stats.items():
        dec[k[1]] = dec.get(k[1], 0) + v
    print("decisions:", dec)
    for k, v in sorted(stats.items(), key=lambda x: -x[1])[:40]:
        print(f"  {v:5d}  {k}")


if __name__ == "__main__":
    main()
