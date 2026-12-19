"""Synthetic speech to ASR to OrderPatch. --dry-run writes the sampling plan offline."""
import argparse
import math
import subprocess
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

# Expected model-card licences from the task. Check Hub metadata in the Kaggle speech job.
TTS = "facebook/mms-tts-*"  # CC-BY-NC-4.0, evaluation audio only (Indic Parler is gated)
ASR = "openai/whisper-large-v3-turbo"  # MIT
BASE = "Qwen/Qwen3.5-4B"  # Apache-2.0, merged with the project-owned OrderPatch VL LoRA
# Parler uses a separate description tokenizer. Resolve its exact ID from the checkpoint.
DESCRIPTION_TOKENIZERS = ("google/flan-t5-large", "google/flan-t5-base", "google/flan-t5-xl")  # Apache-2.0
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.mm_cases import exact, report, sample_cases, write_jsonl
from scripts.score import read_records


def tokens(text):
    text = unicodedata.normalize("NFC", text).casefold()
    # Preserve vowel marks. Python's \w would split many Indic words.
    return "".join(" " if unicodedata.category(c).startswith("P") else c for c in text).split()


def edits(ref, hyp):
    costs = list(range(len(hyp) + 1))
    for i, a in enumerate(ref, 1):
        new = [i]
        for j, b in enumerate(hyp, 1):
            new.append(min(costs[j] + 1, new[-1] + 1, costs[j-1] + (a != b)))
        costs = new
    return costs[-1]


def speech_stats(rows, transcripts):
    if set(transcripts) != {r["id"] for r in rows}:
        raise ValueError("ASR transcript IDs do not match the speech set")
    groups = defaultdict(list)
    for row in rows:
        ref = tokens(row["input"]["message"])
        hyp = tokens(transcripts[row["id"]]["transcript"])
        rec = (edits(ref, hyp), len(ref), ref == hyp, not hyp)
        groups[row["language"]].append(rec)
        groups["overall"].append(rec)
    stats = {}
    for language, values in sorted(groups.items()):
        distance, words, same, empty = map(sum, zip(*values))
        stats[language] = dict(n=len(values), edits=distance, words=words,
                               wer=distance / words if words else None,
                               normalized_exact=same / len(values), empty=empty)
    return stats


def transcript_inputs(rows, transcripts):
    for row in rows:
        yield dict(id=row["id"], input=dict(row["input"], message=transcripts[row["id"]]["transcript"]))


def check_card(name, expected):
    from huggingface_hub import model_info

    info = model_info(name)
    license_id = info.card_data.get("license") if info.card_data else None
    print(name, info.sha, "licence", license_id, flush=True)
    if license_id != expected:
        raise ValueError(f"review {name} licence: expected {expected}, got {license_id}")
    return info.sha


MMS = {"hindi": "hin", "kannada": "kan", "tamil": "tam", "telugu": "tel", "marathi": "mar", "english": "eng"}


def mms_code(row):
    """Meta MMS-TTS voice (ungated; CC-BY-NC-4.0, used for evaluation audio only, never released).
    Native-script text uses that language's voice; Roman-script and code-mixed text uses the English voice,
    approximating a speaker reading the romanised message aloud."""
    lang = str(row["language"]).lower()
    native = str(row.get("script", "")).lower() not in ("roman", "latin", "")
    for name, code in MMS.items():
        if lang.startswith(name) and (native or name == "english"):
            return code
    return "eng"


def synthesize(plan, dest):
    import numpy as np
    import soundfile as sf
    import torch
    from transformers import AutoTokenizer, VitsModel, set_seed

    voices = {}
    for i, row in enumerate(plan):
        code = mms_code(row)
        if code not in voices:
            name = f"facebook/mms-tts-{code}"
            voices[code] = (VitsModel.from_pretrained(name).to("cuda").eval(), AutoTokenizer.from_pretrained(name))
            print("voice", name, flush=True)
        model, tok = voices[code]
        set_seed(11 + i)
        inputs = tok(row["message"], return_tensors="pt").to("cuda")
        if inputs.input_ids.shape[-1] == 0:
            raise ValueError(f"empty TTS tokens for {row['id']} ({code})")
        with torch.inference_mode():
            audio = model(**inputs).waveform
        samples = audio.detach().float().cpu().numpy().reshape(-1)
        if not samples.size or not np.isfinite(samples).all() or not np.any(samples):
            raise ValueError(f"invalid TTS samples for {row['id']}")
        sf.write(dest / row["audio"], samples, model.config.sampling_rate)
        print(f"{row['id']} {code} {samples.size / model.config.sampling_rate:.2f}s", flush=True)


