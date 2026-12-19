"""Optional veto between schema validation and committing a draft. No model or benchmark access."""
from collections import defaultdict, namedtuple
from itertools import pairwise
import re

from .core import execute
from .numerals import DOZEN, VALUES, match_number, tokens, ungroup
from .uqc import ALIASES as UQC_WORDS
from .intent import (CANCEL, CHOICE, CONFIRM, DECLINE, FIRST, LAST, LATER, MORE, NON_ORDER, OPTIONS,
                     REMOVE, REPEAT, SECOND, THIRD, TOTAL)

SEPARATORS = re.compile(r"[,;\n।!?]|\.(?!\d)|(?<!\d)/|/(?!\d)")
DASH = re.compile(r"[-\u2013\u2212]\s*(?=\d)")
RANGE_LINKS = {(), ("or",), ("ya",), ("या",), ("athava",), ("ಅಥವಾ",), ("alladhu",), ("அல்லது",),
               ("kiva",), ("किंवा",), ("leda",), ("లేదా",)}


# Compare labelled sizes in grams or millilitres. These are selectors for
# counted items, never conversions for loose stock.
DIMENSIONS = {"KGS": ("g", 1000), "GMS": ("g", 1), "LTR": ("ml", 1000), "MLT": ("ml", 1)}
COUNTED = {"PCS", "PAC", "SET", "BTL", "CAN", "BOX", "NOS", "PKT", "TRAY", "TIN"}
COMPACT = re.compile(r"(\d+(?:[./]\d+)?)([^\d./].*)")
TWELVE = re.compile(r"\b(?:(?:pack|tray)(?: of)? 12|12\s*(?:eggs?|pcs?|pieces?|pack|count|ct|nos|tray))\b")
PackIndex = namedtuple("PackIndex", "labels hints dozens")
UNIT_WORDS = UQC_WORDS | {"केजी": "KGS", "पीस": "PCS", "एमएल": "MLT"}
GIVE = {"do", "दो", "doh"}


def known_unit(word, units, words=(), start=0):
    if word in units or word in UNIT_WORDS or word in DOZEN:
        return True
    for alias in units:
        if alias.startswith(word + " "):
            tail = tuple(alias.split()[1:])
            if words[start:start+len(tail)] == tail:
                return True
    return False


def measure_tokens(text, units):
    """Split only complete unit spellings, after Unicode and digit grouping normalization."""
    words = tokens(text)
    result = []
    for i, word in enumerate(words):
        match = COMPACT.fullmatch(word)
        if match and known_unit(match[2], units, words, i+1):
            result.extend(match.groups())
        else:
            result.append(word)
    return tuple(result)


def sizes(words, units):
    for i, unit in enumerate(words[1:]):
        dimension = DIMENSIONS.get(units.get(unit, UNIT_WORDS.get(unit)))
        if not dimension:
            continue
        match = match_number(words, i)
        if match and match[1] == i + 1:
            kind, factor = dimension
            yield i, i + 2, (kind, round(match[0] * factor, 6))


def references(products, units, words):
    """Join adjacent brand and variant words only with catalogue evidence."""
    aliases = defaultdict(set)
    terms, brands = defaultdict(set), defaultdict(set)
    labels, dozens = defaultdict(set), set()
    hints = defaultdict(set)
    requested = {size for _, _, size in sizes(words, units)}
    want_dozen = not DOZEN.isdisjoint(words)
    vocabulary = set(words) - FOLLOWERS - units.keys() - SELECTORS
    vocabulary = {w for w in vocabulary if len(w) > 1 and not w[0].isdecimal()
                  and (w,) not in VALUES and w not in DOZEN and w not in UNIT_WORDS}
    for sku, item in products.items():
        key = measure_tokens(sku, units)
        if key:
            aliases[key].add(sku)
        for text in (item["name"], *item["aliases"]):
            field = measure_tokens(text, units)
            if not field:
                continue
            aliases[field].add(sku)
            for word in vocabulary.intersection(field):
                terms[word].add(sku)
            if text == item["name"] and field[0] in vocabulary:
                brands[field[0]].add(sku)
            if item["base_unit"] not in COUNTED:
                continue
            if requested:
                for start, stop, size in sizes(field, units):
                    if size not in requested:
                        continue
                    labels[size].add(sku)
                    # Use shortened names only beside the matching size.
                    # "Tea powder 250g" must not claim a detergent alias "powder".
                    bare = field[:start] + field[stop:]
                    if bare and bare[-1] in vocabulary:
                        hints[size, bare].add(sku)
                        hints[size, bare[-1:]].add(sku)
            if want_dozen and "DOZ" not in item["units"] and TWELVE.search(" ".join(field)):
                dozens.add(sku)
    # A leading brand on its own must be unique throughout the catalogue.
    for word, skus in brands.items():
        if len(terms[word]) == 1 and len(word) >= 4:
            aliases.setdefault((word,), skus)
    for start, word in enumerate(words):
        if word not in terms:
            continue
        possible = terms[word]
        for end in range(start + 1, min(start + 5, len(words))):
            possible = possible.intersection(terms.get(words[end], ()))
            if not possible:
                break
            phrase = words[start:end+1]
            if word in brands or any((w,) in aliases for w in phrase):
                aliases.setdefault(phrase, possible)
    return aliases, PackIndex(labels, hints, dozens)


