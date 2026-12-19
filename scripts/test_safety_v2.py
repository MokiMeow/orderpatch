"""Offline language and proposal checks using independent catalogue fixtures."""
from unittest import TestCase
from orderpatch import safety, safety_v1
from orderpatch.numerals import NUM_WORDS, parse_number
from orderpatch.numerals_v1 import _HINTS
from orderpatch.numerals_v2 import parse_number as parse_v2


class Numerals(TestCase):
    def test_complete_tables(self):
        self.assertEqual(len(NUM_WORDS), 11)
        for tag, table in NUM_WORDS.items():
            self.assertEqual(set(table), set(range(101)))
            for n, spelling in table.items():
                self.assertEqual(parse_number(spelling), n, (tag, spelling))
        for table in _HINTS.values():
            for spelling, n in table.items():
                self.assertEqual(parse_v2(spelling), n, spelling)
                # Legacy hints applied a fractional offset to the hundred itself.
                expected = {100.25: 125, 99.75: 75, 100.5: 150}.get(n, n)
                self.assertEqual(parse_number(spelling), expected, spelling)

    def test_independent_spellings(self):
        for expected, phrases in {
            0: "zero|शून्य|ಸೊನ್ನೆ|பூஜ்ஜியம்|సున్నా",
            21: "twenty-one|इक्कीस|ekvees|ಇಪ್ಪತ್ತೊಂದು|இருபத்தொன்று|ఇరవై ఒకటి",
            37: "सैंतीस|सदतीस|moovattelu|முப்பத்தேழு|ముప్పై ఏడు",
            45: "forty five|पैंतालीस|पंचेचाळीस|ನಲವತ್ತೈದು|நாற்பத்தைந்து|నలభై ఐదు",
            98: "ninety eight|अट्ठानवे|अठ्ठ्याण्णव|ತೊಂಬತ್ತೆಂಟು|தொண்ணூற்றெட்டு|తొంభై ఎనిమిది",
            100: "one hundred|एक सौ|शंभर|ನೂರು|நூறு|ఒక వంద",
            .25: "a quarter|paav|ಕಾಲು|கால்|పావు|१/४",
            .5: "one half|½|आधी|ಅರ್ಧ|அரை|సగం",
            .75: "three quarters|पाऊण|ಮುಕ್ಕಾಲು|முக்கால்|ముప్పావు",
            1.25: "sava|सव्वा|ஒன்றேகால்|ಒಂದೂಕಾಲು|ఒకటింపావు",
            1.5: "dedh|दीड|ஒன்றரை|ಒಂದೂವರೆ|ఒకటిన్నర",
            2.5: "adhai|अडीच|ಎರಡೂವರೆ|இரண்டரை|రెండున్నర|२½|೨.೫|௨.௫|౨.౫",
            3.5: "saade teen|साडे तीन|साढ़े ३|three and a half|3 1/2",
            4.75: "paune paanch|पावणे पाच|four and three quarters|4¾",
            21.25: "twenty-one and a quarter|sava 21",
        }.items():
            for phrase in phrases.split("|"):
                self.assertEqual(parse_number(phrase), expected, phrase)

    def test_no_partial_match(self):
        for phrase in ("", "minus two", "-4", "3 or 4", "2-3", "tea 2", "3.5.4", "1/0", "1/3", "ek do", "2+4"):
            self.assertIsNone(parse_number(phrase), phrase)


class Guard(TestCase):
    def setUp(self):
        self.inp = dict(current=[dict(sku="L", qty=12)], previous=[dict(sku="R", qty=7)],
                        pending=None, unit_aliases={"crates": "BOX", "loose pieces": "PCS"},
                        catalogue=[dict(sku=s, name=n, aliases=["chalk"], base_unit="PCS",
                                        units={"PCS": 1, "BOX": 8})
                                   for s, n in [("L", "Lime chalk 8"), ("R", "Red chalk")]])

    def check(self, text, *ops, held=False, guard=safety):
        out = dict(decision="apply", operations=list(ops), clarify=None, reject=None)
        inp = dict(self.inp, message=text)
        self.assertEqual(guard.postcheck(inp, out)["decision"], "clarify" if held else "apply", text)

    def test_quantities(self):
        edit = dict(op="set", sku="L", qty=37, unit="BOX")
        for word in ["सैंतीस", "सदतीस", "ಮೂವತ್ತೇಳು", "முப்பத்தேழு", "ముప్పై ఏడు", "thirty seven"]:
            self.check(f"Lime chalk 8 {word} crates", edit)
            self.check(f"Lime chalk 8 {word} crates", dict(edit, qty=38), held=True)
        self.check("Lime chalk 8 thirty seven crates", edit, held=True, guard=safety_v1)
        self.check("Lime chalk 8 thirty seven loose pieces", edit, held=True)
        self.check("Lime chalk 8 2½ crates", dict(edit, qty=2.5))
        self.check("Lime chalk 8 2½ loose pieces", dict(edit, qty=2.5, unit="PCS"), held=True)
        self.check("Lime chalk 8 3 crates please?", dict(edit, qty=3))
        self.check("Lime chalk 8 half crates", dict(edit, qty=.5))
        self.check("Lime chalk 8 3 crates, Red chalk 5 crates", dict(edit, qty=5),
                   dict(edit, sku="R", qty=3), held=True)

    def test_actions(self):
        for text in ["वगळा", "हटाइए", "tegedu bidi", "நீக்கவும்", "తీసివేయండి", "cross off"]:
            self.check(text + " Lime chalk 8", dict(op="remove", sku="L"))
        for text in ["जोडा", "जोड़िए", "ಹೆಚ್ಚಿಸಿ", "சேர்க்கவும்", "పెంచండి", "increase"]:
            self.check(text + " Lime chalk 8 2 crates", dict(op="set", sku="L", qty=2, unit="BOX"), held=True)
        for text in ["पुन्हा", "दोहराइए", "ಹಿಂದಿನ", "மறுபடியும்", "మళ్లీ", "reorder"]:
            self.check(text, dict(op="repeat_previous"))
        for text in ["रद्द करा", "रद्द करो", "ರದ್ದು ಮಾಡಿ", "ரத்து", "రద్దు", "discard everything"]:
            self.check(text, dict(op="cancel"))
        self.check("don't cancel", dict(op="cancel"), held=True)
        self.check("do not repeat", dict(op="repeat_previous"), held=True)
        self.check("Lime chalk 8 2 crates", dict(op="remove", sku="L"), held=True)

    def test_choice_and_decline(self):
        op = dict(op="set", sku="L", qty=5, unit="BOX")
        self.inp["pending"] = dict(reason="ambiguous_product", candidates=["L", "R"],
                                   question="Five crates. Red chalk or Lime chalk 8?")
        for phrase in ["दुसरी", "दूसरी", "ಎರಡನೆಯದು", "இரண்டாவது", "రెండోది", "option २", "latter"]:
            self.check(phrase, op)
            self.check(phrase, dict(op, sku="R"), held=True)
        self.check("unfamiliar reply", op)
        for phrase in ["नको", "नहीं", "ಬೇಡ", "வேண்டாம்", "వద్దు", "neither"]:
            self.check(phrase, op, held=True)
        self.inp["pending"]["question"] = "Five crates. Which one?"
        self.check("second", op)
