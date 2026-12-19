"""Train-only rewrites. Do not infer edits from free-form product or number spans."""
from hashlib import sha1
import json
import random
import re

from gen.balance import bucket
from gen.build_v7 import S, builder, v5
from gen.lists_v8 import VARIANTS
from orderpatch.numerals import parse_number
from orderpatch.prompt import build_prompt

# Only conversational words. No negatives, selectors, increments or corrections.
CHAT = {
    "please": ("pls", "plss", "plz", "प्लीज़"), "pls": ("plss", "plsss"),
    "send": ("snd", "sendd"), "bhej do": ("bhjo", "bhejdo", "भेज दो"),
    "bhejna": ("bhjna", "bhejnaa"), "bhijwa": ("bhijvaa", "bhijwaaa"),
    "भेज दो": ("bhej do", "भेजदो"), "चाहिए": ("chahiye", "चाहिये"),
    "chahiye": ("chahie", "chahiyee", "चाहिए"), "kalisi": ("kalsi", "kalissi", "ಕಳಿಸಿ"),
    "ಕಳಿಸಿ": ("kalisi",), "ಬೇಕು": ("beku",), "beku": ("bekuu", "ಬೇಕು"),
    "அனுப்புங்க": ("anuppunga",), "anuppunga": ("anupunga", "அனுப்புங்க"),
    "வேணும்": ("venum",), "venum": ("venumm", "வேணும்"),
    "thank you": ("thx", "thankyou"), "bhaiya": ("bhaiyya", "भैया"),
    "sir": ("sirr", "ji"), "anna": ("annaa",), "hello": ("helloo", "helo"),
}
SPEECH = {
    "please": ("pleas",), "need": ("knead",), "also": ("all so",),
    "thank you": ("thank ewe",), "if possible": ("possible",),
    "bhej do": ("bhej",), "भेज दो": ("भेज",), "bhijwa dena": ("bhijwa",),
    "sir ji": ("sir",), "namaste ji": ("namaste",), "hello sir": ("hello",),
    "bhai sahib": ("bhai",), "send kar do": ("send kar",),
}
GREET = {
    "hi": ("bhaiya", "भैया", "namaste ji", "भाई"), "kn": ("anna", "ಅಣ್ಣ", "saar", "namaskara"),
    "ta": ("anna", "அண்ணா", "vanakkam", "சார்"), "en": ("hi", "hello", "sir", "hi sir"),
}
CONNECT = {"hi": "aur", "en": "and", "kn": "mattu", "ta": "um"}
MEASURE = re.compile(r"(?<!\S)([1-9]\d?) ([^\s,!?।.]+)(?=[\s,!?।.]|$)")


def unpack(row):
    return json.loads(row["prompt"].split("INPUT:\n", 1)[1])


def local(lang):
    return "hi" if lang == "mixed" else lang.split("_")[0]


def replacements(msg, table, rng):
    for word, choices in table.items():
        if word not in msg.casefold():
            continue
        for match in re.finditer(r"(?<!\S)" + word + r"(?=[\s,!?।.]|$)", msg, re.I):
            # Don't put a novel typo into the unit slot of a bare count.
            prior = msg[:match.start()].split()
            if table is CHAT and prior and parse_number(prior[-1]) is not None:
                continue
            yield msg[:match.start()] + rng.choice(choices) + msg[match.end():]


def compact(inp, lang, rng):
    """Only these lists have independent add lines, no headings and no live targets."""
    msg = inp["message"]
    head = ""
    if lang.endswith("_native"):
        head, msg = msg.split("\n", 1)
        head += "\n"
    lines = re.split(", |\n", msg)
    rng.shuffle(lines)
    tags = ["list"]
    for j, line in enumerate(lines):
        ref, qty, unit = re.fullmatch(r"(.+?) ([\d.]+)(?: (\S+))?", line).groups()
        # Exact, unique aliases only. A variant never changes which products match.
        for a, b in VARIANTS.items():
            stem, space, word = ref.rpartition(" ")
            if word not in (a, b):
                continue
            other = stem + space + (b if word == a else a)
            if all((ref in p["aliases"]) == (other in p["aliases"]) for p in inp["catalogue"]):
                ref = other
                tags.append("roman")
        if unit:
            if inp["unit_aliases"][unit] == "KGS":
                unit = rng.choice(["kg", "kgs", "kilo"])
            if rng.random() < .55:
                qty += unit
                tags.append("joined")
            else:
                qty += " " + unit
        lines[j] = f"{ref} {qty}"
    link = CONNECT[local(lang)]
    sep = rng.choice([", ", "\n", ", um " if link == "um" else f" {link} "])
    return head + sep.join(lines), tags


