# Results log (every number reproducible from runs/ and scripts/score.py)

## Baselines, OrderBench-IN v0
Full bench (1,500 cases): rules + fuzzy baseline (baselines/rules.py) 32.8% exact, 0/80 counterfactual groups.

Stratified 210-case sample (runs/bench_s210.jsonl; 35 per split, counterfactual groups kept whole), prompt op-prompt-1, greedy, thinking off:

| System | Exact | CF groups | Invalid | Wrong applied / all |
|---|---|---|---|---|
| Rules + fuzzy | 25.7% | 0/7 | 0% | 33.8% |
| Qwen3.5-2B base, strict | 0.0% | 0/7 | 96.7% | 2.4% |
| Qwen3.5-2B base, lenient (baselines/lenient.py: fills missing null keys, casts numeric-string qty only) | 7.1% | 0/7 | 40.5% | 51.4% |

Laptop: RTX 4050 6 GB, bf16, 27 tok/s, about 12 min for 210 cases.

## Adaption platform facts (verified 18 Dec)
- Data jobs: 1 credit per 100 output rows (estimate=True is free). Launch rate limit about 1 job per 15 min.
- AutoScientist: no published price or estimate flag. Qwen3.5-4B and 9B are LoRA only, minimum 1,000 rows,
  about 20,000 rows recommended. max_iterations 1 to 5; stops early at target_win_rate.
- Pilots: minimal rewrite 67/100 kept but near-identical text; varied rewrite 97/100 passed the old filter but
  changed meaning ("1 kilo and 5 pin socket", Kannada turned Hindi, added "kal"), so the filter was rebuilt
  (scripts/rewrite_filter.py). Localize hi/kn/ta: 10 of 81 accepted after transliteration checks
  (scripts/localize_accept.py); real native-script brand spellings, translated nicknames rejected.
- Credits used so far: 4 of 1,250.

## Blind intent review (label correctness)
A separate Astra instance (medium reasoning, no access to the generator or gold) read 280 stratified training rows
(56 per category, all 8 language tags) and wrote its own answers. Agreement with gold: 278/280 exact (99.3%):
apply 116/116, clarify 100/102, reject 62/62. Both disagreements were real label bugs (a range reply to a unit
question should become ambiguous_quantity); fixed in the generator. Its 14 low/medium-confidence notes found one
more real issue (Tamil "thaan" as a unit word collides with the particle "only"), fixed for training and logged
for bench v1 (docs/BENCH_V1_ISSUES.md). Files: data/blind_key.jsonl, data/blind_report.json, E:/orderpatch_blind/.

## Local LoRA pilot (Qwen3.5-0.8B, laptop)
bf16 LoRA r16, lr 2e-4, completion-only loss, data snapshot of train_v1 (prompt op-prompt-1), 60 optimizer steps
x 8 = 480 examples (time cap; 6 GB VRAM spilled to shared memory). Loss 0.49 -> 0.10. No example over 3,072 tokens.
On the 210-case sample (eval with op-prompt-2): 20.5% exact, 92.9% valid JSON, 12.9% wrong applied / all
(vs base 2B 51% lenient), reject 63.6%, but heavy over-clarification (134 predicted vs 46 gold).
Decision: AutoScientist's recommended lr 1e-5 is too low for one LoRA iteration; run 1 uses lr 1e-4, 1 epoch.
Matched base (same 0.8B, no adapter, same 210 cases, op-prompt-2): strict 0.0% exact / 99.5% invalid;
lenient 3.8% exact, 80.0% wrong applied. Pilot with the same lenient repair: 21.0% exact, 12.9% wrong applied.
So about 488 training examples (61 steps x 8) moved 0.8B from 0% to 20.5% strict exact, and from 80.0% to 12.9%
wrong applied with both sides repaired the same way. Pilot weaknesses: 92 of 142 apply cases turned into questions,
clarify precision 6.7%; rules still beat it on exact (25.7%).

## Uploads to Adaption (raw mode, verified)
- v1: dataset 5a27b35b-5b02-481f-b660-b26ead61bcbb, 8,000 rows, all prompt/completion pairs byte-identical, enhanced empty.
- v2: dataset 5d5458cc-360f-4c61-9c09-7990145d0592, 12,000 rows, all pairs byte-identical, enhanced empty.
- AutoScientist recommend_hyperparams (v1): LoRA r16 a32 all-linear, lr 1e-5, 1 epoch, cosine, batch max.

## Blind review of v2 (fresh reader, separate folder, 280 stratified rows)
Agreement with gold: 280/280 (100%). 52 low/medium-confidence notes: 38 explain why a clarify row is ambiguous
(the intended label), the rest note removal scope or alias oddities; no label disagreement.

