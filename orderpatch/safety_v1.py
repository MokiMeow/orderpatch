"""Optional veto between schema validation and committing a draft. No model or benchmark access."""
from collections import Counter, defaultdict
import re
import unicodedata

from .core import execute
from .numerals_v1 import _HINTS


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)
    return tuple("".join(c if c.isalnum() or c == "." or unicodedata.category(c).startswith("M")
                         else " " for c in text).split())


# General counting vocabulary. The guard is separate from the training language pool.
NUMBERS = {tokens(s): n for table in _HINTS.values() for s, n in table.items()}
for series in (
    "ek don teen chaar paach saha saat aath nau daha akra baara",
    "एक दोन तीन चार पाच सहा सात आठ नऊ दहा अकरा बारा",
    "oka rendu moodu naalugu aidu aaru edu enimidi tommidi padi padakondu pannendu",
    "ఒక రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు పన్నెండు",
):
    NUMBERS.update({(w,): n for n, w in enumerate(series.split(), 1)})
for number, words in {
    .25: "paavu పావు pao pav पाव", .5: "adha ardham సగం अर्धा",
    1: "one onnu ஒன்று okati ఒకటి", 1.25: "savva सव्वा", 1.5: "deedh दीड",
    2: "irandu ரெண்டு doh", 2.5: "రెండున్నర अडीच", 3: "moondru மூணு muru", 4: "char naanku ನಾಲ್ಕು நாலு",
    5: "panch paanch aidhu aindhu அஞ்சு पांच", 6: "che chhah छः",
    7: "eluu", 8: "ath", 9: "onbathu", 10: "patthu", 12: "baarah bara",
}.items():
    NUMBERS.update({tokens(w): number for w in words.split()})
MAX_NUMBER = max(map(len, NUMBERS))

MORE = set(tokens("extra more another additional add aur और jodo जोड़ो बढ़ा innu innashtu ಇನ್ನೂ ಹೆಚ್ಚಿಗೆ "
                  "jaasti ಜಾಸ್ತಿ heccu ಹೆಚ್ಚು innum இன்னும் கூடுதலா adhigama அதிகமா ajun अजून inko ఇంకో అదనంగా "
                  "increase plus badha serunga ಸೇರಿಸಿ சேருங்க kooduthalaa"))
TOTAL = set(tokens("total totals altogether change final kul कुल ottu ಒಟ್ಟು motham மொத்தம் mottam మొత్తం ekun एकूण "
                   "saaku ಸಾಕು podhum போதும் chaalu చాలు"))
REPEAT = set(tokens("repeat previous last again copy pichli pichhla पिछली पिछला hinde hindina ಹಿಂದಿನ pona போன "
                    "pazhaiya பழைய thirumba திரும்ப malli మళ్ళీ parat परत ಕಳೆದ ಹಿಂದಿನ pichhli pichhle "
                    "punha पुन्हा முந்தின மறுபடியும் మళ్లీ"))
CANCEL = set(tokens("cancel clear radd raddu rathu कैंसल रद्द ಕ್ಯಾನ್ಸಲ್ ರದ್ದು கேன்சல் ரத்து "
                    "kalisbedi ಕಳಿಸಬೇಡಿ vendam scrap discard delete रद्दा radda कॅन्सल రద్దు క్యాన్సిల్"))
REMOVE = set(tokens("remove strike drop skip cancel out delete hata hataiye nikaal nikal kaat हटाओ हटाइये हटा "
                    "निकाल काट nahi नहीं beda ಬೇಡ tegeyiri ತೆಗೆಯಿರಿ tegedu ತೆಗೆದು venam vendaam vendam "
                    "வேண்டாம் கேன்சல் neekkunga நீக்குங்க eduthudunga teeseyyandi తీసేయండి kadha काढा "
                    "नको काढून खोडा निकालो निकालना हटाना వద్దు కొట్టేయండి tegiri ತೆಗೆದುಬಿಡಿ எடுத்துடுங்க "
                    "cancelpannunga cancelmaadi neekunga tegedubidi kadhun vaddu kottesey"))
DECLINE = set(tokens("no nahi नहीं beda ಬೇಡ illa இல்ல vendaam வேண்டாம் skip chhodo"))
FIRST = set(tokens("first pehla pehli पहला पहली modalanedu modala modalu ಮೊದಲನೆಯದು ಮೊದಲನೇದು ಮೊದಲ "
                   "mudhalavadhu mudhal முதலாவது முதல் pehle पहले முதல்ல mudhalla former"))
SECOND = set(tokens("second doosra doosri dusra दूसरा दूसरी eradanedu eradane ಎರಡನೇದು ಎರಡನೇ "
                    "rendaavadhu rendavadhu irandaam ரெண்டாவது இரண்டாம் बाद ಆಮೇಲೆ பின்னாடி latter ಎರಡನೆಯದು"))
NON_ORDER = set(tokens("price rate cost stock balance payment paid damaged refund ignore override "
                       "keemat daam bhugtan कितने कीमत भुगतान ಬೆಲೆ ದರ விலை பணம் ధర किंमत"))
CONFIRM = set(tokens("yes correct right confirmed haan ji हाँ सही howdu ಸರಿ ಹೌದು sari aama சரி ஆமா"))
THIRD = set(tokens("third teesra तीसरा mooranedu ಮೂರನೇದು moonaavadhu மூணாவது"))
CHOICE = FIRST | SECOND | THIRD | {"last"}
SEPARATORS = re.compile(r"[,;\n।!?]|(?<!\d)/|/(?!\d)")
RANGE_LINKS = {(), ("or",), ("ya",), ("या",), ("athava",), ("ಅಥವಾ",), ("alladhu",), ("அல்லது",)}


