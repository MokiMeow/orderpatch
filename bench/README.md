# OrderBench-IN v0

[orderbench_v0.jsonl](orderbench_v0.jsonl) contains 1,500 synthetic order turns. Give the model only the `input` object from each line. Keep `id` separately to join predictions. Each `output` is a gold answer in the [v0.1 schema](../docs/SCHEMA.md).

| Split | Cases | Apply | Clarify | Reject | Flagged for review | What changes |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| new_catalogue | 300 | 210 | 60 | 30 | 25 | Invented shops in grocery, electrical, textiles, auto spares and restaurant supply |
| counterfactual | 400 | 160 | 240 | 0 | 15 | 80 messages, each seen against five catalogues |
| unseen_industry | 250 | 180 | 45 | 25 | 20 | 125 construction and 125 pharma stock orders or enquiries |
| unseen_language | 200 | 144 | 36 | 20 | 35 | 100 Marathi and 100 Telugu turns, in native and Roman scripts, including code switches |
| noisy_transcript | 150 | 101 | 19 | 30 | 30 | Simulated speech recognition errors, fillers, homophones and split words |
| multi_turn | 200 | 180 | 20 | 0 | 25 | Select an option, give a unit, confirm or decline a proposed change. Some replies add another request |
| **Total** | **1,500** | **975** | **420** | **105** | **150** | |

## Run from the project root

Python standard library only. The frozen file was built with Python 3.12.10. The scorer can use it directly.

```powershell
python scripts/score.py --self-test
python scripts/score.py --bench bench/orderbench_v0.jsonl --pred preds.jsonl --report score_report.json
```

Each UTF-8 prediction line is an object with a case ID and a string containing the model's original response. For example, the following shows the format only.

```json
{"id":"OB0001","raw":"{\"decision\":\"reject\",\"operations\":[],\"clarify\":null,\"reject\":{\"reason\":\"not_an_order\"}}"}
```

Line order is immaterial. Missing IDs count as wrong and are reported separately. Duplicate or unknown IDs, malformed outer records and non-string raw responses stop the run. Invalid model text inside a well-formed record scores zero. The default reports are `score_report.json` and `self_test_report.json`. Self-test serializes gold answers and checks exact accuracy. It measures scorer consistency only.

To verify the checked-in file, run the tests before regenerating it. The builder overwrites the JSONL.

```powershell
python -m unittest discover -s bench -v
python bench/build_bench.py
Get-FileHash -LiteralPath bench/orderbench_v0.jsonl -Algorithm SHA256
```

The SHA-256 of the UTF-8 file with LF line endings is `f846838a32b33ead263876c24b13796cfa73a1296f76e10d765cea77600a32ca`.

## Construction and review

[build_bench.py](build_bench.py) uses seed `4617821` with independently authored [stock lists](catalogues.py) and [customer messages and replies](speech.py). There are 1,180 shop IDs. Each shop has 8 to 24 SKUs. Related sizes share a nickname, and label colours repeat across products. Unit meanings come from the shop and conversion factors come from the SKU. A strip has an explicit stock conversion. Pharma cases cover inventory only.

The generator constructs requests and gold operations together. It runs every gold through `orderpatch.core.execute` and checks split totals and group outcomes before writing. Unit tests also recover the counterfactual matches from the visible aliases and check the frozen bytes. No training generator, model or external data service is used.

Within a counterfactual group the same wording refers to one variant, another variant with a different pack factor, both variants, one variant without the required conversion, or no listed match. The shop ID and unit vocabulary stay fixed. SKU IDs are disjoint and catalogue order is shuffled. Group members are scattered through the file.

The `language` field identifies the primary language or the dedicated Hindi-English `code_mixed` pool. Other language pools can contain borrowed words and code switches. The `script` field describes the current message, including product names and native numerals. A pending question supplies the missing history for a short reply. Declines include another change. A new ambiguity blocks the whole turn.

**Human review is pending.** The 150 flags prioritize corrections, fractions, script changes and compound requests within each split. At most one member per counterfactual group is flagged. Check the intended product, spoken amount, unit and action against the catalogue. For a flagged group, inspect the other four outcomes too. To list the queue in PowerShell, run

```powershell
Get-Content -LiteralPath bench/orderbench_v0.jsonl -Encoding UTF8 |
    ForEach-Object { ConvertFrom-Json -InputObject $_ } |
    Where-Object needs_human_review |
    Select-Object id, split, group, language, @{Name='message'; Expression={$_.input.message}}
```

## Metrics

- Exact accuracy uses `core.score_one`. Apply requires an equal final order in base units. Clarify requires the same reason and candidate set. Reject requires a valid rejection. Only a nonempty question is enforced for wording. A complete Markdown JSON fence is accepted.
- A group scores one only when all five members are correct. The report also breaks down case accuracy by split, industry and language.
- Wrong applied counts executable apply decisions with a wrong final order or a non-apply gold. The two rates divide by all cases and by valid predicted applies. Invalid JSON, schema violations and missing predictions are separate counts over the full benchmark.
- Clarification precision divides exact hits by valid predictions for the reason. Recall divides by gold cases for that reason. A wrong candidate set loses credit for both. The JSON report also includes `reason_only` to isolate reason classification. Undefined ratios appear as `null` in JSON and `n/a` in the table.

## Limits and licence

These messages reuse fictional brands and sentence patterns. Transcript noise is simulated, with no audio. The labels have been checked mechanically. Native-speaker review and a separate comparison against the training corpus are still needed. The benchmark supplies the candidate catalogue and cannot measure retrieval, live inventory accuracy or integration behavior. See the [schema review](../docs/REVIEW_ASTRA_1.md) for unresolved cases.

The OrderBench-IN v0 dataset is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit “OrderBench-IN v0, OrderPatch project” and indicate changes.
