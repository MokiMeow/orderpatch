"""Offline replay of v6. Never call the v5 entry points that open sealed benchmarks."""
from collections import Counter
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import random
import re

from gen import build_v6 as v6
from gen.balance import bucket
from gen.build_v6 import builder, v4, v5
from orderpatch.safety import postcheck
from orderpatch.validate import validate_input
from scripts.audit_v1 import probe, read, replay
from scripts.audit_v3 import checks
from scripts.audit_v4 import blocks, disjoint
from scripts.audit_v5 import blind, distribution, external_texts, safety


def article_probe():
    """Exercise spellings that the small dev draw may miss, outside the splits."""
    held = []
    for word in "a an one ek oka ondu oru ekta एक ಒಂದು ஒரு".split():
        ref = "air filter" if word == "an" else "soap"
        inp = dict(business=dict(id="B", industry="grocery"), current=[], previous=[], pending=None,
                   message=f"{word} {ref}", unit_aliases={"piece": "PCS"},
                   catalogue=[dict(sku="S", name=ref, aliases=[], base_unit="PCS", units={"PCS": 1})])
        gold = dict(decision="apply", operations=[dict(op="add", sku="S", qty=1, unit="PCS")],
                    clarify=None, reject=None)
        validate_input(inp)
        if postcheck(inp, gold) != gold:
            held.append(word)
    print("Separate one-item probes held", held)


def coverage(rows, bare):
    stats, labels, by_lang, forms, units = (Counter() for _ in range(5))
    for row in rows:
        inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
        out = json.loads(row["completion"])
        label = (out["clarify"] or {}).get("reason", out["decision"])
        if label != "reject":
            labels[label, bucket(inp["message"])] += 1
        if label == "ambiguous_quantity":
            terms = set(builder.norm(inp["message"]).split())
            stats["thoda/kuch"] += bool(terms & {"thoda", "kuch", "थोड़ा"})
        if label != "apply":
            continue
        lines = [op for op in out["operations"] if "qty" in op]
        implicit = [op for op in lines if (row["id"], op["sku"]) in bare]
        stats["lines"] += len(lines)
        stats["bare"] += len(implicit)
        stats["with counts"] += bool(lines)
        stats["mixed"] += 0 < len(implicit) < len(lines)
        stats["all bare"] += bool(lines) and len(implicit) == len(lines)
        stats["packet"] += " ka packet" in inp["message"].casefold()
        if not inp["pending"] and not inp["current"]:
            stats["empty draft"] += 1
            # Reproduce Task 20's message heuristic separately from traced quantities.
            terms = set(re.findall(r"\w+", inp["message"].casefold()))
            stats["no detected unit"] += terms.isdisjoint(inp["unit_aliases"])
            tokens = set(builder.norm(inp["message"]).split())
            stats["no detected unit Unicode"] += tokens.isdisjoint(inp["unit_aliases"])
            stats["empty draft with counts"] += bool(lines)
            stats["empty draft all bare"] += bool(lines) and len(implicit) == len(lines)
            stats["empty draft mixed"] += 0 < len(implicit) < len(lines)
        for op in implicit:
            units[op["unit"]] += 1
            by_lang[row["lang"]] += 1
            if op["qty"] == 1:
                forms[bare[row["id"], op["sku"]]] += 1
    print(stats, "bare share", stats["bare"] / stats["lines"], "by language", by_lang, units, forms)
    return labels, stats, forms


def verify(split, rows, bare, version=6):
    print(split, "v5")
    # V5 always rendered units. Its saved exports also undergo the strict
    # per-operation unit evidence check in read() below.
    before, baseline, _ = coverage(v6.read(split + "_v5"), {})
    print(split, f"v{version}")
    after, stats, forms = coverage(rows, bare)
    assert before == after
    assert .42 <= stats["bare"] / stats["lines"] <= .48 and stats["mixed"]
    if split == "train":
        assert (baseline["no detected unit"], baseline["empty draft"]) == (354, 1669)
        assert stats["thoda/kuch"] and stats["no detected unit"] > baseline["no detected unit"]
        assert stats["packet"] and all(forms[w] for w in "a an one ek oka ondu oru ekta एक ಒಂದು ஒரு".split())
    checks(rows)
    held = safety(split, rows)
    if split == "dev" or version in (7, 9):
        assert held == 0
    distribution(split, rows, bare)


