"""Synthetic shop orders. No benchmark or prediction files are needed."""
from unittest import TestCase

from orderpatch import safety
from orderpatch.core import execute
from orderpatch.numerals import NATIVE, match_number, parse_number, tokens
from orderpatch.validate import validate_input


# One, two, half, quarter, dozen, thousand, kg, packet, rice, onion, milk, eggs.
WORDS = {
    "ml": "ഒരു രണ്ട് അര കാൽ ഡസൻ ആയിരം കിലോ പാക്കറ്റ് അരി ഉള്ളി പാൽ മുട്ട",
    "bn": "এক দুই আধা পোয়া ডজন হাজার কেজি প্যাকেট চাল পেঁয়াজ দুধ ডিম",
    "gu": "એક બે અડધું પાવ ડઝન હજાર કિલો પેકેટ ચોખા ડુંગળી દૂધ ઇંડા",
    "or": "ଗୋଟିଏ ଦୁଇ ଅଧା ପାଉ ଡଜନ ହଜାର କିଲୋ ପ୍ୟାକେଟ ଚାଉଳ ପିଆଜ କ୍ଷୀର ଅଣ୍ଡା",
    "pa": "ਇਕ ਦੋ ਅੱਧਾ ਪਾਓ ਦਰਜਨ ਹਜ਼ਾਰ ਕਿਲੋ ਪੈਕੇਟ ਚੌਲ ਪਿਆਜ਼ ਦੁੱਧ ਅੰਡੇ",
    "as": "এক দুই আধা পোৱা ডজন হাজাৰ কিলো পেকেট চাউল পিয়াঁজ গাখীৰ কণী",
}

# Oil, litre, can, gold, classic, paste, sugar, salt, tomatoes.
GROCERY = {
    "ml": "എണ്ണ ലിറ്റർ കാൻ ഗോൾഡ് ക്ലാസിക് പേസ്റ്റ് പഞ്ചസാര ഉപ്പ് തക്കാളി",
    "bn": "তেল লিটার ক্যান গোল্ড ক্লাসিক পেস্ট চিনি নুন টমেটো",
    "gu": "તેલ લિટર કેન ગોલ્ડ ક્લાસિક પેસ્ટ ખાંડ મીઠું ટામેટાં",
    "or": "ତେଲ ଲିଟର କ୍ୟାନ ଗୋଲ୍ଡ କ୍ଲାସିକ ପେଷ୍ଟ ଚିନି ଲୁଣ ଟମାଟୋ",
    "pa": "ਤੇਲ ਲੀਟਰ ਕੈਨ ਗੋਲਡ ਕਲਾਸਿਕ ਪੇਸਟ ਖੰਡ ਲੂਣ ਟਮਾਟਰ",
    "as": "তেল লিটাৰ কেন গোল্ড ক্লাছিক পেষ্ট চেনি নিমখ বিলাহী",
}


