"""Independent stock lists. A row describes two related retail variants.
The last two columns are a SKU-specific trade unit and plausible pack choices.
"""

# short name, detail, small, large, base, trade unit, possible factors
STOCK = {
    "grocery": """
tea|leaf tea|100g|250g|PCS|CTN|12 18 36
poha|thick poha|500g|1kg|PAC|CTN|8 10 16
oil|groundnut oil|500ml|1L|BTL|CTN|6 9 15
soap|lime bath bar|75g|125g|PCS|BOX|18 30 48
rice|steam rice loose|fine|bold|KGS|BAG|10 26 30
dal|toor dal loose|regular|polished|KGS|BAG|20 25 35
jeera|cumin pouch|50g|200g|PAC|BOX|15 25 50
atta|wheat flour|2kg|5kg|PAC|BAG|4 5 8
pickle|mango pickle|200g|400g|BTL|CTN|6 12 18
rusk|elaichi rusk|90g|180g|PAC|BOX|10 16 20
salt|rock salt|250g|500g|PAC|CTN|12 20 25
milk|UHT milk|200ml|1L|PAC|CTN|6 12 24
""",
    "electrical": """
bulb|LED bulb|7W|12W|PCS|CTN|20 30 50
wire|single core wire|1mm|2mm|MTR|ROL|45 90 100
switch|piano switch|6A|16A|PCS|BOX|10 15 25
socket|three pin socket|6A|16A|PCS|BOX|5 10 12
tape|insulation tape|12mm|18mm|ROL|CTN|30 48 60
fan|exhaust fan|150mm|230mm|PCS|CTN|3 4 6
fuse|glass fuse|3A|5A|PCS|BOX|10 20 50
clip|cable clip|6mm|10mm|PCS|PAC|50 80 100
panel|ceiling panel|12W|24W|PCS|CTN|5 8 12
plug|top plug|6A|15A|PCS|BOX|10 12 16
conduit|flex conduit|20mm|25mm|MTR|ROL|15 25 30
bell|door chime|single|twin|PCS|CTN|6 8 16
""",
    "textiles": """
poplin|cotton poplin|36in|44in|MTR|ROL|20 32 50
lining|satin lining|40in|56in|MTR|ROL|15 25 40
lace|border lace|1in|2in|MTR|ROL|9 18 27
towel|hand towel|30cm|45cm|PCS|PAC|6 10 15
button|shell button|10mm|14mm|PCS|BOX|72 100 144
zip|metal zip|6in|9in|PCS|BOX|24 36 60
elastic|woven elastic|8mm|16mm|MTR|ROL|10 20 35
thread|cotton thread|100m|300m|ROL|BOX|12 20 30
scarf|voile scarf|1m|2m|PCS|CTN|18 24 30
sheet|flat sheet|single|double|PCS|CTN|8 12 15
denim|washed denim|8oz|12oz|MTR|ROL|25 30 45
ribbon|satin ribbon|5mm|10mm|MTR|ROL|18 25 40
""",
    "auto_spares": """
filter|oil filter|F2|F4|PCS|CTN|8 12 16
pad|disc pad set|P7|P9|SET|BOX|4 6 10
belt|fan belt|800mm|950mm|PCS|BOX|5 8 12
seal|oil seal|22mm|30mm|PCS|PAC|10 20 25
bearing|hub bearing|6202|6205|PCS|BOX|6 8 10
wiper|wiper blade|16in|22in|PCS|CTN|10 15 20
cable|clutch cable|C1|C3|PCS|PAC|5 10 12
mirror|side mirror|left|right|PCS|CTN|4 6 8
horn|disc horn|12V|24V|PCS|CTN|6 12 18
chain|drive chain|104L|112L|PCS|BOX|4 5 8
bush|link bush|14mm|20mm|PCS|PAC|8 16 24
nut|wheel nut|M10|M12|PCS|BOX|16 32 40
""",
    "restaurant_supply": """
cup|paper cup|90ml|150ml|PCS|CTN|300 500 800
lid|soup lid|80mm|95mm|PCS|PAC|25 50 100
tray|meal tray|3slot|5slot|PCS|CTN|60 90 120
foil|kitchen foil|20m|50m|ROL|BOX|6 10 15
spoon|steel spoon|tea|table|PCS|BOX|24 36 48
napkin|paper napkin|1ply|2ply|PAC|CTN|12 18 24
sauce|chilli sauce|500ml|1L|BTL|CTN|6 10 12
pouch|gravy pouch|200ml|350ml|PCS|PAC|50 100 200
glove|prep glove|M|L|PCS|BOX|50 80 100
straw|paper straw|6mm|8mm|PCS|PAC|50 100 150
ladle|steel ladle|50ml|100ml|PCS|BOX|6 12 15
tub|takeaway tub|500ml|750ml|PCS|CTN|80 100 120
""",
    "construction": """
cement|cement|PPC|OPC53|KGS|BAG|25 40 50
TMT|TMT rod|8mm|12mm|KGS|TON|1000
sand|M sand|plaster|concrete|KGS|TON|1000
tile|floor tile|300mm|600mm|PCS|BOX|4 6 9
grout|tile grout|white|grey|KGS|BAG|2 5 10
putty|wall putty|fine|coarse|KGS|BAG|20 25 40
pipe|drain pipe|75mm|110mm|PCS|PAC|4 6 8
brick|clay brick|solid|hollow|PCS|PAC|100 250 500
mesh|wire mesh|10mm|20mm|MTR|ROL|10 15 30
screw|drywall screw|25mm|35mm|PCS|BOX|100 200 250
primer|wall primer|1L|4L|BTL|CTN|4 6 10
stone|aggregate|10mm|20mm|KGS|TON|1000
""",
    "pharma_inventory": """
mint|mint lozenge|classic|cool|TBS|STRIP|6 8 10
zinc|zinc stock|Z1|Z2|TBS|STRIP|10 12 15
saline|saline bottle|100ml|500ml|BTL|BOX|8 12 20
gauze|sterile gauze|5cm|10cm|PAC|BOX|10 16 24
wrap|crepe bandage|6cm|10cm|ROL|BOX|6 10 12
cotton|cotton wool|50g|100g|PAC|CTN|12 20 24
gel|gel bottle|50ml|200ml|BTL|BOX|6 9 12
tabs|tablet stock|T4|T6|TBS|STRIP|8 10 14
mask|earloop mask|M|L|PCS|BOX|20 40 50
swab|prep swab|small|large|PCS|BOX|50 80 100
tape|paper tape|1in|2in|ROL|BOX|6 12 24
rinse|rinse bottle|100ml|250ml|BTL|CTN|6 12 18
""",
}
TRAIN = tuple(STOCK)[:5]
HELD = tuple(STOCK)[5:]

