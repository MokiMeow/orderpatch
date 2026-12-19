"""Language surface tests use no benchmark examples or external services."""
import random
import unittest

from gen import lang, pools
from gen.noise import asr_noise


SCRIPTS = {"hi_native": "[ऀ-ॿ]", "kn_native": "[ಀ-೿]", "ta_native": "[஀-௿]"}
DIGITS = {"hi_native": "१२", "kn_native": "೧೨", "ta_native": "௧௨"}


def draws(fn, count=100):
    rng = random.Random(17)
    return {fn(rng) for _ in range(count)}


class VocabularyTests(unittest.TestCase):
    def test_catalogue_coverage(self):
        products = [row for rows in pools.PRODUCTS.values() for row in rows]
        codes = {code for _, base, packs, *_ in products for code in (base, *packs)}
        self.assertEqual(codes, set(pools.UNIT_WORDS))
        for fn, keys in [(pools.native_aliases, [row[0] for row in products]), (pools.unit_words, codes)]:
            for key in keys:
                for tag, script in SCRIPTS.items():
                    base = tag[:2]
                    native = fn(key, tag)
                    roman = fn(key, base + "_roman")
                    self.assertEqual(fn(key, base), native + roman)
                    self.assertTrue(native and roman)
                    for word in native:
                        self.assertRegex(word, script)
                    for word in roman:
                        self.assertTrue(word.isascii() and word.strip())
                    self.assertTrue(fn(key, "en"))
                    self.assertEqual(fn(key, "mixed"), fn(key, "hi_roman"))
        for base, pair in zip(("hi", "kn", "ta"), (["आटा", "aata"], ["ಹಿಟ್ಟು", "hittu"], ["மாவு", "maavu"])):
            self.assertEqual(pools.native_aliases("Atta", base), pair)

    def test_unit_vocabulary_has_no_collisions(self):
        for tag in pools.TRAIN_LANGS:
            words = [w for c in pools.UNIT_WORDS for w in pools.unit_words(c, tag)]
            self.assertEqual(len(words), len(set(words)))


class QuantityTests(unittest.TestCase):
    def test_round_trip(self):
        counts = [*range(1, 21), 24, 25, 30, 36, 48, 50, 100]
        for tag in pools.TRAIN_LANGS:
            for n in [*counts, *(i / 4 for i in range(1, 21)), 7.75, 0.9, 123, 1e-6]:
                values = draws(lambda rng: lang.render_qty(tag, n, rng))
                for value in values:
                    self.assertEqual(lang.parse_qty_hint(tag, value), n, (tag, value))
                if n in counts:
                    self.assertIn(lang.NUM_WORDS[tag][n], values)
                    self.assertFalse(lang.NUM_WORDS[tag][n].isdecimal())
            if tag in DIGITS:
                self.assertIn(DIGITS[tag], draws(lambda rng: lang.render_qty(tag, 12, rng)))

    def test_independent_meanings(self):
        samples = {
            "hi_roman": {"paav": .25, "sawa": 1.25, "paune do": 1.75, "sawa do": 2.25,
                         "paune chaar": 3.75, "do-do": 2, "teen teen": 3},
            "hi_native": {"पौने तीन": 2.75, "तीन पाव": .75, "डेढ़": 1.5, "ढाई": 2.5, "सवा": 1.25},
            "kn_native": {"ಕಾಲು": .25, "ಮುಕ್ಕಾಲು": .75, "ಒಂದೂಕಾಲು": 1.25, "ಎರಡೂವರೆ": 2.5},
            "ta_native": {"கால்": .25, "முக்கால்": .75, "ஒன்றேகால்": 1.25, "ஒன்றரை": 1.5},
        }
        for tag, cases in samples.items():
            for phrase, n in cases.items():
                self.assertEqual(lang.parse_qty_hint(tag, phrase), n)
                self.assertIn(phrase, draws(lambda rng: lang.render_qty(tag, n, rng), 300))
        self.assertIsNone(lang.parse_qty_hint("hi_native", "दोनों"))

    def test_ambiguous_phrases_are_never_counts(self):
        for tag in pools.TRAIN_LANGS:
            ranges = draws(lambda rng: lang.render_range(tag, 2, 3, rng))
            prices = draws(lambda rng: lang.price_like(tag, 12, rng))
            self.assertGreater(len(ranges), 1)
            self.assertGreater(len(prices), 1)
            for text in ranges | prices:
                self.assertIsNone(lang.parse_qty_hint(tag, text))
                if tag in SCRIPTS:
                    self.assertRegex(text, SCRIPTS[tag])
        with self.assertRaises(ValueError):
            lang.render_range("en", 2, 2, random.Random(1))


