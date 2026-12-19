"""Append a separately seeded curriculum to v2. Run as python -m gen.build_v3."""
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import random
from unittest.mock import patch

from gen import build_train as B, build_v1 as builder, lang as L, scenarios_v1 as S
from gen.pools import TRAIN_LANGS

# Independently written trade language. No benchmark-derived products or templates.
# Increment, alternative increment, total, removal, repeat, cancellation, ordinal pair, enquiry.
PHRASES = {
    "en": ("increase {p} by {m}", "another {m} of {p}", "{x} altogether",
           "strike {x} off", "copy my previous basket", "clear my entire basket",
           "option one", "option two", "is your shop open today"),
    "mixed": ("{p} mein {m} add karo", "{p} ka {m} aur daalo", "{x} final total hai",
              "{x} list se delete karo", "last bill ka order copy karna", "poora draft clear karo",
              "option one lo", "option two lo", "aaj shop open hai kya"),
    "hi_roman": ("{p} mein {m} aur jodo", "{p} {m} badha do", "kul mila kar {x} rakhna",
                 "{x} parchi se nikaal dena", "pichhla order dohra do", "saara order radd karna",
                 "pehli cheez", "doosri cheez", "aaj dukaan kab khulegi"),
    "hi_native": ("{p} में {m} और जोड़ो", "{p} {m} बढ़ा दो", "कुल मिलाकर {x} रखना",
                  "{x} पर्ची से निकाल देना", "पिछला ऑर्डर दोहरा दो", "सारा ऑर्डर रद्द करना",
                  "पहली चीज़", "दूसरी चीज़", "आज दुकान कब खुलेगी"),
    "kn_roman": ("{p} ge {m} jaasti haaki", "{p} ge innashtu serisi {m}", "ottu {x} irabeku",
                 "{x} pattiyinda tegedu haaki", "hindina order matte kodi", "idee order raddu maadi",
                 "modala aayke", "eradane aayke", "ivattu angadi yaavaga tereyutte"),
    "kn_native": ("{p} ಗೆ {m} ಜಾಸ್ತಿ ಹಾಕಿ", "{p} ಗೆ ಇನ್ನಷ್ಟು ಸೇರಿಸಿ {m}", "ಒಟ್ಟು {x} ಇರಬೇಕು",
                  "{x} ಪಟ್ಟಿಯಿಂದ ತೆಗೆದು ಹಾಕಿ", "ಹಿಂದಿನ ಆರ್ಡರ್ ಮತ್ತೆ ಕೊಡಿ", "ಇಡೀ ಆರ್ಡರ್ ರದ್ದು ಮಾಡಿ",
                  "ಮೊದಲ ಆಯ್ಕೆ", "ಎರಡನೇ ಆಯ್ಕೆ", "ಇವತ್ತು ಅಂಗಡಿ ಯಾವಾಗ ತೆರೆಯುತ್ತೆ"),
    "ta_roman": ("{p} ku mela {m} serunga", "{p} ku {m} adhigama podunga", "mothamaa {x} irukkanum",
                 "{x} pattiyal la irundhu neekkunga", "pazhaiya order thirumba podunga", "muzhu order um rathu pannunga",
                 "mudhal therivu", "irandaam therivu", "innaikku kadai eppo thirakkum"),
    "ta_native": ("{p} க்கு மேல {m} சேருங்க", "{p} க்கு {m} அதிகமா போடுங்க", "மொத்தமா {x} இருக்கணும்",
                  "{x} பட்டியலிலிருந்து நீக்குங்க", "பழைய ஆர்டர் திரும்ப போடுங்க", "முழு ஆர்டரும் ரத்து பண்ணுங்க",
                  "முதல் தேர்வு", "இரண்டாம் தேர்வு", "இன்னைக்கு கடை எப்போ திறக்கும்"),
}

# Include counts absent from the ordinary v2 sampler, with more varied script.
def count(rng, allow_frac=True):
    if allow_frac and rng.random() < .12:
        return rng.choice([.5, 1.5, 2.5])
    return rng.choice([*range(1, 13), 7, 8, 9, 12, 16, 18, 20, 24, 30])


