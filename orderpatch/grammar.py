"""Per-request JSON Schema for constrained decoding (llama.cpp json_schema, vLLM xgrammar/guided_json, outlines).

The schema only allows SKUs and unit codes present in this request's catalogue, so a constrained model can never
emit invalid JSON or an invented product. Semantic rules (op order, base-unit maths, candidate counts) still go
through orderpatch.core.execute: the grammar narrows the shape, the executor decides correctness.
Scores are always reported both raw and constrained.
"""
from __future__ import annotations

from orderpatch.core import CLARIFY_REASONS


def order_schema(inp: dict) -> dict:
    skus = sorted({c["sku"] for c in inp["catalogue"]})
    units = sorted({u for c in inp["catalogue"] for u in c["units"]})
    sku = {"type": "string", "enum": skus}
    qty = {"type": "number", "exclusiveMinimum": 0}
    op_qty = lambda name: {  # noqa: E731
        "type": "object", "additionalProperties": False, "required": ["op", "sku", "qty", "unit"],
        "properties": {"op": {"const": name}, "sku": sku, "qty": qty, "unit": {"type": "string", "enum": units}}}
    op = {"anyOf": [
        op_qty("add"), op_qty("set"),
        {"type": "object", "additionalProperties": False, "required": ["op", "sku"],
         "properties": {"op": {"const": "remove"}, "sku": sku}},
        {"type": "object", "additionalProperties": False, "required": ["op"],
         "properties": {"op": {"const": "repeat_previous"}}},
        {"type": "object", "additionalProperties": False, "required": ["op"],
         "properties": {"op": {"const": "cancel"}}},
    ]}
    clarify = {"type": "object", "additionalProperties": False, "required": ["reason", "candidates", "question"],
               "properties": {"reason": {"type": "string", "enum": sorted(CLARIFY_REASONS)},
                              "candidates": {"type": "array", "items": sku},  # duplicates rejected by core.execute
                              "question": {"type": "string", "minLength": 1, "maxLength": 300}}}
    reject = {"type": "object", "additionalProperties": False, "required": ["reason"],
              "properties": {"reason": {"const": "not_an_order"}}}
    base = {"type": "object", "additionalProperties": False,
            "required": ["decision", "operations", "clarify", "reject"]}
    return {"anyOf": [
        {**base, "properties": {"decision": {"const": "apply"}, "operations": {"type": "array", "items": op,
                                                                               "minItems": 1},
                                "clarify": {"type": "null"}, "reject": {"type": "null"}}},
        {**base, "properties": {"decision": {"const": "clarify"}, "operations": {"type": "array", "maxItems": 0},
                                "clarify": clarify, "reject": {"type": "null"}}},
        {**base, "properties": {"decision": {"const": "reject"}, "operations": {"type": "array", "maxItems": 0},
                                "clarify": {"type": "null"}, "reject": reject}},
    ]}
