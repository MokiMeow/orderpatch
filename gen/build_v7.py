"""V6 curriculum with matched orders debited from the same length and label quotas."""
from contextlib import contextmanager
from hashlib import sha1
import json
import random
import re
from unittest.mock import patch

from gen import build_v6 as v6
from gen.balance import Plan
from gen.build_v6 import L, S, builder, read, save, v4, v5
from gen.pools import TRAIN_LANGS, product_spec, unit_words
from orderpatch.core import execute
from orderpatch.prompt import build_prompt, PROMPT_VERSION
from orderpatch.validate import validate_input

STAGES = [(n, seed + 1003, tag.replace("six", "seven"), curriculum, sets)
          for (n, seed, tag, curriculum), sets in zip(v6.STAGES, (112, 32, 48))]
DEV_SEED = 8023
# One token occupies the same slot as the unit. Include local and code-switched forms.
FORMS = {
    "en": ("wala", "size", "crates pallets trays bales"),
    "mixed": ("wala", "ka", "gaddi tokri katta bori"),
    "hi_roman": ("wala", "ka", "tokri gattha katta gaddi"),
    "hi_native": ("वाला", "का", "गट्ठे टोकरी कट्टे गड्डी"),
    "kn_roman": ("wala", "size", "kattu butti cheela moote"),
    "kn_native": ("ವಾಲಾ", "ಸೈಜ್", "ಕಟ್ಟು ಬುಟ್ಟಿ ಚೀಲ ಮೂಟೆ"),
    "ta_roman": ("wala", "size", "kattu koodai pai moottai"),
    "ta_native": ("வாலா", "சைஸ்", "கட்டு கூடை பை மூட்டை"),
}
SIZED = re.compile(r" (\d+)(?:kg|g|ml|L|W|mm|cc)$")
DIMENSION = re.compile(r"(?<![\w.])(\d+)(?:kg|g|ml|L|W|mm|cc|cm|in|oz|ft|V|A|m)\b")
MISSING = "missing_unit_conversion"
UNKNOWN = "unknown_unit"
AMBIG = "ambiguous_quantity"
TIE = "ambiguous_product"
ABSENT = "not_in_catalogue"


def candidates(shop):
    """A brand-qualified reference is unique. Dropping the brand creates a real tie."""
    cat = shop["catalogue"]
    sizes = [int(n) for p in cat for n in DIMENSION.findall(p["name"])]
    for item in cat:
        size = SIZED.search(item["name"])
        if not size or item["base_unit"] not in v6.COUNTED or len(item["units"]) < 2:
            continue
        brand = item["name"].split()[0].lower()
        generic = product_spec(shop["business"]["industry"], item)[4][0]
        ref = f"{brand} {generic}"
        tied = [p for p in cat if generic in p["aliases"]]
        if len(tied) < 2 or ref not in v5.B.unique_refs(cat, item):
            continue
        others = sorted({p["name"].split()[0].lower() for p in cat}
                        - {p["name"].split()[0].lower() for p in tied})
        if others and int(size[1]) > 1 and sizes.count(int(size[1])) == 1:
            yield item, int(size[1]), generic, ref, tied, others


