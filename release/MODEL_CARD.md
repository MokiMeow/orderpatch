---
base_model: Qwen/Qwen3.5-4B
library_name: peft
license: apache-2.0
language: [en, hi, kn, ta, te, mr]
tags: [text-generation, structured-output, india, order-understanding, adaption, autoscientist, lora]
---

# OrderPatch-4B

Code: [GitHub](https://github.com/MokiMeow/orderpatch) | Offline: [GGUF builds](https://huggingface.co/aioas/orderpatch-4b-GGUF) | Benchmark: [OrderBench-IN](https://huggingface.co/datasets/aioas/orderbench-in) | Reproduce: [Kaggle notebook](https://www.kaggle.com/code/mohithdwd/orderpatch-replay)

A shop gets "bhaiya do peti Parle-G aur ek Surf bhejo" on WhatsApp. OrderPatch reads it
with that shop's own catalogue and current order, then proposes the exact order change,
asks the buyer a question when something is unclear, or ignores messages that are not orders.
Code checks every line before a person approves it.

| Test (both models behind the same safety check) | OrderPatch-4B | Untrained Qwen3.5-4B |
|---|---:|---:|
| 300 sealed cases, written independently and opened once | 230 correct (76.7%), 4 wrong edits | 28 correct (9.3%), 1 wrong edit |
| OrderBench-IN, 1,500 cases | 1,312 correct (87.5%), 6 wrong edits | 47 correct (3.1%), 1 wrong edit |

Six languages (English, Hindi, Kannada, Tamil, Telugu, Marathi, plus mixed),
7 industries in OrderBench-IN and 12 in the sealed set, with OrderBench shop catalogues that do not appear in the training prompts (checked for v6 and v9).

Internal name of the shipped adapter: merge 7+10 (an equal-weight merge of AutoScientist
runs 7 and 10). It passed all three targets fixed before the sealed test was opened:
at least 225 correct, at most 5 wrong, and at least 45 more than the base (it got 201 more).
It passed 8 of 10 shop groups there; the base passed 0.

OrderPatch turns a customer message and a shop catalogue into a draft order edit for a person to review.

Distributors and stockists can check pack sizes before dispatch. ONDC sellers
and Tally users can preview order lines. Government stores can run the text
model locally and keep their approval process. Developers can embed the same checks.
OrderPatch does not set prices, take payments or place orders. Image mode is experimental.

## How a draft changes

The model reads the catalogue, current draft, previous order and any pending
question. It can propose an edit (`apply`), ask the buyer (`clarify`) or
leave a non-order alone (`reject`). One unresolved item holds the whole turn.

Code validates the proposal and converts units using the selected product's
pack size. Two cartons can mean 48 pieces at one shop and 24 at another.
Guard v3.5 checks the products, quantities and actions against the message.
It can veto an edit and ask a question. Keep the old draft on a hold or an
invalid response. Require a person to approve the new draft before any write.

The [review CLI](evidence/README.md#review-a-proposed-edit) shows old
and proposed totals in base units, the difference and any buyer question.
From the unpacked model directory, try
`python -X utf8 -m orderpatch review evidence/request.json evidence/reply.json --save approved.json`.
Only typing `APPROVE` creates a new draft file.
In a historical merge 7+9 [simulation on 100 new drafts](evidence/README.md#simulated-review-effort),
assisted review touched 293 lines versus 556 for a perfect manual rebuild.
Accepting the 85 executable proposals without corrections left 46 wrong
lines in 16 drafts. Another 15 drafts remained unresolved. This used
a 4-bit base. No human timing or merchant outcomes were measured.

## Quick start

Use Python 3.11 or later from the project root or the unpacked model directory.
These commands use fixed replies and run offline.

```sh
python -X utf8 -m orderpatch --help
python -X utf8 -m orderpatch "River Tea 2 cartons" --catalogue examples/catalogue.csv --fixture examples/reply.json
python -X utf8 -m orderpatch demo --replay demo/recorded.jsonl
```

Expect 48 pieces of SKU `001`. The CLI needs only Python. To install the
runtime from an unpacked HF directory, run `python -m pip install .`.
The adapter stays in that directory. The optional `server` and `inference`
extras install the FastAPI and local model dependencies respectively.

## Recorded demo

The bundled demo replays raw replies captured with vLLM on 8 synthetic messages. Merge 7+10 and merge 7+9 produced byte-identical recordings (SHA-256 51fd043e...e295f18).
All 8/8 decisions matched. That count checks only the decision type. Both
clarification questions came out in Kannada for Hinglish messages. The
transcript preserves the original wording. Replay now shows English templates
for those two questions because the scripts differ. Check the buyer's language
before sending a question. The soap correction changes
6 pieces to 24. Review the export previews under `demo/out/`.

For the separate hand-written test fixture, use
`python -X utf8 -m orderpatch demo --replay demo/fixture.jsonl`.

```text
Offline replay from demo/recorded.jsonl
op-prompt-2 | guard v3.5 | Tally/ONDC/GST previews are built from the published format, not tested live.

[counter] bhai sabun 6, scrub 3, namak 4 bhej dena
  Decision apply (expected apply)
  Draft
    S01  Mivlo Bath Soap  6 PCS
    S02  Mivlo Scrub Pad  3 PCS
    G05  Tavuno Salt Pouch  4 PCS

[correction] arre sorry, sabun total 2 dozen kar do
  Decision apply (expected apply)
  Draft
    S01  Mivlo Bath Soap  24 PCS (was 6)
    S02  Mivlo Scrub Pad  3 PCS
    G05  Tavuno Salt Pouch  4 PCS

[kannada] ಸರ್ ಅಕ್ಕಿ ೩ ಕೆಜಿ, ಸಕ್ಕರೆ ೨ ಕೆಜಿ ಕಳಿಸಿ
  Decision apply (expected apply)
  Draft
    G01  Tavuno Rice  3 KGS
    G04  Tavuno Sugar  2 KGS

[joined] atta 2kg, tel 5ltr pls
  Decision apply (expected apply)
  Draft
    G02  Tavuno Wheat Flour  2 KGS
    G03  Tavuno Sunflower Oil  5 LTR

[packs] soda 2 peti, coffee 1 carton, chawal 1 bori bhejo
  Decision apply (expected apply)
  Draft
    B01  Zunelo Lime Soda  24 PCS
    T03  Pivaro Coffee Jar  24 PCS
    G01  Tavuno Rice  25 KGS

[absent] bhai 3 coconut broom bhejna kal
  Decision clarify (expected clarify)
  Ask buyer  coconut broom ಪಟ್ಟಿಯಲ್ಲಿ ಇಲ್ಲ. ಬದಲಿಗೆ ಏನು ಬೇಕು?
  Empty draft

[size] pivaro chai 2 carton chahiye
  Decision clarify (expected clarify)
  Ask buyer  ಇವುಗಳಲ್ಲಿ ಯಾವುದು ಬೇಕು: Pivaro Tea 250g, Pivaro Tea 500g?
  Empty draft

[receipt] bhai payment kar diya, receipt mila?
  Decision reject (expected reject)
  Empty draft

8/8 decisions matched expectations.
```

## Text results

An independent session wrote fresh v2. A blind second reader agreed on
300/300 labels. The evaluator opened it once after selection for the
winner and matched base. It is now spent. The earlier winner, merge 7+9,
scored 222/300 guarded on sealed v1 and missed 225 by three. The two
sets differ, so the change in counts cannot measure a model gain.

A **wrong apply** is a valid edit that would leave the wrong draft or change
an order that should stay untouched. The main rate divides by all cases.
Invalid answers count as misses and never count as wrong applies.
The untrained base had 257 invalid answers on fresh v2.

We scored Qwen3.5-4B without an adapter and merge 7+10 on matching inputs.
Both used `op-prompt-2`, greedy decoding, thinking off and up to 400 new tokens.
Raw scores use the original response. Guarded scores use v3.5 on that response.
Exact means the final draft in base units matches, the clarification reason
and candidate set match, or the rejection is correct. We do not grade question wording.

<!-- scores -->
| Set | System | Exact | Wrong applies / all |
|---|---|---:|---:|
| Sealed fresh v2 | Base raw | 28/300 (9.3%) | NR |
| Sealed fresh v2 | Base + v3.5 | 28/300 (9.3%) | 1/300 (0.33%) |
| Sealed fresh v2 | 7+10 raw | 229/300 (76.3%) | NR |
| Sealed fresh v2 | **7+10 guarded** | 230/300 (76.7%) | 4/300 (1.33%) |
| OrderBench-IN v0 | Base raw | 43/1500 (2.9%) | 28/1500 (1.87%) |
| OrderBench-IN v0 | Base + v3.5 | 47/1500 (3.1%) | 1/1500 (0.07%) |
| OrderBench-IN v0 | 7+10 raw | 1286/1500 (85.7%) | 136/1500 (9.07%) |
| OrderBench-IN v0 | **7+10 guarded** | 1312/1500 (87.5%) | 6/1500 (0.40%) |
| Fresh v0 | Base raw | 22/300 (7.3%) | 13/300 (4.33%) |
| Fresh v0 | 7+10 raw | 244/300 (81.3%) | NR |
| Fresh v0 | **7+10 guarded** | 235/300 (78.3%) | 3/300 (1.00%) |
| Private human-written | Base raw | 8/95 (8.4%) | 3/95 (3.16%) |
| Private human-written | 7+10 raw | 68/95 (71.6%) | NR |
| Private human-written | **7+10 guarded** | 64/95 (67.4%) | 1/95 (1.05%) |
| Historical sealed fresh v1 | Base raw | 25/300 (8.3%) | NR |
| Historical sealed fresh v1 | Base + v3.5 | 28/300 (9.3%) | NR |
| Historical sealed fresh v1 | 7+9 raw | 230/300 (76.7%) | 47/300 (15.67%) |
| Historical sealed fresh v1 | **7+9 guarded** | 222/300 (74.0%) | 3/300 (1.00%) |

NR means the results log gives no count. It also lacks guarded base rows for fresh v0 and the private set.
On sealed v2, the guarded merge passed 8/10 (80.0%) groups
against 0/10 (0.0%) for the guarded base.

The 95 private messages are a development set. No text is released.
The 95% Wilson intervals are 61.8% to 79.7% for raw exact and
**57.4% to 76.0% for guarded exact**. For guarded wrong applies,
the interval is 0.2% to 5.7%.
These intervals assume independent cases. Related messages and model selection add uncertainty.

### Selection round 2

Guarded exact / wrong edits on the development sets. Groups require every case to pass.

| Candidate | OrderBench / 1500 | Fresh v0 / 300 | External / 95 | Groups / 80 |
|---|---:|---:|---:|---:|
| Merge 7+10 | 1312 / 6 | 235 / 3 | 64 / 1 | 59 |
| Merge 7+9 | 1292 / 12 | 232 / 3 | 62 / 1 | 58 |
| Merge 5+7 | 1309 / 11 | 230 / 4 | 60 / 1 | NR |
| Run 10 | NR | 228 / 2 | 57 / NR | NR |
| Run 11 (9B) | NR | 231 / 7 | 59 / 2 | NR |

Run 11 exceeded the 2% safety limit. Its adapter config said 4B but the weights were 9B.
Run 10 missed the private band (at least 59). Merge 5+7 missed the fresh band (at least 232).
Both finalists had a worst wrong-edit rate of 1/95. Merge 7+10 won on groups, 59 against 58.
It also passed 7/10 (70.0%) groups on fresh v0. Sealed sets did not enter the ranking.

### OrderBench-IN v0 by split

Data v9 added Marathi and Telugu. The split named ‘Unseen language’ is no longer
unseen for run 10 or merge 7+10.

| Split | Base raw exact | 7+10 raw exact | 7+10 guarded exact | Wrong raw / all | Wrong guarded / all |
|---|---:|---:|---:|---:|---:|
| New catalogue | 13/300 (4.3%) | 251/300 (83.7%) | 263/300 (87.7%) | 30/300 (10.00%) | 2/300 (0.67%) |
| Counterfactual | 2/400 (0.5%) | 374/400 (93.5%) | 375/400 (93.8%) | 2/400 (0.50%) | 0/400 (0.00%) |
| Unseen industry | 16/250 (6.4%) | 220/250 (88.0%) | 226/250 (90.4%) | 19/250 (7.60%) | 1/250 (0.40%) |
| Unseen language | 2/200 (1.0%) | 147/200 (73.5%) | 155/200 (77.5%) | 45/200 (22.50%) | 0/200 (0.00%) |
| Multi-turn | 5/200 (2.5%) | 170/200 (85.0%) | 171/200 (85.5%) | 23/200 (11.50%) | 0/200 (0.00%) |
| Noisy transcript | 5/150 (3.3%) | 124/150 (82.7%) | 122/150 (81.3%) | 17/150 (11.33%) | 3/150 (2.00%) |

Each OrderBench counterfactual group tests one message against five catalogues. All five must pass.
The base passed 0/80 (0.0%) groups. The merge passed
58/80 (72.5%) raw and 59/80 (73.8%) guarded.
The merge was weaker on Marathi and Telugu. It scored 77/100 (77.0%)
and 78/100 (78.0%) respectively with the guard.

The raw base returned 1,404 invalid answers. Of its valid edits, 28/53 (52.83%) were wrong.
The merge returned 34 invalid answers. Wrong edits fell from
136/989 (13.75%) of valid edits to 6/855 (0.70%).
The guard stopped 130 wrong edits and held 4 correct ones.
<!-- /scores -->

OrderBench-IN v0 uses synthetic shops. The team used that set, fresh v0
and the private human-written messages during development. Fresh v2
was reserved for the final check of merge 7+10. None of these sets measures live shop traffic.
In the complete private build, run `python -I -S -B replay.py` from its root.
The Kaggle notebook reproduces the same scores from the attached dataset
on CPU with internet off. The optional GPU sample generates new raw replies.
Other text scores come from aggregate counts in the project's `docs/RESULTS.md`.

Run `python -I -S -B replay.py --compare` at the complete release root
for the [five-way comparison](evidence/README.md#same-1500-orderbench-in-v0-ids).
Rules got 492/1,500 exact. Repairing the base format raised its count
from 43 to 392. The raw merge got 1,286 and the guarded merge 1,312. The
[five-shop example](evidence/README.md#one-message-across-five-shops)
shows why two shops need different totals and a third needs a different question.

## Failed examples

- **Add or set.** OB0548 started with six packs. The buyer asked for four
  more boxes of 50. Merge 7+10 proposed 200 packs instead of 206. Five of
  the six wrong edits after the guard confused an increment with a total.
- **Missing or ambiguous.** In 19 cases the guard let a question about
  competing products stand when the product was absent. In OB0535 both
  offered brands differed from the one requested.
- **Correct edit held.** OB1186 said “add ate pieces” in a noisy transcript.
  The model proposed eight. The guard asked for confirmation.

The guard cost nine exact answers on fresh v0 and four on the private
set, net. It gained one on sealed v2. Review every proposed change.

## Orders written by other people (OrderBench-IN open v1)

Our own tests were written by our generator or by sessions that knew our format. To check how the
model handles other people's writing, we converted 441 orders from three openly licensed datasets by
other authors: dhai (Apache-2.0), adityak2375 kirana-orders-code-mixed (MIT) and KiranaVaani (MIT),
with real Indian brand names and pack sizes from Open Food Facts (ODbL). Labels come from the original
authors; rows we could not map without guessing were dropped and logged. These are other people's
generated orders, not real shop traffic. See `bench/OPEN_SPLIT.md`.

We split the set in half by a hash of the case id. The guard was revised (v3.5) using the dev half
only; the test half below was not used for any change. The revision changed no score on OrderBench,
fresh v0, the human-written set or sealed fresh v2.

| Open test half (212 cases) | Correct | Wrong edits applied |
|---|---|---|
| Untrained Qwen3.5-4B, raw | 22 (10.4%) | 16 |
| Untrained Qwen3.5-4B + guard | 25 (11.8%) | 0 |
| OrderPatch-4B, raw | 96 (45.3%) | 51 |
| **OrderPatch-4B + guard v3.5** | **104 (49.1%)** | **1** |

By source (guarded): adityak2375 48/92, dhai 38/88, KiranaVaani 18/32. This is the weakest result we
have and we report it as is. The main misses are Hindi phrasing our data under-covers: "do" meaning
"give" read as 2, "dhaai paav" (625 g) read as 2.25 kg, and "nikaal ke rakhna" (keep aside) read as a
removal. The guard turns most of these into questions rather than wrong edits.

## Image orders (experimental)

On 150 rendered OrderBench chats, slips and notes, the untouched base vision model
first copied the text, then OrderPatch read the copy. The guard checks the copy,
so it can miss a transcription error.

| Image path | Exact | Wrong edits |
|---|---:|---:|
| Direct image reading (merge 7+9) | 63/150 (42.0%) | 49 |
| Two steps, merge 7+9, guarded | 91/150 (60.7%) | 2 |
| Two steps, final merge 7+10, raw | 99/150 (66.0%) | 19 |
| Two steps, final merge 7+10, guarded | 94/150 (62.7%) | 1 |

Final model, two steps, guarded exact by language: English 30/33, mixed 18/22, Hindi 18/27,
Marathi 7/11, Tamil 10/24, Kannada 8/24, Telugu 3/9. These are rendered images, not phone photos. Reading Indian scripts from images
is the weak step. Check the original image before approving any draft. This package serves text.

## Earlier voice and offline checks (merge 7+9)

With Whisper large-v3-turbo, all seven synthetic voice clips scored
correctly. Three were non-orders. That voice check used merge 7+9, not the final model.

## Offline files (final merge 7+10, llama.cpp on CPU, first 40 fresh v0 cases)

| File | Size | Exact / 40 | Wrong edits | Same answer as full precision |
|---|---:|---:|---:|---:|
| Full precision (vLLM) | | 36 | 2 | |
| Q8_0 (recommended) | 4.5 GB | 36 | 2 | 39 / 40 |
| Q6_K | 3.5 GB | 35 | 2 | 36 / 40 |
| Q4_K_M (not shipped) | 2.7 GB | 27 | 4 | 25 / 40 |

Q4_K_M lost nine answers on this model, so only Q8_0 and Q6_K are offered. They are built by `make_gguf.sh` from the adapter; download them from [aioas/orderpatch-4b-GGUF](https://huggingface.co/aioas/orderpatch-4b-GGUF). 40 cases is a small sample.

* Merge 7+10 Q8_0 GGUF SHA-256: `d91bbd53af0990a79f0c408a9b62e20bd57c06a12e18a797e3f833a91ce42bc0`. Q6_K: `6c6910f17419948992964290bfa9115d2de5f91225ca14290bea89fe1e031503`.
* Merge 7+10 demo recording SHA-256: `51fd043e383bf5c10ccd72f52d320bab71090afc63185baa439ba4b36e295f18`.

## Training

Adaption AutoScientist trained LoRAs on synthetic order messages.
Adaptive Data pilots exposed rewrites that changed numbers, switched languages
or added dates. We excluded meaning-changing rewrites and checked raw uploads
against the original prompt and completion pairs.

Inspect [500 synthetic v9 rows](evidence/sample_v9.jsonl), the
[generation recipe](evidence/README.md#training-sample-and-recipe),
[overlap script](evidence/overlap.py) and [output](evidence/overlap.json).
The [blind-review notes](evidence/BLIND_REVIEW.md) separate the original
label errors from the later v8 and v9 aggregates. The
[platform evidence](../docs/PLATFORM_EVIDENCE.md) gives the v4 and v5
quantity counts, a rejected rewrite and the AutoScientist run decisions.

| Run | Data | What changed |
|---|---|---|
| 1 | v2 | Trained on 12,000 rows. An early loader matched no adapter tensors. We discarded those scores and fixed the key names. |
| 2 | v3 | Trained on 16,000 rows with the same one-epoch recipe. |
| 3a | v3 | Rank 64 and two epochs lowered evaluation loss. Fresh v0 exact fell from 76.3% to 74.7%. |
| 5 | v5 | Balanced quantities after Adaption Visualize showed too few 7s, 8s and 9s and almost no 13s, 14s, 17s or 19s in v4. |
| 6 | v5 | AutoScientist chose three epochs after three iterations. Fresh v0 fell to 75.0% from run 5's 80.0%. |
| 7 | v6 | Added counts without unit words. The model sometimes mistook sizes or prices for counts. |
| 8 | v7 | Added contrasting examples to separate counts from sizes and unsupported units. |
| 9 | v8 | Added noisy wording and transcription errors. |
| 10 | v9 | Added Marathi and Telugu in both native and Roman scripts. |
| 11 | v8 | Tested Qwen3.5-9B. Seven wrong fresh v0 edits failed the safety gate. |

Runs 3a and 6 showed signs of overfitting to the generator. Runs 7 and 10
each used 21,000 rows, one epoch, rank 16, alpha 32 and learning rate 0.0001.
The final adapter is an exact linear merge of their scaled weight changes.
We fixed the weight at 0.5 for each before comparing scores. Concatenating the
factors preserves the scale at rank 32 and alpha 64. The source is `runs/merge710_adapter`.

### Round 1 history and the round 2 rule

The frozen rule required fewer than 2% wrong applies on each development set.
Guarded exact had to reach 1,245/1,500 on OrderBench, 225/300 on fresh v0
and 57/95 on private messages. At least 55/80 OrderBench groups had to pass.
Merges 5+7 and 7+9 cleared the gates. Both stayed within five correct answers
of the best private score and then within three of the best fresh v0 score.
The lower worst wrong-apply rate across the sets decided it.
Merge 7+9 had 1.05% against 1.33% for 5+7. Round 2 used the same rule.
The two finalists tied on that rate and 7+10 passed one more group.

## Local use and integrations

Import CSV, Excel (XLSX), Tally stock masters or one ONDC provider's catalogue.
Export reviewed lines as CSV, Tally Sales Order XML, ONDC order items or a GST
e-invoice item fragment. Tally, ONDC and GST adapters were built from the published format, not tested live.
The GST fragment lacks prices and tax totals. It cannot be filed on its own.

From the unpacked model directory, use PyTorch, Transformers, Accelerate and PEFT.
Cache `Qwen/Qwen3.5-4B` first or pass its local path as `base` to `load_model`.
The example requires a GPU that fits the FP16 model.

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

For a running OpenAI-compatible API, pass its `/v1` root and served model
name to `OpenAIBackend`. Disable thinking on the server. The endpoint receives
the catalogue and order context. Use a local endpoint for private orders.
For llama.cpp, load a compatible GGUF in llama-server. For Ollama, place
`orderpatch.gguf` beside `Modelfile` and run `ollama create orderpatch -f Modelfile`. Tested on 19 Dec 2026 with the official Ollama Linux build on Kaggle: the Q8_0 file scores 36 of 40 on the same fresh cases as llama.cpp, with 39 of 40 outputs identical (chat API with thinking off, and raw prompt).
The package includes the template only. Verify the chat template and responses
on known orders before use. The GGUF slice does not test a live API.

## Licence

Code, adapter and GGUF files: Apache-2.0, the same licence as the Qwen3.5-4B base model.
The adapter was trained with Adaption AutoScientist on the Free plan. Adaption has not yet
confirmed its export terms in writing; this card will change if they require it.
OrderBench-IN data is CC BY 4.0. The open split built from other authors' data keeps each
source's own licence (Apache-2.0 or MIT; real product names from Open Food Facts under ODbL).
