"""Reproduce the v2 subset and v3 addition separately. Audit the actual shuffled export."""
from collections import Counter
from io import StringIO
import json
import random

from gen import build_v3 as v3, build_v1 as builder
from gen.balance import bucket
from gen.pools import TRAIN_INDUSTRIES, TRAIN_LANGS
from orderpatch.core import execute
from orderpatch.safety import postcheck
from scripts.audit_v1 import compare, read, replay, probe


def checks(rows):
    counts, coverage = Counter(), Counter()
    for row in rows:
        inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
        out = json.loads(row["completion"])
        result = execute(inp, out)
        if result.decision == "apply":
            assert result.final != {x["sku"]: x["qty"] for x in inp["current"]}
            for item in inp["catalogue"]:
                if item["base_unit"] in ("PCS", "SET", "PAC", "BTL"):
                    assert result.final.get(item["sku"], 0) % 1 == 0
        counts[result.clarify_reason or result.decision, bucket(inp["message"])] += 1
        lang = row["lang"]
        coverage[lang, row["industry"]] += 1
        pending = inp["pending"]
        if pending and pending["reason"] == "ambiguous_product" and lang in v3.PHRASES:
            for j, label in enumerate(v3.PHRASES[lang][6:8]):
                if inp["message"].startswith(label):
                    names = {p["sku"]: p["name"] for p in inp["catalogue"]}
                    shown = sorted(pending["candidates"], key=lambda sku: pending["question"].index(names[sku]))
                    if out["operations"]:
                        op = out["operations"][0]
                        assert op["sku"] == shown[j]
                        expected = "set" if any(x["sku"] == shown[j] for x in inp["current"]) else "add"
                        assert op["op"] == expected
                    else:
                        assert result.clarify_reason and result.clarify_reason != "ambiguous_product"
    expected = {(lang, ind) for lang in TRAIN_LANGS for ind in TRAIN_INDUSTRIES}
    # Later curricula check their extra language families separately.
    extra = {(r["lang"], r["industry"]) for r in rows if r.get("focus") and r["lang"] not in TRAIN_LANGS}
    assert set(coverage) == expected | extra
    print("Min per language and industry", min(coverage.values()), "buckets", counts)


def audit():
    train = v3.read("train_v3")
    old = v3.read("train_v2")
    noisy = replay("data/train_v2.jsonl", 12000, 11, builder.bench_messages() | builder.previous_split("dev"),
                   "t", v2=True)
    banned = v3.exclusions()
    with v3.curriculum(), StringIO(newline="") as stream:
        noisy |= replay(stream, 4000, 2011, banned, "extra", v2=True)
        extra = list(map(json.loads, stream))
        checks(extra)
        expected = old + extra
        random.Random(2011).shuffle(expected)
        assert train == expected
        banned |= builder.split_messages(train) | builder.previous_split("train")
        noisy_dev = replay("data/dev_v3.jsonl", 750, 3011, banned, "newdev", v2=True)
    checks(train)
    checks(v3.read("dev_v3"))
    a, fit = read("data/train_v3.jsonl", noisy)
    b, dev = read("data/dev_v3.jsonl", noisy_dev)
    bench, _ = read("bench/orderbench_v0.jsonl", bench=True)
    for name, x, y in [("train-dev", a, b), ("train-bench", a, bench), ("dev-bench", b, bench),
                       ("train-dev1", a, read("data/dev_v1.jsonl")[0]),
                       ("train-dev2", a, read("data/dev_v2.jsonl")[0]),
                       ("dev-train1", b, read("data/train_v1.jsonl")[0])]:
        for key in ("business", "id", "catalogue", "names"):
            assert not x[key] & y[key], (name, key)
        for key in ("current", "messages", "legacy"):
            overlap = compare(x[key], y[key])
            print(name, key, overlap)
            assert overlap[:2] == (0, 0)
    peak = probe(fit, dev, verbose=False)
    pooled = []
    for seed in (3031, 3032, 3033):
        with v3.curriculum(), StringIO(newline="") as stream:
            edits = replay(stream, 750, seed, banned, "newdev", v2=True)
            _, features = read(stream, edits)
            stream.seek(0)
            held = applies = 0
            for row in map(json.loads, stream):
                inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
                gold = json.loads(row["completion"])
                if gold["decision"] == "apply":
                    applies += 1
                    held += postcheck(inp, gold) != gold
            print("Safety gold", seed, held, "/", applies)
            peak = max(peak, probe(fit, features, verbose=False))
            pooled.extend(features)
    assert max(peak, probe(fit, pooled, verbose=False)) <= 3


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Audit needs assertions enabled")
    audit()