def family(rng, lang, index):
    industry = rng.choice(["grocery", "restaurant_supply", "electrical", "auto_spares"])
    shop = v5.make_shop(rng, industry, lang)
    cat, units = shop["catalogue"], shop["unit_aliases"]
    if len(cat) < 8:
        return
    S.add_short_names(shop, rng, lang)
    choices = list(candidates(shop))
    if not choices:
        return
    item, size, generic, ref, tied, others = rng.choice(choices)
    sku, base = item["sku"], item["base_unit"]
    absent = rng.choice(others) + " " + generic
    if any(absent in p["aliases"] or absent in p["name"].lower() for p in cat):
        return
    marker = FORMS[lang][index % 2]
    unknown = rng.choice(FORMS[lang][2].split())
    if unknown in units:
        return
    # Vary the missing code by shop. Include missing factors for ordinary pack types.
    pack = rng.choice(list(item["units"])[1:])
    missing = rng.choice([u for u in ("CTN", "BOX", "PAC", "BAG") if u not in (base, pack)])
    item["units"].pop(missing, None)
    for w in unit_words(missing, lang) + unit_words(missing, "en"):
        units.setdefault(w, missing)
    if unknown in units:
        unknown = next(w for w in FORMS[lang][2].split() if w not in units)
    shop["unit_aliases"] = dict(sorted(units.items()))
    labelled = {int(n) for p in cat for n in DIMENSION.findall(p["name"])}
    n = rng.choice([q for q in range(2, 21) if q not in labelled])
    # Contrast small integers with teen counts and divisible half packs.
    other = rng.choice([q for q in (2, 3, 4, 5, 9, 12, 19) if q != n])

    def spell(q):
        words = [w for w in v5.WORDS[lang][q] if " " not in w]
        return rng.choice(words) if words and rng.random() < .7 else L._digits(lang, q)

    qty = spell(n)

    def measure(code):
        word = S.unit_word(shop, code, lang, rng)
        return L._measure(lang, qty, word).split()[-1]

    sold, unavailable = measure(pack), measure(missing)
    if units.get(sold) != pack or units.get(unavailable) != missing:
        return
    st = S.history(shop, rng, p_cur=.75, p_prev=.55)
    st["current"] = [ln for ln in st["current"] if ln["sku"] != sku]
    active = rng.random() < .5
    if active:
        st["current"].append(dict(sku=sku, qty=rng.randint(22, 35)))
    action = "set" if active else "add"
    frame = rng.choice([t for t in L._ORDER[lang][0] if "tomorrow" not in t and "kal ke" not in t])
    if rng.random() < .5:
        frame = rng.choice(L.GREET[lang]) + " " + frame
    # The same unambiguous neighbour is blocked by every clarification.
    extra, suffix = [], ""
    if rng.random() < .46:
        pool = [p for p in cat if p not in tied and p["sku"] not in {l["sku"] for l in st["current"]}]
        if not pool:
            return
        p = rng.choice(pool)
        code = p["base_unit"]
        count = rng.randint(2, 10)
        u = S.unit_word(shop, code, lang, rng)
        amount = L._measure(lang, str(count), u)
        suffix = rng.choice([", ", "\n"]) + p["name"] + " " + amount
        extra.append(dict(op="add", sku=p["sku"], qty=count, unit=code))

    # Some ordinary words are unknown only at this shop. The same word can
    # be sold or unconvertible elsewhere. Never unregister the neighbour's unit.
    if index % 3 == 1:
        alternatives = [w for w, code in shop["unit_aliases"].items()
                        if code in (missing, pack) and w not in (sold, unavailable)
                        and w.upper() not in S.KNOWN_UNITS and " " not in w and w not in suffix.split()]
        if alternatives:
            unknown = alternatives[n % len(alternatives)]
            del shop["unit_aliases"][unknown]

    rows = []

    def emit(role, text, *, q=n, code=base, op=action, problem=None):
        msg = frame.format(x=text).strip() + suffix
        inp = v5.B.build_input(shop, st, msg)
        if problem:
            hits = [] if problem == ABSENT else tied if problem == TIE else [item]
            question = S.R.question(lang, problem, p=absent if not hits else item["name"],
                                    names=[p["name"] for p in hits], base=base)
            out = v5.B.out_clarify(problem, sorted(p["sku"] for p in hits), question)
        else:
            out = v5.B.out_apply([dict(op=op, sku=sku, qty=q, unit=code), *extra])
        rows.append((role, inp, out))

    stem = f"{ref} {qty}"
    emit("bare", stem)
    emit("missing", f"{stem} {unavailable}", problem=MISSING)
    emit("unknown", f"{stem} {unknown}", problem=UNKNOWN)
    emit("ambiguous", f"{stem} {marker}", problem=AMBIG)
    size_words = [w for w in v5.WORDS[lang].get(size, ()) if " " not in w]
    size_text = size_words[0] if size_words and not qty.isdecimal() else L._digits(lang, size)
    emit("size", f"{ref} {size_text} {marker}", q=1)
    emit("pack", f"{stem} {sold}", code=pack)
    alternate = spell(other)
    if item["units"][pack] % 2 == 0 and index % 2:
        fraction = 1.5 if other % 2 else 2.5
        if all(x["sku"] != sku or x["qty"] != fraction * item["units"][pack] for x in st["current"]):
            other = fraction
            alternate = next((w for w in v5.WORDS[lang][other] if " " not in w), str(other))
    emit("alternate", f"{ref} {alternate} {sold}", q=other, code=pack)
    emit("tie", f"{generic} {qty}", problem=TIE)
    emit("absent", f"{absent} {qty}", problem=ABSENT)
    if active:
        more = rng.choice(L.MORE[lang][:2]).format(p=ref, m=f"{qty} {sold}")
        emit("more", more, code=pack, op="add")
    return rows


