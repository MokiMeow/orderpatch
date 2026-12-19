"""Simulate line review on 100 seeded synthetic orders. No human timing."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent if (HERE.parent / "orderpatch").is_dir() else HERE.parents[1]))
from orderpatch import core
from orderpatch.review import changes, totals
from orderpatch.runtime import FakeBackend, propose

SEED = 330191


def cases():
    """Every line is spoken, including unchanged quantities. Gold precedes inference."""
    rng = random.Random(SEED)
    for index in range(100):
        names = rng.sample("tea coffee soap salt sugar bread jam juice butter oats".split(), rng.randint(4, 7))
        catalogue = [dict(sku=f"P{i+1}", name="Vale " + name.title(), aliases=[name],
                          base_unit="PCS", units={"PCS": 1, "BOX": rng.choice([6, 12, 24])})
                     for i, name in enumerate(names)]
        current, ops, message = [], [], []
        # Two edited lines per order. The remaining lines repeat their totals.
        kinds = ["more", rng.choice(["remove", "new", "set", "box"])] + ["same"] * (len(names) - 2)
        rng.shuffle(kinds)
        for item, kind in zip(catalogue, kinds):
            sku, name = item["sku"], item["aliases"][0]
            old, qty = rng.randint(6, 18), rng.randint(1, 5)
            if kind != "new":
                current.append(dict(sku=sku, qty=old))
            if kind == "remove":
                message.append("remove " + name)
                ops.append(dict(op="remove", sku=sku))
                continue
            if kind == "same":
                qty = old
            if kind == "box" and qty * item["units"]["BOX"] == old:
                qty += 1
            word = ("box" if qty == 1 else "boxes") if kind == "box" else ("piece" if qty == 1 else "pieces")
            if kind == "more":
                message.append(rng.choice([f"{name} {qty} more {word}", f"{qty} extra {name}",
                                           f"add {qty} more {word} of {name}"]))
            else:
                message.append(f"{name} {qty} {word}")
            ops.append(dict(op="add" if kind in ("more", "new") else "set", sku=sku,
                            qty=qty, unit="BOX" if kind == "box" else "PCS"))
        case_id = f"SIM{index+1:03}"
        request = dict(business=dict(id=case_id, industry="grocery"),
                       unit_aliases=dict(piece="PCS", pieces="PCS", box="BOX", boxes="BOX"),
                       catalogue=catalogue, current=current, previous=[], pending=None,
                       message="Please send " + ", ".join(message))
        yield dict(id=case_id, input=request,
                   output=dict(decision="apply", operations=ops, clarify=None, reject=None))


def measure(case, raw):
    request = case["input"]
    expected = core.gold_result(case).final
    before = totals(request["current"])
    # Every mentioned SKU is in current or gold, including removed lines.
    lines = before.keys() | expected.keys()
    try:
        result = propose(request, FakeBackend(raw))
    except core.InvalidOutput:
        result = dict(decision="invalid", draft_after=request["current"])
    applied = result["decision"] == "apply"
    # Flag the whole order when there is no executable proposal. Do not
    # silently count an unchanged draft as an accepted, error-free edit.
    touched = changes(request, result) if applied else lines
    actual = totals(result["draft_after"])
    errors = sorted(k for k in lines | actual.keys() if actual.get(k) != expected.get(k))
    return dict(id=case["id"], decision=result["decision"], manual=len(lines),
                assisted=len(touched), checked=sorted(touched), errors=errors)


def simulate(path=HERE / "study_replies.jsonl"):
    replies = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in map(json.loads, stream):
            if row["id"] in replies or not isinstance(row["raw"], str):
                raise ValueError("duplicate ID or invalid reply")
            replies[row["id"]] = row["raw"]
    trials = list(cases())
    if replies.keys() != {r["id"] for r in trials}:
        raise ValueError("expected one reply for each of 100 synthetic drafts")
    rows = [measure(case, replies[case["id"]]) for case in trials]
    applied = [row for row in rows if row["decision"] == "apply"]
    return dict(study="SIMULATED line review, no human timing", seed=SEED, drafts=len(rows),
                inputs_sha256=sha256("".join(input_lines()).encode("utf-8")).hexdigest(),
                replies_sha256=sha256(path.read_bytes()).hexdigest(),
                manual_lines=sum(r["manual"] for r in rows), manual_errors_assumed=0,
                assisted_lines=sum(r["assisted"] for r in rows), applies=len(applied),
                changed_lines=sum(r["assisted"] for r in applied),
                flagged_lines=sum(r["assisted"] for r in rows if r["decision"] != "apply"),
                wrong_applies=sum(bool(r["errors"]) for r in applied),
                errors_on_accepted_lines=sum(len(r["errors"]) for r in applied),
                errors_outside_changed_lines=sum(len(set(r["errors"]) - set(r["checked"])) for r in applied),
                invalid=sum(r["decision"] == "invalid" for r in rows),
                clarifications=sum(r["decision"] == "clarify" for r in rows),
                unresolved=len(rows) - len(applied),
                line_errors_including_unchanged_holds=sum(len(r["errors"]) for r in rows),
                details=rows)


def input_lines():
    for case in cases():
        yield json.dumps(dict(id=case["id"], input=case["input"])) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, help="write new inference inputs without answers")
    parser.add_argument("--details", action="store_true", help="include every line count and missed SKU")
    args = parser.parse_args()
    if args.inputs:
        with args.inputs.open("x", encoding="utf-8", newline="") as stream:
            stream.writelines(input_lines())
    else:
        report = simulate()
        if report != json.loads((HERE / "study_results.json").read_text(encoding="utf-8")):
            raise SystemExit("simulation differs from saved counts")
        if not args.details:
            report.pop("details")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
