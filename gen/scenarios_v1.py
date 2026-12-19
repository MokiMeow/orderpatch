"""Generator v1 scenarios. Fixes the shortcuts found in REVIEW_ASTRA_2:
- history no longer predicts the decision (distracting current/previous everywhere; previous without repeat),
- pending turns cover every reason and every reply kind, including blocked-again and decline-with-edit,
- corrections cover increase, decrease and replace on existing lines, inside multi-line messages,
- nickname labels appear in ordinary scenarios too, not only counterfactual groups,
- rejects can mention real catalogue products.
Rendering goes through `R` (render adapter) so the language layer (gen/lang.py) can evolve independently.
"""
from __future__ import annotations

import hashlib
import random
import re

from gen import build_train as B
from gen import lang as L
from gen.pools import LABELS, PRODUCTS, TRAIN_INDUSTRIES, UNIT_WORDS
from orderpatch.validate import KNOWN_UNITS
from gen.pools import native_aliases, unit_words, price_aliases, product_spec
from gen.noise import asr_noise


def make_shop(rng, industry, lang):
    """B.make_business plus the language's own product nicknames and unit words (all inflected forms)."""
    biz = B.make_business(rng, industry)
    roster = "\n".join(sorted(item["name"] for item in biz["catalogue"]))
    biz["business"]["id"] = "B" + hashlib.sha256(roster.encode()).hexdigest()[:16]
    codes = set(B.BASE_WORDS)
    for item in biz["catalogue"]:
        t, base, packs, *_ = product_spec(industry, item)
        codes.update([base, *packs])
        if lang not in ("hi_roman", "hi_native", "mixed"):
            item["aliases"] = [a for a in item["aliases"] if a in LABELS or not a.endswith(" wala")]
        if lang != "en" and rng.random() < 0.85:
            item["aliases"] = sorted(set(item["aliases"]) | set(native_aliases(t, lang)))
        if item["name"].endswith(" rupee"):
            n = int(item["name"].split()[-2])
            item["aliases"] = sorted(set(item["aliases"]) | set(price_aliases(n, lang)))
    ua = biz["unit_aliases"]
    for code in sorted(codes):
        for word in unit_words(code, lang) + unit_words(code, "en"):
            ua.setdefault(word, code)
    # every form the renderer can produce must be a known word of this shop (plurals, Hindi inflections)
    infl = {**getattr(L, "_HI_UNITS", {}), **getattr(L, "_EN_UNITS", {})}
    for w, code in list(ua.items()):
        f = infl.get(w)
        if f and ua.get(f, code) == code:
            ua[f] = code
    if lang.startswith("ta"):
        # "thaan"/"தான்" is the Tamil particle "only": as a unit word it makes add vs set ambiguous (blind review).
        for w in ("thaan", "than", "தான்"):
            ua.pop(w, None)
        if any("THD" in it["units"] for it in biz["catalogue"]):
            for w in ("bolt", "போல்ட்"):
                if ua.get(w, "THD") == "THD":
                    ua[w] = "THD"
    biz["unit_aliases"] = dict(sorted(ua.items()))
    return biz