# Shop labels as spoken over the phone. All columns refer to the same brand.
BRANDS = [row.split() for row in """
Nivro निव्रो ನಿವ್ರೋ நிவ்ரோ నివ్రో
Pavli पावली ಪಾವಲಿ பாவ்லி పావలి
Tavro तावरो ತಾವರೋ தாவரோ తావరో
Jheeli झीली ಝೀಲಿ ஜீலி జీలీ
Lumra लुमरा ಲುಮರಾ லும்ரா లుమరా
Rivni रिवनी ರಿವನಿ ரிவ்னி రివని
Sovek सोवेक ಸೋವೇಕ್ சோவேக் సోవేక్
Vaylu वायलू ವಾಯ್ಲು வாய்லு వాయ్లు
Mipra मिप्रा ಮಿಪ್ರಾ மிப்ரா మిప్రా
Kovli कोवली ಕೋವಲಿ கோவ்லி కోవలి
Zunel जुनेल ಜುನೇಲ್ ஜுனேல் జునేల్
Falvi फालवी ಫಾಲ್ವಿ ஃபால்வி ఫాల్వి
Rimto रिमटो ರಿಮ್ಟೋ ரிம்டோ రిమ్టో
Nilvo निलवो ನಿಲ್ವೋ நில்வோ నిల్వో
Vedru वेद्रु ವೇದ್ರು வேத்ரு వేద్రు
Orvi ओरवी ಓರ್ವಿ ஓர்வி ఓర్వి
Dumri डुमरी ಡುಮ್ರಿ டும்ரி డుమ్రి
Kalno कालनो ಕಾಲ್ನೋ கால்னோ కాల్నో
""".strip().splitlines()]
SUFFIXES = [("mini", "मिनी", "ಮಿನಿ", "மினி", "మినీ"),
            ("max", "मैक्स", "ಮ್ಯಾಕ್ಸ್", "மேக்ஸ்", "మాక్స్")]
COLUMNS = {"hi": 1, "kn": 2, "ta": 3, "te": 4, "mr": 1}
COLOURS = ("blue", "red", "green", "white", "black")
PACK = {"CTN": "carton", "ROL": "roll", "BAG": "bag", "BOX": "box", "PAC": "pack",
        "TON": "ton", "STRIP": "strip", "PCS": "piece", "SET": "set", "BTL": "bottle",
        "MTR": "metre", "KGS": "kg", "TBS": "tablet", "DOZ": "dozen"}
