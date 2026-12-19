# What changed after the Adaption experiments

## Visualize

On 18 December, the v4 “Prompt decisions by industry” chart showed that
edits dominated every training industry. About 30% of prompts needed a
clarification and about 10% were non-orders. The second chart, “Operation
quantities from 1 to 20”, showed 175 sevens, 206 eights and 112 nines in
the chart sample. Neighbouring counts ranged from about 400 to 680.
Quantities 13, 14, 17 and 19 barely appeared.

![Adaption Visualize: decisions by industry in train v4](evidence/visualize_decisions_by_industry_v4.png)

![Adaption Visualize: operation quantities 1 to 20 in train v4. 7, 8 and 9 are under-represented; 13 to 19 barely appear.](evidence/visualize_quantities_v4.png)

We replaced the planned v4 run with a redraw. The v5 sampler tracked
accepted quantities by language, favoured underrepresented amounts and
kept extra weight on common counts such as 10 and 12. The gap closed
partly by reducing common counts. For example, 7 fell from 704 to 589
while 6 fell from 1,836 to 590. The v5 distribution was intentional.
It gives no estimate of how often customers order these amounts.

### Recount from the two complete training files

Each version has 21,000 rows. Count one quantity per add or set in the
gold completion, before pack conversion. This excludes numbers in
product names, prices and order history. From the source root, run
`python -B -c "from release.prepare_evidence import quantity_table; print(quantity_table())"`.

| Quantity | v4 | v5 |
|---|---:|---:|
| 1 | 2877 | 590 |
| 2 | 2865 | 591 |
| 3 | 1949 | 589 |
| 4 | 1776 | 589 |
| 5 | 2006 | 592 |
| 6 | 1836 | 590 |
| 7 | 704 | 589 |
| 8 | 854 | 589 |
| 9 | 599 | 588 |
| 10 | 1761 | 913 |
| 11 | 437 | 588 |
| 12 | 2007 | 913 |
| 13 | 23 | 588 |
| 14 | 30 | 587 |
| 15 | 217 | 590 |
| 16 | 414 | 587 |
| 17 | 11 | 591 |
| 18 | 436 | 590 |
| 19 | 13 | 588 |
| 20 | 1568 | 913 |
| 21 | 9 | 589 |
| 22 | 21 | 589 |
| 23 | 15 | 588 |
| 24 | 391 | 914 |
| 25 | 1349 | 914 |
| 26 | 9 | 589 |
| 27 | 23 | 591 |
| 28 | 11 | 591 |
| 29 | 16 | 590 |
| 30 | 408 | 588 |
| Other integers | 114 | 3522 |
| Fractions | 2378 | 3506 |
| Total | 27127 | 26326 |

## Adaptive Data

The first pilot retained 67/100 near-copies. In the more varied pilot,
97/100 passed a check that protected strings survived. That check let a
conjunction split a quantity from its product.

| Same Kannada seed a02e3c1b6371 | Message | Current text check |
|---|---|---|
| Accepted source wording | ಸಾರ್, ಸಾರ್ ನಮಸ್ಕಾರ 1 kilo 5 pin socket ಕಳಿಸಿ | One continuous quantity, unit and product |
| Rejected rewrite | ಸಾರ್ 1 kilo ಹಾಗೂ 5 pin socket ಕಳುಹಿಸಿ. | `joiner` |

The rewrite keeps “1”, “kilo” and “5 pin socket”, but inserts “ಹಾಗೂ”
(“and”). A reader can now hear two requests. The pair comes from
`data/rewrite_seed_b.jsonl` and `data/rewrite_out_fb93b107.jsonl`.
The old filter kept it. Replaying `scripts/rewrite_filter.check` on
both texts with those spans and no competing aliases accepts only the
source. This is a wording check. The shop would still need to support
the unit. The pilot source predates the redraw, so this does not claim
the original row entered v8. For an actual accepted v8 row, source
`c00557681512` says “nahi woh skip karo, 19 pcs 5 pin socket bhejna”.
Its gold sets S538 to 19 PCS. Training used raw synthetic pairs.

