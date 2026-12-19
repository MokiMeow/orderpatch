# Blind review of synthetic labels

Two different reviews reported 278/280. Only the earlier one has
recoverable case-level disagreement evidence in this workspace.

## Original training draw

An independent reader saw inputs without the generator or labels.
There were 56 examples per category. The reader matched 116/116 edits,
100/102 clarifications and 62/62 rejections. These are the two mixed
language range replies in the original key.

| Blind ID and source | Buyer request | Shop question | Reply | Stored reason | Reader's reason |
|---|---|---|---|---|---|
| BL203, b7addeff1ff2 | Bhai aata 12 petiyan chahiye please | Pragati Atta 5kg ki quantity PCS mein bataoge? | 2-3 | missing_unit_conversion | ambiguous_quantity |
| BL204, 6cd164662798 | Nandi Modular Switch 6A white 6 dabbe send kar do | Nandi Modular Switch 6A white ki quantity PCS mein bataoge? | 2-3 | missing_unit_conversion | ambiguous_quantity |

**BL203.** The buyer was asked for a count of pieces of S232. The
reply supplies a range in the requested unit. Ask for two or three
packs. Repeating the unit question misses what changed.

**BL204.** The same transition affects S819. Ask how many switches
the buyer wants. Neither endpoint is safe to choose. Both drafts
stay unchanged even though the reason affects the next question.

The reviewer was right on both. The generator switched to non-answers
for unresolved unit questions. That removed the bad labels without
teaching the range transition. A separate confidence note identified
Tamil “thaan” as a particle that collided with a unit alias. That
alias was removed. The rebuild changed examples, so the old score
does not grade the rebuilt split.

## Later draws

The log records 280/280 on v2 and a genuine two-bulb ambiguity on v5
(279/280). For v8, seed 4108 drew 80 direct edits, 80 pending turns,
60 direct clarifications, 20 rejections and eight whole five-shop groups.
The recorded score was **278/280**. The local v8 inputs and key contain
no independent answers or notes identifying those two rows. Their IDs
and causes remain unknown. Do not attribute the earlier fixes to v8.

For run 10 the log reports 279/280 agreement on the v9 training draw.
That review is separate from the 300/300 agreement on labels for sealed
fresh v2. Neither count measures model accuracy.

Sources in the working project are `data/blind_key.jsonl`,
`data/blind_report.json`, the blind review entries in `docs/RESULTS.md`
and reviews 6 and 25. The case notes above summarize the evidence.
