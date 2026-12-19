"""Offline replay, label evidence, quantity balance, shortcut and leakage checks for v8."""
from collections import Counter, defaultdict
from io import StringIO
import json
import random
import re

from gen import build_v8 as v8
from gen.balance import bucket
from gen.build_v7 import ABSENT, AMBIG, MISSING, UNKNOWN, builder, v5, v6
from gen.noise_v8 import unpack, candidates
from orderpatch.numerals import parse_number
from orderpatch.safety import postcheck
from scripts.audit_v1 import read, replay, probe
from scripts.audit_v3 import checks
from scripts.audit_v4 import blocks, disjoint
from scripts.audit_v5 import blind, safety
from scripts.audit_v6 import verify, article_probe
from scripts.audit_v7 import families, overlap


def lines(row):
    msg = unpack(row)["message"]
    if row["lang"].endswith("_native"):
        greeting, msg = msg.split("\n", 1)
        assert greeting in v8.v7.L.GREET[row["lang"]]
    return re.split(r", um |, |\n| (?:aur|and|mattu) ", msg)


def bindings(row, bare, joined):
    """Read each list item independently of the operation order, including fused units."""
    inp = unpack(row)
    ops = json.loads(row["completion"])["operations"]
    indexed = {op["sku"]: op for op in ops}
    assert len(ops) == len(indexed) == len(lines(row))
    assert not set(indexed).intersection(x["sku"] for x in inp["current"])
    for line in lines(row):
        refs = [(ref, p) for p in inp["catalogue"] for ref in p["aliases"] + [p["name"]]
                if line.startswith(ref + " ")]
        width = max(len(ref) for ref, _ in refs)
        (ref, product), = [(r, p) for r, p in refs if len(r) == width]
        sku = product["sku"]
        op = indexed.pop(sku)
        rest = line[len(ref)+1:]
        parts = rest.split()
        match = re.fullmatch(r"(\d+(?:\.\d+)?)([^\d.\s]+)", rest)
        if match:
            parts = list(match.groups())
            joined[row["id"], sku] = parts[1]
        qty = parse_number(parts[0])
        assert qty is not None and len(parts) in (1, 2), (row["id"], line)
        if len(parts) == 1:
            code = product["base_unit"]
            assert code in v6.COUNTED and not qty % 1
            bare[row["id"], sku] = parts[0]
        else:
            code = inp["unit_aliases"][parts[1]]
        assert code in product["units"]
        assert op == dict(op="add", sku=sku, qty=qty, unit=code), (row["id"], line, op, qty)
    assert not indexed


def pairs(rows, count, bare, joined):
    members = defaultdict(list)
    classes = Counter()
    for row in rows:
        if row.get("compact"):
            bindings(row, bare, joined)
            assert 4 <= len(lines(row)) <= 8
        if "pair" in row:
            members[row["pair"]].append(row)
    assert len(members) == count
    for group in members.values():
        left, right = sorted(group, key=lambda r: r["category"])
        a, b = unpack(left), unpack(right)
        a.pop("message")
        b.pop("message")
        assert a == b and left["lang"] == right["lang"]
        kind = left["error_class"]
        assert kind == right["error_class"]
        bindings(left, bare, joined)
        before, after = map(lambda x: json.loads(x["completion"]), (left, right))
        delta = [(s, t) for s, t in zip(lines(left), lines(right), strict=True) if s != t]
        if kind == "binding":
            bindings(right, bare, joined)
            changes = [(x, y) for x, y in zip(before["operations"], after["operations"], strict=True) if x != y]
            assert len(delta) == len(changes) == 2
            assert all(dict(x, qty=y["qty"]) == y for x, y in changes)
            assert [x["qty"] for x, _ in changes] == [y["qty"] for _, y in reversed(changes)]
            assert sorted(" ".join(lines(left)).split()) == sorted(" ".join(lines(right)).split())
            classes[kind] += 1
            continue
        (old, new), = delta
        idx = lines(left).index(old)
        op = before["operations"][idx]
        p, = [p for p in a["catalogue"] if p["sku"] == op["sku"]]
        assert after["decision"] == "clarify" and not after["operations"]
        reason = after["clarify"]["reason"]
        classes[reason] += 1
        if kind == "absent":
            assert reason == ABSENT and not after["clarify"]["candidates"]
            assert old.split()[1:] == new.split()[1:]
            name = " ".join(new.split()[:2])
            assert all(name not in x["aliases"] and name not in x["name"].lower() for x in a["catalogue"])
            continue
        assert kind == "boundary" and after["clarify"]["candidates"] == [p["sku"]]
        ref = max((r for r in p["aliases"] if old.startswith(r + " ")), key=len)
        assert new.startswith(ref + " ")
        original, changed = (line[len(ref)+1:].split() for line in (old, new))
        if reason == AMBIG:
            assert changed == [f"{op['qty']}-{op['qty']+1}", *original[1:]]
        else:
            word, = changed[1:]
            assert original[0] == changed[0]
            code = a["unit_aliases"].get(word)
            if reason == MISSING:
                assert code and code not in p["units"]
            else:
                assert reason == UNKNOWN and not code and word.upper() not in p["units"]
    print("Pair counts", classes)
    assert set(classes) == {"binding", ABSENT, AMBIG, MISSING, UNKNOWN}


