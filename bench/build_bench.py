"""Build the frozen OrderBench-IN v0 file with Python's standard library."""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bench.catalogues import HELD, TRAIN, COLUMNS, INFLECTIONS, SINGULAR, make_shop
from bench.speech import FRACTIONS, LANG, NUMBERS, REJECTS, VALUES, compact, number, say, script
from orderpatch.core import CLARIFY_REASONS, execute

SEED = 4617821
DEST = ROOT / "bench" / "orderbench_v0.jsonl"
# apply, clarify, reject, review queue
PLAN = {
    "new_catalogue": (210, 60, 30, 25),
    "counterfactual": (160, 240, 0, 15),
    "unseen_industry": (180, 45, 25, 20),
    "unseen_language": (144, 36, 20, 35),
    "noisy_transcript": (101, 19, 30, 30),
    "multi_turn": (180, 20, 0, 25),
}
STYLES = ("en", "hi", "kn", "ta", "mix", "en", "hir", "knr", "tar", "mix")
REASONS = sorted(CLARIFY_REASONS)
UNKNOWN = {"hi": "गट्ठर", "ta": "கட்டு", "kn": "ಕಟ್ಟು", "te": "కట్టలు", "mr": "गट्ठे"}


def shuffled(rng, options, count):
    pool = [options[i % len(options)] for i in range(count)]
    rng.shuffle(pool)
    return pool


def output(ops=None, clarify=None):
    decision = "apply" if ops else "clarify" if clarify else "reject"
    return dict(decision=decision, operations=ops or [], clarify=clarify,
                reject={"reason": "not_an_order"} if decision == "reject" else None)


def question(reason, cues, text):
    return dict(reason=reason, candidates=[c["item"]["sku"] for c in cues], question=text)


def operation(cue, kind, n=None, unit=None):
    op = dict(op=kind, sku=cue["item"]["sku"])
    if kind != "remove":
        op.update(qty=n, unit=unit)
    return op


def line(cue, qty):
    return dict(sku=cue["item"]["sku"], qty=qty)


def unit_text(cue, style, unit, qty):
    word = cue["words"][unit]
    if (word in SINGULAR) == (qty > 1):
        word = INFLECTIONS.get(style, {}).get(word, word)
    if style == "en" and qty != 1 and unit not in ("KGS", "DOZ"):
        word += "es" if word == "box" else "s"
    return word


def utter(rng, style, cue, action, n, unit, noisy=False, name=None, numeral=None):
    return say(rng, style, action, x=name or cue["name"],
               n=numeral or number(rng, style, n, noisy), u=unit_text(cue, style, unit, n))


def join(rng, style, parts):
    text = parts[0]
    for part in parts[1:]:
        glue = rng.choice([", ", " / ", "\n", " " + say(rng, style, "join") + " "])
        text += glue + part
    return text


def roughen(rng, style, message, variant):
    # Keep a recoverable reading. Never drop a negation, quantity or unit.
    text = re.sub(r"[,?!/\n×]+|\.(?!\d)", " ", message)
    words = text.split()
    if variant % 3 == 0:
        long = [i for i, w in enumerate(words) if w.isascii() and w.isalpha() and len(w) >= 5]
        if long:
            i = rng.choice(long)
            words[i] = words[i][:3] + " " + words[i][3:]
    elif variant % 3 == 1:
        i = rng.randrange(len(words))
        numbers = (NUMBERS[style] + " " + FRACTIONS[style] + " two three").split()
        if not any(ch.isdigit() for ch in words[i]) and words[i] not in numbers:
            words.insert(i, words[i])
    text = " ".join(words)
    if style == "en":
        text = re.sub(r"\b(two|four|eight|one|piece)\b",
                      lambda m: {"two": "to", "four": "for", "eight": "ate",
                                 "one": "won", "piece": "peace"}[m[0]], text, count=1)
    elif style in ("hir", "mix"):
        text = re.sub(r"\b(do|teen|chaar|peti|aur)\b",
                      lambda m: {"do": "doh", "teen": "tin", "chaar": "char",
                                 "peti": "pay tee", "aur": "or"}[m[0]], text, count=1)
    return say(rng, style, "filler") + " " + text


def change(rng, style, cue, current, kind, noisy=False, fraction=None):
    item = cue["item"]
    unit = rng.choice(list(item["units"])) if fraction is None else item["base_unit"]
    n = fraction or rng.choice((1, 2, 3, 4, 5, 6, 8, 10, 12))
    if kind == "fix":
        n = rng.choice((3, 4, 5, 6))
    if kind in ("remove", "set", "fix") or rng.random() < .34:
        # Ensure the previous value is observable and the edit changes it.
        old = rng.choice([i for i in (2, 4, 6, 10, 20, 48) if i != n * item["units"][unit]])
        current.append(line(cue, old))
    if kind == "remove":
        return say(rng, style, kind, x=cue["name"]), operation(cue, kind)
    text = utter(rng, style, cue, kind, n, unit, noisy)
    return text, operation(cue, "set" if kind == "fix" else kind, n, unit)