def pack_aliases(words, aliases, units, packs):
    """Consume size and adjacent name together, leaving any pack count outside."""
    implicit = {}
    if not packs.labels:
        return implicit
    width = max(map(len, aliases), default=0)
    for start, stop, size in sizes(words, units):
        if size not in packs.labels:
            continue
        for n in range(1, width + 1):
            for a, b in ((start - n, start), (stop, stop + n)):
                if a < 0 or b > len(words):
                    continue
                ref = words[a:b]
                candidates = aliases.get(ref, packs.hints.get((size, ref), ()))
                matching = packs.labels[size].intersection(candidates)
                if not matching:
                    continue
                phrase = words[min(a, start):max(b, stop)]
                if phrase not in aliases:
                    implicit[phrase] = matching
    return implicit


def join_splits(words, aliases, units):
    """Repair one broken word only with exact lexical evidence. Preserve known tokens."""
    catalogue = {word for alias in aliases for word in alias}
    known = catalogue | REMOVE | MORE | TOTAL | REPEAT | CANCEL | units.keys() | {"ka"}
    result = []
    for i, word in enumerate(words):
        # A repeated word can break a name. Collapse it only if that restores
        # a known multiword alias and the repetition isn't itself registered.
        if result and word == result[-1] and word in catalogue and not word.isdecimal() and (word,) not in VALUES:
            names = [key for key in aliases if word in key and len(key) > 1]
            if any(tuple(result[-j:]) + words[i+1:i+1+len(key)-j] == key
                   for key in names for j in range(1, len(key)+1)) and not any(
                    (word, word) in zip(key, key[1:]) for key in names):
                continue
        # "eight in all" must not be repaired to "eightin" (eighteen).
        if result and result[-1] not in known and word not in known and words[i:i+2] != ("in", "all"):
            joined = result[-1] + word
            if len(joined) >= 4 and (joined in known or (
                    (joined,) in VALUES and (word,) not in VALUES and word not in DOZEN)):
                result[-1] = joined
                continue
        result.append(word)
    return tuple(result)


