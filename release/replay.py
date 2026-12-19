"""Recompute the bundled OrderBench rows offline with Python 3.11+."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

BENCH = "orderbench_v0"
BENCH_SHA256 = "f846838a32b33ead263876c24b13796cfa73a1296f76e10d765cea77600a32ca"
RULES_SHA256 = "c57f246567f9ff14de06edd2ad12ed90974a856c32bb1b0532a683f6466b2666"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path, expected):
    if digest(path) != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}")


def metrics(cases, preds):
    from orderpatch.core import score_one
    from scripts.score import score

    report = score(cases, preds)
    for split in report["by_split"].values():
        split["wrong_applied"] = 0
    for key, case in cases.items():
        if score_one(case, preds[key])["wrong_applied"]:
            report["by_split"][case["split"]]["wrong_applied"] += 1
    return {key: report[key] for key in ("overall", "counterfactual_groups", "invalid",
                                        "predicted_apply", "wrong_applied", "by_split", "by_language")}


def paired(cases, system, path):
    from scripts.score import read_records

    rows = read_records(path)
    if cases.keys() != rows.keys() or any(row.keys() != {"id", "raw"} or
                                           not isinstance(row["raw"], str) for row in rows.values()):
        raise ValueError(f"need complete paired id/raw predictions for {system}")
    return {key: row["raw"] for key, row in rows.items()}


def compare(bench, paths, *, rules=None):
    from orderpatch import core, safety
    from scripts.score import read_records

    verify(bench, BENCH_SHA256)
    cases = read_records(bench)
    if len(cases) != 1500 or "base" not in paths or paths.keys() - {"base", "ours", "run2"}:
        raise ValueError("expected 1500 OrderBench cases and explicit raw prediction paths")
    reports = {}
    if rules is not None:
        from baselines.lenient import fix

        verify(rules, RULES_SHA256)
        reports["rules"] = metrics(cases, paired(cases, "rules", rules))
    for system, path in paths.items():
        raw = paired(cases, system, path)
        reports[system] = metrics(cases, raw)
        if system == "base" and rules is not None:
            reports["repaired"] = metrics(cases, {k: fix(text) for k, text in raw.items()})
        if system == "run2" or "ours" not in paths:
            continue
        guarded = raw.copy()
        for key, text in raw.items():
            try:
                answer = core.parse_json(text)
                checked = safety.postcheck(cases[key]["input"], answer)
            except core.InvalidOutput:
                continue
            if checked != answer:
                guarded[key] = json.dumps(checked, ensure_ascii=False)
        reports["guarded" if system == "ours" else "base_guarded"] = metrics(cases, guarded)
    return reports


def table(reports):
    lines = ["| System | Exact / 1500 | Groups / 80 | Invalid | Wrong / valid edits |",
             "|---|---:|---:|---:|---:|"]
    for key, label in (("rules", "Rules"), ("base", "Base strict"), ("repaired", "Base repaired"),
                       ("ours", "7+10 raw"), ("guarded", "7+10 guarded")):
        row = reports[key]
        lines.append(f"| {label} | {row['overall']['correct']} | {row['counterfactual_groups']['correct']} "
                     f"| {row['invalid']} | {row['wrong_applied']}/{row['predicted_apply']} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", action="store_true", help="include rules and format-repaired base")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    hf, data = root / "hf", root / "hf_bench"
    for key, path in (("guard", "orderpatch/safety.py"), ("numerals", "orderpatch/numerals.py"),
                      ("prompt", "orderpatch/prompt.py"), ("packaged_adapter", "adapter_model.safetensors")):
        if manifest[key + "_sha256"] != manifest["files"]["hf/" + path]:
            raise ValueError(f"{key} digest disagrees with file list")
    if manifest["benchmark_sha256"] != BENCH_SHA256 or manifest["datasets"][BENCH] != BENCH_SHA256:
        raise ValueError("benchmark digest mismatch")
    for name, checksum in manifest["files"].items():
        verify(root / name, checksum)
    # Use the model runtime and the standalone dataset scorer.
    sys.path[:0] = [str(hf), str(data)]
    paths = {key: root / "predictions" / f"{key}.jsonl" for key in manifest["prediction_sha256"]}
    for key, path in paths.items():
        verify(path, manifest["prediction_sha256"][key])
    rules = root / "predictions/rules.jsonl" if args.compare else None
    if rules and "predictions/rules.jsonl" not in manifest["files"]:
        parser.error("comparison requires the final evidence package")
    reports = compare(data / "bench" / f"{BENCH}.jsonl", paths, rules=rules)
    if {k: v for k, v in reports.items() if k not in ("rules", "repaired")} != manifest["scores"][BENCH]:
        raise ValueError("OrderBench replay disagrees with the release scores")
    if args.compare:
        output = table(reports)
        if output not in (hf / "evidence/README.md").read_text(encoding="utf-8"):
            raise ValueError("stale comparison in evidence guide")
        print(output)
    else:
        print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
