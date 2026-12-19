"""Handwritten quantities and independent catalogue fixtures for guard v3."""
from unittest import TestCase

from orderpatch import safety, safety_v2, safety_v3
from orderpatch.numerals import NUM_WORDS, match_number, parse_number, tokens


# One productive spelling for each group. Used for exhaustive offline round trips too.
PLACES = {
    "en": ("hundred", "thousand", "one hundred thousand"),
    "hi_roman": ("sau", "hazaar", "ek lakh"),
    "hi_native": ("सौ", "हज़ार", "एक लाख"),
    "mr_roman": ("she", "hazar", "ek lakh"),
    "mr_native": ("शे", "हजार", "एक लाख"),
    "kn_roman": ("nooru", "saavira", "ondu laksha"),
    "kn_native": ("ನೂರು", "ಸಾವಿರ", "ಒಂದು ಲಕ್ಷ"),
    "ta_roman": ("nooru", "ayiram", "oru latcham"),
    "ta_native": ("நூறு", "ஆயிரம்", "ஒரு லட்சம்"),
    "te_roman": ("vandala", "vela", "oka laksha"),
    "te_native": ("వందల", "వేల", "ఒక లక్ష"),
}


def spell(tag, n):
    hundred, thousand, lakh = PLACES[tag]
    if n == 100_000:
        return lakh
    t, rest = divmod(n, 1000)
    h, u = divmod(rest, 100)
    names = NUM_WORDS[tag]
    parts = [names[t], thousand] if t else []
    if h:
        parts += [names[h], hundred]
    if u or not n:
        parts.append(names[u])
    return " ".join(parts)


class Numerals(TestCase):
    def check(self, n, phrases):
        for phrase in phrases.split("|"):
            self.assertEqual(parse_number(phrase), n, phrase)
            words = tokens("send " + phrase + " cartons")
            self.assertEqual(match_number(words, 1), (n, len(words)-1), phrase)

    def test_place_boundaries(self):
        self.assertEqual(PLACES.keys(), NUM_WORDS.keys())
        for tag in PLACES:
            for n in (0, 1, 99, 100, 101, 199, 200, 999, 1000, 1001, 1100, 1153, 9999, 10000, 20021, 99999, 100000):
                self.check(n, spell(tag, n))

    def test_english(self):
        self.check(99999, "ninety-nine thousand nine hundred and ninety-nine|99,999")
        self.check(1500, "one and a half thousand|1.5k|1.5K|1,500")
        self.check(1001, "1.001k")
        self.check(100000, "a lakh|100k|100,000|1,00,000")
        self.check(6, "half-dozen|half a dozen|½ dozen")
        self.check(30, "two and a half dozen|2.5 dozen")

    def test_hindi(self):
        self.check(120, "ek sau bees|एक सौ बीस|१ सौ २०")
        self.check(150, "dedh sau|डेढ़ सौ|डेढ सौ")
        self.check(2500, "dhai hazaar|ढाई हज़ार|२.५ हजार|२.५k")
        self.check(2000, "2 hazaar|२हजार|do hazar")
        self.check(125, "sawa sau|सवा सौ|सवासौ")
        self.check(3500, "saadhe teen hazaar|साढ़े तीन हजार")
        self.check(6, "aadha darjan|आधा दर्जन")

    def test_marathi(self):
        self.check(100, "shambhar|शंभर")
        self.check(250, "अडीचशे|don she pannas|दोनशे पन्नास")
        self.check(350, "साडे तीनशे")
        self.check(2150, "don hazar deedshe|दोन हजार दीडशे")
        self.check(1500, "deed hazar|दीड हजार|१,५००")
        self.check(24, "don dozen|दोन डझन")

    def test_kannada(self):
        self.check(150, "nooru aivattu|noora aivattu|ನೂರ ಐವತ್ತು|ನೂರೈವತ್ತು|೧೫೦")
        self.check(2345, "eradu saavira munnoora nalavattaidu|ಎರಡು ಸಾವಿರದ ಮುನ್ನೂರ ನಲವತ್ತೈದು")
        self.check(200, "ಇನ್ನೂರು|innooru")
        self.check(6, "ardha dozen|ಅರ್ಧ ಡಜನ್")

    def test_tamil(self):
        self.check(150, "nootri aimbadhu|நூற்று ஐம்பது|நூற்றைம்பது|௧௫௦")
        self.check(225, "இருநூற்றிருபத்தைந்து")
        self.check(2250, "irandaayirathu irunootri aimbadhu|இரண்டாயிரத்து இருநூற்று ஐம்பது")
        self.check(5550, "ஐந்தாயிரத்து ஐந்நூற்று ஐம்பது")
        self.check(6, "arai dozen|அரை டஜன்")

    def test_telugu(self):
        self.check(150, "నూట యాభై")
        self.check(200, "rendu vandha|rendu vandalu|రెండు వందలు|రెండువందలు|౨౦౦")
        self.check(1250, "veyi rendu vandala yaabhai|వెయ్యి రెండు వందల యాభై")
        self.check(2500, "rendu vela aidu vandalu|రెండు వేల ఐదు వందలు")
        self.check(6, "sagam dozen|అర డజను")

    def test_reject(self):
        for phrase in ("100001", "100.1k", "one lakh one", "two lakh", "one hundred hundred",
                       "1,00", "1,20,30", "two thousand three thousand", "2-3 dozen", "-1k",
                       "ek sau ya do sau", "do sau boxes", "1.2.3k", "1/0", "1k2"):
            self.assertIsNone(parse_number(phrase), phrase)


