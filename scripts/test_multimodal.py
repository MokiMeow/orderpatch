"""Offline checks. Run from the repository root with python -m unittest scripts.test_multimodal."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from baselines.vllm_vision_infer import IMAGE_NOTE, generate, image_messages, paired_cases
from orderpatch.prompt import SYSTEM
from scripts.mm_cases import DEFAULT_BENCH, exact, read_records, sample_cases, write_jsonl
from scripts.voice_pipeline import edits, speech_stats, tokens, transcript_inputs

ROOT = Path(__file__).resolve().parents[1]
FRESH = ROOT / "bench/fresh_v0.jsonl"


class Cases(unittest.TestCase):
    def test_proportional_strata_and_seed(self):
        def strata(rows):
            return {(r["language"], r["script"], r["output"]["decision"]) for r in rows}
        eligible = [r for r in read_records(DEFAULT_BENCH).values()
                    if r["split"] != "multi_turn" and r["input"]["pending"] is None]
        for n in (150, 200):
            rows = sample_cases(n)
            self.assertEqual(len(rows), n)
            self.assertEqual(len({r["id"] for r in rows}), n)
            self.assertEqual(rows, sample_cases(n))
            self.assertEqual(strata(rows), strata(eligible))
            self.assertTrue(all(r["input"]["pending"] is None for r in rows))

    def test_image_prompt(self):
        context = {"business": {"id": "S"}, "pending": {"message": "earlier order"}}
        chat = image_messages(context)
        self.assertEqual(chat[0], {"role": "system", "content": SYSTEM})
        image, body = chat[1]["content"]
        self.assertEqual(image, {"type": "image"})
        self.assertEqual(json.loads(body["text"]), dict(context, message=IMAGE_NOTE))
        self.assertNotIn("message", context)
        with self.assertRaises(ValueError):
            image_messages(dict(context, message="leak"))

    def test_voice_dry_run(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            dest = Path(temp)
            subprocess.run([sys.executable, "-B", "-S", ROOT / "scripts/voice_pipeline.py",
                            "--dry-run", "--out", dest], check=True)
            self.assertEqual(list(dest.iterdir()), [dest / "manifest.jsonl"])
            plan = read_records(dest / "manifest.jsonl")
            self.assertEqual(list(plan), [r["id"] for r in sample_cases(150)])
            for r in sample_cases(150):
                self.assertEqual(plan[r["id"]]["message"], r["input"]["message"])

    def test_transcript_scoring_and_empty_audio_result(self):
        self.assertEqual(tokens("  Hindi, दूध!  ಬೇಕು?"), ["hindi", "दूध", "ಬೇಕು"])
        self.assertEqual(edits(["a", "b", "c"], ["a", "d", "b", "x"]), 2)
        rows = [dict(id="A", language="a", input=dict(message="one two three", pending=None)),
                dict(id="B", language="b", input=dict(message="four", pending=None))]
        transcripts = {"B": dict(transcript=""), "A": dict(transcript="ONE  two, three!")}
        summary = speech_stats(rows, transcripts)
        self.assertEqual(summary["overall"]["wer"], .25)
        self.assertEqual(summary["overall"]["normalized_exact"], .5)
        self.assertEqual(summary["b"]["empty"], 1)
        self.assertEqual(summary["a"]["wer"], 0)
        out = list(transcript_inputs(rows, transcripts))
        self.assertEqual(out[1]["input"], dict(message="", pending=None))
        self.assertEqual(rows[1]["input"]["message"], "four")
        with self.assertRaises(ValueError):
            speech_stats(rows, {"B": transcripts["B"]})

    def test_reject_missing_or_duplicate_controls(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            manifest = Path(temp) / "manifest.jsonl"
            write_jsonl(manifest, [{"id": "X"}])
            for keys in (["Y"], ["X", "X"]):
                write_jsonl(manifest.with_name("controls.jsonl"), [{"id": k} for k in keys])
                with self.assertRaises(ValueError):
                    paired_cases(manifest, 1)


@unittest.skipUnless(os.name == "nt", "requires installed Windows fonts")
class Renderer(unittest.TestCase):
    def test_shaping_and_corruption(self):
        from scripts.make_image_set import STYLES, render, word
        for style in STYLES:
            text = "चार बॉक्स ಕಳುಹಿಸಿ\nரெண்டு డజన్ extra"
            img = render(text, style, 11)
            self.assertEqual(img.mode, "RGB")
            self.assertEqual(img.tobytes(), render(text, style, 11).tobytes())
            self.assertNotEqual(img.tobytes(), render(text, style, 12).tobytes())
            for token in text.split():
                self.assertIsNotNone(word(token, style)[0].getbbox())
        with self.assertRaisesRegex(ValueError, "U\\+10FFFF"):
            render("order \U0010ffff", "chat", 1)
        with self.assertRaises(ValueError):
            render(" ", "slip", 1)

    def test_manifest_pixels_and_scoring(self):
        from PIL import Image
        from scripts.make_image_set import build
        source = sample_cases(200)
        if FRESH.is_file():
            source.extend(read_records(FRESH).values())
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            dest = Path(temp)
            build(dest, FRESH)
            manifest = dest / "manifest.jsonl"
            entries = read_records(manifest)
            rows = paired_cases(manifest, 0)
            self.assertEqual(len(rows), len(source))
            self.assertEqual(len(set(r["image"] for r in rows)), len(rows))
            self.assertEqual(paired_cases(manifest, 2), rows[:2])
            styles = Counter()
            digests = set()
            for row, expected in zip(rows, source, strict=True):
                self.assertEqual(row["id"], expected["id"])
                self.assertEqual(row["input"], expected["input"])
                self.assertEqual(row["output"], expected["output"])
                self.assertNotIn("message", row["context"])
                entry = entries[row["id"]]
                styles[entry["style"]] += 1
                with Image.open(row["image"]) as im:
                    self.assertEqual(im.format, "PNG")
                    lo, hi = im.convert("L").getextrema()
                    self.assertGreater(hi - lo, 100)
                    digests.add(hashlib.sha256(im.tobytes()).digest())
            self.assertEqual(len(digests), len(rows))
            self.assertEqual(set(styles), {"chat", "slip", "note"})
            self.assertLessEqual(max(styles.values()) - min(styles.values()), 1)
            pred = dest / "pred.jsonl"
            write_jsonl(pred, (dict(id=r["id"], raw=json.dumps(r["output"])) for r in source))
            self.assertEqual(exact(rows, pred)["overall"]["correct"], len(rows))
            with self.assertRaises(ValueError):
                exact(rows[1:], pred)

            class Template:
                def apply_chat_template(self, chat, **kwargs):
                    return json.dumps(chat)
            def check(requests):
                for req in requests:
                    self.assertEqual(req["multi_modal_data"]["image"].mode, "RGB")
                    self.assertIn(IMAGE_NOTE, req["prompt"])
                    yield "invalid output"
            generate(rows[:3], Template(), check, pred, image=True)
            self.assertEqual(exact(rows[:3], pred)["invalid"], 3)


if __name__ == "__main__":
    unittest.main()