class Numerals(TestCase):
    def test_all_amounts(self):
        for lang, row in WORDS.items():
            table = NATIVE[lang]
            for n in range(1001):
                h, remainder = divmod(n, 100)
                if n == 1000:
                    text = row.split()[5]
                elif h:
                    text = f"{table[h]} {table[100]}"
                    if remainder:
                        text += " " + table[remainder]
                else:
                    text = table[n]
                self.assertEqual(parse_number(text), n, (lang, text))
                words = tokens(f"send {text} boxes")
                self.assertEqual(match_number(words, 1), (n, len(words)-1), text)

    def test_independent_spellings(self):
        for expected, examples in (
            (0, "പൂജ്യം|শূন্য|શૂન્ય|ଶୂନ୍ୟ|ਸਿਫ਼ਰ"), (2, "രണ്ടു|দু|দুটো|ଦୁଇଟି|দুটা"),
            (25, "ഇരുപത്തഞ്ച്|পঁচিশ|પચ્ચીસ|ପଚିଶ|ਪੱਚੀ|২৫|૨૫|੨੫|୨୫|൨൫"),
            (105, "നൂറ്റിയഞ്ച്|একশো পাঁচ|એકસો પાંચ|ଶହେ ପାଞ୍ଚ|ਸੌ ਪੰਜ|এশ পাঁচ"),
            (250, "ഇരുനൂറ്റമ്പത്|দুশো পঞ্চাশ|બસો પચાસ|ଦୁଇଶହ ପଚାଶ|ਦੋ ਸੌ ਪੰਜਾਹ|দুশ পঞ্চাশ"),
            (999, "തൊള്ളായിരത്തി തൊണ്ണൂറ്റൊമ്പത്|নয়শো নিরানব্বই|નવસો નવ્વાણું|ନଅ ଶହ ଅନେଶତ|ਨੌਂ ਸੌ ਨੜਿੰਨਵੇਂ|নশ নিৰানব্বৈ"),
        ):
            for phrase in examples.split("|"):
                self.assertEqual(parse_number(phrase), expected, phrase)

    def test_fractions_and_dozen(self):
        for row in WORDS.values():
            one, two, half, quarter, dozen, thousand, *_ = row.split()
            for text, n in ((half, .5), (quarter, .25), (dozen, 12), (one, 1), (two, 2),
                            (one + " " + thousand, 1000), (half + " " + dozen, 6),
                            (quarter + " " + dozen, 3), (two + " " + dozen, 24)):
                self.assertEqual(parse_number(text), n, text)
            self.assertIsNone(parse_number(one + " " + two))


def product(sku, name, *aliases, base="PAC"):
    return dict(sku=sku, name=name, aliases=list(aliases), base_unit=base, units={base: 1})