# ------------------------------------------------------------------ render adapter
class R:
    """Thin adapter over gen/lang.py. Uses Astra's v1 API when present, else v0 helpers."""

    @staticmethod
    def qty(lang, v, rng):
        return L.num(lang, v, rng)  # one total per SKU, never a distributive count

    @staticmethod
    def order(lang, items, rng):
        """items: list of {"kind","qty_s","unit_s","ref"}; returns message body (no greeting)."""
        f = getattr(L, "render_order", None)
        if f:
            return f(lang, items, rng)
        clauses = [B.clause(lang, it["kind"], it.get("qty_s", ""), it.get("unit_s", ""), it["ref"], rng) for it in items]
        return rng.choice(L.JOIN[lang]).join(clauses)

    @staticmethod
    def correction(lang, ref, unit_s, old_s, new_s, direction, rng):
        f = getattr(L, "render_correction", None)
        if f:
            return f(lang, ref, unit_s, old_s, new_s, direction, rng)
        corr = rng.choice(L.CORRECT[lang]).format(a=old_s, b=new_s)
        return L.item_phrase(lang, corr, unit_s, ref, rng)

    @staticmethod
    def vague(lang, rng):
        f = getattr(L, "render_range", None)
        if f and rng.random() < 0.6:
            a = rng.choice([2, 3, 4, 5, 10])
            return f(lang, a, a + rng.choice([1, 2, 5]), rng)
        return rng.choice(L.VAGUE_QTY[lang])

    @staticmethod
    def reply(lang, kind, payload, rng):
        f = getattr(L, "render_pending_reply", None)
        if f:
            if kind == "decline_with_new_edit":
                payload = {"edit": payload["edit_s"]}
            return f(lang, kind, payload, rng)
        if kind == "select_candidate":
            return payload["ref"]
        if kind == "give_unit":
            return f"{payload['qty_s']} {payload['unit_s']}"
        if kind == "give_qty":
            return f"{payload['qty_s']} {payload['unit_s']}"
        if kind == "decline_with_new_edit":
            no = {"en": ["leave that one,", "skip it,", "no need for that,"],
                  "hi_roman": ["woh rehne do,", "uska chhodo,", "woh nahi chahiye,"],
                  "hi_native": ["वो रहने दो,", "उसे छोड़ो,", "वो नहीं चाहिए,"],
                  "kn_roman": ["adu beda,", "adu bidi,"], "kn_native": ["ಅದು ಬೇಡ,", "ಅದನ್ನು ಬಿಡಿ,"],
                  "ta_roman": ["adhu venaam,", "adha vidunga,"], "ta_native": ["அது வேணாம்,", "அதை விடுங்க,"],
                  "mixed": ["woh rehne do,", "leave that one,"]}.get(lang, ["no,"])
            return rng.choice(no) + " " + payload["edit_s"]
        return payload.get("text", "")

    @staticmethod
    def non_order(lang, refs, rng):
        f = getattr(L, "render_non_order", None)
        if f:
            return f(lang, refs, rng)
        return rng.choice(L.NON_ORDER[lang])

    @staticmethod
    def question(lang, reason, **kw):
        f = getattr(L, "render_question", None)
        if f:
            names = list(kw.get("names") or ([kw["p"]] if kw.get("p") else []))
            if reason == "missing_unit_conversion" and kw.get("base"):
                names = names[:1] + [kw["base"]]
            seed = sum(map(ord, lang + reason + "|".join(names)))
            return f(lang, reason, names, random.Random(seed))
        return L.question(lang, reason, opts=", ".join(kw.get("names") or []), p=kw.get("p", ""), base=kw.get("base", ""))

    @staticmethod
    def noisy(lang, msg, protected, rng, p=0.23):
        """Voice-note noise on a share of messages; protected spans must survive verbatim."""
        if rng.random() >= p:
            return msg
        spans = [x if x in msg else x.lower() for x in protected if x]
        # Losing a separator can move a product into a different action's scope.
        spans.extend(c for c in (",", ".", "।", "?", "!", "rakhna", "bhai") if c in msg)
        out = asr_noise(msg, lang, rng, spans)
        return out or msg

    @staticmethod
    def finish(lang, body, rng):
        g = rng.choice(L.GREET[lang]) if rng.random() < 0.6 else ""
        if g and any(w in body.casefold().split() for w in g.casefold().split()):
            g = ""
        msg = (g + " " + body).strip() if g else body
        return msg.lower() if rng.random() < 0.25 else msg


# ------------------------------------------------------------------ helpers
def item_by(cat, sku):
    return next(c for c in cat if c["sku"] == sku)


def protected_items(lang, items):
    spans = [it["ref"] for it in items]
    spans.extend(L._measure(lang, it["qty_s"], it["unit_s"]) for it in items if "qty_s" in it)
    return spans


def history(biz, rng, p_cur=0.5, p_prev=0.4):
    """Distracting history, independent of the decision."""
    cur = B.random_order(biz, rng, rng.randint(1, 5)) if rng.random() < p_cur else []
    prev = B.random_order(biz, rng, rng.randint(1, 6)) if rng.random() < p_prev else []
    return {"current": _intify(biz, cur), "previous": _intify(biz, prev), "pending": None}


def _intify(biz, lines):
    out = []
    for ln in lines:
        it = item_by(biz["catalogue"], ln["sku"])
        q = ln["qty"] if it["base_unit"] in ("KGS", "MTR", "LTR") else int(ln["qty"])
        out.append({"sku": ln["sku"], "qty": q})
    return out


def pick_ref(cat, item, rng):
    refs = B.unique_refs(cat, item)
    if not refs:
        return None
    labels = [r for r in refs if r in LABELS]
    if labels and rng.random() < 0.5:  # nicknames are used everywhere, not only in counterfactual groups
        return rng.choice(labels)
    local = [r for r in refs if not r.isascii()]
    if local and rng.random() < .55:
        return rng.choice(local)
    return rng.choice(refs)


def unit_word(biz, code, lang, rng):
    known = biz["unit_aliases"]
    local = [w for w in unit_words(code, lang) if known.get(w) == code]
    if local and rng.random() < .68:
        return rng.choice(local)
    return rng.choice([w for w in unit_words(code, "en") if known.get(w) == code])


