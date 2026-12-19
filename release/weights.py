"""Offline Qwen3.5 export and tensor checks. Never load a full base into RAM."""
import json
import shutil
from pathlib import Path

BASE = "Qwen/Qwen3.5-4B"


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
                    encoding="utf-8", newline="")


def config_for(src):
    from transformers import AutoConfig

    if (src / "config.json").is_file():
        cfg = AutoConfig.from_pretrained(str(src), local_files_only=True)
    else:  # An already fixed PEFT directory need not contain the base config.
        cfg = AutoConfig.from_pretrained(BASE, local_files_only=True)
    text = cfg.get_text_config()
    if (text.model_type, text.hidden_size, text.num_hidden_layers, text.vocab_size) != (
            "qwen3_5_text", 2560, 32, 248320):
        raise ValueError(f"expected a {BASE} config")
    text.architectures = ["Qwen3_5ForCausalLM"]
    text.use_cache = True
    return text


def export_adapter(src, dest):
    from safetensors.torch import load_file, save_file

    cfg = json.loads((src / "adapter_config.json").read_text(encoding="utf-8"))
    if cfg["peft_type"] != "LORA" or cfg["task_type"] != "CAUSAL_LM":
        raise ValueError("expected a causal LM LoRA adapter")
    cfg.update(base_model_name_or_path=BASE, exclude_modules=None)
    weights = load_file(src / "adapter_model.safetensors")
    fixed = {name.replace("model.language_model.layers.", "model.layers."): value
             for name, value in weights.items()}
    if len(fixed) != len(weights) or any(".language_model." in name for name in fixed):
        raise ValueError("unexpected or duplicate adapter keys")
    if not any(t.count_nonzero().item() for name, t in fixed.items() if ".lora_B." in name):
        raise ValueError("no nonzero LoRA B tensors")
    save_file(fixed, dest / "adapter_model.safetensors", metadata={"format": "pt"})
    write_json(dest / "adapter_config.json", cfg)


def shards(src):
    index = src / "model.safetensors.index.json"
    if not index.exists():
        return {src / "model.safetensors": None}
    groups = {}
    for key, filename in json.loads(index.read_text(encoding="utf-8"))["weight_map"].items():
        if Path(filename).name != filename or not filename.endswith(".safetensors"):
            raise ValueError("expected local safetensors shard names")
        groups.setdefault(src / filename, set()).add(key)
    return groups


def export_full(src, dest, config):
    """Repack in bounded chunks. Only the vision tower and auxiliary MTP head are out of scope."""
    from safetensors import safe_open
    from safetensors.torch import save_file

    if (src / "adapter_config.json").exists():
        raise ValueError("merge the adapter first or select --kind lora")
    index, parts, excluded = {}, [], {"vision": 0, "mtp": 0}
    total = 0

    def flush(batch):
        path = dest / f"part-{len(parts)}.safetensors"
        save_file(batch, path, metadata={"format": "pt"})
        parts.append(path)
        batch.clear()

    for path, keys in shards(src).items():
        with safe_open(path, framework="pt") as f:
            if keys is not None and set(f.keys()) != keys:
                raise ValueError(f"index does not match {path.name}")
            batch, size = {}, 0
            for original in f.keys():
                if original.startswith(("model.visual.", "mtp.")):
                    excluded["mtp" if original.startswith("mtp.") else "vision"] += 1
                    continue
                name = original.replace("model.language_model.", "model.", 1)
                if name in index:
                    raise ValueError(f"duplicate text key {name}")
                value = f.get_tensor(original)
                if batch and size + value.nbytes > 768 * 1024**2:
                    flush(batch)
                    size = 0
                index[name] = len(parts)
                batch[name] = value
                size += value.nbytes
                total += value.nbytes
            if batch:
                flush(batch)
    names = [f"model-{i+1:05d}-of-{len(parts):05d}.safetensors" for i in range(len(parts))]
    if len(parts) == 1:
        names = ["model.safetensors"]
    else:
        write_json(dest / "model.safetensors.index.json",
                   {"metadata": {"total_size": total}, "weight_map": {k: names[i] for k, i in index.items()}})
    for part, name in zip(parts, names):
        part.rename(dest / name)
    config.save_pretrained(dest)
    for filename in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "merges.txt",
                     "vocab.json", "special_tokens_map.json", "generation_config.json"):
        if (src / filename).is_file():
            shutil.copyfile(src / filename, dest / filename)
    return excluded


def verify(dest, kind, config):
    import torch
    from accelerate import init_empty_weights
    from safetensors import safe_open
    from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

    if kind == "full":
        config = AutoConfig.from_pretrained(dest, local_files_only=True)
        tokenizer = AutoTokenizer.from_pretrained(dest, local_files_only=True)
        if not tokenizer.chat_template:
            raise ValueError("missing chat template")
    with init_empty_weights():
        model = AutoModelForCausalLM.from_config(config, dtype=torch.float16)
    if kind == "lora":
        from peft import LoraConfig, get_peft_model
        from peft.utils import get_peft_model_state_dict

        model.name_or_path = BASE
        pm = get_peft_model(model, LoraConfig.from_pretrained(str(dest), local_files_only=True))
        expected = get_peft_model_state_dict(pm, save_embedding_layers=False)
        files = {dest / "adapter_model.safetensors": None}
    else:
        expected = model.state_dict()
        files = shards(dest)

    have = {}
    for path, keys in files.items():
        with safe_open(path, framework="pt") as f:
            if keys is not None and set(f.keys()) != keys:
                raise ValueError(f"export index does not match {path.name}")
            for name in f.keys():
                tensor = f.get_slice(name)
                if name in have or tensor.get_dtype() not in {"F16", "BF16", "F32"}:
                    raise ValueError(f"duplicate or unsupported tensor {name}")
                have[name] = tuple(tensor.get_shape())
    if kind == "full" and config.tie_word_embeddings and "lm_head.weight" not in have:
        del expected["lm_head.weight"]  # Transformers ties this to the input embeddings.
    missing = sorted(expected.keys() - have.keys())
    extra = sorted(have.keys() - expected.keys())
    wrong = sorted(k for k in have.keys() & expected.keys() if expected[k].shape != have[k])
    if not have or missing or extra or wrong:
        raise ValueError(f"tensor mismatch: missing={missing[:3]}, extra={extra[:3]}, wrong shape={wrong[:3]}")
    return {"class": type(model).__name__, "expected": len(expected), "matched": len(have), "dropped": 0}


def package_weights(src, dest, kind):
    config = config_for(src)
    if kind == "lora":
        export_adapter(src, dest)
        excluded = {}
    else:
        excluded = export_full(src, dest, config)
    return {**verify(dest, kind, config), "excluded_non_text": excluded}
