"""Product, unit and language pools for TRAINING industries only.

Held-out industries (construction, pharma inventory) and held-out languages (Telugu, Marathi)
must never appear here. Brands are invented so the model has to read the catalogue, not recall brands.
"""

TRAIN_INDUSTRIES = ["grocery", "electrical", "textiles", "auto_spares", "restaurant_supply"]

# Each product type: base name, typical base unit, which pack units it can have (code -> (min,max) base per pack),
# descriptors used to make aliases and distractors.
PRODUCTS = {
    "grocery": [
        ("Atta", "PCS", {"BAG": (5, 10), "CTN": (4, 10)}, ["5kg", "10kg", "chakki"], ["atta", "aata"]),
        ("Basmati Rice", "PCS", {"BAG": (4, 10), "CTN": (5, 12)}, ["1kg", "5kg", "premium"], ["chawal", "rice"]),
        ("Toor Dal", "PCS", {"BAG": (10, 30), "CTN": (10, 20)}, ["1kg", "500g"], ["toor", "arhar dal", "tuvar"]),
        ("Sugar", "PCS", {"BAG": (10, 50)}, ["1kg", "5kg"], ["cheeni", "shakkar"]),
        ("Salt", "PCS", {"CTN": (25, 50), "BAG": (25, 50)}, ["1kg", "iodised"], ["namak", "uppu"]),
        ("Sunflower Oil", "PCS", {"CTN": (10, 16), "BOX": (10, 16)}, ["1L", "5L", "pouch"], ["oil", "tel", "enne"]),
        ("Detergent Powder", "PCS", {"CTN": (12, 36), "BAG": (10, 24)}, ["1kg", "500g", "blue", "lemon"], ["surf", "powder", "sabun powder"]),
        ("Bath Soap", "PCS", {"CTN": (48, 144), "BOX": (4, 12)}, ["100g", "red", "green", "sandal"], ["sabun", "soap"]),
        ("Glucose Biscuit", "PCS", {"CTN": (48, 120), "BOX": (12, 24)}, ["5 rupee", "10 rupee", "family pack"], ["biscuit", "biskut"]),
        ("Instant Noodles", "PCS", {"CTN": (48, 96), "BOX": (12, 24)}, ["single", "4 pack", "masala"], ["noodles", "maggi type"]),
        ("Tea Powder", "PCS", {"CTN": (24, 48), "BOX": (6, 12)}, ["250g", "500g", "1kg"], ["chai patti", "tea", "chaha"]),
        ("Toothpaste", "PCS", {"CTN": (48, 144), "BOX": (12, 24)}, ["100g", "200g", "red", "white"], ["paste", "manjan"]),
        ("Matchbox", "PCS", {"CTN": (500, 1000), "BOX": (10, 10)}, ["small", "big"], ["machis", "match"]),
        ("Agarbatti", "PCS", {"BOX": (12, 24), "CTN": (60, 120)}, ["rose", "sandal", "jasmine"], ["agarbatti", "oodabatti"]),
    ],
    "electrical": [
        ("Copper Wire 1.5 sq mm", "PCS", {"ROL": (1, 1), "BOX": (5, 10)}, ["red", "black", "green", "90m"], ["wire", "taar", "1.5 wire"]),
        ("Copper Wire 2.5 sq mm", "PCS", {"ROL": (1, 1), "BOX": (5, 10)}, ["red", "black", "90m"], ["2.5 wire", "taar"]),
        ("Modular Switch 6A", "PCS", {"BOX": (10, 20), "CTN": (100, 200)}, ["white", "black", "one way"], ["switch", "button"]),
        ("Socket 16A", "PCS", {"BOX": (10, 20)}, ["white", "5 pin"], ["socket", "plug point"]),
        ("LED Bulb", "PCS", {"BOX": (10, 50), "CTN": (50, 100)}, ["9W", "12W", "warm", "cool"], ["bulb", "led"]),
        ("LED Tube Light", "PCS", {"BOX": (10, 25)}, ["20W", "4 feet"], ["tube", "tubelight"]),
        ("MCB 32A", "PCS", {"BOX": (6, 12)}, ["single pole", "double pole"], ["mcb", "breaker"]),
        ("PVC Conduit Pipe", "PCS", {"SET": (10, 10), "BDL": (10, 25)}, ["20mm", "25mm"], ["pipe", "conduit"]),
        ("Ceiling Fan", "PCS", {"BOX": (1, 1)}, ["brown", "white", "1200mm"], ["fan", "pankha"]),
        ("Insulation Tape", "PCS", {"BOX": (10, 20), "CTN": (100, 200)}, ["black", "red"], ["tape", "insulation"]),
    ],
    "textiles": [
        ("Cotton Shirting Fabric", "MTR", {"ROL": (40, 120), "THD": (20, 50)}, ["white", "blue check", "plain"], ["shirting", "kapda"]),
        ("Poplin Fabric", "MTR", {"ROL": (50, 100), "THD": (25, 45)}, ["white", "black", "navy"], ["poplin", "kapda"]),
        ("Denim Fabric", "MTR", {"ROL": (40, 100)}, ["dark blue", "light blue", "black"], ["denim", "jeans kapda"]),
        ("Saree Fall", "PCS", {"PAC": (10, 25), "BDL": (50, 100)}, ["red", "black", "maroon"], ["fall", "saree fall"]),
        ("Thread Spool", "PCS", {"BOX": (10, 12), "DOZ": (12, 12)}, ["white", "black", "red"], ["dhaaga", "thread"]),
        ("Lining Cloth", "MTR", {"ROL": (50, 100)}, ["white", "beige"], ["astar", "lining"]),
        ("Elastic Band", "MTR", {"ROL": (25, 100)}, ["1 inch", "half inch"], ["elastic", "lastic"]),
        ("Buttons", "PCS", {"PAC": (100, 144), "DOZ": (12, 12)}, ["white", "black", "metal"], ["button", "batan"]),
    ],
    "auto_spares": [
        ("Engine Oil 20W40", "LTR", {"BTL": (1, 1), "CTN": (10, 20)}, ["1L", "900ml", "bike"], ["oil", "engine oil"]),
        ("Brake Shoe", "SET", {"BOX": (10, 20)}, ["front", "rear", "bike"], ["brake shoe", "brake"]),
        ("Spark Plug", "PCS", {"BOX": (10, 10), "CTN": (100, 200)}, ["standard", "iridium"], ["plug", "spark plug"]),
        ("Clutch Cable", "PCS", {"PAC": (10, 25)}, ["splendor type", "pulsar type"], ["clutch wire", "cable"]),
        ("Air Filter", "PCS", {"BOX": (10, 20)}, ["bike", "scooter"], ["filter", "air filter"]),
        ("Chain Sprocket Kit", "SET", {"BOX": (5, 10)}, ["100cc", "150cc"], ["chain set", "kit"]),
        ("Headlight Bulb", "PCS", {"BOX": (10, 10)}, ["12V 35W", "LED"], ["headlight bulb", "bulb"]),
        ("Tyre Tube", "PCS", {"BDL": (5, 10)}, ["2.75-18", "3.00-18", "90/100-10"], ["tube", "tyre tube"]),
    ],
    "restaurant_supply": [
        ("Paneer", "KGS", {"BOX": (5, 10)}, ["fresh", "malai"], ["paneer"]),
        ("Refined Oil Tin", "PCS", {"CTN": (1, 2)}, ["15L", "15kg"], ["oil tin", "dabba oil"]),
        ("Paper Cups", "PCS", {"PAC": (50, 100), "CTN": (1000, 2000)}, ["150ml", "250ml"], ["cup", "paper glass"]),
        ("Aluminium Foil Container", "PCS", {"PAC": (25, 100), "CTN": (500, 1000)}, ["250ml", "450ml", "750ml"], ["foil dabba", "container"]),
        ("Tissue Paper", "PAC", {"CTN": (24, 48)}, ["100 pulls", "napkin"], ["tissue", "napkin"]),
        ("Basmati Rice Sack", "PCS", {"BAG": (1, 1)}, ["25kg", "sella"], ["rice bori", "chawal"]),
        ("Garam Masala", "PCS", {"BOX": (10, 20), "CTN": (50, 100)}, ["100g", "500g"], ["masala", "garam masala"]),
        ("Cheese Slices", "PAC", {"BOX": (10, 20)}, ["200g", "750g"], ["cheese", "slice"]),
        ("Mineral Water", "BTL", {"CTN": (12, 24)}, ["500ml", "1L"], ["paani bottle", "water"]),
        ("Plastic Carry Bag", "KGS", {"BDL": (5, 10)}, ["small", "medium", "large"], ["thaili", "polythene"]),
    ],
}