def reproduce():
    banned = v6.exclusions()
    train, noisy, bare = [], set(), {}
    sampler = v5.Sampler()
    for size, seed, tag, curriculum in v6.STAGES:
        with curriculum(), v6.counts(sampler), StringIO(newline="") as stream:
            noisy |= replay(stream, size, seed, banned, tag, v2=True, bare=bare)
            rows = list(map(json.loads, stream))
            checks(rows)
            if curriculum is v4.curriculum:
                blocks(rows)
            train.extend(rows)
    random.Random(v6.STAGES[-1][1]).shuffle(train)
    assert train == v6.read("train_v6")
    verify("train", train, bare)
    banned = v6.dev_exclusions(banned, train)
    with v4.curriculum(), v6.counts(v5.Sampler()):
        edits = replay("data/dev_v6.jsonl", 750, v6.DEV_SEED, banned, "sixdev", v2=True, bare=bare)
        dev = v6.read("dev_v6")
        blocks(dev)
    verify("dev", dev, bare)
    return noisy, edits, banned, bare


def digest_check(train, dev):
    # sha256(UTF-8(builder.norm(turn))), one hex digest per line. Whole-file
    # checksums provide no evidence of message-level disjointness.
    candidates = {label: {sha256(" ".join(t).encode("utf-8")).hexdigest() for t in data["messages"]}
                  for label, data in (("train", train), ("dev", dev))}
    for name in ("fresh_v0", "fresh_v1", "external_v0"):
        path = Path("bench") / f"{name}.messages.sha256"
        if not path.exists():
            print(name, "message hashes unavailable, direct comparison NOT VERIFIED")
            continue
        with path.open(encoding="utf-8", newline="") as stream:
            reference = {line.strip() for line in stream}
        assert reference and all(len(h) == 64 and bytes.fromhex(h).hex() == h for h in reference)
        for label, hashes in candidates.items():
            print(label, name, "message hashes", len(reference), "matches", len(hashes & reference))
            assert hashes.isdisjoint(reference)


def audit():
    article_probe()
    noisy, edits, banned, bare = reproduce()
    train, fit = read("data/train_v6.jsonl", noisy, bare=bare)
    dev, features = read("data/dev_v6.jsonl", edits, bare=bare)
    disjoint("train-dev", train, dev)
    reference, _ = read("bench/orderbench_v0.jsonl", bench=True)
    disjoint("train-bench", train, reference)
    disjoint("dev-bench", dev, reference)
    digest_check(train, dev)
    sources = dict(v5.external_messages())
    print("External exclusion sources", {k: len(v) for k, v in sources.items()})
    assert sum(map(len, sources.values())) >= 998
    external_texts(train, dev, {m for messages in sources.values() for m in messages})
    for version in range(1, 6):
        disjoint(f"train-dev{version}", train, read(f"data/dev_v{version}.jsonl")[0])
    for version in (1, 4, 5):
        old, _ = read(f"data/train_v{version}.jsonl")
        disjoint(f"dev-train{version}", dev, old)
        assert not train["id"] & old["id"]
    peak = probe(fit, features, verbose=False)
    pooled = []
    for seed in (7031, 7032, 7033):
        with v4.curriculum(), v6.counts(v5.Sampler()), StringIO(newline="") as stream:
            extra = {}
            edits = replay(stream, 750, seed, banned, "sixdev", v2=True, bare=extra)
            _, features = read(stream, edits, bare=extra)
            stream.seek(0)
            safety(seed, map(json.loads, stream))
            peak = max(peak, probe(fit, features, verbose=False))
            pooled.extend(features)
    peak = max(peak, probe(fit, pooled, verbose=False))
    print("Peak single feature gain", peak)
    assert peak <= 3
    blind(6)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Audit needs assertions enabled")
    audit()