def apply_turn(rng, style, inp, cues, noisy, mode, fraction=None):
    parts, ops = [], []
    active = inp["current"]
    if mode == "cancel":
        active.extend(line(c, rng.randint(1, 10)) for c in rng.sample(cues, 3))
        return say(rng, style, mode), output([dict(op="cancel")])
    if mode == "repeat":
        active.append(line(cues[-1], 17))
        active = inp["previous"]
        active.append(line(cues[-2], 9))
        cues = cues[:-2]
        parts.append(say(rng, style, "repeat"))
        ops.append(dict(op="repeat_previous"))
    count = rng.choice((1, 1, 1, 2, 2, 3, 4, 5, 6, 7, 8)) if mode == "many" else 1
    if mode in ("repeat", "fix", "remove"):
        count = rng.choice((1, 1, 2, 3))
    targets = rng.sample(cues, count)
    if fraction:
        targets = [rng.choice([c for c in cues if c["item"]["base_unit"] in ("KGS", "MTR")])]
    edits = []
    for i, cue in enumerate(targets):
        kind = mode if i == 0 and mode not in ("many", "repeat") else rng.choice(("add", "add", "set", "remove"))
        text, op = change(rng, style, cue, active, kind, noisy, fraction)
        parts.append(text)
        ops.append(op)
        edits.append((cue["name"], kind, op.get("qty"), unit_text(cue, style, op["unit"], op["qty"])
                      if "unit" in op else None))
    rng.shuffle(active)
    if mode != "repeat" and rng.random() < .45:
        inp["previous"] = [line(c, rng.randint(1, 12)) for c in rng.sample(cues, 2)]
    message = join(rng, style, parts)
    if mode == "many" and count >= 4 and not noisy and count % 2 == 0:
        message = compact(style, edits)
    return message, output(ops)


def unresolved(rng, style, cues, absent_brand, reason, noisy, price=False):
    cue = cues[0]
    candidates = [cue]
    item = cue["item"]
    name = cue["name"]
    n = rng.choice((2, 3, 4, 6, 8))
    unit = cue["pack"]
    numeral = None
    if reason == "ambiguous_product":
        candidates = cues[:2]
        name = cue["family"]
    elif reason == "not_in_catalogue":
        candidates = []
        name = absent_brand[COLUMNS.get(style, 0)]
        if style not in COLUMNS:
            name += " " + cue["short"]
    elif reason == "ambiguous_quantity":
        numeral = say(rng, style, "range")
    elif reason == "missing_unit_conversion":
        unit = rng.choice([u for u in ("CTN", "BOX", "PAC", "BAG") if u not in item["units"]])
    if reason == "unknown_unit":
        text = say(rng, style, "add", x=name, n=number(rng, style, n, noisy),
                   u=UNKNOWN.get(style, "bundles" if style == "en" else "gathri"))
    elif reason == "ambiguous_quantity" and price:
        text = say(rng, style, "price", x=name)
    else:
        text = utter(rng, style, cue, "add", n, unit, noisy, name, numeral)
    return text, output(clarify=question(reason, candidates, say(rng, style, reason)))


def multi_turn(rng, style, inp, cues, absent, mode, extra_reason):
    a, b = rng.sample(cues[:2], 2)
    n = rng.choice((2, 3, 4, 6, 8))
    unit = a["pack"]
    params = dict(x=a["name"], y=b["name"], n=number(rng, style, n), u=unit_text(a, style, unit, n))
    ops = []
    if mode in ("first", "second"):
        q = question("ambiguous_product", [a, b], say(rng, style, "pick", **params))
        target = a if mode == "first" else b
        ops.append(operation(target, "add", n, unit))
    elif mode == "answer":
        q = question("unknown_unit", [a], say(rng, style, "unit", **params))
        unit = rng.choice(list(a["item"]["units"]))
        params["u"] = unit_text(a, style, unit, n)
        ops.append(operation(a, "add", n, unit))
    else:
        q = question("ambiguous_quantity", [a], say(rng, style, "confirm", **params))
        inp["current"].append(line(a, 7))
        if mode == "yes":
            ops.append(operation(a, "set", n, unit))
    inp["pending"] = q
    parts = [say(rng, style, mode, **params)]
    if extra_reason:
        # A new unresolved request blocks the entire turn, including the answer.
        text, out = unresolved(rng, style, cues[2:], absent, extra_reason, False)
        parts.append(text)
    else:
        if mode == "no" or rng.random() < .55:
            text, op = change(rng, style, rng.choice(cues[2:]), inp["current"],
                              rng.choice(("add", "set", "remove")))
            parts.append(text)
            ops.append(op)
        out = output(ops)
    return join(rng, style, parts), out


