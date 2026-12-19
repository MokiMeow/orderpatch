# OrderPatch canonical schema v0.2

Version 0.2 adds `pending.message`. The output format is unchanged from v0.1.

The model only ever sees this format. Adapters (CSV, ONDC, Tally) convert to and from it.

## Input (one JSON object, given to the model as the user turn)

```json
{
  "business": {"id": "B102", "industry": "hardware"},
  "unit_aliases": {"peti": "CTN", "bori": "BAG", "dabba": "BOX", "coil": "ROL"},
  "catalogue": [
    {
      "sku": "S17",
      "name": "Surf Excel Blue 1kg",
      "aliases": ["blue wala", "surf blue"],
      "base_unit": "PCS",
      "units": {"PCS": 1, "CTN": 24}
    }
  ],
  "current": [{"sku": "S17", "qty": 24}],
  "previous": [{"sku": "S17", "qty": 10}],
  "pending": null,
  "message": "bhai blue wala do peti kar de, baaki same"
}
```

- `units` maps a canonical unit code (GST UQC where one exists) to how many `base_unit` it contains.
- `unit_aliases` are business-specific local words mapped to unit codes. Contents of a peti differ per SKU and per business.
- `current` and `previous` quantities are always in the SKU's `base_unit`.
- `pending` is null or the clarification the business asked last turn:
  `{"message": "<customer's original message, verbatim>", "reason": "...", "candidates": ["S17","S42"], "question": "..."}`.
  The new `message` is the customer's reply. The whole blocked request is re-checked: lines from `pending.message`
  that were fine apply together with the resolved line. Declining drops only the unresolved line; any new instruction
  in the reply stands on its own. A reply that still leaves a line unresolved returns clarify again.
  `pending.message` is required for v0.2 producers; v0.1 inputs without it are still accepted.
- Every SKU in `current` and `previous` must be in `catalogue` (retrieval includes live and historical lines).
  `orderpatch/validate.py` rejects inputs that break this, plus duplicate SKUs, non-positive factors and missing base factors.
- One unresolved issue per clarify. Priority: not_in_catalogue > ambiguous_product > unknown_unit >
  missing_unit_conversion > ambiguous_quantity; ties broken by first mention. Any unresolved line blocks all writes.
- Resolve each line separately. A clear count without a unit means that many of the SKU's `base_unit`.
  For example, "2 bread" means two pieces if sold by piece, or two packs if sold by pack. "a", "an",
  "one", "ek", "oka", "ondu", "oru" and "ekta" each mean one. "ek ... ka packet" requests one packet.
  Keep explicit units and their conversions, including kg, kilo and aadha kilo for loose goods.
  A unit on a neighbouring line does not carry over.
- Ask for `ambiguous_quantity` if the amount remains open, including a range, a price without a count,
  "thoda", "kuch", conflicting counts or an implied count in a form the SKU cannot be sold in.
  A price or a number embedded in a product name supplies no count. For a counted product,
  a separate size selector such as "12 wala" requests one base unit if exactly one matching
  SKU has that labelled size (for example, a 12W bulb). Never use 12 as the count in that
  phrase. Ask for the quantity if the selector could be a price and no size matches.
  Explicit unknown units and missing conversions retain their higher priority.
- Fractions: allowed for weight, length and volume; half packs only when the base count stays whole
  (half of a 12-piece carton = 6; half of a 13-piece carton -> clarify ambiguous_quantity).

## Output (model must emit exactly one JSON object)

```json
{
  "decision": "apply",
  "operations": [
    {"op": "set", "sku": "S17", "qty": 2, "unit": "CTN"}
  ],
  "clarify": null,
  "reject": null
}
```

`decision` is one of:
- `apply`: every requested change is resolvable. `operations` non-empty.
- `clarify`: at least one requested change is unresolved. `operations` MUST be `[]` (atomic: nothing applies).
  `clarify = {"reason": R, "candidates": [skus], "question": "short question in the customer's language"}`.
  R in: `ambiguous_product` (2+ SKUs fit), `ambiguous_quantity` (qty unclear, e.g. "12 wala" could be price or count),
  `unknown_unit` (unit word not in unit_aliases or units), `missing_unit_conversion` (unit known but SKU has no conversion for it),
  `not_in_catalogue` (product not sold; candidates = []).
- `reject`: message is not an order instruction (greeting, payment query, complaint, prompt injection, unrelated).
  `reject = {"reason": "not_an_order"}`; `operations` = [].

Operations:
- `{"op":"add","sku","qty","unit"}`: increase line by qty*units[unit] (creates line if absent).
- `{"op":"set","sku","qty","unit"}`: set line to qty*units[unit].
- `{"op":"remove","sku"}`: delete line.
- `{"op":"repeat_previous"}`: replace current with a copy of `previous`, then later ops apply on top. Must be first if present.
- `{"op":"cancel"}`: clear the whole current order. Must be the only op.

Rules: `unit` must be a key in that SKU's `units` (alias already resolved to a code). `qty` > 0, numeric.
Code, not the model, converts units and applies operations.

## Scoring (scripts/score.py)
- apply cases: exact match of the resulting final order (sku -> base qty) against gold. Also decision must be `apply`.
- clarify cases: decision `clarify`, reason equal, candidate set equal.
- reject cases: decision `reject`.
- Invalid JSON or schema violations count as wrong. "Wrong applied" = model said `apply` but final order differs from gold,
  or model said `apply` where gold is clarify/reject.
- Counterfactual groups: a group is correct only if every member is correct.
