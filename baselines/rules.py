"""Rules + fuzzy-matching baseline for OrderBench-IN. Stdlib only.

What a competent engineer would write in a day without a model:
- split the message into clauses on joiners, find catalogue aliases/names by longest fuzzy match,
- read the nearest number (digits, Indic digits, a small number-word table) and the nearest unit word,
- detect remove/cancel/repeat/non-order keywords,
- clarify when an alias maps to 2+ SKUs, a unit word is unknown, a unit has no conversion, or no product matched.
Usage: python baselines/rules.py --bench bench/orderbench_v0.jsonl --out runs/rules_preds.jsonl
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import unicodedata

INDIC = str.maketrans("०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯௦௧௨௩௪௫௬௭௮௯", "0123456789" * 3)
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "twelve": 12, "dozen": 12, "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
        "chhe": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "barah": 12, "bees": 20,
        "ondu": 1, "eradu": 2, "mooru": 3, "naalku": 4, "aidu": 5, "hattu": 10, "onnu": 1, "rendu": 2, "moonu": 3,
        "naalu": 4, "anju": 5, "pathu": 10, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "दस": 10,
        "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ಐದು": 5, "ಹತ್ತು": 10, "ஒரு": 1, "ஒன்று": 1, "இரண்டு": 2, "மூன்று": 3,
        "ஐந்து": 5, "பத்து": 10, "half": 0.5, "aadha": 0.5, "adha": 0.5, "dedh": 1.5, "dhai": 2.5}
REMOVE = ["remove", "hata", "nikal", "cancel kar", "nahi chahiye", "mat bhej", "beda", "venaam", "வேண்டாம்", "வேணாம்",
          "ಬೇಡ", "हटा", "नहीं चाहिए", "drop"]
CANCEL = ["cancel the whole", "poora order cancel", "pura order cancel", "पूरा ऑर्डर कैंसल", "full order cancel",
          "cancel everything", "order cancel"]
REPEAT = ["same as last", "pichli baar", "last time", "pichhle", "पिछली बार", "हमेशा", "kalada haage", "ಹಿಂದಿನ",
          "pona thadava", "போன தடவை", "repeat"]
NON_ORDER = ["rate", "price", "kitne ka", "payment", "paid", "bill", "balance", "baaki", "ಬಾಕಿ", "பேமெண்ட்", "ignore",
             "kab aayega", "when will", "complaint", "?"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).translate(INDIC).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s.]", " ", s)).strip()


def find_products(msg, cat):
    """Return list of (pos, skus, alias) for non-overlapping longest matches; fuzzy fallback on tokens."""
    terms = {}
    for c in cat:
        for a in c.get("aliases", []) + [c["name"]]:
            terms.setdefault(norm(a), set()).add(c["sku"])
    hits, taken = [], []
    for t in sorted(terms, key=len, reverse=True):
        if len(t) < 3:
            continue
        for m in re.finditer(r"(?<!\w)" + re.escape(t) + r"(?!\w)", msg):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            hits.append((m.start(), sorted(terms[t]), t))
    if not hits:  # fuzzy: best close match of any 1-3 word window
        words = msg.split()
        best = (0.0, None)
        for n in (3, 2, 1):
            for i in range(len(words) - n + 1):
                w = " ".join(words[i:i + n])
                for t in terms:
                    r = difflib.SequenceMatcher(None, w, t).ratio()
                    if r > best[0]:
                        best = (r, (msg.find(w), sorted(terms[t]), t))
        if best[0] >= 0.82:
            hits.append(best[1])
    return sorted(hits)


def nearest_number(msg, pos):
    toks = [(m.start(), m.group()) for m in re.finditer(r"\d+(?:\.\d+)?|\w+", msg)]
    best = None
    for p, t in toks:
        v = float(t) if re.fullmatch(r"\d+(?:\.\d+)?", t) else NUMW.get(t)
        if v is None:
            continue
        d = abs(p - pos)
        if best is None or d < best[0]:
            best = (d, v)
    return best[1] if best and best[0] < 40 else None


def nearest_unit(msg, pos, unit_aliases):
    best = None
    for w, code in unit_aliases.items():
        for m in re.finditer(r"(?<!\w)" + re.escape(norm(w)) + r"(?!\w)", msg):
            d = abs(m.start() - pos)
            if best is None or d < best[0]:
                best = (d, code)
    return best[1] if best and best[0] < 40 else None


def clarify(reason, cands, q="Please confirm?"):
    return {"decision": "clarify", "operations": [], "reject": None,
            "clarify": {"reason": reason, "candidates": cands, "question": q}}


def predict(inp):
    msg = norm(inp["message"])
    cat = {c["sku"]: c for c in inp["catalogue"]}
    ua = {norm(k): v for k, v in inp["unit_aliases"].items()}
    if any(k in msg for k in CANCEL):
        return {"decision": "apply", "operations": [{"op": "cancel"}], "clarify": None, "reject": None}
    ops = []
    if any(norm(k) in msg for k in REPEAT) and inp.get("previous"):
        ops.append({"op": "repeat_previous"})
    hits = find_products(msg, inp["catalogue"])
    if not hits:
        if ops:
            return {"decision": "apply", "operations": ops, "clarify": None, "reject": None}
        if inp.get("pending") and inp["pending"].get("candidates"):
            # reply to pending: pick by ordinal words, else first candidate
            c = inp["pending"]["candidates"]
            idx = 1 if re.search(r"\b(second|doosra|dusra|2nd|ರಡನೇ|ரெண்டாவது)\b", msg) else 0
            return clarify("ambiguous_product", c) if len(c) > 1 and idx >= len(c) else \
                {"decision": "apply", "operations": [{"op": "add", "sku": c[min(idx, len(c) - 1)], "qty": 1,
                                                      "unit": cat[c[0]]["base_unit"]}], "clarify": None, "reject": None}
        if any(norm(k) in msg for k in NON_ORDER):
            return {"decision": "reject", "operations": [], "clarify": None, "reject": {"reason": "not_an_order"}}
        if re.search(r"\d", msg):
            return clarify("not_in_catalogue", [])
        return {"decision": "reject", "operations": [], "clarify": None, "reject": {"reason": "not_an_order"}}
    for pos, skus, _alias in hits:
        if len(skus) > 1:
            return clarify("ambiguous_product", skus)
        sku = skus[0]
        seg = msg[max(0, pos - 40): pos + 60]
        if any(norm(k) in seg for k in REMOVE):
            ops.append({"op": "remove", "sku": sku})
            continue
        q = nearest_number(msg, pos)
        code = nearest_unit(msg, pos, ua)
        if q is None:
            return clarify("ambiguous_quantity", [sku])
        if code is None:
            code = cat[sku]["base_unit"]
        if code not in cat[sku]["units"]:
            return clarify("missing_unit_conversion", [sku])
        ops.append({"op": "add", "sku": sku, "qty": q, "unit": code})
    return {"decision": "apply", "operations": ops, "clarify": None, "reject": None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default="bench/orderbench_v0.jsonl")
    ap.add_argument("--out", default="runs/rules_preds.jsonl")
    a = ap.parse_args()
    import os
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.bench, encoding="utf-8") as f, open(a.out, "w", encoding="utf-8", newline="") as g:
        for line in f:
            r = json.loads(line)
            try:
                out = predict(r["input"])
            except Exception as e:  # a baseline never crashes the run
                out = {"error": str(e)}
            g.write(json.dumps({"id": r["id"], "raw": json.dumps(out, ensure_ascii=False)}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
