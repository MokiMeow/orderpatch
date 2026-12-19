"""OrderPatch core: validate model output and apply it to an order. Pure Python, no deps.

See docs/SCHEMA.md. The model proposes operations; this code decides whether they are valid
and computes the final order in base units.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

DECISIONS = {"apply", "clarify", "reject"}
CLARIFY_REASONS = {
    "ambiguous_product",
    "ambiguous_quantity",
    "unknown_unit",
    "missing_unit_conversion",
    "not_in_catalogue",
}
OPS = {"add", "set", "remove", "repeat_previous", "cancel"}


class InvalidOutput(ValueError):
    pass


class InvalidJSON(InvalidOutput):
    pass


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise InvalidOutput("duplicate JSON key")
    return obj


def _bad_constant(value):
    raise InvalidJSON(f"invalid JSON constant: {value}")


@dataclass
class Result:
    decision: str
    final: dict[str, float] = field(default_factory=dict)  # sku -> base qty (apply only)
    clarify_reason: str | None = None
    candidates: frozenset[str] = frozenset()


def parse_json(text: str) -> dict:
    """Parse the model's raw text. Accepts a bare object or one wrapped in a ```json fence."""
    if not isinstance(text, str):
        raise InvalidJSON("expected text")
    text = text.strip()
    fence = re.fullmatch(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        obj = json.loads(text, parse_constant=_bad_constant, object_pairs_hook=_unique_object)
    except InvalidOutput:
        raise
    except (ValueError, RecursionError) as e:
        raise InvalidJSON(f"not json: {e}") from e
    if not isinstance(obj, dict):
        raise InvalidOutput("top level is not an object")
    return obj


def _order_map(lines: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for ln in lines or []:
        out[ln["sku"]] = out.get(ln["sku"], 0) + float(ln["qty"])
    return out


def _num(x) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise InvalidOutput(f"qty not a number: {x!r}")
    try:
        value = float(x)
    except OverflowError as e:
        raise InvalidOutput("qty too large") from e
    if value <= 0 or not math.isfinite(value):
        raise InvalidOutput("qty must be finite and > 0")
    return value


def _fields(obj, *keys):
    if not isinstance(obj, dict) or obj.keys() != set(keys):
        raise InvalidOutput(f"expected fields {keys}")


def execute(inp: dict, out: dict) -> Result:
    """Validate `out` against `inp` and return the resulting state. Raises InvalidOutput."""
    _fields(out, "decision", "operations", "clarify", "reject")
    decision = out["decision"]
    if not isinstance(decision, str) or decision not in DECISIONS:
        raise InvalidOutput(f"bad decision {decision!r}")
    for key in ("clarify", "reject"):
        if key != decision and out[key] is not None:
            raise InvalidOutput(f"{key} must be null for {decision}")
    ops = out["operations"]
    if not isinstance(ops, list):
        raise InvalidOutput("operations not a list")

    if decision == "reject":
        if out["reject"] != {"reason": "not_an_order"}:
            raise InvalidOutput("expected not_an_order")
        if ops:
            raise InvalidOutput("reject must have no operations")
        return Result("reject")

    if decision == "clarify":
        if ops:
            raise InvalidOutput("clarify must have no operations (atomic)")
        c = out["clarify"]
        _fields(c, "reason", "candidates", "question")
        if not isinstance(c["question"], str) or not c["question"].strip():
            raise InvalidOutput("missing clarification question")
        reason = c.get("reason")
        if not isinstance(reason, str) or reason not in CLARIFY_REASONS:
            raise InvalidOutput(f"bad clarify reason {reason!r}")
        cands = c["candidates"]
        known = {item["sku"] for item in inp["catalogue"]}
        if not isinstance(cands, list) or any(
                not isinstance(s, str) or s not in known for s in cands):
            raise InvalidOutput("expected a list of catalogue SKUs")
        if reason == "ambiguous_product" and len(set(cands)) < 2:
            raise InvalidOutput("ambiguous_product needs two or more distinct candidates")
        if reason == "not_in_catalogue" and cands:
            raise InvalidOutput("absent product cannot have candidates")
        return Result("clarify", clarify_reason=reason, candidates=frozenset(cands))

    # apply
    if not ops:
        raise InvalidOutput("apply needs at least one operation")
    cat = {item["sku"]: item for item in inp["catalogue"]}
    order = _order_map(inp.get("current", []))
    for i, op in enumerate(ops):
        if not isinstance(op, dict) or not isinstance(op.get("op"), str) or op["op"] not in OPS:
            raise InvalidOutput(f"bad op at {i}: {op!r}")
        kind = op["op"]
        if kind in ("cancel", "repeat_previous"):
            _fields(op, "op")
        elif kind == "remove":
            _fields(op, "op", "sku")
        else:
            _fields(op, "op", "sku", "qty", "unit")
        if kind == "cancel":
            if len(ops) != 1:
                raise InvalidOutput("cancel must be the only op")
            order = {}
            continue
        if kind == "repeat_previous":
            if i != 0:
                raise InvalidOutput("repeat_previous must be first")
            if not inp.get("previous"):
                raise InvalidOutput("repeat_previous with no previous order")
            order = _order_map(inp["previous"])
            continue
        sku = op.get("sku")
        if not isinstance(sku, str) or sku not in cat:
            raise InvalidOutput(f"unknown sku {sku!r}")
        if kind == "remove":
            order.pop(sku, None)
            continue
        unit = op.get("unit")
        units = cat[sku]["units"]
        if not isinstance(unit, str) or unit not in units:
            raise InvalidOutput(f"unit {unit!r} not defined for {sku}")
        base = _num(op.get("qty")) * float(units[unit])
        if not math.isfinite(base) or round(base, 6) == 0:
            raise InvalidOutput("converted qty outside supported precision")
        if kind == "add":
            order[sku] = order.get(sku, 0) + base
            if not math.isfinite(order[sku]):
                raise InvalidOutput("order quantity overflow")
        else:  # set
            order[sku] = base
    order = {k: round(v, 6) for k, v in order.items() if v > 0}
    return Result("apply", final=order)


def gold_result(case: dict) -> Result:
    """Gold for a benchmark/training case is stored as a model-style output; run it through execute."""
    return execute(case["input"], case["output"])


def score_one(case: dict, raw_prediction: str) -> dict:
    gold = gold_result(case)
    rec = {"id": case.get("id"), "gold_decision": gold.decision, "valid": True,
           "correct": False, "wrong_applied": False, "pred_decision": None,
           "invalid_json": False, "pred_reason": None}
    try:
        pred = execute(case["input"], parse_json(raw_prediction))
    except InvalidOutput as e:
        rec.update(valid=False, error=str(e), invalid_json=isinstance(e, InvalidJSON))
        return rec
    rec["pred_decision"] = pred.decision
    rec["pred_reason"] = pred.clarify_reason
    if gold.decision == "apply":
        rec["correct"] = pred.decision == "apply" and pred.final == gold.final
    elif gold.decision == "clarify":
        rec["correct"] = (pred.decision == "clarify" and pred.clarify_reason == gold.clarify_reason
                          and pred.candidates == gold.candidates)
    else:
        rec["correct"] = pred.decision == "reject"
    rec["wrong_applied"] = pred.decision == "apply" and not rec["correct"]
    return rec
