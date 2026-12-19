"""Extend the frozen v3 rows. Only the exclusion index sees benchmark text."""
from contextlib import contextmanager, ExitStack
import random
from unittest.mock import patch

from gen import build_v3 as v3
from gen.build_v3 import B, L, S, builder, read, save

# Group headings, line deletion, repeat, cancel, alternate ways to select options.
CUES = {
    "en": ("Increase these by", "Set totals to", "Omit these", "please drop {x} from my basket",
           "reorder the previous delivery", "discard this whole draft", "the former please", "the latter please"),
    "mixed": ("Extra daalna", "Final totals rakho", "Delete karna", "{x} ko skip karna please",
              "old order phir se lagao", "current order cancel kar do", "first waali", "second waali"),
    "hi_roman": ("Itna aur badhaiye", "Kul itna chahiye", "Ye hata dijiye", "{x} ko hata dijiye",
                 "pichhli delivery dohraiye", "poori suchi radd kijiye", "pehla chun lo", "doosra chun lo"),
    "hi_native": ("इतना और बढ़ाइए", "कुल इतना चाहिए", "ये हटा दीजिए", "{x} को हटा दीजिए",
                  "पिछली डिलीवरी दोहराइए", "पूरी सूची रद्द कीजिए", "पहला चुन लो", "दूसरा चुन लो"),
    "kn_roman": ("Ishtu hecchisi", "Ottu bekaagirodu", "Ivannu tegeyiri", "{x} tegedu bidi",
                 "hindina patti matte kodi", "poorti patti raddu maadi", "modala vastu kodi", "eradane vastu kodi"),
    "kn_native": ("ಇಷ್ಟು ಹೆಚ್ಚಿಸಿ", "ಒಟ್ಟು ಬೇಕಾಗಿರೋದು", "ಇವನ್ನು ತೆಗೆಯಿರಿ", "{x} ತೆಗೆದು ಬಿಡಿ",
                  "ಹಿಂದಿನ ಪಟ್ಟಿ ಮತ್ತೆ ಕೊಡಿ", "ಪೂರ್ತಿ ಪಟ್ಟಿ ರದ್ದು ಮಾಡಿ", "ಮೊದಲ ವಸ್ತು ಕೊಡಿ", "ಎರಡನೇ ವಸ್ತು ಕೊಡಿ"),
    "ta_roman": ("Ivvalavu kooduthala serunga", "Mothama venum", "Ivai vendaam", "{x} mattum neekkavum",
                 "mundhaya order marubadiyum anuppunga", "muzhu pattiyalaiyum rathu seiyunga",
                 "mudhal porul venum", "irandaavadhu porul venum"),
    "ta_native": ("இவ்வளவு கூடுதலா சேருங்க", "மொத்தமா வேணும்", "இவை வேண்டாம்", "{x} மட்டும் நீக்கவும்",
                  "முந்தைய ஆர்டர் மறுபடியும் அனுப்புங்க", "முழு பட்டியலையும் ரத்து செய்யுங்க",
                  "முதல் பொருள் வேணும்", "இரண்டாவது பொருள் வேணும்"),
}
N = 5000
SEED = 4013


def quantity(lang, n, rng):
    # Put ordinary words and fractions in the same contexts as numeric amounts.
    if n in L._WORDS[lang] and rng.random() < (.94 if n % 1 else .78):
        return rng.choice(L._WORDS[lang][n])
    return L._digits(lang if rng.random() < .6 else "en", n)


def count(rng, allow_frac=True):
    if allow_frac and rng.random() < .14:
        return rng.choice([.5, 1.5, 2.5])
    return rng.choice([*range(1, 13), 3, 4, 5, 6, 8, 12, 15, 16, 18, 20, 24, 25, 30])


def grouped(biz, rng, lang, size):
    """Two or more products under one action, optionally followed by another action."""
    st = S.history(biz, rng, p_cur=1, p_prev=.7)
    repeat = bool(st["previous"] and rng.random() < .18)
    base = "previous" if repeat else "current"
    n = rng.randint(4, 6) if size == 5 else (2 if size == 3 else 3)
    st[base] = S._intify(biz, B.random_order(biz, rng, n))
    live = {line["sku"] for line in st[base]}
    ops = [{"op": "repeat_previous"}] if repeat else []
    blocks = [rng.choice(L.REPEAT[lang])] if repeat else []
    kinds = rng.sample(["add", "set", "remove"], 2)
    split = rng.randint(2, n - 1) if n > 2 else n
    used = set()
    for kind, length in zip(kinds, [split, n - split]):
        if not length:
            continue
        items = []
        for _ in range(length):
            line = S.line_intent(biz, rng, lang, kind, live=live, among=live, exclude=used)
            if not line:
                return None
            op, item = line
            op["op"] = kind
            item.update(more=kind == "add", block=CUES[lang][("add", "set", "remove").index(kind)])
            items.append(item)
            used.add(op["sku"])
            ops.append(op)
        blocks.append(S.R.order(lang, items, rng))
    return st, "\n".join(blocks), B.out_apply(ops)


