"""Review a request and raw reply offline. Save only a human-approved draft."""
import argparse
from decimal import Decimal
import json
from pathlib import Path

from orderpatch import core
from orderpatch.runtime import FakeBackend, propose


def totals(lines):
    return {line["sku"]: line["qty"] for line in lines}


def changes(request, result):
    before, after = totals(request["current"]), totals(result["draft_after"])
    return {sku for sku in before.keys() | after.keys() if before.get(sku) != after.get(sku)}


def display(value):
    # Keep receipt lines separate even if the input contains terminal controls.
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def review(request, raw, save=None):
    result = propose(request, FakeBackend(raw))
    before, after = totals(request["current"]), totals(result["draft_after"])
    changed = changes(request, result)
    print("Shop", display(request["business"]["id"]))
    print("Buyer", display(request["message"]))
    print("Decision", result["decision"] + (" (guard hold)" if result["held_by_guard"] else ""))
    print("  SKU  | Item | Unit | Old total | Proposed total | Delta")
    for item in request["catalogue"]:
        sku = item["sku"]
        if sku in before or sku in after:
            old, new = before.get(sku, 0), after.get(sku, 0)
            delta = Decimal(str(new)) - Decimal(str(old))
            flag = "*" if sku in changed else " "
            print(f"{flag} {display(sku)} | {display(item['name'])} | {display(item['base_unit'])}"
                  f" | {old} | {new} | {delta:+f}")
    if result["question"]:
        print("Ask buyer", display(result["question"]))
    if result["decision"] != "apply" or not changed:
        print("No change to approve. Nothing saved.")
        return
    if save is None:
        print("* Changed line. Preview only. Use --save FILE to review and approve.")
        return
    print("* Changed line. Check every quantity before saving to", display(str(save)))
    try:
        approved = input("Type APPROVE to save this draft, or press Enter to decline. ")
    except EOFError:
        approved = ""
    if approved != "APPROVE":
        print("Nothing saved.")
        return
    with save.open("x", encoding="utf-8", newline="") as stream:
        json.dump(result["draft_after"], stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print("Saved approved draft.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path, help="shop request JSON including the current draft")
    parser.add_argument("reply", type=Path, help="raw model reply")
    parser.add_argument("--save", type=Path, help="new JSON file for approved lines")
    args = parser.parse_args(argv)
    try:
        request = core.parse_json(args.request.read_text(encoding="utf-8"))
        review(request, args.reply.read_text(encoding="utf-8"), args.save)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
