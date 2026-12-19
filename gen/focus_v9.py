"""Whole v9 families. The planner charges every member before accepting a draw."""
from collections import Counter
from hashlib import sha1
import json
import random

from gen.balance import Plan
from gen.build_v7 import ABSENT, AMBIG, TIE, UNKNOWN, MISSING, S, builder, v5, v6
from gen.language_v9 import FRAMES, QUESTIONS
from gen.pools import BRANDS, PRODUCTS, TRAIN_INDUSTRIES, TRAIN_LANGS, product_spec
from orderpatch.core import execute
from orderpatch.numerals import NUM_WORDS
from orderpatch.prompt import PROMPT_VERSION, build_prompt
from orderpatch.validate import validate_input

NEW = tuple(QUESTIONS)
WEIGHTED = (*TRAIN_LANGS, *NEW, *NEW, *NEW, *NEW)
# Counts of cycles through WEIGHTED, followed by additional unit contrasts per new tag.
CYCLES = {"ninebase": (6, 16, 3, 12), "nineextra": (2, 8, 1, 4), "nine": (2, 8, 2, 4),
          "ninedev": (1, 2, 1, 1)}
UNITS = {"PCS": "pcs", "PAC": "pack", "SET": "sets", "BTL": "bottle",
         "BOX": "box", "CTN": "carton", "BAG": "bag", "DOZ": "dozen", "BDL": "bundle"}
LOCAL = {"mr_native": ("नग", "बॉक्स", "कार्टन"), "mr_roman": ("nag", "box", "carton"),
         "te_native": ("పీసులు", "బాక్స్", "కార్టన్"), "te_roman": ("pcs", "box", "carton")}


def question(lang, reason, names):
    if lang in NEW:
        index = (TIE, ABSENT, AMBIG, UNKNOWN, MISSING).index(reason)
        return QUESTIONS[lang][index].format(" / ".join(names))
    return S.R.question(lang, reason, names=names)


def number(lang, q):
    return NUM_WORDS["hi_roman" if lang == "mixed" else lang][q]


def measure(shop, lang, item, q, rng, *, bare=False, pack=False, digits=False):
    code = item["base_unit"]
    if pack:
        options = [u for u in item["units"] if u != code and u in UNITS]
        if options:
            code = rng.choice(options)
    word = str(q) if digits else number(lang, q)
    if not bare:
        names = [w for w, u in shop["unit_aliases"].items() if u == code and " " not in w]
        word += " " + rng.choice(names)
    return word, dict(op="add", sku=item["sku"], unit=code, qty=q)


def target(shop, n, rng):
    """Only a generic product with distinct qualifying brands and exactly n hits."""
    cat = shop["catalogue"]
    choices = []
    for ref, ids in v5.B.shared_refs(cat).items():
        if len(ids) != n:
            continue
        hits = [p for p in cat if p["sku"] in ids]
        if len({p["name"].split()[0] for p in hits}) != n:
            continue
        if all(p["base_unit"] in v6.COUNTED and
               ref == product_spec(shop["business"]["industry"], p)[4][0] for p in hits):
            choices.append((ref, hits))
    if choices:
        return rng.choice(choices)


