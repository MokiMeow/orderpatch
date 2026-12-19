# OrderPatch-4B and OrderBench-IN

A shop in India gets "bhaiya do peti Parle-G aur ek Surf bhejo" on WhatsApp. Someone has to work out
which products that means in this shop's catalogue, how many pieces "do peti" is here, and whether
anything is unclear. OrderPatch does that first pass: it reads the message with the shop's own
catalogue and current order, then proposes the exact order change, asks the buyer a question, or
ignores messages that are not orders. Code checks every line, and a person approves before anything
is written.

Built for the Adaptive Intelligence Challenge (Adaption Labs x HackCulture, December 2026).
The model was trained with Adaption's AutoScientist on data checked with Adaptive Data and Visualize.

| | Link |
|---|---|
| Model (LoRA adapter on Qwen3.5-4B) | [huggingface.co/aioas/orderpatch-4b](https://huggingface.co/aioas/orderpatch-4b) |
| Offline GGUF (Ollama, llama.cpp) | [huggingface.co/aioas/orderpatch-4b-GGUF](https://huggingface.co/aioas/orderpatch-4b-GGUF) |
| Benchmark | [HF dataset](https://huggingface.co/datasets/aioas/orderbench-in), [Kaggle dataset](https://www.kaggle.com/datasets/mohithdwd/orderbench-in) |
| Kaggle model | [kaggle.com/models/mohithdwd/orderpatch-4b](https://www.kaggle.com/models/mohithdwd/orderpatch-4b) |
| Reproduce every number | [Kaggle notebook](https://www.kaggle.com/code/mohithdwd/orderpatch-replay) |
| How it was built (article + diagrams) | [X article](https://x.com/smohiths/status/2134333284813557814), [on GitHub](docs/article/README.md) |

## Results

Both models run behind the same safety check.

| Test | OrderPatch-4B | Untrained Qwen3.5-4B |
|---|---:|---:|
| Sealed test: 300 cases written by an independent session, opened once | 230 correct (76.7%), 4 wrong edits | 28 (9.3%), 1 wrong edit |
| OrderBench-IN: 1,500 cases | 1,312 correct (87.5%), 6 wrong edits | 47 (3.1%), 1 wrong edit |
| Orders written by other authors (open split, 212 untouched cases) | 104 (49.1%), 1 wrong edit | 25 (11.8%), 0 wrong edits |

Without the check, the untrained model applies a wrong order change in about 4 of 10 cases.
OrderPatch with the check keeps wrong edits near 1%, and on orders written by other authors it gets
four times as many right as the untrained model. Full numbers are in the
[model card](release/MODEL_CARD.md) and the lab log in [docs/RESULTS.md](docs/RESULTS.md).

## What it handles

- Six languages and code-mixing: English, Hindi, Kannada, Tamil, Telugu, Marathi.
- Any catalogue given at run time, including pack sizes: two cartons can be 48 pieces in one shop and 24 in another.
- Corrections across turns ("make that 3", "cancel the Surf"), and questions when an order is unclear.
- Import from CSV, Excel, Tally and ONDC catalogues; export to Tally XML, ONDC, GST e-invoice lines and CSV.
- An OpenAI-compatible API server, a review CLI that needs typed approval, and offline GGUF builds.

## Try it

Python 3.11 or later. These run offline with recorded model replies, no GPU needed.

```sh
python -X utf8 -m orderpatch --help
python -X utf8 -m orderpatch "River Tea 2 cartons" --catalogue examples/catalogue.csv --fixture examples/reply.json
python -X utf8 -m orderpatch demo --replay demo/recorded.jsonl
python -X utf8 -m unittest discover -s tests -t .
```

To run the real model, see `release/inference.py` and the model card's quick start.

## How it was built

1. Generated training data from scenario templates over many shops and industries (`gen/`), with
   counterfactual groups: the same message, different catalogues, different correct answers.
2. Checked and rewrote it with Adaption's Adaptive Data, then used Visualize to find gaps
   (decisions by industry, quantity spread) and rebalanced the data.
3. Ran 12 AutoScientist training runs (11 on Qwen3.5-4B, one on Qwen3.5-9B), and picked the release with a rule fixed
   before the final scores came in: merge 7+10 (an equal-weight merge of runs 7 and 10).
4. Scored on a frozen benchmark, two independent fresh sets and a sealed set opened once.
   Labels were checked by blind readers; training data was checked for overlap with every test set.

## Layout

| Folder | What is in it |
|---|---|
| `orderpatch/` | Runtime: prompt, validation, unit conversion, safety guard, review, adapters |
| `gen/` | Training data generators |
| `bench/` | OrderBench-IN and the open split builder |
| `baselines/` | Rules baseline and inference scripts (Transformers, vLLM) |
| `scripts/` | Adaption client, audits, scoring, adapter fixes and merges |
| `server/` | OpenAI-compatible API |
| `release/` | Model card, release builder, package checks, evidence |
| `tests/` | Unit tests |

The sealed test sets stay private so the scores stay trustworthy; the generated training data is
not included.

## What's next

- More Hindi phrasing and photo orders in the next data round.
- A pilot with shops and distributors.

## Licence

Code and model: Apache-2.0, the same licence as Qwen3.5-4B. OrderBench-IN: CC BY 4.0. Rows in the
open split keep their source licences (Apache-2.0 and MIT).