def amount(item, code, rng):
    # A loose measure can be divided. A counted pack must yield whole base units.
    # Oil cartons hold sealed bottles, sometimes 900 ml. Only divide loose litres.
    if code == "BTL" or (item["base_unit"] == "LTR" and code != "LTR"):
        return B.pick_qty(rng, False)
    if rng.random() < .22:
        loose = item["base_unit"] in ("KGS", "MTR", "LTR")
        options = [q for q in (.25, .5, .75, 1.25, 1.5, 1.75, 2.25, 2.5, 2.75)
                   if loose or (q * item["units"][code]).is_integer()]
        if options:
            return rng.choice(options)
    return B.pick_qty(rng, False)


def amount_action(sku, live, more=False):
    return "add" if more or sku not in live else "set"


def valid_wording(inp, lang):
    # Screen both emitted turns. Keep historical v1 templates available for replay.
    if lang.endswith("_native") and inp["message"].isascii():
        return False
    for text in (inp["message"], (inp["pending"] or {}).get("message", "")):
        words = " ".join(text.casefold().split())
        if "for tomorrow" in words or "kal ke liye" in words:
            return False
        if not inp["current"] and "change to " in words:
            return False
        if lang.startswith("ta") and re.search(r"\bthaa?n\b", words):
            return False  # Also avoid the particle as an unregistered bolt unit.
    return True


def range_names(lang):
    # A shop mark has a separate, definite count. Use the same words as ambiguous ranges.
    local = {"hi_roman": "do-teen chhaap", "mixed": "do-teen mark", "hi_native": "दो-तीन छाप",
             "kn_roman": "eradu-mooru mark", "kn_native": "೨-೩ ಮಾರ್ಕ್",
             "ta_roman": "rendu-moonu mark", "ta_native": "௨-௩ மார்க்", "en": "2-3 label"}
    return ("2-3 mark", "4-5 label", local[lang])


def partial_name(item):
    return " ".join(item["name"].lower().split()[:2])


def add_short_names(biz, rng, lang):
    """Register shortened names before choosing the scenario's lines, including distractors."""
    cat = biz["catalogue"]
    available = [a for a in LABELS if all(a not in x["aliases"] for x in cat)]
    marks = rng.sample(available, min(3, len(available)))
    if rng.random() < .6:
        marks.append(rng.choice(range_names(lang)))
    for x, mark in zip(rng.sample(cat, len(marks)), marks):
        x["aliases"] = sorted(set(x["aliases"]) | {mark})
    for x in cat:
        prefix = partial_name(x)
        if sum(partial_name(y) == prefix for y in cat) == 1:
            x["aliases"] = sorted(set(x["aliases"]) | {prefix})


def line_intent(biz, rng, lang, kind, *, live, among=None, exclude=(), price=False):
    """Returns (op, render_item) for one resolvable line, or None."""
    cat = biz["catalogue"]
    pool = [c for c in cat if (among is None or c["sku"] in among) and c["sku"] not in exclude]
    rng.shuffle(pool)
    for s in pool[:12]:
        ref = rng.choice(price_aliases(int(s["name"].split()[-2]), lang)) if price else pick_ref(cat, s, rng)
        if not ref:
            continue
        if kind == "remove":
            return {"op": "remove", "sku": s["sku"]}, {"kind": "remove", "ref": ref}
        code = rng.choice(list(s["units"]))
        q = amount(s, code, rng)
        if price and rng.random() < .5:
            q = 5 if s["name"].endswith("10 rupee") else 10
        more = kind == "add" and s["sku"] in live and rng.random() < .55
        action = kind if kind == "set" else amount_action(s["sku"], live, more)
        op = {"op": action, "sku": s["sku"], "qty": q, "unit": code}
        return op, {"kind": kind, "more": more, "qty_s": R.qty(lang, q, rng),
                    "unit_s": unit_word(biz, code, lang, rng), "ref": ref}
    return None


# ------------------------------------------------------------------ scenarios
def _hard_apply(biz, rng, lang, size):
    """Lead with one uniquely bound but easy to misread line. Longer lists remain atomic."""
    st = history(biz, rng, p_cur=.75, p_prev=.56)
    live = {ln["sku"] for ln in st["current"]}
    cat = biz["catalogue"]
    risk = rng.choice(("nickname", "partial", "range", "noise"))

    def suitable(s, ref):
        if not size:
            return len(ref.split()) == 1
        if risk == "nickname":
            return ref in LABELS
        if risk == "partial":
            return ref == partial_name(s)
        return risk == "noise" or ref in range_names(lang)

    options = [(s, ref) for s in cat for ref in B.unique_refs(cat, s) if suitable(s, ref)]
    if not options:
        return None
    first, ref = rng.choice(options)
    used, ops, items = set(), [], []
    for j in range((1, 1, 1, 2, 3, rng.randint(4, 8))[size]):
        line = line_intent(biz, rng, lang, "add", live=live, exclude=used,
                           among=None if j else {first["sku"]})
        if not line:
            return None
        op, it = line
        if not j:
            it["ref"] = ref
        used.add(op["sku"])
        ops.append(op)
        items.append(it)
    if size == 0:
        items[0]["compact"] = True
    body = R.order(lang, items, rng)
    msg = body if size == 0 else R.finish(lang, body, rng)
    msg = R.noisy(lang, msg, protected_items(lang, items), rng, p=1 if risk == "noise" else .28)
    return st, msg, B.out_apply(ops)