def inspect_noise(clean, rows, bare, noisy, seed=v8.NOISE_SEED):
    counts, coverage = Counter(), Counter()
    for old, row in zip(clean, rows, strict=True):
        if old == row:
            continue
        assert old["completion"] == row["completion"]
        assert not old["group"] and "contrast" not in old and "pair" not in old and "focus" not in old
        before, after = unpack(old), unpack(row)
        msg = after["message"]
        assert before["message"] != msg and dict(before, message=msg) == after
        assert bucket(before["message"]) == bucket(msg)
        assert not re.search(r"[\U0001F300-\U0001FAFF]", msg)
        tags = row["noise"]
        gold = json.loads(row["completion"])
        if gold["operations"] and postcheck(after, gold) != gold:
            # Diagnose raw guard holds without filtering training data by the guard.
            # Only list rows with independently checked joined measures can differ.
            assert row.get("compact") and "joined" in tags, (row["id"], msg)
            separated = re.sub(r"(?<=\d)(?=[^\d.,\s])", " ", msg)
            assert separated != msg and postcheck(dict(after, message=separated), gold) == gold, msg
            counts["guard held joined"] += 1
        rng = random.Random(f"{seed}:{old['id']}:{'voice' in tags}")
        assert any(text == msg and sorted(set(labels)) == tags for text, labels in
                   candidates(old, before, gold, rng, "voice" in tags))
        if "repeat" in tags:
            assert before["previous"] and gold["operations"] == [{"op": "repeat_previous"}]
        counts.update(tags)
        coverage[row["lang"]] += 1
        for op in json.loads(old["completion"])["operations"]:
            key = old["id"], op.get("sku")
            if key in bare:
                bare[row["id"], op["sku"]] = bare[key]
        noisy.add(row["id"])
    print("New noise", coverage, counts)
    assert sum(coverage.values()) == 5250 and counts["voice"] == 1050
    assert all(counts[tag] for tag in ("speech", "spoken", "roman", "joined", "repeat", "delivery", "list"))


def reference(rows):
    with StringIO(newline="") as stream:
        for row in rows:
            case = dict(id=row["id"], industry=row["industry"], lang=row["lang"], group=row["group"],
                        input=unpack(row), output=json.loads(row["completion"]))
            stream.write(json.dumps(case, ensure_ascii=False) + "\n")
        stream.seek(0)
        return read(stream, bench=True)[0]


def audit(source=v8, version=8, focus=None):
    noisy, bare, sized, joined = set(), {}, set(), {}
    suffix = f"_v{version}"

    def trace(n, seed, banned, tag):
        with StringIO(newline="") as stream:
            noisy.update(replay(stream, n, seed, banned, tag, v2=True, bare=bare))
            rows = list(map(json.loads, stream))
        checks(rows)
        if tag in (source.STAGES[-1][2], source.STAGES[-1][2] + "dev"):
            blocks(rows)
        return rows

    def inspect(clean, rows):
        assert safety("before augmentation", clean) == 0
        inspect_noise(clean, rows, bare, noisy, source.NOISE_SEED)

    train, dev, extra, banned = source.generate(trace, inspect)
    for split, rows, count in (("train", train, 192), ("dev", dev, 8)):
        assert rows == source.read(split + suffix)
        assert len(rows) == (21000 if split == "train" else 750)
        families(rows, bare, sized, count)
        if split == "train":
            pairs(rows, sum(stage[5] for stage in source.STAGES), bare, joined)
        else:
            assert not any("noise" in r for r in rows)
        if focus:
            focus(rows, bare, split)
        verify(split, rows, bare, version=version)
        print(split, "all edited rows", sum(r["id"] in noisy for r in rows))
    assert extra == source.read("pair_dev" + suffix) and len(extra) == len(builder.split_messages(extra)) == 2000
    pairs(extra, 1000, bare, joined)
    checks(extra)
    assert safety("pair dev", extra) == 0
    del rows, train, dev, extra
    train, fit = read(f"data/train{suffix}.jsonl", noisy, bare=bare, sized=sized, joined=joined)
    dev, features = read(f"data/dev{suffix}.jsonl", noisy, bare=bare, sized=sized)
    extra, _ = read(f"data/pair_dev{suffix}.jsonl", bare=bare)
    disjoint("train-dev", train, dev)
    disjoint("train-pair", train, extra)
    disjoint("dev-pair", dev, extra)
    for old in range(7, version):
        for name in (["dev", "pair_dev"] if old >= 8 else ["dev"]):
            olddev = reference(source.read(f"{name}_v{old}"))
            disjoint(f"train-{name}{old}", train, olddev)
            disjoint(f"pair-{name}{old}", extra, olddev)
        oldtrain = reference(source.read(f"train_v{old}"))
        disjoint(f"dev-train{old}", dev, oldtrain)
        disjoint(f"pair-train{old}", extra, oldtrain)
        del oldtrain
    # v7's overlap check includes the normalized SHA-256 benchmark comparison.
    overlap(train, {key: dev[key] | extra[key] for key in dev})
    peak = probe(fit, features, verbose=False)
    pooled = []
    for seed in range(source.DEV_SEED + 6, source.DEV_SEED + 9):
        rows = source.dev_draw(seed, banned, trace)
        families(rows, bare, sized, 8)
        if focus:
            focus(rows, bare, "probe")
        with StringIO("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), newline="") as stream:
            _, features = read(stream, noisy, bare=bare, sized=sized)
        assert safety(seed, rows) == 0
        peak = max(peak, probe(fit, features, verbose=False))
        pooled.extend(features)
    peak = max(peak, probe(fit, pooled, verbose=False))
    print("Peak single feature gain", peak)
    assert peak <= 3
    article_probe()
    blind(version)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Audit needs assertions enabled")
    audit()