Upload verification re-run 18 Dec with fixed verifier (original_* columns, full multiset): v1 8000/8000 and v2
12000/12000 equal, 0 platform-generated rows. Logged in runs/adaption_train_log.jsonl. (The earlier 0-match log
line was the verifier reading the wrong column.)

## Run 1 on Adaption (launched 18 Dec, platform time 02:20Z, user approved, cap 500 credits, cancel at 400 spent)
Experiment ee137891-4e8f-4928-949f-d944b76450a3. Qwen3.5-4B LoRA r16/a32 all-linear, lr 1e-4, 1 epoch, cosine,
warmup 0.05, train_on_inputs false, max_iterations 1, no augmentation. Data v2 (5d5458cc, 12,000 rows, verified).
Platform mapped prompt/completion to original_prompt/original_completion. Credit balance before: 1,246 (own count;
balance not readable by API or the settings page).
Run 1 finished: status succeeded after 22 min (02:20Z to 02:42Z). AutoScientist best win rate 0.7987 (its LLM judge,
not our metric). 152 steps, 1 epoch. Train loss 0.58 -> 0.013, platform eval loss 0.056 -> 0.0092 at step 152 (0.016 at step 92; about 22 eval samples per check, so a weak signal; no NaN).
LoRA targets q/k/v/o/gate/up/down (full-attention and MLP; linear-attention projections not adapted).
Adapter base path recorded as togethercomputer/Qwen3.5-4B. Archive is zstd-compressed tar (82.5 MB).
Credit balance after run 1 (read 18 Dec on /app/plans, via avatar menu > Billing): 1,246, unchanged, so run 1 had
not been charged at that point (charge may post later; re-check). 1 credit = $1. Plan page: Free plan has
"public export"; Builder adds private export and "data not used for training"; a "commercial licence for model
checkpoints and data" is listed only under Enterprise. The release licence must be checked with Adaption.

## Bug found 18 Dec: run-1 adapter silently not applied
Adaption exports LoRA keys in the multimodal layout (model.language_model.layers.N...). AutoModelForCausalLM builds
Qwen3_5ForCausalLM with model.layers.N..., so PEFT created LoRA slots but loaded 0/256 tensors (lora_B stayed zero).
Evidence: vLLM 40-case test gave byte-identical outputs for base and "tuned" (40/40); scripts/check_adapter_load.py
shows 0/256 matched for the raw export and 256/256 after scripts/fix_adapter_keys.py. Any eval before this fix that
used the adapter (laptop 4-bit, slow Kaggle op4b_run1) measured the base model. Both inference scripts now fail
loudly if no lora_B tensor is non-zero. Fixed adapter: runs/run1_adapter_fixed, Kaggle dataset version 2.
vLLM fast path on T4 works: 40 cases in about 90 s per model after a one-off setup of about 20 min.

## Untrained Qwen3.5-4B, full 1,500 bench (Kaggle T4 fp16, transformers, op-prompt-2, greedy)
Strict: 42/1500 exact (2.8%), 0/80 groups, invalid 1405 (93.7%), wrong applied 27 (1.8%).
Lenient (same repair as other baselines): 390/1500 (26.0%), 0/80 groups, invalid 141 (9.4%), wrong applied 624 (41.6%).
Main strict failure: omits required null keys (clarify/reject). The "op4b_run1" half of this run used the unloaded
adapter, so it is the base model again and is discarded. Runtime 82 min (base), 96 min (second copy).

## RUN 1 RESULT (full 1,500 bench, vLLM fp16 on T4, op-prompt-2, greedy, adapter verified 128/128 non-zero after merge)
| System | Exact strict | Groups | Invalid | Wrong applied / all | Wrong / valid applies |
|---|---|---|---|---|---|
| Untrained Qwen3.5-4B (strict) | 43 (2.9%) | 0/80 | 1404 (93.6%) | 28 (1.9%) | 28/53 |
| Untrained Qwen3.5-4B (lenient) | 392 (26.1%) | 0/80 | 142 (9.5%) | 624 (41.6%) | 624/901 |
| OrderPatch-4B run 1 (strict = lenient) | 1167 (77.8%) | 52/80 (65%) | 46 (3.1%) | 198 (13.2%) | 198/934 (21.2%) |
vLLM base matches transformers base (2.8% strict, 26.0% lenient). Regressions vs base: 1 strict, 38 lenient.
Weak slices: multi_turn 62%, unseen languages Telugu/Marathi 67%, Kannada 68%, Tamil 72%, ambiguous_quantity 41%.
Strong: English 93%, counterfactual members 89%, ambiguous_product 95%, unseen industries 83% (pharma 86%,
construction 81%). Gold-apply misses (239): wrong qty 88, over-clarify 41, add vs set 34, schema 29, missing line 25.
Wrong applies 198: the main risk. Full report: runs/error_analysis_run1.md.
Balance re-checked about 3 h after run 1 finished (18 Dec, late morning IST): still 1,246. Run 1 has cost 0 credits so far.