def scan(words, aliases, units, positions=None):
    """Consume product names before amounts, so a size or price alias cannot supply a count."""
    hits, amounts, codes = [], [], []
    unit_width = max((len(key.split()) for key in units), default=1)
    i = 0
    width = max(map(len, aliases), default=0)
    while i < len(words):
        for n in range(min(width, len(words) - i), 0, -1):
            match = aliases.get(words[i:i+n])
            if match and n == 1:
                # Short aliases can also be SKU numbers, a conjunction, a
                # registered measure or a fraction ("pav kilo", "half kg").
                word = words[i]
                numeric = word.isdecimal() and not word.startswith("0") and not match_number(words, i+1)
                if (numeric or word in CONNECTORS
                        or (word in units and amounts and amounts[-1][2] == i)
                        or (i+1 < len(words) and words[i+1] in units and match_number(words, i))
                        or (word == "ande" and hits and amounts and i == len(words)-1
                            and words[i-1] in units and words[i-1] not in DOZEN)):
                    continue
            if match:
                hits.append(match)
                if positions is not None:
                    positions.append(i)
                i += n
                break
        else:
            if i and ((words[i] in GIVE and words[i-1] in
                       ("kar", "bhej", "hata", "nikaal", "daal", "rehne", "badha", "dohra", "de",
                        "रहने", "कर", "भेज", "हटा", "डाल", "बढ़ा", "दोहरा", "दे"))
                      or words[i] == "one" and (words[i-1] in CHOICE or words[i-1] == "which"
                                                or (i == len(words)-1 and hits and "the" in words[:3]))
                      or words[i-1] in OPTIONS and words[i] in ("one", "two", "three", "1", "2", "3")):
                i += 1
                continue
            match = match_number(words, i)
            if match:
                q, end = match
                # A number phrase cannot consume the start of a registered product.
                for j in range(i+1, end):
                    if words[j] == "a" and words[j+1:j+2] in (("half",), ("quarter",), ("dozen",)):
                        continue
                    if any(words[j:j+n] in aliases and (n > 1 or words[j] not in CONNECTORS)
                           for n in range(1, min(width, len(words)-j)+1)):
                        match = match_number(words[:j], i)
                        break
            if not match and words[i] in {"a", "an", "ekta"}:
                # Product aliases and longer phrases such as "a dozen" win first.
                match = (1, i + 1)
            if match:
                q, end = match
                if words[end-1] in DOZEN and (words[end-1] in units or "doz" in units):
                    # parse_number returns pieces. Keep sold dozens in the shop's unit.
                    q /= 12
                    codes.append(units.get(words[end-1], units.get("doz")))
                amounts.append((i, q, end))
                i = end
                continue
            # A leading "set" is an instruction, even when the shop sells sets.
            if i == 0 and words[i] == "set" and len(words) > 1:
                i += 1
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
    return bool(REMOVE.intersection(words) or "கேன்சல்பண்ணுங்க" in words or any(
        pair in {("take", "out"), ("leave", "out"), ("cross", "off"), ("strike", "off"),
                 ("take", "off"), ("do", "without")} for pair in zip(words, words[1:])))


def amount_unit(words, end, units, positions=()):
    if words[end-1] in DOZEN:
        return units.get(words[end-1], units.get("doz"))
    if words[end:end+1] == ("more",):
        end += 1
    if end in positions:
        return None
    width = max((len(key.split()) for key in units), default=1)
    for n in range(min(width, len(words)-end), 0, -1):
        code = units.get(" ".join(words[end:end+n]))
        if code:
            return code
    # Use standard spellings only in the unit slot. Elsewhere "pack" can
    # be a verb and "bottle" can be part of a name. Shop aliases win above.
    if end < len(words) and words[end] not in FOLLOWERS:
        return UNIT_WORDS.get(words[end])
    return None


def agrees(op, qty, code, product):
    """Compare in base units only when the shop defines both conversions."""
    factors = product["units"]
    if not code:
        code = product["base_unit"]
    return code in factors and round(qty * factors[code], 6) == round(op["qty"] * factors[op["unit"]], 6)


RETRACT = DECLINE | set(tokens("not was said sorry actually instead bola tha कहा था म्हटलं होतं "
                               "ittu alla ande ಇತ್ತು ಅಲ್ಲ ಅಂದೆ sonnen சொன்னேன் అన్నాను"))
CONNECTORS = set(tokens("and then aur और mattu ಮತ್ತು aamele ಆಮೇಲೆ apram அப்புறம்"))
Clause = namedtuple("Clause", "words corrected positions refs counts codes")

