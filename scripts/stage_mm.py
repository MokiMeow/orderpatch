"""Stage only the required files for a private Kaggle dataset. No upload."""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from baselines.vllm_vision_infer import paired_cases

FILES = [
    "baselines/vllm_vision_infer.py", "bench/orderbench_v0.jsonl",
    "orderpatch/__init__.py", "orderpatch/core.py", "orderpatch/validate.py", "orderpatch/prompt.py",
    "scripts/__init__.py", "scripts/score.py", "scripts/mm_cases.py", "scripts/voice_pipeline.py",
    "data/image_set/controls.jsonl", "data/image_set/manifest.jsonl",
]


def stage(dest):
    rows = paired_cases(ROOT / "data/image_set/manifest.jsonl", 0)
    for source in [ROOT / f for f in FILES] + [r["image"] for r in rows]:
        target = dest / source.relative_to(ROOT)
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, target)
    (dest / "adapter").mkdir(exist_ok=True)
    for f in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copyfile(ROOT / "runs/run1_adapter" / f, dest / "adapter" / f)
    (dest / "NOTICE.txt").write_text(
        "OrderBench-IN v0, OrderPatch project. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/\n"
        "Subsets for synthetic speech and rendered images. Includes separate fresh cases and private weights.\n",
        encoding="utf-8", newline="")
    meta = dict(title="orderpatch-mm-eval", id="mohithdwd/orderpatch-mm-eval", licenses=[dict(name="other")])
    (dest / "dataset-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="")
    print(f"Staged {len(rows)} pairs and original run 1 adapter in {dest}")


if __name__ == "__main__":
    stage(ROOT / "data/kaggle_mm")
