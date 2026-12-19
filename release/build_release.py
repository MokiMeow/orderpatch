"""Build offline Hugging Face and Kaggle packages. Never uploads or publishes."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("HF_HOME", str(ROOT / ".cache" / "hf"))

from orderpatch.prompt import PROMPT_VERSION
from release.collect_results import (BENCH, GUARD, GUARDS, HELDOUT, SETS, benchmark,
                                     digest, heldout_scores, metadata, prediction_path, relative, verify)
from release.notebook import notebook
from release.final_results import LOG, artifact_hashes, render_document
from release.weights import BASE, package_weights, write_json

OWNER = "mohithdwd"
MODEL = "orderpatch-4b"
DATA = "orderbench-in"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
LICENCE = "apache-2.0"


def check_licence(public):
    if public and (not LICENCE.strip() or "TBD" in LICENCE.upper()):
        raise ValueError("LICENCE_TBD: Adaption Free-plan export rights are unresolved")


def write(path, text):
    path.write_text(text, encoding="utf-8", newline="")


def copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def fraction(a, b):
    if type(a) is not int or type(b) is not int or not 0 <= a <= b:
        raise ValueError(f"invalid count {a}/{b}")
    return f"{a}/{b} ({a / b:.2%})" if b else "n/a"


def tables(results):
    if any(results[key] is not None for key in ("fresh_v1", "fresh_v2")):
        raise ValueError("sealed results require the frozen release log")
    rows = ["| Test set | System | Exact | Groups | Invalid | Valid applies | Wrong / all | Wrong / applies |",
            "|---|---|---:|---:|---:|---:|---:|---:|"]
    effects = []
    for name, (label, n) in SETS.items():
        pair = results[name]
        if name in ("fresh_v1", "fresh_v2"):
            rows.append(f"| {label} | pending | sealed ({n}) | | | | | |")
            continue
        systems = [("base", "Qwen3.5-4B matched base (raw)")]
        if pair and "run2" in pair:
            systems.append(("run2", "Run 2 (raw)"))
        systems.extend([("ours", "OrderPatch (raw)"), ("guarded", f"OrderPatch (guarded, guard {GUARD})")])
        adapter_pending = name == BENCH and pair is not None and not {"ours", "guarded"}.intersection(pair)
        group_count = pair["base"]["counterfactual_groups"]["n"] if pair else 0
        for key, system in systems:
            if pair is None or (adapter_pending and key in ("ours", "guarded")):
                rows.append(f"| {label} | {system} | pending ({n} cases) | | | | | |")
                continue
            report = pair[key]
            overall, groups = report["overall"], report["counterfactual_groups"]
            invalid, applied, wrong = report["invalid"], report["predicted_apply"], report["wrong_applied"]
            if (not 0 <= group_count <= n or overall["n"] != n or groups["n"] != group_count or invalid + applied > n
                    or overall["correct"] + invalid + wrong > n or applied - wrong > overall["correct"]):
                raise ValueError(f"inconsistent {name} {key} results")
            values = [label, system, fraction(overall["correct"], n), fraction(groups["correct"], group_count),
                      fraction(invalid, n), fraction(applied, n), fraction(wrong, n), fraction(wrong, applied)]
            rows.append("| " + " | ".join(values) + " |")
        if not pair or "ours" not in pair:
            continue
        raw, checked = pair["ours"], pair["guarded"]
        before, after = raw["overall"]["correct"], checked["overall"]["correct"]
        exact = f"stayed at {after}" if before == after else f"went from {before} to {after}"
        effects.append(f"On {label}, wrong applies went from {raw['wrong_applied']} "
                       f"to {checked['wrong_applied']}. Exact matches {exact} out of {n}.")
    return "\n".join(rows), "\n".join(effects)


def model_card(kind, stats, table, effects, failure, model):
    adapter = kind == "lora"
    fields = {"LIBRARY": "peft" if adapter else "transformers", "LICENCE": LICENCE,
              "FAILURE": failure, "MODEL": model, "GUARD": GUARD,
              "KIND": "lora" if adapter else "fine-tuned",
              "FORMAT": "a LoRA adapter for Qwen3.5-4B" if adapter else "a full Qwen3.5-4B text checkpoint",
              "PROMPT": PROMPT_VERSION, "RESULTS": table, "TRADEOFF": effects,
              "BASE_INSTRUCTION": ("Cache Qwen/Qwen3.5-4B first or pass its local path as "
                                   "`base` to `load_model`.") if adapter else "The tokenizer is included.",
              "MATCHED": f"{stats['matched']}/{stats['expected']}", "PEFT": " with PEFT" if adapter else ""}
    text = (HERE / "preview.md").read_text(encoding="utf-8")
    for key, value in fields.items():
        text = text.replace("@" + key + "@", value)
    return text


def dataset_card(included):
    configs = "\n".join(f"- config_name: {key}\n  data_files:\n  - split: test\n    path: bench/{key}.jsonl"
                        for key in included)
    list_rows = "\n".join(f"| {SETS[key][0]} | {SETS[key][1]} | [JSONL](bench/{key}.jsonl) |"
                          for key in included)
    return f"""---