## AutoScientist

The default below is a Qwen3.5-4B LoRA with rank 16, alpha 32, one epoch,
learning rate 0.0001, cosine decay, 5% warmup and completion-only loss.
Run 1 used one iteration and no augmentation. The platform judge's win
rate is separate from executor exact match. NR means the results log
gave no number. All three evaluation columns use raw exact matches.
Fresh v0 and the private set were held out of training and later used
for selection. They cannot confirm the final choice independently.

| Run | Data | Settings | Judge win rate | OrderBench / 1500 | Fresh v0 / 300 | Private / 95 | Decision |
|---|---|---|---:|---:|---:|---:|---|
| 1 | v2, 12k | Default | 0.7987 | 1167 | 225 | NR | Discarded the initial unloaded adapter scores. These are the corrected results. |
| 2 | v3, 16k | Default | 0.7902 | 1258 | 229 | 48 | One-epoch control for 3a |
| 3a | v3, 16k | Rank 64, alpha 128, 2 epochs | 0.754 | 82.9% | 74.7% | NR | Dropped after fresh accuracy fell despite lower evaluation loss |
| 5 | v5, 21k | Default | 0.829 | 1285 | 240 | 46 | Good synthetic result, missed the guarded private floor |
| 6 | v5, 21k | 3 iterations, rank 32, alpha 64, 3 epochs, learning rate 0.00015, dropout 0.05 | 0.825 | 1257 | 225 | 55 | Dropped after losing 15 fresh answers against run 5 |
| 7 | v6, 21k | Default, bare counts | 0.838 | 1241 | 231 | 67 | Kept for merging. Too many wrong edits alone. |
| 8 | v7, 21k | Default, contrast sets | NR | 1256 | 76.3% | 70.5% | Guarded fresh exact was 221, below 225 |
| 9 | v8, 21k | Default, message noise | 0.803 | 1284 | 251 | 61 | Guarded private exact was 55, below 57. Kept for merging. |

The log lists 3b, 3c and 4 as queue plans. It gives no completed scores
for them. Rank changed with epochs in both longer runs. These comparisons
cannot isolate the effect of epoch count. Likewise, runs 2 and 5 used
different amounts of data as well as different quantity distributions.

The equal-weight 8+9 merge failed the safety gate at 2/95 wrong private
edits. Of the surviving 5+7 and 7+9 merges, 7+9 had the lower worst
guarded wrong-edit rate across the three sets (1.05% versus 1.33%).
On the single sealed v1 evaluation it reached 230/300 raw and 222/300
guarded, three below the target, with three guarded wrong edits.

### Selection round 2

Merge 7+10 passed sealed fresh v2 with 230/300 guarded, four wrong edits
and 8/10 groups. It scored 229 raw against the base's 28. Only the
selected model and base were tested. The previous v1 result stands.

| Run | Data | Settings | Judge win rate | Fresh v0 raw / guarded | Private raw / guarded | Decision |
|---|---|---|---:|---:|---:|---|
| 10 | v9, 21k | Default | NR | NR / 228 | NR / 57 | Below the private band alone. Kept for merging. |
| 11 | v8, 21k | 9B with run 2 settings | 0.773 | 235 / 231 | 66 / 59 | Dropped after 7/300 and 2/95 guarded wrong edits. |
| 7+10 | v6 and v9 | Equal weights, rank 32 | NR | 244 / 235 | 68 / 64 | Selected on complete groups, 59 vs 58 for 7+9. |

Run 11 used 9B weights despite a 4B base path in the platform adapter
config. Run 10 added Telugu and Marathi. Neither language is unseen for
that run or its merge. The two finalists tied at 1/95 for the highest
guarded wrong-edit rate across the three development sets.

Source records are the 18 and 19 December Visualize audit and experiment entries
in `docs/RESULTS.md`, plus reviews 6 (rewrites), 17 (sampling), 25 (noise)
and 27 (selection). The release includes aggregate outcomes only for the
other evaluation sets.
