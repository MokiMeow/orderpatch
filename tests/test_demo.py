"""Exercise the CLI and the HTTP contract without opening a socket."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from demo import generate_recording_placeholder as generator
from orderpatch import demo, prompt
from orderpatch.__main__ import main
from orderpatch.uqc import GST_UQC


def apply(*lines, op="add"):
    operations = [dict(op=op, sku=sku, qty=qty, unit=unit) for sku, qty, unit in lines]
    return dict(decision="apply", operations=operations, clarify=None, reject=None)


def ask(reason, candidates, question):
    return dict(decision="clarify", operations=[], reject=None,
                clarify=dict(reason=reason, candidates=candidates, question=question))


class DemoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=demo.DEMO.parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("messages.jsonl", "catalogue.csv"):
            shutil.copyfile(demo.DEMO / name, self.root / name)
        root_patch = patch.object(demo, "DEMO", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.recording = self.root / "recorded.jsonl"
        self.replies = {
            "counter": apply(("S01", 6, "PCS"), ("S02", 3, "PCS"), ("G05", 4, "PCS")),
            "correction": apply(("S01", 2, "DOZ"), op="set"),
            "kannada": apply(("G01", 3, "KGS"), ("G04", 2, "KGS")),
            "joined": apply(("G02", 2, "KGS"), ("G03", 5, "LTR")),
            "packs": apply(("B01", 2, "BOX"), ("T03", 1, "CTN"), ("G01", 1, "BAG")),
            "absent": ask("not_in_catalogue", [], "Jhaadu ki jagah kya bheju?"),
            "size": ask("ambiguous_product", ["T01", "T02"], "250g ya 500g?"),
            "receipt": dict(decision="reject", operations=[], clarify=None, reject=dict(reason="not_an_order")),
        }
        self.requests = demo.cases()
        self.by_text = {request["message"]: key for key, (request, _) in self.requests.items()}
        http = patch("orderpatch.runtime.urlopen", side_effect=self.server)
        self.send = http.start()
        self.addCleanup(http.stop)

    def server(self, request, timeout):
        payload = json.loads(request.data)
        user = json.loads(payload["messages"][1]["content"])
        key = self.by_text[user["message"]]
        self.assertNotIn("expected", user)
        self.assertEqual(payload["messages"], prompt.messages(self.requests[key][0]))
        self.assertEqual(payload["temperature"], 0)
        self.assertFalse(payload["stream"])
        reply = json.dumps(self.replies[key])
        return BytesIO(json.dumps({"choices": [{"message": {"content": reply}}]}).encode())

    def cli(self, *args):
        with redirect_stdout(StringIO()) as stdout:
            main(["demo", *args])
        return stdout.getvalue()

    def test_live_and_exports(self):
        output = self.cli()
        self.assertEqual(prompt.PROMPT_VERSION, "op-prompt-2")
        catalogue = self.requests["counter"][0]["catalogue"]
        self.assertEqual(len(catalogue), 20)
        self.assertTrue(all(p["base_unit"] in GST_UQC for p in catalogue))
        self.assertEqual(self.send.call_count, 8)
        for call in self.send.call_args_list:
            self.assertEqual(call.args[0].full_url, "http://127.0.0.1:8080/v1/chat/completions")
        self.assertIn("8/8 decisions matched", output, output)
        for text in (*self.by_text, "24 PCS (was 6)", "25 KGS", "5 LTR", "250g ya 500g?", "Jhaadu ki jagah kya bheju?",
                     "built from the published format, not tested live"):
            self.assertIn(text, output)
        folder, = (self.root / "out").iterdir()
        self.assertEqual({p.name for p in folder.iterdir()}, {
            f"{key}.{suffix}" for key in ("counter", "correction", "kannada", "joined", "packs")
            for suffix in ("tally.xml", "ondc.json", "gst.json", "csv")})
        with (folder / "correction.csv").open(encoding="utf-8", newline="") as stream:
            self.assertEqual({r["sku"]: float(r["qty"]) for r in csv.DictReader(stream)},
                             {"S01": 24, "S02": 3, "G05": 4})
        xml = ET.parse(folder / "packs.tally.xml")
        self.assertEqual(xml.findtext(".//VOUCHERTYPENAME"), "Sales Order")
        self.assertEqual([node.text for node in xml.findall(".//ACTUALQTY")], ["24.0 PCS", "24.0 PCS", "25.0 KGS"])
        gst = json.loads((folder / "joined.gst.json").read_text(encoding="utf-8"))
        self.assertEqual([(r["Qty"], r["Unit"]) for r in gst["ItemList"]], [(2, "KGS"), (5, "LTR")])
        ondc = json.loads((folder / "joined.ondc.json").read_text(encoding="utf-8"))
        self.assertEqual(ondc["order"]["items"], [{"id": "G02-1kg", "quantity": {"count": 2}},
                                                 {"id": "G03-1L", "quantity": {"count": 5}}])
        with self.assertRaisesRegex(ValueError, "whole"):
            demo.ondc_preview([dict(sku="G02", qty=0.5)], catalogue)

    def test_capture_and_replay_recheck_raw_proposals(self):
        self.replies["joined"] = apply(("G02", 5, "KGS"), ("G03", 2, "LTR"))
        self.replies["absent"] = apply(("S01", 3, "PCS"))
        self.replies["size"] = apply(("T01", 2, "CTN"))
        with redirect_stdout(StringIO()):
            generator.main(["--base-url", "http://localhost:11434/v1/", "--model", "example"])
        self.assertEqual(self.send.call_count, 8)
        request = self.send.call_args.args[0]
        self.assertEqual(request.full_url, "http://localhost:11434/v1/chat/completions")
        self.assertEqual(json.loads(request.data)["model"], "example")
        self.send.reset_mock()
        self.send.side_effect = AssertionError("offline replay tried HTTP")
        self.assertEqual(json.loads(demo.read_rows(self.recording)["joined"]["raw"]), self.replies["joined"])
        output = self.cli("--replay", str(self.recording))
        self.assertEqual(output.count("held by guard"), 3, output)
        self.assertEqual(output.count("Ask buyer"), 3)
        self.assertIn("7/8 decisions matched", output)
        folder, = (self.root / "out").iterdir()
        self.assertEqual({p.stem for p in folder.glob("*.csv")}, {"counter", "correction", "kannada", "packs"})
        self.send.assert_not_called()

    def test_missing_or_stale_recording_never_falls_back(self):
        with redirect_stderr(StringIO()) as stderr, self.assertRaises(SystemExit):
            self.cli("--replay", str(self.recording))
        self.assertIn("Missing recording", stderr.getvalue())
        self.assertIn("generate_recording_placeholder", stderr.getvalue())
        self.send.assert_not_called()
        with redirect_stdout(StringIO()):
            generator.main([])
        self.send.reset_mock()
        rows = self.recording.read_text(encoding="utf-8").splitlines(keepends=True)
        for data, error in [(rows[:-1], "IDs"), (rows + rows[:1], "duplicate"),
                            ([rows[0].replace("prompt_sha256", "wrong")] + rows[1:], "stale")]:
            self.recording.write_text("".join(data), encoding="utf-8", newline="")
            with redirect_stderr(StringIO()) as stderr, self.assertRaises(SystemExit):
                self.cli("--replay", str(self.recording))
            self.assertIn(error, stderr.getvalue())
        self.send.assert_not_called()
        self.assertFalse((self.root / "out").exists())

    def test_invalid_output_does_not_export_or_stop_later_cases(self):
        self.replies["counter"] = apply(("unknown", 1, "PCS"))
        with redirect_stderr(StringIO()) as stderr, self.assertRaises(SystemExit):
            self.cli("--base-url", "http://localhost:8000/v1", "--model", "local")
        self.assertIn("1 invalid model response", stderr.getvalue())
        self.assertEqual(self.send.call_count, 8)
        self.assertEqual(self.send.call_args.args[0].full_url, "http://localhost:8000/v1/chat/completions")
        folder, = (self.root / "out").iterdir()
        self.assertFalse(list(folder.glob("counter.*")))
        self.assertTrue((folder / "packs.csv").exists())

    def test_interrupted_capture_leaves_no_partial_recording(self):
        def interrupted(request, timeout):
            if self.send.call_count == 3:
                raise TimeoutError()
            return self.server(request, timeout)

        self.send.side_effect = interrupted
        with redirect_stderr(StringIO()) as stderr, self.assertRaises(SystemExit):
            generator.main([])
        self.assertIn("chat completion failed", stderr.getvalue())
        self.assertEqual(self.send.call_count, 3)
        self.assertFalse(self.recording.exists())
