"""Redraw v5 with explicit and implicit base units. No sealed benchmark reads."""
from contextlib import contextmanager, nullcontext
from functools import partial
import random
from unittest.mock import patch

from gen import build_v3 as v3, build_v4 as v4, build_v5 as v5
from gen.build_v5 import L, S, builder, read, save

STAGES = ((12000, 6020, "sixbase", nullcontext),
          (4000, 6021, "sixextra", v3.curriculum),
          (5000, 6022, "six", v4.curriculum))
DEV_SEED = 7020
COUNTED = {"PCS", "PAC", "BTL", "SET"}
ONES = {"en": ("one",), "mixed": ("ek", "one", "oka", "ekta"),
        "hi_roman": ("ek",), "hi_native": ("एक",),
        "kn_roman": ("ondu",), "kn_native": ("ಒಂದು",),
        "ta_roman": ("oru",), "ta_native": ("ஒரு",)}
_line = S.line_intent
_order = S.R.order
_protect = S.protected_items


def line_intent(biz, rng, lang, kind, *, rate, **options):
    result = _line(biz, rng, lang, kind, **options)
    if not result or kind == "remove" or options.get("price"):
        return result
    op, item = result
    product = S.item_by(biz["catalogue"], op["sku"])
    base = product["base_unit"]
    if base not in COUNTED or op["qty"] % 1:
        return result
    # Choose a sale in base units before execution. Never erase a pack word
    # while retaining its conversion, or turn a divisible half pack into half a piece.
    if (base == "PAC" and lang in ("hi_roman", "mixed") and kind == "add"
            and not item["more"] and rng.random() < .12):
        op.update(qty=1, unit=base)
        item.update(qty_s="ek", unit_s="packet", packet=True)
    elif rng.random() < rate:
        op["unit"] = base
        item["unit_s"] = ""
        # Give each spelling of one more new lines. Leave live edits alone.
        if (lang in ("en", "mixed") and kind == "add" and op["sku"] not in options["live"]
                and op["qty"] <= 30 and rng.random() < .14):
            op["qty"] = 1
            item["qty_s"] = "one"
    return result


def article(ref, rng):
    first = ref.split()[0]
    if not first.isalpha() or not first.isascii() or rng.random() < .25:
        return "one"
    # "one way switch" begins with a consonant sound.
    vowel = first.lower() != "one" and first.lower().startswith(("a", "e", "i", "o", "uday", "uppu"))
    if first.isupper():
        vowel = first[0] in "AEFHILMNORSX"
    return "an" if vowel else "a"


def order(lang, items, rng):
    # The caller may replace the reference or give a whole block one heading.
    for item in items:
        if item.get("more") or item.get("block") or item.get("heading"):
            continue
        ref = item["ref"]
        if item.get("packet"):
            item["count_phrase"] = f"ek {ref} ka packet"
        elif item.get("unit_s") == "" and L.parse_qty_hint(lang, item["qty_s"]) == 1:
            word = article(ref, rng) if lang == "en" else rng.choice(ONES[lang])
            item.update(qty_s=word, count_phrase=f"{word} {ref}")
    return _order(lang, items, rng)


def protected_items(lang, items):
    phrases = [it["count_phrase"] for it in items if "count_phrase" in it]
    return phrases + _protect(lang, [it for it in items if "count_phrase" not in it])


@contextmanager
def counts(sampler, *, rate=None):
    pending, share = S.QUOTAS["multiturn"]

    def reply(*args, **kwargs):
        # Preserve v5's explicit units when an earlier turn can supply a competing unit.
        with patch.object(S, "line_intent", _line):
            return pending(*args, **kwargs)

    with v5.quantities(sampler):
        hints = {lang: {**L._HINTS[lang], **dict.fromkeys(forms, 1)} for lang, forms in ONES.items()}
        hints["en"].update(a=1, an=1)
        # The final stage has twice as many fraction draws and fewer eligible lines.
        if rate is None:
            rate = .86 if sampler.fraction_rate == .65 else .75
        line = partial(line_intent, rate=rate)
        # Avoid the collision between the English verb "Set" and the unit SET.
        titles = list(v4.CUES["en"])
        titles[1] = "Final totals"
        with patch.object(L, "_HINTS", hints), patch.object(S, "line_intent", line), \
                patch.dict(v4.CUES, en=tuple(titles)), patch.dict(S.QUOTAS, multiturn=(reply, share)), \
                patch.object(S.R, "order", staticmethod(order)), patch.object(S, "protected_items", protected_items):
            yield


def exclusions():
    return (v4.exclusions() | builder.split_messages(read("dev_v4")) | builder.split_messages(read("dev_v5"))
            | {m for _, messages in v5.external_messages() for m in messages})


def dev_exclusions(banned, train):
    return v5.dev_exclusions(banned, train) | builder.split_messages(read("train_v5"))


def build():
    banned = exclusions()
    train, sampler = [], v5.Sampler()
    for size, seed, tag, curriculum in STAGES:
        with curriculum(), counts(sampler):
            train.extend(builder.gen_rows(size, seed, banned, tag, v2=True)[0])
            print(tag, len(train), flush=True)
    random.Random(STAGES[-1][1]).shuffle(train)
    save("train_v6", train)
    banned = dev_exclusions(banned, train)
    with v4.curriculum(), counts(v5.Sampler()):
        dev = builder.gen_rows(750, DEV_SEED, banned, "sixdev", v2=True)[0]
    save("dev_v6", dev)
    print("Saved", len(train), "train and", len(dev), "dev")


if __name__ == "__main__":
    build()