def products(shop, st, lang, i, rng, picks=False, dev=False):
    frame = FRAMES[lang]
    cat = shop["catalogue"]
    choice = target(shop, 3 if picks and i % 2 else 2, rng)
    if not choice:
        return
    ref, hits = choice
    rng.shuffle(hits)
    item = hits[0]
    ids = sorted(p["sku"] for p in hits)
    names = [p["name"] for p in hits]
    qualified = item["name"].split()[0].lower() + " " + ref
    if qualified not in v5.B.unique_refs(cat, item):
        return
    st["current"] = [x for x in st["current"] if x["sku"] not in ids]
    qty, op = measure(shop, lang, item, rng.randint(1, 30), rng, bare=rng.random() < .55)
    # Include a line which must wait for the entire request to resolve.
    suffix, extra = "", []
    followup = picks and (dev or rng.random() < .65)
    if rng.random() < .55 or followup:
        live = {x["sku"] for x in st["current"]}
        choices = [p for p in cat if p not in hits and p["sku"] not in live and p["base_unit"] in v6.COUNTED]
        if not choices:
            return
        p = rng.choice(choices)
        m, edit = measure(shop, lang, p, rng.randint(1, 30), rng, bare=rng.random() < .5)
        suffix = ", " + p["name"] + " " + m
        extra.append(edit)

    def order(name):
        line = f"{name} {qty}" if i % 2 else f"{qty} {name}"
        return frame.order.format(line) + suffix

    ask = question(lang, TIE, names)
    if picks:
        # The answer indexes the question. Candidate IDs stay sorted.
        prior = order(ref)
        reply_extra = ""
        if followup:
            prior = prior.removesuffix(suffix)
            reply_extra = suffix
        st["pending"] = dict(message=prior, question=ask, candidates=ids, reason=TIE)
        result = []
        for kind, j in (("first", 0), ("second", 1), ("last", len(ids)-1), ("option", rng.randrange(len(ids)))):
            text = frame.picks[("first", "second", "last", "option").index(kind)].format(j+1)
            if lang == "ta_roman" and len(ids) == 2 and kind == "last" and i % 4 == 2:
                text = "pinnadi sonnadhu"
            chosen = dict(op, sku=hits[j]["sku"])
            result.append((kind, text + reply_extra, v5.B.out_apply([chosen, *extra])))
        return result

    brands = {p["name"].split()[0] for p in cat}
    if i % 3 == 0:
        # A product type missing entirely, using the shop's own industry.
        absent = rng.choice(PRODUCTS[shop["business"]["industry"]])[4][0]
        if any(absent in p["name"].lower() or any(absent in a for a in p["aliases"]) for p in cat):
            return
    else:
        pool = (brands if i % 3 == 1 else set(BRANDS) - brands) - {s.split()[0] for s in names}
        if not pool:
            return
        absent = rng.choice(sorted(pool)).lower() + " " + ref
    if any(absent in p["aliases"] or absent in p["name"].lower() for p in cat):
        return
    return [("match", order(qualified), v5.B.out_apply([op, *extra])),
            ("tie", order(ref), v5.B.out_clarify(TIE, ids, ask)),
            ("absent", order(absent), v5.B.out_clarify(ABSENT, [], question(lang, ABSENT, [absent])))]


