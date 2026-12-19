from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from orderpatch.adapters.catalogue import import_catalogue
from orderpatch.core import InvalidOutput
from orderpatch.grammar import order_schema
from orderpatch.prompt import messages
from orderpatch.runtime import BackendError, FakeBackend, OpenAIBackend, new_request, propose
from orderpatch.validate import InvalidInput

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.request = new_request(import_catalogue(EXAMPLES / "catalogue.csv"), "River Tea 2 cartons",
                                   current=[dict(sku="001", qty=3)])
        self.reply = json.loads((EXAMPLES / "reply.json").read_text(encoding="utf-8"))

    def test_apply_and_reuse(self):
        original = deepcopy(self.request)
        out = propose(self.request, FakeBackend(self.reply))
        self.assertEqual(self.request, original)
        self.assertEqual(out, dict(decision="apply", operations=self.reply["operations"],
                                   draft_after=[dict(sku="001", qty=48)], question=None, held_by_guard=False,
                                   reason=None))
        self.request.update(current=out["draft_after"], message="River Tea 2 more cartons")
        self.reply["operations"][0]["op"] = "add"
        self.assertEqual(propose(self.request, FakeBackend(self.reply))["draft_after"][0]["qty"], 96)

    def test_cancel_and_repeat(self):
        self.request.update(message="cancel entire order")
        self.reply["operations"] = [{"op": "cancel"}]
        self.assertEqual(propose(self.request, FakeBackend(self.reply))["draft_after"], [])
        self.request.update(previous=[dict(sku="002", qty=1.5)], message="repeat previous order")
        self.reply["operations"] = [{"op": "repeat_previous"}]
        self.assertEqual(propose(self.request, FakeBackend(self.reply))["draft_after"], self.request["previous"])

    def test_guard_no_write(self):
        self.request["message"] = "River Tea 3 cartons"
        out = propose(self.request, FakeBackend(self.reply))
        self.assertTrue(out["held_by_guard"])
        self.assertTrue(out["question"])
        self.assertEqual(out["decision"], "clarify")
        self.assertEqual(out["operations"], [])
        self.assertEqual(out["draft_after"], self.request["current"])
        out["draft_after"][0]["qty"] = 15
        self.assertEqual(self.request["current"][0]["qty"], 3)

    def test_no_fractional_pieces(self):
        self.request.update(message="River Tea 0.5 cartons")
        self.request["catalogue"][0]["units"]["CTN"] = 13
        self.reply["operations"][0]["qty"] = 0.5
        out = propose(self.request, FakeBackend(self.reply))
        self.assertTrue(out["held_by_guard"])
        self.assertEqual(out["draft_after"], self.request["current"])

    def test_clarify_and_reject(self):
        clarify = dict(reason="ambiguous_quantity", candidates=["001"], question="How much?")
        for response in [dict(decision="clarify", operations=[], clarify=clarify, reject=None),
                         dict(decision="reject", operations=[], clarify=None, reject={"reason": "not_an_order"})]:
            out = propose(self.request, FakeBackend(response))
            self.assertFalse(out["held_by_guard"])
            self.assertEqual(out["draft_after"], self.request["current"])
            self.assertEqual(out["reason"], response[out["decision"]]["reason"])
            self.assertEqual(out["question"], response[out["decision"]].get("question"))
        with self.assertRaises(InvalidOutput):
            propose(self.request, FakeBackend(dict(decision="clarify", operations=[], reject=None,
                                                   clarify=dict(clarify, candidates=[]))))

    def test_invalid_input_never_calls_model(self):
        backend = Mock()
        with self.assertRaises(InvalidInput):
            propose(dict(self.request, message=" "), backend)
        backend.complete.assert_not_called()

    def test_bad_proposal_raises(self):
        self.reply["operations"][0]["sku"] = "fake"
        for reply in ("not json", '{"x":0,"x":1}', self.reply):
            with self.assertRaises(InvalidOutput):
                propose(self.request, FakeBackend(reply))

    @patch("orderpatch.runtime.urlopen")
    def test_http_contract_and_grammar(self, send):
        for constrained in (False, True):
            send.return_value = BytesIO(json.dumps({
                "choices": [{"message": {"content": json.dumps(self.reply)}}]}).encode())
            backend = OpenAIBackend("http://localhost:8000/v1/", "local", constrained=constrained)
            self.assertEqual(propose(self.request, backend)["decision"], "apply")
            request = send.call_args.args[0]
            self.assertEqual(request.full_url, "http://localhost:8000/v1/chat/completions")
            body = json.loads(request.data)
            self.assertEqual(body["messages"], messages(self.request))
            self.assertEqual(body["model"], "local")
            if constrained:
                self.assertEqual(body["response_format"]["type"], "json_schema")
                self.assertEqual(body["response_format"]["json_schema"]["schema"], order_schema(self.request))
            else:
                self.assertNotIn("response_format", body)
        send.return_value = BytesIO(b'{"choices":[]}')
        with self.assertRaises(BackendError):
            propose(self.request, backend)
        send.side_effect = TimeoutError()
        with self.assertRaises(BackendError):
            propose(self.request, backend)

    def test_cli_offline(self):
        result = subprocess.run([sys.executable, "-B", "-m", "orderpatch", "River Tea 2 cartons",
                                 "--catalogue", "examples/catalogue.csv", "--fixture", "examples/reply.json"],
                                cwd=ROOT, capture_output=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(result.stdout)["draft_after"], [dict(sku="001", qty=48)])