def transcribe(plan, dest):
    import soundfile as sf
    import torch
    from scipy.signal import resample_poly
    from transformers import pipeline

    asr = pipeline("automatic-speech-recognition", model=ASR, revision=check_card(ASR, "mit"),
                   torch_dtype=torch.float16, device=0, chunk_length_s=25)
    for row in plan:
        audio, rate = sf.read(dest / row["audio"], dtype="float32")
        divisor = math.gcd(rate, 16000)
        audio = resample_poly(audio, 16000 // divisor, rate // divisor)
        result = asr(audio, generate_kwargs={"task": "transcribe", "do_sample": False})
        yield dict(id=row["id"], transcript=result["text"].strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data/voice_set")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--model", help="merged VL checkpoint")
    parser.add_argument("--speech-python", default=sys.executable, help="separate Parler/Whisper environment")
    parser.add_argument("--backend", choices=("auto", "vllm", "hf"), default="auto")
    parser.add_argument("--premade", type=Path, help="folder with manifest.jsonl + audio from voice_eval/make_voice.py "
                        "(human-quality ElevenLabs voices); skips TTS")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--stage", choices=("tts", "asr"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    dest = args.out
    manifest = dest / "manifest.jsonl"
    transcript_file = dest / "transcripts.jsonl"
    if args.stage:
        plan = list(read_records(manifest).values())
        if args.stage == "tts":
            synthesize(plan, dest)
        else:
            write_jsonl(transcript_file, transcribe(plan, dest))
        return
    if args.limit < 0 or (not args.dry_run and not args.model):
        parser.error("use nonnegative --limit and supply --model for inference")
    if args.premade:
        dest.mkdir(parents=True, exist_ok=True)
        made = list(read_records(args.premade / "manifest.jsonl").values())
        cases = {}
        for bench in ("bench/fresh_v0.jsonl", "bench/external_v0.jsonl"):
            if (ROOT / bench).exists():
                cases.update(read_records(ROOT / bench))
        rows = [dict(cases[m["id"]], language=cases[m["id"]].get("language", m["voice_lang"]),
                     script=cases[m["id"]].get("script", "")) for m in made if m["id"] in cases]
        write_jsonl(manifest, (dict(id=r["id"], language=r["language"], script=r["script"],
                                    message=r["input"]["message"],
                                    audio=str((args.premade / Path(m["audio"]).name).resolve()))
                               for r, m in zip(rows, made)))
        stages = ("asr",)
    else:
        rows = sample_cases(150)[:args.limit or None]
        write_jsonl(manifest, (dict(id=r["id"], language=r["language"], script=r["script"],
                                    message=r["input"]["message"], audio=f"voice_{i:04}.wav")
                               for i, r in enumerate(rows)))
        stages = ("tts", "asr")
    if args.dry_run:
        print(f"Planned {len(rows)} speech cases in {manifest}. No audio, predictions or scores.")
        return
    for stage in stages:
        subprocess.run([args.speech_python, "-B", __file__, "--stage", stage, "--out", dest], check=True)
    transcripts = read_records(transcript_file)
    stats = speech_stats(rows, transcripts)
    report(dest / "asr_report.json", stats)
    inputs, predictions = dest / "inputs.jsonl", dest / "voice.jsonl"
    write_jsonl(inputs, transcript_inputs(rows, transcripts))
    subprocess.run([sys.executable, "-B", ROOT / "baselines/vllm_vision_infer.py", "text",
                    "--model", args.model, "--backend", args.backend, "--inputs", inputs,
                    "--out", predictions], check=True)
    report(dest / "voice_report.json", dict(tts=TTS, asr=ASR, base=BASE, speech=stats,
                                           orderpatch=exact(rows, predictions)))


if __name__ == "__main__":
    main()