def record(split, style, inp, text, out, group=None):
    inp["message"] = text
    return dict(id=None, split=split, group=group, industry=inp["business"]["industry"],
                language=LANG[style if style in LANG else style[:-1]],
                script=script(text), needs_human_review=False, input=inp, output=out)


def counterfactual(rng, style, industry, number_id, group):
    inp, cues, spares = make_shop(rng, industry, style, number_id)
    a, b = cues[:2]
    unit = a["pack"]
    factors = [c["item"]["units"][unit] for c in (a, b)]
    if factors[0] == factors[1]:
        b["item"]["units"][unit] += rng.choice((1, 2, 4))
    qty = rng.randint(2, 9)
    message = utter(rng, style, a, "add", qty, unit, name=a["family"])
    ids = iter(rng.sample(range(10000, 100000), len(cues) * 5))
    for matching, reason in [
        ([0], None), ([1], None), ([0, 1], "ambiguous_product"),
        ([rng.randrange(2)], "missing_unit_conversion"), ([], "not_in_catalogue"),
    ]:
        shop, items = deepcopy((inp, cues))
        for cue in items:
            cue["item"]["sku"] = f"S{next(ids)}"
        for i, cue in enumerate(items[:2]):
            item = cue["item"]
            if i not in matching:
                # Relabel the distractor. Keep stock count, size and trade unit fixed.
                old, new = cue["brand"], spares[i]
                item["name"] = item["name"].replace(old[0], new[0])
                for src, dst in zip(old, new):
                    item["aliases"] = [s.replace(src, dst) for s in item["aliases"]]
            elif reason == "missing_unit_conversion":
                del item["units"][unit]
        rng.shuffle(shop["catalogue"])
        candidates = [items[i] for i in matching]
        if reason:
            out = output(clarify=question(reason, candidates, say(rng, style, reason)))
        else:
            out = output([operation(candidates[0], "add", qty, unit)])
        assert {c["item"]["sku"] for c in candidates} == {
            p["sku"] for p in shop["catalogue"] if a["family"] in p["aliases"]}
        yield record("counterfactual", style, shop, message, out, group)


def ordinary(rng, split, start):
    apply, clarify, reject, _ = PLAN[split]
    count = apply + clarify + reject
    noisy = split == "noisy_transcript"
    styles = ("mr", "te", "mrr", "ter") if split == "unseen_language" else STYLES
    industries = HELD if split == "unseen_industry" else TRAIN
    sectors = shuffled(rng, industries, count)
    modes = shuffled(rng, ("add", "add", "set", "fix", "many", "many", "many",
                           "remove", "repeat", "repeat", "cancel"), apply)
    reasons = shuffled(rng, REASONS, clarify)
    # The extra request is about a different product, not another size pair.
    extra = shuffled(rng, [r for r in REASONS if r != "ambiguous_product"], clarify)
    replies = shuffled(rng, ("first", "second", "answer", "yes", "no"), count)
    reject_index = Counter()
    fractions = list(VALUES)
    context = random.Random(SEED + start)
    for i in range(count):
        industry = sectors[i]
        style = styles[i % len(styles)]
        fraction = None
        if split == "new_catalogue" and style == "hir" and fractions and industry in ("grocery", "textiles"):
            fraction = fractions.pop()
        inp, cues, unused = make_shop(rng, industry, style, start + i)
        if fraction:
            while not any(c["item"]["base_unit"] in ("KGS", "MTR") for c in cues):
                inp, cues, unused = make_shop(rng, industry, style, start + i)
        if split == "multi_turn":
            reason = extra[i - apply] if i >= apply else None
            text, out = multi_turn(rng, style, inp, cues, unused[0], replies[i], reason)
        elif i < apply:
            mode = "add" if fraction else modes[i]
            measurable = any(c["item"]["base_unit"] in ("MTR", "KGS") for c in cues)
            if not fraction and measurable and mode in ("add", "set") and rng.random() < .4:
                fraction = rng.choice(VALUES)
            text, out = apply_turn(rng, style, inp, cues, noisy, mode, fraction)
        elif i < apply + clarify:
            reason = reasons[i - apply]
            text, out = unresolved(rng, style, cues, unused[0], reason, noisy, i % 2 == 0)
            if rng.random() < .42:
                other, _ = change(rng, style, cues[-1], inp["current"], "add", noisy)
                text = join(rng, style, rng.sample([text, other], 2))
        else:
            variants = REJECTS[style]
            index = (reject_index[style] + list(PLAN).index(split) * 2) % len(variants)
            reject_index[style] += 1
            text, out = variants[index].format(x=cues[0]["name"]), output()
        if noisy:
            text = roughen(rng, style, text, i)
        add_context(context, inp, out)
        yield record(split, style, inp, text, out)