def candidates(row, inp, out, rng, voice):
    msg, lang = inp["message"], row["lang"]
    ops = out["operations"]
    if row.get("compact"):
        if not voice:
            for _ in range(5):
                yield compact(inp, lang, rng)
        return
    if voice:
        # Substitute a complete integer only in a stated, sold measure. No prices,
        # embedded sizes, bare counts or changes to the conversational state.
        if row["category"] == "apply" and all(op["op"] == "add" for op in ops) and not inp["current"]:
            for m in MEASURE.finditer(msg):
                q, unit = int(m[1]), m[2]
                code = inp["unit_aliases"].get(unit)
                if not any((op["qty"], op["unit"]) == (q, code) for op in ops):
                    continue
                if any(m[0] in ref for p in inp["catalogue"] for ref in [p["name"], *p["aliases"]]):
                    continue
                word = v5.WORDS[lang][q][0]
                if parse_number(word) == q:
                    yield msg[:m.start()] + word + msg[m.end(1):], ["voice", "spoken"]
        for text in replacements(msg, SPEECH, rng):
            yield text, ["voice", "speech"]
        return

    # Only repeat-only requests can restate the last order without overriding edits.
    if inp["previous"] and ops == [{"op": "repeat_previous"}] and lang in ("en", "mixed"):
        yield rng.choice(["pls", "sir", "bhaiya"]) + ", same as last time", ["repeat"]
    if (row["category"] == "apply" and inp["previous"] and all(op["op"] == "add" for op in ops)
            and local(lang) in ("hi", "en") and rng.random() < .6):
        yield msg + rng.choice([", jaldi", "\nkal tak"]), ["delivery"]
    if not inp["pending"]:
        for text in replacements(msg, CHAT, rng):
            yield text, ["chat"]
    endings = ["thx", "thanks", "sir", "ji"]
    if row["category"] == "apply" and all(op["op"] == "add" for op in ops):
        endings += ["pls", "plss"]
    starts = list(GREET[local(lang)]) + ["sir", "hello ji"]
    if not inp["pending"]:
        starts += ["ok", "hi", "hey"]
    rng.shuffle(starts)
    rng.shuffle(endings)
    for start, end in zip(starts, endings):
        if start.casefold() not in msg.casefold().split() and not inp["pending"]:
            yield start + rng.choice([" ", ", ", "\n"]) + msg, ["greeting"]
        if end not in msg.casefold().split():
            yield msg + rng.choice([", ", "\n"]) + end, ["note"]


def augment(rows, seed, banned):
    # Random ranks make the draw independent of the number of rejected edits.
    # Preserve five-shop messages, matched pairs and whole v7 contrast families.
    duplicate = builder.duplicate_check(banned)
    result = list(rows)
    order = list(range(len(rows)))
    random.Random(seed).shuffle(order)
    for voice, rate in ((True, .05), (False, .20)):
        left = round(rate * len(rows))
        for j in order:
            row = rows[j]
            if row is not result[j] or row["group"] or "contrast" in row or "pair" in row or "focus" in row:
                continue
            inp, out = unpack(row), json.loads(row["completion"])
            rng = random.Random(f"{seed}:{row['id']}:{voice}")
            for text, tags in candidates(row, inp, out, rng, voice):
                if text == inp["message"] or bucket(text) != bucket(inp["message"]):
                    continue
                changed = dict(inp, message=text)
                if not S.valid_wording(changed, row["lang"]) or duplicate(builder.norm(text)):
                    continue
                prompt = build_prompt(changed)
                digest = sha1(("eight" + prompt + row["completion"]).encode()).hexdigest()[:12]
                result[j] = dict(row, prompt=prompt, id=digest, noise=sorted(set(tags)))
                left -= 1
                break
            if not left:
                break
        if left:
            raise RuntimeError(("insufficient eligible messages", voice, left))
    return result
