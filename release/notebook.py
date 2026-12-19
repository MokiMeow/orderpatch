"""Build a small, clean Kaggle notebook with no saved outputs."""


def notebook(kind, scores_sha256):
    cells = []

    def cell(source, typ="code"):
        item = {"cell_type": typ, "metadata": {}, "id": f"step-{len(cells)}",
                "source": source.strip().splitlines(keepends=True)}
        if typ == "code":
            item.update(execution_count=None, outputs=[])
        cells.append(item)

    cell("""# Replay OrderBench-IN v0

Run all cells on CPU with internet off. Only the attached OrderBench-IN dataset
and Python 3.11+ are needed. We rescore saved replies on 1,500 synthetic cases.
The guard can hold risky edits. Wrong applies count valid edits that produce
the wrong draft. Each group needs all five shops correct. No private cases
or fresh predictions are included.""", "markdown")
    cell(f"""
import json
import sys
from pathlib import Path

inputs = Path("/kaggle/input")
bench, = inputs.rglob("orderbench_v0.jsonl")
data = bench.parent
tools = bench.parent / "orderbench_tools.zip"
if not tools.exists():  # Some dataset mounts expand uploaded archives.
    scorer, = data.rglob("scripts/score.py")
    tools = scorer.parents[1]
sys.path.insert(0, str(tools))
from scripts.replay import compare, verify
from scripts.score import read_records, score, print_report

reference = data / "orderbench_scores.json"
verify(reference, "{scores_sha256}")
expected = json.loads(reference.read_text(encoding="utf-8"))
paths = {{}}
for name, checksum in expected["predictions"].items():
    paths[name] = data / f"orderbench_{{name}}.jsonl"
    verify(paths[name], checksum)
""")
    cell("""
reports = compare(bench, paths)
if reports != expected["scores"]:
    raise ValueError("Replay disagrees with the saved OrderBench results")
print("System        Exact      Groups    Invalid   Wrong/all    Wrong/valid edits")
for name, row in reports.items():
    total, groups = row["overall"], row["counterfactual_groups"]
    wrong = row["wrong_applied"]
    print(f"{name:13} {total['correct']:4}/{total['n']}  {groups['correct']:2}/{groups['n']}"
          f"      {row['invalid']:4}      {wrong:3}/{total['n']}      {wrong:3}/{row['predicted_apply']}")
Path("orderbench_replayed.json").write_text(
    json.dumps(reports, indent=2) + "\\n", encoding="utf-8", newline="")
print("All counts, splits and language scores match.")
""")
    cell(f"""## Optional GPU run on 50 cases

Attach the OrderPatch-4B Transformers {kind} model, enable GPU and internet,
then install dependencies in a separate cell if needed.

```python
%pip install -q transformers==5.27.1 peft==0.22.0 accelerate==1.16.0 safetensors==0.8.0
```

Restart the kernel after installation. Set RUN_GPU below to True and rerun.
LoRA needs the public Qwen/Qwen3.5-4B base. The sample has two complete groups
and eight cases from each other split. It measures raw generation only.
The CPU comparison above always uses the full saved predictions.""", "markdown")
    cell("""
rows = read_records(bench)
groups = sorted({r["group"] for r in rows.values() if r.get("group")})[:2]
sample = {k: r for k, r in rows.items() if r.get("group") in groups}
for split in sorted({r["split"] for r in rows.values()} - {"counterfactual"}):
    sample.update([(k, r) for k, r in rows.items() if r["split"] == split][:8])
assert len(sample) == 50
""")
    cell("""
RUN_GPU = False
if RUN_GPU:
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("Enable a GPU accelerator before generation.")
    inference_file, = inputs.rglob("inference.py")
    folder = inference_file.parent
    sys.path.insert(0, str(folder))
    from inference import Backend, load_model
    from orderpatch.prompt import messages

    backend = Backend(*load_model(folder, offline=False))
    predictions = {}
    with open("sample_predictions.jsonl", "w", encoding="utf-8", newline="") as stream:
        for key, row in sample.items():
            raw = backend.complete(messages(row["input"]))
            predictions[key] = raw
            print(json.dumps({"id": key, "raw": raw}, ensure_ascii=False), file=stream)
    print_report(score(sample, predictions))
""")
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": {
        "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}}, "cells": cells}
