"""Run a Hugging Face model (optionally + LoRA adapter) on OrderBench-IN and write {"id","raw"} predictions.

Same prompt for every model (orderpatch/prompt.py). Greedy decoding, thinking disabled.
python baselines/hf_infer.py --model Qwen/Qwen3.5-2B --out runs/qwen2b_base.jsonl --sample 210
python baselines/hf_infer.py --model Qwen/Qwen3.5-4B --adapter runs/adapter --out runs/op4b.jsonl
Runs on the laptop (small sample) or Kaggle (full bench). Writes as it goes and resumes by id.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from orderpatch.prompt import PROMPT_VERSION, messages  # noqa: E402


def stratified(rows, n, seed=0):
    by = defaultdict(list)
    for r in rows:
        by[r["split"]].append(r)
    rng = random.Random(seed)
    per = max(1, n // len(by))
    out = []
    for k in sorted(by):
        grp = by[k]
        # keep counterfactual groups whole
        if k == "counterfactual":
            gids = sorted({r["group"] for r in grp})
            rng.shuffle(gids)
            keep = set(gids[: max(1, per // 5)])
            out += [r for r in grp if r["group"] in keep]
        else:
            out += rng.sample(grp, min(per, len(grp)))
    return out


def assert_lora_loaded(model):
    """Fail loudly if a LoRA adapter loaded no weights (lora_B stays all zeros when keys do not match)."""
    import torch
    bs = [p for n, p in model.named_parameters() if "lora_B" in n]
    nonzero = sum(int(torch.count_nonzero(p).item() > 0) for p in bs)
    print(f"LoRA check: {nonzero}/{len(bs)} lora_B tensors non-zero", flush=True)
    if not bs or nonzero == 0:
        raise SystemExit("adapter weights did not load (key layout mismatch?); run scripts/fix_adapter_keys.py")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter")
    ap.add_argument("--bench", default="bench/orderbench_v0.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sample", type=int, default=0, help="stratified sample size; 0 = full bench")
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--max-new", type=int, default=400)
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--dtype", default="bf16", choices=["bf16", "fp16"], help="fp16 on T4 (no bf16)")
    ap.add_argument("--limit", type=int, default=0, help="only the first N cases (smoke test)")
    ap.add_argument("--shard", default="0/1", help="i/n: run every n-th case starting at i (one per GPU)")
    ap.add_argument("--constrained", action="store_true",
                    help="xgrammar JSON-schema decoding: only this request's SKUs and units, compact JSON")
    a = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    rows = [json.loads(l) for l in open(a.bench, encoding="utf-8")]
    if a.sample:
        rows = stratified(rows, a.sample)
    if a.limit:
        rows = rows[: a.limit]
    si, sn = (int(x) for x in a.shard.split("/"))
    rows = rows[si::sn]
    done = set()
    if os.path.exists(a.out):
        done = {json.loads(l)["id"] for l in open(a.out, encoding="utf-8") if l.strip()}
    rows = [r for r in rows if r["id"] not in done]
    print(f"{len(rows)} to run ({len(done)} already done), prompt {PROMPT_VERSION}", flush=True)

    tok = AutoTokenizer.from_pretrained(a.model)
    tok.padding_side = "left"
    dt = torch.bfloat16 if a.dtype == "bf16" else torch.float16
    kw = {"dtype": dt, "device_map": "cuda"}
    if a.load_4bit:
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=dt,
                                                       bnb_4bit_quant_type="nf4")
    model = AutoModelForCausalLM.from_pretrained(a.model, **kw)
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter)
        assert_lora_loaded(model)
    model.eval()

    compiler = None
    if a.constrained:
        import xgrammar as xgr
        from orderpatch.grammar import order_schema
        info = xgr.TokenizerInfo.from_huggingface(tok, vocab_size=model.config.get_text_config().vocab_size)
        compiler = xgr.GrammarCompiler(info)

        def processor(chunk):
            gs = [compiler.compile_json_schema(json.dumps(order_schema(r["input"])), any_whitespace=False,
                                               separators=(",", ":")) for r in chunk]
            inner = xgr.contrib.hf.LogitsProcessor(gs)
            try:
                import triton  # noqa: F401  (xgrammar's CUDA mask kernel needs it; absent on Windows)
                return [inner]
            except ImportError:
                def on_cpu(ids, scores):
                    return inner(ids.cpu(), scores.float().cpu()).to(scores.device, scores.dtype)
                return [on_cpu]

    def render(r):
        return tok.apply_chat_template(messages(r["input"]), tokenize=False, add_generation_prompt=True,
                                       enable_thinking=False)

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    t0, n_tok = time.time(), 0
    with open(a.out, "a", encoding="utf-8", newline="") as g:
        def run(chunk):
            enc = tok([render(r) for r in chunk], return_tensors="pt", padding=True).to("cuda")
            with torch.no_grad():
                extra = {"logits_processor": processor(chunk)} if compiler else {}
                out = model.generate(**enc, max_new_tokens=a.max_new, do_sample=False, **extra,
                                     pad_token_id=tok.pad_token_id or tok.eos_token_id)
            return out[:, enc["input_ids"].shape[1]:], enc["input_ids"].shape[1]

        i, bs = 0, a.batch
        while i < len(rows):
            chunk = rows[i:i + bs]
            try:
                gen, in_len = run(chunk)
            except torch.OutOfMemoryError:
                torch.cuda.empty_cache()
                if bs == 1:
                    raise
                bs = max(1, bs // 2)
                print(f"OOM, batch -> {bs}", flush=True)
                continue
            for r, ids in zip(chunk, gen):
                text = tok.decode(ids, skip_special_tokens=True).strip()
                n_tok += int((ids != (tok.pad_token_id or -1)).sum())
                g.write(json.dumps({"id": r["id"], "raw": text}, ensure_ascii=False) + "\n")
            g.flush()
            i += len(chunk)
            el = time.time() - t0
            print(f"{i}/{len(rows)}  {el:.0f}s  {n_tok / max(el, 1e-6):.1f} tok/s  in_len {in_len}  bs {bs}",
                  flush=True)


if __name__ == "__main__":
    main()