def render(lang, items, rng):
    if not items[0].get("block"):
        return v3.render(lang, items, rng)
    parts = []
    for item in items:
        text = item["ref"]
        if "qty_s" in item:
            text += " " + L._measure(lang, item["qty_s"], item["unit_s"])
        parts.append(text)
    return items[0]["block"] + rng.choice(["  ", " : "]) + ", ".join(parts)


def direct(biz, rng, lang, *, size):
    if size in (2, 3, 4) and rng.random() < .20:
        st = S.history(biz, rng, p_cur=1)
        line = S._correction(biz, rng, lang, st["current"], set())
        if not line:
            return None
        return st, line[1], B.out_apply([line[0]])
    if size >= 3 and rng.random() < .48:
        return grouped(biz, rng, lang, size)
    if size in (1, 2) and rng.random() < .37:
        st = S.history(biz, rng, p_cur=1, p_prev=.8)
        live = {x["sku"] for x in st["current"]}
        line = S.line_intent(biz, rng, lang, "remove", live=live, among=live)
        if not line:
            return None
        return st, S.R.order(lang, [line[1]], rng), B.out_apply([line[0]])
    return v3.direct(biz, rng, lang, size=size)


_problem = S._problem_line
_amount = S.amount


def amount(item, code, rng):
    # Sample a second time for divisible lines to increase fraction exposure.
    q = _amount(item, code, rng)
    if not q % 1 and (item["base_unit"] in ("MTR", "KGS", "LTR") or item["units"][code] % 2 == 0):
        return _amount(item, code, rng)
    return q


def problem(biz, rng, lang, reason):
    issue = _problem(biz, rng, lang, reason)
    if not issue:
        return None
    item, answer, info = issue
    if reason == "ambiguous_product":
        # Display order is independent of both the catalogue and candidate ID order.
        rng.shuffle(info["shown"])
        names = [S.item_by(biz["catalogue"], k)["name"] for k in info["shown"]]
        answer["clarify"]["question"] = S.R.question(lang, reason, names=names)
    elif reason in ("unknown_unit", "missing_unit_conversion") and rng.random() < .65:
        item["ref"] = S.item_by(biz["catalogue"], info["skus"][0])["name"]
    elif reason == "not_in_catalogue" and rng.random() < .6:
        # Use real training brands on absent variants so no brand signals a blocker.
        target = rng.choice(biz["catalogue"])
        stocked = {x["name"].split()[0] for x in biz["catalogue"]}
        name = rng.choice([brand for brand in B.BRANDS if brand not in stocked]) + " " + target["name"].split(" ", 1)[1]
        item.update(ref=name, unit_s=S.unit_word(biz, target["base_unit"], lang, rng))
        answer["clarify"]["question"] = S.R.question(lang, reason, p=name)
    return issue


@contextmanager
def curriculum():
    with v3.curriculum(), ExitStack() as stack:
        for lang, cues in CUES.items():
            add, sets, drops = L._ORDER[lang]
            for table, value in (
                (L._ORDER, (add, sets, (cues[3], *drops))),
                (L.REPEAT, [cues[4], *L.REPEAT[lang]]),
                (L.CANCEL, [cues[5], *L.CANCEL[lang]]),
                (v3.PHRASES, (*v3.PHRASES[lang][:6], *cues[6:], v3.PHRASES[lang][8])),
            ):
                stack.enter_context(patch.dict(table, {lang: value}))
        stack.enter_context(patch.object(S, "_problem_line", problem))
        stack.enter_context(patch.object(S, "amount", amount))
        stack.enter_context(patch.object(S.R, "qty", staticmethod(quantity)))
        stack.enter_context(patch.object(B, "pick_qty", count))
        stack.enter_context(patch.object(L, "render_order", render))
        stack.enter_context(patch.dict(S.QUOTAS, {"apply": (direct, S.QUOTAS["apply"][1])}))
        yield


def exclusions():
    return v3.exclusions() | builder.split_messages(read("dev_v3"))


def combine(old, new):
    rows = old + new
    random.Random(SEED).shuffle(rows)
    return rows


def build():
    old = read("train_v3")
    banned = exclusions()
    with curriculum():
        train = combine(old, builder.gen_rows(N, SEED, banned, "four", v2=True)[0])
        banned |= builder.split_messages(train) | builder.previous_split("train")
        dev = builder.gen_rows(750, SEED + 1000, banned, "fourdev", v2=True)[0]
    save("train_v4", train)
    save("dev_v4", dev)
    print("Saved", len(train), "train and", len(dev), "dev")


if __name__ == "__main__":
    build()
