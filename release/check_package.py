"""Audit a complete private build using only approved inputs and aggregate results."""
import argparse
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from release.final_results import PREDICTIONS, WEIGHTS, artifact_hashes
from release.prepare_evidence import five_shops, sample
from release.replay import BENCH_SHA256, RULES_SHA256, digest, verify

RESTRICTED = re.compile(
    r"(?i)\b(?:FW|FV|FR|FX|EXT|EX|FRESH|EXTERNAL)[_-]?\d{3,}\b|"
    r"(?:fresh|external|sealed|orderpatch_fresh3|(?:^|[/_])ext)[\w./-]*\.jsonl\b"
)


def audit(root, public=False):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    files = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    if set(files) != set(manifest["files"]) | {"manifest.json"} or manifest["private"] == public:
        raise ValueError("unexpected files or public package")
    if (manifest["adapter_sha256"] != WEIGHTS or manifest["prediction_sha256"] != PREDICTIONS
            or manifest["datasets"] != {"orderbench_v0": BENCH_SHA256}):
        raise ValueError("unexpected model or predictions")

    # Pin the reviewed synthetic assets independently of the build's own inventory.
    recording = artifact_hashes()["demo_recording_sha256"]
    if recording == "TBD":
        recording = "51fd043e383bf5c10ccd72f52d320bab71090afc63185baa439ba4b36e295f18"  # merge 7+9
    approved = {"hf_bench/bench/orderbench_v0.jsonl": BENCH_SHA256,
                "kaggle_dataset/orderbench_v0.jsonl": BENCH_SHA256,
                "hf/demo/recorded.jsonl": recording,
                "hf/demo/messages.jsonl": "97a07f8c5299ce77c5a39d70bf82cd95efeef411aae3212ba7d9bdde87c7f31d",
                "hf/demo/fixture.jsonl": "9e7026fce7519299f0afbdaa8ed9f65fba5f207572caee7d6cfcfa39e52fd00f",
                "hf/evidence/study_replies.jsonl": "4d78b903fc72c8c6dd69cc0ee28d4305ce51c205ed07086e92956411d4c0036f",
                "predictions/rules.jsonl": RULES_SHA256}
    for name in ("orderbench_open_v1.jsonl", "orderbench_open_v1_dev.jsonl", "orderbench_open_v1_test.jsonl"):
        sha = digest(ROOT / "bench" / name)
        approved[f"hf_bench/bench/{name}"] = sha
        approved[f"kaggle_dataset/{name}"] = sha
    for system, sha in PREDICTIONS.items():
        approved[f"predictions/{system}.jsonl"] = sha
        approved[f"kaggle_dataset/orderbench_{system}.jsonl"] = sha
    training = "hf/evidence/sample_v9.jsonl"
    if {k for k in files if k.lower().endswith(".jsonl")} != set(approved) | {training}:
        raise ValueError("unexpected dataset inventory")
    for name, sha in approved.items():
        verify(files[name], sha)
    if files[training].read_bytes() != sample().encode("utf-8"):
        raise ValueError("training sample differs from the synthetic v9 draw")
    if json.loads(files["hf/evidence/five_shops.json"].read_text(encoding="utf-8")) != five_shops():
        raise ValueError("five-shop evidence differs from OrderBench")

    archives = {"kaggle_dataset/orderbench_tools.zip": "hf_bench/", "kaggle_model/orderpatch.zip": "hf/"}
    if {k for k in files if k.endswith(".zip")} != set(archives):
        raise ValueError("unexpected archive inventory")
    members = 0
    for name, path in files.items():
        if path.is_symlink() or RESTRICTED.search(name):
            raise ValueError(f"unexpected path in package: {name}")
        if name != "manifest.json":
            verify(path, manifest["files"][name])
        if name.endswith(".zip"):
            with ZipFile(path) as archive:
                seen = set()
                for entry in archive.infolist():
                    origin = archives[name] + entry.filename
                    if origin in seen or origin not in files or archive.read(entry) != files[origin].read_bytes():
                        raise ValueError(f"unexpected ZIP member in {name}")
                    seen.add(origin)
                members += len(seen)
            continue
        if name.endswith(".png"):
            verify(path, digest(ROOT / "docs/evidence" / path.name))
            continue
        if name.endswith(".safetensors"):
            with path.open("rb") as stream:
                text = stream.read(int.from_bytes(stream.read(8), "little")).decode("utf-8")
        else:
            text = path.read_text(encoding="utf-8")
        if RESTRICTED.search(text) or "\u2014" in text:
            raise ValueError(f"restricted marker or punctuation in {name}")
    print(f"Verified {len(files)} files, {members} ZIP members and {len(approved) + 1} JSONL sources.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--public", action="store_true")
    args = parser.parse_args()
    audit(args.root, args.public)
