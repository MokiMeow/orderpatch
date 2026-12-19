"""Offline run 12 mix. Run from the repository root with python -B scripts/build_v10.py."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bench import open_build as ob
from orderpatch.core import execute, parse_json
from orderpatch.prompt import PROMPT_VERSION, build_prompt
from orderpatch.validate import validate_input

DATA = ROOT / "data"
SOURCE = ROOT / "external/dhai_train/train.parquet"
SHA256 = "99aa5a66b8229e40c81724eb1ff183c3f6c1b078ea9d6e73332e81fb23d8a345"
LANG = {"roman": "hi_roman", "native": "hi_native", "mixed": "mixed"}


def products_from_dev(cases):
    """Reuse only barcode-linked OFF labels and sizes, preferring Dhai's display name."""
    products = {}
    for case in sorted(cases, key=lambda c: c["source"] != ob.DHAI):
        for sku in case["input"]["catalogue"]:
            code = case["off_codes"].get(sku["sku"])
            if code and code not in products:
                label, size = sku["name"].rsplit(" (", 1)
                # The displayed label already includes the brand.
                products[code] = dict(code=code, product_name=label, brands=label.split()[0],
                                      quantity=size.removesuffix(")"))
    return products


class Messages:
    def __init__(self, texts):
        self.exact = set(texts)
        self.fps = [ob.fingerprint(m) for m in self.exact]

    def match(self, message):
        if message in self.exact:
            return "exact"
        fp = ob.fingerprint(message)
        if any(ob.similar(fp, other) for other in self.fps):
            return "near"
        return None


def map_order(row, products):
    items = row["gold"]["items"]
    if any(i["unit"] == "inr" for i in items):
        raise ob.Drop("INR without a price conversion")
    for item in items:
        name = item["item"].replace("_", " ")
        if name not in ob.ALIASES and name not in ob.CANONICAL:
            raise ob.Drop("unmapped product")
        if name == "cold drink" and item["unit"] is None:
            # The default for missing units would put a drink in kilograms.
            raise ob.Drop("unspecified cold drink unit")
    lines = ob.labels(row, {}, products)
    if len({s["sku"] for s, _, _ in lines}) != len(lines):
        raise ob.Drop("duplicate mapped SKU")
    return lines


def candidates(open_dev, drops):
    if ob.digest(SOURCE.read_bytes()) != SHA256:
        raise ValueError("Unexpected Dhai training snapshot")
    frame = pd.read_parquet(SOURCE, columns=["id", "order", "completion", "slice"])
    if len(frame) != 9000 or not frame.id.is_unique:
        raise ValueError("Unexpected Dhai training IDs")
    products = products_from_dev(open_dev)
    blocked = Messages(c["input"]["message"] for c in open_dev)
    mapped, pool = {}, {}
    for uid, message, completion, bucket in frame.itertuples(index=False, name=None):
        match = blocked.match(message)
        if match:
            drops["open dev " + match] += 1
            continue
        row = dict(src=ob.DHAI, id=uid, message=message, gold=parse_json(completion), slice=bucket)
        try:
            lines = map_order(row, products)
        except ob.Drop as exc:
            drops[str(exc)] += 1
            continue
        mapped[uid] = row, lines
        for sku, _, product in lines:
            # Maggi also has "noodles" as an alias. Keep both out of the
            # distractor pool so they cannot create a second match.
            if sku["aliases"][0] not in ("maggi", "noodles"):
                pool[sku["sku"]] = sku, product
    return mapped, pool


def training_row(row, lines, pool):
    case = ob.convert(row, lines, pool)
    inp, out = case["input"], case["output"]
    # convert shares catalogue entries and operations with the pool/source.
    # Remap by shop without mutating either, including the blocked candidate.
    ids = {s["sku"]: "S" + ob.rank("v10", case["id"], s["sku"])[:12] for s in inp["catalogue"]}
    inp["catalogue"] = [dict(s, sku=ids[s["sku"]]) for s in inp["catalogue"]]
    out["operations"] = [dict(op, sku=ids[op["sku"]]) for op in out["operations"]]
    if out["clarify"]:
        issue = out["clarify"]
        issue["candidates"] = [ids[k] for k in issue["candidates"]]
    return dict(prompt=build_prompt(inp), completion=json.dumps(out, ensure_ascii=False, allow_nan=False,
                separators=(",", ":")), category=out["decision"], industry=case["industry"],
                lang=LANG[case["script"]], group=None, prompt_version=PROMPT_VERSION, id=case["id"])


