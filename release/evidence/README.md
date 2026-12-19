# OrderPatch evidence

**Merge 7+10 passed all three checks on sealed fresh v2.** Guard v3.5
left 230/300 exact answers (76.7%) and four wrong edits (1.33%).
The targets were at least 225 exact and at most five wrong. Raw exact
was 229 against 28 for the untrained base, a gain of 201 against a
required 45. The guarded merge passed 8/10 groups and the guarded base 0/10.

The evaluator opened the independently written set once after selection.
A blind second reader agreed on all 300 labels. The results log supplies
aggregates only. The previous winner, merge 7+9, missed the 225 target on
a different set, sealed v1, with 222/300 guarded and three wrong edits.
The two finalists tied on the worst wrong-edit rate. Merge 7+10 won on
groups, 59 against 58. On fresh v0 it went from 244/300 raw to 235/300
guarded with three wrong edits and 7/10 groups. On the 95 human-written
examples it went from 68 to 64 with one wrong edit. Both sets informed
selection.

## Same 1,500 OrderBench-IN v0 IDs

From the complete release root run `python -I -S -B replay.py --compare`.
This verifies file hashes, checks each ID exactly once and grades the
saved rules, matched Qwen3.5-4B and merge 7+10 replies on CPU. No model
load or installation is needed. The full build contains the predictions
and the scorer. The model directory alone contains the examples below.

| System | Exact / 1500 | Groups / 80 | Invalid | Wrong / valid edits |
|---|---:|---:|---:|---:|
| Rules | 492 | 0 | 0 | 491/723 |
| Base strict | 43 | 0 | 1404 | 28/53 |
| Base repaired | 392 | 0 | 142 | 624/901 |
| 7+10 raw | 1286 | 58 | 34 | 136/989 |
| 7+10 guarded | 1312 | 59 | 34 | 6/855 |

The rules use catalogue aliases, fuzzy matching and nearby numbers
and unit words. The repaired base uses the first decodable JSON object,
supplies missing empty operations or null fields and converts numeric
quantity strings. It gets no gold information. The executor grades
final quantities in base units or the clarification reason and candidate
set or rejection. Invalid replies miss and cannot count as wrong edits.
Compared with the repaired base, the raw merge got 894 more answers
right. The guarded merge still produced six wrong drafts.

## One message across five shops

Group CF037 asks “Tavro poha aur bhejna 3 peti” in five catalogues.
All drafts start empty. The benchmark reuses shop ID OB235336. The
[complete records](five_shops.json) include the expected drafts and
merge 7+10 replies. The guard left all five unchanged.

| Case | Catalogue | Expected result | Model result |
|---|---|---|---|
| OB0172 | S61994, 8 packs per carton | Add 24 packs | 24 packs |
| OB0177 | S99271 lacks a carton factor | Ask for a pack count | Asked for packs |
| OB0337 | S16970 and S19027 both match | Ask which size | Offered both |
| OB0535 | No Tavro poha | Ask about the absent product | Offered Kovli and Rivni instead |
| OB0629 | S11364, 16 packs per carton | Add 48 packs | 48 packs |

Every draft matches, but the group fails. In OB0535 the question steers
the buyer toward other brands without explaining that Tavro is missing.

## Training sample and recipe

The [500 synthetic v9 rows](sample_v9.jsonl) contain 318 edits, 122
questions and 60 rejections. Read `prompt` and `completion` as the training
pair. The sample covers all 12 language and script tags. Run 10 trained
on 21,000 rows, including 1,104 each in Marathi and Telugu, split evenly
between native and Roman scripts. The OrderBench unseen-language split
is no longer unseen for run 10 or merge 7+10.

Seeds 9029, 9030 and 9031 produced synthetic shop catalogues, pack sizes,
instructions and gold operations from shared scenarios. The last seed
also shuffled the draw. Seed 2509 added noise to 5,250 messages, including
1,050 with simulated speech errors. Run 7 used a separate v6 draw.

In the source tree, `python -B release/prepare_evidence.py` reproduces
the sample, five shops and audit and prints the platform counts. It
ranks group and row IDs by SHA-256 of `orderpatch-33/` plus the ID.
It takes ten complete groups and 450 individual rows outside pairs
and contrast sets, retaining source order. Every sample prompt is
rebuilt and each answer executed. This is a teaching sample.

