"""Replay and audit the saved v5 exports, including visible quantity words."""
from collections import Counter, defaultdict
from io import StringIO
import json
from pathlib import Path
import random
import re

from gen import build_v5 as v5
from gen.build_v5 import builder, TRAIN_LANGS, v4
from gen.pools import UNIT_WORDS
from orderpatch.safety import postcheck, risk
from orderpatch.numerals import NUM_WORDS
from scripts.audit_v1 import compare, probe, read, replay, tokens
from scripts.audit_v3 import checks
from scripts.audit_v4 import blocks, disjoint
from scripts.blind_v3 import QUOTAS


def amounts(rows):
    return Counter(op["qty"] for row in rows for op in json.loads(row["completion"])["operations"]
                   if "qty" in op)


def word_counts(rows, bare=None):
    """Count full words immediately before a sold unit, capped by gold (quantity, unit).

    Consume the longest phrase first so 'twenty one' cannot give credit to 'one'.
    For a unit-only reply the prior amount can precede an unregistered unit.
    """
    lexicon = {lang: {word: n for n, forms in table.items() for word in forms}
               for lang, table in v5.WORDS.items()}
    words, totals, forms = defaultdict(Counter), defaultdict(Counter), Counter()
    for row in rows:
        lang = row["lang"]
        if lang not in lexicon:
            lexicon[lang] = {word: n for n, word in NUM_WORDS[lang].items()}
        ops = json.loads(row["completion"])["operations"]
        remaining = Counter((op["qty"], op["unit"]) for op in ops if "qty" in op)
        if not remaining:
            continue
        totals[lang].update(q for q, _ in remaining.elements())
        if bare is not None:
            for op in ops:
                phrase = bare.get((row["id"], op.get("sku")))
                if phrase is None:
                    continue
                q = op["qty"]
                remaining[q, op["unit"]] -= 1
                if not phrase.isdecimal():
                    words[lang][q] += 1
                    forms[phrase] += 1
        inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
        pending = inp["pending"] or {}
        carried = {}
        if pending.get("reason") == "unknown_unit":
            for op in ops:
                if op.get("sku") in pending["candidates"] and "qty" in op:
                    carried = {w: op["unit"] for forms in UNIT_WORDS.values() for w in forms}
        for text in [inp["message"], pending.get("message", ""), pending.get("question", "")]:
            parts = re.sub(r"[,।!?]|\.(?=\s|$)", " ", text.casefold()).split()
            for j, unit in enumerate(parts):
                code = inp["unit_aliases"].get(unit)
                if not code and text != inp["message"]:
                    code = carried.get(unit)
                if not code:
                    continue
                for start in range(max(0, j - 5), j):
                    phrase = " ".join(parts[start:j])
                    q = lexicon[lang].get(phrase)
                    if q is None:
                        continue
                    key = q, code
                    if remaining[key]:
                        words[lang][q] += 1
                        forms[phrase] += 1
                        remaining[key] -= 1
                    break
    return words, totals, forms


def distribution(split, rows, bare=None):
    old = amounts(v5.read(split + "_v4"))
    new = amounts(rows)
    assert all(0 < q <= 200 for q in new)
    ints = sum(v for q, v in new.items() if not q % 1)
    print(split, "operations", old.total(), new.total(), "integers", ints)
    for q in sorted(set(old) | set(new)):
        print(q, old[q], new[q], round(100 * new[q] / (new.total() if q % 1 else ints), 3))
    assert all(new[q] * 1000 >= 15 * ints for q in range(1, 31))
    assert max(new.values()) * 100 <= 8 * ints
    for q in old:
        if q % 1 or q > 30:
            assert new[q] >= old[q] and new[q] * old.total() >= old[q] * new.total(), q
    words, totals, forms = word_counts(rows, bare)
    for lang in TRAIN_LANGS:
        required = v5.CORE if split == "dev" else set(new)
        missing = [q for q in required if not words[lang][q]]
        assert not missing, (lang, missing)
        print(lang, "1-30 words", [words[lang][q] for q in range(1, 31)],
              "1-30 total", sum(totals[lang][q] for q in range(1, 31)),
              "31-200 distinct", sum(bool(words[lang][q]) for q in range(31, 201)),
              "50/100", words[lang][50], words[lang][100])
    examples = ("paav", "adha", "dedh", "dhai", "saade teen")
    print("Fraction words", {phrase: forms[phrase] for phrase in examples})
    assert all(forms[phrase] for phrase in examples)


