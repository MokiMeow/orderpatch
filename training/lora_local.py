"""Local LoRA pilot (laptop, RTX 4050 6 GB). Debug and learning-curve run only; the release model trains on Adaption.

bf16 LoRA (Unsloth guidance: no QLoRA for Qwen3.5), completion-only loss, same chat template and prompt as eval.
python training/lora_local.py --model Qwen/Qwen3.5-0.8B --train data/train_v1.jsonl --rows 1500 --out runs/lora08_pilot
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from orderpatch.prompt import messages  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-0.8B")
    ap.add_argument("--train", default="data/train_v1.jsonl")
    ap.add_argument("--rows", type=int, default=1500)
    ap.add_argument("--out", default="runs/lora08_pilot")
    ap.add_argument("--max-len", type=int, default=3072)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--max-minutes", type=float, default=90)
    a = ap.parse_args()

    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    rows = [json.loads(l) for l in open(a.train, encoding="utf-8")]
    random.Random(0).shuffle(rows)
    rows = rows[: a.rows]
    tok = AutoTokenizer.from_pretrained(a.model)

    def encode(r):
        inp = json.loads(r["prompt"].split("INPUT:\n", 1)[1])
        prompt = tok.apply_chat_template(messages(inp), tokenize=False, add_generation_prompt=True,
                                         enable_thinking=False)
        full = prompt + r["completion"] + tok.eos_token
        p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
        ids = tok(full, add_special_tokens=False)["input_ids"]
        if len(ids) > a.max_len:
            return None
        labels = [-100] * len(p_ids) + ids[len(p_ids):]
        return ids, labels

    data = [e for e in (encode(r) for r in rows) if e]
    print(f"{len(data)} examples (dropped {len(rows) - len(data)} over {a.max_len} tokens); "
          f"mean len {sum(len(d[0]) for d in data) / len(data):.0f}", flush=True)

    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16, device_map="cuda")
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    cfg = LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.0, task_type="CAUSAL_LM",
                     target_modules="all-linear")
    model = get_peft_model(model, cfg)
    model.print_trainable_parameters()
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0)
    steps = math.ceil(len(data) * a.epochs / a.accum)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / max(1, steps // 20)) * max(0.0, (steps - s) / steps))
    model.train()
    t0, step, run_loss, n_ex = time.time(), 0, 0.0, 0
    order = list(range(len(data))) * math.ceil(a.epochs)
    order = order[: int(len(data) * a.epochs)]
    for i, k in enumerate(order):
        ids, labels = data[k]
        x = torch.tensor([ids], device="cuda")
        y = torch.tensor([labels], device="cuda")
        loss = model(input_ids=x, labels=y).loss / a.accum
        loss.backward()
        run_loss += loss.item()
        n_ex += 1
        if (i + 1) % a.accum == 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step % 10 == 0 or step == steps:
                el = time.time() - t0
                print(f"step {step}/{steps} loss {run_loss / 10:.4f} {el / 60:.1f} min "
                      f"mem {torch.cuda.max_memory_allocated() / 2**30:.2f} GB", flush=True)
                run_loss = 0.0
            if (time.time() - t0) / 60 > a.max_minutes:
                print("time cap reached", flush=True)
                break
    os.makedirs(a.out, exist_ok=True)
    model.save_pretrained(a.out)
    json.dump(vars(a) | {"examples": len(data), "steps_done": step, "minutes": (time.time() - t0) / 60},
              open(os.path.join(a.out, "pilot_meta.json"), "w"), indent=1)
    print("saved", a.out, flush=True)


if __name__ == "__main__":
    main()
