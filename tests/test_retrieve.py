from copy import deepcopy
import json
import unittest

from orderpatch.prompt import SYSTEM, build_prompt, messages, prompt_version
from orderpatch.retrieve import retrieve
from orderpatch.validate import validate_input


def product(sku, name, *aliases):
    return dict(sku=sku, name=name, aliases=list(aliases), base_unit="PCS", units={"PCS": 1})


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.inp = dict(
            business=dict(id="shop", industry="trade"), current=[], previous=[], pending=None,
            unit_aliases={}, message="२ चाय पत्ती",
            catalogue=[product("P1", "Salt"), product("P2", "Tea 200g", "चाय पत्ती"),
                       product("P3", "Rice"), product("P4", "Tea 500g", "चाय पत्ती"),
                       product("P5", "Sunflower oil")])

    def skus(self, k=1):
        return [p["sku"] for p in retrieve(self.inp, k)]

    def test_shared_alias_keeps_all_candidates_in_source_order(self):
        self.assertEqual(self.skus(), ["P2", "P4"])
        self.inp["message"] = "२ चाय पत्ता"
        self.assertNotEqual(self.skus(), ["P2", "P4"])

    def test_typo_and_split(self):
        for message in ("sunflwer oil", "sun flower oil", "Ｐ５"):
            self.inp["message"] = message
            self.assertEqual(self.skus(), ["P5"])

    def test_context_overflows_and_deduplicates(self):
        self.inp.update(message="second", current=[dict(sku="P3", qty=1)],
                        previous=[dict(sku="P3", qty=2), dict(sku="P1", qty=1)],
                        pending=dict(candidates=["P4", "P2"], question="which?",
                                     reason="ambiguous_product", message="sunflower oil and tea"))
        self.assertEqual(self.skus(), ["P1", "P2", "P3", "P4", "P5"])
        del self.inp["pending"]["message"]
        self.assertEqual(self.skus(), ["P1", "P2", "P3", "P4"])
        self.inp["pending"]["question"] = "sunflower oil too?"
        self.assertIn("P5", self.skus())

    def test_custom_unit_declaration_survives(self):
        self.inp["unit_aliases"]["crate"] = "CRATE"
        self.inp["catalogue"][2]["units"]["CRATE"] = 50
        self.assertEqual(self.skus(), ["P2", "P3", "P4"])
        validate_input(json.loads(messages(self.inp, retrieve_k=1)[1]["content"]))

    def test_stable_ties_and_no_invented_products(self):
        self.inp["message"] = "zzz"
        self.assertEqual(self.skus(2), ["P1", "P2"])
        self.assertEqual(retrieve(self.inp, 30), self.inp["catalogue"])
        self.inp["catalogue"] = []
        self.assertEqual(self.skus(), [])

    def test_positive_integer_only(self):
        for k in (0, -1, True, 1.5, "10"):
            with self.assertRaises(ValueError):
                messages(self.inp, retrieve_k=k)

    def test_version_and_train_chat_parity(self):
        before = deepcopy(self.inp)
        original = json.dumps(before, ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(prompt_version(), "op-prompt-2")
        self.assertEqual(build_prompt(self.inp), SYSTEM + "\n\nINPUT:\n" + original)
        self.assertEqual(messages(self.inp)[1]["content"], original)
        self.assertEqual(prompt_version(retrieve_k=1), "op-prompt-3")
        chat = messages(self.inp, "reply", retrieve_k=1)
        self.assertEqual(chat[2], {"role": "assistant", "content": "reply"})
        self.assertEqual(build_prompt(self.inp, retrieve_k=1), chat[0]["content"] + "\n\nINPUT:\n" + chat[1]["content"])
        self.assertEqual(len(json.loads(chat[1]["content"])["catalogue"]), 2)
        self.assertEqual(before, self.inp)


if __name__ == "__main__":
    unittest.main()