def reproduce():
    banned = v5.exclusions()
    sampler, train, noisy = v5.Sampler(), [], set()
    for size, seed, tag, curriculum in v5.STAGES:
        with curriculum(), v5.quantities(sampler), StringIO(newline="") as stream:
            noisy |= replay(stream, size, seed, banned, tag, v2=True)
            rows = list(map(json.loads, stream))
            checks(rows)
            if curriculum is v4.curriculum:
                blocks(rows)
            train.extend(rows)
    random.Random(5019).shuffle(train)
    assert train == v5.read("train_v5")
    checks(train)
    distribution("train", train)
    safety("train", train)
    banned = v5.dev_exclusions(banned, train)
    with v4.curriculum(), v5.quantities(v5.Sampler()):
        edits = replay("data/dev_v5.jsonl", 750, v5.DEV_SEED, banned, "fivedev", v2=True)
        dev = v5.read("dev_v5")
        checks(dev)
        blocks(dev)
    distribution("dev", dev)
    safety(v5.DEV_SEED, dev)
    return noisy, edits, banned


def safety(seed, rows):
    applies = held = 0
    reasons = Counter()
    for row in rows:
        out = json.loads(row["completion"])
        if out["decision"] == "apply":
            applies += 1
            inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
            if postcheck(inp, out) != out:
                held += 1
                large = any(op.get("qty", 0) > 100 for op in out["operations"])
                reasons[risk(inp, out)[0], large] += 1
    print("Safety gold", seed, held, "/", applies, "(reason, above 100)", reasons)
    return held


def external(train, dev):
    sources = dict(v5.external_messages())
    assert sum(map(len, sources.values())) >= 998
    texts = {m for messages in sources.values() for m in messages}
    print("External", {name: len(ms) for name, ms in sources.items()})
    if Path("bench/external_v0.jsonl").exists():
        assert builder.bench_messages("bench/external_v0.jsonl") <= texts
        converted, _ = read("bench/external_v0.jsonl", bench=True)
        disjoint("train-external", train, converted)
        disjoint("dev-external", dev, converted)
        print("Converted external messages covered")
    external_texts(train, dev, texts)


def external_texts(train, dev, texts):
    for key, reference in (("messages", {tokens(m) for m in texts}),
                           ("legacy", {tuple(re.findall(r"\w+", m)) for m in texts})):
        for label, data in (("train", train), ("dev", dev)):
            overlap = compare(data[key], reference)[:2]
            print(label, "external", key, overlap)
            assert overlap == (0, 0)


def blind(version=5):
    packet, key = v5.read(f"blind{version}_inputs"), v5.read(f"blind{version}_key")
    assert packet == [dict(id=row["id"], input=row["input"]) for row in key]
    assert len(key) == len({row["id"] for row in key}) == len({row["source_id"] for row in key}) == 280
    assert Counter(row["split"] for row in key) == dict(QUOTAS, counterfactual=40)
    groups = Counter(row["group"] for row in key if row["group"])
    assert len(groups) == 8 and set(groups.values()) == {5}
    prompts = {row["prompt"] for row in v5.read(f"train_v{version-1}")}
    train = {r["id"]: r for r in v5.read(f"train_v{version}")}
    for row in key:
        source = train[row["source_id"]]
        assert source["prompt"] not in prompts
        assert json.loads(source["prompt"].split("INPUT:\n", 1)[1]) == row["input"]
        assert json.loads(source["completion"]) == row["output"]
        assert source["group"] == row["group"] and source["category"] == row["split"]
    print("Blind packet", len(key), Counter(row["language"] for row in key))


def audit():
    noisy, edits, banned = reproduce()
    train, fit = read("data/train_v5.jsonl", noisy)
    dev, features = read("data/dev_v5.jsonl", edits)
    disjoint("train-dev", train, dev)
    for label in ("orderbench_v0", "fresh_v0"):
        reference, _ = read(f"bench/{label}.jsonl", bench=True)
        disjoint("train-" + label, train, reference)
        disjoint("dev-" + label, dev, reference)
    external(train, dev)
    for version in range(1, 5):
        disjoint(f"train-dev{version}", train, read(f"data/dev_v{version}.jsonl")[0])
    for version in (1, 4):  # v4 includes v2 and v3.
        old, _ = read(f"data/train_v{version}.jsonl")
        disjoint(f"dev-train{version}", dev, old)
        assert not train["id"] & old["id"]
    peak = probe(fit, features, verbose=False)
    pooled = []
    for seed in (6031, 6032, 6033):
        with v4.curriculum(), v5.quantities(v5.Sampler()), StringIO(newline="") as stream:
            edits = replay(stream, 750, seed, banned, "fivedev", v2=True)
            _, features = read(stream, edits)
            stream.seek(0)
            safety(seed, map(json.loads, stream))
            peak = max(peak, probe(fit, features, verbose=False))
            pooled.extend(features)
    peak = max(peak, probe(fit, pooled, verbose=False))
    print("Peak single feature gain", peak)
    assert peak <= 3
    blind()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Audit needs assertions enabled")
    audit()