# A word immediately after an amount can also be an instruction, connective
# or polite ending. Preserve product spans and registered aliases before these.
FOLLOWERS = (MORE | TOTAL | REPEAT | REMOVE | CANCEL | RETRACT | CONNECTORS | CONFIRM |
             set(tokens("""
    of to in all each for if possible by from with on the at as is it or only now today tomorrow
    please pls plz kindly sir saar madam thanks thank ok send need want deliver make keep also
    se bhej bhejna bhejo bhejiye bhejdo bhijwa bhijva dena dijiye kar karo kardo karna
    rakhna rakho chahiye chahie hi hai ji bhi likho daal dal denge ke ki mein me ya bas
    से भेज भेजो भेजदो भिजवा देना कर करो करदो करना रखना रखो चाहिए ही है जी भी लिखो डाल के की में या
    ashte irabeku irli maadi madi kalisi beku kodi haaki saku ge kooda athava
    ಅಷ್ಟೇ ಇರಬೇಕು ಇರಲಿ ಮಾಡಿ ಕಳಿಸಿ ಬೇಕು ಕೊಡಿ ಹಾಕಿ ಸಾಕು ಗೆ ಕೂಡ ಅಥವಾ ಸರ್ ಪ್ಲೀಸ್
    anuppunga venum aakkunga irukkanum mattum podunga kooda ku la alladhu
    அனுப்புங்க வேணும் ஆக்குங்க இருக்கணும் மட்டும் போடுங்க கூட க்கு அல்லது சார் ப்ளீஸ்
    pampandi veyyandi cheyyandi kaadu kuda leda పంపండి వేయండి చేయండి కాదు కూడా లేదా
    taka kara liha pathva pahije pan kiva टाका करा लिहा पाठवा पाहिजे पण किंवा
    प्लीज़ sendkar pleas
""")))
SELECTORS = set(tokens("wala waala ka वाला का ವಾಲಾ வாலா size ಸೈಜ್ சைஸ்"))
SIZE = re.compile(r"(?<![\w.])(\d+)\s?(?:kg|g|ml|l|w|mm|cc|cm|in|oz|ft|v|a|m)\b", re.I)


def local_measures(parts, products, units, pending, edits):
    """Check the unit slot of a bound amount, even if a proposed base count agrees.

    A qualified size selection denotes a single item. Rewrite only the local
    evidence, never the message, the catalogue or the proposed operation.
    """
    missing = unclear = None
    for j, part in enumerate(parts):
        segment, _, positions, refs, counts, codes = part
        ref_starts = positions
        if not refs and len(counts) == 1:
            # "soap, 3 cartons" or a restated amount on a pending line.
            if j and not parts[j-1].counts and len(parts[j-1].refs) == 1:
                refs = parts[j-1].refs
                ref_starts = [-1]  # The name precedes this clause. A pending reply has no such name.
            elif len(pending.get("candidates", ())) == 1:
                refs = [set(pending["candidates"])]
        if not refs or not counts:
            continue
        # After an unquantified product, bare "do" can mean "give".
        # Preserve "do kg", "do sau", and corrections like "do nahi paanch".
        for n, (start, _, end) in enumerate(counts):
            if (end != start + 1 or segment[start] not in GIVE
                    or end in positions or amount_unit(segment, end, units, positions)):
                continue
            if n + 1 < len(counts) and RETRACT.intersection(segment[end:counts[n+1][0]]):
                continue
            preceding = [hit for pos, hit in zip(ref_starts, refs) if pos < start]
            if len(preceding) > n and preceding[-1] & edits:
                unclear = unclear or ("unbound_quantity", sorted(preceding[-1]))
        # A removal has no amount. A pending answer or correction may precede
        # it without punctuation, as in "two packs and drop the soap".
        refs = [hit for hit in refs if hit & edits]
        if not refs:
            continue
        if len(refs) == len(counts):
            bindings = list(zip(refs, counts))
        elif len(refs) == 1:
            bindings = [(refs[0], counts[-1])]
        elif len(counts) == 1 and "each" in segment:
            bindings = [(r, counts[0]) for r in refs]
        else:
            continue
        for hit, (start, q, end) in bindings:
            code = amount_unit(segment, end, units, positions)
            if (not code and end not in positions and end < len(segment) and segment[end] in SELECTORS
                    and len(refs) == len(counts)):
                # Only a unique labelled size can disambiguate a shared name.
                matches = {sku for sku in hit if products[sku]["base_unit"] in ("PCS", "PAC", "BTL", "SET")
                           and q in map(int, SIZE.findall(products[sku]["name"]))}
                if len(matches) == 1:
                    if not matches <= edits:
                        return "tie", sorted(hit)
                    resolved = [matches if ref is hit else ref for ref in parts[j].refs]
                    amounts = [(a, 1 if a == start else n, b) for a, n, b in parts[j].counts]
                    parts[j] = parts[j]._replace(refs=resolved, counts=amounts)
                elif len(hit) == 1:
                    unclear = unclear or ("size_or_price", sorted(hit))
                continue
            if len(hit) != 1:
                continue
            sku, = hit
            product = products[sku]
            if not code and segment[end-1] in DOZEN:
                return "unknown_unit", [sku]
            if not code:
                if end < len(segment) and segment[end] == "more":
                    end += 1
                if end not in positions and end < len(segment):
                    word = segment[end]
                    if word not in SELECTORS and word not in FOLLOWERS and not match_number(segment, end):
                        return "unknown_unit", [sku]
                # A detached unit ("ek X ka packet") cannot excuse an unknown word at the count.
                if len(counts) == len(refs) == len(codes) == 1 and not pending:
                    code = codes[0]
            if code and code not in product["units"] and not missing:
                missing = "missing_unit_conversion", [sku]
    return missing or unclear


