---
base_model: Qwen/Qwen3.5-4B
library_name: @LIBRARY@
license: @LICENCE@
language: [en, hi, kn, ta, te, mr]
tags: [text-generation, structured-output, india, order-understanding, adaption, autoscientist, @KIND@]
---

# OrderPatch-4B private preview

A customer says "River Tea do peti". One distributor packs 24 pieces in a carton.
Another packs 12. OrderPatch reads the message with the shop's catalogue and proposes
two cartons. The executor calculates 48 or 24 pieces from that shop's pack size.
If two products share a nickname, the model should ask which one the customer meant.

This package contains @FORMAT@ (`@MODEL@`). The [prompt](orderpatch/prompt.py) is `@PROMPT@`.
Send one [schema v0.2](SCHEMA.md) request with the current and previous drafts and any
pending question. Only send text, including transcripts for voice notes.

- `apply` proposes edits to a draft. It can add a line, set a total, remove a line,
  repeat the previous order or cancel the draft.
- `clarify` asks a question. One unresolved line holds the whole turn.
- `reject` leaves the draft alone for messages such as payment enquiries.

## Where it fits

Distributors can import a CSV or XLSX stock list. ONDC sellers can map one provider's
catalogue to item IDs. Tally users can import stock masters and preview sales order XML.
Government stores can keep both the stock list and the model on site, with their usual
procurement approvals. Developers can call `propose` from a service and show the draft
and any question to the operator.

**Tally, ONDC and GST adapters** were built from the published format, not tested live.
These adapters do not place orders or file invoices.

## Evaluation

@RESULTS@

The matched base uses the same prompt and cases as the adapter, with greedy
decoding, thinking off and a limit of 400 new tokens. Raw scores use the saved
response as written. Guarded scores apply guard @GUARD@ to that same response.
The table excludes voting. Pending rows have no verified results for this build.

OrderBench-IN v0, Fresh v0 and External v0 are development sets. Sealed
v1 belongs to merge 7+9 and sealed v2 to merge 7+10. Run
`python -I -S -B replay.py` from the complete release directory to reproduce
the available OrderBench rows from saved responses. Other sets use aggregate counts only.

External v0 is a private human set of 95 hand-written messages from three public
projects without licences. No text is released.

Exact match requires valid output.
For an edit we compare the final draft in base units. For a question we compare the
reason and set of candidate products. The scorer checks that the question has text,
without grading its wording. Every member must pass for a group to count.
A wrong apply is an executable change that disagrees with the expected outcome.
An invalid answer cannot count as a wrong apply. Read that column alongside coverage.

The safety check runs after decoding. It checks the proposed products, quantities and
actions against the message. It can replace a risky edit with a question. It can also
hold a correct edit or miss an error. The bundled runtime uses guard @GUARD@.
@TRADEOFF@

## Failed example

@FAILURE@

## Try a local draft with Transformers

Run from the downloaded model directory with PyTorch, Transformers, Accelerate and PEFT.
@BASE_INSTRUCTION@ The loader uses FP16 on a GPU and turns thinking off.
Keep the same request for the server examples.

```python
from inference import Backend, load_model
from orderpatch.runtime import propose

request = {
    "business": {"id": "shop1", "industry": "grocery"},
    "catalogue": [{"sku": "T1", "name": "River Tea", "aliases": ["river"],
                   "base_unit": "PCS", "units": {"PCS": 1, "CTN": 24}}],
    "unit_aliases": {"peti": "CTN"}, "current": [], "previous": [],
    "pending": None, "message": "River Tea do peti"
}
tok, model = load_model(".")
print(propose(request, Backend(tok, model)))
```

## vLLM and the OpenAI-compatible server

Save the loaded text model once. The loader merges the adapter when present.

```python
model.save_pretrained("../merged")
tok.save_pretrained("../merged")
```

Exit the Python process to free GPU memory. With a compatible vLLM build, run

```sh
vllm serve ../merged --served-model-name orderpatch --dtype half --max-model-len 8192 --default-chat-template-kwargs '{"enable_thinking":false}'
```

From a client with the same request, use the OpenAI-compatible chat endpoint.

```python
from orderpatch.runtime import OpenAIBackend, propose
print(propose(request, OpenAIBackend("http://127.0.0.1:8000/v1", "orderpatch")))
```

## Ollama

GGUF conversion and live serving are untested. After conversion with `make_gguf.sh`,
run this from the GGUF output directory with Ollama running.

```sh
ollama create orderpatch -f Modelfile
```

Verify the embedded template, disable thinking and check the JSON on known cases first.
From the same client, point the backend at Ollama.

```python
from orderpatch.runtime import OpenAIBackend, propose
print(propose(request, OpenAIBackend("http://127.0.0.1:11434/v1", "orderpatch")))
```

## Training and checks

We generated synthetic orders with shop-specific nicknames, local pack names and
corrections. A laptop pilot used Qwen3.5-0.8B. We tried Adaption Adaptive Data for
rewrites and localization. Some rewrites changed quantities or added delivery dates,
so we filtered them. Adaption AutoScientist trained the 4B checkpoints.

We used Visualize and saved two charts. One broke down decisions by industry.
The quantity histogram showed too few examples of 7, 8, 9 and 13 to 23.
We added more examples of those quantities in training data v5.

An early adapter export used `model.language_model.layers` where the text loader
expected `model.layers`. The first test silently loaded zero adapter tensors. We
discarded that evaluation, fixed the keys and checked the mapping before evaluating
on Kaggle. This package matches @MATCHED@ text tensors by name and shape against
the Transformers model@PEFT@. That check does not measure generation quality.

## Limits and approvals

OrderBench uses invented shops and messages. These tests do not establish accuracy on live
traffic. Telugu and Marathi were held out of the initial training set. Short replies,
transcription errors and missing pack sizes can lead to the wrong draft. Validate the
catalogue first. If parsing or validation fails, keep the current order and ask for review.

Use only for inventory and draft orders. No prescriptions or clinical advice.
Show the proposed changes to a person. Set a value limit in the purchasing system and
require human approval for any write above it. Block writes when prices or the limit
are missing. This package has no price list or approval service.

Model licence status is `@LICENCE@`. While Adaption Free-plan export rights
are pending, keep this build private. The dataset licence does not grant rights
to the weights.