def quantity(lang, value, rng):
    if value in L._WORDS[lang] and rng.random() < .76:
        return rng.choice(L._WORDS[lang][value])
    return L._digits(lang if rng.random() < .65 else "en", value)


def vague(lang, rng):
    a = rng.randint(2, 8)
    # Approximate counts without an explicit range separator.
    if rng.random() < .7:
        return " ".join(L.NUM_WORDS[lang][n] for n in (a, a + 1))
    return L.render_range(lang, a, a + rng.randint(1, 3), rng)


HEADINGS = {
    "en": ("Increase by", "Final amounts", "Remove"),
    "mixed": ("Extra jodo", "Final quantity", "Remove karo"),
    "hi_roman": ("Aur jodiye", "Kul rakhiye", "Hataiye"),
    "hi_native": ("और जोड़िये", "कुल रखिये", "हटाइये"),
    "kn_roman": ("Heccu serisi", "Ottu irali", "Tegeyiri"),
    "kn_native": ("ಹೆಚ್ಚು ಸೇರಿಸಿ", "ಒಟ್ಟು ಇರಲಿ", "ತೆಗೆಯಿರಿ"),
    "ta_roman": ("Kooduthalaa serunga", "Motham venum", "Neekkunga"),
    "ta_native": ("கூடுதலா சேருங்க", "மொத்தம் வேணும்", "நீக்குங்க"),
}

_original_render = L.render_order


def render(lang, items, rng):
    if not any(it.get("more") or it.get("heading") for it in items):
        return _original_render(lang, items, rng)
    clauses = []
    for it in items:
        if it.get("heading"):
            amount = L._measure(lang, it["qty_s"], it["unit_s"]) if "qty_s" in it else ""
            clauses.append(f'{it["heading"]}  {it["ref"]} {amount}'.rstrip())
        elif it.get("more"):
            amount = L._measure(lang, it["qty_s"], it["unit_s"])
            clauses.append(rng.choice(L.MORE[lang][:2]).format(p=it["ref"], m=amount))
        else:
            clauses.append(_original_render(lang, [it], rng))
    return "\n".join(clauses)


def direct(biz, rng, lang, *, size):
    if not size or rng.random() < .28:
        return S.scen_apply(biz, rng, lang, size=size)
    st = S.history(biz, rng, p_cur=1, p_prev=.62)
    repeat = bool(st["previous"] and size >= 3 and rng.random() < .27)
    ops = [{"op": "repeat_previous"}] if repeat else []
    clauses = [rng.choice(L.REPEAT[lang])] if repeat else []
    live = {x["sku"] for x in st["previous" if repeat else "current"]}
    used = set()
    headings = size >= 3 and not repeat and rng.random() < .4
    for _ in range((1, 1, 1, 2, 3, rng.randint(4, 7))[size]):
        kind = rng.choices(["add", "set", "remove"], [5, 3, 2])[0] if live - used else "add"
        line = S.line_intent(biz, rng, lang, kind, live=live, exclude=used,
                             among=live if live - used else None)
        if not line:
            return None
        op, item = line
        if kind == "add" and op["sku"] in live:
            item["more"] = True
            op["op"] = "add"
        if headings and op["sku"] in live:
            item["heading"] = HEADINGS[lang][("add", "set", "remove").index(kind)]
        used.add(op["sku"])
        ops.append(op)
        clauses.append(S.R.order(lang, [item], rng))
    body = ("\n" if headings else rng.choice(["\n", ", ", *L.JOIN[lang]])).join(clauses)
    msg = S.R.finish(lang, body, rng)
    return st, S.R.noisy(lang, msg, clauses, rng), B.out_apply(ops)