def scen_apply(biz, rng, lang, *, size=None):
    if size is not None and (size == 0 or rng.random() < .36):
        return _hard_apply(biz, rng, lang, size)
    st = history(biz, rng, p_cur=.52, p_prev=.52)
    mode = rng.choices(["new", "edit", "repeat", "cancel", "correction"], [26, 20, 24, 5, 25])[0]
    ops, items = [], []
    if mode in ("edit", "cancel", "correction") and not st["current"]:
        st["current"] = _intify(biz, B.random_order(biz, rng, rng.randint(1, 5)))
    if mode == "cancel":
        msg = R.finish(lang, rng.choice(L.CANCEL[lang]), rng)
        return st, R.noisy(lang, msg, [msg], rng), B.out_apply([{"op": "cancel"}])
    if mode == "repeat":
        # A repeat may overwrite a full draft, or start from an empty one.
        if not st["current"] and rng.random() < .38:
            st["current"] = _intify(biz, B.random_order(biz, rng, rng.randint(1, 5)))
        if not st["previous"]:
            st["previous"] = _intify(biz, B.random_order(biz, rng, rng.randint(2, 6)))
        ops.append({"op": "repeat_previous"})
    base_lines = st["previous"] if mode == "repeat" else st["current"]
    live = {ln["sku"] for ln in base_lines}
    n = {"new": rng.randint(1, 8), "edit": rng.randint(1, 4), "repeat": rng.randint(0, 3),
         "correction": rng.randint(1, 2)}[mode]
    used = set()
    if mode == "correction":
        correction = _correction(biz, rng, lang, st["current"], used)
        if not correction:
            return None
    priced = {x["sku"] for x in biz["catalogue"] if x["name"].endswith(" rupee")}
    # Customers can explicitly dictate totals on a fresh order as well.
    new_kind = "set" if mode == "new" and not live and rng.random() < .15 else "add"
    for j in range(n):
        kind = new_kind if mode == "new" else rng.choice(["add", "set", "remove"])
        among = live if kind == "remove" or (kind == "set" and live and rng.random() < 0.7) else None
        if among is not None and not (among - used):
            kind, among = "add", None
        price = bool(j == 0 and priced - used and rng.random() < .65)
        if price:
            kind, among = "add", priced
        r = line_intent(biz, rng, lang, kind, live=live, among=among, exclude=used, price=price)
        if not r:
            continue
        op, it = r
        used.add(op["sku"])
        ops.append(op)
        items.append(it)
    text = ""
    if mode == "correction":
        op, text = correction
        body_parts = [R.order(lang, items, rng)] if items else []
        pos = rng.randint(0, len(body_parts))
        body_parts.insert(pos, text)
        ops.insert(len(ops) if pos else 0, op)
        body = rng.choice(L.JOIN[lang]).join(body_parts)
    else:
        body = R.order(lang, items, rng) if items else ""
    if mode == "repeat":
        head = rng.choice(L.REPEAT[lang])
        body = head + ((", " + rng.choice(L.REPEAT_BUT[lang]) + " " + body) if body else "")
    if not ops or not body:
        return None
    prot = protected_items(lang, items) + [text]
    return st, R.noisy(lang, R.finish(lang, body, rng), prot, rng), B.out_apply(ops)


def _correction(biz, rng, lang, current, used):
    """Express the actual draft total in a sold unit before changing it."""
    cat = biz["catalogue"]
    available = [ln for ln in current if ln["sku"] not in used]
    if not available:
        return None
    ln = rng.choice(available)
    s = item_by(cat, ln["sku"])
    ref = pick_ref(cat, s, rng)
    if not ref:
        return None
    code = rng.choice([u for u, factor in s["units"].items() if (ln["qty"] / factor).is_integer()])
    old = int(ln["qty"] / s["units"][code])
    direction = rng.choice(["increase", "replace"] + (["decrease"] if old > 1 else []))
    down = direction == "decrease" or (direction == "replace" and old > 1 and rng.random() < .5)
    new = old - rng.randint(1, min(5, old - 1)) if down else old + rng.randint(1, 5)
    op = {"op": "set", "sku": s["sku"], "qty": new, "unit": code}
    text = R.correction(lang, ref, unit_word(biz, code, lang, rng), R.qty(lang, old, rng),
                        R.qty(lang, new, rng), direction, rng)
    used.add(s["sku"])
    return op, text


