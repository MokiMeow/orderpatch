"""Offline Task 22 replay on saved gold rows and OrderBench v0 run 5."""
from orderpatch import safety_v31 as safety, safety_v3
from scripts.check_safety_v3 import benchmark, gold_replay


if __name__ == "__main__":
    losses = 0
    for split in ("dev_v3", "dev_v4", "dev_v5", "dev_v6", "train_v6"):
        gold_replay(split, safety_v3)
        losses += gold_replay(split, safety)
    benchmark(5, (("v3", safety_v3), ("v3.1", safety)))
    if losses:
        raise SystemExit("v3.1 held a correct apply")
