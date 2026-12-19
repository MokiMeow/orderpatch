"""Adaptive Data message-rewrite pipeline (Adaption platform). Gold labels never leave our control.

Steps:
  build    data/train_v1.jsonl -> data/rewrite_seed.jsonl  (prompt = rewrite request with protected spans, completion = seed message)
  upload   upload seed file, print dataset id
  estimate run(estimate=True) with blueprint and recipes off (free; prints credit cost)
  run      start the adaptation (SPENDS CREDITS: only after approval)
  fetch    download adapted rows, keep only rewrites whose protected spans survive with the same counts
The key is read from ~/.adaption/key and never printed.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANG_NAME = {"en": "English", "hi_roman": "Hindi in Roman script (Hinglish)", "hi_native": "Hindi in Devanagari script",
             "kn_roman": "Kannada in Roman script", "kn_native": "Kannada in Kannada script",
             "ta_roman": "Tamil in Roman script", "ta_native": "Tamil in Tamil script",
             "mixed": "Hindi-English code-mixed, Roman script"}
BLUEPRINT = ("You write one short WhatsApp message from an Indian shop owner to their distributor. "
             "Rewrite the given message naturally in the requested language and script, the way a real shopkeeper types: "
             "short, informal, may drop words. Keep every protected span exactly as written, the same number of times, "
             "with the same meaning, quantity, unit and action (add, change, remove, cancel, repeat). Do not add or drop "
             "products. Return only the message, no quotes, no explanation.")


def client():
    from adaption import Adaption
    key = (Path.home() / ".adaption" / "key").read_text(encoding="utf-8-sig").strip()
    return Adaption(api_key=key)


def protected_spans(inp: dict) -> list[str]:
    msg = inp["message"]
    terms = set()
    for c in inp["catalogue"]:
        terms.update(a for a in c["aliases"] + [c["name"]] if len(a) >= 2)
    terms.update(inp["unit_aliases"])
    found, taken = [], []
    for t in sorted(terms, key=len, reverse=True):
        for m in re.finditer(r"(?<!\w)" + re.escape(t) + r"(?!\w)", msg):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((m.start(), t))
    for m in re.finditer(r"\d+(?:\.\d+)?|[०-९೦-೯௦-௯]+", msg):
        if not any(m.start() < e and s < m.end() for s, e in taken):
            found.append((m.start(), m.group()))
    return [t for _, t in sorted(found)]


def has_number_word(lang: str, msg: str) -> bool:
    sys.path.insert(0, str(ROOT))
    from gen import lang as L
    toks = re.findall(r"[^\s,.;:!?]+", msg)
    for n in (1, 2):
        for i in range(len(toks) - n + 1):
            t = " ".join(toks[i:i + n])
            if re.fullmatch(r"\d+(?:\.\d+)?", t):
                continue
            for lg in {lang, "en", "hi_roman", "hi_native", "kn_roman", "kn_native", "ta_roman", "ta_native"}:
                try:
                    if L.parse_qty_hint(lg, t) is not None:
                        return True
                except Exception:
                    pass
    return bool(re.search(r"[०-९೦-೯௦-௯]", msg))


def build_single(n: int, seed: int, out: Path):
    """v2 seeds (REVIEW_ASTRA_4): one add on a SKU absent from the draft, digit quantity, one ref, one unit word."""
    sys.path.insert(0, str(ROOT))
    from scripts.rewrite_filter import check
    rows = [json.loads(l) for l in open(ROOT / "data/train_v1.jsonl", encoding="utf-8")]
    rng = random.Random(seed)
    rng.shuffle(rows)
    keep, per_lang = [], Counter()
    cap = max(1, n // len(LANG_NAME) + 1)
    for r in rows:
        if r.get("group") or per_lang[r["lang"]] >= cap:
            continue
        inp = json.loads(r["prompt"].split("INPUT:\n", 1)[1])
        gold = json.loads(r["completion"])
        ops = gold["operations"]
        if inp["pending"] or gold["decision"] != "apply" or len(ops) != 1 or ops[0]["op"] != "add":
            continue
        op = ops[0]
        if any(l["sku"] == op["sku"] for l in inp["current"]) or not float(op["qty"]).is_integer():
            continue
        item = next(c for c in inp["catalogue"] if c["sku"] == op["sku"])
        msg = inp["message"]
        refs = [a for a in sorted(item["aliases"] + [item["name"]], key=len, reverse=True)
                if re.search(r"(?<!\w)" + re.escape(a.casefold()) + r"(?!\w)", msg.casefold())]
        units = [w for w, c in inp["unit_aliases"].items() if c == op["unit"]
                 and re.search(r"(?<!\w)" + re.escape(w.casefold()) + r"(?!\w)", msg.casefold())]
        if not refs or len(units) != 1:
            continue
        ref, unit, qty = refs[0], units[0], str(int(op["qty"]))
        others = sorted({a for c in inp["catalogue"] if c["sku"] != op["sku"] for a in c["aliases"] + [c["name"]]})
        if check(msg, lang=r["lang"], ref=ref, qty=qty, unit=unit, other_terms=others) is not None:
            continue  # the seed itself must pass the filter the rewrite will face
        prompt = (f"Language and script: {LANG_NAME[r['lang']]}\n"
                  f"Protected spans (keep exactly once each): {json.dumps([qty, unit, ref], ensure_ascii=False)}\n"
                  f"Message: {msg}")
        keep.append({"source_id": r["id"], "lang": r["lang"], "prompt": prompt, "completion": msg,
                     "ref": ref, "qty": qty, "unit": unit, "others": json.dumps(others, ensure_ascii=False)})
        per_lang[r["lang"]] += 1
        if len(keep) >= n:
            break
    with open(out, "w", encoding="utf-8", newline="") as f:
        for k in keep:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
    print(f"wrote {len(keep)} single-add seeds to {out}", dict(per_lang))


def build(n: int, seed: int, out: Path):
    rows = [json.loads(l) for l in open(ROOT / "data/train_v1.jsonl", encoding="utf-8")]
    rng = random.Random(seed)
    pool = [r for r in rows if r["category"] in ("apply", "clarify") and r["group"] is None]
    rng.shuffle(pool)
    keep = []
    for r in pool:
        inp = json.loads(r["prompt"].split("INPUT:\n", 1)[1])
        if inp["pending"]:
            continue
        g0 = json.loads(r["completion"])
        if any(o["op"] != "add" for o in g0["operations"]):
            continue  # only pure additions: a rewrite cannot silently flip polarity or correction direction
        if not survives(protected_spans(inp), inp["message"]):
            continue  # the seed itself must pass the same check the rewrite will face
        spans = protected_spans(inp)
        gold = json.loads(r["completion"])
        skus = [o["sku"] for o in gold["operations"] if "sku" in o]
        skus += (gold.get("clarify") or {}).get("candidates", [])
        cat = {c["sku"]: c for c in inp["catalogue"]}
        # every ordered/candidate SKU must be named by a protected alias, every quantity must be in digits
        if not all(any(s in cat[k]["aliases"] + [cat[k]["name"]] for s in spans) for k in skus if k in cat):
            continue
        qtys = [o["qty"] for o in gold["operations"] if "qty" in o]
        digits = Counter(t for t in spans if re.fullmatch(r"\d+(?:\.\d+)?", t))
        need = Counter(str(int(q)) if float(q).is_integer() else str(q) for q in qtys)
        if any(digits[k] < v for k, v in need.items()):
            continue
        if gold["decision"] == "clarify" and gold["clarify"]["reason"] in ("ambiguous_quantity", "not_in_catalogue",
                                                                          "unknown_unit"):
            continue  # vague amounts, absent products and unknown unit words have nothing safe to protect
        if has_number_word(r["lang"], inp["message"]):
            continue  # only digit quantities, so the digit check below can prove nothing changed
        if len(spans) < 2:
            continue
        prompt = (f"Language and script: {LANG_NAME[r['lang']]}\n"
                  f"Protected spans (keep exactly): {json.dumps(spans, ensure_ascii=False)}\n"
                  f"Message: {inp['message']}")
        keep.append({"source_id": r["id"], "lang": r["lang"], "prompt": prompt, "completion": inp["message"],
                     "protected": json.dumps(spans, ensure_ascii=False)})
        if len(keep) >= n:
            break
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        for k in keep:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
    print(f"wrote {len(keep)} seed rows to {out}", Counter(k["lang"] for k in keep))


BLUEPRINT_VARIED = ("You write one WhatsApp message from an Indian shop owner to their distributor, in the requested "
                    "language and script. Make it clearly different from the given message: change word order, the "
                    "greeting or no greeting, the verb, the joiners between items, use local shorthand (pls, bhejo, "
                    "kalsi, anuppu, pcs, pkt), one small typo in a non-protected word is fine. Keep every protected span "
                    "exactly as written, the same number of times, attached to the same quantity and unit. Same items, "
                    "same amounts, same action (add). Do not add, drop or negate any item. Return only the message.")
VARIANT = "minimal"


def run_kwargs():
    bp, ln = (BLUEPRINT_VARIED, "concise") if VARIANT == "varied" else (BLUEPRINT, "minimal")
    kw = dict(column_mapping={"prompt": "prompt", "completion": "completion"},
              recipe_specification={"recipes": {"prompt_rephrase": False, "deduplication": False,
                                                "reasoning_traces": False}},
              brand_controls={"blueprint": bp, "length": ln},
              training_type="instruction_dataset")
    if VARIANT == "localize":
        kw["localize"] = {"pairs": [{"country": "IN", "language": x} for x in ("hi", "kn", "ta")], "sample_rate": 1.0}
    return kw


def survives(spans: list[str], text: str) -> bool:
    """Every protected span with the same count, and no new or missing digits."""
    need = Counter(spans)
    if not all(len(re.findall(r"(?<!\w)" + re.escape(s) + r"(?!\w)", text)) == c for s, c in need.items()):
        return False
    want = Counter(t for t in spans if re.fullmatch(r"\d+(?:\.\d+)?", t))
    rest = text
    for s in sorted({s for s in spans if not re.fullmatch(r"\d+(?:\.\d+)?", s)}, key=len, reverse=True):
        rest = re.sub(r"(?<!\w)" + re.escape(s) + r"(?!\w)", " ", rest)
    if Counter(re.findall(r"\d+(?:\.\d+)?", rest)) != want:
        return False
    low = text.casefold()
    return not any(w in low for w in NEGATIONS)


NEGATIONS = ["cancel", "remove", "nahi", "nahin", "mat ", "hata", "rehne do", "chhod", "beda", "bedi", "venaam",
             "vendam", "vendaam", "nako", "don't", "dont", "no need", "skip", "drop", "नहीं", "मत ", "हटा", "रहने दो",
             "ಬೇಡ", "ತೆಗೆ", "வேணாம்", "வேண்டாம்", "எடுத்துடுங்க", "instead", "badle", "badal", "change", "only"]


sys.path.insert(0, str(ROOT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["build", "build_single", "upload", "estimate", "run", "status", "fetch"])
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--file", default="data/rewrite_seed.jsonl")
    ap.add_argument("--dataset")
    ap.add_argument("--confirm-spend", action="store_true")
    ap.add_argument("--variant", choices=["minimal", "varied", "localize"], default="minimal")
    a = ap.parse_args()
    global VARIANT
    VARIANT = a.variant
    path = ROOT / a.file
    if a.step == "build":
        return build(a.n, a.seed, path)
    if a.step == "build_single":
        return build_single(a.n, a.seed, path)
    c = client()
    if a.step == "upload":
        r = c.datasets.upload_file(str(path), name=path.stem)
        print(r.model_dump_json(indent=1)[:800])
    elif a.step == "estimate":
        r = c.datasets.run(a.dataset, estimate=True, **run_kwargs())
        print(r.model_dump_json(indent=1)[:2000])
    elif a.step == "run":
        if not a.confirm_spend:
            sys.exit("refusing to spend credits without --confirm-spend")
        r = c.datasets.run(a.dataset, job_specification={"idempotency_key": f"rewrite-{a.variant}-{a.dataset}"}, **run_kwargs())
        print(r.model_dump_json(indent=1)[:2000])
    elif a.step == "status":
        print(c.datasets.get_status(a.dataset).model_dump_json(indent=1)[:2000])
    elif a.step == "fetch":
        raw = c.datasets.download(a.dataset, file_format="jsonl").read()
        out_raw = ROOT / "data" / f"rewrite_out_{a.dataset[:8]}.jsonl"
        out_raw.write_bytes(raw)
        rows = [json.loads(l) for l in raw.decode("utf-8-sig").splitlines() if l.strip()]
        print("downloaded", len(rows), "rows; columns:", sorted(rows[0]) if rows else None)
        seeds = {json.loads(l)["prompt"]: json.loads(l) for l in open(path, encoding="utf-8")}
        kept, why = [], Counter()
        for r in rows:
            p = r.get("prompt") or r.get("original_prompt") or ""
            src = next((s for s in seeds.values() if s["source_id"] == r.get("source_id")), None) or seeds.get(p)
            if src is None:  # join on the seed message embedded in the prompt
                src = next((s for s in seeds.values() if s["completion"] in p), None)
            new = (r.get("enhanced_completion") or "").strip()
            if src is None:
                why["unjoinable"] += 1
                continue
            if not new or new == src["completion"]:
                why["empty_or_same"] += 1
                continue
            if "ref" in src:  # v2 single-add seeds: strict filter
                from scripts.rewrite_filter import check
                res = check(new, lang=src["lang"], ref=src["ref"], qty=src["qty"], unit=src["unit"],
                            other_terms=json.loads(src["others"]))
                why[res or "kept"] += 1
                if res is None:
                    kept.append({"source_id": src["source_id"], "lang": src["lang"], "seed": src["completion"],
                                 "rewrite": new})
                continue
            spans = json.loads(src["protected"])
            if False:
                why["empty_or_same"] += 1
            elif "\n" in new and "\n" not in src["completion"] and len(new) > 3 * len(src["completion"]):
                why["too_long"] += 1
            elif not survives(spans, new):
                why["span_or_digit_or_polarity"] += 1
            else:
                why["kept"] += 1
                kept.append({"source_id": src["source_id"], "lang": src["lang"], "seed": src["completion"],
                             "rewrite": new})
        out = ROOT / "data" / f"rewrite_kept_{a.dataset[:8]}.jsonl"
        with open(out, "w", encoding="utf-8", newline="") as f:
            for k in kept:
                f.write(json.dumps(k, ensure_ascii=False) + "\n")
        print(dict(why), "->", out)
        print("kept by lang:", Counter(k["lang"] for k in kept))
        for k in kept[:12]:
            print(f"  [{k['lang']}] {k['seed']!r}\n      -> {k['rewrite']!r}")


if __name__ == "__main__":
    main()
