"""Compare one or two raw OrderPatch prediction files on the same benchmark IDs."""
from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from baselines.lenient import fix
from orderpatch.core import execute, gold_result, parse_json, score_one
from orderpatch.validate import validate_input
from scripts.score import DEFAULT_BENCH, pct, ratio, read_records

DECISIONS = ("apply", "clarify", "reject")
FAILURES = ("wrong SKU", "wrong qty", "wrong unit", "missing line", "extra line",
            "wrong op (add vs set)", "other op", "over-clarify", "unexpected reject",
            "invalid JSON", "schema violation", "missing prediction")


@dataclass
class Grade:
    gold: str
    pred: str
    correct: bool
    errors: tuple[str, ...]


def repair(raw):
    try:
        return fix(raw)
    except (TypeError, ValueError, OverflowError, RecursionError):
        # For example, operations can be a number. Let the executor reject it.
        return raw


def apply_errors(case, prediction):
    """Diagnose only SKUs with a different executed result, even on multi-line misses."""
    expected = gold_result(case).final
    actual = execute(case["input"], prediction).final
    gold_ops = case["output"]["operations"]
    pred_ops = prediction["operations"]
    errors = set()
    if [o["op"] for o in gold_ops if "sku" not in o] != [o["op"] for o in pred_ops if "sku" not in o]:
        errors.add("other op")

    def edits(ops):
        lines = defaultdict(list)
        for op in ops:
            sku = op.get("sku")
            if sku and expected.get(sku) != actual.get(sku):
                lines[sku].append(op)
        return lines

    gold, pred = edits(gold_ops), edits(pred_ops)
    missing = len(gold.keys() - pred.keys())
    extra = len(pred.keys() - gold.keys())
    if missing and extra:
        errors.add("wrong SKU")
    if missing > extra:
        errors.add("missing line")
    if extra > missing:
        errors.add("extra line")
    for sku in gold.keys() & pred.keys():
        want, got = gold[sku], pred[sku]
        if len(want) != len(got):
            errors.add("missing line" if len(want) > len(got) else "extra line")
        for a, b in zip(want, got):
            if a["op"] != b["op"]:
                errors.add("wrong op (add vs set)" if {a["op"], b["op"]} == {"add", "set"} else "other op")
            if "qty" in a and "qty" in b:
                if a["qty"] != b["qty"]:
                    errors.add("wrong qty")
                if a["unit"] != b["unit"]:
                    errors.add("wrong unit")
    return tuple(sorted(errors))


def grade(case, raw):
    gold = case["output"]["decision"]
    if raw is None:
        return Grade(gold, "missing", False, ("missing prediction",))
    rec = score_one(case, raw)
    pred = rec["pred_decision"] or "invalid"
    if rec["correct"]:
        errors = ()
    elif not rec["valid"]:
        errors = ("invalid JSON" if rec["invalid_json"] else "schema violation",)
    elif gold == pred == "apply":
        errors = apply_errors(case, parse_json(raw))
    elif gold == pred == "clarify":
        errors = ("wrong reason" if rec["pred_reason"] != case["output"]["clarify"]["reason"]
                  else "wrong candidates",)
    elif gold == "clarify" and pred == "apply":
        errors = ("under-clarify",)
    elif pred == "clarify":
        errors = ("over-clarify",)
    else:
        errors = ("unexpected " + pred,)
    return Grade(gold, pred, rec["correct"], errors)


def group_roles(cases):
    groups = defaultdict(list)
    for key, case in cases.items():
        validate_input(case["input"])
        if case["split"] == "counterfactual":
            if not case.get("group"):
                raise ValueError(f"missing group on {key}")
            groups[case["group"]].append(key)
        elif case.get("group") is not None:
            raise ValueError(f"unexpected group on {key}")

    complete = {}
    for group, keys in groups.items():
        if len(keys) < 5:
            continue  # Smoke shards can contain only part of a group.
        roles = {}
        factors = {}
        for key in keys:
            case = cases[key]
            out = case["output"]
            if out["decision"] == "clarify":
                roles[key] = out["clarify"]["reason"]
            elif out["decision"] == "apply":
                op = out["operations"][0]
                units = {p["sku"]: p["units"] for p in case["input"]["catalogue"]}
                factors[key] = units[op["sku"]][op["unit"]]
        if len(keys) != 5 or len(factors) != 2 or len(set(roles.values())) != 3:
            raise ValueError(f"unexpected counterfactual members in {group}")
        small, large = sorted(factors, key=factors.get)
        if factors[small] == factors[large]:
            roles[small], roles[large] = "apply A (equal packs)", "apply B (equal packs)"
        else:
            roles[small], roles[large] = "apply smaller pack", "apply larger pack"
        complete[group] = roles
    return complete, len(groups) - len(complete)


