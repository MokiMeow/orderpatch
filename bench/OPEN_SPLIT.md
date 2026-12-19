# OrderBench-IN open v1

[Download the split](orderbench_open_v1.jsonl) and [verify its SHA-256](orderbench_open_v1.jsonl.sha256).
Each UTF-8 line contains one case. Give the model only `input`. The gold answer is `output`.

Other authors generated these orders independently of the OrderBench generator. None came from real shop traffic.
The catalogues, SKU mappings and clarification questions are part of this conversion. All cases await human review.

## Coverage

| Source | Read | Kept | Dropped | Apply | Clarify | Reject |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| dhai | 600 | 198 | 402 | 99 | 70 | 29 |
| adityak2375_hf | 200 | 195 | 5 | 195 | 0 | 0 |
| kiranavaani | 80 | 48 | 32 | 48 | 0 | 0 |
| Total | 880 | 441 | 439 | 342 | 70 | 29 |

| Kept cases | Code-mixed | Hindi | English | Roman | Native | Mixed script |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| dhai | 183 | 15 | 0 | 183 | 15 | 0 |
| adityak2375_hf | 195 | 0 | 0 | 37 | 0 | 158 |
| kiranavaani | 27 | 5 | 16 | 16 | 5 | 27 |
| Total | 405 | 20 | 16 | 236 | 20 | 185 |

Language is a proxy. Devanagari alone counts as Hindi. The Roman-only KiranaVaani template is English.
The remaining messages use the Hinglish bucket `code_mixed`, including Hindi with Latin unit words.
Script counts Latin letters and Devanagari separately. Digits in the ASCII range alone do not count as Latin.

## Selection and exclusions

Each source ID gets one outcome. The builder prints every excluded ID and reason, including duplicate partners.
It processes the smaller sources first. Within each source it takes clarifications and rejects first, then
applies, with SHA-256 of the prefixed ID as the tie-breaker. Dhai contributes 66 cases each from
`same_style`, `new_phrasing` and `new_items`. This keeps its share close to the second source.
All clarifications and rejects come from Dhai. The decision mix reflects this sampling choice.

- **Dhai** lost 99 rows containing an INR line without a price conversion, including 11 with a separate
  missing quantity. Three more were near duplicates. The cap excluded 300 otherwise usable cases.
- **adityak2375_hf** lost eval-017 and eval-058 because a bare bottle does not identify water.
  In eval-021 and eval-087 the message says kumkum and the label says bindi. In eval-049 the generic
  biscuit request could also refer to the named Parle-G. No labels were rewritten.
- **KiranaVaani** lost 29 cases with a kg line for a different selling unit. The first conflicting SKU
  accounts for each case. Packs account for 15 (SKU-029 × 5, SKU-030 × 6, SKU-035 × 4), packets for 4
  (SKU-019), bottles for 7 (SKU-026 × 2, SKU-033 × 4, SKU-034 × 1) and litres for 3 (SKU-018).
  Three more cases were near duplicates.

The only verbatim duplicate pair in the raw messages, SYN-064 and SYN-074, failed the unit check on both
rows. No additional exact duplicates remained. For near duplicates, normalize Unicode with NFKC, case-fold,
replace punctuation with spaces and collapse whitespace. Drop a candidate if it matches a kept message after
removing a listed greeting, or if the full normalized strings have character trigram set Dice similarity
of at least 0.80. This is a text heuristic. Shared templates can remove distinct orders and paraphrases can survive.

## Conversion

The case ID is the source folder and original ID joined by a colon. Messages remain verbatim.
Each grocery case starts with an empty current order, empty history and no pending question.
Only order lines are scored. Payment, delivery and cancelled lines absent from the final label are out of scope.

- Retain source order and quantities. Grams and millilitres use a factor of 0.001 in kg and litres.
  Dozens use 12 pieces. Keep whole pieces, bottles and packets in the labelled sale form.
  KiranaVaani IDs, names and sale units must agree with its catalogue. The other two sources use
  deterministic SKUs derived from the item, sale unit and display name.
