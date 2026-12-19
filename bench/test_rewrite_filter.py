import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from scripts.rewrite_filter import check  # noqa: E402

OTHER = ["tea", "sugar", "rice"]


def ok(text, lang="en", ref="soap", qty="2", unit="boxes"):
    return check(text, lang=lang, ref=ref, qty=qty, unit=unit, other_terms=OTHER)


class RewriteFilter(unittest.TestCase):
    def test_accepts_plain_rewrite(self):
        self.assertIsNone(ok("pls send 2 boxes soap"))
        self.assertIsNone(ok("soap 2 boxes bhej do bhai", lang="hi_roman"))
        self.assertIsNone(ok("soap 2 boxes kalisi anna", lang="kn_roman"))

    # Astra's counterexamples from REVIEW_ASTRA_4
    def test_swapped_quantities(self):
        self.assertIsNotNone(ok("send 3 boxes of soap, 2 boxes of tea"))

    def test_extra_product(self):
        self.assertIsNotNone(ok("send 2 boxes of soap and sugar"))

    def test_enquiry(self):
        self.assertIsNotNone(ok("what is the price for 2 boxes of soap?"))

    # failures seen in the Adaption pilots
    def test_conjunction_splits_binding(self):
        self.assertEqual(check("ಸಾರ್ 1 kilo ಹಾಗೂ 5 pin socket ಕಳುಹಿಸಿ.", lang="kn_native", ref="5 pin socket",
                               qty="1", unit="kilo", other_terms=[]), "joiner")

    def test_language_drift(self):
        self.assertIn(ok("Hi, pls add 2 boxes soap bhejo.", lang="kn_roman"), ("wrong_language", "lost_language"))

    def test_added_delivery_time(self):
        self.assertIsNotNone(ok("soap 2 boxes kal bhej dena", lang="hi_roman"))

    def test_negation_and_repeat(self):
        self.assertIsNotNone(ok("2 boxes soap nahi chahiye", lang="hi_roman"))
        self.assertIsNotNone(ok("same as last time plus 2 boxes soap"))

    def test_script(self):
        self.assertEqual(ok("soap 2 boxes", lang="hi_native"), "lost_script")
        self.assertEqual(ok("soap 2 boxes भेज दो", lang="hi_roman"), "gained_script")


if __name__ == "__main__":
    unittest.main()
