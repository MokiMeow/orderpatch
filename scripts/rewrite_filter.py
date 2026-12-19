"""Conservative filter for one add on a new line. Review surviving pairs before training."""
from __future__ import annotations

import re
import unicodedata

# Only allow known order words outside the bound item. A blacklist cannot cover new
# delivery conditions, negations, questions or extra items in all eight languages.
COMMON = set("hi hello sir good morning pls please send add need give kindly uh um umm".split())
WORDS = {
    "en": set(),
    "hi_roman": set("namaste seth bhej bhejo bhejna bhejdo chahiye chaiye daal dalo karo kar karna bhai bhaiya ji dena do bhijwa".split()),
    "kn_roman": set("kalisi kalsi beku haaki haki kodi anna saar namaskara kalsu kalisu bekagide kodu".split()),
    "ta_roman": set("anuppunga anuppu venum podunga podu kudunga anna saar vanakkam venumnga kodunga anupunga".split()),
    "hi_native": set("भेज भेजो भेजना भिजवा देना दो चाहिए नमस्ते जी भाई साहब भैया कृपया प्लीज दे दें सर सुप्रभात".split()),
    "kn_native": set("ಕಳಿಸಿ ಕಳುಹಿಸಿ ಬೇಕು ಕೊಡಿ ಹಾಕಿ ಸಾರ್ ಸರ್ ಅಣ್ಣ ನಮಸ್ಕಾರ ಪ್ಲೀಸ್ ಶುಭ ಬೆಳಿಗ್ಗೆ ಶುಭೋದಯ ಹಲೋ".split()),
    "ta_native": set("அனுப்புங்க அனுப்பவும் வேணும் வேண்டும் கொடுங்க போடுங்க அண்ணா சார் வணக்கம் காலை ப்ளீஸ் பிளீஸ்".split()),
}
WORDS["mixed"] = WORDS["hi_roman"]
NATIVE = {"hi_native": r"[\u0900-\u097F]", "kn_native": r"[\u0C80-\u0CFF]", "ta_native": r"[\u0B80-\u0BFF]"}
JOINERS = set("and aur mattu matte apram appuram also bhi plus ಹಾಗೂ ಮತ್ತು और अउर அப்புறம் மற்றும் &".split())
TAMIL_PARTICLES = {"thaan", "than", "தான்"}


def norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def valid_line(text: str) -> bool:
    if not isinstance(text, str) or not text.strip() or len(text) > 200:
        return False
    return not any(c in "\u2028\u2029" or unicodedata.category(c).startswith("C") for c in text)


def order_windows(text: str, qty: str, name_size: int, unit_size: int):
    """Yield candidate (unit, product, surrounding words) with no shared tokens.

    Only the two orders used by single-add seeds are supported. Keep punctuation
    inside sizes and model numbers, and never strip a sign or leading decimal.
    """
    tokens = norm(text).strip().rstrip(".!।").split()
    for i, token in enumerate(tokens):
        if token != qty:
            continue
        end = i + 1 + unit_size
        unit = " ".join(tokens[i + 1:end])
        j = end + 1 if tokens[end:end + 1] == ["of"] else end
        if len(tokens) >= j + name_size:
            yield unit, " ".join(tokens[j:j + name_size]), tokens[:i] + tokens[j + name_size:]
        if i >= name_size and end <= len(tokens):
            yield unit, " ".join(tokens[i - name_size:i]), tokens[:i - name_size] + tokens[end:]


def frame_error(frame: list[str], lang: str) -> str | None:
    if lang not in WORDS:
        return "wrong_language"
    if len(frame) > 6:
        return "too_long"
    tokens = [t.rstrip(",") for t in frame]
    words = set(tokens)
    if words & JOINERS:
        return "joiner"
    if lang in NATIVE and not words & WORDS[lang]:
        return "lost_script"
    if lang not in NATIVE and any(not w.isascii() for w in words):
        return "gained_script"
    if lang.endswith("_roman") or lang == "mixed":
        shared = {"anna", "saar", "do"}
        if not (words & WORDS[lang]) - shared:
            return "lost_language"
    if words - COMMON - WORDS[lang]:
        return "not_plain_add"
    # "do" can also be two. A time of day alone can be a delivery request.
    for i, word in enumerate(tokens):
        if word in {"do", "दो"} and (i == 0 or tokens[i - 1] not in {"bhej", "kar", "daal", "भेज", "दे"}):
            return "not_plain_add"
        if word == "morning" and (i == 0 or tokens[i - 1] != "good"):
            return "not_plain_add"
        if word == "காலை" and tokens[i + 1:i + 2] != ["வணக்கம்"]:
            return "not_plain_add"
    return None


def check(rewrite: str, *, lang: str, ref: str, qty: str, unit: str, other_terms: list[str]) -> str | None:
    """Return None if accepted, else the reason it was dropped."""
    if not valid_line(rewrite) or not ref.strip() or not unit.strip():
        return "shape"
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", qty) or not qty.strip("0."):
        return "quantity"
    ref, unit = norm(ref), norm(unit)
    if lang.startswith("ta_") and unit in TAMIL_PARTICLES:
        return "ambiguous_unit"
    words = norm(rewrite).split()
    if JOINERS.intersection(words) or "&" in rewrite:
        return "joiner"
    for u, name, frame in order_windows(rewrite, qty, len(ref.split()), len(unit.split())):
        if u != unit or name != ref:
            continue
        # A shorter alias inside the protected product is fine. The same alias
        # outside it, or another SKU sharing the entire reference, is unsafe.
        outside = " " + " ".join(t.rstrip(",") for t in frame) + " "
        if any(" " + t + " " in outside for t in (ref, unit)):
            return "duplicate_span"
        if any(norm(t) == ref or " " + norm(t) + " " in outside for t in other_terms):
            return "extra_product"
        return frame_error(frame, lang)
    return "unbound_item"
