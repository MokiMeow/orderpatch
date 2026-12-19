# Image and voice order evaluation

The local build produced **500 PNG and text pairs** and a **150-case speech plan**. No speech or model generations were run for this evaluation locally. Image exact accuracy, the paired gap, speech recognition error and voice order accuracy still need a GPU run.

## What the existing text run tells us

These are strict executor scores from the saved text-only run 1 predictions in `runs/kaggle_fast3/op4b_run1_fast.jsonl`, filtered by the selected IDs. The local breakdown is in `data/historical_text_report.json`.

| Selection | Correct from original text | Accuracy |
| --- | ---: | ---: |
| Frozen benchmark, 200 image IDs | 164/200 | 82.0% |
| Frozen benchmark, 150 voice IDs | 118/150 | 78.7% |
| Full benchmark, cross-check | 1,167/1,500 | 77.8% |

The previous run used a text-only merge. Use the new paired control from the same VL checkpoint and backend to measure the image gap. The 300 fresh cases have no historical score in this table.

## Rebuild locally

Run from the project root on Windows. The renderer used Python 3.12, Pillow 13.0.0 and uharfbuzz 0.57.0 with its RasterDraw API. The speech dry run needs only the standard library.

```powershell
$env:PYTHONUTF8 = "1"
python -B scripts/make_image_set.py
python -B scripts/voice_pipeline.py --dry-run
python -B -m unittest discover -s scripts
python -B scripts/stage_mm.py
```

Both frozen benchmark samples exclude multi-turn and pending cases. With seed 11 each sample takes at least one case from each of the 47 observed language, script and decision combinations, then fills the largest shortfall from proportional allocation. Each case is one observation. The samples overlap and can contain partial counterfactual groups, so there is no group score.

| Source | Cases | Roman | Native | Mixed | Apply | Clarify | Reject |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Benchmark images | 200 | 131 | 57 | 12 | 121 | 61 | 18 |
| Benchmark speech | 150 | 98 | 41 | 11 | 87 | 47 | 16 |

The renderer also reads the completed in-project freeze `bench/fresh_v0.jsonl` if present. This build includes all 300 fresh cases. In 40 pending turns the earlier question and context stay in the JSON. The current reply alone goes in the image. To use another finalized copy, pass `--fresh data/fresh_test.jsonl`. Keep partial files under a different name.

## What the model receives

The renderer draws 167 incoming chat bubbles, 167 printed slips and 166 ruled notes. HarfBuzz checks each printable character in the chosen font, shapes each script run and rejects missing glyphs or empty word rasters. Nirmala UI handles Indic scripts. Segoe UI, Consolas and Segoe Print provide the Latin styles. Wrapping uses rendered widths. Each ID seeds mild rotation, blur and a JPEG round trip before PNG encoding.

Each line in `data/image_set/manifest.jsonl` has an ID, relative PNG name, source, language, script, style, input without the current message and gold output. `controls.jsonl` holds the original messages by ID. The image prompt uses the unchanged `op-prompt-2` system message, one image, then the usual compact user JSON with this replacement field.

```json
{"message":"The customer's message is in the attached image."}
```

Only the user input and the image enter the model. The text control restores the original message and omits the image. Voice uses the same text prompt with the ASR transcript, even when it is empty. There is no transcript correction or substitution from gold.

## Kaggle handoff

`data/kaggle_mm/` is the private dataset staging folder. It includes the runtime files, frozen benchmark, images and **original** run 1 adapter. Keep its directory tree when mounting as `mohithdwd/orderpatch-mm-eval`. The kernel in `kaggle/mm_kernel/` is a private Python script with GPU and internet enabled. Nothing was uploaded. The existing fast kernel's adapter dataset uses renamed text keys and is incompatible.

Set `LIMIT = 3` in `run.py` for three image pairs and three speech cases. Set it to zero for all cases. A short prefix is a smoke test. The script sets up separate speech and inference environments, merges once in temporary storage, then runs images on GPU 0 and voice on GPU 1. With one visible GPU the jobs run sequentially. Check `merge.log`, `images.log` and `voice.log` under `/kaggle/working`.

The merge loads `Qwen/Qwen3.5-4B` as `Qwen3_5ForConditionalGeneration` in fp16, checks the original `model.language_model.layers` layout, compares nonzero LoRA B counts before and after loading and checks for the visual module after merging. It saves the processor too. On the local empty model structure all 256 tensor names and shapes matched and 128/128 B tensors were nonzero **on disk**. Check the actual loaded count in the merge log. The local cached tokenizer and image processor gave a maximum image prompt of 2,945 tokens including image patches. The run allows 4,096 total and 400 new tokens.

vLLM 0.35 runs greedy decoding with thinking off, at most 64 sequences and one image per image request. On failure a fresh process retries the whole job with Transformers. For the paired job both arms use the same backend. To run individual stages in the prepared Kaggle environments, use these commands from the mounted dataset root. Here `python` is the inference environment and `$SPEECH_PYTHON` is the speech interpreter.

```sh
python baselines/vllm_vision_infer.py merge --adapter adapter --out /tmp/mm-merged
python baselines/vllm_vision_infer.py images --model /tmp/mm-merged --out /kaggle/working --limit 3
python scripts/voice_pipeline.py --model /tmp/mm-merged --speech-python "$SPEECH_PYTHON" --out /kaggle/working/voice --limit 3
```

Use `--backend hf` or `--backend vllm` on either inference command to force one backend.

## Reading the outputs

* `image.jsonl` and `text.jsonl` contain one ID and raw response per selected case. `image_report.json` reports exact accuracy overall, by language and by source. The gap is 100 times text accuracy minus 100 times image accuracy, in percentage points. Positive values mean images scored lower.
* `voice/manifest.jsonl` maps IDs to source messages and WAV files. Indic Parler reads the message with a language-specific voice description. Whisper receives 16 kHz audio with language detection and transcription enabled. `voice/transcripts.jsonl` stores its output and `voice/inputs.jsonl` stores the changed model inputs.
* `voice/asr_report.json` reports total word edits divided by total reference words, normalized transcript exact rate and empty transcript count overall and by language. Normalization uses NFC, case folding, punctuation as spaces and whitespace splitting. Vowel marks remain. No transliteration or numeral equivalence is applied. The 150 source messages have 1,669 reference words under these rules.
* `voice/voice.jsonl` stores raw predictions. `voice/voice_report.json` includes speech metrics and order accuracy. Both modalities grade the original case with `orderpatch.core.score_one`. Apply requires the right final order, clarify the right reason and candidate set, and reject a valid rejection. Invalid responses score zero. Missing, duplicate or extra IDs fail the run.

## Limits and licences

These are synthetic messages rendered in fonts or spoken by TTS. They do not measure real handwriting, camera glare, regional speakers or noisy voice notes. The code-mixed pool gets a Hindi and English description. Romanized Indic text and fictional names can be mispronounced. Script changes alone can raise word error even when the order is correct. The speech score combines synthesis, transcription and order interpretation.

Expected licences are Apache-2.0 for Qwen3.5-4B, `ai4bharat/indic-parler-tts` and the configured Google FLAN-T5 description tokenizer, and MIT for `openai/whisper-large-v3-turbo`. The speech script checks the speech model and tokenizer card metadata on Kaggle, logs revisions and stops on a mismatch. These remote checks, dependency installation and GPU execution remain unverified offline.

OrderBench-IN v0, OrderPatch project, is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This evaluation samples its records and changes the message medium. The private bundle also includes separate fresh cases and adapter weights. It contains no font files.
