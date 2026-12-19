"""Redraw the three v4 stages with balanced operation quantities. Run with -m gen.build_v5."""
from collections import Counter
from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
import random
from unittest.mock import patch

from gen import build_v3 as v3, build_v4 as v4
from gen.build_v3 import B, L, S, TRAIN_LANGS, builder, read, save
from orderpatch.numerals import NUM_WORDS

STAGES = ((12000, 5017, "fivebase", nullcontext),
          (4000, 5018, "fiveextra", v3.curriculum),
          (5000, 5019, "five", v4.curriculum))
DEV_SEED = 6017
CORE = (*range(1, 31), 50, 100)
TAIL = tuple(n for n in range(31, 201) if n not in CORE)
# Cover the historical 48 +/- 5 corrections and trade multiples even on small draws.
PRIORITY = (36, 40, 43, 44, 45, 46, 47, 48, 49, 51, 52, 53, 60, 72, 75, 96)
HUNDREDS = {
    "en": ("one hundred", "two hundred"),
    "hi_roman": ("ek sau", "do sau"), "hi_native": ("एक सौ", "दो सौ"),
    "kn_roman": ("noora", "innooru"), "kn_native": ("ನೂರ", "ಇನ್ನೂರು"),
    "ta_roman": ("nootri", "irunooru"), "ta_native": ("நூற்று", "இருநூறு"),
}
THREE_AND_HALF = {"en": "three and a half", "kn_roman": "mooruvare", "kn_native": "ಮೂರೂವರೆ",
                  "ta_roman": "moonarai", "ta_native": "மூன்றரை"}


def spellings(lang):
    """Keep historical variants, including English alternatives in mixed speech."""
    tag = "hi_roman" if lang == "mixed" else lang
    words = {q: list(forms) for q, forms in L._WORDS[lang].items()}
    for language in ([tag, "en"] if lang == "mixed" else [tag]):
        table = NUM_WORDS[language]
        prefix, two_hundred = HUNDREDS[language]
        for n in range(1, 201):
            if n <= 100:
                word = table[n]
            elif n < 200:
                word = prefix + " " + table[n - 100]
            else:
                word = two_hundred
            if word not in words.setdefault(n, []):
                words[n].append(word)
    if lang in ("mixed", "hi_roman"):
        words[.5].append("adha")
        words[3.5].append("saade teen")
    elif lang in THREE_AND_HALF:
        words[3.5] = [THREE_AND_HALF[lang]]
    return words


WORDS = {lang: spellings(lang) for lang in TRAIN_LANGS}


class Sampler:
    """Balance accepted operations per language. Rejected attempts never consume a slot."""
    def __init__(self):
        self.counts = {lang: Counter() for lang in TRAIN_LANGS}

    def shop(self, rng, industry, lang):
        self.lang = lang
        self.drawn = Counter()
        return make_shop(rng, industry, lang)

    def count(self, rng, allow_frac=False):
        counts = self.counts[self.lang]
        if rng.random() < .105:
            missing = [n for n in PRIORITY if not counts[n] and not self.drawn[n]]
            if not missing:
                missing = [n for n in TAIL if not counts[n] and not self.drawn[n]]
            n = rng.choice(missing or TAIL)
        else:
            # Randomize ties. Give common round totals a modest extra share.
            scores = [(counts[q] + self.drawn[q] + rng.random()) /
                      (1.55 if q in (10, 12, 20, 24, 25) else 1) for q in CORE]
            n = CORE[scores.index(min(scores))]
        self.drawn[n] += 1
        return n

    def render(self, lang, n, rng):
        if n % 1:
            word = rng.random() < .75
        else:
            # Start each value with a word before using the ordinary word/digit mix.
            word = not self.counts[lang][n] or rng.random() < .62
        if word:
            return rng.choice(WORDS[lang][n])
        return L._digits(lang if rng.random() < .65 else "en", n)

    def amount(self, item, code, rng):
        # Same saleability rules as scenarios_v1.amount, with extra fraction draws.
        base = item["base_unit"]
        if code != "BTL" and (base != "LTR" or code == "LTR"):
            loose = base in ("KGS", "LTR", "MTR")
            choices = [.25, .5, .75, 1.25, 1.5, 1.75, 2.25, 2.5, 2.75, 3.5]
            valid = [q for q in choices if loose or (q * item["units"][code]).is_integer()]
            if valid and rng.random() < self.fraction_rate:
                # Preserve the v4 prevalence of half units and the high end of the quarters.
                def score(q):
                    weight = self.weights.get(q, 1)
                    return (self.counts[self.lang][q] + self.drawn[q] + rng.random()) / weight
                n = min(valid, key=score)
                self.drawn[n] += 1
                return n
        return self.count(rng)


make_shop = S.make_shop


@contextmanager
def quantities(sampler):
    # Preserve the final stage's higher fraction rate on divisible lines.
    sampler.fraction_rate = .65 if S.amount is v4.amount else .32
    sampler.weights = {.5: 2, 1.5: 1.8, 2.5: 2.4, 2.75: 1.5, 3.5: .55}

    class BalancedPlan(builder.Plan):
        def accept(self, category, built):
            if not super().accept(category, built):
                return False
            sampler.counts[sampler.lang].update(
                op["qty"] for _, out in built for op in out["operations"] if "qty" in op)
            return True

    hints = {lang: {**L._HINTS[lang], **{w: q for q, forms in table.items() for w in forms}}
             for lang, table in WORDS.items()}
    with patch.object(builder, "Plan", BalancedPlan), patch.object(S, "make_shop", sampler.shop), \
            patch.object(B, "pick_qty", sampler.count), patch.object(S, "amount", sampler.amount), \
            patch.object(S.R, "qty", staticmethod(sampler.render)), patch.object(L, "_HINTS", hints):
        yield


def external_messages():
    # Test-only sources. Only their normalized message field enters the exclusion set.
    for path in sorted(Path("external").glob("*/messages.jsonl")):
        with path.open(encoding="utf-8", newline="") as stream:
            yield path.parent.name, [builder.norm(json.loads(line)["message"]) for line in stream]


def exclusions():
    return (v4.exclusions() | builder.split_messages(read("dev_v4"))
            | builder.bench_messages("bench/fresh_v0.jsonl")
            | {m for _, messages in external_messages() for m in messages})


def dev_exclusions(banned, train):
    return (banned | builder.split_messages(train) | builder.previous_split("train")
            | builder.split_messages(read("train_v4")))


def build():
    banned = exclusions()
    train, sampler = [], Sampler()
    for size, seed, tag, curriculum in STAGES:
        with curriculum(), quantities(sampler):
            train.extend(builder.gen_rows(size, seed, banned, tag, v2=True)[0])
            print(tag, len(train), flush=True)
    random.Random(5019).shuffle(train)
    banned = dev_exclusions(banned, train)
    with v4.curriculum(), quantities(Sampler()):
        dev = builder.gen_rows(750, DEV_SEED, banned, "fivedev", v2=True)[0]
    save("train_v5", train)
    save("dev_v5", dev)
    print("Saved", len(train), "train and", len(dev), "dev")


if __name__ == "__main__":
    build()
