# OrderPatch-4B | Merge 7+10

**Merge 7+10 passed all three checks on sealed fresh v2.** Guard v3.5
left 230/300 exact answers (76.7%) and four wrong edits (1.33%).
The targets were at least 225 exact and at most five wrong. Raw exact
was 229 against 28 for the untrained base, a gain of 201 against a
required 45. The guarded merge passed 8/10 groups and the guarded base 0/10.

OrderPatch turns a customer's message into a proposed change to a shop's order draft.

Distributors and stockists can review quantities in stock units. Tally users and
ONDC sellers can preview exports. Government stores can keep orders on site.
Developers can use the CLI or Python runtime. OrderPatch handles neither
pricing nor payments. It never submits an order. Image mode is experimental.

The model proposes an edit, asks a question or rejects a non-order.
Code validates the answer and converts packs using each product's catalogue entry.
Guard v3.5 can veto a risky edit and ask the buyer to confirm. On a hold,
rejection or invalid reply, keep the current draft. Review every change.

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

See the [review CLI and simulation](evidence/README.md#review-a-proposed-edit)
for the approval step and a line-by-line error audit. The
[evidence guide](evidence/README.md) also links the synthetic training
sample, five-shop example and overlap checks. See the
[platform evidence](../docs/PLATFORM_EVIDENCE.md) for the training comparisons.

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
See the [full transcript](../demo/TRANSCRIPT.txt).

For a live demo with an already configured local server, run
`python -m orderpatch demo`. It expects llama-server at `http://127.0.0.1:8080/v1`.
Use `--base-url` and `--model` for another OpenAI-compatible chat API.
The capture script sends synthetic demo prompts to that endpoint. It refuses
to replace the bundled recording.
See [the demo guide](../demo/README.md).

## Connect a shop

| Step | Supported input or output |
|---|---|
| Import | CSV, Excel (XLSX), Tally XML or JSON stock masters, ONDC items for one provider |
| Propose | Local Transformers or an OpenAI-compatible API such as llama.cpp or Ollama |
| Export after review | CSV, Tally Sales Order XML, ONDC order items, GST e-invoice item lines |

Tally, ONDC and GST adapters were built from the published format, not tested live.
Excel support reads workbook files offline. GST output is a fragment. Use the billing
system for prices, taxes and filing. The local FastAPI service exposes
`/v1/catalogue/import`, `/v1/orders/propose` and `/v1/orders/export`.
Keep it on loopback. The model endpoint receives the catalogue and order context.
See [field mappings and API examples](../docs/INTEGRATIONS.md).

For llama.cpp, serve a compatible GGUF with thinking off. For Ollama,
place the GGUF beside [Modelfile](Modelfile) as `orderpatch.gguf` and run
`ollama create orderpatch -f Modelfile` there. Check the template on known
orders. The private adapter package does not include GGUF weights.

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

## Where review matters

On the [same 1,500 IDs](evidence/README.md#same-1500-orderbench-in-v0-ids),
rules got 492 exact and strict base got 43. Repairing the base output
format raised that to 392. Merge 7+10 got 1,286 raw and 1,312 guarded.

OrderBench uses synthetic shops. We used it, fresh v0 and the private human
messages for development. None measures live shop traffic.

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

Q4_K_M lost nine answers on this model, so only Q8_0 and Q6_K are offered. They are built by `make_gguf.sh` from the adapter; download links are listed with the release. 40 cases is a small sample.

* Merge 7+10 Q8_0 GGUF SHA-256: `d91bbd53af0990a79f0c408a9b62e20bd57c06a12e18a797e3f833a91ce42bc0`. Q6_K: `6c6910f17419948992964290bfa9115d2de5f91225ca14290bea89fe1e031503`.
* Merge 7+10 demo recording SHA-256: `51fd043e383bf5c10ccd72f52d320bab71090afc63185baa439ba4b36e295f18`.

## How we chose the adapter

Adaption AutoScientist trained LoRAs on synthetic messages. Adaptive Data
pilots changed some quantities and added dates. We rejected rewrites that
changed meaning and checked uploaded prompt and answer pairs.

Runs 1 and 2 used data v2 and v3. Run 3a used two epochs on v3.
Adaption Visualize showed too few 7s, 8s and 9s in v4 and almost no 13s,
14s, 17s or 19s. Run 5 used v5 with more balanced quantities.
Run 6 used three epochs on v5. Both 3a and 6 showed signs of overfitting.
Fresh v0 accuracy fell against their one-epoch comparisons.

Run 7 added bare counts in v6. Run 8 used v7 to contrast counts with sizes
and unsupported units. Run 9 used v8 with noisier wording. Run 10 used v9.
The exact linear merge combines the scaled LoRA changes from runs 7 and 10
on `Qwen/Qwen3.5-4B` at 0.5 each. Its rank is 32 and alpha is 64.

The [frozen rule](../docs/REVIEW_ASTRA_27.md) required under 2% wrong
applies on each development set and 55/80 complete OrderBench groups.
Guarded exact floors were 1,245 on OrderBench, 225 on fresh v0 and 57 on
private messages. The round 2 table above shows how the remaining candidates
ranked. See the [model card](MODEL_CARD.md) for the earlier selection.

## Reproduce the private build

Use the project root and the local build environment. It needs Python 3.11+,
PyTorch, Transformers, PEFT, Accelerate, safetensors, the cached Qwen config
and [server dependencies](../server/requirements.txt). Pick a new or empty
output directory. The builder runs offline and never uploads.

```powershell
.venv/Scripts/python.exe -B release/collect_results.py --adapter runs/merge710_adapter --base-pred runs/kaggle_fast3/qwen4b_base_fast.jsonl --bench-pred runs/bench_merge710.jsonl --heldout docs/RESULTS.md --results runs/final_results.json --update-docs
.venv/Scripts/python.exe -B release/build_release.py --results runs/final_results.json --out release/out_check --public
.venv/Scripts/python.exe -I -S -B release/out_check/replay.py --compare
.venv/Scripts/python.exe -B release/check_package.py release/out_check --public
```

The first command updates the tables in both release documents. Omit
`--update-docs` to collect without writing Markdown. Use the exact adapter,
matched base and OrderBench v0 predictions shown above. The collector checks
hashes and all 1,500 IDs. It reads only [logged counts](../docs/RESULTS.md)
for fresh v0, historical v1, sealed v2 and the private set. A different adapter or prediction
pair cannot use that log. The builder rejects stale card tables. The
final build also needs the pinned `runs/rules_preds.jsonl` baseline
and the evidence files in this directory. The builder runs the
five-way comparison, overlap check and simulation offline.

The last command checks the file inventory, both archives and restricted
case markers. It traces the JSONL files to allowed sources without reading
private examples. It cannot detect arbitrary paraphrases or unmarked copies
of unknown messages. The manifest records the Q8_0 GGUF and demo recording hashes.

### Repeating the historical simulation with merge 7+9

CPU replay uses saved answers. To repeat inference in the source tree
with the cached Qwen base, CUDA and bitsandbytes, use new file names.
The inference tool resumes an existing output by ID. Keep the original
replies separate. Precision, hardware and software can affect generation.

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:HF_HOME = "$PWD/.cache/hf"
$env:USE_HUB_KERNELS = "NO"
$env:TVM_FFI_DISABLE_TORCH_C_DLPACK = "1"
.venv/Scripts/python.exe -B release/evidence/study.py --inputs .cache/review_inputs.jsonl
.venv/Scripts/python.exe -B baselines/hf_infer.py --model Qwen/Qwen3.5-4B --adapter runs/merge79_adapter --bench .cache/review_inputs.jsonl --out .cache/review_replies.jsonl --load-4bit --batch 4 --max-new 400
.venv/Scripts/python.exe -B -c "from pathlib import Path; from release.evidence.study import simulate; r=simulate(Path('.cache/review_replies.jsonl')); del r['details']; print(r)"
```

### Packaged files

Keep the complete output together. It includes the HF model and benchmark
directories, Kaggle model, dataset and notebook, a manifest and the saved
OrderBench responses. From that directory, `python -I -S -B replay.py`
checks hashes and repeats the scoring without loading a model. Only
OrderBench-IN v0 is bundled. The Kaggle dataset carries its own copy of
the predictions, scorer and guard. Run the notebook with GPU and internet
off to verify every OrderBench score. For optional raw generation on a
50-case sample, attach the model, enable GPU and internet, follow the
dependency instructions and set `RUN_GPU = True`.

## Licence

Code, adapter and GGUF files: Apache-2.0, the same licence as the Qwen3.5-4B base model.
The adapter was trained with Adaption AutoScientist on the Free plan. Adaption has not yet
confirmed its export terms in writing; this card will change if they require it.
OrderBench-IN data is CC BY 4.0. The open split built from other authors' data keeps each
source's own licence (Apache-2.0 or MIT; real product names from Open Food Facts under ODbL).