def _problem_line(biz, rng, lang, reason):
    """One unresolved line. Returns (render_item_or_text, clarify_out, problem) or None."""
    cat = biz["catalogue"]
    if reason == "ambiguous_product":
        sh = B.shared_refs(cat)
        if not sh:
            return None
        alias, skus = rng.choice(sorted(sh.items()))
        common = set.intersection(*[set(c["units"]) for c in cat if c["sku"] in skus])
        common = sorted(common)
        if not common:
            return None
        code = rng.choice(common)
        q = B.pick_qty(rng, False)
        it = {"kind": "add", "qty_s": R.qty(lang, q, rng), "unit_s": unit_word(biz, code, lang, rng), "ref": alias}
        shown = [c for c in cat if c["sku"] in skus]
        names = [c["name"] for c in shown]
        return it, B.out_clarify(reason, sorted(skus), R.question(lang, reason, names=names)), \
            {"skus": sorted(skus), "qty": q, "unit": code, "shown": [c["sku"] for c in shown]}
    ind = biz["business"]["industry"]
    if reason == "ambiguous_quantity":
        priced = [x for x in cat if x["name"].endswith(" rupee")]
        if priced and rng.random() < .85:
            s = rng.choice(priced)
            ref = rng.choice(price_aliases(int(s["name"].split()[-2]), lang))
            return {"kind": "add", "ref": ref, "price_only": True}, B.out_clarify(reason, [s["sku"]], R.question(lang, reason, p=s["name"])), \
                {"skus": [s["sku"]], "unit": s["base_unit"]}
    if reason == "missing_unit_conversion":
        choices = [(x, u) for x in cat for u in product_spec(ind, x)[2] if u not in x["units"]]
        if not choices:
            return None
        s, missing_code = rng.choice(choices)
    else:
        s = rng.choice(cat)
    ref = pick_ref(cat, s, rng)
    if not ref:
        return None
    if reason == "ambiguous_quantity":
        odd = [(x, u) for x in cat if x["base_unit"] not in ("KGS", "MTR", "LTR")
               for u, factor in x["units"].items() if u != x["base_unit"] and factor % 2]
        if odd and rng.random() < .32:
            s, code = rng.choice(odd)
            ref = pick_ref(cat, s, rng)
            qty = rng.choice(L.HALF_WORDS[lang][.5])
        else:
            code, qty = rng.choice(list(s["units"])), R.vague(lang, rng)
        it = {"kind": "add", "qty_s": qty, "unit_s": unit_word(biz, code, lang, rng), "ref": ref}
        return it, B.out_clarify(reason, [s["sku"]], R.question(lang, reason, p=s["name"])), \
            {"skus": [s["sku"]], "unit": code}
    if reason == "unknown_unit":
        # Ask about an unregistered synonym for a pack this item actually sells.
        cands = [w for code in s["units"] for w in UNIT_WORDS[code]
                 if w not in biz["unit_aliases"] and w.upper() not in KNOWN_UNITS
                 and w not in ("box wala carton", "bundle roll", "chakka", "coil", "kilo gram")]
        if not cands:
            return None
        q = B.pick_qty(rng, False)
        it = {"kind": "add", "qty_s": R.qty(lang, q, rng), "unit_s": rng.choice(cands), "ref": ref}
        return it, B.out_clarify(reason, [s["sku"]], R.question(lang, reason, p=s["name"])), \
            {"skus": [s["sku"]], "qty": q}
    if reason == "missing_unit_conversion":
        q = B.pick_qty(rng, False)
        it = {"kind": "add", "qty_s": R.qty(lang, q, rng), "unit_s": unit_word(biz, missing_code, lang, rng), "ref": ref}
        return it, B.out_clarify(reason, [s["sku"]], R.question(lang, reason, p=s["name"], base=s["base_unit"])), \
            {"skus": [s["sku"]], "qty": q}
    # not_in_catalogue: prefer same-industry near misses (types not stocked), else another industry
    stocked = {c["name"].lower() for c in cat}
    pool = [p for p in PRODUCTS[ind] if not any(p[0].lower() in n for n in stocked)]
    if not pool or rng.random() < 0.3:
        pool = PRODUCTS[rng.choice([i for i in TRAIN_INDUSTRIES if i != ind])]
    p = rng.choice(pool)
    absent = rng.choice(p[4])
    if any(absent in c["aliases"] or absent.lower() in c["name"].lower() for c in cat):
        return None
    uw = unit_word(biz, p[1], lang, rng)
    it = {"kind": "add", "qty_s": R.qty(lang, B.pick_qty(rng, False), rng), "unit_s": uw, "ref": absent}
    return it, B.out_clarify(reason, [], R.question(lang, reason, p=absent)), {"skus": []}


