"""Number words shared by the renderer and deterministic apply checks."""
_COUNTS = (*range(1, 21), 24, 25, 30, 36, 48, 50, 100)


def _counts(small, large):
    return dict(zip(_COUNTS, small.split() + large.split("|"), strict=True))


NUM_WORDS = {
    "en": _counts("one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                  "fifteen sixteen seventeen eighteen nineteen twenty",
                  "twenty four|twenty five|thirty|thirty six|forty eight|fifty|one hundred"),
    "hi_roman": _counts("ek do teen chaar paanch chhe saat aath nau das gyarah barah terah chaudah pandrah "
                        "solah satrah atharah unnees bees", "chaubees|pachchees|tees|chhattees|adtaalees|pachaas|sau"),
    "hi_native": _counts("एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस",
                         "चौबीस|पच्चीस|तीस|छत्तीस|अड़तालीस|पचास|सौ"),
    "kn_roman": _counts("ondu eradu mooru naalku aidu aaru elu entu ombattu hattu hannondu hanneradu "
                        "hadimooru hadinaalku hadinaidu hadinaaru hadinelu hadinentu hattombattu ippattu",
                        "ippatnaalku|ippattaidu|moovattu|moovattaaru|nalavattentu|aivattu|nooru"),
    "kn_native": _counts("ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಹತ್ತು ಹನ್ನೊಂದು ಹನ್ನೆರಡು ಹದಿಮೂರು ಹದಿನಾಲ್ಕು "
                         "ಹದಿನೈದು ಹದಿನಾರು ಹದಿನೇಳು ಹದಿನೆಂಟು ಹತ್ತೊಂಬತ್ತು ಇಪ್ಪತ್ತು",
                         "ಇಪ್ಪತ್ತನಾಲ್ಕು|ಇಪ್ಪತ್ತೈದು|ಮೂವತ್ತು|ಮೂವತ್ತಾರು|ನಲವತ್ತೆಂಟು|ಐವತ್ತು|ನೂರು"),
    "ta_roman": _counts("oru rendu moonu naalu anju aaru ezhu ettu onbadhu pathu pathinonnu pannendu "
                        "pathimoonu pathinaalu pathinanju pathinaaru pathinezhu pathinettu pathonbadhu irubadhu",
                        "irubathi naalu|irubathi anju|muppadhu|muppathi aaru|naarpathi ettu|ambadhu|nooru"),
    "ta_native": _counts("ஒரு இரண்டு மூன்று நான்கு ஐந்து ஆறு ஏழு எட்டு ஒன்பது பத்து பதினொன்று பன்னிரண்டு பதின்மூன்று "
                         "பதினான்கு பதினைந்து பதினாறு பதினேழு பதினெட்டு பத்தொன்பது இருபது",
                         "இருபத்தி நான்கு|இருபத்தி ஐந்து|முப்பது|முப்பத்தி ஆறு|நாற்பத்தி எட்டு|ஐம்பது|நூறு"),
}
NUM_WORDS["mixed"] = NUM_WORDS["hi_roman"]

# Each successive entry is another quarter, from 0.25 through 2.75.
_QUARTERS = {
    "en": "a quarter|half|three quarters|one|one and a quarter|one and a half|one and three quarters|two|"
          "two and a quarter|two and a half|two and three quarters",
    "hi_roman": "paav|aadha|paune ek|ek|sawa|dedh|paune do|do|sawa do|dhai|paune teen",
    "hi_native": "पाव|आधा|पौने एक|एक|सवा|डेढ़|पौने दो|दो|सवा दो|ढाई|पौने तीन",
    "kn_roman": "kaalu|ardha|mukkaalu|ondu|ondukaalu|onduvare|ondumukkaalu|eradu|eradukaalu|eraduvare|eradumukkaalu",
    "kn_native": "ಕಾಲು|ಅರ್ಧ|ಮುಕ್ಕಾಲು|ಒಂದು|ಒಂದೂಕಾಲು|ಒಂದೂವರೆ|ಒಂದೂಮುಕ್ಕಾಲು|ಎರಡು|ಎರಡೂಕಾಲು|ಎರಡೂವರೆ|ಎರಡೂಮುಕ್ಕಾಲು",
    "ta_roman": "kaal|arai|mukkaal|oru|onnekaal|onnarai|onnemukkaal|rendu|rendekaal|rendarai|rendemukkaal",
    "ta_native": "கால்|அரை|முக்கால்|ஒரு|ஒன்றேகால்|ஒன்றரை|ஒன்றேமுக்கால்|இரண்டு|இரண்டேகால்|இரண்டரை|இரண்டேமுக்கால்",
}
_QUARTERS["mixed"] = _QUARTERS["hi_roman"]
_ZEROS = {"hi_native": "०", "kn_native": "೦", "ta_native": "௦"}


def _forms(lang):
    forms = {n: [word] for n, word in NUM_WORDS[lang].items()}
    for i, word in enumerate(_QUARTERS[lang].split("|"), 1):
        if i % 4:
            forms[i / 4] = [word]
    if lang in ("hi_roman", "hi_native", "mixed"):
        native = lang == "hi_native"
        for n, word in NUM_WORDS[lang].items():
            if n >= 3:
                forms[n + .25] = [("सवा " if native else "sawa ") + word]
                forms[n - .25] = [("पौने " if native else "paune ") + word]
                forms[n + .5] = [("साढ़े " if native else "saadhe ") + word]
        forms[.75].append("तीन पाव" if native else "teen paav")
    if lang == "mixed":
        for n, words in _forms("en").items():
            forms.setdefault(n, []).extend(words)
    return forms


_WORDS = {lang: _forms(lang) for lang in NUM_WORDS}
HALF_WORDS = {lang: {n: w for n, w in words.items() if n % 1} for lang, words in _WORDS.items()}
_HINTS = {lang: {word: n for n, variants in nums.items() for word in variants}
          for lang, nums in _WORDS.items()}
for _tag in ("hi_native", "hi_roman", "mixed"):
    _HINTS[_tag]["आधी" if _tag == "hi_native" else "aadhi"] = .5
    for _n in range(1, 6):
        _word = NUM_WORDS[_tag][_n]
        _HINTS[_tag][f"{_word}-{_word}"] = _HINTS[_tag][f"{_word} {_word}"] = _n