class Orders(TestCase):
    def setUp(self):
        self.units = {"kg": "KGS", "l": "LTR", "litre": "LTR", "packet": "PAC",
                      "can": "PAC", "kilo": "KGS", "किलो": "KGS"}
        self.items = [
            product("O1", "Fortune Sunflower Oil 1L", "oil", "tel", "तेल"),
            product("O5", "Fortune Sunflower Oil 5 L", "oil", "tel", "तेल"),
            product("MG", "Amul Gold 500ml", "milk", "gold dairy", "doodh", "दूध", "गोल्ड दूध"),
            product("MT", "Amul Taaza 500ml", "milk", "taaza dairy", "doodh", "दूध"),
            product("MC", "Dew Dairy", "milk", "classic dairy", "doodh", "दूध"),
            product("E6", "Egg tray 6 pcs", "eggs", "ande", "अंडे", "and"),
            product("E12", "12-egg tray", "eggs", "ande", "अंडे", "and"),
            product("BR", "Loaf bread", "bread", "pav", "पाव"),
            product("SU", "Sugar", "chini", "चीनी", base="KGS"),
            product("SA", "Salt", "namak", "नमक", base="KGS"),
            product("TO", "Tomatoes", "tamatar", "टमाटर", base="KGS"),
            product("CP", "Closeup Fresh Toothpaste", "paste", "toothpaste"),
            product("DP", "Day Fresh Toothpaste", "paste", "toothpaste"),
        ]

    def check(self, text, *, held=None, **amounts):
        inp = dict(business=dict(id="S", industry="grocery"), current=[], previous=[], pending=None,
                   message=text, unit_aliases=self.units, catalogue=self.items)
        validate_input(inp)
        bases = {p["sku"]: p["base_unit"] for p in self.items}
        ops = [dict(op="add", sku=s, qty=q, unit=bases[s]) for s, q in amounts.items()]
        out = dict(decision="apply", operations=ops, clarify=None, reject=None)
        checked = safety.postcheck(inp, out)
        execute(inp, checked)
        if held is None:
            self.assertEqual(checked, out, (text, safety.risk(inp, out)))
        else:
            self.assertEqual(checked["decision"], "clarify", text)
            self.assertEqual(checked["operations"], [])
            self.assertEqual(checked["clarify"]["candidates"], sorted(held), text)

    def test_native_lists(self):
        for row in WORDS.values():
            one, two, half, quarter, dozen, _, kg, packet, rice, onion, milk, eggs = row.split()
            self.units.update({kg: "KGS", packet: "PAC"})
            self.items.extend([product("RI", rice, base="KGS"), product("ON", onion, base="KGS"),
                               product("MI", milk)])
            for p in self.items:
                if p["sku"] in {"E6", "E12"}:
                    p["aliases"].append(eggs)
            text = f"{two} {kg} {rice}, {one} {kg} {onion}, {one} {packet} {milk}"
            self.check(text, MI=1, RI=2, ON=1)
            self.check(text, MI=1, RI=1, ON=2, held=["RI"])
            self.check(f"{rice} {half} {kg}, {onion} {quarter} {kg}", RI=.5, ON=.25)
            self.check(f"{one} {dozen} {eggs}", E12=1)
            self.check(f"{two} {dozen} {eggs}", E12=2)
            del self.items[-3:]

    def test_sizes_and_variants(self):
        for text in ("1 litre oil", "1 l oil", "1L oil", "oil 1000ml", "one liter oil",
                     "ek litre tel", "१ l तेल"):
            self.check(text, O1=1)
            self.check(text, O5=1, held=["O5"])
        for text in ("fortune oil 5 l ke 2 can", "fortune oil 5L ke do can", "2 can fortune oil 5 l"):
            self.check(text, O5=2)
            self.check(text, O5=5, held=["O5"])
        for variant, sku in (("amul gold", "MG"), ("amul taaza", "MT"), ("classic", "MC")):
            self.check(variant + " milk 2 packet", **{sku: 2})
        self.check("Amul gold doodh do packet", MG=2)
        self.check("गोल्ड दूध दो packet", MG=2)
        self.check("milk 2 packet", MG=2, held=["MG", "MT", "MC"])
        self.check("oil 2 can", O1=2, held=["O1", "O5"])
        self.check("2 litre oil", O1=2, held=["O1", "O5"])
        self.check("1 litre oil, oil 2 can", O1=1, O5=2, held=["O1", "O5"])
        self.check("1 litre oil and 5 litre oil", O1=1, O5=1)
        self.check("1 litre oil and 5 litre oil", O1=1, O5=5, held=["O5"])
        self.check("1 litre oil, 2 kg sugar", O1=2, SU=2, held=["O1"])
        self.items.append(product("OL", "Orchard Oil 1 litre", "oil"))
        self.check("1 litre oil", O1=1, held=["O1", "OL"])

    def test_native_selectors_and_omissions(self):
        for lang, row in GROCERY.items():
            one, two, _, _, _, _, kg, packet, _, _, milk, _ = WORDS[lang].split()
            oil, litre, can, gold, classic, paste, sugar, salt, tomatoes = row.split()
            self.units.update({litre: "LTR", kg: "KGS", can: "PAC", packet: "PAC"})
            labels = {"O1": [oil], "O5": [oil], "CP": [paste], "DP": [paste],
                      "MG": [milk, gold], "MT": [milk], "MC": [milk, classic],
                      "SU": [sugar], "SA": [salt], "TO": [tomatoes]}
            for item in self.items:
                item["aliases"].extend(labels.get(item["sku"], []))
            self.check(f"{one} {litre} {oil}", O1=1)
            self.check(f"Fortune {oil} 5 {litre} {two} {can}", O5=2)
            self.check(f"Amul {gold} {milk} {two} {packet}", MG=2)
            self.check(f"{classic} {milk} {two} {packet}", MC=2)
            self.check(f"{milk} {two} {packet}", MG=2, held=["MG", "MT", "MC"])
            text = f"{one} {kg} {sugar}, {two} {kg} {salt}, {one} {kg} {tomatoes}"
            self.check(text, SU=1, SA=2, TO=1)
            self.check(text, SU=1, SA=2, held=["TO"])
            self.check(f"{sugar} {one} {kg}, Closeup {paste} {two}, {one} {kg} {salt}",
                       SU=1, CP=2, SA=1)

    def test_weights(self):
        for sku, size in (("F5", "5kg"), ("F2", "200 g"), ("FH", "500g")):
            self.items.append(product(sku, "Aroma flour " + size, "flour"))
        self.check("5 kg flour, 200 g flour, 500 g flour", F2=1, F5=1, FH=1)
        self.check("500g flour 2 packet", FH=2)
        self.check("500g flour 2 packet", FH=500, held=["FH"])
        self.check("5 kg sugar", SU=5)
        self.check("5 kg sugar", SU=1, held=["SU"])

    def test_dozen(self):
        for text in ("ek dozen ande", "एक दर्जन अंडे", "a dozen eggs", "eggs one dozen"):
            self.check(text, E12=1)
            self.check(text, E12=12, held=["E12"])
            self.check(text, E6=1, held=["E6"])
        self.units["dozen"] = "DOZ"
        self.check("ek dozen ande, 2 kg sugar", E12=1, SU=2)
        self.check("ek dozen ande aur 2 kg chini", E12=1, SU=2)
        self.check("1 kg sugar and ek dozen ande", SU=1, E12=1)
        self.check("ek dozen ande, 2 kg sugar", E12=2, SU=2, held=["E12"])
        self.check("half dozen eggs", E12=1, held=["E12"])
        self.items.append(product("EX", "Brown eggs pack of 12", "eggs"))
        self.check("one dozen eggs", E12=1, held=["EX", "E12"])

    def test_collisions_and_omissions(self):
        for text in ("pav kilo chini, 1 kg namak, 2 kg tamatar",
                     "पाव किलो चीनी, एक किलो नमक, दो किलो टमाटर",
                     "quarter kg sugar, 1 kg salt and 2 kg tomatoes"):
            self.check(text, SU=.25, SA=1, TO=2)
            self.check(text, SU=.25, SA=1, held=["TO"])
        self.check("1 kg sugar, 2 kg salt, 3 kg tomatoes", SU=1, SA=2, TO=3, BR=1, held=["BR"])
        self.check("2 pav, salt 1 kg", SA=1, held=["BR"])
        for name in ("Closeup paste", "Closeup"):
            text = f"2 kg sugar, {name} 1, 3 kg salt"
            self.check(text, SU=2, CP=1, SA=3)
            self.check(text, SU=2, SA=3, held=["CP"])
        self.check("1 kg sugar, 2 kg salt, eggs 1", SU=1, SA=2, E6=1, held=["E6", "E12"])
        self.check("sugar eradu kg ande, mooru kg", SU=3)

    def test_numeric_codes_and_unit_aliases(self):
        self.items.extend([product("001", "Small tin"), product("12", "Large tin"),
                           product("PK", "Packet of buns", "packet")])
        self.check("001 2 packet", **{"001": 2})
        self.check("12 3 packet", **{"12": 3})
        self.check("12 packet bread", BR=12)

    def test_missing_count_cannot_borrow_from_neighbour(self):
        self.check("sugar 2 kg, salt deux kg", SU=2, SA=2, held=["SA"])
        self.check("2 kg sugar, 2 kg salt", SU=2, SA=2)
        self.check("sugar, 2 kg", SU=2)

    def test_name_only_catalogue(self):
        for item in self.items[:2]:
            item["aliases"].clear()
        self.check("1 litre oil", O1=1)
        self.check("fortune oil 5 l ke 2 can", O5=2)
        self.check("Fortune Sunflower Oil 5 L", O5=5, held=["O5"])

    def test_size_does_not_change_another_line(self):
        self.items.extend([product("TEA", "Leaf Tea Powder 250g", "tea"),
                           product("WASH", "Wash Powder 1kg", "powder")])
        self.check("Leaf Tea Powder 250g 2 packet, powder 3", TEA=2, WASH=3)
        self.check("1 litre oil and one and a half kg sugar", O1=1, SU=1.5)
