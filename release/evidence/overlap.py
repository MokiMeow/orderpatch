"""Replay normalized SHA-256 overlap on the sample or on local v9 splits."""
import argparse
from hashlib import file_digest, sha256
from itertools import combinations
import json
from pathlib import Path
import unicodedata

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BENCH = ROOT / ("hf_bench/bench" if HERE.parent.name == "hf" else "bench") / "orderbench_v0.jsonl"
PINS = {
    "orderbench_v0": "f846838a32b33ead263876c24b13796cfa73a1296f76e10d765cea77600a32ca",
    "train_v9": "c8637220db9d57da3c93e99c4b57e7368db38fd3c92b5815c20e03fab906f720",
    "dev_v9": "1ca4bfe27a86b2f9f822a9965577f59c6f9cbd25f90c35208c8c5dc76d80dab4",
    "pair_dev_v9": "24695895ba43b5ea507698f3a676dfdc67ef1d8db55d0fea1c892b34a34bc272",
}


def fingerprint(message):
    text = unicodedata.normalize("NFKC", message).casefold()
    words = "".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " " for c in text)
    return sha256(" ".join(words.split()).encode("utf-8")).digest()


def scan(path):
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    if digest != PINS.get(path.stem, digest):
        raise ValueError(f"unexpected digest for {path.name}")
    ids, hashes = set(), set()
    with path.open(encoding="utf-8", newline="") as stream:
        for row in map(json.loads, stream):
            if row["id"] in ids:
                raise ValueError("duplicate ID")
            ids.add(row["id"])
            request = row["input"] if "input" in row else json.loads(row["prompt"].split("INPUT:\n", 1)[1])
            hashes.add(fingerprint(request["message"]))
            pending = request["pending"]
            if pending:
                hashes.add(fingerprint(pending["message"] if "message" in pending else pending["question"]))
    return hashes, dict(rows=len(ids), distinct_messages=len(hashes), sha256=digest)


def audit(full=False, bench=BENCH):
    paths = [bench, HERE / "sample_v9.jsonl"]
    if full:
        paths.extend(ROOT / "data" / f"{key}.jsonl" for key in ("train_v9", "dev_v9", "pair_dev_v9"))
    hashes, sources, matches = {}, {}, {}
    for path in paths:
        hashes[path.stem], sources[path.stem] = scan(path)
    for a, b in combinations(hashes, 2):
        if (a, b) == ("sample_v9", "train_v9"):
            if not hashes[a] <= hashes[b]:
                raise ValueError("sample contains unknown messages")
            continue
        matches[f"{a} vs {b}"] = len(hashes[a] & hashes[b])
    if any(matches.values()) or sources["sample_v9"]["rows"] != 500:
        raise ValueError(f"unexpected sample size or overlap {matches}")
    return dict(sources=sources, normalized_exact_matches=matches)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="also read local train, dev and pair dev v9")
    args = parser.parse_args()
    report = audit(args.full)
    expected = json.loads((HERE / "overlap.json").read_text(encoding="utf-8"))
    if any(expected[k].get(name) != value for k, items in report.items() for name, value in items.items()):
        raise SystemExit("overlap output changed")
    print(json.dumps(report, indent=2))
