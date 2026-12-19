"""Load a local OrderPatch release. For LoRA, supply a local base or a cached Hub ID."""
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def load_model(folder, base="Qwen/Qwen3.5-4B", device="cuda", offline=True):
    adapter = (Path(folder) / "adapter_config.json").is_file()
    source = base if adapter else folder
    tok = AutoTokenizer.from_pretrained(source, local_files_only=offline)
    model = AutoModelForCausalLM.from_pretrained(
        source, dtype=torch.float16, local_files_only=offline, device_map={"": device})
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(folder), local_files_only=True)
        weights = [p for n, p in model.named_parameters() if ".lora_B." in n]
        if not weights or not any(t.count_nonzero().item() for t in weights):
            raise ValueError("no active LoRA B weights")
        model = model.merge_and_unload(safe_merge=True)
    return tok, model.eval()


class Backend:
    def __init__(self, tokenizer, model):
        self.tok, self.model = tokenizer, model

    @torch.inference_mode()
    def complete(self, messages, *, schema=None):
        if schema is not None:
            raise ValueError("this backend uses greedy decoding")
        text = self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                            enable_thinking=False)
        batch = self.tok(text, return_tensors="pt", add_special_tokens=False).to(self.model.device)
        ids = self.model.generate(**batch, max_new_tokens=400, do_sample=False,
                                  eos_token_id=self.tok.eos_token_id, pad_token_id=self.tok.eos_token_id)
        return self.tok.decode(ids[0, batch.input_ids.shape[1]:], skip_special_tokens=True).strip()


if __name__ == "__main__":
    import sys

    folder, base, output = sys.argv[1:]
    tok, model = load_model(folder, base, device="cpu")
    model.save_pretrained(output)
    tok.save_pretrained(output)
