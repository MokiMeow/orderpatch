"""Score explicit OrderBench raw predictions without model inference."""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from release.replay import BENCH, BENCH_SHA256, compare, digest, verify
from release.final_results import LOG, artifact_hashes, logged_scores, render_document, final_tables
from release.weights import write_json

HELDOUT = {"fresh_v0": ("Fresh v0", 300), "external_v0": ("External v0", 95),
           "fresh_v1": ("Fresh v1", 300), "fresh_v2": ("Fresh v2", 300)}
SETS = {BENCH: ("OrderBench-IN v0", 1500), **HELDOUT}
GUARD = "v3.5"
GUARDS = {GUARD: "cbf8141865627ef299a242f4fe1d2144e6a9508f11196a17d2cd74f9f2678505"}
NUMERALS_SHA256 = "d5a4e99881a665c2a1fb596970d4a85fea8c6f8b5670df3c0c43192e6a7802e5"
PROMPT_SHA256 = "5701179c802a822946b9045433529182ee4f815b9292cb507855260b28532eab"


def relative(path):
    return path.resolve().relative_to(ROOT).as_posix()


def prediction_path(path):
    path = ROOT / relative(path)
    name = relative(path).lower()
    if re.search(r"fresh|external|sealed|(^|[^a-z0-9])(ext|v[12])([^a-z0-9]|$)", name):
        raise ValueError("only OrderBench predictions are allowed")
    return path


def metadata(adapter, guard=GUARD):
    if guard != GUARD:
        raise ValueError(f"expected guard {GUARD}")
    verify(ROOT / "orderpatch/safety.py", GUARDS[guard])
    verify(ROOT / "orderpatch/numerals.py", NUMERALS_SHA256)
    verify(ROOT / "orderpatch/prompt.py", PROMPT_SHA256)
    from orderpatch.prompt import PROMPT_VERSION

    if PROMPT_VERSION != "op-prompt-2":
        raise ValueError("unexpected prompt version")
    return dict(model=relative(adapter), kind="lora",
                adapter_sha256=digest(adapter / "adapter_model.safetensors"),
                adapter_config_sha256=digest(adapter / "adapter_config.json"),
                guard=guard, guard_sha256=GUARDS[guard], numerals_sha256=NUMERALS_SHA256,
                prompt_version=PROMPT_VERSION, prompt_sha256=PROMPT_SHA256,
                benchmark_sha256=BENCH_SHA256,
                decoding=dict(strategy="greedy", thinking=False, max_new_tokens=400))


def benchmark():
    path = ROOT / "bench/orderbench_v0.jsonl"
    if path.with_suffix(".sha256").read_text(encoding="utf-8").split()[:1] != [BENCH_SHA256]:
        raise ValueError("frozen OrderBench checksum mismatch")
    verify(path, BENCH_SHA256)
    return path, BENCH_SHA256


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("expected a nonnegative integer count")
    return value


def heldout_scores(path, stamps):
    scores = dict.fromkeys(HELDOUT)
    if path is None:
        return scores
    if path.resolve() == LOG:
        return logged_scores(stamps)
    if path.suffix.lower() != ".json":
        raise ValueError("expected an aggregate JSON file")
    data = json.loads(path.read_text(encoding="utf-8"))
    required = {"adapter_sha256", "adapter_config_sha256", "guard_sha256", "numerals_sha256"}
    if any(key.endswith("_sha256") and key not in stamps for key in data):
        raise ValueError("unrecognized held-out digest")
    for key in required | (data.keys() & stamps.keys()):
        if data.get(key) != stamps[key]:
            raise ValueError(f"held-out {key} does not match the selected release")
    if any(data.get(key) is not None for key in ("fresh_v1", "fresh_v2")):
        raise ValueError("sealed results require the frozen release log")
    for name in HELDOUT:
        if data.get(name) is None:
            continue
        reports = {}
        for key in ("base", "ours", "guarded", "run2"):
            if key == "run2" and key not in data[name]:
                continue
            report = data[name][key]
            counts = {field: count(report[field]) for field in ("invalid", "predicted_apply", "wrong_applied")}
            for field in ("overall", "counterfactual_groups"):
                counts[field] = {k: count(report[field][k]) for k in ("n", "correct")}
            reports[key] = counts
        scores[name] = reports
    return scores


def collect(adapter, paths, heldout=None, guard=GUARD):
    stamps = metadata(adapter, guard)
    paths = {key: prediction_path(path) for key, path in paths.items()}
    sources = {key: dict(path=relative(path), sha256=digest(path)) for key, path in paths.items()}
    reports = compare(benchmark()[0], paths)
    for key, path in paths.items():
        verify(path, sources[key]["sha256"])
    results = dict(stamps, predictions=sources, orderbench_v0=reports)
    results.update(heldout_scores(heldout, stamps))
    if heldout is not None:
        results["aggregate"] = dict(path=relative(heldout), sha256=digest(heldout))
        if heldout.resolve() == LOG:
            results["merge710_artifacts"] = artifact_hashes()
            final_tables(results)  # Refuse unrelated predictions even before packaging.
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--guard", choices=GUARDS, default=GUARD)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--base-pred", type=Path, required=True, help="matched raw base on OrderBench")
    selected = parser.add_mutually_exclusive_group(required=True)
    selected.add_argument("--bench-pred", type=Path, help="raw adapter predictions on OrderBench")
    selected.add_argument("--pending-bench", action="store_true", help="private dry run without adapter scores")
    parser.add_argument("--run2-pred", type=Path, help="optional raw Run 2 comparison on OrderBench")
    parser.add_argument("--heldout", type=Path, help="docs/RESULTS.md for merge 7+10 or a v0 aggregate JSON")
    parser.add_argument("--update-docs", action="store_true", help="refresh the final release tables")
    args = parser.parse_args()
    paths = {"base": args.base_pred}
    if args.bench_pred:
        paths["ours"] = args.bench_pred
    if args.run2_pred:
        paths["run2"] = args.run2_pred
    try:
        if args.update_docs and (not args.heldout or args.heldout.resolve() != LOG):
            parser.error("--update-docs requires --heldout docs/RESULTS.md")
        results = collect(args.adapter, paths, args.heldout, args.guard)
        if args.update_docs:
            for name in ("MODEL_CARD.md", "README.md"):
                render_document(ROOT / "release" / name, results, update=True)
        write_json(args.results, results)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