def pack_parts(part, aliases, units, packs):
    """Separate pack orders and requests ending in 'do' at product boundaries."""
    start = 0
    if CONNECTORS.intersection(part):
        implicit = pack_aliases(part, aliases, units, packs)
        has_pack = bool(implicit) or (bool(packs.dozens) and not DOZEN.isdisjoint(part))
        if not has_pack and GIVE.isdisjoint(part):
            yield part
            return
        local = aliases | implicit
        positions = []
        _, counts, _ = scan(part, local, units, positions)
        for a, b in zip(positions, positions[1:]):
            end = max(j for j in range(a+1, b+1) if part[a:j] in local)
            for i in range(end, b):
                # "X de do aur Y 2" cannot share a count. A verb before X
                # (e.g. a repeat instruction) gives no reason to split here.
                if (part[i] in CONNECTORS and (has_pack or (i > end and part[i-1] in GIVE))
                        and not any(lo < i < hi for lo, _, hi in counts)):
                    yield part[start:i]
                    start = i + 1
                    break
    yield part[start:]


def clauses(msg, aliases, units, packs):
    """Attach the replacement in 'X five nahi, total six' to X, even inside a list."""
    parts = []
    for raw in SEPARATORS.split(msg):
        part = join_splits(measure_tokens(raw, units), aliases, units)
        if part and parts and part[0] in {"sorry", "actually", "instead"}:
            parts[-1] += part[:1]
            part = part[1:]
        if part:
            parts.extend(pack_parts(part, aliases, units, packs))
    for i, part in enumerate(parts):
        if not part:
            continue
        implicit = pack_aliases(part, aliases, units, packs)
        local = aliases | implicit if implicit else aliases
        positions = []
        refs, counts, codes = scan(part, local, units, positions)
        corrected = False
        if (refs and counts and i+1 < len(parts) and part[-1] in RETRACT
                and part[positions[-1]:] not in local):
            following = parts[i+1]
            next_positions = []
            _, replacements, _ = scan(following, aliases, units, next_positions)
            if replacements and (not next_positions or replacements[0][0] < next_positions[0]):
                end = replacements[0][2]
                limit = next_positions[0] if next_positions else len(following)
                cut = next((j for j in range(end, limit) if following[j] in CONNECTORS), limit)
                connector = cut < len(following) and following[cut] in CONNECTORS
                parts[i+1] = following[cut + int(connector):]
                part = part[:counts[-1][0]] + following[replacements[0][0]:cut]
                corrected = True
                positions = []
                refs, counts, codes = scan(part, local, units, positions)
        if len(refs) == 1:
            pos = positions[0]
            if not counts and any(refs[0] is hit for hit in implicit.values()):
                counts = [(pos, 1, len(part))]
            elif len(counts) == 1 and part[counts[0][2]-1] in DOZEN and refs[0] & packs.dozens:
                # A labelled tray supplies twelve pieces per base unit. Keep
                # the dozen on this line even if the shop also sells loose stock.
                start, qty, end = counts[0]
                if not amount_unit(part, end, units):
                    qty /= 12
                refs = [refs[0] & packs.dozens]
                part = part[:start] + (str(qty),) + part[end:]
                positions = [pos - (end - start - 1) if pos >= end else pos]
                counts = [(start, qty, start + 1)]
                codes = scan(part, local, units)[2]
        yield Clause(part, corrected, positions, refs, counts, codes)


