"""Offline regressions. Localization tests use the project's .venv-api environment."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.rewrite_filter import check

HAS_INDIC = importlib.util.find_spec("indic_transliteration") is not None
if HAS_INDIC:
    from scripts.localize_accept import accept, screen
    from scripts.translit_check import same_name


def rewrite(text, lang="en", ref="soap", others=()):
    return check(text, lang=lang, qty="2", unit="boxes", ref=ref, other_terms=list(others))


class SingleAdd(unittest.TestCase):
    def test_binding(self):
        for s in ("-2 boxes soap", ".2 boxes soap", "2x boxes soap", "2 boxes or soap",
                  "2 kg boxes soap", "2 boxes soap three more", "2 boxes soap\rsend",
                  "2 boxes soap or coffee", "2 boxes. soap", "do not send 2 boxes soap",
                  "2 boxes soap next week", "2 boxes soap tomorrow", "2 boxes soap if, possible",
                  "2 boxes soap morning", "2 boxes soap\u2028send"):
            with self.subTest(s=s):
                self.assertIsNotNone(rewrite(s))

    def test_script_and_language(self):
        for s, lang in (("2 boxes soap పంపండి", "en"), ("2 boxes soap भेज दो ಕಳಿಸಿ", "hi_native"),
                        ("2 boxes soap भेजो मत,", "hi_native"), ("2 boxes soap kal, bhejo", "hi_roman"),
                        ("2 boxes soap kodi bhejo", "hi_roman"), ("2 boxes soap anna", "ta_roman"),
                        ("do 2 boxes soap bhejo", "hi_roman"), ("2 boxes soap காலை", "ta_native"),
                        ("2 boxes soap भेजो", "xx"), ("2 boxes soap बेचना नहीं", "hi_native")):
            with self.subTest(s=s):
                self.assertIsNotNone(rewrite(s, lang))

    def test_protected_occurrences(self):
        self.assertIsNone(rewrite("send 2 boxes of 5 pin socket", ref="5 pin socket", others=["socket"]))
        self.assertIsNotNone(rewrite("send 2 boxes of tea powder tea", ref="tea powder", others=["tea"]))
        self.assertIsNotNone(rewrite("send 2 boxes soap", others=["soap"]))
        self.assertIsNone(rewrite("साबुन 2 boxes भेज दो", "hi_native", "साबुन"))
        self.assertIsNone(rewrite("2 boxes soap ಬೇಕು", "kn_native"))


@unittest.skipUnless(HAS_INDIC, "run with .venv-api for Indic transliteration")
class Localized(unittest.TestCase):
    def test_names(self):
        for a, b in (("गंगा पनीर", "ganga paneer"), ("தேஜாஸ் டெனிம்", "tejas denim"),
                    ("ನವರಂಗ್ ಬಲ್ಬ್", "navrang bulb"), ("मसाला नूडल्स", "masala noodles")):
            with self.subTest(a=a):
                self.assertTrue(same_name(a, b))
        for a, b in (("गंगा पनीर", "ganga paneer red"), ("गंगा 5", "ganga 6"),
                    ("सोप", "soup"), ("गंगा", "ganga 12"), ("गंगा दिल्ली", "ganga"),
                    ("ಡಬಲ", "dabba"), ("யானை", "haathi"), ("சுருள்", "coil"),
                    ("गंगा పాలు", "ganga"), ("गंगा पनीर", "ganga panirx")):
            with self.subTest(a=a):
                self.assertFalse(same_name(a, b))

    def test_drift(self):
        for s in ("2 boxes soap मत, भेजो", "2 boxes soap भेजो और tea", "2 boxes soap भेजो only",
                  "2 boxes soap भेजो కాదు", "2 boxes soap soap भेजो", "2 boxes soap भेजो या",
                  "-2 boxes soap भेजो", "2 boxes soap पाठवा", "2 boxes soap द्या", "2 boxes soap भेजो\npls",
                  "2 boxes soap।", "2 boxes soap भेजो abhi", "2 boxes soap भेजो कल,", "2 boxes soap भेजो ಬೇಡ"):
            with self.subTest(s=s):
                self.assertIsNotNone(accept("send 2 boxes soap", ["2", "boxes", "soap"], s, "hi")[0])

    def test_no_reuse_or_swaps(self):
        for s in ("3 boxes soap, 2 boxes tea भेजो", "2 boxes soap, 3 tea भेजो"):
            self.assertIsNotNone(accept("2 boxes soap, 3 boxes tea", ["2", "boxes", "soap", "3", "boxes", "tea"],
                                        s, "hi")[0])
        self.assertIsNotNone(accept("2 boxes soap", [], "2 boxes soap भेजो", "hi")[0])

    def test_unit_binding(self):
        self.assertIsNotNone(accept("2 dabba of Mitra MCB 32A double pole", ["2", "dabba", "Mitra MCB 32A double pole"],
                                    "2 ಡಬ್ಬ ಮಿತ್ರ MCB 32A ಡಬಲ ಪೋಲ್ ಕಳುಹಿಸಿ.", "kn")[0])
        self.assertIsNotNone(accept("2 petti soap", ["2", "petti", "soap"], "2 பெட்டி soap வேணும்", "ta")[0])
        self.assertIsNotNone(accept("2 boxes soap", ["2", "boxes", "soap"], "2 पेटी soap भेजो", "hi")[0])
        self.assertIsNotNone(accept("2 bolts denim", ["2", "bolts", "denim"], "2 தான் denim வேணும்", "ta")[0])
        self.assertIsNotNone(accept("2 boxes white soap", ["2", "boxes", "soap"], "2 boxes soap भेजो", "hi")[0])

    def test_transliterated_product_and_alias(self):
        self.assertEqual(accept("1 piece of masala noodles pls", ["1", "piece", "masala noodles"],
                                "1 पीस मसाला नूडल्स प्लीज", "hi"), (None, {"पीस": "PCS"}))
        self.assertEqual(accept("send 2 kilos of ganga paneer", ["2", "kilos", "ganga paneer"],
                                "गंगा पनीर 2 किलो भेजो", "hi"), (None, {"किलो": "KGS"}))
        self.assertEqual(accept("send 2 boxes soap", ["2", "boxes", "soap"],
                                "soap 2 boxes ಕಳುಹಿಸಿ", "kn"), (None, {}))

    def test_shop_unit_overrides(self):
        args = ("2 petti soap", ["2", "petti", "soap"], "2 பெட்டி soap வேணும்", "ta")
        self.assertEqual(accept(*args, unit_aliases={"petti": "BOX"}), (None, {"பெட்டி": "BOX"}))
        self.assertEqual(accept(*args, unit_aliases={"petti": "BOX", "பெட்டி": "BOX"}), (None, {}))
        self.assertIsNotNone(accept(*args, unit_aliases={"petti": "CTN"})[0])
        self.assertIsNotNone(accept("2 boxes soap", ["2", "boxes", "soap"], "2 boxes सोप भेजो", "hi",
                                    other_terms=["सोप"])[0])

    def test_original_shop_and_gold_are_authoritative(self):
        x = {"message": "send 2 boxes soap", "pending": None, "current": [], "unit_aliases": {"boxes": "BOX"},
             "catalogue": [{"sku": "S", "name": "Soap", "aliases": []}]}
        gold = {"decision": "apply", "operations": [{"op": "add", "sku": "S", "qty": 2, "unit": "BOX"}]}
        source = {"id": "abc", "lang": "en", "group": None, "prompt": "INPUT:\n" + json.dumps(x),
                  "completion": json.dumps(gold)}
        row = {"source_id": "abc", "target_language_code": "hi-Deva-IN", "completion": "3 boxes soap",
               "enhanced_completion": "2 डब्बे soap भेजो", "protected": '["2","boxes","soap"]'}
        reason, candidate = screen(row, source)
        self.assertIsNone(reason)
        self.assertEqual(candidate["seed"], x["message"])
        self.assertEqual(candidate["added_unit_words"], {"डब्बे": "BOX"})
        self.assertEqual(screen(dict(row, source_id="old"), source)[0], "unknown_source")
        self.assertEqual(screen(dict(row, protected="bad"), source)[0], "bad_spans")
        self.assertEqual(screen(dict(row, protected='["3","boxes","soap"]'), source)[0], "source_mismatch")
        self.assertEqual(screen(row, dict(source, group="group"))[0], "ineligible_source")
        self.assertEqual(screen(row, dict(source, completion='{"decision":"clarify","operations":[]}'))[0],
                         "ineligible_source")
        x["current"] = [{"sku": "S", "qty": 1}]
        self.assertEqual(screen(row, dict(source, prompt="INPUT:\n" + json.dumps(x)))[0], "live_line")
