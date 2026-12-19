"""Fast OrderBench-IN inference with vLLM (continuous batching). Same prompt and greedy decoding as hf_infer.py.

python baselines/vllm_infer.py --model /path/merged_or_hf_id --out runs/x.jsonl [--constrained] [--limit N]
Writes {"id","raw"} lines in bench order. Use --merge-adapter to first merge a LoRA into the base (saved to --merged-dir).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from orderpatch.prompt import PROMPT_VERSION, messages  # noqa: E402


def assert_lora_loaded(model):
    """Fail loudly if a LoRA adapter loaded no weights (lora_B stays all zeros when keys do not match)."""
    import torch
    bs = [p for n, p in model.named_parameters() if "lora_B" in n]
    nonzero = sum(int(torch.count_nonzero(p).item() > 0) for p in bs)
    print(f"LoRA check: {nonzero}/{len(bs)} lora_B tensors non-zero", flush=True)
    if not bs or nonzero == 0:
        raise SystemExit("adapter weights did not load (key layout mismatch?); run scripts/fix_adapter_keys.py")

def merge(base: str, adapter: str, out_dir: str) -> str:
    """Merge a PEFT LoRA into the base weights (fp16) and save model + tokenizer."""
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if os.path.exists(os.path.join(out_dir, "config.json")):
        return out_dir
    m = AutoModelForCausalLM.from_pretrained(base, dtype=torch.float16, device_map="cpu")
    m = PeftModel.from_pretrained(m, adapter)
    assert_lora_loaded(m)
    m = m.merge_and_unload()
    m.save_pretrained(out_dir, safe_serialization=True)
    AutoTokenizer.from_pretrained(base).save_pretrained(out_dir)
    del m
    return out_dir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--merge-adapter")
    ap.add_argument("--merged-dir", default="/kaggle/working/merged")
    ap.add_argument("--bench", default="bench/orderbench_v0.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--shard", default="0/1", help="i/n: every n-th case from i (one per GPU)")
    ap.add_argument("--max-new", type=int, default=400)
    ap.add_argument("--max-len", type=int, default=4096)
    ap.add_argument("--tp", type=int, default=1, help="tensor parallel GPUs (9B fp16 needs 2 on T4)")
    ap.add_argument("--constrained", action="store_true")
    ap.add_argument("--gpu-util", type=float, default=0.90)
    ap.add_argument("--samples", type=int, default=0, help="extra sampled answers per case (saved as samples)")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--enforce-eager", action="store_true", help="skip CUDA graph capture (faster start)")
    ap.add_argument("--max-seqs", type=int, default=64, help="T4: Mamba cache fits about 100 to 170 sequences")
    a = ap.parse_args()

    model = a.model
    if a.merge_adapter:
        t = time.time()
        model = merge(a.model, a.merge_adapter, a.merged_dir)
        print(f"merged adapter into {model} in {time.time() - t:.0f}s", flush=True)

    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams

    rows = [json.loads(l) for l in open(a.bench, encoding="utf-8")]
    if a.limit:
        rows = rows[: a.limit]
    si, sn = (int(x) for x in a.shard.split("/"))
    rows = rows[si::sn]
    tok = AutoTokenizer.from_pretrained(model)
    prompts = [tok.apply_chat_template(messages(r["input"]), tokenize=False, add_generation_prompt=True,
                                       enable_thinking=False) for r in rows]
    print(f"{len(rows)} cases, prompt {PROMPT_VERSION}, longest prompt "
          f"{max(len(tok(p).input_ids) for p in prompts)} tokens", flush=True)

    llm = LLM(model=model, dtype="half", max_model_len=a.max_len, gpu_memory_utilization=a.gpu_util,
              tensor_parallel_size=a.tp,
              enable_prefix_caching=True, seed=0, max_num_seqs=a.max_seqs,
              enforce_eager=a.enforce_eager)

    def params(r):
        kw = dict(temperature=0.0, max_tokens=a.max_new)
        if a.constrained:
            from orderpatch.grammar import order_schema
            schema = order_schema(r["input"])
            try:  # newer vLLM
                from vllm.sampling_params import StructuredOutputsParams
                kw["structured_outputs"] = StructuredOutputsParams(json=schema)
            except ImportError:  # older vLLM
                from vllm.sampling_params import GuidedDecodingParams
                kw["guided_decoding"] = GuidedDecodingParams(json=schema)
        return SamplingParams(**kw)

    t0 = time.time()
    outs = llm.generate(prompts, [params(r) for r in rows] if a.constrained else params(rows[0]))
    el = time.time() - t0
    n_tok = sum(len(o.outputs[0].token_ids) for o in outs)
    samples = None
    if a.samples:
        t1 = time.time()
        sp = SamplingParams(n=a.samples, temperature=a.temperature, top_p=0.95, max_tokens=a.max_new, seed=1)
        samples = llm.generate(prompts, sp)
        print(f"{a.samples} samples per case in {time.time() - t1:.0f}s", flush=True)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="") as g:
        for k, (r, o) in enumerate(zip(rows, outs)):
            rec = {"id": r["id"], "raw": o.outputs[0].text.strip()}
            if samples is not None:
                rec["samples"] = [c.text.strip() for c in samples[k].outputs]
            g.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"{len(rows)} done in {el:.0f}s, {n_tok / max(el, 1e-6):.0f} tok/s", flush=True)


if __name__ == "__main__":
    main()