def edits(shop, st, lang, i, rng):
    frame = FRAMES[lang]
    cat = shop["catalogue"]
    pool = [p for p in cat if p["base_unit"] in v6.COUNTED]
    if len(pool) < 3:
        return
    first, second, spare = rng.sample(pool, 3)
    # Cycle contexts independently of the four cue families.
    repeat, double = (i // 4) % 2, (i // 8) % 2
    live = "previous" if repeat else "current"
    st[live] = [dict(sku=spare["sku"], qty=rng.randint(1, 12))]
    if repeat:
        st["current"] = [dict(sku=second["sku"], qty=31)]
    cues = i % 4, (i + i // 4) % 4
    qty = 5 if i % 32 == 3 else (i * 7 + 1) % 30 + 1

    def line(product, q, index, fixed=False):
        ref = product["name"].split()[0].lower() + " " + product_spec(shop["business"]["industry"], product)[4][0]
        if ref not in v5.B.unique_refs(cat, product) or rng.random() < .35:
            ref = product["name"]
        old = 2 if fixed else rng.choice([n for n in range(1, 16) if n != q])
        bare = rng.random() < .5
        m, op = measure(shop, lang, product, q, rng, bare=bare, pack=not bare and rng.random() < .7,
                        digits=fixed or (lang not in NEW and rng.random() < .35))
        st[live].append(dict(sku=product["sku"], qty=old * product["units"][op["unit"]]))
        fields = dict(p=ref, m=m, old=number(lang, old))
        return {kind: (templates[index].format(**fields), dict(op, op=kind))
                for kind, templates in (("add", frame.add), ("set", frame.total))}

    changing = line(first, qty, cues[0], i % 32 == 3)
    other = line(second, rng.randint(1, 30), cues[1])[rng.choice(("add", "set"))] if double else None
    reverse = rng.random() < .5
    result = []
    for kind, part in changing.items():
        parts = [part]
        if other:
            parts.insert(0 if reverse else 1, other)
        msg = f" {frame.join} ".join(t for t, _ in parts)
        ops = [op for _, op in parts]
        if repeat:
            msg = frame.repeat + ", " + msg
            ops.insert(0, dict(op="repeat_previous"))
        result.append((kind, msg, v5.B.out_apply(ops)))
    return result


def boundaries(shop, st, lang, i, rng):
    """Vary other clarification reasons alongside product contrasts in the new languages."""
    pool = [p for p in shop["catalogue"] if p["base_unit"] == "PCS"]
    if not pool:
        return
    p = rng.choice(pool)
    sku = p["sku"]
    st["current"] = [x for x in st["current"] if x["sku"] != sku]
    q = rng.randint(1, 29)
    amount = number(lang, q)
    units = shop["unit_aliases"]
    missing = [w for w, code in units.items() if code in ("CTN", "BOX", "BAG") and code not in p["units"]]
    if not missing:
        return
    unknown = rng.choice(["trays", "crates", "pallets"])
    assert unknown not in units
    rows = []
    for role, text in (("bare", amount), (AMBIG, f"{q}-{q+1}"), (UNKNOWN, amount + " " + unknown),
                       (MISSING, amount + " " + rng.choice(missing))):
        msg = FRAMES[lang].order.format(p["name"] + " " + text)
        out = (v5.B.out_apply([dict(op="add", sku=sku, qty=q, unit="PCS")]) if role == "bare"
               else v5.B.out_clarify(role, [sku], question(lang, role, [p["name"]])))
        rows.append((role, msg, out))
    return rows


def reserve(plan, tag, seed, banned):
    rng = random.Random(seed + 30000)
    duplicate = builder.duplicate_check(banned)
    dev = tag.endswith("dev")
    rows, seen = [], set()
    for kind, count in zip(("catalogue", "edit", "pick", "boundary"), CYCLES[tag], strict=True):
        langs = NEW if dev or kind == "boundary" else WEIGHTED
        index = Counter()
        for lang in langs * count:
            i = index[lang]
            index[lang] += 1
            for _ in range(1200):
                shop = v5.make_shop(rng, rng.choice(TRAIN_INDUSTRIES), "en" if lang in NEW else lang)
                business = shop["business"]["id"]
                if business in seen or len(shop["catalogue"]) < 8:
                    continue
                if lang in NEW:
                    shop["unit_aliases"].update(dict(zip(LOCAL[lang], ("PCS", "BOX", "CTN"))))
                st = S.history(shop, rng, .7, .5)
                if kind == "edit":
                    group = edits(shop, st, lang, i, rng)
                elif kind == "boundary":
                    group = boundaries(shop, st, lang, i, rng)
                else:
                    group = products(shop, st, lang, i, rng, kind == "pick", dev)
                if not group:
                    continue
                built = [(v5.B.build_input(shop, st, msg), out) for _, msg, out in group]
                if any(not S.valid_wording(inp, lang) or any(map(duplicate, builder.messages(inp))) for inp, _ in built):
                    continue
                if Plan.accept(plan, "clarify", built):
                    if kind == "pick":
                        plan.pending -= len(built)
                    break
            else:
                raise RuntimeError((tag, kind, lang, i, plan.left))
            seen.add(business)
            for (role, _, _), (inp, out) in zip(group, built, strict=True):
                validate_input(inp)
                execute(inp, out)
                prompt = build_prompt(inp)
                completion = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
                rows.append(dict(prompt=prompt, completion=completion, lang=lang, group=None,
                                 industry=shop["business"]["industry"], focus=kind, variant=role,
                                 category="multiturn" if kind == "pick" else out["decision"],
                                 prompt_version=PROMPT_VERSION,
                                 id=sha1((tag + prompt + completion).encode()).hexdigest()[:12]))
    return rows