## Data v3 (Astra review 10): 16,000 train + 750 dev, zero detected bench overlap
Blind review of 280 stratified v3 rows: 280/280 agreement, 8/8 complete groups.
Uploaded raw to Adaption: dataset 5780cef7-0611-4a27-ac8b-845ce94247d3 (sha256 of upload file 32158b8c...403a).
Run 2 launched 18 Dec: experiment 864b1544-347a-474f-b509-8a0a8a044be7, data v3 (5780cef7), same config as run 1. User approved, cap 500, cancel at 400 spent. Balance before: 1,246.

## Fresh test set (independent, frozen): bench/fresh_v0.jsonl
300 cases written by a separate Astra session that saw only SCHEMA.md, the task prompt and the executor (no
generator, training data, benchmark or safety guard). 12 industries (paints, dairy, bakery, stationery, hardware,
hotel/canteen new), 6 languages + mixed, 50 invented businesses, 10 counterfactual groups of 3. Overlap: 1 message
with v0 bench ("second one please"), 0 with train v3. A second blind reader agreed with 300/300 gold answers.

Run 2 finished: experiment 864b1544, succeeded in 22 min, win rate 0.7902, 205 steps, train loss 0.366 -> 0.005,
eval loss 0.0427 -> 0.0048. Adapter keys fixed, 256/256 matched. Kaggle private dataset orderpatch-run2-adapter.

## RUN 2 RESULT (18 Dec, vLLM fp16 T4, op-prompt-2, greedy, adapter verified)
OrderBench-IN v0 (1,500): run 2 exact 1258 (83.9%) vs run 1 1167 (77.8%), base 43 (2.9%). Groups 55/80 (run 1 52).
Invalid 32 (2.1%). Wrong applied 120 (8.0%; run 1 198). With safety guard: exact 1243 (82.9%), wrong applied 9 (0.60%).
Fresh v0 (300, independent): base 22 (7.3%), run 1 225 (75.0%), run 2 229 (76.3%); groups 7/10 for both runs.
Fresh wrong applied: run 1 34 (11.3%), run 2 30 (10.0%), base 13 (4.3%; mostly invalid output).
Fresh with guard: run 2 exact 203 (67.7%), wrong applied 6 (2.0%); run 1 198 (66.0%), 3 (1.0%).
Guard on fresh holds 26 correct run-2 applies (quantity 11, unsupported_remove 4, ordinal 4, ...): the guard's
vocabulary was built while looking at v0 failures and generalises less well. It still meets the 2% target but costs
8.6 exact points on fresh vs 1.0 on v0. Constrained decoding (run 1): 78.3% exact, invalid 2.5%.
Run 3a launched 13:10 IST: d77a4793 (v3, LoRA r64/a128 all-linear, 2 epochs, lr 1e-4). User approved 3a/3b/3c/4 batch, shared cap 500 credits. Adaption LoRA cannot target Qwen3.5 linear-attention projections; full fine-tune is the only way to train them.

## Guard v2 and gains audit (18 Dec, Astra tasks 13 and 14)
Guard v2 (orderpatch/safety.py; v1 kept as safety_v1.py): bench run 2 exact 83.87%, wrong applied 16 (1.07%);
0 correct applies held on dev v2/v3/v4. Fresh v0 (checked by Claude after the guard was frozen): run 2 raw 76.3% ->
guarded 77.0% exact, wrong applied 30 -> 9 (3.0%); run 1 75.0 -> 75.7%, 34 -> 9. v1 on fresh: 67.7%, 6 (2.0%).
So v2 keeps accuracy and improves groups (8/10) but misses the 2% wrong target on fresh (3.0%).
Gains audit (docs/GAINS_AUDIT.md): no evidence for 10x end-to-end speed; retrieval k=10 keeps 100% gold SKU recall
with 25.7% fewer bench tokens (k=5: 43%); maximum recoverable from code-detectable run-2 misses is 9.53 points.
Data v4: 21,000 train + 750 dev, audits pass; blind review of 280 rows running (E:/orderpatch_blind5).
Fresh set 2 (E:/orderpatch_fresh2, 300 cases, 0 overlap with train v3, bench v0, fresh v0): blind review running.
Fresh v1 frozen (bench/fresh_v1.jsonl, 300 cases, independent author, blind reader 300/300, 0 overlap). Sealed: used only for the final confirmation of the chosen model + guard.
Queue reordered 13:27: r3b (full FT, v3), r4 (v4, run-2 settings), r3c (v4, 3 iterations). v4 dataset e02e0b87 verified 21000/21000; blind v4 280/280.

