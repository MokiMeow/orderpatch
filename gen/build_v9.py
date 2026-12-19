"""Build run 10 exports from a fresh v8 draw and protected contrast families."""
import json
import random
from unittest.mock import patch

from gen import build_v8 as v8, focus_v9
from gen.build_v8 import builder, lists_v8, read, save, v4, v5, v6
from gen.noise_v8 import augment, unpack

STAGES = [(n, seed + 1004, tag.replace("eight", "nine"), *args)
          for n, seed, tag, *args in v8.STAGES]
DEV_SEED = 10037
PAIR_SEED = 11229
NOISE_SEED = 2509


class Sampler(v5.Sampler):
    """Protect the long tail when contrasts displace ordinary quantity draws."""
    finish = False

    def count(self, rng, allow_frac=False):
        if self.finish and rng.random() < .25:
            # Three of each correction amount per historical tag keeps even
            # the largest v4 count (17 for 49) above its proportional floor.
            missing = [n for n in v5.TAIL
                       if self.counts[self.lang][n] + self.drawn[n] < (3 if n in v5.PRIORITY else 1)]
            if missing:
                n = rng.choice(missing)
                self.drawn[n] += 1
                return n
        return super().count(rng, allow_frac)

    def final_stage(self, rows):
        # A unit correction can leave the only spelling next to an unsold
        # measure in the prior turn. Give such values another direct draw.
        for row in rows:
            if row["category"] == "multiturn" and unpack(row)["pending"]["reason"] in (
                    focus_v9.UNKNOWN, focus_v9.MISSING):
                for op in json.loads(row["completion"])["operations"]:
                    if op.get("qty") in v5.TAIL:
                        self.counts[row["lang"]][op["qty"]] -= 1
        self.finish = True


def dev_draw(seed, banned, audit=None):
    # The three samplers share an immutable exclusion set during a dev draw.
    duplicate = builder.duplicate_check(banned)
    with patch.object(builder, "duplicate_check", lambda _: duplicate):
        return v8.draw(750, seed, "ninedev", v4.curriculum, 8, 0, 0, banned, v5.Sampler(), audit,
                       reserve_extra=focus_v9.reserve)


def generate(audit=None, inspect=None):
    banned = v6.exclusions()
    for split in ("dev_v6", "dev_v7", "dev_v8", "pair_dev_v8"):
        banned |= builder.split_messages(read(split))
    clean, sampler = [], Sampler()
    for stage in STAGES:
        if stage == STAGES[-1]:
            sampler.final_stage(clean)
        # Keep the increment marker separate from the next total in Hindi lists.
        with patch.dict(v8.v7.L.JOIN, hi_native=[", ", "\n", "। "]):
            clean.extend(v8.draw(*stage, banned, sampler, audit, reserve_extra=focus_v9.reserve))
        print(stage[2], len(clean), flush=True)
    random.Random(STAGES[-1][1]).shuffle(clean)
    train = augment(clean, NOISE_SEED, banned)
    if inspect:
        inspect(clean, train)
    banned = v6.dev_exclusions(banned, train) | builder.split_messages(clean)
    for version in (6, 7, 8):
        banned |= builder.split_messages(read(f"train_v{version}"))
    dev = dev_draw(DEV_SEED, banned, audit)
    random.Random(DEV_SEED).shuffle(dev)
    pairs = lists_v8.reserve("nineprobe", PAIR_SEED, banned | builder.split_messages(dev), 1000)
    return train, dev, pairs, banned


if __name__ == "__main__":
    train, dev, pairs, _ = generate()
    save("train_v9", train)
    save("dev_v9", dev)
    save("pair_dev_v9", pairs)