# Invented brand names (no real trademarks).
BRANDS = ["Shubh", "Navrang", "Kaveri", "Sapna", "Ganga", "Tejas", "Amrit", "Suraj", "Vayu", "Mitra", "Roshni",
          "Kesar", "Nandi", "Vikas", "Prakash", "Lakshmi", "Megha", "Annapurna", "Hans", "Sagar", "Pragati", "Jyoti",
          "Moti", "Tara", "Arjun", "Sona", "Neel", "Chandan", "Disha", "Udaya"]

# Shop nicknames that can move between products without contradicting a size or brand.
LABELS = ["star label", "lotus mark", "moon wala", "mor chhaap", "tiger", "sher wala",
          "tree print", "suraj chhaap", "horse label", "kite mark", "haathi", "gulab chhaap"]

# Local unit words per training language. Business picks a subset; each maps to one code.
UNIT_WORDS = {
    "CTN": ["peti", "carton", "box wala carton", "petti", "kartan", "pettige"],
    "BAG": ["bori", "bag", "sack", "katta", "chila", "moote"],
    "BOX": ["dabba", "box", "dibba", "pettige"],
    "ROL": ["roll", "coil", "bundle roll", "chakka"],
    "THD": ["thaan", "than"],
    "BDL": ["bundle", "gaddi", "kattu"],
    "PAC": ["packet", "pack", "paket", "pottalam"],
    "DOZ": ["dozen", "darjan", "dajan"],
    "SET": ["set", "jodi"],
    "BTL": ["bottle", "botal", "kuppi"],
    "PCS": ["piece", "pcs", "nag", "number"],
    "MTR": ["meter", "metre", "mitar"],
    "KGS": ["kilo", "kg", "kilo gram"],
    "LTR": ["litre", "liter", "lit"],
}

