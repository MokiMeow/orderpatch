"""Offline checks on emitted rows and the frozen reference. Use --v2 for the run-2 audit."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from io import StringIO
from itertools import combinations
import json
from pathlib import Path
import re
import sys
import unicodedata
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gen import lang as L
from gen import build_v1 as builder, scenarios_v1 as scenarios
from gen.pools import LABELS, UNIT_WORDS, product_spec
from gen.noise import _SPEECH
from orderpatch.core import execute, parse_json
from orderpatch.prompt import build_prompt, PROMPT_VERSION
from orderpatch.validate import validate_input


def tokens(message):
    text = unicodedata.normalize("NFKC", message).casefold()
    return tuple("".join(c if c.isalnum() or unicodedata.category(c).startswith("M")
                         else " " for c in text).split())


def compare(left, right):
    """Count pairs of distinct normalized texts, including exact matches."""
    index = defaultdict(list)
    for msg in left:
        words = set(msg)
        for word in words:
            index[word, len(words)].append(msg)
    pairs = []
    for msg in right:
        words = set(msg)
        sizes = range((len(words) * 9 + 9) // 10, len(words) * 10 // 9 + 1)
        hits = Counter(m for w in words for size in sizes for m in index.get((w, size), ()))
        for m, n in hits.items():
            if 10 * n >= 9 * (len(set(m)) + len(set(msg)) - n):
                pairs.append((m, msg))
    return len(left & right), len(pairs), pairs[:2]


def replay(path, n, seed, banned, tag, *, v2=False, bare=None):
    """Recover actual edits from the seed, including failed noise attempts. Never infer noise from style."""
    adapter = scenarios.R
    original_noise, original_correction = adapter.noisy, adapter.correction
    original_problem, original_order = scenarios._problem_line, adapter.order
    original_confirm = L.confirm_total
    details, by_shop = {}, {}

    def noisy(lang, msg, spans, rng, **options):
        rendered = original_noise(lang, msg, spans, rng, **options)
        if msg != rendered:
            details["noise"] = True
            for span in filter(bool, spans):
                key = span if span in msg else span.lower()
                assert msg.count(key) == rendered.count(key) > 0
        return rendered

    def correction(lang, ref, unit, old, new, direction, rng):
        details["correction"] = ref, unit, L.parse_qty_hint(lang, old), L.parse_qty_hint(lang, new), direction
        return original_correction(lang, ref, unit, old, new, direction, rng)

    def confirm(lang, name, qty, unit):
        details["proposal"] = name, L.parse_qty_hint(lang, qty), unit
        return original_confirm(lang, name, qty, unit)

    def problem(biz, rng, lang, reason):
        result = original_problem(biz, rng, lang, reason)
        if result:
            details.setdefault("problems", []).append(result[:2])
        return result

    def order(lang, items, rng):
        details.setdefault("items", []).extend(items)
        if "problems" in details or "proposal" in details:
            details.setdefault("first", items)
        return original_order(lang, items, rng)

    def trace(fn):
        def run(biz, rng, lang, **options):
            details.clear()
            result = fn(biz, rng, lang, **options)
            if result and details:
                by_shop[biz["business"]["id"]] = details.copy()
            return result
        return run

    quotas = {k: (trace(fn), share) for k, (fn, share) in scenarios.QUOTAS.items()}
    with patch.object(adapter, "noisy", noisy), patch.object(adapter, "correction", correction), \
            patch.object(L, "confirm_total", confirm), \
            patch.object(adapter, "order", order), patch.object(scenarios, "_problem_line", problem), \
            patch.object(scenarios, "QUOTAS", quotas):
        rows = builder.gen_rows(n, seed, banned, tag, v2=v2)[0]
    stats, noisy_ids = Counter(), set()
    marked_groups, live_groups = set(), set()
    fresh = isinstance(path, StringIO)
    if fresh:
        for row in rows:
            path.write(json.dumps(row, ensure_ascii=False) + "\n")
        path.seek(0)
    with nullcontext(path) if fresh else open(path, encoding="utf-8", newline="") as stream:
        for row, line in zip(rows, stream, strict=True):
            assert row == json.loads(line), f"replay mismatch at {row['id']}"
            i = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
            meta = by_shop.get(i["business"]["id"], {})
            o = json.loads(row["completion"])
            pending = i["pending"]
            ops = o["operations"]
            live = {x["sku"] for x in i["previous" if ops and ops[0]["op"] == "repeat_previous" else "current"]}
            body = (i["message"] + " " + (pending or {}).get("message", "")).casefold()
            lang = row["lang"]
            # Only a traced count on this exact SKU can stand in for a visible unit.
            def sold_unit(item, product):
                if item["unit_s"] or bare is None:
                    return i["unit_aliases"].get(item["unit_s"])
                return product["base_unit"]

            if bare is not None and ops:
                for item in meta.get("items", ()):
                    if item.get("unit_s") != "":
                        continue
                    product, = [p for p in i["catalogue"] if item["ref"] in p["aliases"] + [p["name"]]]
                    actual, = [op for op in ops if op.get("sku") == product["sku"]]
                    assert actual["unit"] == product["base_unit"] in {"PCS", "PAC", "SET", "BTL"}
                    assert actual["qty"] == L.parse_qty_hint(lang, item["qty_s"]) and not actual["qty"] % 1
                    ref, qty = item["ref"].casefold(), item["qty_s"].casefold()
                    if not item.get("more"):
                        assert f"{ref} {qty}" in body or f"{qty} {ref}" in body, row["id"]
                    bare[row["id"], product["sku"]] = qty
            if v2:
                assert scenarios.valid_wording(i, lang)
                for j, item in enumerate(meta.get("items", [])):
                    if not item.get("more"):
                        continue
                    hits = [p["sku"] for p in i["catalogue"] if item["ref"] in p["aliases"] + [p["name"]]]
                    if row["group"] and not j:
                        marked_groups.add(row["group"])
                        if ops and ops[0]["sku"] in live:
                            live_groups.add(row["group"])
                    else:
                        assert len(hits) == 1 and hits[0] in live, row["id"]
                        stats["live markers incl blocked"] += 1
            if ops:
                stats["noisy apply"] += bool(meta.get("noise"))
                stats["long apply"] += len(i["message"].split()) > 20
            if row["category"] == "apply":
                # Count only definite amounts with unique product references, once per row.
                risks = set()
                for item in meta.get("items", ()):
                    if "qty_s" not in item:
                        continue
                    ref = item["ref"]
                    product, = [p for p in i["catalogue"] if ref in p["aliases"] + [p["name"]]]
                    actual, = [op for op in ops if op.get("sku") == product["sku"]]
                    assert actual["qty"] == L.parse_qty_hint(lang, item["qty_s"])
                    assert actual["unit"] == sold_unit(item, product)
                    if ref in LABELS:
                        risks.add("nickname apply")
                    if ref in scenarios.range_names(lang):
                        risks.add("range name apply")
                    if ref == scenarios.partial_name(product):
                        risks.add("partial apply")
                stats.update(risks)
            if "proposal" in meta:
                name, qty, unit = meta["proposal"]
                sku, = pending["candidates"]
                assert sku in live and name in pending["question"]
                if any(op["sku"] == sku for op in ops):
                    assert dict(op="set", sku=sku, qty=qty, unit=i["unit_aliases"][unit]) in ops
                    stats["confirmed totals"] += 1
            for op in ops:
                if "unit" in op:
                    product = next(x for x in i["catalogue"] if x["sku"] == op["sku"])
                    if product["base_unit"] == "LTR" and op["unit"] != "LTR":
                        assert op["qty"] % 1 == 0
                    stats["quarter amounts"] += op["qty"] % 1 in (.25, .75)
                    if op["sku"] in live:
                        stats["existing " + op["op"]] += 1
                        if op["op"] == "set" and any(
                            x["kind"] == "add" and not x.get("more") and "qty_s" in x
                            and x["ref"] in product["aliases"] + [product["name"]]
                            and L.parse_qty_hint(lang, x["qty_s"]) == op["qty"]
                            and sold_unit(x, product) == op["unit"]
                            for x in meta.get("items", ())
                        ):
                            stats["plain totals"] += 1
                if op["op"] != "add" or op["sku"] not in live:
                    continue
                marked, = [x for x in meta["items"] if x.get("more")
                           and x["ref"] in product["aliases"] + [product["name"]]]
                measure = L._measure(lang, marked["qty_s"], marked["unit_s"])
                assert L.parse_qty_hint(lang, marked["qty_s"]) == op["qty"]
                assert sold_unit(marked, product) == op["unit"]
                if "block" in marked:
                    assert any(line.startswith(marked["block"].casefold()) and
                               f'{marked["ref"]} {measure}'.casefold() in line for line in body.splitlines())
                else:
                    assert any(t.format(p=marked["ref"], m=measure).casefold() in body for t in L.MORE[lang])
                stats["marked increments"] += 1
            if meta.get("problems"):
                for j, (item, answer) in enumerate(meta["problems"]):
                    j += int("proposal" in meta)
                    if j and (not o["clarify"] or o["clarify"]["reason"] == pending["reason"]):
                        continue  # unused attempt to add a second issue
                    clarification = pending if pending and not j else o["clarify"]
                    reason = clarification["reason"]
                    assert answer["clarify"]["reason"] == reason
                    matches = [x for x in i["catalogue"] if item["ref"] in x["aliases"] + [x["name"]]]
                    assert sorted(x["sku"] for x in matches) == sorted(clarification["candidates"])
                    code = i["unit_aliases"].get(item.get("unit_s"))
                    if reason == "unknown_unit":
                        assert code is None
                        assert any(item["unit_s"] in UNIT_WORDS[u] for u in matches[0]["units"])
                    elif reason == "missing_unit_conversion":
                        assert code and code not in matches[0]["units"]
                        assert code in product_spec(row["industry"], matches[0])[2]
                    elif reason == "ambiguous_quantity":
                        if "qty_s" not in item:
                            assert matches[0]["name"].endswith(" rupee") and code is None
                            stats["price only"] += 1
                        else:
                            assert code in matches[0]["units"]
                            q = L.parse_qty_hint(lang, item["qty_s"])
                            if q is not None:
                                assert q == .5 and matches[0]["base_unit"] not in ("MTR", "KGS", "LTR")
                                assert matches[0]["units"][code] % 2
                                stats["impossible half"] += 1
                    elif reason == "ambiguous_product":
                        assert all(code in x["units"] for x in matches)
            if pending and "message" in pending and ops:
                for extra in meta["first"][1:]:
                    x, = [x for x in i["catalogue"] if extra["ref"] in x["aliases"] + [x["name"]]]
                    sku = x["sku"]
                    expected = dict(op=extra["kind"], sku=sku)
                    if extra["kind"] != "remove":
                        if sku in live and not extra.get("more"):
                            expected["op"] = "set"
                        expected.update(unit=sold_unit(extra, x),
                                        qty=L.parse_qty_hint(lang, extra["qty_s"]))
                    assert expected in ops
                    stats["blocked recovered"] += 1
            if meta.get("noise"):
                noisy_ids.add(row["id"])
                stats["noise " + row["category"]] += 1
                if ops and ops[0]["op"] == "cancel":
                    stats["noisy cancel"] += 1
            if "correction" in meta:
                ref, unit, old, new, direction = meta["correction"]
                item, = [x for x in i["catalogue"] if ref in x["aliases"] + [x["name"]]]
                sku, code = item["sku"], i["unit_aliases"][unit]
                assert dict((x["sku"], x["qty"]) for x in i["current"])[sku] == old * item["units"][code]
                ops = o["operations"]
                assert dict(op="set", sku=sku, qty=new, unit=code) in ops
                stats[direction] += 1
                stats["multi correction"] += len(ops) > 1
    assert live_groups == marked_groups
    stats["marked groups"] = len(marked_groups)
    if fresh:
        path.seek(0)
    print(seed if fresh else path, "replay", len(noisy_ids), stats)
    return noisy_ids


def check_group(group):
    assert len(group) == 5 and len({i["message"] for i, _ in group}) == 1
    alias, = [a for a in LABELS if a in group[0][0]["message"]]
    unit, = {o["operations"][0]["unit"] for _, o in group if o["operations"]}
    factors, histories, outcomes, extras = set(), set(), Counter(), set()
    for inp, out in group:
        cat = {i["sku"]: i for i in inp["catalogue"]}
        hits = sorted(k for k, v in cat.items() if alias in v["aliases"])
        histories.add(tuple(tuple((cat[x["sku"]]["name"], x["qty"]) for x in inp[key])
                            for key in ("current", "previous")))
        if out["operations"]:
            op, *rest = out["operations"]
            extras.add(tuple((cat[x["sku"]]["name"], x["op"], x["unit"], x["qty"]) for x in rest))
            assert hits == [op["sku"]] and op["op"] in ("add", "set")
            if op["op"] == "set":
                assert op["sku"] in {ln["sku"] for ln in inp["current"]}
            factors.add(cat[hits[0]]["units"][unit])
            outcomes["apply"] += 1
        else:
            reason = out["clarify"]["reason"]
            assert hits == sorted(out["clarify"]["candidates"])
            if reason == "missing_unit_conversion":
                assert unit not in cat[hits[0]]["units"]
            outcomes[reason] += 1
    assert len(histories) == len(extras) == 1 and len(factors) == 2
    assert outcomes == dict(apply=2, ambiguous_product=1, missing_unit_conversion=1, not_in_catalogue=1)


def read(path, noisy_ids=(), bench=False, *, bare=None, sized=(), joined=None):
    stats, rejects, groups = Counter(), set(), defaultdict(list)
    keys, features = defaultdict(set), []
    with nullcontext(path) if isinstance(path, StringIO) else open(path, encoding="utf-8", newline="") as stream:
        for line in stream:
            row = parse_json(line)
            if bench:
                i, o = row["input"], row["output"]
            else:
                i = parse_json(row["prompt"].split("INPUT:\n", 1)[1])
                o = parse_json(row["completion"])
                assert row["prompt"] == build_prompt(i) and row["prompt_version"] == PROMPT_VERSION
                assert i["business"]["industry"] == row["industry"]
            legacy = bool(i["pending"] and "message" not in i["pending"])
            validate_input(i, require_pending_message=not legacy)
            result = execute(i, o)
            d, reason = result.decision, result.clarify_reason
            msg, pending = i["message"], i["pending"]
            cat = {x["sku"]: x for x in i["catalogue"]}
            cur = {x["sku"]: x["qty"] for x in i["current"]}
            ops = o["operations"]
            kinds = [x["op"] for x in ops]
            stats.update([d, "rows", row["industry"], row.get("lang", row.get("language"))])
            if reason:
                stats[reason] += 1
            if d == "reject":
                rejects.add(msg)
            if row["group"]:
                groups[row["group"]].append((i, o))
                stats["siblings"] += 1
            if pending:
                stats["pending"] += 1
                stats["legacy"] += legacy
                if kinds:
                    stats["pending first " + kinds[0]] += 1
                stats["pending " + d] += 1
                stats["pending " + pending["reason"]] += 1
                stats["changed issue"] += int(bool(reason) and pending["reason"] != reason)
            if d == "apply":
                stats["no-op"] += result.final == cur
                stats["fractional count"] += any(q % 1 and cat[k]["base_unit"] in ("PCS", "SET", "PAC", "BTL")
                                                 for k, q in result.final.items())
            if "repeat_previous" in kinds:
                stats["edited repeat" if len(ops) > 1 else "plain repeat"] += 1
            elif i["previous"]:
                stats["previous without repeat"] += 1
            stats["clarify current"] += bool(reason and cur)
            stats["7+ edits"] += len({x["sku"] for x in ops if "sku" in x}) >= 7
            stats["fraction base ops"] += sum(x.get("qty", 0) % 1 != 0 and
                                              x["unit"] == cat[x["sku"]]["base_unit"] for x in ops)
            stats["Indic digits"] += any(c.isdecimal() and not c.isascii() for c in msg)
            keys["id"].add(row["id"])
            keys["business"].add(i["business"]["id"])
            keys["catalogue"].add(tuple(sorted((x["name"].casefold(), x["base_unit"],
                                                tuple(sorted(x["units"].items())),
                                                tuple(sorted(x["aliases"]))) for x in cat.values())))
            keys["names"].add(tuple(sorted(x["name"].casefold() for x in cat.values())))
            keys["current"].add(tokens(msg))
            keys["messages"].add(tokens(msg))
            keys["legacy"].add(tuple(re.findall(r"\w+", unicodedata.normalize("NFKC", msg).casefold())))
            if pending:
                prior = pending["question"] if legacy else pending["message"]
                keys["messages"].add(tokens(prior))
                keys["legacy"].add(tuple(re.findall(r"\w+", unicodedata.normalize("NFKC", prior).casefold())))
            if bench:
                continue
            body = (msg + " " + (pending or {}).get("message", "")).casefold()
            if legacy or (pending and pending["reason"] == "ambiguous_quantity"):
                body += " " + pending["question"].casefold()
            terms = " " + " ".join(re.sub(r"[,।!?]|\.(?=\s|$)", " ", body).split()) + " "
            for op in ops:
                if "sku" in op:
                    item = cat[op["sku"]]
                    assert any(f" {a.casefold()} " in terms for a in item["aliases"] + [item["name"]])
                if "unit" in op:
                    if (row["id"], op["sku"]) in sized:
                        # The v7 family audit verifies the size selector against the catalogue.
                        assert op["unit"] == item["base_unit"] and op["qty"] == 1
                        continue
                    if bare is not None and (row["id"], op["sku"]) in bare:
                        assert op["unit"] == item["base_unit"]
                        assert " " + bare[row["id"], op["sku"]] + " " in terms, row["id"]
                        continue
                    if joined and (row["id"], op["sku"]) in joined:
                        # v8 validates the entire line before admitting a joined measure.
                        word = joined[row["id"], op["sku"]]
                        assert i["unit_aliases"][word] == op["unit"]
                        assert f" {op['qty']}{word} " in terms
                        continue
                    assert any(f" {word} " in terms for word, code in i["unit_aliases"].items()
                               if code == op["unit"]), row["id"]
            lang = row["lang"]
            if pending and lang in L._REPLIES:
                answer = msg
                if row["id"] in noisy_ids:
                    for prefix in _SPEECH[lang][:2]:
                        if msg.startswith(prefix + " "):
                            answer = msg.removeprefix(prefix + " ")
                            break
                for j, ordinal in enumerate(L._REPLIES[lang][:3]):
                    if answer == ordinal or any(answer.startswith(ordinal + sep) for sep in L.JOIN[lang]):
                        stats["ordinal"] += 1
                        ids = sorted(pending["candidates"], key=lambda k: pending["question"].index(cat[k]["name"]))
                        assert pending["reason"] == "ambiguous_product"
                        if d == "apply":
                            assert [x["sku"] for x in ops if x["sku"] in ids] == [ids[j]]
                        else:
                            assert reason != pending["reason"]
                            stats["ordinal blocked"] += 1
                        stats["ordinal vs SKU order"] += ids[j] != sorted(ids)[j]
                if answer.startswith(L._REPLIES[lang][7].split("{")[0]):
                    stats["decline"] += 1
                    stats["decline with blocked"] += len(ops) > 1
                    edited = {x["sku"] for x in ops}
                    assert d == "apply" and len(edited) == len(ops) and edited.isdisjoint(pending["candidates"])
            native = next((s for s in ("DEVANAGARI", "KANNADA", "TAMIL", "TELUGU")
                           if any(unicodedata.name(c, "").startswith(s) for c in msg)), "Latin")
            if lang.endswith("_native") and native == "Latin":
                stats["no native " + lang] += 1
            greeted = any(g and msg.casefold().startswith(g.casefold() + " ") for g in L.GREET.get(lang, ()))
            nick = any(a in msg.casefold() for a in LABELS)
            length = sum(len(msg.split()) > n for n in (3, 6, 10, 15, 20))
            state = (bool(cur), bool(i["previous"]), bool(pending))
            features.append((dict(state=state, pending=bool(pending), noise=row["id"] in noisy_ids,
                                  nickname=nick, length=length,
                                  greeting=greeted, script=native, lang=lang,
                                  combined=(*state, nick, length, greeted, native)),
                             (d, reason, kinds[0] if kinds else None)))
    assert len(keys["id"]) == stats["rows"]
    if not bench:
        for group in groups.values():
            check_group(group)
    stats.update(groups=len(groups), distinct_rejects=len(rejects))
    print(path, stats, {k: len(v) for k, v in keys.items()})
    return keys, features


def probe(train, dev, *, verbose=True):
    peak = 0
    for index, target in enumerate(("decision", "clarify reason", "first op")):
        for name in ["baseline", *train[0][0]]:
            buckets, all_labels = defaultdict(Counter), Counter()
            for x, y in train:
                if y[index]:
                    buckets[x.get(name)][y[index]] += 1
                    all_labels[y[index]] += 1
            hits = [y[index] == (buckets.get(x.get(name)) or all_labels).most_common(1)[0][0]
                    for x, y in dev if y[index]]
            if name == "baseline":
                baseline = sum(hits)
            gain = 100 * (sum(hits) - baseline) / len(hits)
            if name != "combined":
                peak = max(peak, gain)
            print(target, name, sum(hits), "/", len(hits), f"{gain:+.2f} pp",
                  {k: dict(v) for k, v in buckets.items()} if verbose and name != "combined" else "")
    print(f"Max single-feature gain {peak:.2f} pp")
    return peak


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--v2", action="store_true")
    parser.add_argument("--fresh", nargs="*", type=int, default=[])
    args = parser.parse_args()
    version = "v2" if args.v2 else "v1"
    ntrain, ndev = (12000, 750) if args.v2 else (8000, 500)
    splits = {}
    banned = builder.bench_messages()
    for name, n, seed in (("train", ntrain, 11), ("dev", ndev, 1011)):
        path = f"data/{name}_{version}.jsonl"
        exclusions = banned.copy()
        if args.v2:
            exclusions.update(builder.previous_split("dev" if name == "train" else "train"))
        noisy = replay(path, n, seed, exclusions, name[0], v2=args.v2)
        keys, features = read(path, noisy)
        splits[name] = keys
        if name == "train":
            train = features
            banned.update(" ".join(m) for m in keys["messages"])
        else:
            dev = features
    splits["bench"], _ = read("bench/orderbench_v0.jsonl", bench=True)
    pairs = list(combinations(splits, 2))
    if args.v2:
        for name in ("train", "dev"):
            splits[name + "_v1"], _ = read(f"data/{name}_v1.jsonl")
        pairs.extend([("train", "dev_v1"), ("dev", "train_v1")])
    for a, b in pairs:
        x, y = splits[a], splits[b]
        print(a, b, {k: len(x[k] & y[k]) for k in x})
        for key in ("current", "messages", "legacy"):
            overlap = compare(x[key], y[key])
            print(key, overlap)
            assert overlap[1] == 0
        assert all(not x[k] & y[k] for k in ("business", "id", "catalogue", "names"))
    print("Probe dev", 1011)
    peak = probe(train, dev)
    pooled = []
    for seed in args.fresh:
        with StringIO(newline="") as draw:
            noisy = replay(draw, ndev, seed, exclusions, "d", v2=args.v2)
            _, features = read(draw, noisy)
        print("Probe draw", seed)
        peak = max(peak, probe(train, features, verbose=False))
        pooled.extend(features)
    if pooled:
        print("Probe fresh pooled")
        probe(train, pooled, verbose=False)
    if args.v2 and peak > 3:
        raise SystemExit("Single-feature gain above 3 percentage points")


if __name__ == "__main__":
    main()