## Adaption Visualize audit (18 Dec, train_v4_pc)
Chart 1 "Prompt decisions by industry": apply is the majority in every training industry, clarify about 30%,
reject about 10%. Chart 2 "Operation quantities from 1 to 20": 7, 8, 9 at 175/206/112 operations in its sample vs
400 to 680 for neighbours; 13, 14, 17, 19 nearly absent. Confirmed locally on full v4 (7:704 8:854 9:599 vs
6:1836 10:1761; 13:23 14:30 17:11 19:13 21:9). Action: data v5 with a balanced quantity distribution (Astra 17).
Both charts saved in Adaption (Measure: Custom charts).
External data search: no public real shop traffic exists; 78 hand-written messages (bolo_order 41, parchi 37) plus
40 unclear (Prompt-wala), all unlicensed, so private evaluation only (Astra 16 converting). Open Food Facts India
product list (ODbL) downloading for real catalogues.
14:25 v5 uploaded (de19c581, verified 21000/21000, blind 279/280; the one disagreement is a genuine two-bulb ambiguity). Next launch switched from v4 to v5 (run 5, run-2 settings). 3a: win 0.754, eval loss 0.0019 (run 2 0.0048).
Guard v3 (Astra 18, built without fresh access) on fresh v0: run 2 raw 76.3%/10.0% wrong -> 76.0%/1.33% (4/300); run 1 75.0/11.33 -> 74.0/1.00. Bench run 2: 83.93% exact, 0.87% wrong. Meets the <2% wrong, <=1 point loss target on unseen data. Run 5 (v5, run-2 settings) launched 14:30, experiment 82ec3e87.

## Run 3a and voting (18 Dec, 15:10)
Run 3a (v3, r64/a128, 2 epochs, win 0.754): bench 82.9% raw (run 2 83.9%), groups 57/80; fresh v0 74.7% (run 2
76.3%), groups 5/10. With guard v3: bench 83.1%/1.07% wrong, fresh 73.3%/1.33%. DROPPED: worse on unseen data; the
same-distribution eval loss (0.0019) was lower, so it overfit the generator style. External run failed (prompts over
4096 tokens); rerun with 8192 context in eval6.
Voting (run 2, greedy + 8 samples at T=0.7, executor-grouped majority, scripts/vote.py): bench 84.3% raw, groups
59/80, invalid 32 -> 14; with guard v3 84.5%, 1.00% wrong. Fresh v0 77.7% raw, invalid 6 -> 3; guard v3 77.3%, 1.33%.
Gain about +0.6 to +1.0 points for 9x generation cost: offered as an optional accurate mode, not the default.

## RUN 5 RESULT (v5 balanced quantities, run-2 settings, win 0.829, eval loss 0.0041)
Bench v0: 1285 (85.7%), groups 70/80, invalid 37, wrong applied 119 (7.93%); guard v3 85.7%, 15 (1.00%).
Fresh v0: 240 (80.0%), groups 7/10, wrong 28 (9.33%); guard v3 236 (78.7%), 4 (1.33%).
vs run 2: bench +1.8, groups +15, fresh +3.7. Larger gain on unseen data: no overfit sign. Current best.

## External human-written set (95, private) and the bare-count gap (18 Dec 16:20)
base 8/95 (8.4%), run 2 48/95 (50.5%), run 5 46/95 (48.4%); wrong applied 3/95 each; guard v3: run 5 39/95, 0 wrong.
Run 5 errors: gold apply -> clarify 35 (ambiguous_quantity 24) on clear bare counts ("do dahi", "2 bread", "ek lays").
45/95 human messages have no unit word vs 21% of train_v5 direct applies. external_v0 has now been inspected for
error analysis, so from here it is a development set, not an independent test. fresh_v1 stays sealed.
Action: data v6 with bare-count rule (Astra 20). Release fix (Astra 21).
16:31 run 7 launched on v6 (691a157a, run-2 settings). v6 blind 279/280; 0 overlap with fresh v0/v1. Guard v3.1: bench run 5 1285 exact, 14 wrong; 0 correct holds on dev v3-v6 and train v6.

## Run 6 (AutoScientist 3 iterations on v5; picked 3 epochs, r32/a64, lr 1.5e-4, dropout 0.05; win 0.825)
Bench 1257 (83.8%), groups 56/80; fresh v0 225 (75.0%); external 55/95 (57.9%). Guard v3.1: bench 84.0%/1.33%
wrong, fresh 74.3%/1.33%, external 46/95 (48.4%), 0 wrong. DROPPED: worse than run 5 on bench and fresh v0 (same
multi-epoch overfit pattern as run 3a). Finding: 1 epoch beats 2 or 3 epochs on this synthetic data.
Guard v3.1 holds 9 correct external applies: still over-cautious on human phrasing.

