"""Lenient view of predictions for fair baseline reporting. Fixes only cosmetic slips, never content:
- take the first JSON object if the model wrapped it in prose or a code fence,
- fill missing inactive keys (clarify / reject / operations) with null or [],
- cast numeric strings in qty to numbers.
Decisions, SKUs, quantities, units, reasons and candidates are left exactly as the model wrote them.
python baselines/lenient.py runs/x.jsonl runs/x_lenient.jsonl
"""
from __future__ import annotations

import json
import re
import sys


def first_object(text: str):
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
            if isinstance(obj, dict):
                return obj
        except ValueError:
            continue
    return None


def fix(raw: str) -> str:
    obj = first_object(raw)
    if obj is None:
        return raw
    obj.setdefault("operations", [])
    obj.setdefault("clarify", None)
    obj.setdefault("reject", None)
    for op in obj.get("operations") or []:
        if isinstance(op, dict) and isinstance(op.get("qty"), str) and re.fullmatch(r"\d+(?:\.\d+)?", op["qty"].strip()):
            q = float(op["qty"])
            op["qty"] = int(q) if q.is_integer() else q
    keys = ("decision", "operations", "clarify", "reject")
    return json.dumps({k: obj[k] for k in keys if k in obj} | {k: v for k, v in obj.items() if k not in keys},
                      ensure_ascii=False)


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f, open(dst, "w", encoding="utf-8", newline="") as g:
        for line in f:
            r = json.loads(line)
            g.write(json.dumps({"id": r["id"], "raw": fix(r["raw"])}, ensure_ascii=False) + "\n")