def measured_range(raw, units):
    """Catch a dash even when a pack label consumes the second endpoint in '2-3kg flour'."""
    if not DASH.search(raw):
        return False
    sides = (measure_tokens(side, units) for side in DASH.split(raw))
    for left, right in pairwise(sides):
        if len(right) < 2 or not known_unit(right[1], units, right, 2) or not match_number(right):
            continue
        if left and known_unit(left[-1], units):
            left = left[:-1]
        if left and left[-1][0].isdecimal() and match_number(left, len(left)-1):
            return True
    return False


def clause_risk(msg, parts, ops, live, aliases, units, products, pending):
    """Bind amounts locally before using weaker evidence from the whole turn."""
    edits = {op["sku"]: op for op in ops if "qty" in op}
    removals = {op["sku"] for op in ops if op["op"] == "remove"}
    if DASH.search(msg):
        for raw in SEPARATORS.split(msg):
            if measured_range(raw, units):
                refs = scan(measure_tokens(raw, units), aliases, units)[0]
                return "range", sorted(set().union(*refs) or edits)
    # A separate amount ("soap, 3 boxes") or an explicit shared quantity
    # can bind across punctuation. A neighbour with its own item cannot.
    standalone = any((p.counts and not any(r & edits.keys() for r in p.refs)) or "each" in p.words
                     for p in parts)
    for segment, corrected, positions, refs, counts, codes in parts:
        for (_, a, end), (start, b, stop) in zip(counts, counts[1:]):
            link = segment[end:start]
            if len(link) >= 2 and " ".join(link[:-1]) in units:
                link = link[-1:]
            if a != b and link in RANGE_LINKS and (link or (stop < len(segment) and segment[stop] in units)):
                return "range", sorted(set().union(*refs))
        if len(refs) == len(counts) > 1 and all(len(r) == 1 for r in refs):
            # Parallel lists can run together without separators. Require a
            # repeated item/count or count/item pattern, never proposal order.
            starts = [q[0] for q in counts]
            left, right = sorted((positions, starts))
            if all(a < b < c for a, b, c in zip(left, right, left[1:] + [len(segment)])):
                for ref, (_, qty, end) in zip(refs, counts):
                    sku, = ref
                    code = amount_unit(segment, end, units, positions)
                    if sku in edits and not agrees(edits[sku], qty, code, products[sku]):
                        return "clause_amount", [sku]
        if len(refs) != 1 or len(refs[0]) != 1:
            continue
        sku, = refs[0]
        # A measure with an unread count cannot justify deleting an absent line.
        if sku in removals and sku not in live and codes and not counts:
            return "unbound_quantity", [sku]
        if sku in removals and counts and codes and not removal(segment):
            return "remove_amount", [sku]
        if sku in edits and not counts and not codes and removal(segment):
            return "removed_line", [sku]
        if sku in edits and not counts and not pending and not standalone and not any(
                p.counts and any(sku in hit for hit in p.refs) for p in parts):
            return "unbound_quantity", [sku]
        if len(counts) == 2 and sku in edits and sku in live:
            between = segment[counts[0][2]:counts[1][0]]
            if RETRACT.intersection(between) or set(between) & {"to", "se", "से"}:
                if edits[sku]["op"] != "set" or not agrees(
                        edits[sku], counts[1][1], amount_unit(segment, counts[1][2], units, positions), products[sku]):
                    return "correction", [sku]
        if len(counts) != 1:
            continue
        op = edits.get(sku)
        if not op:
            continue
        code = amount_unit(segment, counts[0][2], units, positions)
        if not code and len(codes) == 1:
            code = codes[0]
        if not agrees(op, counts[0][1], code, products[sku]):
            return "clause_amount", [sku]
        if sku in live:
            if corrected and op["op"] != "set":
                return "correction", [sku]
            markers = set(segment)
            if pending or markers & REPEAT:
                # "second one aur X" joins an answer to a new edit.
                for j in range(1, min(positions[0], counts[0][0])):
                    if segment[j] in ("aur", "और", "plus") and (
                            set(segment[:j]) & (CONFIRM | CHOICE | REPEAT | units.keys())):
                        markers = set(segment[j+1:])
                        break
            if op["op"] == "set" and markers & MORE and not markers & TOTAL:
                return "increment", [sku]
            changed = "change" in markers and "to" in markers
            if op["op"] == "add" and (markers & TOTAL or changed) and not markers & MORE:
                return "total", [sku]
    for line in msg.splitlines():
        heading = re.match(r"^(.{1,32}?)(?::\s*|\s{2,})(.+)$", line)
        if heading and MORE.intersection(measure_tokens(heading[1], units)):
            for hit in scan(measure_tokens(heading[2], units), aliases, units)[0]:
                for sku in sorted(hit & live & edits.keys()):
                    if edits[sku]["op"] == "set":
                        return "increment_heading", [sku]
    return None


