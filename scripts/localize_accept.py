"""Screen localized single adds against local training inputs, never platform echoes.

Run with .venv-api/Scripts/python.exe scripts/localize_accept.py data/rewrite_out_localize.jsonl
The output is a review queue. Merge added_unit_words into the shop aliases only
after review. Gold stays unchanged. Do not pass dev or benchmark rows.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gen.pools import UNIT_WORDS, unit_words  # noqa: E402
from scripts.rewrite_filter import (  # noqa: E402
    NATIVE, TAMIL_PARTICLES, WORDS, check, frame_error, norm, order_windows, valid_line,
)
from scripts.translit_check import same_name  # noqa: E402

TARGET = {lang[:2]: pattern for lang, pattern in NATIVE.items()}


def unit_index():
    idx = {}
    for code, words in UNIT_WORDS.items():
        for w in words:
            idx.setdefault(w.casefold(), set()).add(code)
        for lg in WORDS:
            for w in unit_words(code, lg):
                idx.setdefault(w.casefold(), set()).add(code)
    for code in UNIT_WORDS:
        idx.setdefault(code.casefold(), set()).add(code)
    idx["போல்ட்"] = {"THD"}
    return idx


UNITS = unit_index()


def parse_spans(spans):
    """Normalize both protected list orders to (amount, measure, name)."""
    if not isinstance(spans, list) or len(spans) != 3 or not all(isinstance(s, str) and s.strip() for s in spans):
        return None
    a, b, c = map(norm, spans)
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", b):
        a, b, c = b, c, a
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", a) or not a.strip("0."):
        return None
    return a, b, c


def accept(seed: str, spans: list[str], new: str, lang: str, *, unit_aliases=None, seed_lang=None, other_terms=()):
    """Return (None, new alias mappings) or (drop reason, {})."""
    if lang not in TARGET or not valid_line(new):
        return "shape", {}
    if norm(new.strip()) == norm(seed.strip()):
        return "unchanged", {}
    if len(new) > 1.6 * len(seed) + 20:
        return "too_long", {}
    if not any(unicodedata.category(c).startswith("L") and re.match(TARGET[lang], c) for c in new):
        return "no_target_script", {}
    if any(unicodedata.category(c)[0] in "LM" and not c.isascii() and not re.match(TARGET[lang], c)
           for c in new):
        return "wrong_script", {}
    if set(re.split(r"[\s,.!।]+", new)) & {"द्या", "पाठवा", "पाहिजे", "आणि", "नको", "करा", "पण"}:
        return "held_out_language", {}
    item = parse_spans(spans)
    if not item:
        return "not_single_item", {}
    qty, unit, ref = item
    if not any(check(seed, lang=lg, ref=ref, qty=qty, unit=unit, other_terms=other_terms) is None
               for lg in ([seed_lang] if seed_lang else WORDS)):
        return "unsafe_seed", {}
    if sorted(re.findall(r"\d+(?:\.\d+)?", new)) != sorted(re.findall(r"\d+(?:\.\d+)?", seed)):
        return "digits", {}

    # petti and pettige can mean BOX or CTN. Never pick a code by sort order.
    aliases = {norm(k): v for k, v in (unit_aliases or {}).items()}
    codes = {aliases[unit]} if unit in aliases else UNITS.get(unit, set())
    if len(codes) != 1:
        return "ambiguous_unit", {}
    code, = codes
    reason = "unit_lost"
    for size in range(1, 4):
        for u, name, frame in order_windows(new, qty, len(ref.split()), size):
            if lang == "ta" and u in TAMIL_PARTICLES:
                continue
            meanings = {aliases[u]} if u in aliases else UNITS.get(u, set())
            if meanings != codes:
                continue
            if not same_name(name, ref):
                reason = "product_lost_or_translated"
                continue
            outside = " " + " ".join(t.rstrip(",") for t in frame) + " "
            if any(same_name(name, t) or " " + norm(t) + " " in outside for t in other_terms):
                return "extra_product", {}
            # A native name or measure can supply the target script even with an English frame.
            error = frame_error(frame, lang + "_native")
            if error == "lost_script":
                error = frame_error(frame, "en")
            if error:
                return error, {}
            return None, {} if u == unit or u in aliases else {u: code}
    return reason, {}


def screen(row, source):
    """Bind a response to the original order, its SKU and the shop's unit map."""
    target = row.get("target_language_code")
    if target == "original":
        return "original_row", None
    lang = target.split("-")[0] if isinstance(target, str) else ""
    if lang not in TARGET:
        return "unknown_target", None
    if not source or source["id"] != row.get("source_id"):
        return "unknown_source", None
    x = json.loads(source["prompt"].split("INPUT:\n", 1)[1])
    gold = json.loads(source["completion"])
    ops = gold["operations"]
    if source["group"] or x["pending"] or gold["decision"] != "apply" or len(ops) != 1 or ops[0]["op"] != "add":
        return "ineligible_source", None
    op = ops[0]
    if any(line["sku"] == op["sku"] for line in x["current"]):
        return "live_line", None
    try:
        spans = json.loads(row["protected"]) if "protected" in row else [row["qty"], row["unit"], row["ref"]]
    except (KeyError, TypeError, ValueError):
        return "bad_spans", None
    item = parse_spans(spans)
    if not item:
        return "not_single_item", None
    qty, unit, ref = item
    names = {c["sku"]: {norm(a) for a in c["aliases"] + [c["name"]]} for c in x["catalogue"]}
    if ([k for k, aliases in names.items() if ref in aliases] != [op["sku"]]
            or x["unit_aliases"].get(unit) != op["unit"] or float(qty) != op["qty"]):
        return "source_mismatch", None
    seed = x["message"]
    new = row.get("enhanced_completion") or ""
    others = [t for sku, terms in names.items() if sku != op["sku"] for t in terms]
    reason, added = accept(seed, spans, new, lang, unit_aliases=x["unit_aliases"],
                           seed_lang=source["lang"], other_terms=others)
    if reason:
        return reason, None
    return None, {"source_id": source["id"], "lang": lang + "_native", "seed": seed,
                  "rewrite": new.strip(), "added_unit_words": added}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--train", type=Path, default=ROOT / "data/train_v1.jsonl")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    out = args.out or args.path.with_name(args.path.stem + "_kept.jsonl")
    if out.resolve() in {args.train.resolve(), args.path.resolve()}:
        parser.error("output must differ from both input paths")
    with args.path.open(encoding="utf-8") as f:
        rows = [json.loads(l) for l in f if l.strip()]
    wanted = {row.get("source_id") for row in rows}
    with args.train.open(encoding="utf-8") as f:
        train = {r["id"]: r for r in map(json.loads, f) if r["id"] in wanted}
    why, kept, seen = Counter(), [], set()
    for row in rows:
        reason, candidate = screen(row, train.get(row.get("source_id")))
        if candidate:
            key = candidate["source_id"], candidate["lang"]
            if key in seen:
                reason = "duplicate"
            else:
                seen.add(key)
                kept.append(candidate)
        why[reason or "kept"] += 1
    print(dict(why))
    with out.open("w", encoding="utf-8", newline="") as f:
        for k in kept:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
    for k in kept[:10]:
        print(f"[{k['lang']}] {k['seed']}\n   -> {k['rewrite']}  {k['added_unit_words'] or ''}")
    print("->", out)


if __name__ == "__main__":
    main()
