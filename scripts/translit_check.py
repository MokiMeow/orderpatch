"""Compare native spellings with Roman catalogue words using indic_transliteration (MIT).

This is a high-precision screen for a review queue. Losing a variant or changing
a digit must never be compensated by the similarity of the rest of a long name.
"""
from __future__ import annotations

import difflib
import re
import unicodedata

from indic_transliteration import sanscript as S
from indic_transliteration.sanscript import transliterate

SCRIPTS = [(r"[\u0900-\u097F]", S.DEVANAGARI), (r"[\u0C80-\u0CFF]", S.KANNADA), (r"[\u0B80-\u0BFF]", S.TAMIL)]


def romanize(text: str) -> str:
    out = text
    for pat, sc in SCRIPTS:
        if re.search(pat, out):
            out = transliterate(out, sc, S.IAST)
            if sc == S.TAMIL:
                out = re.sub(r"ṃ\b", "m", out)
    out = out.replace("ṃ", "n").replace("ṁ", "n")
    out = unicodedata.normalize("NFKD", out)
    out = "".join(ch for ch in out if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9 ]", "", out.casefold())


def skeleton(text: str) -> str:
    s = romanize(text)
    s = re.sub(r"[aeiouy]", "", s)
    s = s.replace("ph", "f").replace("v", "w").replace("z", "j").replace("q", "k").replace("c", "k")
    s = re.sub(r"(.)\1+", r"\1", s)  # doubled letters
    s = re.sub(r"h", "", s)          # aspiration differs freely in Roman spellings
    return re.sub(r"\s+", " ", s).strip()


def _spelling(word: str) -> str:
    # Compare vowels as well as consonants, e.g. soap and soup both reduce to sp.
    word = word.replace("ee", "i").replace("oo", "u").replace("oa", "o")
    word = word.replace("sh", "s").replace("w", "v")
    return re.sub(r"([aeiou])\1+", r"\1", word)


def same_name(native: str, roman: str, threshold: float = 0.75) -> bool:
    """Require a match for every token. Exact Roman model identifiers may be mixed in."""
    a, b = native.casefold().split(), roman.casefold().split()
    if not a or len(a) != len(b):
        return False
    scripts = [pat for pat, _ in SCRIPTS if re.search(pat, native)]
    if len(scripts) > 1:
        return False
    for left, right in zip(a, b):
        if left == right:
            continue
        if not scripts or not re.fullmatch(scripts[0] + "+", left) or not re.fullmatch("[a-z]+", right):
            return False
        if not all(unicodedata.category(c)[0] in "LM" for c in left):
            return False
        x, y = romanize(left), right
        if scripts[0] == SCRIPTS[2][0]:
            # Tamil uses the same stop letter in voiced and unvoiced positions.
            y = y.replace("d", "t")
        if not x or not skeleton(x) or skeleton(x) != skeleton(y):
            return False
        # Allow an inherent final a, and a short a inserted in a consonant cluster.
        # Keep the vowel test local so a shared brand cannot mask a different SKU.
        x, y = _spelling(x), _spelling(y)
        if difflib.SequenceMatcher(None, x, y).ratio() < threshold:
            return False
        variants = {x, x.removesuffix("a")}
        variants.update(x[:m.start()] + x[m.end():] for m in re.finditer(r"(?<=[^aeiou])a(?=[^aeiou])", x))
        # English syllabic -le (noodles) and short u (bulb).
        if variants.isdisjoint({y, re.sub(r"le(s?)$", r"al\1", y), y.replace("ulb", "alb")}):
            return False
    return True


if __name__ == "__main__":
    for n, r in [("गंगा पनीर", "ganga paneer"), ("தேஜாஸ் டெனிம்", "tejas denim"), ("ನವರಂಗ್ ಬಲ್ಬ್", "navrang bulb"),
                 ("யானை", "haathi"), ("நாப்கின்", "napkin"), ("पैकेट", "packs"), ("किलो", "kilos")]:
        print(f"{n} | {r} | {skeleton(n)} vs {skeleton(r)} -> {same_name(n, r)}")
