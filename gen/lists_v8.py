"""Compact orders and controlled counterexamples. All references come from the shop."""
from hashlib import sha1
import json
import random

from gen.build_v7 import ABSENT, AMBIG, MISSING, UNKNOWN, FORMS, L, S, TRAIN_LANGS, builder, v5
from gen.balance import Plan
from gen.pools import BRANDS, TRAIN_INDUSTRIES, product_spec
from orderpatch.core import execute
from orderpatch.prompt import build_prompt, PROMPT_VERSION
from orderpatch.validate import validate_input

KINDS = ("binding", "absent", "boundary")
VARIANTS = {"dahi": "dahee", "cheeni": "chini", "paneer": "panir", "chawal": "chaawal",
            "atta": "aata", "sabun": "saabun", "pankha": "pankhaa"}


def register(shop, rng):
    # Register both spellings before any messages are sampled. "dhai" can mean 2.5.
    cat = shop["catalogue"]
    if shop["business"]["industry"] == "grocery" and len(cat) < 24:
        brand = rng.choice(BRANDS)
        cat.insert(0, dict(sku=v5.B.sku_id(rng, {p["sku"] for p in cat}), name=brand + " Curd loose",
                           base_unit="KGS", units={"KGS": 1}, aliases=["dahi", "curd", "दही"]))
    for p in cat:
        for word, other in VARIANTS.items():
            if word in p["aliases"] and other not in p["aliases"]:
                p["aliases"].append(other)
    shop["unit_aliases"]["kgs"] = "KGS"