license: cc-by-4.0
language: [en, hi, kn, ta, te, mr]
tags: [benchmark, synthetic, structured-output, india]
configs:
{configs}
---

# OrderBench-IN

Each synthetic turn pairs a customer message and shop catalogue with a gold draft edit,
clarification or rejection. The original benchmark includes unseen shops, industries
and languages, noisy transcripts, follow-up turns and the same message at different shops.
The original unseen-language split contains Telugu and Marathi. Training data
v9 includes both, so the split is no longer unseen for run 10 or merge 7+10.
The separately evaluated sets are excluded from this package.

| Set | Cases | Availability |
|---|---:|---|
{list_rows}

Read each line as JSON. Give the model only `input`. Keep `id` for joining, and
`output`, split and group labels for scoring. See [the schema](SCHEMA.md).
Store one prediction per line, for example `{{"id":"OB0001","raw":"{{}}"}}`.
Keep the original response string even when it is invalid.

Run with Python 3.11 or later from this directory. The scorer needs only the standard library.

```sh
python scripts/score.py --bench bench/orderbench_v0.jsonl --self-test
python scripts/score.py --bench bench/orderbench_v0.jsonl --pred predictions.jsonl --report scores.json
```

Self-test checks the gold answers. It does not run a model. Exact match checks the final
order in base units, the clarification reason and candidate set, or the rejection.
All members of a counterfactual group must pass. Missing or invalid answers score zero.
Wrong applies count executable changes that disagree with gold.

Names and wording are synthetic. Noise is simulated. Review of flagged examples is
pending. The tests supply the catalogue and do not measure retrieval or live operations.

Credit "OrderBench-IN, OrderPatch project" and indicate changes under [CC BY 4.0]({LICENSE}).
The licence covers the dataset. Model rights are separate.

## Open split: orders written by other authors

`orderbench_open_v1.jsonl` (441 cases, with `_dev` and `_test` halves) converts openly licensed orders
from other authors: dhai (Apache-2.0), adityak2375 kirana-orders-code-mixed (MIT) and KiranaVaani (MIT),
with real product names and pack sizes from Open Food Facts (ODbL). Each row keeps its `source`,
`license` and `catalogue_source`. These rows stay under their source licences, not CC BY 4.0.
They are other people's generated orders, not shop traffic. See `OPEN_SPLIT.md`.
"""


def zip_tools(folder, dest, prefixes):
    # Kaggle's CLI skips directories by default. Keep tools in one flat upload.
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as archive:
        for prefix in prefixes:
            for path in sorted((folder / prefix).rglob("*")):
                if path.is_file():
                    # Staging timestamps vary on every build. Use the ZIP epoch
                    # and fixed file attributes so identical inputs hash alike.
                    entry = ZipInfo(path.relative_to(folder).as_posix())
                    entry.create_system = 3
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED)


def package_data(hf, kaggle):
    path, checksum = benchmark()
    included = {BENCH: checksum}
    for folder in (hf / "bench", kaggle):
        copy(path, folder / path.name)
        write(folder / (BENCH + ".sha256"), f"{checksum}  {path.name}\n")
        # Open split: other authors' openly licensed orders (see OPEN_SPLIT.md).
        for name in ("orderbench_open_v1.jsonl", "orderbench_open_v1.jsonl.sha256",
                     "orderbench_open_v1_dev.jsonl", "orderbench_open_v1_test.jsonl", "OPEN_SPLIT.md"):
            copy(ROOT / "bench" / name, folder / name)
    for name in ("scripts/__init__.py", "scripts/score.py", "orderpatch/__init__.py", "orderpatch/core.py",
                 "orderpatch/validate.py", "orderpatch/prompt.py", "orderpatch/retrieve.py",
                 "orderpatch/safety.py", "orderpatch/intent.py", "orderpatch/uqc.py",
                 "orderpatch/numerals.py", "orderpatch/numerals_v2.py", "orderpatch/numerals_v1.py"):
        copy(ROOT / name, hf / name)
    copy(HERE / "replay.py", hf / "scripts/replay.py")
    zip_tools(hf, kaggle / "orderbench_tools.zip", ["scripts", "orderpatch"])
    card = dataset_card(included)
    write(hf / "README.md", card)
    body = card.split("---\n", 2)[-1].replace("bench/", "")
    body = body.replace("Run with Python", "Unzip `orderbench_tools.zip` here. Run with Python")
    write(kaggle / "README.md", body)
    for folder in (hf, kaggle):
        copy(ROOT / "docs/SCHEMA.md", folder / "SCHEMA.md")
        write(folder / "LICENSE.md", f"OrderBench-IN, OrderPatch project. [CC BY 4.0]({LICENSE}). "
              "Credit the project, link the licence and indicate changes. Applies to dataset files.\n")
    return included


def package_replay(stage, results):
    data = stage / "kaggle_dataset"
    hashes = {}
    for key, source in results["predictions"].items():
        dest = data / f"orderbench_{key}.jsonl"
        copy(stage / "predictions" / f"{key}.jsonl", dest)
        hashes[key] = source["sha256"]
    write_json(data / "orderbench_scores.json", dict(predictions=hashes, scores=results[BENCH]))
    guide = data / "README.md"
    write(guide, guide.read_text(encoding="utf-8") + """