def pending(biz, rng, lang):
    """A short answer can both resolve a choice and introduce a new edit or blocker."""
    if rng.random() < .43:
        return S.scen_multiturn(biz, rng, lang)
    st = S.history(biz, rng, p_cur=.8)
    live = {x["sku"] for x in st["current"]}
    issue = S._problem_line(biz, rng, lang, "ambiguous_product")
    if not issue or len(issue[2]["shown"]) != 2:
        return None
    item, question, info = issue
    p = question["clarify"]
    st.update(pending=p, legacy=True)
    measure = L._measure(lang, item["qty_s"], item["unit_s"])
    p["question"] = measure + ". " + p["question"]
    index = rng.randrange(2)
    sku = info["shown"][index]
    answer = rng.choice((PHRASES[lang][6 + index], L._REPLIES[lang][index]))
    ops = [dict(op=S.amount_action(sku, live), sku=sku, qty=info["qty"], unit=info["unit"])]
    excluded = set(info["shown"])
    draw = rng.random()
    if draw < .23:
        reason = rng.choice(S.REASONS[1:])
        other = S._problem_line(biz, rng, lang, reason)
        if not other or excluded.intersection(other[2]["skus"]):
            return None
        return st, answer + rng.choice(L.JOIN[lang]) + S.R.order(lang, [other[0]], rng), other[1]
    if draw < .9:
        kind = rng.choice(["add", "set", "remove"]) if live - excluded else "add"
        extra = S.line_intent(biz, rng, lang, kind, live=live, exclude=excluded,
                              among=live if kind != "add" else None)
        if not extra:
            return None
        answer += rng.choice(L.JOIN[lang]) + S.R.order(lang, [extra[1]], rng)
        ops.append(extra[0])
    return st, answer, B.out_apply(ops)


def reject(biz, rng, lang):
    if rng.random() < .6:
        return S.scen_reject(biz, rng, lang)
    msg = S.R.finish(lang, PHRASES[lang][8], rng)
    return S.history(biz, rng, p_cur=.85, p_prev=.65), msg, B.OUT_REJECT


@contextmanager
def curriculum():
    """Scope renderer extensions to this single-process build and its audit replay."""
    assert set(PHRASES) == set(TRAIN_LANGS)
    with ExitStack() as stack:
        for lang, (first, second, total, remove, repeat, cancel, *_) in PHRASES.items():
            add, sets, drops = L._ORDER[lang]
            for table, value in (
                (L.MORE, (first, second, HEADINGS[lang][0] + "  {p} {m}")),
                (L._ORDER, (add, (total, *sets[:1]), (remove, *drops[:1]))),
                (L.REPEAT, [repeat, *L.REPEAT[lang][:1]]),
                (L.CANCEL, [cancel, *L.CANCEL[lang][:1]]),
            ):
                stack.enter_context(patch.dict(table, {lang: value}))
        stack.enter_context(patch.object(B, "pick_qty", count))
        stack.enter_context(patch.object(L, "render_order", render))
        stack.enter_context(patch.object(S.R, "qty", staticmethod(quantity)))
        stack.enter_context(patch.object(S.R, "vague", staticmethod(vague)))
        for category, fn in (("apply", direct), ("multiturn", pending), ("reject", reject)):
            stack.enter_context(patch.dict(S.QUOTAS, {category: (fn, S.QUOTAS[category][1])}))
        yield


def read(name):
    with Path(f"data/{name}.jsonl").open(encoding="utf-8", newline="") as file:
        return list(map(json.loads, file))


def save(name, rows):
    with Path(f"data/{name}.jsonl").open("w", encoding="utf-8", newline="") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def exclusions():
    return builder.bench_messages() | builder.previous_split("dev") | builder.split_messages(read("dev_v2"))


def build():
    train = read("train_v2")
    banned = exclusions()
    with curriculum():
        extra = builder.gen_rows(4000, 2011, banned, "extra", v2=True)[0]
        train.extend(extra)
        random.Random(2011).shuffle(train)
        banned |= builder.split_messages(train) | builder.previous_split("train")
        dev = builder.gen_rows(750, 3011, banned, "newdev", v2=True)[0]
    save("train_v3", train)
    save("dev_v3", dev)
    print("Saved", len(train), "train and", len(dev), "dev")


if __name__ == "__main__":
    build()
