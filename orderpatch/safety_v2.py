"""Optional veto between schema validation and committing a draft. No model or benchmark access."""
from collections import Counter, defaultdict
import re

from .core import execute
from .numerals_v2 import VALUES, match_number, tokens
from .intent import (CANCEL, CHOICE, CONFIRM, DECLINE, FIRST, LAST, LATER, MORE, NON_ORDER, OPTIONS,
                     REMOVE, REPEAT, SECOND, THIRD, TOTAL)

SEPARATORS = re.compile(r"[,;\n।!?]|(?<!\d)/|/(?!\d)")
RANGE_LINKS = {(), ("or",), ("ya",), ("या",), ("athava",), ("ಅಥವಾ",), ("alladhu",), ("அல்லது",),
               ("kiva",), ("किंवा",), ("leda",), ("లేదా",)}


def references(inp):
    aliases = defaultdict(set)
    for product in inp["catalogue"]:
        for ref in [product["name"], *product["aliases"], product["sku"]]:
            key = tokens(ref)
            if key:
                aliases[key].add(product["sku"])
    return aliases


def join_splits(words, aliases, units):
    """Repair one broken word only with exact lexical evidence. Preserve known tokens."""
    catalogue = {word for alias in aliases for word in alias}
    known = catalogue | REMOVE | MORE | TOTAL | REPEAT | CANCEL | units.keys()
    result = []
    for word in words:
        if result and result[-1] not in known and word not in known:
            joined = result[-1] + word
            if len(joined) >= 4 and (joined in known or (joined,) in VALUES):
                result[-1] = joined
                continue
        result.append(word)
    return tuple(result)


def scan(words, aliases, units):
    """Consume product names before amounts, so a size or price alias cannot supply a count."""
    hits, amounts, codes = [], [], []
    unit_width = max((len(key.split()) for key in units), default=1)
    i = 0
    width = max(map(len, aliases), default=0)
    while i < len(words):
        for n in range(min(width, len(words) - i), 0, -1):
            match = aliases.get(words[i:i+n])
            if match:
                hits.append(match)
                i += n
                break
        else:
            if i and ((words[i] in ("do", "दो", "doh") and words[i-1] in
                       ("kar", "bhej", "hata", "nikaal", "daal", "rehne", "रहने", "कर", "भेज", "हटा", "डाल"))
                      or words[i-1] in CHOICE and words[i] == "one"
                      or words[i-1] in OPTIONS and words[i] in ("one", "two", "three", "1", "2", "3")):
                i += 1
                continue
            match = match_number(words, i)
            if match:
                q, end = match
                # A number phrase cannot consume the start of a registered product.
                if end > i + 1 and any(words[i+1:i+1+n] in aliases
                                       for n in range(1, min(width, len(words)-i-1)+1)):
                    match = match_number(words[:i+1], i)
                    if not match:
                        i += 1
                        continue
                    q, end = match
                amounts.append((i, q, end))
                i = end
                continue
            for n in range(min(unit_width, len(words)-i), 0, -1):
                code = units.get(" ".join(words[i:i+n]))
                if code:
                    codes.append(code)
                    i += n
                    break
            else:
                i += 1
    return hits, amounts, codes


def removal(words):
    return bool(REMOVE.intersection(words) or any(
        pair in {("take", "out"), ("leave", "out"), ("cross", "off"), ("strike", "off"),
                 ("take", "off"), ("do", "without")} for pair in zip(words, words[1:])))


