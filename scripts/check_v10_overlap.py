"""Counts-only check. Never expose test records, text, IDs or hashes."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(message):
    return hashlib.sha256(message.encode("utf-8")).digest()


def prefix(uid):
    return uid.partition("-")[0]


def test_index(stream):
    hashes, prefixes = set(), set()
    count = 0
    for line in stream:
        row = json.loads(line)
        hashes.add(digest(row["input"]["message"]))
        prefixes.add(prefix(row["id"]))
        count += 1
    return count, hashes, prefixes


def counts(stream, hashes, prefixes):
    total = added = messages = ids = 0
    for line in stream:
        row = json.loads(line)
        msg = json.loads(row["prompt"].rsplit("\n", 1)[1])["message"]
        total += 1
        added += row["id"].startswith("dhai:")
        messages += digest(msg) in hashes
        ids += prefix(row["id"]) in prefixes
    return total, added, messages, ids


def main():
    with (ROOT / "bench/orderbench_open_v1_test.jsonl").open(encoding="utf-8") as stream:
        n, hashes, prefixes = test_index(stream)
    print("test rows", n, "distinct messages", len(hashes), "prefixes", len(prefixes))
    failed = not n
    for split in ("train", "dev"):
        with (ROOT / f"data/{split}_v10.jsonl").open(encoding="utf-8") as stream:
            total, added, messages, ids = counts(stream, hashes, prefixes)
        print(split, "rows", total, "added", added, "message matches", messages, "prefix matches", ids)
        failed |= bool(messages or ids or not added)
    return int(failed)


if __name__ == "__main__":
    try:
        status = main()
    except Exception:
        # A decoding or parsing exception could include an excerpt.
        raise SystemExit(2) from None
    raise SystemExit(status)