def edit(qty, sku="RED", unit="PCS", op="set"):
    return dict(op=op, sku=sku, qty=qty, unit=unit)


class Guard(TestCase):
    def setUp(self):
        self.inp = dict(
            current=[dict(sku="RED", qty=4)], previous=[], pending=None,
            unit_aliases={"pieces": "PCS", "dozen": "DOZ", "boxes": "BOX"},
            catalogue=[dict(sku=sku, name=name, aliases=[], base_unit="PCS",
                            units={"PCS": 1, "DOZ": 12, "BOX": 10})
                       for sku, name in (("RED", "Red cap 20"), ("BLUE", "Blue cap"))])

    def check(self, msg, *ops, hold=False, guard=safety):
        out = dict(decision="apply", operations=list(ops), clarify=None, reject=None)
        checked = guard.postcheck(dict(self.inp, message=msg), out)
        self.assertEqual(checked["decision"], "clarify" if hold else "apply", msg)

    def test_names_and_units(self):
        self.check("Red cap 20", edit(20), hold=True)
        self.check("Red cap 20 dedh sau pieces", edit(150))
        self.check("Red cap 20 dedh sau pieces", edit(150), hold=True, guard=safety_v2)
        self.check("Red cap 20 dedh sau pieces", edit(100), hold=True)
        self.check("Red cap 20 1,500 pieces", edit(1500))
        self.check("Red cap 20 half-dozen", edit(.5, unit="DOZ"))
        self.check("Red cap 20 half-dozen", edit(6))
        self.check("Red cap 20 two dozen", edit(2), hold=True)
        self.check("Red cap 20 100 dozen", edit(100, unit="DOZ"))
        self.check("Red cap 20 half pieces", edit(.5), hold=True)

    def test_bare_articles(self):
        for word in "a an one ek ekta oka ondu oru onnu".split():
            msg = word + " Blue cap"
            if word in {"a", "an", "ekta"}:
                self.check(msg, edit(1, "BLUE"), hold=True, guard=safety_v3)
            self.check(msg, edit(1, "BLUE"))
            self.check(msg, edit(2, "BLUE"), hold=True)
            self.check(msg, edit(1, "BLUE", "BOX"), hold=True)
        self.check("a dozen Blue cap", edit(12, "BLUE"))
        self.check("Red cap 20 eight in all", edit(8))
        self.inp["catalogue"][0]["units"]["SET"] = 4
        self.check("set Red cap 20 to one", edit(1))

    def test_bare_and_explicit_units(self):
        self.inp["unit_aliases"].update(packet="BOX", dabba="BOX")
        self.inp["catalogue"][1]["aliases"] = ["dabba cap", "A grade cap"]
        self.check("A grade cap", edit(1, "BLUE"), hold=True)
        self.check("ek dabba cap", edit(1, "BLUE"))
        self.check("ek Blue cap ka packet", edit(10, "BLUE"))
        self.check("ek Blue cap ka packet", edit(1, "BLUE"), hold=True)
        self.check("Red cap 20, 2 more boxes", edit(2, unit="BOX", op="add"))
        msg = "change Red cap 20 from 2 boxes to 4 boxes, an A grade cap"
        self.check(msg, edit(4, unit="BOX"), edit(1, "BLUE"))
        self.check(msg, edit(4, unit="BOX"), edit(1, "BLUE", "BOX"), hold=True)
        self.inp["catalogue"][1].update(base_unit="PAC", units={"PAC": 1, "BOX": 6})
        self.check("two Blue cap", edit(2, "BLUE", "PAC"))
        self.check("two Blue cap", edit(2, "BLUE", "BOX"), hold=True)

    def test_local_binding(self):
        for sep in (", ", " and ", "\n"):
            msg = "Red cap 20 2 hazaar pieces" + sep + "Blue cap 1.5k pieces"
            self.check(msg, edit(1500, "BLUE"), edit(2000))
            self.check(msg, edit(1500), edit(2000, "BLUE"), hold=True)
        self.check("Red cap 20 and Blue cap 2 boxes each", edit(2, unit="BOX"), edit(2, "BLUE", "BOX"))
        self.check("Red cap 20 2 or 3 boxes", edit(2, unit="BOX"), hold=True)
        self.check("Red cap 20 2 boxes or 3 boxes", edit(2, unit="BOX"), hold=True)
        self.check("Red cap 20 pieces", edit(4), hold=True)
        self.inp["catalogue"][1]["name"] = "One way cap"
        self.check("two hundred twenty One way cap", edit(220, "BLUE"))

    def test_corrections(self):
        for msg in ("Red cap 20 5 boxes, sorry, 6 boxes total",
                    "Red cap 20 paanch nahi, chhe boxes total",
                    "change Red cap 20 from 5 to 6 boxes"):
            self.check(msg, edit(6, unit="BOX"))
            self.check(msg, edit(5, unit="BOX"), hold=True)

    def test_pending_answers(self):
        self.inp["pending"] = dict(reason="unknown_unit", candidates=["RED"],
                                   question="Which unit for Red cap 20?", message="Red cap 20 4 trays")
        self.check("dozen", edit(4, unit="DOZ"))
        self.check("dozen", edit(1, unit="DOZ"), hold=True)
        self.check("half a dozen", edit(.5, unit="DOZ"))
        self.check("I mean, boxes, an extra Blue cap", edit(4, unit="BOX"), edit(1, "BLUE"))
        self.check("boxes, a Blue cap", edit(4), edit(1, "BLUE"), hold=True)
        self.inp["pending"] = dict(reason="ambiguous_product", candidates=["BLUE", "RED"],
                                   question="Three boxes, Red cap 20 or Blue cap?")
        self.check("doosra wala aur Red cap 20 150 pieces", edit(3, "BLUE", "BOX"), edit(150))
        self.check("second", edit(3, "BLUE", "BOX"))
        self.check("second", edit(2, "BLUE", "BOX"), hold=True)

    def test_confirmed_quantity(self):
        self.inp["pending"] = dict(reason="ambiguous_quantity", candidates=["RED"],
                                   message="Red cap 20 150 or 250 pieces", question="Set 150 pieces?")
        self.check("yes", edit(150))
        self.check("yes", edit(250), hold=True)
        self.check("no, dhai sau pieces", edit(250))


if __name__ == "__main__":
    for tag in PLACES:
        for n in range(100001):
            phrase = spell(tag, n)
            if parse_number(phrase) != n:
                raise AssertionError((tag, phrase, n, parse_number(phrase)))
        print(tag, "0 to 100000 passed")