def inputs(row):
    return parse_json(row["prompt"].split("INPUT:\n", 1)[1])


def base(split):
    with (DATA / f"{split}_v9.jsonl").open(encoding="utf-8", newline="") as stream:
        rows = [json.loads(line) for line in stream]
    if len(rows) != {"train": 21000, "dev": 750}[split]:
        raise ValueError("Unexpected v9 size")
    return rows


def split_rows(mapped, train, dev, drops):
    # Pick a hash-ranked holdout before sampling train. Keep near duplicates
    # off opposite sides, including against v9, without changing a v9 row.
    old_train = Messages(inputs(r)["message"] for r in train)
    old_dev = Messages(inputs(r)["message"] for r in dev)
    held = Messages([])
    added = {"train": [], "dev": []}
    ranked = sorted(mapped, key=lambda k: ob.rank("holdout-v10", k))
    for uid in ranked:
        msg = mapped[uid][0]["message"]
        if msg not in old_dev.exact and not held.match(msg) and not old_train.match(msg):
            added["dev"].append(uid)
            held.exact.add(msg)
            held.fps.append(ob.fingerprint(msg))
            if len(added["dev"]) == 150:
                break
    for uid in ranked:
        if uid in added["dev"]:
            continue
        msg = mapped[uid][0]["message"]
        if msg in old_train.exact or msg in old_dev.exact:
            drops["v9 exact"] += 1
        elif held.match(msg):
            drops["near Dhai holdout"] += 1
        elif old_dev.match(msg):
            drops["near v9 dev"] += 1
        elif len(added["train"]) < 4000:
            added["train"].append(uid)
        else:
            drops["train cap"] += 1
    if len(added["dev"]) != 150:
        raise ValueError("Insufficient holdout")
    return added


def check_row(row):
    inp, out = inputs(row), parse_json(row["completion"])
    if (row["prompt"] != build_prompt(inp) or row["prompt_version"] != PROMPT_VERSION
            or row["industry"] != inp["business"]["industry"]):
        raise ValueError("Prompt or industry mismatch")
    # audit_v1.read, used by v9, accepts inherited v0.1 pending turns.
    legacy = inp["pending"] and "message" not in inp["pending"]
    validate_input(inp, require_pending_message=not legacy or row["id"].startswith("dhai:"))
    result = execute(inp, out)
    if result.decision == "apply":
        if result.final == {x["sku"]: x["qty"] for x in inp["current"]}:
            raise ValueError("No-op apply")
        for sku in inp["catalogue"]:
            if sku["base_unit"] in ("PCS", "SET", "PAC", "BTL") and result.final.get(sku["sku"], 0) % 1:
                raise ValueError("Fractional base count")
    return result.decision


def main():
    with (ROOT / "bench/orderbench_open_v1_dev.jsonl").open(encoding="utf-8") as stream:
        open_dev = [json.loads(line) for line in stream]
    drops = Counter()
    mapped, pool = candidates(open_dev, drops)
    original = {split: base(split) for split in ("train", "dev")}
    added = split_rows(mapped, original["train"], original["dev"], drops)
    print("Open dev", len(open_dev), "mapped", len(mapped), "drops", drops, flush=True)
    seen, output = set(), {}
    for split, rows in original.items():
        new = [training_row(*mapped[uid], pool) for uid in added[split]]
        print(split, "added", len(new), Counter(r["category"] for r in new),
              Counter(r["lang"] for r in new), Counter(mapped[k][0]["slice"] for k in added[split]))
        all_rows = sorted(rows + new, key=lambda r: ob.rank("mix-v10", r["id"]))
        counts = Counter()
        for row in all_rows:
            if row["id"] in seen:
                raise ValueError("Duplicate ID")
            seen.add(row["id"])
            counts[check_row(row)] += 1
        print(split, len(all_rows), counts, flush=True)
        output[split] = all_rows
    for split, rows in output.items():
        with (DATA / f"{split}_v10.jsonl").open("w", encoding="utf-8", newline="") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
