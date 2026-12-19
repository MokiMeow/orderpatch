"""Check that a LoRA adapter's tensors map onto AutoModelForCausalLM's modules (no weights loaded: meta device).
Prints how many adapter tensors would be loaded and how many would be silently dropped."""
import sys

import torch
from accelerate import init_empty_weights
from peft import LoraConfig, get_peft_model
from peft.utils import get_peft_model_state_dict
from safetensors import safe_open
from transformers import AutoConfig, AutoModelForCausalLM

base, adapter = sys.argv[1], sys.argv[2]
cfg = AutoConfig.from_pretrained(base)
with init_empty_weights():
    model = AutoModelForCausalLM.from_config(cfg, dtype=torch.float16)
lcfg = LoraConfig.from_pretrained(adapter)
pm = get_peft_model(model, lcfg)
expected = set(get_peft_model_state_dict(pm).keys())
with safe_open(f"{adapter}/adapter_model.safetensors", "pt") as f:
    have = {k.replace("base_model.model.", "", 1) for k in f.keys()}
expected_n = {k.replace("base_model.model.", "", 1) for k in expected}
hit = have & expected_n
print(f"model class {type(model).__name__}; adapter tensors {len(have)}; expected by model {len(expected_n)}; "
      f"matched {len(hit)}; dropped {len(have - expected_n)}")
if have - expected_n:
    print("example dropped:", sorted(have - expected_n)[:2])
if expected_n - have:
    print("example model LoRA slots with no weights:", sorted(expected_n - have)[:2])
