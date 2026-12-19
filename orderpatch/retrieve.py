"""Shortlist catalogue rows for a prompt. Validation and execution use the full input."""
from __future__ import annotations

import unicodedata

from orderpatch.validate import KNOWN_UNITS


def normalize(text: str) -> str:
    """Keep combining marks (including Indic vowel signs) attached to their words."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c if c.isalnum() or unicodedata.category(c).startswith("M")
                            else " " for c in text).split())


def _grams(text: str) -> set[str]:
    text = text.replace(" ", "")
    return {text[i:i + 3] for i in range(len(text) - 2)}


def _match(item: dict, turns: list[str], grams: set[str]) -> tuple[bool, float]:
    # Score the best field, so a product with many aliases gets no length bonus.
    best = 0.0
    for label in (item["sku"], item["name"], *item["aliases"]):
        term = normalize(label)
        if term and any(f" {term} " in turn for turn in turns):
            return True, 1.0
        parts = _grams(term)
        if parts:
            best = max(best, len(parts & grams) / len(parts))
    return False, best


def retrieve(inp: dict, k: int) -> list[dict]:
    """Return up to k products in source order, overflowing for required rows.

    Reserve space for history, pending candidates and *all* literal matches,
    including shared aliases. Fill remaining slots using character trigrams.
    Ties follow source order. The returned rows share data with the input.
    """
    if type(k) is not int or k < 1:
        raise ValueError("k must be a positive integer")
    catalogue = inp["catalogue"]
    if len(catalogue) <= k:
        return list(catalogue)

    pending = inp.get("pending") or {}
    keep = {line["sku"] for field in ("current", "previous") for line in inp.get(field, [])}
    keep.update(pending.get("candidates", []))
    turns = [f" {normalize(text)} " for text in
             (inp["message"], pending.get("message"), pending.get("question")) if text]
    grams = set().union(*map(_grams, turns))
    ranked = []
    for item in catalogue:
        if item["sku"] in keep:
            continue
        exact, score = _match(item, turns, grams)
        if exact:
            keep.add(item["sku"])
        else:
            ranked.append((item, score))

    # A local unit code may be declared only on a product we would drop.
    # Keep a witness so unit_aliases still passes validate_input.
    needed = set(inp.get("unit_aliases", {}).values()) - KNOWN_UNITS
    if needed:
        for item in catalogue:
            if item["sku"] in keep:
                needed.difference_update(item["units"])
    for item, _ in sorted(ranked, key=lambda pair: -pair[1]):
        if len(keep) < k or needed.intersection(item["units"]):
            keep.add(item["sku"])
            needed.difference_update(item["units"])
    return [item for item in catalogue if item["sku"] in keep]
