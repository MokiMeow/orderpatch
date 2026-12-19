"""Validate a decoded OrderPatch business input before inference or execution."""
from __future__ import annotations

import math

from orderpatch.core import CLARIFY_REASONS

# Recognized words may have no conversion anywhere in a retrieved catalogue.
# A business can also introduce a code by defining a factor on an item.
KNOWN_UNITS = frozenset("PCS NOS KGS MTR LTR TON CTN BOX BAG PAC BTL SET DOZ ROL BDL THD TBS STRIP".split())


class InvalidInput(ValueError):
    """A business input violates the schema."""


def _text(value, path):
    if not isinstance(value, str) or not value.strip():
        raise InvalidInput(f"{path} must be a nonempty string")
    return value


def _object(value, path):
    if not isinstance(value, dict):
        raise InvalidInput(f"{path} must be an object")
    return value


def _array(value, path):
    if not isinstance(value, list):
        raise InvalidInput(f"{path} must be a list")
    return value


def _positive(value, path):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidInput(f"{path} must be a number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or value <= 0:
        raise InvalidInput(f"{path} must be finite and positive")


def _pending(value, skus, require_message):
    if value is None:
        return
    p = _object(value, "pending")
    _text(p.get("question"), "pending.question")
    if require_message or "message" in p:
        _text(p.get("message"), "pending.message")
    reason = _text(p.get("reason"), "pending.reason")
    if reason not in CLARIFY_REASONS:
        raise InvalidInput("unknown pending.reason")
    candidates = _array(p.get("candidates"), "pending.candidates")
    for sku in candidates:
        if _text(sku, "pending candidate") not in skus:
            raise InvalidInput("unknown pending candidate")
    n = len(candidates)
    if len(set(candidates)) != n:
        raise InvalidInput("duplicate pending candidate")
    if reason == "ambiguous_product":
        if n < 2:
            raise InvalidInput("pending product ambiguity needs at least two candidates")
    elif n != (0 if reason == "not_in_catalogue" else 1):
        raise InvalidInput(f"wrong candidate count for {reason}")


def validate_input(inp: dict, *, require_pending_message: bool = False) -> None:
    """Raise InvalidInput on bad input. Set require_pending_message for v0.2 producers.

    Aliases can be shared by products. SKU ids must be unique per list.
    This checks structural integrity, not whether the text supports a decision.
    """
    _object(inp, "input")
    business = _object(inp.get("business"), "business")
    for key in ("id", "industry"):
        _text(business.get(key), f"business.{key}")
    _text(inp.get("message"), "message")
    skus = {}
    units = set(KNOWN_UNITS)
    for index, item in enumerate(_array(inp.get("catalogue"), "catalogue")):
        path = f"catalogue[{index}]"
        _object(item, path)
        sku = _text(item.get("sku"), f"{path}.sku")
        if sku in skus:
            raise InvalidInput(f"{path} duplicate sku {sku}")
        _text(item.get("name"), f"{path}.name")
        for alias in _array(item.get("aliases"), f"{path}.aliases"):
            _text(alias, f"{path} alias")
        base = _text(item.get("base_unit"), f"{path}.base_unit")
        skus[sku] = base
        factors = _object(item.get("units"), f"{path}.units")
        for code, factor in factors.items():
            units.add(_text(code, f"{path} unit code"))
            _positive(factor, f"{path}.units.{code}")
        if factors.get(base) != 1:
            raise InvalidInput(f"{path} needs a base factor of 1")

    for word, code in _object(inp.get("unit_aliases"), "unit_aliases").items():
        _text(word, "unit alias")
        if _text(code, f"unit_aliases.{word}") not in units:
            raise InvalidInput(f"unknown unit_aliases target for {word}")

    for key in ("current", "previous"):
        seen = set()
        for index, line in enumerate(_array(inp.get(key), key)):
            path = f"{key}[{index}]"
            _object(line, path)
            sku = _text(line.get("sku"), f"{path}.sku")
            if sku not in skus or sku in seen:
                raise InvalidInput(f"{path} unknown or duplicate sku {sku}")
            seen.add(sku)
            _positive(line.get("qty"), f"{path}.qty")
            if skus[sku] == "PCS" and line["qty"] % 1:
                raise InvalidInput(f"{path}.qty must be whole pieces")
            if round(line["qty"], 6) == 0:
                raise InvalidInput(f"{path}.qty below executor precision")
    if "pending" not in inp:
        raise InvalidInput("missing pending")
    _pending(inp["pending"], skus, require_pending_message)