## CPU replay

The companion notebook reads the saved OrderBench responses listed in
`orderbench_scores.json`. Each prediction file contains only IDs and raw replies.
Run all cells with internet and GPU off to verify the hashes and recompute the
scores. Leave the tool archive in place or extract it here. The benchmark is
`orderbench_v0.jsonl`. Only that file contains test cases.
""")


def kaggle_metadata(out, kind, card, public):
    check_licence(public)
    private = not public
    model, data, nb = (out / name for name in ("kaggle_model", "kaggle_dataset", "kaggle_notebook"))
    description = card.split("---\n", 2)[-1].replace("[prompt](orderpatch/prompt.py)", "prompt")
    description = "Unzip `orderpatch.zip` in the model directory before running the examples.\n" + description
    write(model / "README.md", description)
    write_json(model / "model-metadata.json", dict(ownerSlug=OWNER, slug=MODEL, title="OrderPatch-4B",
               isPrivate=private, description=description))
    write_json(model / "model-instance-metadata.json", dict(ownerSlug=OWNER, modelSlug=MODEL, instanceSlug=kind,
               framework="Transformers", overview="OrderPatch-4B for multilingual order drafts",
               usage=description, licenseName="Apache 2.0", fineTunable=True, trainingData=[],
               modelInstanceType="ExternalVariant", externalBaseModelUrl=f"https://huggingface.co/{BASE}"))
    write_json(data / "dataset-metadata.json", dict(title="OrderBench-IN", id=f"{OWNER}/{DATA}",
               licenses=[{"name": "CC-BY-4.0"}], isPrivate=private,
               description=(data / "README.md").read_text(encoding="utf-8")))
    write_json(nb / "kernel-metadata.json", dict(id=f"{OWNER}/orderpatch-replay", title="OrderPatch replay",
               code_file="orderpatch.ipynb", language="python", kernel_type="notebook", is_private=private,
               enable_gpu=False, enable_internet=False, dataset_sources=[f"{OWNER}/{DATA}"],
               model_sources=[], competition_sources=[], kernel_sources=[]))
    write_json(nb / "orderpatch.ipynb", notebook(kind, digest(data / "orderbench_scores.json")))


def package_evidence(stage):
    # Explicit paths keep unrelated working files out of both model packages.
    from release.replay import RULES_SHA256

    rules = stage / "predictions/rules.jsonl"
    copy(ROOT / "runs/rules_preds.jsonl", rules)
    verify(rules, RULES_SHA256)
    copy(ROOT / "baselines/lenient.py", stage / "hf_bench/baselines/lenient.py")
    evidence = stage / "hf/evidence"
    for name in ("README.md", "sample_v9.jsonl", "overlap.py", "overlap.json", "five_shops.json",
                 "request.json", "reply.json", "question.json", "study.py", "study_replies.jsonl",
                 "study_results.json", "BLIND_REVIEW.md"):
        copy(HERE / "evidence" / name, evidence / name)
    platform = (ROOT / "docs/PLATFORM_EVIDENCE.md").read_text(encoding="utf-8")
    write(evidence / "PLATFORM_EVIDENCE.md", platform.replace("](evidence/", "](charts/"))
    for name in ("visualize_decisions_by_industry_v4.png", "visualize_quantities_v4.png"):
        copy(ROOT / "docs/evidence" / name, evidence / "charts" / name)


def package_runtime(hf, km, *, recorded=False):
    for folder in ("orderpatch", "server"):
        for path in (ROOT / folder).rglob("*.py"):
            if not path.name.startswith("safety_v"):
                copy(path, hf / path.relative_to(ROOT))
    copy(ROOT / "server/requirements.txt", hf / "server/requirements.txt")
    for name in ("catalogue.csv", "reply.json"):
        copy(ROOT / "examples" / name, hf / "examples" / name)
    for name in ("catalogue.csv", "messages.jsonl", "fixture.jsonl", "generate_recording_placeholder.py"):
        copy(ROOT / "demo" / name, hf / "demo" / name)
    if recorded:
        for name in ("recorded.jsonl", "TRANSCRIPT.txt", "README.md"):
            copy(ROOT / "demo" / name, hf / "demo" / name)
    prefixes = ["orderpatch", "server", "examples", "demo"]
    if (hf / "evidence").is_dir():
        prefixes.append("evidence")
    zip_tools(hf, km / "orderpatch.zip", prefixes)


def check_imports(package):
    # -I excludes the caller's directory, user site and PYTHONPATH. Preload
    # FastAPI, then allow project imports only from the directory or zip.
    program = """
