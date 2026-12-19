"""Offline release checks. Test outputs stay in a temporary project directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from orderpatch.core import execute
from orderpatch.validate import validate_input
from release import build_release as release
from release import weights
from release.collect_results import GUARD, SETS, collect, digest, heldout_scores, metadata
from release.notebook import notebook
from scripts.score import read_records, score

ROOT = release.ROOT
ADAPTER = ROOT / "runs/run5_adapter"
BASE_PRED = ROOT / "runs/kaggle_fast3/qwen4b_base_fast.jsonl"
BENCH_PRED = ROOT / "runs/out_orderpatch-eval5/op4b_run5.jsonl"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fixture():
    # Deliberately distinctive test counts to detect a hard-coded table.
    results = dict(model="runs/run5_adapter", kind="lora", guard=GUARD, prompt_version=release.PROMPT_VERSION)
    for name, (_, n) in SETS.items():
        results[name] = {key: dict(overall=dict(n=n, correct=i), counterfactual_groups=dict(n=2, correct=0),
                                   predicted_apply=1, invalid=0, wrong_applied=1)
                         for i, key in enumerate(["base", "ours", "guarded", "run2"], 1)}
    results["fresh_v1"] = None
    results["fresh_v2"] = None
    return results


class ReleaseTests(unittest.TestCase):
    def test_archive_ignores_staging_times(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            root = Path(tmp)
            member = root / "tools/score.py"
            release.copy(ROOT / "scripts/score.py", member)
            release.zip_tools(root, root / "first.zip", ["tools"])
            os.utime(member, (1000000000, 1000000000))
            release.zip_tools(root, root / "second.zip", ["tools"])
            self.assertEqual(digest(root / "first.zip"), digest(root / "second.zip"))

    def test_complete_and_pending_tables(self):
        results = fixture()
        table, _ = release.tables(results)
        self.assertIn("| Fresh v0 | OrderPatch (guarded, guard v3.5) | 3/300", table)
        self.assertIn("| Fresh v1 | pending |", table)
        self.assertIn("matched base (raw)", table)
        results["fresh_v1"] = results["fresh_v0"]
        with self.assertRaisesRegex(ValueError, "sealed"):
            release.tables(results)
        results["fresh_v1"] = None
        results["fresh_v0"]["ours"]["overall"]["n"] = 301
        with self.assertRaises(ValueError):
            release.tables(results)

    def test_schema_example(self):
        doc = (ROOT / "docs/SCHEMA.md").read_text(encoding="utf-8")
        request, answer = [json.loads(block.split("```")[0]) for block in doc.split("```json\n")[1:]]
        validate_input(request)
        self.assertEqual(execute(request, answer).final, {"S17": 48})

    def test_heldout_tables(self):
        results = fixture()
        self.assertIn("| External v0 | OrderPatch (raw) | 2/95", release.tables(results)[0])
        for name in release.HELDOUT:
            results[name] = None
        self.assertEqual(release.tables(results)[0].count("pending"), 8)

    def test_aggregate_only_import(self):
        stamps = dict(adapter_sha256="a", guard_sha256="b", numerals_sha256="c", adapter_config_sha256="d")
        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            path = Path(tmp) / "summary.json"
            self.assertEqual(heldout_scores(None, stamps), dict.fromkeys(release.HELDOUT))
            with self.assertRaises(FileNotFoundError):
                heldout_scores(path, stamps)
            reports = fixture()["external_v0"]
            reports["ours"]["extra"] = "ignore"
            weights.write_json(path, dict(**stamps, external_v0=reports))
            imported = heldout_scores(path, stamps)
            self.assertIsNone(imported["fresh_v0"])
            self.assertEqual(imported["external_v0"], fixture()["external_v0"])
            for key in stamps:
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                    heldout_scores(path, {**stamps, key: "stale"})
            for key in ("fresh_v1", "fresh_v2"):
                weights.write_json(path, dict(**stamps, **{key: reports}))
                with self.assertRaisesRegex(ValueError, "sealed"):
                    heldout_scores(path, stamps)

    def test_pins_before_scoring(self):
        for target in ("GUARDS", "NUMERALS_SHA256", "PROMPT_SHA256"):
            value = {GUARD: "stale"} if target == "GUARDS" else "stale"
            with patch("release.collect_results." + target, value), self.assertRaisesRegex(ValueError, "SHA-256"):
                metadata(ADAPTER)
        with self.assertRaisesRegex(ValueError, "v3.5"):
            metadata(ADAPTER, "v3")

    @unittest.skipUnless((ROOT / "runs/merge57_adapter/adapter_config.json").is_file() and BASE_PRED.is_file(),
                         "local merge and matched base unavailable")
    def test_merge_pending_bench(self):
        adapter = ROOT / "runs/merge57_adapter"
        results = collect(adapter, {"base": BASE_PRED})
        self.assertEqual(results["model"], "runs/merge57_adapter")
        self.assertEqual(set(results["orderbench_v0"]), {"base"})
        table, effects = release.tables(results)
        self.assertIn("| OrderBench-IN v0 | OrderPatch (raw) | pending", table)
        self.assertEqual(effects, "")

    def test_no_stale_results_or_overwrites(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            out = Path(tmp)
            with self.assertRaisesRegex(ValueError, "does not match"):
                release.build(ADAPTER, "full", fixture(), out)
            weights.write_json(out / "keep.json", [1])
            with self.assertRaisesRegex(ValueError, "empty"):
                release.build(ADAPTER, "lora", fixture(), out)
            self.assertEqual(read(out / "keep.json"), [1])

    def test_unresolved_licence_blocks_public_metadata(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            dest = Path(tmp)
            for folder in ("kaggle_model", "kaggle_dataset", "kaggle_notebook"):
                (dest / folder).mkdir()
            release.write(dest / "kaggle_dataset/README.md", "Test")
            card = release.model_card("full", dict(expected=1, matched=1), *release.tables(fixture()),
                                      "Example", "test")
            self.assertIn("library_name: transformers", card)
            saved = release.LICENCE
            release.LICENCE = "LICENCE_TBD"
            try:
                with self.assertRaisesRegex(ValueError, "LICENCE_TBD"):
                    release.kaggle_metadata(dest, "full", card, True)
                with self.assertRaisesRegex(ValueError, "LICENCE_TBD"):
                    release.build(ADAPTER, "lora", fixture(), dest / "public", public=True)
            finally:
                release.LICENCE = saved
            self.assertFalse((dest / "public").exists())

    def test_full_shard_layout(self):
        import torch
        from safetensors.torch import save_file, load_file
        from transformers import Qwen3_5TextConfig

        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            src = Path(tmp)
            dest = src / "out"
            dest.mkdir()
            index = {}
            for i, key in enumerate(("model.language_model.norm.weight", "model.language_model.embed_tokens.weight")):
                filename = f"shard-{i}.safetensors"
                tensors = {key: torch.tensor([float(i)])}
                if i == 0:
                    tensors["model.visual.test"] = torch.zeros(1)
                    tensors["mtp.test"] = torch.zeros(1)
                save_file(tensors, src / filename)
                index.update(dict.fromkeys(tensors, filename))
            weights.write_json(src / "model.safetensors.index.json", {"weight_map": index})
            self.assertEqual(weights.export_full(src, dest, Qwen3_5TextConfig()), {"vision": 1, "mtp": 1})
            files = weights.shards(dest)
            self.assertEqual(len(files), 2)
            repacked = {key: value.item() for path in files for key, value in load_file(path).items()}
            self.assertEqual(repacked, {"model.norm.weight": 0, "model.embed_tokens.weight": 1})

    def test_local_merge_and_reload(self):
        """Use a tiny random text model for the real PEFT and Transformers code paths."""
        import torch
        from peft import LoraConfig, get_peft_model
        from tokenizers import Tokenizer
        from tokenizers.models import WordLevel
        from transformers import AutoModelForCausalLM, PreTrainedTokenizerFast, Qwen3_5TextConfig
        from release.inference import Backend, load_model

        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            base, adapter, full = (Path(tmp) / name for name in ("base", "adapter", "full"))
            config = Qwen3_5TextConfig(vocab_size=4, hidden_size=16, intermediate_size=32,
                                      num_hidden_layers=1, num_attention_heads=2,
                                      num_key_value_heads=1, head_dim=8, layer_types=["full_attention"],
                                      eos_token_id=1, pad_token_id=0)
            model = AutoModelForCausalLM.from_config(config)
            model.save_pretrained(base)
            vocab = {"pad": 0, "end": 1, "ask": 2, "unk": 3}
            tok = PreTrainedTokenizerFast(tokenizer_object=Tokenizer(WordLevel(vocab, unk_token="unk")),
                                         pad_token="pad", eos_token="end", unk_token="unk",
                                         chat_template="{{ messages[0]['content'] }}")
            tok.save_pretrained(base)
            pm = get_peft_model(model, LoraConfig(r=2, target_modules=["q_proj"], task_type="CAUSAL_LM"))
            for name, param in pm.named_parameters():
                if ".lora_B." in name:
                    torch.nn.init.constant_(param, 0.1)
            pm.save_pretrained(adapter)
            tok, merged = load_model(adapter, base, device="cpu")
            self.assertFalse(any(".lora_" in name for name, _ in merged.named_parameters()))
            merged.save_pretrained(full)
            tok.save_pretrained(full)
            stats = weights.verify(full, "full", config)
            self.assertEqual(stats["matched"], len(merged.state_dict()))
            tok, reloaded = load_model(full, device="cpu")
            with torch.no_grad():
                reloaded.lm_head.weight.zero_()
            tok.eos_token = "pad"  # stop after the first greedy token
            self.assertEqual(Backend(tok, reloaded).complete([{"role": "user", "content": "ask"}]), "")


@unittest.skipUnless(all(path.is_file() for path in (ADAPTER / "adapter_model.safetensors", BASE_PRED, BENCH_PRED)),
                     "local run 5 adapter or OrderBench predictions unavailable")
class RunFiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(dir=ROOT / "release")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.out = Path(cls.temp.name) / "out"
        src = Path(cls.temp.name) / "results.json"
        subprocess.run([sys.executable, "-B", "release/collect_results.py", "--adapter", str(ADAPTER),
                        "--base-pred", str(BASE_PRED), "--bench-pred", str(BENCH_PRED),
                        "--results", str(src)], cwd=ROOT, check=True)
        cls.results = read(src)
        subprocess.run([sys.executable, "-B", "release/build_release.py", "--adapter", str(ADAPTER),
                        "--results", str(src), "--out", str(cls.out)],
                       cwd=ROOT, check=True, stdout=subprocess.PIPE)

    def test_stale_stamps(self):
        results = {**fixture(), **metadata(ADAPTER)}
        for key in ("guard", "guard_sha256", "adapter_sha256", "adapter_config_sha256",
                    "numerals_sha256", "benchmark_sha256", "prompt_sha256", "prompt_version", "decoding"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                release.build(ADAPTER, "lora", {**results, key: "stale"}, self.out.parent / "bad")

    def test_prediction_digest_mismatch(self):
        results = read(self.out.parent / "results.json")
        results["predictions"]["ours"]["sha256"] = "stale"
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            release.build(ADAPTER, "lora", results, self.out.parent / "bad")
        self.assertFalse((self.out.parent / "bad").exists())

    def test_isolated_model_and_zip_imports(self):
        release.check_imports(self.out / "hf")
        release.check_imports(self.out / "kaggle_model/orderpatch.zip")

    def test_package_only_replay(self):
        replay = subprocess.run([sys.executable, "-I", "-S", "-B", "replay.py"],
                                cwd=self.out, check=True, capture_output=True)
        reports = json.loads(replay.stdout)
        self.assertEqual(reports, self.results["orderbench_v0"])
        for key, exact, wrong in (("base", 43, 28), ("ours", 1285, 119), ("guarded", 1296, 12)):
            self.assertEqual(reports[key]["overall"]["correct"], exact)
            self.assertEqual(reports[key]["wrong_applied"], wrong)

    def test_replay_rejects_changed_scores_and_pins(self):
        path = self.out / "manifest.json"
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        for field, error in (("scores", "replay disagrees"), ("numerals_sha256", "digest disagrees")):
            manifest = json.loads(original)
            if field == "scores":
                manifest[field]["orderbench_v0"]["guarded"]["wrong_applied"] += 1
            else:
                manifest[field] = "stale"
            weights.write_json(path, manifest)
            proc = subprocess.run([sys.executable, "-I", "-S", "-B", "replay.py"],
                                  cwd=self.out, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(error, proc.stderr)

    def test_tensor_equivalence_and_private_metadata(self):
        import torch
        import yaml
        from safetensors.torch import load_file

        hf, km = self.out / "hf", self.out / "kaggle_model"
        cfg = read(hf / "adapter_config.json")
        self.assertEqual(cfg["base_model_name_or_path"], weights.BASE)
        self.assertIsNone(cfg["exclude_modules"])
        self.assertFalse((hf / "trainer_state.json").exists())
        manifest = read(self.out / "manifest.json")
        self.assertEqual(manifest["guard_sha256"], digest(hf / "orderpatch/safety.py"))
        self.assertEqual(manifest["numerals_sha256"], digest(hf / "orderpatch/numerals.py"))
        self.assertEqual(manifest["packaged_adapter_sha256"], digest(km / "adapter_model.safetensors"))
        self.assertEqual(manifest["adapter_sha256"], digest(ADAPTER / "adapter_model.safetensors"))
        self.assertEqual(manifest["tensors"]["matched"], 256)
        self.assertEqual(manifest["tensors"]["dropped"], 0)
        raw = load_file(ADAPTER / "adapter_model.safetensors")
        fixed = load_file(hf / "adapter_model.safetensors")
        self.assertEqual(len(fixed), len(raw))
        for key, tensor in raw.items():
            self.assertTrue(torch.equal(tensor, fixed[key.replace("model.language_model.", "model.")]))
        card = (hf / "README.md").read_text(encoding="utf-8")
        meta = yaml.safe_load(card.split("---", 2)[1])
        self.assertEqual(meta["library_name"], "peft")
        self.assertEqual(meta["language"], "en hi kn ta te mr".split())
        self.assertEqual(meta["license"], "apache-2.0")
        self.assertIn("## Failed example", card)
        self.assertIn("OrderPatch after the guard", card)
        self.assertIn("built from the published format, not tested live", card)
        self.assertIn("No text is released", card)
        self.assertIn("| Fresh v1 | pending |", card)
        self.assertNotIn(chr(0x2014), card)
        self.assertNotRegex(card, "@[A-Z_]+@")
        for block in card.split("```python\n")[1:]:
            compile(block.split("```")[0], "model card", "exec")
        self.assertTrue(read(km / "model-metadata.json")["isPrivate"])
        self.assertTrue(read(self.out / "kaggle_dataset/dataset-metadata.json")["isPrivate"])
        self.assertTrue(read(self.out / "kaggle_notebook/kernel-metadata.json")["is_private"])

    def test_reject_partial_and_wrong_shape(self):
        from safetensors.torch import load_file, save_file

        with tempfile.TemporaryDirectory(dir=ROOT / "release") as tmp:
            dest = Path(tmp)
            hf = self.out / "hf"
            release.copy(hf / "adapter_config.json", dest / "adapter_config.json")
            state = load_file(hf / "adapter_model.safetensors")
            key, tensor = state.popitem()
            config = weights.config_for(ADAPTER)
            for error in ("missing", "wrong shape"):
                save_file(state, dest / "adapter_model.safetensors")
                with self.assertRaisesRegex(ValueError, error + r"=\['"):
                    weights.verify(dest, "lora", config)
                state[key] = tensor[:1].clone()

    def test_both_packaged_scorers(self):
        for folder in ("hf_bench", "kaggle_dataset"):
            root = self.out / folder
            if folder == "kaggle_dataset":
                with ZipFile(root / "orderbench_tools.zip") as archive:
                    archive.extractall(root)
            expected = {"orderbench_v0.jsonl"}
            if folder == "kaggle_dataset":
                expected.update({"orderbench_base.jsonl", "orderbench_ours.jsonl"})
            self.assertEqual({p.name for p in root.rglob("*.jsonl")}, expected)
            bench = (root / "bench" if folder == "hf_bench" else root) / "orderbench_v0.jsonl"
            report = root / "score.json"
            subprocess.run([sys.executable, "-I", "-B", "scripts/score.py", "--bench", str(bench),
                            "--self-test", "--out", str(report)], cwd=root, check=True, stdout=subprocess.PIPE)
            self.assertEqual(read(report)["overall"]["accuracy"], 1.0)
            self.assertEqual(read(report)["counterfactual_groups"]["accuracy"], 1.0)

    def test_notebook_sample_and_scoring(self):
        doc = read(self.out / "kaggle_notebook/orderpatch.ipynb")
        self.assertEqual(doc, notebook("lora", digest(self.out / "kaggle_dataset/orderbench_scores.json")))
        cells = ["".join(cell["source"]) for cell in doc["cells"] if cell["cell_type"] == "code"]
        for code in cells:
            compile(code, "notebook", "exec")
        ns = {"read_records": read_records, "bench": self.out / "kaggle_dataset/orderbench_v0.jsonl"}
        exec(cells[2], ns)
        sample = ns["sample"]
        report = score(sample, {k: json.dumps(r["output"]) for k, r in sample.items()})
        self.assertEqual(report["overall"]["correct"], 50)
        self.assertEqual(report["counterfactual_groups"]["correct"], 2)

    def test_isolated_runtime_and_notebook_imports(self):
        # CPU replay must work without the model, project, pip or site packages.
        doc = read(self.out / "kaggle_notebook/orderpatch.ipynb")
        meta = read(self.out / "kaggle_notebook/kernel-metadata.json")
        self.assertFalse(meta["enable_gpu"] or meta["enable_internet"] or meta["model_sources"])
        program = "\n".join("".join(c["source"]) for c in doc["cells"] if c["cell_type"] == "code")
        program = program.replace('Path("/kaggle/input")', 'Path.cwd()')
        inputs = Path(self.temp.name) / "input"
        for name in ("orderbench_tools.zip", "orderbench_v0.jsonl", "orderbench_base.jsonl",
                     "orderbench_ours.jsonl", "orderbench_scores.json"):
            release.copy(self.out / "kaggle_dataset" / name, inputs / name)
        cmd = [sys.executable, "-I", "-S", "-B", "-c", program]
        for expanded in (False, True):
            if expanded:
                with ZipFile(inputs / "orderbench_tools.zip") as archive:
                    archive.extractall(inputs)
                (inputs / "orderbench_tools.zip").unlink()
            subprocess.run(cmd, cwd=inputs, check=True, capture_output=True)
            self.assertEqual(read(inputs / "orderbench_replayed.json"), self.results["orderbench_v0"])
        release.write(inputs / "orderbench_ours.jsonl", "")
        result = subprocess.run(cmd, cwd=inputs, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256 mismatch", result.stderr)
        card = (self.out / "hf/README.md").read_text(encoding="utf-8")
        example = card.split("```python\n")[1].split("tok, model =")[0]
        program = """import sys
sys.path.insert(0, ".")
from orderpatch.runtime import FakeBackend
""" + example + """
reply = dict(decision="apply", operations=[dict(op="add", sku="T1", qty=2, unit="CTN")],
             clarify=None, reject=None)
assert propose(request, FakeBackend(reply))["draft_after"] == [dict(sku="T1", qty=48)]
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", program], cwd=self.out / "hf", check=True)