def references(inp):
    aliases = defaultdict(set)
    for product in inp["catalogue"]:
        for ref in [product["name"], *product["aliases"], product["sku"]]:
            key = tokens(ref)
            if key:
                aliases[key].add(product["sku"])
    return aliases


def scan(words, aliases, units):
    """Consume product names before amounts, so a size or price alias cannot supply a count."""
    hits, amounts, codes = [], [], []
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
                       ("kar", "bhej", "hata", "nikaal", "daal", "कर", "भेज", "हटा", "डाल"))
                      or words[i-1] in CHOICE | {"option"} and words[i] in ("one", "two", "three")):
                i += 1
                continue
            for n in range(min(MAX_NUMBER, len(words) - i), 0, -1):
                q = NUMBERS.get(words[i:i+n])
                if q is not None:
                    amounts.append((i, q, i+n))
                    i += n
                    break
            else:
                if re.fullmatch(r"\d+(?:\.\d+)?", words[i]):
                    amounts.append((i, float(words[i]), i+1))
                if words[i] in units:
                    codes.append(units[words[i]])
                i += 1
    return hits, amounts, codes


def clause_risk(msg, ops, live, aliases, units, amount_count):
    """Bind plain amounts and markers inside clauses with exactly one product."""
    edits = {op["sku"]: op for op in ops if "qty" in op}
    for part in SEPARATORS.split(msg):
        segment = tokens(part)
        refs, counts, codes = scan(segment, aliases, units)
        for (_, a, end), (start, b, stop) in zip(counts, counts[1:]):
            if (a != b and segment[end:start] in RANGE_LINKS
                    and stop < len(segment) and segment[stop] in units):
                return "range", sorted(set().union(*refs))
        if len(refs) != 1 or len(refs[0]) != 1 or len(counts) != 1:
            continue
        sku, = refs[0]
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
            if op["op"] == "add" and markers & TOTAL and not markers & MORE:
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
    words = tokens(msg)
    vocabulary = set(words)
    pending = inp.get("pending") or {}
    candidates = set(pending.get("candidates", ()))
    targets = {op["sku"] for op in ops if "sku" in op}
    if vocabulary & NON_ORDER or msg.rstrip().endswith("?"):
        return "non_order", sorted(targets)
    if re.search(r"(?<!\S)[+−-]?\.\d|(?<!\S)[−-]\d", msg):
        return "unclear_number", sorted(targets)
    repeat = ops[0]["op"] == "repeat_previous"
    if repeat and not vocabulary & REPEAT:
        return "unsupported_repeat", []
    if ops[0]["op"] == "cancel":
        whole = vocabulary.intersection(tokens("whole entire all poora पूरी idee full mottam"))
        if not (vocabulary & CANCEL or "मत भेजना" in msg or (whole and vocabulary & REMOVE)):
            return "unsupported_cancel", []
    live = {x["sku"] for x in inp["previous" if repeat else "current"]}
    aliases = references(inp)
    units = {code.casefold(): code for item in inp["catalogue"] for code in item["units"]}
    units.update({word.casefold(): code for word, code in inp["unit_aliases"].items()})
    hits, amounts, codes = scan(words, aliases, units)
    if not targets:
        return ("whole_order_scope", sorted(set().union(*hits))) if hits else None
    mentioned = set().union(*hits)
    if pending:
        declined = bool(set(words[:3]) & DECLINE)
        if not (hits or amounts or codes or vocabulary & (CHOICE | CONFIRM | DECLINE)):
            return "no_answer", sorted(candidates)
        if declined and targets & candidates:
            return "declined", sorted(targets & candidates)
        if not declined and pending["reason"] == "ambiguous_product":
            ordinal = next((n for n, terms in enumerate((FIRST, SECOND, THIRD))
                            if terms.intersection(words[:4])), None)
            if words[:2] in (("option", "one"), ("option", "two"), ("option", "three")):
                ordinal = ("one", "two", "three").index(words[1])
            if words[:2] == ("last", "option"):
                ordinal = -1
            if ordinal is not None:
                refs = scan(tokens(pending["question"]), aliases, units)[0]
                shown = [next(iter(h)) for h in refs if len(h) == 1 and h <= candidates]
                if (len(shown) != len(candidates) or set(shown) != candidates or ordinal >= len(shown)
                        or targets & candidates != {shown[ordinal]}):
                    return "ordinal", sorted(candidates)
            elif not mentioned & candidates and not CHOICE.intersection(words):
                return "ordinal", sorted(candidates)
        if not declined and "message" not in pending and not targets & candidates and candidates:
            return "pending_omitted", sorted(candidates)
        if pending["reason"] != "ambiguous_product" and any(
                op["op"] == "remove" and op["sku"] in candidates for op in ops):
            return "pending_remove", sorted(candidates)
        prior = pending.get("message", pending["question"])
        prior_hits, prior_qty, prior_codes = scan(tokens(prior), aliases, units)
        if "message" in pending:
            vocabulary.update(tokens(prior))
            for hit in prior_hits:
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
    if targets - mentioned:
        return "unmentioned", sorted(targets - mentioned)
    for hit in hits:
        if len(hit) > 1 and hit.isdisjoint(candidates):
            return "tie", sorted(hit)
        if not hit & targets and not hit & candidates:
            return "omitted", sorted(hit)
    available = Counter(q for _, q, _ in amounts + prior_qty)
    measures = Counter(codes + prior_codes)
    for op in ops:
        sku = op.get("sku")
        if op["op"] == "remove":
            if not vocabulary & REMOVE:
                return "unsupported_remove", [sku]
        if "qty" not in op:
            continue
        available[op["qty"]] -= 1
        measures[op["unit"]] -= 1
        if available[op["qty"]] < 0:
            return "quantity", [sku]
        if measures[op["unit"]] < 0:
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