def add_context(rng, inp, out):
    """Add untouched lines, including on turns that must leave the draft alone."""
    excluded = {op.get("sku") for op in out["operations"]}
    for q in (inp["pending"], out["clarify"]):
        if q:
            excluded.update(q["candidates"])
    excluded.update(p["sku"] for p in inp["current"])
    available = [p["sku"] for p in inp["catalogue"] if p["sku"] not in excluded]
    if available and rng.random() < (.85 if out["decision"] != "apply" else .38):
        for sku in rng.sample(available, min(len(available), rng.randint(1, 4))):
            inp["current"].append(dict(sku=sku, qty=rng.randint(1, 18)))
        rng.shuffle(inp["current"])
    if not inp["previous"] and rng.random() < .48:
        inp["previous"] = [dict(sku=p["sku"], qty=rng.randint(1, 20))
                           for p in rng.sample(inp["catalogue"], rng.randint(1, 4))]


def difficulty(row):
    inp, out = row["input"], row["output"]
    message = inp["message"]
    # Prefer code switches, corrections, local numerals and compound edits.
    score = 3 * (row["script"] == "mixed") + (row["language"] != "english")
    score += 2 * any(c.isdecimal() and not c.isascii() for c in message)
    score += 2 * (len(out["operations"]) > 1) + int(len(message.split()) > 15)
    score += 4 * bool(re.search(r"nahi|अरे|नहीं|ಅಲ್ಲ|இல்ல|కాదు|नाही|sorry|kaadu|alla|illa|do-teen|12 wala", message))
    score += 4 * any(op.get("qty") in VALUES for op in out["operations"])
    score += 2 * (out["decision"] == "clarify")
    return score


def build():
    rng = random.Random(SEED)
    rows = []
    for split, (apply, clarify, reject, review) in PLAN.items():
        if split == "counterfactual":
            batch = []
            for i, industry in enumerate(shuffled(rng, TRAIN, 80)):
                batch.extend(counterfactual(rng, STYLES[i % len(STYLES)], industry,
                                            len(rows) + i, f"CF{i+1:03}"))
        else:
            batch = list(ordinary(rng, split, len(rows)))
        rng.shuffle(batch)
        reviewed_groups = set()
        for row in sorted(batch, key=difficulty, reverse=True):
            if not review:
                break
            if row["group"] and row["group"] in reviewed_groups:
                continue
            reviewed_groups.add(row["group"])
            row["needs_human_review"] = True
            review -= 1
        assert not review
        assert Counter(r["output"]["decision"] for r in batch) == Counter(
            apply=apply, clarify=clarify, reject=reject)
        rows.extend(batch)
    rng.shuffle(rows)
    # Do not expose the generation sequence (which includes decision blocks).
    business_ids = {}
    opaque_ids = iter(rng.sample(range(100000, 1000000), len(rows)))
    groups = defaultdict(list)
    for i, row in enumerate(rows, 1):
        row["id"] = f"OB{i:04}"
        inp = row["input"]
        old_id = inp["business"]["id"]
        if old_id not in business_ids:
            business_ids[old_id] = f"OB{next(opaque_ids)}"
        inp["business"]["id"] = business_ids[old_id]
        cat = {p["sku"]: p for p in inp["catalogue"]}
        assert 8 <= len(cat) == len(inp["catalogue"]) <= 24
        assert all(p["units"][p["base_unit"]] == 1 for p in cat.values())
        assert all(line["sku"] in cat for line in inp["current"] + inp["previous"])
        assert bool(inp["pending"]) == (row["split"] == "multi_turn")
        result = execute(inp, row["output"])
        assert result.decision == row["output"]["decision"]
        if row["group"]:
            groups[row["group"]].append((row, result))
    assert len(groups) == 80
    for group in groups.values():
        assert len(group) == 5 and len({r["input"]["message"] for r, _ in group}) == 1
        assert Counter(res.clarify_reason for _, res in group) == {
            None: 2, "missing_unit_conversion": 1, "ambiguous_product": 1, "not_in_catalogue": 1}
        assert len({q for _, res in group for q in res.final.values()}) == 2
    assert len(rows) == 1500 and sum(r["needs_human_review"] for r in rows) == 150
    return rows


if __name__ == "__main__":
    cases = build()
    with DEST.open("w", encoding="utf-8", newline="") as stream:
        for case in cases:
            stream.write(json.dumps(case, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")
    for name in PLAN:
        subset = [c for c in cases if c["split"] == name]
        print(f"{name:20} {len(subset):4}  review {sum(c['needs_human_review'] for c in subset):2}")
    print(f"Total {len(cases)}", dict(Counter(c["output"]["decision"] for c in cases)))