def risk(inp, out):
    """Return the first veto and affected SKUs, or None. Input and output must already be valid."""
    if out["decision"] != "apply":
        return None
    ops = out["operations"]
    msg = ungroup(inp["message"])
    units = {code.casefold(): code for item in inp["catalogue"] for code in item["units"]}
    units.update({" ".join(tokens(word)): code for word, code in inp["unit_aliases"].items()})
    products = {p["sku"]: p for p in inp["catalogue"]}
    words = measure_tokens(msg, units)
    aliases, packs = references(products, units, words)
    words = join_splits(words, aliases, units)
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
    hits, amounts, codes = [], [], []
    evidence = []

    def record(source, counts, positions=(), measures=()):
        for _, q, end in counts:
            # A single explicit unit can follow the product ("ek X ka packet").
            code = amount_unit(source, end, units, positions)
            if not code and len(counts) == len(measures) == 1:
                code = measures[0]
            evidence.append((q, code))

    # Keep punctuation boundaries. In "kar do, sau ..." do is a verb,
    # and in "option 2. 3 boxes ..." the option isn't part of the order.
    parts = list(clauses(msg, aliases, units, packs))
    if parts and pending.get("reason") in ("unknown_unit", "missing_unit_conversion"):
        # "Dozen please and 3 boxes of X" gives a unit for the pending
        # line, even when there is no comma before the new order.
        first = parts[0]
        if len(first.counts) >= 2 and first.positions and first.counts[1][0] < first.positions[0]:
            start, _, end = first.counts[0]
            if end == start + 1 and first.words[start] in DOZEN:
                parts[0] = first._replace(counts=first.counts[1:], codes=first.codes[1:])
    unit_issue = local_measures(parts, products, units, pending, {op["sku"] for op in ops if "qty" in op})
    reply_units = []
    for segment, _, positions, refs, counts, measures in parts:
        if pending.get("reason") in ("unknown_unit", "missing_unit_conversion"):
            # In a unit reply a bare 'dozen' names the unit. 'A dozen' or
            # 'half dozen' supplies a new count as well.
            counts = [q for q in counts if not (segment[q[0]] in DOZEN and q[2] == q[0]+1 and not refs)]
            if not hits and not amounts:
                # Separate a unit-only answer from another edit in the same turn.
                stop = min([len(segment), *positions, *(q[0] for q in counts)])
                reply_units.extend(scan(segment[:stop], aliases, units)[2])
        hits.extend(refs)
        amounts.extend(counts)
        codes.extend(measures)
        record(segment, counts, positions, measures)
    if any(w in {"not", "never"} or (w == "t" and i and words[i-1] == "don")
           for i, w in enumerate(words[:-1]) if words[i+1] in MORE | REPEAT | CANCEL | REMOVE):
        return "negated", sorted(targets)
    if empty and not pending:
        return "non_order", sorted(targets)
    if not targets:
        return ("whole_order_scope", sorted(set().union(*hits))) if hits else None
    mentioned = set().union(*hits)
    if pending:
        answer = measure_tokens(SEPARATORS.split(msg, maxsplit=1)[0], units)
        question = measure_tokens(pending["question"], units)
        declined = bool(set(answer[:3]) & DECLINE) and not (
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
            if words and words[0] in LAST and (len(words) == 1 or words[1] in ("one", "option")):
                ordinal = -1
            if ordinal is not None and len(candidates) >= 2:
                refs = scan(question, aliases, units)[0]
                shown = [next(iter(h)) for h in refs if len(h) == 1 and h <= candidates]
                if len(shown) == len(candidates) and set(shown) == candidates:
                    if ordinal >= len(shown) or shown[ordinal] not in targets:
                        return "ordinal", sorted(candidates)
                    # Additional candidates need a separate explicit reference.
                    if (targets & candidates) - {shown[ordinal]} - mentioned:
                        return "ordinal", sorted(candidates)
            elif mentioned & candidates and not mentioned & candidates & targets:
                return "ordinal", sorted(candidates)
        if not declined and "message" not in pending and not targets & candidates and candidates:
            return "pending_omitted", sorted(candidates)
        if pending["reason"] != "ambiguous_product" and any(
                op["op"] == "remove" and op["sku"] in candidates for op in ops):
            return "pending_remove", sorted(candidates)
        prior = measure_tokens(pending["message"], units) if "message" in pending else question
        prior_words = join_splits(prior, aliases, units)
        prior_positions = []
        prior_hits, prior_qty, prior_codes = scan(prior_words, aliases, units, prior_positions)
        record(prior_words, prior_qty, prior_positions, prior_codes)
        if "message" in pending:
            # An absent variant may contain a shorter alias of a stocked item.
            excluded = set()
            if pending["reason"] == "not_in_catalogue":
                excluded = set().union(*scan(question, aliases, units)[0])
            for hit in prior_hits:
                if hit <= excluded:
                    continue
                if hit.isdisjoint(candidates | targets):
                    return "pending_omitted", sorted(hit)
        mentioned.update(set().union(*prior_hits))
        if not declined:
            mentioned.update(candidates)
        if pending["reason"] == "ambiguous_quantity" and not declined:
            _, proposals, proposed_codes = scan(question, aliases, units)
            if vocabulary & CONFIRM and len(proposals) == 1 and not amounts:
                qty = proposals[0][1]
                code = amount_unit(question, proposals[0][2], units)
                for op in ops:
                    if op.get("sku") in candidates and not agrees(op, qty, code, products[op["sku"]]):
                        return "updated_quantity", sorted(candidates)
            elif not amounts and targets & candidates and (
                    measured_range(pending["question"], units) or measured_range(pending.get("message", ""), units)):
                # "Yes" alone cannot select an endpoint unless the question proposed one.
                return "range", sorted(candidates)
            if "message" in pending:
                record(question, proposals, measures=proposed_codes)
        # A restated quantity takes precedence over the amount in the open question.
        if pending["reason"] != "ambiguous_product" and len(amounts) == 1 and not mentioned - candidates:
            if any(op.get("sku") in candidates and not agrees(
                    op, *evidence[0], products[op["sku"]]) for op in ops):
                return "updated_quantity", sorted(candidates)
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
    needed = sum("qty" in op for op in ops)
    if unit_issue:
        return unit_issue
    # If a deletion was requested, it cannot turn into an extra measured line.
    if (not pending and removal(words) and not any(op["op"] == "remove" for op in ops)
            and needed > len(amounts) and needed > len(codes)):
        return "removed_line", sorted(targets)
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
    issue = clause_risk(msg, parts, ops, live, aliases, units, products, pending)
    if issue:
        return issue
    for op in ops:
        if "qty" not in op:
            continue
        sku = op["sku"]
        if sku in candidates and len(reply_units) == 1:
            # A unit-only reply changes only the blocked line, not its neighbours.
            if not any(agrees(op, q, reply_units[0], products[sku]) for _, q, _ in prior_qty):
                return "updated_quantity", [sku]
            continue
        # Unbound evidence can support a shared quantity. Never infer a
        # contradiction just because a previous line used the same number.
        if any(agrees(op, q, code, products[sku]) for q, code in evidence):
            continue
        if not evidence:
            return "unbound_quantity", [sku]
        if any(q == op["qty"] for q, _ in evidence):
            return "unit", [sku]
        return "quantity", [sku]
    return None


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
    if code in ("unknown_unit", "missing_unit_conversion"):
        reason = code
    question = confirmation(inp["message"], reason == "ambiguous_product")
    return {"decision": "clarify", "operations": [], "reject": None,
            "clarify": {"reason": reason, "candidates": skus, "question": question}}
