"""Check the published aggregates and the offline release without running inference."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from orderpatch import core, demo
from release.build_release import package_runtime
from release import final_results as final
from release.collect_results import collect, heldout_scores, prediction_path
from release.replay import BENCH

ROOT = final.ROOT
ADAPTER = ROOT / "runs/merge710_adapter"
PATHS = {"base": ROOT / "runs/kaggle_fast3/qwen4b_base_fast.jsonl",
         "ours": ROOT / "runs/bench_merge710.jsonl"}


class FinalReleaseTests(unittest.TestCase):
    def test_log_is_specific_to_the_final_merge(self):
        stamps = dict(adapter_sha256=final.WEIGHTS, adapter_config_sha256=final.CONFIG)
        data = heldout_scores(final.LOG, stamps)
        sealed = data["fresh_v2"]
        self.assertEqual(sealed["base"]["invalid"], 257)
        for system, correct, wrong, groups in (("base", 28, None, None), ("base_guarded", 28, 1, 0),
                                                ("ours", 229, None, None), ("guarded", 230, 4, 8)):
            row = sealed[system]
            self.assertEqual(row["overall"], dict(n=300, correct=correct))
            self.assertEqual(row["wrong_applied"], wrong)
            if groups is not None:
                self.assertEqual(row["counterfactual_groups"], dict(n=10, correct=groups))
        self.assertTrue(data["fresh_v1"]["historical"])
        self.assertEqual(data["fresh_v1"]["model"], "merge 7+9")
        self.assertEqual(data["fresh_v0"]["guarded"]["counterfactual_groups"], dict(n=10, correct=7))
        for name, raw, guarded in (("fresh_v0", 244, 235), ("external_v0", 68, 64)):
            self.assertEqual(data[name]["ours"]["overall"]["correct"], raw)
            self.assertEqual(data[name]["guarded"]["overall"]["correct"], guarded)
        self.assertEqual(data["fresh_v1"]["guarded"]["overall"], dict(n=300, correct=222))
        self.assertEqual(data["fresh_v1"]["ours"]["wrong_applied"], 47)
        self.assertEqual(data["fresh_v1"]["base_guarded"]["overall"]["correct"], 28)
        self.assertEqual(data["fresh_v0"]["base"]["wrong_applied"], 13)
        self.assertEqual(set(final.artifact_hashes()), {"gguf_sha256", "demo_recording_sha256"})
        self.assertEqual(data["external_v0"]["guarded"]["wrong_applied"], 1)
        self.assertIsNone(data["external_v0"]["ours"]["wrong_applied"])
        self.assertIsNone(data["fresh_v0"]["ours"]["wrong_applied"])
        self.assertEqual(final.wilson(62, 95), "55.3% to 74.1%")
        for key in stamps:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "frozen"):
                heldout_scores(final.LOG, {**stamps, key: "other"})

    def test_excluded_prediction_names(self):
        for name in ("fresh/generated", "ext/generated", "external/generated", "run_v1", "v1/answers",
                     "sealed/pred", "v2/answers", "run_v2"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "OrderBench"):
                prediction_path(ROOT / "runs" / (name + ".jsonl"))

    def test_offline_fixture_matches_demo_prompts(self):
        rows = demo.load_replay(ROOT / "demo/fixture.jsonl", demo.cases())
        self.assertEqual(len(rows), 8)
        self.assertTrue(all("fixture" in row["model"] for row in rows.values()))

    def test_recorded_demo_in_both_packages(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            folder = Path(tmp)
            package_runtime(folder, folder, recorded=True)
            with ZipFile(folder / "orderpatch.zip") as archive:
                for name in ("recorded.jsonl", "fixture.jsonl", "TRANSCRIPT.txt"):
                    self.assertEqual(archive.read("demo/" + name), (ROOT / "demo" / name).read_bytes())
            recording = folder / "demo/recorded.jsonl"
            transcript = (folder / "demo/TRANSCRIPT.txt").read_text(encoding="utf-8").strip()
            with patch.object(demo, "DEMO", folder / "demo"), redirect_stdout(StringIO()) as stdout:
                replies = demo.load_replay(recording, demo.cases())
                self.assertTrue(all(r["model"] == "orderpatch" for r in replies.values()))
                demo.main(["--replay", str(recording)])
            body = stdout.getvalue().split("Draft previews saved in")[0].strip()
            # Preserve the recorded questions even when the runtime changes
            # the buyer-facing wording to match the input script.
            for key, displayed in {
                "absent": "This item is not in our list. What would you like instead?",
                "size": "Which one do you want: Pivaro Tea 250g, Pivaro Tea 500g?",
            }.items():
                original = core.parse_json(replies[key]["raw"])["clarify"]["question"]
                self.assertIn("  Ask buyer  " + original, transcript)
                self.assertIn("  Ask buyer  " + displayed, body)
                transcript = transcript.replace(original, displayed)
            self.assertEqual(body.splitlines()[1:], transcript.splitlines()[1:])
            self.assertIn("8/8 decisions matched", body)
            original_text = (folder / "demo/TRANSCRIPT.txt").read_text(encoding="utf-8").strip()
            self.assertIn(original_text, (ROOT / "release/MODEL_CARD.md").read_text(encoding="utf-8"))

    @unittest.skipUnless((ADAPTER / "adapter_model.safetensors").is_file()
                         and all(p.is_file() for p in PATHS.values()), "local merge 7+10 replay unavailable")
    def test_final_tables_replay(self):
        data = collect(ADAPTER, PATHS, final.LOG)
        for system, correct, wrong in (("base", 43, 28), ("base_guarded", 47, 1),
                                       ("ours", 1286, 136), ("guarded", 1312, 6)):
            report = data[BENCH][system]
            splits = list(report["by_split"].values())
            self.assertEqual(len(splits), 6)
            self.assertEqual(sum(s["n"] for s in splits), 1500)
            self.assertEqual(sum(s["correct"] for s in splits), correct)
            self.assertEqual(sum(s["wrong_applied"] for s in splits), wrong)
        for name in ("MODEL_CARD.md", "README.md"):
            doc = final.render_document(ROOT / "release" / name, data)
            self.assertIn("Apache-2.0", doc)
            self.assertIn("| Sealed fresh v2 | **7+10 guarded** | 230/300", doc)
            self.assertIn("| Historical sealed fresh v1 | **7+9 guarded** | 222/300", doc)
            self.assertIn(final.selection_table(), doc)
            self.assertIn("57.4% to 76.0%", doc)
            self.assertNotIn(chr(0x2014), doc)
        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            path = Path(tmp) / "copy.md"
            path.write_text("<!-- scores -->old<!-- /scores -->", encoding="utf-8", newline="")
            with self.assertRaisesRegex(ValueError, "stale scores"):
                final.render_document(path, data)
            final.render_document(path, data, update=True)
            self.assertIn("222/300", final.render_document(path, data))
        data["predictions"]["ours"]["sha256"] = "other"
        with self.assertRaisesRegex(ValueError, "matched base"):
            final.final_tables(data)