import sys, sysconfig
from pathlib import Path
import fastapi, starlette.concurrency
package = Path(sys.argv[1]).resolve()
stdlib = Path(sysconfig.get_path("stdlib")).resolve()
sys.path[:] = [str(package), str(stdlib), str(stdlib.parent / "DLLs"), str(stdlib / "lib-dynload")]
from orderpatch import core, safety, adapters, retrieve, __main__
from orderpatch.adapters import catalogue, export
from server import app, service
assert app.app.title == "OrderPatch"
for name, module in sys.modules.copy().items():
    if name.split(".")[0] in {"orderpatch", "server"}:
        assert Path(module.__file__).is_relative_to(package), module.__file__
"""
    subprocess.run([sys.executable, "-I", "-B", "-c", program, str(package)],
                   cwd=package.parent, check=True)


def failed_example(stage, systems):
    from orderpatch import core, safety
    from scripts.score import read_records

    cases = read_records(stage / "hf_bench/bench/orderbench_v0.jsonl")
    for key, label in (("ours", "OrderPatch after the guard"), ("base", "the raw matched base")):
        if key not in systems:
            continue
        preds = read_records(stage / "predictions" / f"{key}.jsonl", predictions=True)
        for case_id, case in cases.items():
            raw = preds[case_id]
            if not core.score_one(case, raw)["wrong_applied"]:
                continue
            answer = core.parse_json(raw)
            if key == "ours" and safety.postcheck(case["input"], answer) != answer:
                continue
            gold = core.gold_result(case)
            actual = core.execute(case["input"], answer).final
            if gold.decision == "apply":
                for sku in sorted(actual.keys() | gold.final.keys()):
                    got, expected = actual.get(sku, 0), gold.final.get(sku, 0)
                    if got != expected:
                        return (f"On OrderBench {case_id}, {label} proposed {got:g} base units of "
                                f"`{sku}`. The correct draft had {expected:g}. The edit passed schema "
                                "validation, so a reviewer still needs to check the quantity.")
            return (f"On OrderBench {case_id}, {label} proposed `{actual}` in base units. "
                    f"The expected decision was `{gold.decision}`. The draft should have stayed unchanged.")
    return "No wrong apply found in the available guarded or matched base rows."


def build(model, kind, results, out, public=False, guard=GUARD):
    check_licence(public)
    model, out = model.resolve(), out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"choose an empty output directory: {out}")
    if (ROOT / results["model"]).resolve() != model or results["kind"] != kind:
        raise ValueError("model or kind does not match the results file")
    stamps = metadata(model, guard)
    for key, value in stamps.items():
        if results.get(key) != value:
            raise ValueError(f"{key} does not match the selected release")
    sources = results["predictions"]
    if "base" not in sources or sources.keys() - {"base", "ours", "run2"}:
        raise ValueError("expected explicit OrderBench prediction sources")
    if public and "ours" not in sources:
        raise ValueError("pending OrderBench adapter results are for private dry runs only")
    aggregate = results.get("aggregate")
    summary = ROOT / relative(ROOT / aggregate["path"]) if aggregate else None
    if summary:
        if summary != LOG and summary.suffix.lower() != ".json":
            raise ValueError("expected an aggregate JSON file")
        verify(summary, aggregate["sha256"])
    if heldout_scores(summary, stamps) != {key: results[key] for key in HELDOUT}:
        raise ValueError("held-out scores do not match the aggregate")
    if summary == LOG:
        if results.get("merge710_artifacts") != artifact_hashes():
            raise ValueError("artifact hashes do not match the results log")
        card = render_document(HERE / "MODEL_CARD.md", results)
        card = card.replace("../docs/PLATFORM_EVIDENCE.md", "evidence/PLATFORM_EVIDENCE.md")
        render_document(HERE / "README.md", results)
        transcript = (ROOT / "demo/TRANSCRIPT.txt").read_text(encoding="utf-8").strip()
        if f"```text\n{transcript}\n```" not in card:
            raise ValueError("stale demo transcript in model card")
        if f"license: {LICENCE}\n" not in card:
            raise ValueError("model card licence does not match the builder")
    else:
        table, effects = tables(results)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "release"
        hf, data, km, kd, nb = (stage / name for name in
                                ("hf", "hf_bench", "kaggle_model", "kaggle_dataset", "kaggle_notebook"))
        for folder in (hf, data, km, kd, nb):
            folder.mkdir(parents=True)
        included = package_data(data, kd)
        for key, source in sources.items():
            dest = stage / "predictions" / f"{key}.jsonl"
            copy(prediction_path(ROOT / source["path"]), dest)
            verify(dest, source["sha256"])
        package_replay(stage, results)
        if summary == LOG:
            package_evidence(stage)
        package_runtime(hf, km, recorded=summary == LOG)
        if summary == LOG:
            for script in ("overlap.py", "study.py"):
                subprocess.run([sys.executable, "-I", "-S", "-B", str(hf / "evidence" / script)],
                               cwd=stage, check=True, stdout=subprocess.PIPE)
        for path, key in (("safety", "guard"), ("numerals", "numerals"), ("prompt", "prompt")):
            verify(hf / f"orderpatch/{path}.py", stamps[key + "_sha256"])
        check_imports(hf)
        check_imports(km / "orderpatch.zip")
        stats = package_weights(model, hf, kind)
        if summary != LOG:
            card = model_card(kind, stats, table, effects, failed_example(stage, sources), model.name)
        write(hf / "README.md", card)
        write(hf / "LICENCE", "Apache License 2.0: https://www.apache.org/licenses/LICENSE-2.0\n")
        copy(ROOT / "docs/SCHEMA.md", hf / "SCHEMA.md")
        for name in ("inference.py", "make_gguf.sh", "Modelfile"):
            copy(HERE / name, hf / name)
        for path in hf.iterdir():
            if path.is_file() and path.name != "README.md":
                copy(path, km / path.name)
        copy(HERE / "hf_pyproject.toml", hf / "pyproject.toml")
        kaggle_metadata(stage, kind, card, public)
        copy(HERE / "replay.py", stage / "replay.py")
        files = {path.relative_to(stage).as_posix(): digest(path)
                 for path in sorted(stage.rglob("*")) if path.is_file()}
        pending = [key for key in SETS if results[key] is None or "ours" not in results[key]]
        manifest = dict(**stamps, tensors=stats, datasets=included,
                        packaged_adapter_sha256=files["hf/adapter_model.safetensors"],
                        private=not public, licence=LICENCE, pending_results=pending,
                        prediction_sha256={key: src["sha256"] for key, src in sources.items()},
                        scores={key: results[key] for key in SETS}, files=files)
        if aggregate:
            manifest["aggregate"] = aggregate
        if summary == LOG:
            manifest["merge710_artifacts"] = results["merge710_artifacts"]
        write_json(stage / "manifest.json", manifest)
        subprocess.run([sys.executable, "-I", "-S", "-B", "replay.py"], cwd=stage,
                       stdout=subprocess.PIPE, check=True)
        if summary == LOG:
            subprocess.run([sys.executable, "-I", "-S", "-B", "replay.py", "--compare"],
                           cwd=stage, stdout=subprocess.PIPE, check=True)
        if out.exists():
            out.rmdir()  # empty only
        stage.rename(out)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", type=Path, help="defaults to the adapter recorded in --results")
    parser.add_argument("--guard", choices=GUARDS, default=GUARD)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--public", action="store_true", help="prepare public metadata only, no upload")
    args = parser.parse_args()
    try:
        results = json.loads(args.results.read_text(encoding="utf-8"))
        manifest = build(args.adapter or ROOT / results["model"], "lora", results, args.out,
                         args.public, args.guard)
    except (OSError, KeyError, ValueError, TypeError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