def sample(rng, lang, kind):
    shop = v5.make_shop(rng, rng.choice(TRAIN_INDUSTRIES), lang)
    cat = shop["catalogue"]
    if len(cat) < 8:
        return
    if kind == "list":
        register(shop, rng)
    # Use a brand plus generic alias for the absent substitution. Keep real
    # brands in the shop even when a particular brand/product combination is absent.
    choices = []
    for p in cat:
        refs = [r for r in v5.B.unique_refs(cat, p) if all(t.isalpha() for t in r.split())
                and len(r.split()) <= 2 and not r.endswith(" wala")]
        if not refs:
            continue
        if kind == "absent" and not choices:
            ref = p["name"].split()[0].lower() + " " + product_spec(shop["business"]["industry"], p)[4][0]
            if ref not in refs:
                continue
            others = sorted({x["name"].split()[0].lower() for x in cat} -
                            {x["name"].split()[0].lower() for x in cat if ref.split()[1] in x["aliases"]})
            if not others:
                continue
            absent = rng.choice(others) + " " + ref.split()[1]
            if any(absent in x["aliases"] or absent in x["name"].lower() for x in cat):
                continue
        else:
            ref = min(refs, key=lambda s: len(s.split()) + rng.random())
        choices.append((p, ref))

    if kind == "list":
        n = rng.choices(range(4, 9), [6, 5, 3, 2, 1])[0]
    elif kind == "binding":
        n = rng.randint(2, 8)
    else:
        n = rng.randint(1, 4)
    if len(choices) < n:
        return
    selected = choices[:n]
    if kind == "list":
        for p in cat:
            p["aliases"].extend([a.removesuffix("cheeni") + "chini"
                                 for a in p["aliases"] if a.endswith(" cheeni")])
    st = S.history(shop, rng)
    used = {p["sku"] for p, _ in selected}
    st["current"] = [x for x in st["current"] if x["sku"] not in used]
    quantities = rng.sample(range(1, 31), n)
    if kind == "binding" and rng.random() < .5:
        quantities[:2] = rng.sample([3, 8, 9, 19], 2)
    parts, ops = [], []
    for j, (p, ref) in enumerate(selected):
        code = rng.choice(list(p["units"]))
        bare = p["base_unit"] in ("PCS", "PAC", "SET", "BTL") and rng.random() < .62
        if kind == "binding" and j < 2 and rng.random() < .7:
            bare = False
            code = rng.choice(list(p["units"])[1:] or [code])
        if bare:
            code = p["base_unit"]
        q = quantities[j]
        if kind == "list" and not bare and p["base_unit"] != "LTR" and rng.random() < .55:
            fractions = [v for v in (.25, .5, .75, 1.25, 1.5, 1.75, 2.25, 2.5, 2.75, 3.5) if
                         (p["base_unit"] in ("KGS", "MTR") or not (v * p["units"][code]) % 1)]
            if fractions:
                q = rng.choice(fractions)
        unit = "" if bare else S.unit_word(shop, code, lang, rng)
        if shop["unit_aliases"].get(unit, code) != code or " " in unit:
            return
        amount = str(q)
        if kind != "list" and rng.random() < .4:
            single = [w for w in v5.WORDS[lang][q] if " " not in w]
            if single:
                amount = rng.choice(single)
        parts.append((ref, amount, unit))
        ops.append(dict(op="add", sku=p["sku"], qty=q, unit=code))

    order = rng.sample(range(n), n)
    greeting = rng.choice([g for g in L.GREET[lang] if g]) if lang.endswith("_native") else ""
    sep = rng.choice([", ", "\n"])

    def render(out):
        text = sep.join(" ".join(filter(bool, parts[j])) for j in order)
        msg = (greeting + "\n" if greeting else "") + text
        return v5.B.build_input(shop, st, msg), out

    result = [render(v5.B.out_apply([ops[j] for j in order]))]
    p, ref = selected[0]
    _, amount, unit = parts[0]
    if kind == "binding":
        # Same products, units and numeral multiset. Only binding changes.
        amounts = [parts[1][1], amount]
        for j in (0, 1):
            parts[j] = (parts[j][0], amounts[j], parts[j][2])
            ops[j] = dict(ops[j], qty=quantities[1-j])
        result.append(render(v5.B.out_apply([ops[j] for j in order])))
    elif kind in ("absent", "boundary"):
        reason = ABSENT if kind == "absent" else rng.choice([MISSING, UNKNOWN, AMBIG])
        if reason == ABSENT:
            parts[0] = (absent, amount, unit)
        elif reason == AMBIG:
            parts[0] = (ref, f"{quantities[0]}-{quantities[0]+1}", unit)
        else:
            if reason == MISSING:
                options = [w for w, u in shop["unit_aliases"].items()
                           if u in ("BOX", "PAC", "CTN", "BAG") and u not in p["units"] and " " not in w]
            else:
                options = [w for w in FORMS[lang][2].split() if w not in shop["unit_aliases"]]
            if not options:
                return
            parts[0] = (ref, amount, rng.choice(options))
        question = S.R.question(lang, reason, p=absent if reason == ABSENT else p["name"], base=p["base_unit"])
        result.append(render(v5.B.out_clarify(reason, [] if reason == ABSENT else [p["sku"]], question)))
    return result


def reserve(tag, seed, banned, pairs, lists=0, plan=None):
    rng = random.Random(seed)
    duplicate = builder.duplicate_check(banned)
    rows, seen, messages = [], set(), set()
    for i in range(pairs + lists):
        kind = KINDS[i % 3] if i < pairs else "list"
        lang = TRAIN_LANGS[i % len(TRAIN_LANGS)]
        for _ in range(3000):
            built = sample(rng, lang, kind)
            if not built:
                continue
            shop = built[0][0]["business"]["id"]
            texts = {builder.norm(x["message"]) for x, _ in built}
            if shop in seen or texts & messages or len(texts) != len(built) or any(map(duplicate, texts)):
                continue
            if not all(S.valid_wording(x, lang) for x, _ in built):
                continue
            if plan is None or Plan.accept(plan, "apply", built):
                break
        else:
            raise RuntimeError((tag, i, kind))
        seen.add(shop)
        messages.update(texts)
        for inp, out in built:
            validate_input(inp)
            execute(inp, out)
            prompt = build_prompt(inp)
            completion = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
            row = dict(prompt=prompt, completion=completion, category=out["decision"],
                       industry=inp["business"]["industry"], lang=lang, group=None,
                       prompt_version=PROMPT_VERSION, id=sha1((tag + prompt + completion).encode()).hexdigest()[:12])
            if kind == "list":
                row["compact"] = True
            else:
                row.update(pair=f"{tag}-{i}", error_class=kind)
            rows.append(row)
    return rows