NON_ANSWER = {
    "en": ["not sure", "whatever is usual", "you decide", "same as always"],
    "hi_roman": ["pata nahi", "jo theek lage", "aap dekh lo", "jaisa hamesha"],
    "hi_native": ["पता नहीं", "जो ठीक लगे", "आप देख लो"],
    "kn_roman": ["gottilla", "neeve nodi", "yaavaglu haage"],
    "kn_native": ["ಗೊತ್ತಿಲ್ಲ", "ನೀವೇ ನೋಡಿ", "ಯಾವಾಗಲೂ ಹಾಗೆ"],
    "ta_roman": ["theriyala", "neenga paathu podunga", "eppavum pola"],
    "ta_native": ["தெரியல", "நீங்க பாத்து போடுங்க", "எப்பவும் போல"],
    "mixed": ["pata nahi bhai", "jo theek lage", "you decide bhai"],
}

REASONS = ["ambiguous_product", "ambiguous_quantity", "unknown_unit", "missing_unit_conversion", "not_in_catalogue"]


def scen_clarify(biz, rng, lang, reason=None, *, size=None):
    st = history(biz, rng, p_cur=.76, p_prev=.56)
    reason = reason or ("ambiguous_quantity" if any(x["name"].endswith(" rupee") for x in biz["catalogue"])
                        and rng.random() < .65 else rng.choice(REASONS))
    r = _problem_line(biz, rng, lang, reason)
    if not r:
        return None
    it, out, prob = r
    # Every five-shop group already gives a nickname with a missing conversion.
    # Use other unambiguous names for direct examples of that blocker.
    if size is not None and reason == "missing_unit_conversion" and it["ref"] in LABELS:
        product = item_by(biz["catalogue"], prob["skus"][0])
        it["ref"] = rng.choice([a for a in B.unique_refs(biz["catalogue"], product) if a not in LABELS])
    if size is not None and reason in ("unknown_unit", "ambiguous_quantity") and not it.get("price_only"):
        product = item_by(biz["catalogue"], prob["skus"][0])
        labels = [a for a in B.unique_refs(biz["catalogue"], product) if a in LABELS]
        if labels:
            it["ref"] = rng.choice(labels)
    items = [it]
    used = set(prob["skus"])
    extra = rng.choice([0, 0, 1, 2, 4, 6]) if size is None else (0, 0, 0, 1, 2, rng.randint(3, 6))[size]
    if size == 0 and not it.get("price_only"):
        it["compact"] = True
    for _ in range(extra):  # fine lines that must NOT apply (atomic)
        x = line_intent(biz, rng, lang, "add", live={ln["sku"] for ln in st["current"]}, exclude=used)
        if x:
            used.add(x[0]["sku"])
            items.append(x[1])
    rng.shuffle(items)
    body = R.order(lang, items, rng)
    msg = body if size == 0 else R.finish(lang, body, rng)
    return st, R.noisy(lang, msg, protected_items(lang, items), rng), out


def non_order(biz, rng, lang):
    cat = biz["catalogue"]
    count = rng.randint(4, 6) if rng.random() < .34 else 1
    chosen = rng.sample(cat, min(count, len(cat)))
    refs = [pick_ref(cat, c, rng) for c in chosen]
    labels = [(c, a) for c in cat for a in B.unique_refs(cat, c) if a in LABELS]
    if labels and rng.random() < .32:
        c, label = rng.choice(labels)
        refs[chosen.index(c) if c in chosen else 0] = label
    if count == 1 and rng.random() < .17:
        msg = rng.choice(L.INJECTION[lang])
    else:
        msg = R.non_order(lang, refs, rng)
    spans = [ref for ref in refs if ref in msg]
    return R.noisy(lang, R.finish(lang, msg, rng), spans, rng)


def scen_reject(biz, rng, lang):
    return history(biz, rng, p_cur=.76, p_prev=.56), non_order(biz, rng, lang), B.OUT_REJECT