def clause_risk(msg, ops, live, aliases, units, amount_count):
    """Bind plain amounts and markers inside clauses with exactly one product."""
    edits = {op["sku"]: op for op in ops if "qty" in op}
    removals = {op["sku"] for op in ops if op["op"] == "remove"}
    for part in SEPARATORS.split(msg):
        segment = join_splits(tokens(part), aliases, units)
        refs, counts, codes = scan(segment, aliases, units)
        for (_, a, end), (start, b, stop) in zip(counts, counts[1:]):
            if (a != b and segment[end:start] in RANGE_LINKS
                    and stop < len(segment) and segment[stop] in units):
                return "range", sorted(set().union(*refs))
        if len(refs) != 1 or len(refs[0]) != 1:
            continue
        sku, = refs[0]
        if sku in removals and counts and codes and not removal(segment):
            return "remove_amount", [sku]
        if sku in edits and not counts and not codes and removal(segment):
            return "removed_line", [sku]
        if len(counts) == 2 and sku in edits and sku in live:
            between = segment[counts[0][2]:counts[1][0]]
            if DECLINE.intersection(between):
                if edits[sku]["op"] != "set" or edits[sku]["qty"] != counts[1][1]:
                    return "correction", [sku]
        if len(counts) != 1:
            continue
        op = edits.get(sku)
        if not op:
            continue
        # A correction can put the replacement after a comma with no repeated name.
        if amount_count == len(edits) and len(codes) == 1 and (op["qty"], op["unit"]) != (counts[0][1], codes[0]):
            return "clause_amount", [sku]
        if sku in live:
            markers = set(segment)
            if segment[0] in CONFIRM and len(segment) > 1 and segment[1] in ("aur", "और", "plus"):
                markers = set(segment[2:])
            if op["op"] == "set" and markers & MORE and not markers & TOTAL:
                return "increment", [sku]
            changed = "change" in markers and "to" in markers
            if op["op"] == "add" and (markers & TOTAL or changed) and not markers & MORE:
                return "total", [sku]
    for line in msg.splitlines():
        heading = re.match(r"^(.{1,32}?)(?::\s*|\s{2,})(.+)$", line)
        if heading and MORE.intersection(tokens(heading[1])):
            for hit in scan(tokens(heading[2]), aliases, units)[0]:
                for sku in sorted(hit & live & edits.keys()):
                    if edits[sku]["op"] == "set":
                        return "increment_heading", [sku]
    return None


