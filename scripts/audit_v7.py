"""Offline v7 replay. Only OrderBench v0 and external source message hashes are needed."""
from collections import Counter, defaultdict
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path

from bench.external_build import SNAPSHOTS, DROP
from gen import build_v7 as v7
from gen.build_v7 import TRAIN_LANGS, builder, v4, v5, v6
from orderpatch.numerals import parse_number
from orderpatch.safety import postcheck
from scripts.audit_v1 import read, replay, probe
from scripts.audit_v3 import checks
from scripts.audit_v4 import blocks, disjoint
from scripts.audit_v5 import blind, external_texts, safety
from scripts.audit_v6 import verify, article_probe


def families(rows, bare, sized, count):
    groups = defaultdict(dict)
    for row in rows:
        if "contrast" not in row:
            continue
        inp = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
        msg = inp.pop("message")
        group = groups[inp["business"]["id"]]
        assert row["contrast"] not in group
        group[row["contrast"]] = row, inp, msg, json.loads(row["completion"])
    langs = Counter()
    for group in groups.values():
        row, shop, msg, gold = group["bare"]
        lang = row["lang"]
        langs[lang] += 1
        op, *rest = gold["operations"]
        sku = op["sku"]
        cat = shop["catalogue"]
        item, = [p for p in cat if p["sku"] == sku]
        generic = v7.product_spec(row["industry"], item)[4][0]
        ref = item["name"].split()[0].lower() + " " + generic
        assert [p for p in cat if ref in p["aliases"]] == [item]
        tied = sorted(p["sku"] for p in cat if generic in p["aliases"])
        assert len(tied) > 1
        head, tail = msg.split(ref + " ", 1)
        word = tail.split()[0].rstrip(",")
        suffix = tail[len(word):]
        q = parse_number(word)
        assert q == op["qty"] and op["unit"] == item["base_unit"] in v6.COUNTED
        bare[row["id"], sku] = word
        live = {x["sku"] for x in shop["current"]}
        assert op["op"] == ("set" if sku in live else "add")
        roles = {"bare", "size", "missing", "unknown", "ambiguous", "tie", "absent", "alternate", "pack"}
        assert group.keys() == roles | ({"more"} if sku in live else set())
        units = shop["unit_aliases"]
        for role, (r, inp, text, out) in group.items():
            assert inp == shop and r["lang"] == lang and v7.S.valid_wording(dict(inp, message=text), lang)
            if out["clarify"]:
                reason = dict(missing=v7.MISSING, unknown=v7.UNKNOWN, ambiguous=v7.AMBIG,
                              tie=v7.TIE, absent=v7.ABSENT)[role]
                assert out["clarify"]["reason"] == reason
                assert out["clarify"]["candidates"] == (tied if role == "tie" else [] if role == "absent" else [sku])
                assert not out["operations"]
            else:
                assert role in {"bare", "size", "pack", "alternate", "more"}
                assert out["operations"][1:] == rest
            assert text.startswith(head) and text.endswith(suffix)
        def body(role):
            return group[role][2].removeprefix(head).removesuffix(suffix)

        stem = ref + " " + word
        assert body("tie") == generic + " " + word
        absent = body("absent").removesuffix(" " + word)
        assert body("absent") == absent + " " + word and absent.split()[1:] == ref.split()[1:]
        assert all(absent not in p["aliases"] and absent not in p["name"].lower() for p in cat)
        for role in ("missing", "unknown", "ambiguous", "pack"):
            assert body(role).rsplit(" ", 1)[0] == stem
        missing, unknown, marker, sold = [body(k).split()[-1] for k in ("missing", "unknown", "ambiguous", "pack")]
        assert units[missing] not in item["units"] and unknown not in units and unknown.upper() not in item["units"]
        assert marker in v7.FORMS[lang][:2] and marker not in units
        # Reuse the plausible but wrong bare proposal, including any valid neighbour.
        for role in ("unknown", "missing", "ambiguous"):
            _, _, text, expected = group[role]
            guarded = postcheck(dict(shop, message=text), gold)
            assert guarded["decision"] == "clarify" and not guarded["operations"]
            assert guarded["clarify"]["reason"] == expected["clarify"]["reason"]
            assert guarded["clarify"]["candidates"] == [sku]
        prefix, size, ending = body("size").rsplit(" ", 2)
        assert (prefix, ending) == (ref, marker)
        assert q != parse_number(size) == int(v7.SIZED.search(item["name"])[1])
        labelled = [int(n) for p in cat for n in v7.DIMENSION.findall(p["name"])]
        assert labelled.count(parse_number(size)) == 1 and q not in labelled
        assert group["size"][3]["operations"][0] == dict(op, qty=1)
        sized.add((group["size"][0]["id"], sku))
        pack = dict(op, unit=units[sold])
        assert pack["unit"] in item["units"] and pack["unit"] != item["base_unit"]
        assert group["pack"][3]["operations"][0] == pack
        prefix, alternate, unit = body("alternate").rsplit(" ", 2)
        assert (prefix, unit) == (ref, sold) and parse_number(alternate) != q
        assert group["alternate"][3]["operations"][0] == dict(pack, qty=parse_number(alternate))
        if "more" in group:
            assert group["more"][3]["operations"][0] == dict(pack, op="add")
            assert ref in body("more") and f"{word} {sold}" in body("more")
        if rest:
            extra, = rest
            p, = [x for x in cat if x["sku"] == extra["sku"]]
            assert extra["sku"] not in live | set(tied) and extra["op"] == "add"
            assert p["name"] + " " + str(extra["qty"]) in suffix and units[suffix.split()[-1]] == extra["unit"]
    print("Whole contrast sets", langs, "guarded negative probes", 3 * len(groups))
    assert langs == {lang: count // 8 for lang in TRAIN_LANGS}


def overlap(train, dev):
    reference, _ = read("bench/orderbench_v0.jsonl", bench=True)
    sources = dict(v5.external_messages())
    assert sum(map(len, sources.values())) >= 998
    texts = {m for messages in sources.values() for m in messages}
    external_texts(train, dev, texts)
    # The public conversion recipe copies each selected source message verbatim.
    # Verify pinned snapshot hashes and use only IDs and message digests.
    def digest(text):
        return sha256(text.encode("utf-8")).hexdigest()

    selected = []
    for name, (count, expected) in SNAPSHOTS.items():
        with (Path("external") / name / "messages.jsonl").open(encoding="utf-8", newline="") as stream:
            raw = stream.read()
        assert digest(raw) == expected
        source = {r["id"]: digest(builder.norm(r["message"])) for r in map(json.loads, raw.splitlines())}
        assert len(source) == count and DROP[name] <= source.keys()
        selected.extend(h for k, h in source.items() if k not in DROP[name])
    assert len(selected) == 95
    for label, data in (("train", train), ("dev", dev)):
        disjoint(label + "-bench", data, reference)
        hashes = {digest(" ".join(m)) for m in data["messages"]}
        for name, values in (("OrderBench", [digest(" ".join(m)) for m in reference["messages"]]),
                             ("external", selected)):
            print(label, len(hashes), name, len(values), "hash matches", len(hashes.intersection(values)))
            assert hashes.isdisjoint(values)
    for version in range(1, 6):
        disjoint(f"train-dev{version}", train, read(f"data/dev_v{version}.jsonl")[0])
    for version in (1, 4, 5):
        old, _ = read(f"data/train_v{version}.jsonl")
        disjoint(f"dev-train{version}", dev, old)
        assert not train["id"] & old["id"]
    # As for OrderBench, compare prior implicit-unit exports as reference cases.
    for label, current, previous in (("train-dev6", train, "dev_v6"), ("dev-train6", dev, "train_v6")):
        with StringIO(newline="") as stream:
            for row in v7.read(previous):
                case = dict(id=row["id"], industry=row["industry"], lang=row["lang"], group=row["group"],
                            input=json.loads(row["prompt"].split("INPUT:\n", 1)[1]),
                            output=json.loads(row["completion"]))
                stream.write(json.dumps(case, ensure_ascii=False) + "\n")
            stream.seek(0)
            disjoint(label, current, read(stream, bench=True)[0])


def audit():
    noisy, bare, sized = set(), {}, set()
    def trace(n, seed, banned, tag):
        with StringIO(newline="") as stream:
            noisy.update(replay(stream, n, seed, banned, tag, v2=True, bare=bare))
            rows = list(map(json.loads, stream))
            checks(rows)
            if tag in ("seven", "sevendev"):
                blocks(rows)
            return rows

    train, dev, banned = v7.generate(trace)
    for split, rows, count in (("train", train, 192), ("dev", dev, 8)):
        assert rows == v7.read(split + "_v7")
        families(rows, bare, sized, count)
        verify(split, rows, bare, version=7)
    train, fit = read("data/train_v7.jsonl", noisy, bare=bare, sized=sized)
    dev, features = read("data/dev_v7.jsonl", noisy, bare=bare, sized=sized)
    disjoint("train-dev", train, dev)
    overlap(train, dev)
    peak = probe(fit, features, verbose=False)
    pooled = []
    for seed in (8031, 8032, 8033):
        rows = v7.draw(750, seed, "sevendev", v4.curriculum, 8, banned, v5.Sampler(), trace)
        families(rows, bare, sized, 8)
        with StringIO("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), newline="") as stream:
            _, features = read(stream, noisy, bare=bare, sized=sized)
        safety(seed, rows)
        peak = max(peak, probe(fit, features, verbose=False))
        pooled.extend(features)
    peak = max(peak, probe(fit, pooled, verbose=False))
    print("Peak single feature gain", peak)
    assert peak <= 3
    article_probe()
    blind(7)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Audit needs assertions enabled")
    audit()