class MessageTests(unittest.TestCase):
    def test_compression_and_agreement(self):
        items = [dict(kind="add", ref="आटा", qty_s="दो", unit_s="डब्बा"),
                 dict(kind="add", ref="चीनी", qty_s="आधा", unit_s="बोरी")]
        for text in draws(lambda rng: lang.render_order("hi_native", items, rng)):
            self.assertIn("दो डब्बे", text)
            self.assertIn("आधी बोरी", text)
            self.assertEqual(text.count("भेज दो") + text.count("भिजवा देना"), 1)
        items.extend([dict(kind="remove", ref="दाल"), dict(kind="set", ref="तेल", qty_s="३", unit_s="पेटी")])
        for text in draws(lambda rng: lang.render_order("hi_native", items, rng)):
            offsets = [text.index(line["ref"]) for line in items]
            self.assertEqual(offsets, sorted(offsets))
            self.assertIn("३ पेटियाँ", text)

    def test_corrections(self):
        for tag in pools.TRAIN_LANGS:
            for direction, a, b in [("increase", "3", "7"), ("decrease", "7", "3"), ("replace", "5", "4")]:
                for msg in draws(lambda rng: lang.render_correction(tag, "A", "kg", a, b, direction, rng)):
                    self.assertLess(msg.index(a), msg.index(b + " kg"))
                    self.assertIn("A", msg)
                    if tag in SCRIPTS:
                        self.assertRegex(msg, SCRIPTS[tag])
        with self.assertRaises(ValueError):
            lang.render_correction("en", "A", "kg", "2", "3", "decrease", random.Random(4))

    def test_replies_and_questions(self):
        rng = random.Random(0)
        for tag in pools.TRAIN_LANGS:
            for kind, payload, slot in [
                ("select_candidate", {"ref": "Star"}, "Star"),
                ("select_candidate", {"ordinal": 2}, ""),
                ("give_unit", {"unit_s": "kg"}, "kg"),
                ("give_qty", {"qty_s": "5", "unit_s": "kg"}, "5 kg"),
                ("confirm", {}, ""),
                ("decline_with_new_edit", {"edit": "drop Star"}, "drop Star"),
            ]:
                text = lang.render_pending_reply(tag, kind, payload, rng)
                self.assertTrue(text.strip())
                self.assertIn(slot, text)
                if tag in SCRIPTS:
                    self.assertRegex(text, SCRIPTS[tag])
            for reason in lang.QUESTIONS:
                names = ["Star", "Kite"] if reason == "ambiguous_product" else ["Star"]
                text = lang.render_question(tag, reason, names, rng)
                self.assertTrue(text.endswith("?"))
                self.assertIn("Star", text)
                if len(names) == 2:
                    self.assertLess(text.index("Star"), text.index("Kite"))
                if tag in SCRIPTS:
                    self.assertRegex(text, SCRIPTS[tag])
            self.assertIn("KGS", lang.render_question(tag, "missing_unit_conversion", ["Star", "KGS"], rng))
        self.assertEqual(lang.render_pending_reply("kn_native", "select_candidate", {"ordinal": 1}, rng), "ಮೊದಲನೇದು")

    def test_rejects_and_speaker(self):
        for tag in pools.TRAIN_LANGS:
            messages = draws(lambda rng: lang.render_non_order(tag, ["Star"], rng))
            self.assertGreaterEqual(len(messages), 6)
            for text in messages:
                self.assertIn("Star", text)
                if tag in SCRIPTS:
                    self.assertRegex(text, SCRIPTS[tag])
        items = [{"kind": "add", "ref": "Star", "qty_s": "2", "unit_s": "pcs"},
                 {"kind": "set", "ref": "Kite", "qty_s": "3", "unit_s": "kg"},
                 {"kind": "remove", "ref": "Blue"}]
        for msg in draws(lambda rng: lang.render_order("mixed", items, rng)):
            self.assertNotRegex(msg, "maadi|beku|pannunga|vendam")
            self.assertIn("Star", msg)
            self.assertIn("Kite", msg)
            self.assertIn("Blue", msg)


class NoiseTests(unittest.TestCase):
    def test_repeated_and_overlapping_protection(self):
        for tag in pools.TRAIN_LANGS:
            alias = pools.native_aliases("Atta", tag)[0]
            msg = f"{alias} 2 kg, {alias} 2 kg, 2.5 L!"
            protected = [alias, alias, "2", "2 kg", "kg,", alias + " 2", "2.5 L"]
            for noisy in draws(lambda rng: asr_noise(msg, tag, rng, protected)):
                self.assertIsNotNone(noisy)
                self.assertNotEqual(noisy, msg)
                for token in protected:
                    self.assertEqual(noisy.count(token), msg.count(token))
                self.assertIn(msg[:-1], noisy)
        rng = random.Random(9)
        self.assertIsNone(asr_noise("send 2", "en", rng, ["missing"]))
        self.assertIsNone(asr_noise("send 2", "en", rng, ["2", "2"]))
        self.assertIsNone(asr_noise("uh I was, I mean", "en", rng, ["uh", "I was, I mean"]))

    def test_edits_and_reproducibility(self):
        def sample(rng):
            return asr_noise("also need 2 kg of Star, please!", "en", rng, ["kg", "Star"])
        results = draws(sample, 250)
        self.assertEqual(results, draws(sample, 250))
        for variant in ["all so", "knead", "two kg", "uh ", "I was, I mean", "Star please"]:
            self.assertTrue(any(variant in text for text in results), variant)
        self.assertIn("आटा दो किलो भेजदो", draws(lambda rng: asr_noise(
            "आटा दो किलो भेज दो", "hi_native", rng, ["आटा", "दो किलो"])))
        for text in draws(lambda rng: asr_noise("A-2 1.5 3-4 5kg 12/24!", "en", rng, [])):
            self.assertIn("A-2 1.5 3-4 5kg 12/24", text)
