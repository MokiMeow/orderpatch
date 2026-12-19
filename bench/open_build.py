"""Build the open OrderBench-IN split from the four local snapshots, offline."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from orderpatch.core import InvalidOutput, execute
from orderpatch.uqc import unit_code
from orderpatch.validate import InvalidInput, validate_input

DEST = ROOT / "bench/orderbench_open_v1.jsonl"
CHECKSUM = DEST.with_suffix(".jsonl.sha256")
DHAI, ADITYA, KV = "dhai", "adityak2375_hf", "kiranavaani"
SOURCES = {KV: "MIT", ADITYA: "MIT", DHAI: "Apache-2.0"}
OFF = "Open Food Facts contributors (https://world.openfoodfacts.org), ODbL 1.0, DbCL 1.0"
LIMIT = 66  # per Dhai slice
SNAPSHOTS = {
    "dhai/messages.jsonl": "b22300f9870943fc08860e126116643de99d7ba41ce67a4fcf64e535cfe05efd",
    "adityak2375_hf/messages.jsonl": "a396bb3739b60e4a5150912b50304ad53667192a09937f24a933229fdfa5701d",
    "kiranavaani/messages.jsonl": "f4051955220f3b7c0cbb01680e51b0efc71fde0d508c040e4df39a8fef6a1d0d",
    "kiranavaani/data/catalogue.json": "a88a73971cfe1243c3a8ed73358bb55ff52c211dd30eba84eb8a2fe80f39a181",
    "openfoodfacts_in/products.jsonl": "ff0b8009dc93858ef57c84aa2f0553ba6a22c10e198d187649503cfe1f8b0e9a",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(name):
    text = (ROOT / "external" / name).read_text(encoding="utf-8")
    if digest(text.encode()) != SNAPSHOTS[name]:
        raise ValueError(f"Changed snapshot: {name}")
    return text


def records(name):
    return [json.loads(line) for line in snapshot(name).splitlines()]


def rank(*parts):
    return digest("|".join(("open-v1", *parts)).encode())


# One product family per case, including distractors. Extra names cover common
# transliterations and translations, not quantities or message-specific hints.
NAMES = """
adrak|ginger|adrakh|अदरक
agarbatti|incense|अगरबत्ती
aloo|potato|aalu|आलू
anda|egg|eggs|ande|अंडे
apple|seb|सेब
atta|wheat flour|aata|आटा
besan|gram flour|baisan|बेसन
bhindi|okra|bhendi|भिंडी
bindi|बिंदी
biscuit|biskut|बिस्किट
bread|bred|double roti|ब्रेड
broom|jhadu|झाड़ू
bucket|balti|बाल्टी
bun|pav|बन|पाव
butter|makhan|बटर
candle|mombatti|मोमबत्ती
chai patti|tea|chai|चाय पत्ती
chana dal|channa daal|चना दाल
chawal|rice|chaawal|चावल
chilli powder|lal mirch|लाल मिर्च
chini|sugar|cheeni|shakkar|चीनी|शक्कर
chips|wafer|चिप्स
cold drink|thanda|ठंडा
coffee|कॉफी
coriander leaf|dhaniya patta|kothimbir|धनिया पत्ता
coriander powder|dhaniya powder|धनिया पाउडर
dahi|curd|yogurt|दही
detergent|washing powder|surf|सर्फ
dhaniya|coriander|dhania|धनिया
dish bar|बर्तन साबुन
doodh|milk|dudh|दूध
gajar|carrot|gaajar|गाजर
garam masala|गरम मसाला
ghee|desi ghee|घी
gud|jaggery|gur|गुड़
hair oil|बालों का तेल
haldi|turmeric|haldee|हल्दी
hari mirch|green chilli|hari mirchi|हरी मिर्च
jeera|cumin|zeera|जीरा
kabuli chana|chole|काबुली चना
kaju|cashew|kaaju|काजू
kela|banana|केला
kishmish|raisins|kismis|किशमिश
lehsun|garlic|lahsun|लहसुन
machis|matchbox|maachis|माचिस
maggi|noodles|मैगी|नूडल्स
maida|maidaa|मैदा
marie|marie gold|मैरी
moong dal|mung daal|मूंग दाल
moongfali|peanuts|mungfali|मूंगफली
mug|loti|मग
nahane ka sabun|soap|sabun|साबुन
namak|salt|नमक
namkeen|bhujia|mixture|भुजिया
nariyal|coconut|नारियल
nariyal tel|coconut oil|nariyal ka tel|नारियल तेल
nimbu|lemon|नींबू
noodles|nudals|नूडल्स
paneer|panir|पनीर
papad|paapad|पापड़
parle g|parleg|पारले जी
phenyl|floor cleaner|फिनायल
poha|pohaa|pauwa|पोहा
pyaz|onion|pyaaz|kanda|प्याज
rajma|raajma|राजमा
refined tel|refined oil|refind tel|रिफाइंड तेल
rusk|toast|रस्क
sarson ka tel|mustard oil|sarso tel|सरसों का तेल
shampoo|sampoo|शैम्पू
sooji|suji|rava|सूजी|रवा
sunflower oil|refined oil|रिफाइंड तेल
tamatar|tomato|tamater|टमाटर
toor dal|arhar dal|tur daal|अरहर दाल|तूर दाल
toothpaste|tooth paste|manjan|टूथपेस्ट
water bottle|paani|पानी
"""
ALIASES = {line.split("|")[0]: line.split("|") for line in NAMES.strip().splitlines()}
CANONICAL = {alias: name for name, words in ALIASES.items() for alias in words[1:]}

# Manually matched barcodes. Do not use fried dal snacks for raw pulses, or
# infer a unit from a bare number in the OFF quantity field.
PRODUCT = {
    "biscuit": "8901063093522", "bread": "8904043551548", "butter": "8901262010016",
    "chips": "8901491101844", "cold drink": "8901764012303", "coffee": "8901030535895",
    "dahi": "8901262200028", "doodh": "8901262260121", "maggi": "8901058022193",
    "marie": "8901063162914", "namak": "8904043901015", "namkeen": "8904004400731",
    "noodles": "8909081005251", "paneer": "8904083300021", "parle g": "8901719134845",
    "rusk": "8901063325753", "sarson ka tel": "8906007280969", "sunflower oil": "8906007280242",
    "toothpaste": "8904109450327", "water bottle": "8906017290064", "ghee": "8906001023036",
    "atta": "8901725016838", "chini": "8906026900022", "gud": "8908006734054",
    "nariyal tel": "89002940", "refined tel": "8906007280242",
    "SKU-018": "8901262030151", "SKU-019": "8904043901015", "SKU-020": "8906026900022",
    "SKU-026": "89009949", "SKU-027": "8901058023787", "SKU-029": "8901491361026",
    "SKU-030": "8901491101837",
}


class Drop(ValueError):
    """An exclusion with a reason suitable for the audit log."""


def product_for(key, message, base, qty, products):
    code = PRODUCT.get(key)
    if key == "chips" and "kurkure" in message:
        code = PRODUCT["SKU-029"]
    if key == "namkeen" and "mixture" in message:
        code = "8904004400977"
    if key == "toothpaste" and "colgate" in message:
        return None
    if not code:
        return None
    product = products[code]
    if base in ("KGS", "LTR"):
        # Only offer a measured amount as a packaged product if it is
        # exactly attainable. Otherwise use a loose SKU for generic goods.
        match = re.fullmatch(r"([\d.]+)\s*(kg|gm?|ml|ltr|l)", product["quantity"].lower())
        size, unit = match.groups()
        if (base == "KGS") != (unit in ("kg", "g", "gm")):
            return None
        factor = 1 if unit in ("kg", "ltr", "l") else 0.001
        if qty is not None:
            packs = qty / (float(size) * factor)
            if not math.isclose(packs, round(packs)):
                return None
    return product


def units_for(unit, key):
    if unit is None:  # Only Dhai leaves the entire amount open.
        unit = "l" if key in ("doodh", "nariyal tel", "refined tel", "sarson ka tel") else "kg"
    if unit == "inr":
        raise Drop("INR without a price conversion")
    code = unit_code(unit)
    if code in ("GMS", "KGS"):
        return code, "KGS", {"KGS": 1, "GMS": 0.001}
    if code in ("MLT", "LTR"):
        return code, "LTR", {"LTR": 1, "MLT": 0.001}
    if code in ("PCS", "DOZ"):
        return code, "PCS", {"PCS": 1, "DOZ": 12}
    if code in ("PAC", "BTL"):
        return code, code, {code: 1}
    raise Drop(f"unsupported unit {unit}")


def map_line(line, message, kv, products):
    qty, unit = line["qty"], line["unit"]
    if qty is not None and (type(qty) not in (int, float) or not math.isfinite(qty) or qty <= 0):
        raise Drop("invalid quantity")
    if "sku_id" in line:
        key = line["sku_id"]
        item = kv[key]
        if line["name"] != item["name_en"]:
            raise Drop("catalogue name conflict")
        if unit != item["unit"]:
            raise Drop(f"{key} labelled {unit}, sold by {item['unit']}")
        name = item["name_en"]
        aliases = [name, item["name_hi"], *item["aliases"]]
    else:
        raw = line["item"].replace("_", " ")
        key = raw if raw in ALIASES else CANONICAL[raw]
        name = key
        aliases = ALIASES[key]
        if key == "toothpaste" and "colgate" in message:
            name = "Colgate toothpaste"
        if key == "nahane ka sabun" and "lifebuoy" in message:
            name = "Lifebuoy soap"
        if key == "chawal" and ("basmati" in message or "बासमती" in message):
            name = "Basmati rice"
        if key == "hair oil" and "नारियल" in message:
            name = "Coconut hair oil"
    code, base, units = units_for(unit, key)
    amount = None if qty is None else qty * units[code]
    if base in ("PCS", "PAC", "BTL") and amount is not None and amount % 1:
        raise Drop("fractional sale unit")
    product = product_for(key, message, base, amount, products)
    if product:
        brand = product["brands"].split(",")[0].strip()
        if "Fortune" in product["brands"]:
            brand = "Fortune"
        label = name if key in kv else product["product_name"]
        if key == "SKU-026":
            label = label.replace("Nescafe", brand)
        elif brand.casefold() not in label.casefold():
            label = f"{brand} {label}"
        name = f"{label} ({product['quantity']})"
    if key not in kv:
        key = "S" + rank(key, base, name)[:8]
    sku = dict(sku=key, name=name, aliases=list(dict.fromkeys(aliases)), base_unit=base, units=units)
    op = dict(op="add", sku=key, qty=qty, unit=code)
    return sku, op, product


def labels(row, kv, products):
    src, gold = row["src"], row["gold"]
    lines = gold if src == KV else gold["items"]
    missing = any(line["qty"] is None for line in lines)
    if src == DHAI and gold["needs_clarification"] != missing:
        raise Drop("clarification flag contradicts quantity")
    if not lines and src != DHAI:
        raise Drop("unlabelled order")
    message = row["message"].casefold()
    names = {i.get("item") for i in lines}
    if "biscuit" in names and names & {"parle_g", "marie"}:
        raise Drop("generic biscuit also fits named biscuit")
    if "water_bottle" in names and "बोतल" in message and "bisleri" not in message:
        raise Drop("bare bottle does not identify water")
    if "bindi" in names and "kumkum" in message:
        raise Drop("kumkum labelled bindi")
    return [map_line(line, message, kv, products) for line in lines]


def family(item):
    # Prevent alternative units of the same item or related distractors
    # competing for generic cues such as "dal", "tel" and "biscuit".
    name = item["aliases"][0]
    for group in ({"biscuit", "parle g", "marie"}, {"moong dal", "chana dal", "toor dal"},
                  {"sarson ka tel", "sunflower oil", "hair oil", "refined tel", "nariyal tel"},
                  {"coriander leaf", "coriander powder"}, {"nahane ka sabun", "dish bar"}):
        if name in group:
            return min(group)
    return name


def catalogue(uid, lines, pool):
    selected = [(sku, product) for sku, _, product in lines]
    used = {family(sku) for sku, _ in selected}
    target = len(lines) + 8 + int(rank(uid, "size")[:4], 16) % 5
    # Include at least one real product, even for an empty source item list.
    order = sorted(pool, key=lambda key: rank(uid, key))
    if not any(product for _, product in selected):
        first = next(key for key in order if pool[key][1] and family(pool[key][0]) not in used)
        order.insert(0, order.pop(order.index(first)))
    for key in order:
        sku, product = pool[key]
        if family(sku) not in used:
            selected.append((sku, product))
            used.add(family(sku))
            if len(selected) == target:
                break
    if len(selected) != target:
        raise ValueError(f"Insufficient distractors for {uid}")
    selected.sort(key=lambda pair: rank("position", uid, pair[0]["sku"]))
    codes = {sku["sku"]: product["code"] for sku, product in selected if product}
    return [sku for sku, _ in selected], codes


def convert(row, lines, pool):
    src, message = row["src"], row["message"]
    uid = src + ":" + row["id"]
    items, codes = catalogue(uid, lines, pool)
    native = bool(re.search("[ऀ-ॿ]", message))
    roman = bool(re.search("[a-zA-Z]", message))
    script = "mixed" if native and roman else "native" if native else "roman"
    language = "hindi" if script == "native" else "english" if src == KV and not native else "code_mixed"
    aliases = {"pkt": "PAC", "paket": "PAC", "पैकेट": "PAC", "kilo": "KGS", "किलो": "KGS",
               "darjan": "DOZ", "darzan": "DOZ", "दर्जन": "DOZ", "pis": "PCS", "nag": "PCS",
               "botal": "BTL", "बोतल": "BTL", "litter": "LTR", "लीटर": "LTR"}
    if any("GMS" in item["units"] for item in items):
        aliases.update({"graam": "GMS", "ग्राम": "GMS"})
    inp = dict(business=dict(id="B" + rank(uid)[:10], industry="grocery"), unit_aliases=aliases,
               catalogue=items, current=[], previous=[], pending=None, message=message)
    ops = [op for _, op, _ in lines]
    clarify = reject = None
    missing = next((sku for sku, op, _ in lines if op["qty"] is None), None)
    if missing:
        name = missing["aliases"][0]
        question = f"{name} kitna chahiye?"
        if script == "native":
            hindi = next(word for word in missing["aliases"] if re.search("[ऀ-ॿ]", word))
            question = f"{hindi} कितना चाहिए?"
        clarify = dict(reason="ambiguous_quantity", candidates=[missing["sku"]], question=question)
        ops = []
    elif not ops:
        reject = {"reason": "not_an_order"}
    out = dict(decision="apply" if ops else "clarify" if clarify else "reject",
               operations=ops, clarify=clarify, reject=reject)
    validate_input(inp)
    execute(inp, out)
    return dict(id=uid, split="open_v1", group=None, industry="grocery", language=language,
                script=script, needs_human_review=True, source=src, license=SOURCES[src],
                catalogue_source=OFF if codes else src, off_codes=codes, input=inp, output=out)


def fingerprint(message):
    text = unicodedata.normalize("NFKC", message).casefold()
    text = "".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " " for c in text)
    text = " ".join(text.split())
    body = re.sub(r"^(?:namaste bhaiya|namaskar ji|sharma ji|oye chhotu|are bhai|suno bhaiya|"
                  r"bhaiya ji|bhai sahab|bhaiya|bhai|sir|namaste|hello|uncle) ", "", text)
    return body, {text[i:i + 3] for i in range(len(text) - 2)}


def similar(a, b):
    body, grams = a
    other, more = b
    # Dice similarity >= 0.80. Short messages still get an equality check.
    total = len(grams) + len(more)
    return body == other or (total > 0 and 5 * min(len(grams), len(more)) >= 2 * total
                             and 5 * len(grams & more) >= 2 * total)


def priority(pair):
    uid, (_, lines) = pair
    apply = bool(lines) and all(op["qty"] is not None for _, op, _ in lines)
    return apply, rank(uid)


def build():
    kv = {item["sku_id"]: item for item in json.loads(snapshot("kiranavaani/data/catalogue.json"))["skus"]}
    products = {item["code"]: item for item in records("openfoodfacts_in/products.jsonl")}
    kept, dropped, seen = [], {}, {}
    fingerprints = {}
    counts = Counter()
    for src in SOURCES:
        rows = records(src + "/messages.jsonl")
        pool, mapped = {}, {}
        for row in rows:
            uid = src + ":" + row["id"]
            if row["src"] != src or uid in mapped or uid in dropped:
                raise ValueError(f"Unexpected source or duplicate ID: {uid}")
            try:
                lines = labels(row, kv, products)
            except Drop as exc:
                dropped[uid] = str(exc)
                continue
            mapped[uid] = row, lines
            for sku, _, product in lines:
                pool[sku["sku"]] = sku, product

        # Keep scarce decisions first, then fill each Dhai slice by hash.
        for uid, (row, lines) in sorted(mapped.items(), key=priority):
            try:
                case = convert(row, lines, pool)
            except (InvalidInput, InvalidOutput) as exc:
                dropped[uid] = f"validation: {exc}"
                continue
            message = row["message"]
            fp = fingerprint(message)
            match = next((key for key, other in fingerprints.items() if similar(fp, other)), None)
            bucket = row["id"].split("-")[0]
            if message in seen:
                dropped[uid] = "exact duplicate of " + seen[message]
            elif match:
                dropped[uid] = "near duplicate of " + match
            elif src == DHAI and counts[bucket] >= LIMIT:
                dropped[uid] = "source balance"
            else:
                seen[message] = uid
                fingerprints[uid] = fp
                counts[bucket] += 1
                kept.append(case)
    return sorted(kept, key=lambda case: rank("order", case["id"])), dropped


def serialize(cases):
    return "".join(json.dumps(case, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
                   for case in cases).encode()


def overlap(cases):
    messages = {case["input"]["message"] for case in cases}
    data = ROOT / "data"
    paths = sorted(data.glob("train*.jsonl")) + sorted((data / "upload").glob("train*.jsonl"))
    if not paths:
        raise ValueError("No training files")
    hits = set()
    total = 0
    for path in paths:
        count = matches = 0
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                prompt = json.loads(line)["prompt"]
                message = json.loads(prompt.rsplit("\n", 1)[-1])["message"]
                count += 1
                if message in messages:
                    hits.add(message)
                    matches += 1
        print(path.relative_to(ROOT), count, "rows,", matches, "matches", flush=True)
        total += count
    print(len(paths), "files,", total, "rows,", len(hits), "distinct matching messages")
    return hits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-overlap", action="store_true", help="also stream local training files")
    args = parser.parse_args()
    cases, drops = build()
    for uid, reason in sorted(drops.items()):
        print(uid, reason)
    for src in SOURCES:
        subset = [c for c in cases if c["source"] == src]
        print(src, len(subset), Counter(c["output"]["decision"] for c in subset),
              Counter(c["language"] for c in subset), Counter(c["script"] for c in subset))
        print(Counter(reason.split(" of ")[0] for key, reason in drops.items() if key.startswith(src + ":")))
    if args.check_overlap and overlap(cases):
        raise ValueError("Exact training overlap")
    data = serialize(cases)
    DEST.write_bytes(data)
    CHECKSUM.write_bytes(f"{digest(data)}  {DEST.name}\n".encode())
    print(len(cases), digest(data))


if __name__ == "__main__":
    main()