def risk(inp, out):
    """Return the first veto and affected SKUs, or None. Input and output must already be valid."""
    if out["decision"] != "apply":
        return None
    ops = out["operations"]
    msg = inp["message"]
    aliases = references(inp)
    units = {code.casefold(): code for item in inp["catalogue"] for code in item["units"]}
    units.update({" ".join(tokens(word)): code for word, code in inp["unit_aliases"].items()})
    words = join_splits(tokens(msg), aliases, units)
    vocabulary = set(words)
    pending = inp.get("pending") or {}
    candidates = set(pending.get("candidates", ()))
    targets = {op["sku"] for op in ops if "sku" in op}
    if vocabulary & NON_ORDER and (msg.rstrip().endswith("?") or
                                  vocabulary & {"ignore", "override", "refund", "damaged", "paid"}
                                  or words[0] in NON_ORDER):
        return "non_order", sorted(targets)
    if re.search(r"(?<!\S)[+−-]?\.\d|(?<!\S)[−-]\d", msg):
        return "unclear_number", sorted(targets)
    repeat = ops[0]["op"] == "repeat_previous"
    # Bare greetings and explicit opposing actions cannot authorize a whole draft.
    empty = vocabulary <= set(tokens("hello hi hey morning good thanks thank you namaste ok okay please"))
    # Copy and cancellation overwrite the entire draft. Require intent for that scope.
    copy = vocabulary & REPEAT or ({"same", "order"} <= vocabulary)
    if repeat and (empty or not copy):
        return "unsupported_repeat", []
    if ops[0]["op"] == "cancel":
        whole = vocabulary.intersection(tokens("whole entire all everything full poora poori sab saara पूरी पूरा सब"
                                               " सगळे सर्व sampurna idee ಇಡೀ muzhu முழு mottam మొత్తం"))
        negative = vocabulary.intersection(tokens("nothing anything kuch कुछ enu ಏನೂ onnum ஒன்றும் emi ఏమీ kahi काही"))
        explicit = vocabulary & CANCEL or ((negative or whole) and vocabulary & (REMOVE | DECLINE))
        if empty or not explicit:
            return "unsupported_cancel", []
    live = {x["sku"] for x in inp["previous" if repeat else "current"]}
    hits, amounts, codes = scan(words, aliases, units)
    if any(w in {"not", "never"} or (w == "t" and i and words[i-1] == "don")
           for i, w in enumerate(words[:-1]) if words[i+1] in MORE | REPEAT | CANCEL | REMOVE):
        return "negated", sorted(targets)
    if empty and not pending:
        return "non_order", sorted(targets)
    if not targets:
        return ("whole_order_scope", sorted(set().union(*hits))) if hits else None
    mentioned = set().union(*hits)
    if pending:
        declined = bool(set(words[:3]) & DECLINE) and not (
            pending["reason"] != "ambiguous_product" and len(amounts) == 1 and not mentioned - candidates)
        if empty and not vocabulary & CONFIRM:
            return "no_answer", sorted(candidates)
        if declined and targets & candidates:
            return "declined", sorted(targets & candidates)
        if not declined and pending["reason"] == "ambiguous_product":
            ordinal = next((n for n, terms in enumerate((FIRST, SECOND, THIRD))
                            if terms.intersection(words[:3])), None)
            if len(candidates) == 2 and words and words[0] in LATER:
                ordinal = 1
            if len(words) > 1 and words[0] in OPTIONS:
                index = match_number(words, 1)
                if index and 1 <= index[0] <= 100 and not index[0] % 1:
                    ordinal = int(index[0]) - 1
                    amounts = [q for q in amounts if q[0] >= index[1]]
            if words and words[0] in LAST and (len(words) == 1 or words[1] in ("one", "option")):
                ordinal = -1
            if ordinal is not None and len(candidates) >= 2:
                refs = scan(tokens(pending["question"]), aliases, units)[0]
                shown = [next(iter(h)) for h in refs if len(h) == 1 and h <= candidates]
                if (len(shown) == len(candidates) and set(shown) == candidates
                        and (ordinal >= len(shown) or targets & candidates != {shown[ordinal]})):
                    return "ordinal", sorted(candidates)
            elif mentioned & candidates and not mentioned & candidates & targets:
                return "ordinal", sorted(candidates)
        if not declined and "message" not in pending and not targets & candidates and candidates:
            return "pending_omitted", sorted(candidates)
        if pending["reason"] != "ambiguous_product" and any(
                op["op"] == "remove" and op["sku"] in candidates for op in ops):
            return "pending_remove", sorted(candidates)
        prior = pending.get("message", pending["question"])
        prior_hits, prior_qty, prior_codes = scan(tokens(prior), aliases, units)
        if "message" in pending:
            # An absent variant may contain a shorter alias of a stocked item.
            excluded = set()
            if pending["reason"] == "not_in_catalogue":
                excluded = set().union(*scan(tokens(pending["question"]), aliases, units)[0])
            for hit in prior_hits:
                if hit <= excluded:
                    continue
                if hit.isdisjoint(candidates | targets):
                    return "pending_omitted", sorted(hit)
        mentioned.update(set().union(*prior_hits))
        if not declined:
            mentioned.update(candidates)
        if "message" in pending and pending["reason"] == "ambiguous_quantity" and not declined:
            _, proposals, proposed_codes = scan(tokens(pending["question"]), aliases, units)
            prior_qty.extend(proposals)
            prior_codes.extend(proposed_codes)
        # A restated quantity takes precedence over the amount in the open question.
        if pending["reason"] != "ambiguous_product" and len(amounts) == 1 and not mentioned - candidates:
            if any(op.get("sku") in candidates and op.get("qty") != amounts[0][1] for op in ops):
                return "updated_quantity", sorted(candidates)
    else:
        prior_qty, prior_codes = [], []
    if not pending and not mentioned:
        return "unmentioned", sorted(targets)
    if targets - mentioned and (mentioned - targets or len(targets) > len(hits) + len(candidates)):
        return "unmentioned", sorted(targets - mentioned)
    for j, hit in enumerate(hits):
        # A stutter can produce an ambiguous prefix immediately before the full name.
        if len(hit) > 1 and hit.isdisjoint(candidates) and not (
                j+1 < len(hits) and len(hits[j+1]) == 1 and hits[j+1] < hit
                and any(a == b for a, b in zip(words, words[1:]))):
            return "tie", sorted(hit)
        if not hit & targets and not hit & candidates and len(hits) > len(targets):
            return "omitted", sorted(hit)
    available = Counter(q for _, q, _ in amounts + prior_qty)
    measures = Counter(codes + prior_codes)
    needed = sum("qty" in op for op in ops)
    enough_qty = available.total() >= needed
    enough_units = measures.total() >= needed
    # If a deletion was requested, it cannot turn into an extra measured line.
    if (not pending and removal(words) and not any(op["op"] == "remove" for op in ops)
            and needed > len(amounts) and needed > len(codes)):
        return "removed_line", sorted(targets)
    products = {p["sku"]: p for p in inp["catalogue"]}
    for op in ops:
        sku = op.get("sku")
        if op["op"] == "remove":
            if not removal(words) and not pending and (words in aliases or len(hits) <= 1):
                return "unsupported_remove", [sku]
        if "qty" not in op:
            continue
        product = products[sku]
        if (product["base_unit"] in {"PCS", "SET", "BTL", "PAC"}
                and (op["qty"] * product["units"][op["unit"]]) % 1):
            return "indivisible", [sku]
        available[op["qty"]] -= 1
        measures[op["unit"]] -= 1
        bare = not pending and not amounts and (words in aliases or (codes and words[:-1] in aliases))
        if available[op["qty"]] < 0 and (enough_qty or bare):
            return "quantity", [sku]
        if enough_units and measures[op["unit"]] < 0:
            return "unit", [sku]
    return clause_risk(msg, ops, live, aliases, units, len(amounts))