def fraction(count, total):
    return f"{count}/{total} ({pct(ratio(count, total))})" if total else "n/a"


def table(lines, headers, rows):
    def row(values):
        return "| " + " | ".join(str(v).replace("|", r"\|").replace("\n", " ") for v in values) + " |"

    lines.extend([row(headers), row(["---"] * len(headers))])
    lines.extend(row(values) for values in rows)
    lines.append("")


def summary(grades, groups):
    n = len(grades)
    decisions = Counter(g.pred for g in grades.values())
    wrong = sum(g.pred == "apply" and not g.correct for g in grades.values())
    passed = sum(all(grades[k].correct for k in roles) for roles in groups.values())
    return [fraction(sum(g.correct for g in grades.values()), n), fraction(passed, len(groups)),
            fraction(decisions["invalid"], n), decisions["missing"], fraction(wrong, n),
            fraction(wrong, decisions["apply"])]


def breakdown(lines, cases, systems):
    cells = defaultdict(list)
    for key, case in cases.items():
        for field in ("split", "industry", "language", "script"):
            cells[field, case[field]].append(key)
        out = case["output"]
        cells["gold decision", out["decision"]].append(key)
        if out["clarify"]:
            cells["clarify reason", out["clarify"]["reason"]].append(key)
    lines.extend(["### Exact by gold slice", ""])
    rows = []
    for (field, value), keys in sorted(cells.items()):
        rates = [fraction(sum(grades[k].correct for k in keys), len(keys)) for grades in systems.values()]
        rows.append([field, value, *rates])
    table(lines, ["Field", "Value", *systems], rows)


def diagnostics(lines, grades, groups):
    pairs = Counter((g.gold, g.pred) for g in grades.values())
    columns = (*DECISIONS, "invalid", "missing")
    lines.extend(["#### Gold versus predicted decision", ""])
    table(lines, ["Gold", *columns], [[gold, *(pairs[gold, p] for p in columns)] for gold in DECISIONS])

    misses = [k for k, g in grades.items() if g.gold == "apply" and not g.correct]
    lines.extend([f"#### Gold apply misses ({len(misses)})", ""])
    rows = []
    for error in FAILURES:
        ids = [k for k in misses if error in grades[k].errors]
        rows.append([error, len(ids), ", ".join(ids[:2])])
    table(lines, ["Failure", "Cases", "Examples"], rows)
    ids = [k for k, g in grades.items() if "under-clarify" in g.errors]
    lines.extend(["Under-clarification is measured on gold clarifications separately.", ""])
    table(lines, ["Failure", "Cases", "Examples"], [["Under-clarify (valid apply)", len(ids), ", ".join(ids[:2])]])

    lines.extend(["#### Counterfactual failures", ""])
    if not groups:
        lines.extend(["No complete groups.", ""])
        return
    failures = defaultdict(Counter)
    sole, totals, missed = Counter(), Counter(), Counter()
    for roles in groups.values():
        misses = [k for k in roles if not grades[k].correct]
        for k, role in roles.items():
            totals[role] += 1
        for k in misses:
            role = roles[k]
            missed[role] += 1
            failures[role].update(grades[k].errors)
            sole[role] += len(misses) == 1
    rows = []
    for role, total in totals.items():
        why = ", ".join(f"{e} ({v})" for e, v in failures[role].most_common())
        rows.append([role, missed[role], total, sole[role], why])
    rows.sort(key=lambda row: (-row[1], -row[3], row[0]))
    table(lines, ["Member", "Misses", "Groups", "Only miss in group", "Why"], rows)