## Run 7 (v6 bare counts, run-2 settings, win 0.838)
Bench 1241 (82.7%), groups 54/80, wrong 164; fresh v0 231 (77.0%), wrong 32; external 67/95 (70.5%), wrong 8.
Guard v3.1: bench 83.4%/1.60%, fresh 75.0%/1.33%, external 60.0%/3.16%.
Huge gain on human-written text (+22 vs run 5) but over-generalised: applies unconvertible units (11), unknown units
(8) and "N wala" size/price phrases. Not a label-rule conflict (checked). Next: data v7 contrast sets + guard v3.2.
Run 5 remains the fallback final model.
18:25 v7 uploaded (6ad508c0, verified 21000/21000, blind 279/280, 0 overlap fresh v0/v1). Run 8 launched 82c630d1 (v7, run-2 settings).
Guard v3.3 (Astra 24): external run 5 47.4%/0 wrong (v3.2 41.1%), run 7 65.3%/3 wrong (v3.2 60.0%); bench run 5 1296/12 wrong; fresh v0 unchanged (run 5 78.3%/1.33%).
19:22 v8 (noise layer) uploaded 56c848f9, verified 21000/21000, blind 278/280, 0 overlap fresh v0/v1/external. Run 9 launched da4610aa (v8, run-2 settings).
Guard v3.4 (Astra 26, joined units): external run 5 guarded 48.4% = raw with 0 wrong (no correct orders lost); run 7 65.3%/3 wrong; fresh v0 run 5 78.0% (one new hold vs v3.3)/1.33%.

## Run 8 (v7 contrast) and merge 5+7 (exact linear LoRA merge, w=0.5, rank 32, no credits)
Run 8: bench 83.7% raw / 85.7% guard v3.4 (0.73% wrong), groups 58/80; fresh 76.3% / 73.7%; external 70.5% / 64.2%.
Merge 5+7: fresh 79.0% raw / 76.7% guarded; external 67.4% / 63.2% (1 wrong). Bench pending (eval11).
w fixed at 0.5 a priori (not tuned on external, to avoid overfitting the 95-case set).
Merge 5+7 bench: raw 1282 (85.5%), groups 64/80, wrong 131; guard v3.4 1309 (87.3%), 11 wrong (0.73%). Passes all Astra-27 gates (bench, groups, fresh 230/4 wrong, external 60/1 wrong).

## Run 9 (v8 noise layer, win 0.803)
Bench raw 1284 (85.6%), groups 59/80; guard v3.4 1303 (86.9%), 7 wrong (0.47%).
Fresh v0 raw 251 (83.7%, best so far); guarded 241 (80.3%), 4 wrong.
External raw 61/95 (64.2%); guarded 55 (57.9%), 1 wrong: fails the Astra-27 human floor (57) by 2.
Candidates added under the frozen rule: merges 7+9 and 8+9 (w=0.5), eval12/eval13.

## Merges 7+9 and 8+9; frozen-rule selection (Astra 27)
Merge 7+9 guarded: bench 1292 (86.1%), groups 58, 12 wrong; fresh 232 (77.3%), 3 wrong; external 62 (65.3%), 1 wrong.
  raw: bench 1265, fresh 238 (79.3%), external 69 (72.6%).
Merge 8+9 guarded: bench 1309 (87.3%), groups 60, 9 wrong; fresh 231, 4 wrong; external 59, 2 wrong (fails safety gate).
Gate survivors: merge 5+7 and merge 7+9. Band: external within 5 of 62 -> both; fresh within 3 of 232 -> both;
largest guarded wrong rate: 7+9 1.05% vs 5+7 1.33% -> **winner merge 7+9** (rule applied as frozen).
Next: one sealed fresh v1 run, winner + matched base. Bars: >=225/300 guarded, <=5 wrong, raw >= base + 45.

## Sealed fresh v1 (opened once, 18 Dec ~23:10): merge 7+9 vs matched base
Merge 7+9 raw 230/300 (76.7%), wrong 47 (15.7%); guard v3.4 222/300 (74.0%), 3 wrong (1.00%), groups 5/10.
Base raw 25/300 (8.3%), 250 invalid; guarded 28 (9.3%).
Astra-27 bars: guarded >= 225 -> MISSED by 3 (222); wrong <= 5 -> pass (3); raw >= base + 45 -> pass (+205).
Per the frozen rule the "confirmed" claim is withdrawn; the choice stays frozen; no runner-up is tested on v1.
Report: on an unseen, independently written set the model is 76.7% raw / 74.0% with the guard at 1% wrong
applies, against 8.3% for the base model.

