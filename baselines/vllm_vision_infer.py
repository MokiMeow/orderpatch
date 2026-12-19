"""Merge the original VL LoRA once. Run paired image/text cases or transcript inputs."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from orderpatch.prompt import messages
from scripts.mm_cases import exact, report, write_jsonl
from scripts.score import read_records

IMAGE_NOTE = "The customer's message is in the attached image."


def merge(base, adapter, dest):
    import torch
    from peft import PeftModel
    from safetensors import safe_open
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

    with safe_open(adapter / "adapter_model.safetensors", framework="pt") as weights:
        keys = [k for k in weights.keys() if "lora_B" in k]
        if not keys or any("model.language_model.layers." not in k for k in keys):
            raise ValueError("use the original VL adapter, before fix_adapter_keys.py")
        expected = sum(bool(torch.count_nonzero(weights.get_tensor(k)).item()) for k in keys)
    processor = AutoProcessor.from_pretrained(base)
    model = Qwen3_5ForConditionalGeneration.from_pretrained(base, dtype=torch.float16, device_map="cpu")
    peft = PeftModel.from_pretrained(model, str(adapter))
    params = [p for n, p in peft.named_parameters() if "lora_B" in n]
    loaded = sum(bool(torch.count_nonzero(p).item()) for p in params)
    print(f"LoRA check: {loaded}/{len(params)} nonzero lora_B tensors, {len(keys)} on disk", flush=True)
    if not loaded or loaded != expected or len(params) != len(keys):
        raise ValueError("VL adapter failed to load, check the original keys")
    merged = peft.merge_and_unload(safe_merge=True)
    if not isinstance(merged, Qwen3_5ForConditionalGeneration) or not hasattr(merged.model, "visual"):
        raise ValueError("lost vision tower")
    merged.save_pretrained(dest, safe_serialization=True)
    processor.save_pretrained(dest)


def image_messages(inp):
    if "message" in inp:
        raise ValueError("image inputs must omit the current message")
    chat = messages(dict(inp, message=IMAGE_NOTE))
    chat[-1]["content"] = [{"type": "image"}, {"type": "text", "text": chat[-1]["content"]}]
    return chat


def paired_cases(manifest, limit):
    if limit < 0:
        raise ValueError("limit must be nonnegative")
    images = read_records(manifest)
    controls = read_records(manifest.with_name("controls.jsonl"))
    if not images or images.keys() != controls.keys():
        raise ValueError("image and text control IDs must match")
    rows = []
    for key, entry in list(images.items())[:limit or None]:
        path = (manifest.parent / entry["image"]).resolve()
        if path.parent != manifest.parent.resolve() or not path.is_file():
            raise ValueError(f"missing or invalid image for {key}")
        if "message" in entry["input"]:
            raise ValueError(f"message leaked in image manifest for {key}")
        rows.append(dict(id=key, image=path, context=entry["input"], language=entry["language"],
                         input=dict(entry["input"], message=controls[key]["message"]),
                         output=entry["gold"], source=entry["source"]))
    return rows


OCR_PROMPT = ("This image shows one customer message (a chat screenshot, a printed slip or a handwritten note). "
              "Copy the customer's message text exactly as written, in the same script and spelling, keeping numbers "
              "and units as they appear. Output only that text, nothing else.")


def request(tok, row, image, ocr=False):
    if ocr:
        chat = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": OCR_PROMPT}]}]
    else:
        chat = image_messages(row["context"]) if image else messages(row["input"])
    prompt = tok.apply_chat_template(chat, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    req = {"prompt": prompt}
    if image:
        from PIL import Image
        with Image.open(row["image"]) as im:
            req["multi_modal_data"] = {"image": im.convert("RGB")}
    return req


def vllm_engine(args):
    from vllm import LLM, SamplingParams

    llm = LLM(model=args.model, dtype="half", max_model_len=args.max_len, max_num_seqs=args.max_seqs,
              gpu_memory_utilization=.9, enable_prefix_caching=True, seed=0,
              limit_mm_per_prompt={"image": int(args.mode in ("images", "ocr")), "video": 0})
    params = SamplingParams(temperature=0., max_tokens=args.max_new)

    def predict(requests):
        for out in llm.generate(requests, params):
            yield out.outputs[0].text.strip()

    return predict


def hf_engine(args):
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

    processor = AutoProcessor.from_pretrained(args.model)
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        args.model, dtype=torch.float16, device_map="cuda").eval()

    @torch.inference_mode()
    def predict(requests):
        for req in requests:
            image = req.get("multi_modal_data", {}).get("image")
            inputs = processor(text=[req["prompt"]], images=[image] if image else None,
                               return_tensors="pt").to("cuda")
            ids = model.generate(**inputs, do_sample=False, max_new_tokens=args.max_new)
            yield processor.decode(ids[0, inputs.input_ids.shape[1]:], skip_special_tokens=True).strip()

    return predict


def generate(rows, tok, predict, dest, image=False, ocr=False):
    def results():
        for start in range(0, len(rows), 64):
            batch = rows[start:start + 64]
            requests = [request(tok, r, image or ocr, ocr) for r in batch]
            for row, raw in zip(batch, predict(requests), strict=True):
                yield {"id": row["id"], "raw": raw}

    write_jsonl(dest, results())


def run(args):
    from transformers import AutoTokenizer

    if args.mode in ("images", "ocr"):
        rows = paired_cases(args.manifest, args.limit)
    else:
        rows = list(read_records(args.inputs).values())
    tok = AutoTokenizer.from_pretrained(args.model)
    predict = vllm_engine(args) if args.backend == "vllm" else hf_engine(args)
    if args.mode == "text":
        generate(rows, tok, predict, args.out)
        return
    if args.mode == "ocr":
        # Stage 1 of the two-step image path: base VL model copies the message text out of the image.
        # Stage 2 runs the normal text model (and guard) on {"id","input"} rows written here.
        args.out.mkdir(parents=True, exist_ok=True)
        raw_file = args.out / "ocr_raw.jsonl"
        generate(rows, tok, predict, raw_file, ocr=True)
        text = read_records(raw_file)
        write_jsonl(args.out / "ocr_inputs.jsonl",
                    ({"id": r["id"], "input": dict(r["context"], message=text[r["id"]]["raw"])} for r in rows))
        return
    image_file, text_file = args.out / "image.jsonl", args.out / "text.jsonl"
    generate(rows, tok, predict, image_file, image=True)
    generate(rows, tok, predict, text_file)
    image, text = exact(rows, image_file), exact(rows, text_file)
    gap = 100 * (text["overall"]["accuracy"] - image["overall"]["accuracy"])
    by_source = {k: 100 * (text["by_source"][k]["accuracy"] - stats["accuracy"])
                 for k, stats in image["by_source"].items()}
    report(args.out / "image_report.json", dict(backend=args.backend, image=image, text=text,
                                                 text_minus_image_pp_by_source=by_source,
                                                 text_minus_image_pp=gap))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    merge_args = modes.add_parser("merge")
    merge_args.add_argument("--model", default="Qwen/Qwen3.5-4B")
    merge_args.add_argument("--adapter", type=Path, required=True)
    merge_args.add_argument("--out", type=Path, required=True)
    images = modes.add_parser("images")
    images.add_argument("--manifest", type=Path, default=ROOT / "data/image_set/manifest.jsonl")
    images.add_argument("--limit", type=int, default=0)
    ocr = modes.add_parser("ocr")
    ocr.add_argument("--manifest", type=Path, default=ROOT / "data/image_set/manifest.jsonl")
    ocr.add_argument("--limit", type=int, default=0)
    text = modes.add_parser("text")
    text.add_argument("--inputs", type=Path, required=True)
    for cmd in (images, ocr, text):
        cmd.add_argument("--model", required=True, help="merged VL directory")
        cmd.add_argument("--out", type=Path, required=True)
        cmd.add_argument("--backend", choices=("auto", "vllm", "hf"), default="auto")
        cmd.add_argument("--max-new", type=int, default=400)
        cmd.add_argument("--max-len", type=int, default=4096)
        cmd.add_argument("--max-seqs", type=int, default=64)
    args = parser.parse_args()
    if args.mode == "merge":
        merge(args.model, args.adapter, args.out)
    elif args.backend == "auto":
        # A separate process releases GPU memory and vLLM workers before fallback.
        cmd = [sys.executable, "-B", __file__, *sys.argv[1:], "--backend"]
        if subprocess.run(cmd + ["vllm"]).returncode:
            print("vLLM failed, retrying the entire job with Transformers", flush=True)
            subprocess.run(cmd + ["hf"], check=True)
    else:
        run(args)


if __name__ == "__main__":
    os.environ.setdefault("VLLM_WORKER_MULTIPROC_METHOD", "spawn")
    main()
