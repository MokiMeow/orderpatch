# "3 peti" is 24 packs at one shop and 48 at another. I trained a 4B model that knows the difference.

![](img/cover.jpg)

A distributor gets this on WhatsApp at 11 at night: **"Tavro poha aur bhejna 3 peti."**

It looks simple. It isn't. At one shop a peti of Tavro poha is 8 packs. At another it's 16. A third shop has never told anyone its peti size. A fourth stocks two kinds of Tavro poha. A fifth doesn't stock it at all.

The same five words need five different answers. Get it wrong and the wrong stock goes on a truck.

I built **OrderPatch-4B** for the Adaptive Intelligence Challenge by Adaption Labs and HackCulture. It's an open 4B model that reads messy, multilingual trade messages against each business's own catalogue and turns them into a checked order draft.

## Same words, five right answers

![](diagrams/five-shops.png)

Most order bots I found work from one fixed product list. That's fine for one shop. It breaks the moment you plug the same bot into a second business.

So the catalogue is part of the input. OrderPatch reads three things:

- **the message:** WhatsApp text, a voice note, or a photo of a handwritten parchi
- **the shop's catalogue:** its own products, names, aliases and pack sizes
- **the open order:** what's already on the bill, so "aur bhejna" adds to it

For the message above, Shop 1 gets **+24 packs** and Shop 5 gets **+48 packs**. Shops 2, 3 and 4 get a short question back to the buyer, in the buyer's language: "How many packs in a peti?", "Which one?", "Not in stock, check the name?"

## The model proposes. Code checks. A person approves.

![](diagrams/how-it-works.png)

I didn't want a model that writes straight into an order book. OrderPatch only proposes a patch: add, set, remove or replace lines, or ask, or ignore a message that isn't an order.

Then plain code checks every line before anyone sees it:

- does this product exist in this catalogue?
- is it sold in that unit?
- does the math add up against the open order?
- would this silently overwrite something?

If a check fails, the draft turns into a question instead of a wrong order. A person approves the final version.

The approved draft exports straight to **Tally XML, ONDC order items, GST e-invoice lines or CSV**. It also runs fully offline as a GGUF file with llama.cpp or Ollama, so a shop's orders never have to leave the shop.

## 230 vs 28 on cases nobody tuned for

![](diagrams/results.png)

The number I trust most comes from a sealed test: **300 cases written by a separate session, checked by a blind reader, and opened exactly once at the end.**

- **OrderPatch-4B: 230 / 300 correct (76.7%)**
- Untrained Qwen3.5-4B behind the same safety check: 28 / 300 (9.3%)

"Correct" here is strict. Every line of the order has to be right: product, quantity, unit and action.

On the full **OrderBench-IN benchmark (1,500 cases)** it scores **1,312 / 1,500 (87.5%)** against 47 for the untrained model.

The number that matters most to a business is wrong orders. Without any check, the untrained model applies a wrong change in about 4 of 10 cases. **OrderPatch with the code check keeps wrong orders at about 1%** across the benchmark, fresh and sealed tests.

![](img/film-results.jpg)

It works across **English, Hindi, Kannada, Tamil, Telugu and Marathi**, mixed scripts included, across 7 industries in the benchmark and 12 in the sealed set. In my voice test, all 7 voice notes came through correctly with Whisper in front of it.

## How I built it on Adaption

![](diagrams/adaption-pipeline.png)

The challenge was to build a model end to end on Adaption's platform. Here's how each tool earned its place.

**Adaptive Data.** I generated 21,000+ synthetic orders across six languages. Every product name in the generated data is invented (Tavro, Pivaro, Mivlo), so nothing copies a real brand. After each upload I checked every row arrived unchanged. All 8,000, 12,000 and 16,000 rows did.

**Visualize.** This is where the data got better. Visualize showed me something I'd missed: quantities 7, 8 and 9 were badly under-represented, and 13, 14, 17 and 19 almost never appeared. A model trained on that would be shaky on exactly the numbers shops use for pack sizes. I fixed the spread in the next data version.

![](img/visualize-quantities.png)

**AutoScientist.** I ran 12 LoRA training runs on Qwen3.5-4B, about 22 minutes each. Then I scored every run on Kaggle's free GPUs with vLLM.

## The loop that moved the numbers

![](diagrams/journey.png)

Run 1 took the untrained model from **2.9% to 77.8%** on OrderBench-IN. That jump alone told me the task was learnable.

The rest came from one loop:

1. train on Adaption
2. score on Kaggle
3. sort every miss by cause: wrong product, wrong quantity, unneeded question, wrong unit
4. fix the data for the biggest cause
5. train again

A run was kept only if it beat the last one on held-out data, with no more wrong orders. That rule killed a few runs that looked good on paper. One of them was a **9B model**. It wasn't more accurate and it made more wrong orders, so I dropped it. Bigger wasn't better. Better data was.

The final model is an equal-weight merge of runs 7 and 10, which kept the strengths of both: **87.5% on the benchmark, 6 wrong edits in 1,500.**

## How the scores were kept honest

![](diagrams/trust.png)

It's easy to fool yourself with a model you trained on your own generated data. So I set up a few guards before looking at results:

- **Sealed tests.** Separate sessions wrote them in a different style. Each was scored once, at the end.
- **Blind label check.** An independent reader re-labelled the sealed sets without seeing my answers. 300 of 300 agreed.
- **Rules written first.** The pass bars and the rule for picking the final model were fixed before the scores came in.
- **Other people's orders.** I converted 441 openly licensed orders written by three other authors and published them as an extra test split. On writing it never saw, OrderPatch gets **four times as many orders right** as the untrained model, with one wrong edit.
- **Leak check.** No test message appears in the training data or the release.

## Check my work

Everything is public.

- **Model:** [huggingface.co/aioas/orderpatch-4b](https://huggingface.co/aioas/orderpatch-4b)
- **Offline GGUF builds:** [huggingface.co/aioas/orderpatch-4b-GGUF](https://huggingface.co/aioas/orderpatch-4b-GGUF)
- **Benchmark (OrderBench-IN):** [huggingface.co/datasets/aioas/orderbench-in](https://huggingface.co/datasets/aioas/orderbench-in)
- **Code, adapters and API:** [github.com/MokiMeow/orderpatch](https://github.com/MokiMeow/orderpatch)
- **Re-run every benchmark number:** [kaggle.com/code/mohithdwd/orderpatch-replay](https://kaggle.com/code/mohithdwd/orderpatch-replay)

The Kaggle notebook runs on its own and prints "All counts, splits and language scores match."

## Watch it

![](img/film-five-shops.jpg)

The 72-second film walks through one message, five shops, the review screen and the results.

## What's next

- More Hindi phrasing in the next data round. "Dhaai paav" (625 g) and "do" meaning "give" are the next targets.
- Sharper photo reading for Indian scripts.
- A pilot with shops and distributors. If you run one and want to try it, message me.

I built OrderPatch for the Adaptive Intelligence Challenge. Thanks to Adaption Labs and HackCulture for the platform and the credits.

#AdaptionLabs #AutoScientist #OpenSource #MachineLearning #IndicNLP #Kirana #ONDC #BuildInPublic
