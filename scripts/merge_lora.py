"""Exact linear merge of two LoRA adapters with the same rank, alpha and targets.

delta = w * B1 A1 + (1 - w) * B2 A2 is written as one LoRA of rank 2r:
A = [A1; A2], B = [w * B1, (1 - w) * B2], and lora_alpha doubled so the alpha/r scale is unchanged.
Usage: merge_lora.py <adapter1> <adapter2> <weight1> <out>
"""
import json
import shutil
import sys
from pathlib import Path

import torch
from safetensors.torch import load_file, save_file

a1, a2, w, out = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]), Path(sys.argv[4])
c1 = json.loads((a1 / "adapter_config.json").read_text(encoding="utf-8"))
c2 = json.loads((a2 / "adapter_config.json").read_text(encoding="utf-8"))
for k in ("r", "lora_alpha", "use_rslora"):
    if c1.get(k) != c2.get(k):
        raise SystemExit(f"config mismatch on {k}: {c1.get(k)} vs {c2.get(k)}")
if c1.get("use_rslora"):
    raise SystemExit("rslora scale depends on sqrt(r); not handled")
t1, t2 = load_file(str(a1 / "adapter_model.safetensors")), load_file(str(a2 / "adapter_model.safetensors"))
if set(t1) != set(t2):
    raise SystemExit("tensor key sets differ")
merged = {}
for k, v in t1.items():
    if "lora_A" in k:
        merged[k] = torch.cat([v, t2[k]], dim=0).contiguous()
    elif "lora_B" in k:
        merged[k] = torch.cat([w * v.float(), (1 - w) * t2[k].float()], dim=1).to(v.dtype).contiguous()
    else:
        raise SystemExit(f"unexpected tensor {k}")
out.mkdir(parents=True, exist_ok=True)
save_file(merged, str(out / "adapter_model.safetensors"))
c1["r"] = 2 * c1["r"]
c1["lora_alpha"] = 2 * c1["lora_alpha"]
(out / "adapter_config.json").write_text(json.dumps(c1, indent=2), encoding="utf-8", newline="")

# Self-check on one layer: merged delta equals the weighted sum of the two deltas.
k = next(x for x in t1 if "lora_A" in x)
kb = k.replace("lora_A", "lora_B")
d1 = t1[kb].float() @ t1[k].float()
d2 = t2[kb].float() @ t2[k].float()
dm = merged[kb].float() @ merged[k].float()
err = (dm - (w * d1 + (1 - w) * d2)).abs().max().item()
print(f"merged {len(merged)} tensors, rank {c1['r']}, weight {w}, max delta error {err:.2e}")