@contextmanager
def reserve(n, count, seed, tag, banned):
    """Debit complete families first, then let the ordinary v6 planner fill all other cells."""
    rng = random.Random(seed + 10000)
    plan = builder.Plan(n)
    duplicate = builder.duplicate_check(banned)
    rows, seen = [], set()
    for j in range(count):
        lang = TRAIN_LANGS[j % len(TRAIN_LANGS)]
        for _ in range(2000):
            group = family(rng, lang, j // len(TRAIN_LANGS))
            if not group:
                continue
            built = [(i, o) for _, i, o in group]
            if any(not S.valid_wording(i, lang) or duplicate(builder.norm(i["message"])) for i, _ in built):
                continue
            business = built[0][0]["business"]["id"]
            # Keep the ordinary sampler's word coverage independent of fixed examples.
            if business not in seen and Plan.accept(plan, "clarify", built):
                seen.add(business)
                break
        else:
            raise RuntimeError((tag, j, plan.left))
        for role, inp, out in group:
            validate_input(inp)
            execute(inp, out)
            prompt = build_prompt(inp)
            completion = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
            rows.append(dict(prompt=prompt, completion=completion, category=out["decision"],
                             industry=inp["business"]["industry"], lang=lang, group=None,
                             contrast=role, prompt_version=PROMPT_VERSION,
                             id=sha1((tag + prompt + completion).encode()).hexdigest()[:12]))
    with patch.object(builder, "Plan", lambda remaining: plan):
        yield rows


def draw(n, seed, tag, curriculum, count, banned, sampler, audit=None):
    rate = .93 if tag == "sevendev" else None
    with curriculum(), v6.counts(sampler, rate=rate), reserve(n, count, seed, tag, banned) as rows:
        if tag == "sevendev":
            # The fixed families add integers to the denominator of the v4 share floor.
            sampler.weights[1.25] = 1.2
        args = n - len(rows), seed, banned, tag
        ordinary = builder.gen_rows(*args, v2=True)[0] if audit is None else audit(*args)
        return ordinary + rows


def generate(audit=None):
    banned = v6.exclusions() | builder.split_messages(read("dev_v6"))
    train, sampler = [], v5.Sampler()
    for stage in STAGES:
        train.extend(draw(*stage, banned, sampler, audit))
        print(stage[2], len(train), flush=True)
    random.Random(STAGES[-1][1]).shuffle(train)
    banned = v6.dev_exclusions(banned, train) | builder.split_messages(read("train_v6"))
    dev = draw(750, DEV_SEED, "sevendev", v4.curriculum, 8, banned, v5.Sampler(), audit)
    random.Random(DEV_SEED).shuffle(dev)
    return train, dev, banned


if __name__ == "__main__":
    train, dev, _ = generate()
    save("train_v7", train)
    save("dev_v7", dev)