- Dhai's null amounts agree with its clarification flag. The first unresolved item in label order
  gets an `ambiguous_quantity` question. It blocks every write. The 31 empty item lists are questions about
  price, availability or freshness. They map to `not_an_order` before deduplication.
- Each case includes every labelled item and 8 to 12 extra SKUs drawn from the same source's mapped
  items. The builder excludes competing distractors such as other sale forms of the same item, then
  shuffles all positions by hash. Every retained input passes `validate_input` and its gold passes
  `orderpatch.core.execute`. No rows failed those checks.
- Each catalogue includes Open Food Facts data. The 999-product snapshot supplied 31 distinct barcodes.
  Of 747 gold additions, 202 use those products. `off_codes` maps SKUs to barcodes, including distractors.
  `catalogue_source` credits the database. Matches use the same product kind and respect named brands or
  variants. A measured order must fit whole packs to use that pack size. Otherwise a generic measured
  item stays loose. A listed pack size never replaces the labelled amount.

## Verification

The final 441 messages had **0 exact matches** across 332,000 training records in 20 files.
The scan reads `data/train*.jsonl` (v0 through v9 and v1_try) and `data/upload/train*.jsonl`
(v1 through v9 prompt/completion exports). Records include repeated exports. It decodes the last JSON
line of each prompt and compares the current message verbatim. This check covers exact text only.

The frozen file uses UTF-8 with LF. Its SHA-256 is
`4cd1986d65687440f0a55414598dec473e16ad4586a200bc0e9d8ff968f0691b`.

Run from the repository root with Python 3.12 and the standard library. The scorer can replay the
downloaded file without the original datasets. Its self-test measures consistency of the gold answers.

```powershell
python -X utf8 -I -S -B bench/test_open.py -v
python -X utf8 -I -S -B scripts/score.py --bench bench/orderbench_open_v1.jsonl --self-test --report bench/open_self_test.json
```

To regenerate the split, supply the normalized snapshots listed in `SNAPSHOTS` in
[open_build.py](open_build.py). It checks their hashes after newline normalization. The changing
Open Food Facts API cannot reproduce a frozen snapshot by itself. Rebuild with the following command.
Omit `--check-overlap` when the local training files are unavailable.

```powershell
python -X utf8 -I -S -B bench/open_build.py --check-overlap
```

## Attribution and licences

Keep these credits with the data. Revisions and dataset licence declarations come from the local source notes.
The two Hugging Face datasets declare their licences in README metadata. Neither supplied a standalone
licence file or a separate copyright line in the source notes.

- [not-abhii/dhai-hinglish-kirana-orders](https://huggingface.co/datasets/not-abhii/dhai-hinglish-kirana-orders/tree/887589a7), test split, revision `887589a7`. Licensed under the [Apache License, Version 2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for OrderBench-IN by selecting rows and converting labels to catalogue operations and decisions.
- [adityak2375/kirana-orders-code-mixed](https://huggingface.co/datasets/adityak2375/kirana-orders-code-mixed/tree/568f01c3), eval.jsonl, revision `568f01c3`. [MIT License](https://opensource.org/license/mit). Selected messages and converted item labels.
- [vikassharma270907-alt/kiranavaani](https://github.com/vikassharma270907-alt/kiranavaani/tree/2f205963), synthetic orders and catalogue, revision `2f205963`. MIT License. Copyright (c) 2026 KiranaVaani Contributors.
- Open Food Facts contributors (https://world.openfoodfacts.org), ODbL 1.0, DbCL 1.0

The product catalogue data is adapted from [Open Food Facts](https://world.openfoodfacts.org/).
The adapted product database is available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/)
and the individual contents under the [Database Contents License 1.0](https://opendatacommons.org/licenses/dbcl/1-0/).
The credits apply to the product fields. Message and label licences are recorded separately in each row.

### MIT notice from KiranaVaani

```text
MIT License

Copyright (c) 2026 KiranaVaani Contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
