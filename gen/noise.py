"""Small ASR-style edits for training utterances. Never rewrite a protected span."""
from __future__ import annotations

import random
import re

from gen.lang import NUM_WORDS


# Filler, abandoned opening, then recognizer confusions and word boundaries.
_SPEECH = {
    "en": ("uh", "I was, I mean", {"please": "pleas", "also": "all so",
                                    "need": "knead", "in stock": "instock", "thank you": "thankyou"}),
    "hi_roman": ("umm", "matlab", {"bhej do": "bhejdo", "bhijwa": "bhijva", "chahiye": "chahie",
                                      "kar do": "kardo", "hai": "hey"}),
    "hi_native": ("अं", "मतलब", {"भेज दो": "भेजदो", "चाहिए": "चाहिये", "कर दो": "करदो"}),
    "kn_roman": ("um", "andre", {"maadi": "madi",
                                    "cancel maadi": "cancelmaadi", "saar": "sir"}),
    "kn_native": ("ಅಂ", "ಅಂದರೆ", {"ಬೇರೆ ಯೂನಿಟ್": "ಬೇರೆಯೂನಿಟ್", "ಸಾರ್": "ಸರ್"}),
    "ta_roman": ("umm", "vandhu", {"pannunga": "panunga",
                                      "cancel pannunga": "cancelpannunga", "sir": "saar"}),
    "ta_native": ("வந்து", "அதாவது", {"கேன்சல் பண்ணுங்க": "கேன்சல்பண்ணுங்க", "சார்": "சாரு"}),
    "mixed": ("umm", "matlab", {"send kar": "sendkar", "please": "pleas", "kar do": "kardo", "hai": "hey"}),
}
# Only standalone numbers. Protect any standalone numeric names and price cues at the call site.
_COUNT = re.compile(r"(?<!\S)[1-9१-९೧-೯௧-௯]\d{0,2}(?=\s|$|[,!?।.](?:\s|$))")
_PAUSE = re.compile(r"[,!?।.]+(?=\s|$)")


def _spans(msg, protected):
    spans = []
    for token in dict.fromkeys(protected):
        if not token.strip() or msg.count(token) < protected.count(token):
            return None
        start = msg.find(token)
        while start != -1:
            spans.append((start, start + len(token), token))
            start = msg.find(token, start + 1)
    return sorted(spans)


def asr_noise(msg: str, lang: str, rng: random.Random, protected: list[str]) -> str | None:
    spans = _spans(msg, protected)
    if spans is None or not msg.strip():
        return None
    filler, restart, confusions = _SPEECH[lang]
    edits = [(0, 0, filler + " "), (0, 0, restart + " ")]
    for word, heard in confusions.items():
        for match in re.finditer(r"(?<!\S)" + re.escape(word) + r"(?=[,!?।.\s]|$)", msg, re.I):
            edits.append((*match.span(), heard))
    for match in _COUNT.finditer(msg):
        word = NUM_WORDS[lang].get(int(match[0]))
        if word:
            edits.append((*match.span(), word))
    for match in _PAUSE.finditer(msg):
        edits.append((*match.span(), ""))

    rng.shuffle(edits)
    for start, end, replacement in edits:
        if any(start < right and end > left for left, right, _ in spans):
            continue
        candidate = msg[:start] + replacement + msg[end:]
        if not candidate.strip() or candidate == msg:
            continue
        # A new token can also form across an edit boundary, even outside locked spans.
        after = _spans(candidate, protected)
        if after is not None and [s[2] for s in after] == [s[2] for s in spans]:
            return candidate
    return None