LOCAL = {
    "CTN": "पेटी ಪೆಟ್ಟಿ பெட்டி పెట్టె पेटी", "ROL": "रोल ರೋಲ್ ரோல் రోల్ रोल",
    "BAG": "बोरी ಚೀಲ மூட்டை బస్తా पोती", "BOX": "डिब्बे ಬಾಕ್ಸ್ பாக்ஸ் బాక్సులు बॉक्स",
    "PAC": "पैक ಪ್ಯಾಕ್ பேக் ప్యాకెట్లు पॅक", "TON": "टन ಟನ್ டன் టన్నులు टन",
    "STRIP": "स्ट्रिप ಸ್ಟ್ರಿಪ್ ஸ்ட்ரிப் స్ట్రిప్పులు स्ट्रिप",
    "PCS": "पीस ಪೀಸ್ பீஸ் పీసులు नग", "BTL": "बोतल ಬಾಟಲಿ பாட்டில் సీసాలు बाटल्या",
    "MTR": "मीटर ಮೀಟರ್ மீட்டர் మీటర్లు मीटर", "KGS": "किलो ಕಿಲೋ கிலோ కిలోలు किलो",
    "TBS": "टैबलेट ಮಾತ್ರೆ மாத்திரை టాబ్లెట్లు गोळ्या", "DOZ": "दर्जन ಡಜನ್ டஜன் డజన్లు डझन",
    "SET": "सेट ಸೆಟ್ செட் సెట్లు सेट",
}
INDIC = ("hi", "kn", "ta", "te", "mr")
INFLECTIONS = {
    "te": {"పెట్టె": "పెట్టెలు", "బాక్సులు": "బాక్స్", "ప్యాకెట్లు": "ప్యాకెట్",
           "పీసులు": "పీస్", "సీసాలు": "సీసా", "మీటర్లు": "మీటర్", "కిలోలు": "కిలో",
           "డజన్లు": "డజను", "రోల్": "రోళ్లు", "బస్తా": "బస్తాలు", "కార్టన్": "కార్టన్లు",
           "సెట్లు": "సెట్"},
    "mr": {"पेटी": "पेट्या", "बाटल्या": "बाटली"},
    "hi": {"पेटी": "पेटियाँ", "डिब्बे": "डिब्बा", "बोरी": "बोरियाँ", "बोतल": "बोतलें"},
}
SINGULAR = {"పెట్టె", "రోల్", "బస్తా", "కార్టన్", "पेटी", "बोरी", "बोतल"}


def unit_words(style, peti):
    words = dict(PACK)
    if style in INDIC:
        words = {code: names.split()[INDIC.index(style)] for code, names in LOCAL.items()}
        if peti == "BOX":
            words["CTN"] = ("कार्टन", "ಕಾರ್ಟನ್", "கார்டன்", "కార్టన్", "कार्टन")[INDIC.index(style)]
            words["BOX"] = ("पेटी", "ಪೆಟ್ಟಿ", "பெட்டி", "పెట్టె", "पेटी")[INDIC.index(style)]
    elif style != "en":
        words.update(BAG="bori", PCS="pcs", KGS="kilo")
        words[peti] = "peti"
    return words


def make_shop(rng, industry, style, number):
    """Return schema input and speech cues kept outside the model input."""
    peti = rng.choice(("BOX", "CTN"))
    words = unit_words(style, peti)
    if industry == "textiles" and style not in (*INDIC, "en"):
        words["ROL"] = "thaan"
    aliases = {word: unit for unit, word in words.items()}
    for word, alternate in INFLECTIONS.get(style, {}).items():
        if word in aliases:
            aliases[alternate] = aliases[word]
    aliases.update(peti=peti, bori="BAG", dozen="DOZ")
    if industry == "textiles":
        aliases["thaan"] = "ROL"
    if style == "en":
        aliases.update({word + ("es" if word == "box" else "s"): unit
                        for unit, word in PACK.items() if unit not in ("DOZ", "KGS")})
    if industry != "pharma_inventory":
        aliases = {k: v for k, v in aliases.items() if v not in ("TBS", "STRIP")}
    rows = [row.split("|") for row in STOCK[industry].strip().splitlines()]
    rng.shuffle(rows)
    brands = rng.sample(BRANDS, len(rows) + 2)
    # Always keep a size pair and a second product of the same label colour.
    slots = [(i, v) for i in range(len(rows)) for v in (0, 1)]
    slots = slots[:3] + rng.sample(slots[3:], rng.randint(5, 21))
    colour = rng.choice(COLOURS)
    catalogue, cues = [], []
    col = COLUMNS.get(style, 0)
    for (i, v), code in zip(slots, rng.sample(range(10000, 100000), len(slots))):
        short, full, small, large, base, pack, factors = rows[i]
        brand = brands[i]
        label = colour if i < 2 else rng.choice(COLOURS)
        size = (small, large)[v]
        nick = brand[col] + " " + SUFFIXES[v][col]
        common = brand[0] + " " + short
        variant = common + " " + size
        tag = label + " " + short + " " + size
        names = list(dict.fromkeys([common, variant, tag, nick, brand[col]]))
        units = {base: 1, pack: int(rng.choice(factors.split()))}
        if base == "PCS" and rng.random() < .6:
            units["DOZ"] = 12
        if pack == "STRIP":
            units["BOX"] = units[pack] * rng.choice((5, 10, 15))
        item = dict(sku=f"S{code}", name=f"{brand[0]} {full} {size} ({label} label)",
                    aliases=names, base_unit=base, units=units)
        catalogue.append(item)
        spoken = nick if col and rng.random() < .8 else rng.choice((variant, tag, nick))
        cues.append(dict(item=item, name=spoken, family=brand[col] if col else common,
                         pack=pack, brand=brand, short=short, variant=variant, words=words))
    rng.shuffle(catalogue)
    inp = dict(business=dict(id=f"OB{number:05}", industry=industry),
               unit_aliases=aliases, catalogue=catalogue, current=[], previous=[], pending=None)
    return inp, cues, brands[-2:]