## Final multimodal run (merge 7+9, VL layout), 18 Dec ~23:20
Images (150 rendered order images from bench v0: WhatsApp chat, printed slip, handwritten note): 63/150 (42.0%) exact,
12 invalid, 49 wrong applies. By language: English 76%, code-mixed 68%, Hindi 33%, Marathi 27%, Tamil 25%,
Telugu 22%, Kannada 12.5%. Same 150 cases as text: 128/150 (85.3%). Reading Indic script from images is the gap.
The text guard cannot check image orders (it needs the message text), so image mode is labelled experimental,
draft-for-review only.
Voice (7 ElevenLabs native-voice clips, Whisper large-v3-turbo, no language hint): OrderPatch 7/7 correct.
Whisper often wrote Indic speech in another script (Tamil script for Kannada/Telugu, Cyrillic/Arabic for Marathi
and Hindi), so the word error rate against the Roman/native reference (0.80) is not meaningful; n=7 is tiny and
three clips are non-orders. Clips are evaluation-only, never released.

## Demo recorded with the real model (merge 7+9, vLLM, greedy, thinking off), 19 Dec 00:20
8/8 decisions matched (Hinglish multi-item, correction, Kannada script, joined units, peti/carton/bori packs,
absent product, pack-size ambiguity, non-order). Known quirk: clarify questions came out in Kannada for Hinglish
messages (question wording is not scored; the buyer-facing language should follow the message). demo/recorded.jsonl
replays offline. GGUF Q4_K_M: 34/40 on a fresh v0 slice, same as full precision on those cases (CPU build on Kaggle).

## Release evidence for merge 7+9

The [frozen selection rule](REVIEW_ASTRA_27.md) required under 2% wrong applies
on each development set. Guarded floors were 1,245/1,500 on OrderBench,
225/300 on fresh v0, 57/95 on private messages and 55/80 complete OrderBench
groups. Keep the separate fresh v1 bars above.

Run 7 used the [21,000 v6 training rows](REVIEW_ASTRA_20.md). Run 9 used the
21,000 v8 rows logged above. Both used the run 2 recipe, one epoch, rank 16,
alpha 32 and learning rate 0.0001. The final adapter config gives rank 32
and alpha 64 after combining the factors at equal weight (0.5 each).

On OrderBench v0, replaying the merge 7+9 replies through v3.4 and checking
the executed errors with `scripts.error_analysis.grade` gave 10 add/set errors
among 12 wrong applies. OB0373 set two bottles to one instead of adding one
to reach three. In 17 guarded replies, gold `not_in_catalogue` became
`ambiguous_product`. OB1186 proposed eight pieces correctly before a hold.
The 80 counterfactual groups each have five members.

The [CLI example](../examples/catalogue.csv) uses SKU 001 and 24 pieces per
carton. Two cartons give 48 pieces. The recorded [demo](../demo/TRANSCRIPT.txt)
shows the eight decisions, including soap corrected from 6 to 24 pieces.
These quantities are examples. The scores come from the evaluations above.
GGUF files downloaded: Q4_K_M 2.74 GB, Q8_0 4.48 GB (runs/out_gguf, SHA256SUMS). Kaggle used the CPU build path.
Question-language fix: clarify questions now follow the message script (demo: both questions now match the Hinglish messages; decisions unchanged, 8/8).
00:40 Run 11 launched: Qwen3.5-9B LoRA on v8 (56c848f9), run-2 settings, experiment f9372928. Purpose: test model size.

## Sealed fresh v2 (FW001 to FW300), 19 Dec ~01:00
Written by a fresh independent session in E:/orderpatch_fresh3 (outside the repo), 12 industries, 51 Marathi,
51 Telugu, 10 counterfactual triples, 165 apply / 90 clarify / 45 reject; check.py passes all 300.
Blind second reader 300/300. Zero message overlap with train/dev v0 to v9 and every other bench.
SHA-256 c93a1f6acbe5eabdd4ab5874b3fa4b7ed4593ebc434312bb7ec499f56cdc9735. Sealed: opened once, for the final candidate and the matched base, only after the selection.
01:03 v9 uploaded 2f6b316b (21000/21000 verified, blind 279/280, 0 overlap incl fresh v2). Run 10 launched e4bcb1f4 (4B, v9, run-2 settings). Note: v9 adds Telugu/Marathi, so bench v0 unseen-language split is no longer unseen for run 10.

