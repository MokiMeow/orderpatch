"""Rebuild the public examples and audits from explicitly selected local sources."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from orderpatch import core, safety
from orderpatch.prompt import build_prompt
from orderpatch.validate import validate_input
from release.evidence.overlap import HERE, BENCH, PINS, audit
from release.replay import paired, verify
from release.final_results import PREDICTIONS
from release.weights import write_json
from scripts.score import read_records


def rank(key):
    return sha256(("orderpatch-33/" + key).encode()).digest()


def sample():
    path = ROOT / "data/train_v9.jsonl"
    verify(path, PINS[path.stem])
    groups, singles = set(), []
    with path.open(encoding="utf-8", newline="") as stream:
        for row in map(json.loads, stream):
            if row["group"]:
                groups.add(row["group"])
            elif "pair" not in row and "contrast" not in row:
                singles.append(row["id"])
    keep = set(sorted(groups, key=rank)[:10])
    ids = set(sorted(singles, key=rank)[:450])
    selected = []
    with path.open(encoding="utf-8", newline="") as stream:
        for line in stream:
            row = json.loads(line)
            if row["group"] not in keep and row["id"] not in ids:
                continue
            request = json.loads(row["prompt"].split("INPUT:\n", 1)[1])
            validate_input(request)
            core.execute(request, core.parse_json(row["completion"]))
            if build_prompt(request) != row["prompt"]:
                raise ValueError("unexpected v9 prompt")
            selected.append(line)
    if len(selected) != 500:
        raise ValueError("incomplete training sample")
    return "".join(selected)


def distribution(version):
    path = ROOT / f"data/train_v{version}.jsonl"
    counts = Counter()
    with path.open(encoding="utf-8", newline="") as stream:
        for n, row in enumerate(map(json.loads, stream), 1):
            counts.update(op["qty"] for op in json.loads(row["completion"])["operations"]
                          if op["op"] in ("add", "set"))
    if n != 21000:
        raise ValueError("expected a complete training split")
    return counts


def quantity_table():
    columns = [distribution(v) for v in (4, 5)]
    rows = ["| Quantity | v4 | v5 |", "|---|---:|---:|"]
    for i in range(1, 31):
        rows.append(f"| {i} | {columns[0][i]} | {columns[1][i]} |")
    for label, match in (("Other integers", lambda q: int(q) == q and q > 30),
                         ("Fractions", lambda q: int(q) != q), ("Total", lambda q: True)):
        a, b = [sum(n for q, n in counts.items() if match(q)) for counts in columns]
        rows.append(f"| {label} | {a} | {b} |")
    return "\n".join(rows)


def executed(request, output):
    result = core.execute(request, output)
    final = result.final if result.decision == "apply" else {
        line["sku"]: line["qty"] for line in request["current"]}
    return dict(answer=output, draft=final)


def five_shops():
    verify(BENCH, PINS[BENCH.stem])
    cases = read_records(BENCH)
    source = ROOT / "runs/bench_merge710.jsonl"
    verify(source, PREDICTIONS["ours"])
    replies = paired(cases, "ours", source)
    rows = []
    for key, case in cases.items():
        if case["group"] != "CF037":
            continue
        request = case["input"]
        answer = core.parse_json(replies[key])
        guarded = safety.postcheck(request, answer)
        rows.append(dict(id=key, input=request, gold=executed(request, case["output"]),
                         raw=executed(request, answer), guarded=executed(request, guarded),
                         correct=core.score_one(case, replies[key])["correct"]))
    if len(rows) != 5 or len({r["input"]["message"] for r in rows}) != 1 or all(r["correct"] for r in rows):
        raise ValueError("expected five shops including a miss")
    return rows


if __name__ == "__main__":
    (HERE / "sample_v9.jsonl").write_text(sample(), encoding="utf-8", newline="")
    write_json(HERE / "overlap.json", audit(full=True))
    write_json(HERE / "five_shops.json", five_shops())
    print(quantity_table())
