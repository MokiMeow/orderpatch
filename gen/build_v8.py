"""Seeded v7 redraw with reserved list/pair quotas and train-only message edits."""
import random
from unittest.mock import patch

from gen import build_v7 as v7, lists_v8
from gen.build_v7 import builder, read, save, v4, v5, v6

STAGES = [(n, seed + 1002, tag.replace("seven", "eight"), curriculum, sets, pairs, lists)
          for (n, seed, tag, curriculum, sets), pairs, lists in
          zip(v7.STAGES, (144, 48, 72), (376, 128, 160))]
DEV_SEED = 9025
NOISE_SEED = 2508
PAIR_SEED = 10225


def draw(n, seed, tag, curriculum, count, pairs, lists, banned, sampler, audit=None, *,
         reserve_extra=None):
    def pending(shop, rng, lang):
        turn = original(shop, rng, lang)
        if turn:
            state, msg, out = turn
            # Isolate a unit answer from a following instruction. "Set" can be a verb.
            if (msg.startswith(("set aur ", "set and ", "set mattu ", "set apram "))
                    and shop["unit_aliases"].get("sets") == "SET"
                    and state["pending"]["reason"] in (v7.UNKNOWN, v7.MISSING)):
                return state, "sets, " + msg[4:], out
        return turn

    dev = tag.endswith("dev")
    with curriculum(), v6.counts(sampler, rate=.93 if dev else None), \
            v7.reserve(n, count, seed, tag, banned) as reserved:
        # v7.reserve exposes the partially debited plan to the ordinary sampler.
        plan = builder.Plan(n - len(reserved))
        if pairs or lists:
            reserved.extend(lists_v8.reserve(tag, seed + 20000, banned, pairs, lists, plan))
        if reserve_extra:
            reserved.extend(reserve_extra(plan, tag, seed, banned))
        if dev:
            sampler.weights[1.25] = 1.2
        args = n - len(reserved), seed, banned, tag
        original, share = v7.S.QUOTAS["multiturn"]
        with patch.dict(v7.S.QUOTAS, multiturn=(pending, share)):
            ordinary = builder.gen_rows(*args, v2=True)[0] if audit is None else audit(*args)
        return ordinary + reserved


def dev_draw(seed, banned, audit=None):
    return draw(750, seed, "eightdev", v4.curriculum, 8, 0, 0, banned, v5.Sampler(), audit)


def clean(audit=None):
    banned = v6.exclusions()
    for version in (6, 7):
        banned |= builder.split_messages(read(f"dev_v{version}"))
    train, sampler = [], v5.Sampler()
    for stage in STAGES:
        train.extend(draw(*stage, banned, sampler, audit))
        print(stage[2], len(train), flush=True)
    random.Random(STAGES[-1][1]).shuffle(train)
    return train, banned


def generate(audit=None, inspect=None):
    from gen.noise_v8 import augment

    clean_rows, banned = clean(audit)
    train = augment(clean_rows, NOISE_SEED, banned)
    if inspect:
        inspect(clean_rows, train)
    banned = v6.dev_exclusions(banned, train) | builder.split_messages(clean_rows)
    for version in (6, 7):
        banned |= builder.split_messages(read(f"train_v{version}"))
    dev = dev_draw(DEV_SEED, banned, audit)
    random.Random(DEV_SEED).shuffle(dev)
    pairs = lists_v8.reserve("eightprobe", PAIR_SEED, banned | builder.split_messages(dev), 1000)
    return train, dev, pairs, banned


if __name__ == "__main__":
    train, dev, pairs, _ = generate()
    save("train_v8", train)
    save("dev_v8", dev)
    save("pair_dev_v8", pairs)
