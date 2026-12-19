"""Stateless text inference and checked draft execution. No writes to business systems."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from http.client import HTTPException
import json
from urllib.request import Request, urlopen

from orderpatch.question import localise
from orderpatch import core, grammar, prompt, safety
from orderpatch.validate import InvalidInput, validate_input


class BackendError(RuntimeError):
    """The configured model could not return a completion."""


@dataclass
class FakeBackend:
    """Return one explicit fixture for offline tests. Never selected by default."""
    response: dict | str

    def complete(self, messages, *, schema=None):
        return self.response if isinstance(self.response, str) else json.dumps(self.response)


@dataclass
class OpenAIBackend:
    """OpenAI-style chat HTTP, untested against live vLLM, llama.cpp and Ollama.

    base_url includes /v1. Enable constrained only on servers supporting the
    per-request JSON Schema in response_format. Configure thinking off there.
    """
    base_url: str = "http://127.0.0.1:11434/v1"
    model: str = "orderpatch"
    constrained: bool = False
    timeout: float = 60

    def complete(self, messages, *, schema=None):
        payload = dict(model=self.model, messages=messages, temperature=0, max_tokens=512, stream=False,
                       # Thinking off, as in training and evaluation (vLLM and llama-server honour this).
                       chat_template_kwargs={"enable_thinking": False})
        if schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "orderpatch", "schema": schema},
            }
        try:
            request = Request(self.base_url.rstrip("/") + "/chat/completions",
                              data=json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                              headers={"Content-Type": "application/json"})
            with urlopen(request, timeout=self.timeout) as response:
                choice = json.loads(response.read(1024 * 1024))["choices"][0]
                content = choice["message"]["content"]
                if not isinstance(content, str) or choice.get("finish_reason") == "length":
                    raise BackendError("missing or truncated model response")
                return content
        except (HTTPException, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise BackendError("chat completion failed, check the endpoint, model and schema support") from exc


class TransformersBackend:
    """Local Transformers chat model with greedy decoding. No download or remote code.

    Requires a tokenizer with a chat template and local causal LM weights.
    No verification with a released OrderPatch checkpoint.
    """
    def __init__(self, model, *, device="cpu", max_new_tokens=512):
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(model, local_files_only=True)
        self.model = AutoModelForCausalLM.from_pretrained(
            model, local_files_only=True, dtype="auto").to(device).eval()
        self.max_new_tokens = max_new_tokens

    def complete(self, messages, *, schema=None):
        import torch

        if schema is not None:
            raise BackendError("schema decoding requires a compatible HTTP server")
        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                                  enable_thinking=False)
        batch = self.tokenizer(text, add_special_tokens=False, return_tensors="pt").to(self.model.device)
        with torch.inference_mode():
            result = self.model.generate(**batch, max_new_tokens=self.max_new_tokens, do_sample=False,
                                         pad_token_id=self.tokenizer.eos_token_id)
        return self.tokenizer.decode(result[0, batch["input_ids"].shape[1]:], skip_special_tokens=True).strip()


def new_request(imported, /, message, **context):
    """Fill in the optional shop and order context for a file-based request."""
    fields = dict(business={"id": "local", "industry": "trade"}, current=[], previous=[], pending=None)
    if context.keys() - fields.keys():
        raise InvalidInput("unexpected order context field")
    return {**fields, **context, **imported, "message": message}


def propose(request, backend):
    """Validate before inference. Only a guarded apply may replace the current draft."""
    validate_input(request)
    schema = grammar.order_schema(request) if getattr(backend, "constrained", False) else None
    raw = backend.complete(prompt.messages(request), schema=schema)
    proposed = core.parse_json(raw)
    # postcheck validates with execute before inspecting evidence in the message.
    checked = safety.postcheck(request, proposed)
    result = core.execute(request, checked)
    held = checked != proposed
    draft = deepcopy(request["current"])
    if result.decision == "apply":
        draft = [dict(sku=sku, qty=qty) for sku, qty in result.final.items()]
        try:
            validate_input(dict(request, current=draft))
        except InvalidInput:
            # The executor permits fractional pieces. They cannot be a valid next draft.
            return dict(decision="clarify", operations=[], draft_after=deepcopy(request["current"]),
                        question=safety.confirmation(request["message"], False),
                        held_by_guard=True, reason="ambiguous_quantity")
    elif result.decision == "clarify" and not held:
        try:
            validate_input(dict(request, pending=checked["clarify"]))
        except InvalidInput as exc:
            raise core.InvalidOutput("invalid clarification candidates") from exc
    detail = checked["clarify"] or checked["reject"] or {}
    question = detail.get("question")
    if result.decision == "clarify":
        names = {item["sku"]: item.get("name", item["sku"]) for item in request.get("catalogue", [])}
        question = localise(request["message"], question, detail.get("reason"),
                            [names.get(sku, sku) for sku in detail.get("candidates", [])])
    return dict(decision=result.decision, operations=checked["operations"], draft_after=draft,
                question=question, held_by_guard=held, reason=detail.get("reason"))