def confirmation(msg, product):
    """Use the visible script or a common Roman cue. The input has no language field."""
    terms = set(tokens(msg))
    questions = (
        ("[ಀ-೿]", "ಯಾವ ವಸ್ತು ಬೇಕು?", "ಬದಲಾವಣೆ ಮತ್ತು ಒಟ್ಟು ಪ್ರಮಾಣ ತಿಳಿಸಿ?"),
        ("[஀-௿]", "எந்த பொருள் வேண்டும்?", "மாற்றமும் மொத்த அளவும் சொல்ல முடியுமா?"),
        ("[ఀ-౿]", "ఏ వస్తువు కావాలి?", "మార్పు, మొత్తం పరిమాణం చెబుతారా?"),
        ("[ऀ-ॿ]", "कौन सा सामान?", "बदलाव और कुल मात्रा बताएँगे?"),
    )
    for pattern, which, how_much in questions:
        if re.search(pattern, msg):
            return which if product else how_much
    for cues, which, how_much in (
        ("maadi beku jaasti innu ottu saaku", "Yaava vastu?", "Badalaavane mattu ottu eshtu heli?"),
        ("podunga venum innum motham serunga", "Endha porul?", "Maatramum motha alavum sollunga?"),
        ("bhai kar karo chahiye aur bhejo", "Kaunsa samaan?", "Badlav aur kul matra bataenge?"),
        ("ajun kara taka pathva", "Konta maal?", "Badal aani ekun pramaan saanga?"),
        ("inko veyyandi mottam", "Edi kaavaali?", "Maarpu, mottam entha cheptara?"),
    ):
        if terms.intersection(cues.split()):
            return which if product else how_much
    return "Which product did you mean?" if product else "Please confirm the changes and final quantities."


def postcheck(inp, out):
    """Keep valid decisions or ask for confirmation. Invalid proposals still raise InvalidOutput."""
    execute(inp, out)
    issue = risk(inp, out)
    if not issue:
        return out
    code, skus = issue
    reason = "ambiguous_product" if code in ("tie", "ordinal") else "ambiguous_quantity"
    question = confirmation(inp["message"], reason == "ambiguous_product")
    return {"decision": "clarify", "operations": [], "reject": None,
            "clarify": {"reason": reason, "candidates": skus, "question": question}}