def scen_multiturn(biz, rng, lang):
    """Keep every unresolved turn atomic. Legacy questions carry all binding information."""
    st = history(biz, rng, p_cur=.72)
    live = {ln["sku"] for ln in st["current"]}
    cat = biz["catalogue"]
    confirm = bool(live and rng.random() < .21)
    if confirm:
        reason = "ambiguous_quantity"
        ln = rng.choice(st["current"])
        s = item_by(cat, ln["sku"])
        code = rng.choice(list(s["units"]))
        word = unit_word(biz, code, lang, rng)
        q = rng.choice([n for n in (2, 3, 5, 10, 12) if n * s["units"][code] != ln["qty"]])
        question = L.confirm_total(lang, s["name"], R.qty(lang, q, rng), word)
        it = dict(kind="set", ref=pick_ref(cat, s, rng), qty_s=L.render_range(lang, q - 1, q, rng), unit_s=word)
        prob = dict(skus=[ln["sku"]], qty=q, unit=code)
        first_out = B.out_clarify(reason, prob["skus"], question)
    else:
        reason = rng.choice(REASONS)
        r = _problem_line(biz, rng, lang, reason)
        if not r:
            return None
        it, first_out, prob = r
    pending = first_out["clarify"].copy()
    st["pending"] = pending
    extra = []
    if rng.random() < .22:
        st["legacy"] = True  # builder flag only, never part of the prompt
        if reason in ("ambiguous_product", "unknown_unit"):
            measure = L._measure(lang, it["qty_s"], it["unit_s"])
            pending["question"] = measure + ", " + pending["question"]
    else:
        if rng.random() < .45:
            action = rng.choice(["add", "set", "remove"]) if live.difference(prob["skus"]) else "add"
            x = line_intent(biz, rng, lang, action, live=live, among=live if action != "add" else None,
                            exclude=prob["skus"])
            if x:
                extra.append(x)
        pending["message"] = R.finish(lang, R.order(lang, [it] + [e[1] for e in extra], rng), rng)
    blocked_ops = [e[0] for e in extra]

    def reply(text, out):
        # Lock the whole answer, including negations and ordinals. Allow only leading disfluencies.
        return st, R.noisy(lang, text, [text], rng), out

    kind = rng.choices(["resolve", "decline_with_new_edit", "still_unclear", "reject"], [61, 17, 11, 11])[0]
    if kind == "reject":
        return st, non_order(biz, rng, lang), B.OUT_REJECT

    if kind == "still_unclear":
        if reason == "ambiguous_product":
            text = R.reply(lang, "give_qty", {"qty_s": R.qty(lang, prob["qty"], rng), "unit_s": it["unit_s"]}, rng)
        elif reason in ("unknown_unit", "missing_unit_conversion"):
            # A range would answer the unit and turn this into ambiguous_quantity (blind review BL203/BL204),
            # so the still-unclear reply to a unit question is a non-answer.
            text = rng.choice(NON_ANSWER.get(lang, NON_ANSWER["en"]))
        else:
            text = R.vague(lang, rng)
        return reply(text, first_out)

    excluded = set(prob["skus"]) | {op["sku"] for op in blocked_ops}
    if kind == "decline_with_new_edit" or reason == "not_in_catalogue":
        action = rng.choice(["add", "set", "remove"]) if live - excluded and kind == "decline_with_new_edit" else "add"
        x = line_intent(biz, rng, lang, action, live=live, among=live if action != "add" else None, exclude=excluded)
        if not x:
            return None
        edit_s = R.order(lang, [x[1]], rng)
        # A direct substitute answers "what should I use instead?" without a refusal.
        text = edit_s if kind == "resolve" else R.reply(lang, kind, {"edit_s": edit_s}, rng)
        return reply(text, B.out_apply(blocked_ops + [x[0]]))

    # resolve
    if confirm:
        text = R.reply(lang, "confirm", {}, rng)
        op = dict(op="set", sku=prob["skus"][0], qty=prob["qty"], unit=prob["unit"])
    elif reason == "ambiguous_product":
        chosen = rng.choice(prob["skus"])
        pick = item_by(cat, chosen)
        ref = pick_ref(cat, pick, rng)
        if not ref:
            return None
        ordinal = prob["shown"].index(chosen) + 1
        payload = {"ref": ref}
        if ordinal <= 3 and rng.random() < 0.65:
            payload = {"ordinal": ordinal} if rng.random() < 0.6 else {"ref": ref, "ordinal": ordinal}
        text = R.reply(lang, "select_candidate", payload, rng)
        op = {"op": amount_action(chosen, live), "sku": chosen, "qty": prob["qty"], "unit": prob["unit"]}
    elif reason == "ambiguous_quantity":
        q = rng.choice([1, 2, 3, 5, 10])
        text = R.reply(lang, "give_qty", {"qty_s": R.qty(lang, q, rng),
                                          "unit_s": unit_word(biz, prob["unit"], lang, rng)}, rng)
        sku = prob["skus"][0]
        op = {"op": amount_action(sku, live), "sku": sku, "qty": q, "unit": prob["unit"]}
    else:  # unknown_unit / missing_unit_conversion: customer restates in a sold unit
        s = item_by(cat, prob["skus"][0])
        code = rng.choice(list(s["units"]))
        if reason == "unknown_unit" and rng.random() < 0.5:
            q = prob["qty"]
            text = R.reply(lang, "give_unit", {"unit_s": unit_word(biz, code, lang, rng)}, rng)
        else:
            q = rng.choice([1, 2, 3, 5, 10, 12])
            text = R.reply(lang, "give_qty", {"qty_s": R.qty(lang, q, rng),
                                              "unit_s": unit_word(biz, code, lang, rng)}, rng)
        op = {"op": amount_action(s["sku"], live), "sku": s["sku"], "qty": q, "unit": code}
    ops = blocked_ops + [op]
    if rng.random() < .29:
        # An answer can settle the first issue and introduce a different blocker.
        other = rng.choice([v for v in REASONS if v != reason])
        issue = _problem_line(biz, rng, lang, other)
        if issue and excluded.isdisjoint(issue[2]["skus"]):
            return reply(text + rng.choice(L.JOIN[lang]) + R.order(lang, [issue[0]], rng), issue[1])
    if rng.random() < .43:
        action = rng.choice(["add", "set", "remove"]) if live - excluded else "add"
        x = line_intent(biz, rng, lang, action, live=live, among=live if action != "add" else None, exclude=excluded)
        if x:
            ops.append(x[0])
            text = text + rng.choice(L.JOIN[lang]) + R.order(lang, [x[1]], rng)
    return reply(text, B.out_apply(ops))