TRAIN_LANGS = ["en", "hi_roman", "hi_native", "kn_roman", "kn_native", "ta_roman", "ta_native", "mixed"]


def product_spec(industry, item):
    """Match the type after the brand, including types with embedded sizes."""
    name = item["name"].split(" ", 1)[1]
    return next(p for p in PRODUCTS[industry] if name.startswith(p[0] + " "))


def price_aliases(n, lang):
    """Only for a biscuit actually stocked at this price."""
    return {
        "en": [f"{n} rupee biscuit", f"Rs {n} biscuit"],
        "hi_roman": [f"{n} wala biscuit", f"{n} rupee wala biscuit"],
        "mixed": [f"{n} wala biscuit", f"{n} rupee wala biscuit"],
        "hi_native": [f"{n} वाला बिस्कुट", f"{n} रुपये वाला बिस्कुट"],
        "kn_roman": [f"{n} rupayi biscuit"], "kn_native": [f"{n} ರೂಪಾಯಿ ಬಿಸ್ಕತ್"],
        "ta_roman": [f"{n} rooba biscuit"], "ta_native": [f"{n} ரூபா பிஸ்கட்"],
    }[lang]

# Columns are Hindi, Kannada and Tamil. Each cell is native/Roman.
# These describe types, so several SKUs can legitimately share a nickname.
_NICKNAMES = {
    "Atta": ("आटा/aata", "ಹಿಟ್ಟು/hittu", "மாவு/maavu"),
    "Basmati Rice": ("बासमती/basmati", "ಬಾಸ್ಮತಿ ಅಕ್ಕಿ/basmati akki", "பாஸ்மதி அரிசி/basmathi arisi"),
    "Toor Dal": ("अरहर दाल/arhar dal", "ತೊಗರಿ ಬೇಳೆ/togari bele", "துவரம் பருப்பு/thuvaram paruppu"),
    "Sugar": ("चीनी/cheeni", "ಸಕ್ಕರೆ/sakkare", "சர்க்கரை/sakkarai"),
    "Salt": ("नमक/namak", "ಉಪ್ಪು/uppu", "உப்பு/uppu"),
    "Sunflower Oil": ("तेल/tel", "ಎಣ್ಣೆ/enne", "சன்ஃப்ளவர் ஆயில்/sunflower oil"),
    "Detergent Powder": ("सर्फ/surf", "ವಾಷಿಂಗ್ ಪೌಡರ್/washing powder", "சலவை பவுடர்/salavai powder"),
    "Bath Soap": ("नहाने का साबुन/nahane ka sabun", "ಸೋಪು/soapu", "சோப்பு/soppu"),
    "Glucose Biscuit": ("बिस्कुट/biskut", "ಬಿಸ್ಕತ್/biskat", "பிஸ்கட்/biskat"),
    "Instant Noodles": ("नूडल्स/noodles", "ನೂಡಲ್ಸ್/noodles", "நூடுல்ஸ்/noodles"),
    "Tea Powder": ("चाय पत्ती/chai patti", "ಚಹಾ ಪುಡಿ/chaha pudi", "டீ தூள்/tea thool"),
    "Toothpaste": ("पेस्ट/paste", "ಪೇಸ್ಟ್/paste", "பேஸ்ட்/paste"),
    "Matchbox": ("माचिस/maachis", "ಬೆಂಕಿಪೊಟ್ಟಣ/benki pottana", "தீப்பெட்டி/theepetti"),
    "Agarbatti": ("अगरबत्ती/agarbatti", "ಊದುಬತ್ತಿ/oodubatti", "ஊதுபத்தி/oodhubathi"),

    "Copper Wire 1.5 sq mm": ("डेढ़ की तार/dedh ki taar", "ಒಂದೂವರೆ ವೈರ್/onduvare wire", "ஒன்றரை வயர்/onnarai wire"),
    "Copper Wire 2.5 sq mm": ("ढाई की तार/dhai ki taar", "ಎರಡೂವರೆ ವೈರ್/eraduvare wire", "இரண்டரை வயர்/rendarai wire"),
    "Modular Switch 6A": ("छह एम्पियर स्विच/chhe amp switch", "ಸ್ವಿಚ್/switch", "சுவிட்ச்/switch"),
    "Socket 16A": ("सोलह एम्पियर सॉकेट/solah amp socket", "ಸಾಕೆಟ್/socket", "சாக்கெட்/socket"),
    "LED Bulb": ("एलईडी बल्ब/led bulb", "ಬಲ್ಬ್/bulb", "எல்இடி பல்பு/led bulbu"),
    "LED Tube Light": ("ट्यूब लाइट/tube light", "ಟ್ಯೂಬ್ ಲೈಟ್/tube light", "டியூப் லைட்/tube light"),
    "MCB 32A": ("एमसीबी/mcb", "ಎಂಸಿಬಿ/mcb", "எம்சிபி/mcb"),
    "PVC Conduit Pipe": ("वायरिंग पाइप/wiring pipe", "ವೈರಿಂಗ್ ಪೈಪ್/wiring pipe", "வயரிங் பைப்/wiring pipe"),
    "Ceiling Fan": ("पंखा/pankha", "ಫ್ಯಾನ್/fan", "ஃபேன்/fan"),
    "Insulation Tape": ("बिजली टेप/bijli tape", "ಇನ್ಸುಲೇಷನ್ ಟೇಪ್/insulation tape", "இன்சுலேஷன் டேப்/insulation tape"),

    "Cotton Shirting Fabric": ("शर्ट का कपड़ा/shirt ka kapda", "ಶರ್ಟ್ ಬಟ್ಟೆ/shirt batte", "சட்டை துணி/sattai thuni"),
    "Poplin Fabric": ("पॉपलीन/poplin", "ಪಾಪ್ಲಿನ್/poplin", "பாப்ளின்/poplin"),
    "Denim Fabric": ("जीन्स का कपड़ा/jeans ka kapda", "ಜೀನ್ಸ್ ಬಟ್ಟೆ/jeans batte", "ஜீன்ஸ் துணி/jeans thuni"),
    "Saree Fall": ("साड़ी फॉल/saree fall", "ಸೀರೆ ಫಾಲ್/seere fall", "புடவை ஃபால்/pudavai fall"),
    "Thread Spool": ("धागे की रील/dhaage ki reel", "ದಾರದ ರೀಲು/daarada reelu", "நூல் கண்டி/nool kandi"),
    "Lining Cloth": ("अस्तर/astar", "ಲೈನಿಂಗ್ ಬಟ್ಟೆ/lining batte", "லைனிங் துணி/lining thuni"),
    "Elastic Band": ("इलास्टिक/elastic", "ಎಲಾಸ್ಟಿಕ್/elastic", "எலாஸ்டிக்/elastic"),
    "Buttons": ("बटन/batan", "ಗುಂಡಿ/gundi", "பட்டன்/button"),

    "Engine Oil 20W40": ("इंजन तेल/engine tel", "ಎಂಜಿನ್ ಆಯಿಲ್/engine oil", "என்ஜின் ஆயில்/engine oil"),
    "Brake Shoe": ("ब्रेक शू/brake shoe", "ಬ್ರೇಕ್ ಶೂ/brake shoe", "பிரேக் ஷூ/brake shoe"),
    "Spark Plug": ("प्लग/plug", "ಪ್ಲಗ್/plug", "பிளக்/plug"),
    "Clutch Cable": ("क्लच वायर/clutch wire", "ಕ್ಲಚ್ ವೈರ್/clutch wire", "கிளட்ச் ஒயர்/clutch wire"),
    "Air Filter": ("एयर फिल्टर/air filter", "ಏರ್ ಫಿಲ್ಟರ್/air filter", "ஏர் ஃபில்டர்/air filter"),
    "Chain Sprocket Kit": ("चेन सेट/chain set", "ಚೈನ್ ಸೆಟ್/chain set", "செயின் செட்/chain set"),
    "Headlight Bulb": ("हेडलाइट बल्ब/headlight bulb", "ಹೆಡ್ ಲೈಟ್ ಬಲ್ಬ್/headlight bulb", "ஹெட்லைட் பல்பு/headlight bulbu"),
    "Tyre Tube": ("ट्यूब/tube", "ಟ್ಯೂಬ್/tube", "டியூப்/tube"),

    "Paneer": ("पनीर/paneer", "ಪನೀರ್/paneer", "பனீர்/paneer"),
    "Refined Oil Tin": ("तेल का टिन/tel ka tin", "ಎಣ್ಣೆ ಟಿನ್/enne tin", "எண்ணெய் டின்/ennai tin"),
    "Paper Cups": ("पेपर गिलास/paper glass", "ಪೇಪರ್ ಕಪ್/paper cup", "பேப்பர் கப்/paper cup"),
    "Aluminium Foil Container": ("फॉइल डब्बा/foil dabba", "ಫಾಯಿಲ್ ಬಾಕ್ಸ್/foil box", "ஃபாயில் பாக்ஸ்/foil box"),
    "Tissue Paper": ("टिश्यू/tissue", "ಟಿಶ್ಯೂ/tissue", "டிஷ்யூ/tissue"),
    "Basmati Rice Sack": ("चावल की बोरी/chawal ki bori", "ಅಕ್ಕಿ ಮೂಟೆ/akki moote", "அரிசி மூட்டை/arisi moottai"),
    "Garam Masala": ("गरम मसाला/garam masala", "ಗರಂ ಮಸಾಲೆ/garam masale", "கரம் மசாலா/garam masala"),
    "Cheese Slices": ("चीज़ स्लाइस/cheese slice", "ಚೀಸ್ ಸ್ಲೈಸ್/cheese slice", "சீஸ் ஸ்லைஸ்/cheese slice"),
    "Mineral Water": ("पानी बोतल/paani bottle", "ನೀರಿನ ಬಾಟಲ್/neerina bottle", "தண்ணி பாட்டில்/thanni bottle"),
    "Plastic Carry Bag": ("थैली/thaili", "ಕವರ್/cover", "கேரி பேக்/carry bag"),
}

