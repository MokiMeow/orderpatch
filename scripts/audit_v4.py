"""Replay every generation stage. Audit saved rows, scope, cross-split leakage and shortcuts."""
from collections import Counter
from io import StringIO
import json
import random

from gen import build_v3 as v3, build_v4 as v4, build_v1 as builder
from orderpatch.safety import postcheck
from scripts.audit_v1 import compare, probe, read, replay
from scripts.audit_v3 import checks


def blocks(rows):
    counts = Counter()
    for row in rows:
        inp = json.loads(row["prompt"].split("INPUT:\n")[1])
        ops = json.loads(row["completion"])["operations"]
        for line in inp["message"].splitlines():
            for kind, title in zip(("add", "set", "remove"), v4.CUES[row["lang"]]):
                if not line.startswith(title):
                    continue
                parts = line[len(title):].lstrip(" :").split(", ")
                active = {x["sku"] for x in inp["previous" if ops[0]["op"] == "repeat_previous" else "current"]}
                for part in parts:
                    matches = [(len(a), x["sku"]) for x in inp["catalogue"] for a in [x["name"], *x["aliases"]]
                               if (part+" ").startswith(a+" ")]
                    width = max(matches)[0]
                    sku, = {sku for n, sku in matches if n == width}
                    assert sku in active and any(op.get("sku") == sku and op["op"] == kind for op in ops)
                counts[kind, len(parts) > 1] += 1
    print("Headings (multi-item)", counts)
    assert all(counts[k, True] for k in ("add", "set", "remove"))


def reproduce():
    noisy = replay("data/train_v2.jsonl", 12000, 11, builder.bench_messages() | builder.previous_split("dev"),
                   "t", v2=True)
    with v3.curriculum(), StringIO(newline="") as stream:
        noisy |= replay(stream, 4000, 2011, v3.exclusions(), "extra", v2=True)
        old = v3.read("train_v2") + list(map(json.loads, stream))
        random.Random(2011).shuffle(old)
        assert old == v3.read("train_v3")
    banned = v4.exclusions()
    with v4.curriculum(), StringIO(newline="") as stream:
        noisy |= replay(stream, v4.N, v4.SEED, banned, "four", v2=True)
        extra = list(map(json.loads, stream))
        checks(extra)
        blocks(extra)
        train = v4.combine(old, extra)
        assert train == v4.read("train_v4")
        banned |= builder.split_messages(train) | builder.previous_split("train")
        dev_noise = replay("data/dev_v4.jsonl", 750, v4.SEED + 1000, banned, "fourdev", v2=True)
        checks(v4.read("dev_v4"))
    checks(train)
    return noisy, dev_noise, banned


def disjoint(label, left, right):
    for key in ("business", "id", "catalogue", "names"):
        assert not left[key] & right[key], (label, key)
    for key in ("current", "messages", "legacy"):
        overlap = compare(left[key], right[key])
        print(label, key, overlap)
        assert overlap[:2] == (0, 0)


def audit():
    noisy, dev_noise, banned = reproduce()
    train, fit = read("data/train_v4.jsonl", noisy)
    dev, features = read("data/dev_v4.jsonl", dev_noise)
    bench, _ = read("bench/orderbench_v0.jsonl", bench=True)
    disjoint("train-dev", train, dev)
    disjoint("train-bench", train, bench)
    disjoint("dev-bench", dev, bench)
    for version in (1, 2, 3):
        disjoint(f"train-dev{version}", train, read(f"data/dev_v{version}.jsonl")[0])
    disjoint("dev-train1", dev, read("data/train_v1.jsonl")[0])
    peak = probe(fit, features, verbose=False)
    pooled = []
    for seed in (5031, 5032, 5033):
        with v4.curriculum(), StringIO(newline="") as stream:
            edits = replay(stream, 750, seed, banned, "fourdev", v2=True)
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
    peak = max(peak, probe(fit, pooled, verbose=False))
    print("Peak single feature gain", peak)
    assert peak <= 3


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Audit needs assertions enabled")
    audit()