def differences(lines, base, candidate):
    lines.extend(["### Changes from A to B", ""])
    for title, winner, loser in [("Regressions", base, candidate), ("Gains", candidate, base)]:
        ids = [k for k in winner if winner[k].correct and not loser[k].correct]
        lines.extend([f"#### {title} ({len(ids)})", ""])
        if ids:
            table(lines, ["ID", "Gold", "Losing prediction", "Failure"],
                  ([k, loser[k].gold, loser[k].pred, ", ".join(loser[k].errors)] for k in ids))


def report(cases, sources, *, submitted_only=False, require_complete=False):
    if not 1 <= len(sources) <= 2:
        raise ValueError("provide one or two prediction files")
    for name, preds in sources:
        if not preds:
            raise ValueError(f"{name} has no predictions")
        unknown = preds.keys() - cases.keys()
        if unknown:
            raise ValueError(f"{name} has unknown prediction ID {min(unknown)!r}")
        if require_complete and len(preds) != len(cases):
            raise ValueError(f"{name} missing {len(cases) - len(preds)} predictions")
    total = len(cases)
    if submitted_only:
        ids = sources[0][1].keys()
        if any(preds.keys() != ids for _, preds in sources):
            raise ValueError("submitted-only comparisons require identical prediction IDs")
        cases = {k: case for k, case in cases.items() if k in ids}
    if not cases:
        raise ValueError("empty evaluation")
    groups, partial = group_roles(cases)
    lines = ["# OrderPatch error analysis", ""]
    for label, (name, _) in zip("AB", sources):
        lines.append(f"* {label} = `{name}`")
    scope = "Submitted IDs only" if submitted_only else "All benchmark IDs"
    lines.extend(["", f"{scope}. Scored {len(cases)} of {total} cases. "
                  f"Excluded {partial} incomplete groups from group metrics only.", "",
                  "Missing predictions count as misses and are separate from invalid submissions. "
                  "Only executable applies enter the valid apply denominator. "
                  "Lenient scoring uses baselines/lenient.py on each raw response.", ""])
    details, totals = [], []
    for mode in ("Strict", "Lenient"):
        systems = {}
        for label, (_, preds) in zip("AB", sources):
            raw = preds if mode == "Strict" else {k: repair(v) for k, v in preds.items()}
            systems[label] = {k: grade(case, raw.get(k)) for k, case in cases.items()}
            totals.append([label, mode, *summary(systems[label], groups)])
        details.extend([f"## {mode}", ""])
        breakdown(details, cases, systems)
        for label, grades in systems.items():
            details.extend([f"### System {label}", ""])
            diagnostics(details, grades, groups)
        if len(systems) == 2:
            differences(details, systems["A"], systems["B"])
    table(lines, ["System", "Mode", "Exact", "Groups", "Invalid", "Missing", "Wrong / all",
                  "Wrong / valid applies"], totals)
    lines.extend(["Failure labels can overlap. For executable misses, compare edits by SKU on lines "
                  "with a wrong final quantity. Pair omitted and unexpected SKUs as substitutions. "
                  "Count leftover edits as missing or extra. Other op covers removal and whole-order changes. "
                  "Invalid SKUs and unsupported units fail schema validation.", "",
                  "Group members are ranked by misses. The sole miss count isolates groups one fix away "
                  "from passing. Pack size uses the gold conversion factor within each pair.", ""])
    return "\n".join(lines + details)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH)
    parser.add_argument("--pred", type=Path, nargs="+", required=True, help="base first, then optional candidate")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--submitted-only", action="store_true", help="restrict a smoke run to submitted IDs")
    scope.add_argument("--require-complete", action="store_true", help="fail on any missing prediction")
    parser.add_argument("--out", type=Path, help="Markdown file (default stdout)")
    args = parser.parse_args()
    try:
        if args.out and args.out.exists() and any(args.out.samefile(p) for p in [args.bench, *args.pred]):
            raise ValueError("report would overwrite an input")
        cases = read_records(args.bench)
        sources = [(p.name, read_records(p, predictions=True)) for p in args.pred]
        markdown = report(cases, sources, submitted_only=args.submitted_only, require_complete=args.require_complete)
        if args.out:
            args.out.write_text(markdown, encoding="utf-8", newline="")
        else:
            sys.stdout.write(markdown)
    except (KeyError, OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