# Extra forms after a comma should also be registered in unit_aliases.
_LOCAL_UNITS = {
    "CTN": ("पेटी,पेटियाँ/peti,petiyan", "ಕಾರ್ಟನ್/carton", "கார்டன்/carton"),
    "BAG": ("बोरी,बोरियाँ/bori,boriyan", "ಮೂಟೆ/moote", "மூட்டை/moottai"),
    "BOX": ("डब्बा,डब्बे/dabba,dabbe", "ಡಬ್ಬಿ/dabbi", "பெட்டி/petti"),
    "ROL": ("रोल/roll", "ರೋಲ್/roll", "ரோல்/roll"),
    "THD": ("थान/thaan", "ಥಾನ್/thaan", "தான்/thaan"),
    "BDL": ("बंडल/bundle", "ಕಟ್ಟು/kattu", "கட்டு/kattu"),
    "PAC": ("पैकेट/packet,pkt", "ಪ್ಯಾಕೆಟ್/packet,pkt", "பாக்கெட்/packet,pkt"),
    "DOZ": ("दर्जन/darjan", "ಡಜನ್/dozen", "டஜன்/dozen"),
    "SET": ("सेट/set", "ಸೆಟ್/set", "செட்/set"),
    "BTL": ("बोतल,बोतलें/botal,botalen", "ಬಾಟಲಿ/baatali", "பாட்டில்/bottle"),
    "PCS": ("नग,पीस/nag,pcs", "ಪೀಸ್/piece,pcs", "பீஸ்/piece,pcs"),
    "MTR": ("मीटर/meter,mtr", "ಮೀಟರ್/meter,mtr", "மீட்டர்/meter,mtr"),
    "KGS": ("किलो,किग्रा/kilo,kg", "ಕಿಲೋ,ಕೆಜಿ/kilo,kg", "கிலோ,கேஜி/kilo,kg"),
    "LTR": ("लीटर/litre,ltr", "ಲೀಟರ್/litre,ltr", "லிட்டர்/litre,ltr"),
}
_EN_UNITS = {
    "CTN": "carton,cartons", "BAG": "bag,bags", "BOX": "box,boxes", "ROL": "roll,rolls",
    "THD": "bolt,bolts", "BDL": "bundle,bundles", "PAC": "pack,packs,pkt", "DOZ": "dozen",
    "SET": "set,sets", "BTL": "bottle,bottles", "PCS": "piece,pieces,pcs", "MTR": "metre,metres,mtr",
    "KGS": "kilo,kilos,kg", "LTR": "litre,litres,ltr",
}


def _local_forms(row, lang):
    if lang == "mixed":
        lang = "hi_roman"
    base, _, script = lang.partition("_")
    native, roman = row[("hi", "kn", "ta").index(base)].split("/")
    return {"native": native, "roman": roman, "": native + "," + roman}[script].split(",")


def native_aliases(type_key: str, lang: str) -> list[str]:
    row = _NICKNAMES[type_key]
    if lang == "en":
        return [type_key.lower()]
    return _local_forms(row, lang)


def unit_words(code: str, lang: str) -> list[str]:
    if lang == "en":
        return _EN_UNITS[code].split(",")
    return _local_forms(_LOCAL_UNITS[code], lang)
