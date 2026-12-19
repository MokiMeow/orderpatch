"""Measure saved columns and the exact local LoRA input without fetching model files."""
import json
import math
import os
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from orderpatch.prompt import messages


def report(path, tokenizer):
    columns = {key: [] for key in ("prompt", "completion", "raw joined", "chat + EOS")}
    batch = []

    def measure():
        enc = tokenizer(batch, add_special_tokens=False, return_attention_mask=False)["input_ids"]
        for offset, values in enumerate(columns.values()):
            values.extend(map(len, enc[offset::len(columns)]))
        batch.clear()

    with path.open(encoding="utf-8", newline="") as stream:
        for line in stream:
            row = json.loads(line)
            prompt, completion = row["prompt"], row["completion"]
            inp = json.loads(prompt.split("INPUT:\n", 1)[1])
            chat = tokenizer.apply_chat_template(messages(inp), tokenize=False,
                                                 add_generation_prompt=True, enable_thinking=False)
            batch.extend((prompt, completion, prompt + completion, chat + completion + tokenizer.eos_token))
            if len(batch) >= 256:
                measure()
    if batch:
        measure()
    print(path.name, "n min p50 p90 p95 p99 max mean >2048 >3072 total")
    for key, values in columns.items():
        values.sort()
        n = len(values)
        ranks = [values[math.ceil(n * p / 100) - 1] for p in (50, 90, 95, 99)]
        print(key, n, values[0], *ranks, values[-1], round(mean(values), 1),
              sum(x > 2048 for x in values), sum(x > 3072 for x in values), sum(values))


if __name__ == "__main__":
    os.environ.update(HF_HOME=str(ROOT / ".cache" / "hf"), HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    from transformers import AutoTokenizer, __version__

    model = "Qwen/Qwen3.5-0.8B"
    tok = AutoTokenizer.from_pretrained(model, local_files_only=True)
    print(model, __version__, tok.eos_token, flush=True)
    for split in ("train", "dev"):
        report(ROOT / "data" / f"{split}_v2.jsonl", tok)