## Two-step image path (base VL model copies the text, then OrderPatch merge 7+9 + guard v3.4), same 150 images
Raw 96/150 (64.0%, was 42.0% direct), wrong 17 (11.3%, was 49 = 32.7%); guarded 91/150 (60.7%), 2 wrong (1.33%).
By language (two-step vs direct): English 94% vs 76%, code-mixed 91% vs 68%, Hindi 74% vs 33%, Marathi 55% vs 27%,
Tamil 46% vs 25%, Kannada 25% vs 12%, Telugu 22% vs 22%. The guard now works on images (it checks the copied text).
Image mode switches to the two-step path. Kannada and Telugu reading from images stays weak.
Run 11 (9B, v8, win 0.773): fresh v0 raw 235 (78.3%) / guarded 231 (77.0%), 7 wrong (2.33%); external raw 66 (69.5%) / guarded 59 (62.1%), 2 wrong. Fails safety gates; not better than merge 7+9. Dropped.
02:20 run10 fresh 228 g (2 wrong) ext 57 g; merge 7+10 fresh 244 raw/235 g (3 wrong), ext 68 raw/64 g (1 wrong). Bench for merge 7+10 launched (eval17).

## Selection round 2 (frozen review-27 rule), 19 Dec 03:05
merge 7+10 guarded: bench 1312/1500 (87.5%), 59 groups, 6 wrong (0.40%); fresh v0 235/300, 3 wrong; external 64/95, 1 wrong.
All gates pass. Ranking: both 7+10 and 7+9 within the external and fresh windows; largest wrong rate ties at 1.05%;
groups 59 > 58, so merge 7+10 is selected. Run 10, run 11 (9B) and others fail gates or rank lower.
Caveat: v9 added Telugu and Marathi, so bench v0's unseen-language split is no longer unseen for this model;
fresh v0, external and sealed v2 are unaffected.
Sealed fresh v2 (sha c93a1f6a...) opened once: merge 7+10 and base (eval18). Same bars as v1:
guarded >= 225, wrong <= 5, raw >= base + 45.
Sealed fresh v2 result (opened once, 03:45): merge 7+10 raw 229/300 (76.3%), guarded 230/300 (76.7%), 4 wrong (1.33%),
groups 8/10. Base raw 28/300 (9.3%), 257 invalid. All three bars pass (230 >= 225, 4 <= 5, 229 >= 28 + 45).
Confirmation claim stands for merge 7+10. Sealed v2 is now spent.

### Round 2 decision record

Guarded exact / wrong edits on each development set. NR means the count
was unavailable here. The last column counts complete OrderBench groups.

| Candidate | OrderBench / 1500 | Fresh v0 / 300 | External / 95 | Groups / 80 |
|---|---:|---:|---:|---:|
| Merge 7+10 | 1312 / 6 | 235 / 3 | 64 / 1 | 59 |
| Merge 7+9 | 1292 / 12 | 232 / 3 | 62 / 1 | 58 |
| Merge 5+7 | 1309 / 11 | 230 / 4 | 60 / 1 | NR |
| Run 10 | NR | 228 / 2 | 57 / NR | NR |
| Run 11 (9B) | NR | 231 / 7 | 59 / 2 | NR |

The external band starts at 59 and the fresh band at 232. Run 10 misses
the first and 5+7 the second. Run 11 exceeds 2% wrong on both smaller sets.
The platform labelled its base path 4B in the adapter config despite 9B weights.
The top two tied on worst wrong rate (1/95). Complete groups broke the tie.