def scen_counterfactual(biz, rng, lang, *, balanced=False):
    """Five readings of one message; history is shared across the group so only the catalogue differs."""
    rows = B.scen_counterfactual(biz, rng, lang, inflect=True)
    if not rows:
        return None
    st = history(biz, rng, p_cur=.75, p_prev=.56)
    # Draw wording and noise once. Either possible match may already be in the draft.
    _, base, first, _ = rows[0]
    alias, = [a for a in LABELS if a in base]
    op = first["operations"][0]
    line = dict(kind="add", ref=alias, qty_s=R.qty(lang, op["qty"], rng),
                unit_s=unit_word(biz, op["unit"], lang, rng), more=rng.random() < .28)
    old_by_sku = {c["sku"]: c["name"] for c in biz["catalogue"]}
    extra = []
    if balanced:
        targets = {item_by(shop["catalogue"], o["operations"][0]["sku"])["name"]
                   for _, _, o, shop in rows if o["operations"]}
        live = {ln["sku"] for ln in st["current"]}
        used = {sku for sku, name in old_by_sku.items() if name in targets}
        line["more"] &= bool(live & used)
        # Include ordinary lines that must wait if the nickname cannot be resolved.
        # Use the same products in all five shops, distinct from both nickname targets.
        for _ in range(rng.choice([0, 0, 0, 1, 2, 3, 5])):
            edit = line_intent(biz, rng, lang, "add", live=live, exclude=used)
            if not edit:
                break
            op, item = edit
            if item["ref"] in LABELS:
                item["ref"] = old_by_sku[op["sku"]]
            extra.append(edit)
            used.add(op["sku"])
    msg = R.finish(lang, R.order(lang, [line] + [item for _, item in extra], rng), rng)
    msg = R.noisy(lang, msg, [msg], rng)
    out = []
    for _st, _, o, shop in rows:
        # remap history SKUs into this shop's fresh ids by name
        name_to_new = {c["name"]: c["sku"] for c in shop["catalogue"]}
        h = {"current": [{"sku": name_to_new[old_by_sku[ln["sku"]]], "qty": ln["qty"]} for ln in st["current"]],
             "previous": [{"sku": name_to_new[old_by_sku[ln["sku"]]], "qty": ln["qty"]} for ln in st["previous"]],
             "pending": None}
        if o["operations"]:
            op = o["operations"][0]
            op["op"] = amount_action(op["sku"], {ln["sku"] for ln in h["current"]}, line["more"])
            o["operations"].extend(dict(edit, sku=name_to_new[old_by_sku[edit["sku"]]]) for edit, _ in extra)
        out.append((h, msg, o, shop))
    return out


# category -> (function, target share of emitted rows)
QUOTAS = {
    "apply": (scen_apply, 0.43),
    "clarify": (scen_clarify, 0.17),
    "multiturn": (scen_multiturn, 0.15),
    "reject": (scen_reject, 0.10),
    "counterfactual": (scen_counterfactual, 0.15),
}