From the complete release root run `python -I -S -B hf/evidence/overlap.py`.
The [script](overlap.py) normalizes Unicode to NFKC, folds case, keeps
letters, numbers and combining marks and collapses separators. It hashes
the message and any pending original, falling back to the earlier question.
The sample's 557 distinct hashes had zero matches with the 1,325 in
OrderBench. The [full output](overlap.json) reports counts for all 21,252
training hashes and both development splits. Reproduce that part in the source
tree with `python -B release/evidence/overlap.py --full`. The audit
does not check paraphrases or other evaluation sets.

See [blind disagreements and notes](BLIND_REVIEW.md).

## Review a proposed edit

From the unpacked model directory run the commands below. In the
source tree, use `release/evidence/` for each example path.

```sh
python -X utf8 -m orderpatch review evidence/request.json evidence/reply.json
python -X utf8 -m orderpatch review evidence/request.json evidence/question.json
python -X utf8 -m orderpatch review evidence/request.json evidence/reply.json --save approved.json
```

The short example adapts the demo to two products. Soap goes from
6 to 24 pieces (+18). The scrub pads stay at 3. The second command
shows a sample question and holds the draft. Only the third invites
approval. Type `APPROVE` to create a new JSON file of draft lines.
Enter declines. The CLI never submits an order.

## Simulated review effort

This historical study used merge 7+9. We have no corresponding estimate for 7+10.

Run `python -I -S -B evidence/study.py` from the unpacked model
directory or `python -I -S -B release/evidence/study.py` from source.
Add `--details` to inspect every case. This uses the saved
[replies](study_replies.jsonl) and checks the [counts](study_results.json).
There were no human reviewers or timing measurements.

| Simulation condition | Lines touched | Wrong lines if accepted | Unresolved drafts |
|---|---:|---:|---:|
| Manual rebuild | 556 | 0 by assumption | 0 by assumption |
| Assisted review | 293 | 46 across 16 of 85 proposals | 15 |

The assisted count comprises 207 changed lines plus all 86 lines in
13 clarifications and two invalid responses. That is 263 fewer touches
(47.3%). All 46 wrong lines were among the changes a reviewer would
see. No corrections are credited. Counting the 30 outstanding changes
in the 15 untouched drafts gives 76 mismatched lines across all 100
orders. This is a workload comparison under stated assumptions.

Seed 330191 creates 100 new English grocery orders independently of
the benchmark. Each message mentions all four to seven lines and
changes two. One is an increment. The other sets a total, orders a box
quantity, removes an item or introduces a new item. Gold comes from
those instructions before inference. The local run used merge 7+9
on a 4-bit NF4 Qwen3.5-4B base with BF16 compute, batch four, greedy
decoding, thinking off and up to 400 tokens. All 128 adapter B tensors
were active. This differs from the full-precision benchmark setup.

Manual review rebuilds every mentioned SKU, assuming perfect transcription.
Assisted review counts each changed SKU once, including additions and
removals. Any clarification, rejection or invalid answer flags every
line. A touch records work only. For the error count we accept every
executable guarded proposal without correction. We compare the resulting
SKU totals with gold, including missing lines. Holds leave the original
draft untouched and are reported separately.

In SIM007 the buyer asked for more sugar but repeated several other
totals. The model added those quantities again. The guard allowed four
wrong lines. Check the meaning of each change before approval. This
small scripted exercise cannot predict merchant accuracy or time saved.

## Earlier image, voice and offline checks (merge 7+9)

On 150 rendered OrderBench chats, slips and notes, the base vision model
first copied the text. Merge 7+9 then read the copy. The guard could check
the copy but could miss a transcription error.

| Image path | Exact | Wrong edits |
|---|---:|---:|
| Direct | 63/150 (42.0%) | 49 |
| Two steps, raw | 96/150 (64.0%) | 17 |
| Two steps, guarded | 91/150 (60.7%) | 2 |

Two-step raw exact was 94% in English, 91% on mixed text, 74% in Hindi,
55% in Marathi, 46% in Tamil, 25% in Kannada and 22% in Telugu.
Check the original image before approving any draft. This package serves text.

With Whisper large-v3-turbo, all seven synthetic voice clips scored
correctly. Three were non-orders. A separate Q4_K_M check matched the
full-precision count of 34/40 on a fresh v0 slice. Both samples are small.
These checks say nothing about merge 7+10 on the same inputs.

* Merge 7+10 Q8_0 GGUF SHA-256: `d91bbd53af0990a79f0c408a9b62e20bd57c06a12e18a797e3f833a91ce42bc0`. Q6_K: `6c6910f17419948992964290bfa9115d2de5f91225ca14290bea89fe1e031503`.
* Merge 7+10 demo recording SHA-256: `51fd043e383bf5c10ccd72f52d320bab71090afc63185baa439ba4b36e295f18`.