Merge 7+10 raw exact: OrderBench 1286/1500, fresh v0 244/300, external 68/95.
Guarded fresh v0 groups: 7/10. Sealed v2 base guarded: 28/300, 1 wrong, groups 0/10.
The final 4B adapter combines runs 7 and 10 at 0.5 each (rank 32, alpha 64).
GGUF SHA-256: d91bbd53af0990a79f0c408a9b62e20bd57c06a12e18a797e3f833a91ce42bc0
Demo recording SHA-256: 51fd043e383bf5c10ccd72f52d320bab71090afc63185baa439ba4b36e295f18
04:2x release/out9 built by Claude (out8 locked by Codex sandbox ACL). check_package: 106 files, 63 zip members OK. Leak check by Claude against the real files: 161 text files scanned, 0 hits for external (71 msgs), fresh v0 (271), fresh v1 (295), sealed v2 (258). Astra 34 strict score 75/100.
05:0x Merge 7+10 demo rebuilt on Kaggle (vLLM, merged adapter): 8/8 decisions matched. The recording is byte-identical to the merge 7+9 one (greedy, 8 easy cases).
05:0x Merge 7+10 GGUF Q4_K_M on the fresh v0 first-40 slice (CPU llama.cpp): 27/40 correct, 4 wrong applied, against 36/40 for full precision on the same cases (25/40 identical outputs). Q4 loses accuracy on this model; Q8_0 and Q6_K are being scored before picking the shipped offline file.
05:4x Two-step image path with final merge 7+10 (same 150 images, same stage-1 text from the base VL model, stage 2 only): raw 99/150 (66.0%), guarded 94/150 (62.7%), 1 wrong (0.67%), groups 24/33. Merge 7+9 was 96 raw / 91 guarded / 2 wrong. Raw by language: en 31/33, mixed 19/22, hi 22/27, mr 6/11, ta 10/24, te 3/9, kn 8/24.
06:5x Merge 7+10 GGUF on fresh v0 first 40 (CPU llama.cpp): Q8_0 36/40, 2 wrong, 39/40 identical to vLLM; Q6_K 35/40, 2 wrong, 36/40 identical; Q4_K_M 27/40, 4 wrong. Full precision 36/40, 2 wrong. Ship Q8_0 (recommended, sha d91bbd53...42bc0, byte-identical across two builds) and Q6_K (sha 6c6910f1...031503). Q4_K_M dropped. The GGUF SHA-256 line above is Q8_0.
07:1x release/out10 built with filled Q8_0 and demo hashes. check_package: 106 files, 63 zip members, 12 JSONL sources OK. Leak check by Claude: 94 text files + 61 zip text members, 0 hits for external (82 msgs), fresh v0 (260), fresh v1 (279), sealed v2 (270). Unit tests: 139 run, 2 errors only from missing PIL/uharfbuzz in .venv (image renderer tests). Only open item: licence.
09:xx Sealed v3 (fresh_v3) written by an independent session in E:/orderpatch_fresh4 (outside the repo): 300 cases FY001 to FY300, 6 languages (48 to 51 each), 48 shops, 10 triples, check.py OK. Overlap with train/dev v0 to v9 and every bench and sealed v2: 1 of 277 messages (a Kannada greeting non-order). Independent blind reader (E:/orderpatch_blind_fy) agreed 300/300. SHA-256 0e0c89c237521261c778958a2ed21cc588330abdd87e3d0b40165427de4baa24. Sealed: no model has been run on it.

## OrderBench-IN open v1 (441, other authors' data) and guard v3.5
Kaggle orderpatch-evalopen v1: merge 7+10 and base on all 441. Split by sha256(id) parity: dev 229, test 212.
Guard v3.4 on open: raw 198/441, guarded 103/441, 11 wrong. Astra task 37 revised the guard on dev only (v3.5,
safety.py sha256 cbf81418...). Dev guarded 51 to 108, wrong 4 to 0. Test half (untouched): guarded 52 to 104/212,
wrong 7 to 1. Base test: raw 22, guarded 25, 0 wrong. Unchanged under v3.5: OrderBench 1312/1500 (6 wrong),
fresh v0 235/300 (3), external 64/95 (1), sealed v2 230/300 (4), base sealed v2 28, base OrderBench 47.

11:xx release/out11 built --public (Apache-2.0, guard v3.5, open split included). check_package --public: 116 files, 63 zip members, 18 JSONL sources OK. Leak check: 164 text files/members, 0 hits for external, fresh v0, fresh v1, sealed v2, sealed v3.
11:26 v10 uploaded 532f10ce (23833/23833 verified, 0 platform text). Run 12 launched d7dfc92f (4B, v10 = v9 + 2833 dhai train rows, run-2 settings).

12:xx Published: HF aioas/orderpatch-4b + datasets/aioas/orderbench-in; Kaggle model mohithdwd/orderpatch-4b, dataset mohithdwd/orderbench-in, notebook orderpatch-replay (ran on Kaggle, all counts match). All checked logged out (HTTP 200).

## Run 12 (v10 = v9 + 2,833 dhai train rows), guarded v3.5
- bench 1307/1500, 11 wrong (merge 7+10: 1312, 6 wrong)
- fresh v0 232/300, 5 wrong (merge 7+10: 235, 3 wrong)
- external 68/95, 2 wrong (merge 7+10: 64, 1 wrong)
- open dev 173/229, 0 wrong (merge 7+10: 108, 0 wrong)
- Not selected: more wrong edits on bench, fresh and external. Merge 7+12 (w 0.5, rank 32) uploaded privately and scored as eval20.
- 14:15 IST: release frozen at merge 7+10 (user: no more changes). Merge 7+12 eval not used.
- Merge 7+12 guarded (info only, not used): bench 1322/1500 6 wrong 54 groups; fresh 240/300 3 wrong; external 68/95 2 wrong; open dev 156/229 1 wrong. Fails the no-extra-wrong rule (external +1, open dev +1) and has fewer groups (54 vs 59).
