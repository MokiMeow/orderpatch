"""Rename Adaption adapter keys from the multimodal layout (model.language_model.layers) to the text-only layout
(model.layers) used by AutoModelForCausalLM, so PEFT actually loads the LoRA weights. Verifies the count."""
import json
import shutil
import sys
from pathlib import Path

from safetensors.torch import load_file, save_file

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
dst.mkdir(parents=True, exist_ok=True)
w = load_file(str(src / "adapter_model.safetensors"))
out = {k.replace("model.language_model.layers.", "model.layers."): v for k, v in w.items()}
assert len(out) == len(w) and all(".language_model." not in k for k in out), "unexpected key layout"
save_file(out, str(dst / "adapter_model.safetensors"), metadata={"format": "pt"})
cfg = json.loads((src / "adapter_config.json").read_text(encoding="utf-8"))
cfg["base_model_name_or_path"] = "Qwen/Qwen3.5-4B"
cfg["exclude_modules"] = None  # vision-tower exclusions do not exist in the text-only model
(dst / "adapter_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8", newline="")
for extra in ("trainer_state.json",):
    if (src / extra).exists():
        shutil.copy(src / extra, dst / extra)
print("renamed", len(out), "tensors; example", next(iter(out)))
