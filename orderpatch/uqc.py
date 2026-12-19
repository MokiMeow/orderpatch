"""GST UQC names from the published list as known offline. No live portal verification.

Keep local codes for ordering. Never assign OTH automatically or infer pack sizes.
"""
GST_UQC = frozenset("""
BAG BAL BDL BKL BOU BOX BTL BUN CAN CBM CCM CMS CTN DOZ DRM GGR GMS GRS
GYD KGS KLR KME LTR MLT MTR MTS NOS OTH PAC PCS PRS QTL ROL SET SQF SQM
SQY TBS TGM THD TON TUB UGS UNT YDS
""".split())

# Seen in stock masters, uncertain as GST codes. Check the target master before filing.
UNCERTAIN = frozenset({"STRIP", "TIN", "CASE", "PKT", "EA", "LTRS"})

_WORDS = {
    "PCS": "piece pieces pc pcs", "NOS": "no nos number numbers",
    "KGS": "kg kgs kilogram kilograms kilo kilos", "GMS": "g gm gms gram grams",
    "LTR": "l lt ltr ltrs litre litres liter liters", "MLT": "ml millilitre milliliter",
    "MTR": "m metre metres meter meters", "CMS": "cm centimetre centimeter",
    "KME": "km kilometre kilometer", "TON": "ton tons tonne tonnes",
    "CTN": "carton cartons ctn", "BAG": "bag bags", "BOX": "box boxes",
    "BTL": "bottle bottles", "PAC": "pack packs packet packets pkt",
    "BDL": "bundle bundles", "DOZ": "dozen doz", "ROL": "roll rolls",
    "PRS": "pair pairs", "SET": "set sets", "TBS": "tablet tablets",
    "THD": "thousand", "UNT": "unit units", "STRIP": "strip strips",
    "CAN": "can cans", "QTL": "quintal quintals", "YDS": "yd yard yards",
    "SQF": "sqft", "SQM": "sqm", "BUN": "bunch bunches", "DRM": "drum drums",
}
ALIASES = {word: code for code, words in _WORDS.items() for word in words.split()}


def unit_code(value: str) -> str:
    """Normalize common spellings, keeping unknown business units distinct."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a unit name")
    word = value.strip().rstrip(".").casefold()
    if not word:
        raise ValueError("empty unit")
    return ALIASES.get(word, word.upper())
