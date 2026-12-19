"""Whole quantities and longest-match scanning. All scripts can mix in one order."""
import math
import re
import unicodedata

from .numerals_v1 import _HINTS, NUM_WORDS as LEGACY


def tokens(text):
    text = text.translate(str.maketrans({"¼": " 1/4", "½": " 1/2", "¾": " 3/4", "⁄": "/"}))
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<!\d)[./]|[./](?!\d)", " ", text)
    return tuple("".join(c if c.isalnum() or c in "./" or unicodedata.category(c).startswith("M")
                         else " " for c in text).split())


# Hindi and Marathi decades have irregular stems. Keep the tables indexed by value.
def series(words):
    return dict(zip(range(101), words.split(), strict=True))


NUM_WORDS = {
    "hi_native": series("""
शून्य एक दो तीन चार पाँच छह सात आठ नौ
दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस
बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस
तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस
चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास
पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ
साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर
सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्नासी
अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी
नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे सौ"""),
    "hi_roman": series("""
shunya ek do teen chaar paanch chhe saat aath nau
das gyarah barah terah chaudah pandrah solah satrah atharah unnees
bees ikkees baees teis chaubees pachchees chhabbees sattais atthais untees
tees iktees battees taintees chauntees paintees chhattees saintees adtees untaalees
chaalees iktaalees bayaalees taintaalees chavaalees paintaalees chhiyaalees saintaalees adtaalees unchaas
pachaas ikyavan bavan tirpan chauvan pachpan chhappan sattavan atthavan unsath
saath iksath baasath tirsath chaunsath painsath chhiyasath sadsath adsath unhattar
sattar ikhattar bahattar tihattar chauhattar pachhattar chhihattar satahattar athahattar unnaasi
assi ikyaasi bayaasi tiraasi chauraasi pachaasi chhiyaasi sattaasi atthaasi navaasi
nabbe ikyaanve baanve tiraanve chauraanve pachaanve chhiyaanve sattaanve atthaanve ninyaanve sau"""),
    "mr_native": series("""
शून्य एक दोन तीन चार पाच सहा सात आठ नऊ
दहा अकरा बारा तेरा चौदा पंधरा सोळा सतरा अठरा एकोणीस
वीस एकवीस बावीस तेवीस चोवीस पंचवीस सव्वीस सत्तावीस अठ्ठावीस एकोणतीस
तीस एकतीस बत्तीस तेहतीस चौतीस पस्तीस छत्तीस सदतीस अडतीस एकोणचाळीस
चाळीस एक्केचाळीस बेचाळीस त्रेचाळीस चव्वेचाळीस पंचेचाळीस सेहेचाळीस सत्तेचाळीस अठ्ठेचाळीस एकोणपन्नास
पन्नास एकावन्न बावन्न त्रेपन्न चौपन्न पंचावन्न छप्पन्न सत्तावन्न अठ्ठावन्न एकोणसाठ
साठ एकसष्ट बासष्ट त्रेसष्ट चौसष्ट पासष्ट सहासष्ट सदुसष्ट अडुसष्ट एकोणसत्तर
सत्तर एकाहत्तर बहात्तर त्र्याहत्तर चौऱ्याहत्तर पंच्याहत्तर शहात्तर सत्त्याहत्तर अठ्ठ्याहत्तर एकोणऐंशी
ऐंशी एक्याऐंशी ब्याऐंशी त्र्याऐंशी चौऱ्याऐंशी पंच्याऐंशी शहाऐंशी सत्त्याऐंशी अठ्ठ्याऐंशी एकोणनव्वद
नव्वद एक्याण्णव ब्याण्णव त्र्याण्णव चौऱ्याण्णव पंच्याण्णव शहाण्णव सत्त्याण्णव अठ्ठ्याण्णव नव्याण्णव शंभर"""),
    "mr_roman": series("""
shunya ek don teen chaar paach saha saat aath nau
daha akra baara tera chauda pandhra sola satra athra ekonis
vees ekvees bavees tevees chovees panchvees savvees sattavees atthavees ekontees
tees ektees battees tehtees chautees pastees chhattees sadtees adtees ekonchalis
chalis ekkechalis bechalis trechalis chavvechalis panchechalis sehechalis sattechalis atthechalis ekonpannas
pannas ekavanna bavanna trepanna chaupanna panchavanna chhappanna sattavanna atthavanna ekonsath
saath eksasht basasht tresasht chausasht pasasht sahasasht sadusasht adusasht ekonsattar
sattar ekahattar bahattar tryahattar chauryahattar panchyahattar shahattar sattyahattar atthyahattar ekonaishi
aishi ekyaaishi byaaishi tryaaishi chauryaaishi panchyaaishi shahaaishi sattyaaishi atthyaaishi ekonnavvad
navvad ekyannav byannav tryannav chauryannav panchyannav shahannav sattyannav atthyannav navyannav shambhar"""),
}

# Extend regular tens using the connecting stem and the bound form of each digit.
EXTRA = {}


def decades(lang, zero, tens, stems, ends, small=None):
    table = NUM_WORDS[lang] = {0: zero}
    if small:
        table.update(enumerate(small.split(), 1))
    else:
        table.update({i: LEGACY[lang][i] for i in range(1, 20)})
    table.update(zip(range(20, 101, 10), tens.split(), strict=True))
    table[100] = table[100].replace("_", " ")
    for i, stem in enumerate(stems.split(), 2):
        for j, end in enumerate(ends.split(), 1):
            n = i * 10 + j
            table[n] = (stem + end).replace("_", " ")
            EXTRA[table[n].replace(" ", "")] = n
            EXTRA[table[i * 10] + " " + table[j]] = n


decades("en", "zero", "twenty thirty forty fifty sixty seventy eighty ninety one_hundred",
        "twenty_ thirty_ forty_ fifty_ sixty_ seventy_ eighty_ ninety_", "one two three four five six seven eight nine")
decades("kn_roman", "sonne", "ippattu moovattu nalavattu aivattu aravattu eppattu embattu tombattu nooru",
        "ippatt moovatt nalavatt aivatt aravatt eppatt embatt tombatt",
        "ondu eradu mooru naalku aidu aaru elu entu ombattu")
decades("kn_native", "ಸೊನ್ನೆ", "ಇಪ್ಪತ್ತು ಮೂವತ್ತು ನಲವತ್ತು ಐವತ್ತು ಅರವತ್ತು ಎಪ್ಪತ್ತು ಎಂಬತ್ತು ತೊಂಬತ್ತು ನೂರು",
        "ಇಪ್ಪತ್ತ ಮೂವತ್ತ ನಲವತ್ತ ಐವತ್ತ ಅರವತ್ತ ಎಪ್ಪತ್ತ ಎಂಬತ್ತ ತೊಂಬತ್ತ",
        "ೊಂದು ೆರಡು ಮೂರು ನಾಲ್ಕು ೈದು ಾರು ೇಳು ೆಂಟು ೊಂಬತ್ತು")
decades("ta_roman", "poojyam", "irubadhu muppadhu naarpadhu aimbadhu arubadhu ezhubadhu enbadhu thonnooru nooru",
        "irubathi_ muppathi_ naarpathi_ aimbathi_ arubathi_ ezhubathi_ enbathi_ thonnootri_",
        "onnu rendu moonu naalu anju aaru ezhu ettu onbadhu")
decades("ta_native", "பூஜ்ஜியம்", "இருபது முப்பது நாற்பது ஐம்பது அறுபது எழுபது எண்பது தொண்ணூறு நூறு",
        "இருபத்த முப்பத்த நாற்பத்த ஐம்பத்த அறுபத்த எழுபத்த எண்பத்த தொண்ணூற்ற",
        "ொன்று ிரண்டு ுமூன்று ுநான்கு ைந்து ாறு ேழு ெட்டு ொன்பது")
decades("te_native", "సున్నా", "ఇరవై ముప్పై నలభై యాభై అరవై డెబ్బై ఎనభై తొంభై వంద",
        "ఇరవై_ ముప్పై_ నలభై_ యాభై_ అరవై_ డెబ్బై_ ఎనభై_ తొంభై_",
        "ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది",
        "ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు పన్నెండు పదమూడు పద్నాలుగు పదిహేను పదహారు పదిహేడు పద్దెనిమిది పంతొమ్మిది")
decades("te_roman", "sunna", "iravai muppai nalabhai yaabhai aravai debbai enabhai tombhai vanda",
        "iravai_ muppai_ nalabhai_ yaabhai_ aravai_ debbai_ enabhai_ tombhai_",
        "okati rendu moodu naalugu aidu aaru edu enimidi tommidi",
        "okati rendu moodu naalugu aidu aaru edu enimidi tommidi padi padakondu pannendu padamoodu padnaalugu padihenu padahaaru padihedu paddenimidi pantommidi")

# Also accept formal Tamil Roman spellings and the spoken Kannada stem.
for i, stem in enumerate("irupath muppath naarpath aimpath arupath ezhupath enpath thonnootr".split(), 2):
    for j, end in enumerate("ondru irandu moondru naangu aindhu aaru ezhu ettu onbadhu".split(), 1):
        for spelling in (stem, stem.replace("p", "b")):
            for link in ("i ", "u ", "thi "):
                for digit in (end, NUM_WORDS["ta_roman"][j], end.replace("dh", "th")):
                    EXTRA[spelling + link + digit] = i * 10 + j
                    EXTRA[spelling + link.strip() + digit] = i * 10 + j
for i, stem in enumerate("ಇಪ್ಪತ್ತ ಮೂವತ್ತ ನಲವತ್ತ ಐವತ್ತ ಅರವತ್ತ ಎಪ್ಪತ್ತ ಎಂಬತ್ತ ತೊಂಬತ್ತ".split(), 2):
    for j in (3, 4):
        EXTRA[stem + "ು" + NUM_WORDS["kn_native"][j]] = i * 10 + j
for i, stem in enumerate("இருபத்த முப்பத்த நாற்பத்த ஐம்பத்த அறுபத்த எழுபத்த எண்பத்த தொண்ணூற்ற".split(), 2):
    for j, end in enumerate("ஒன்று இரண்டு மூன்று நான்கு ஐந்து ஆறு ஏழு எட்டு ஒன்பது".split(), 1):
        for link in ("ி ", "ு "):
            EXTRA[stem + link + end] = i * 10 + j

ALIASES = {
    0: "pujya poojya poojiyam shunyam sunya shoonya soonya ಸೊನ್ನೆ ಶೂನ್ಯ பூச்சியம் శూన్యం",
    1: "ondru onnu ondhu ஒன்று ஒன்னு oka ఒక okka ఒక్క",
    2: "irandu ரெண்டு doh yeradu", 3: "moondru mundru மூணு muru mooru", 4: "char naanku நாலு nalugu nalku",
    5: "panch pach aidhu aindhu ainthu அஞ்சு पांच", 6: "che chhah छः aru", 7: "eluu yelu yezhu yedu",
    8: "ath yentu", 9: "onbathu nav", 10: "patthu hattuu", 11: "gyaarah akara",
    12: "baarah bara pannirandu", 15: "pandhara पन्द्रह", 16: "pathinaaru", 19: "unnis",
    20: "bis irupathu irubathu iravayi", 21: "ikkis", 22: "bais", 23: "teyis", 25: "pachis",
    30: "tis muppathu", 40: "chalees", 50: "pachas aimpadhu", 60: "sath", 100: "hundred shambar నూరు",
    .25: "quarter fourth paavu పావు pao pav पाऊ पाव kaalu kaal",
    .5: "adha adhi aadhi ardham ardha ardhaa sagam సగం అర అర్ధం अर्धा अर्धी अर्धे आधी आधे haaf",
    .75: "pauna paune paun पौन पौना पाऊण paavuna muppavu ముప్పావు mukkal",
    1.25: "sava savva सव्वा okatimpavu okatipaavu ఒకటింపావు ఒకటిపావు",
    1.5: "deedh derh dedh deed दीड डेढ okatinnara okatinnar ఒకటిన్నర ondoovare",
    1.75: "okatimuppavu ఒకటిముప్పావు",
    2.5: "adhai adhaii adich adeech अढाई अढ़ाई రెండున్నర अडीच rendunnara irandarai",
}
PREFIX = {w: delta for delta, words in (
    (.25, "sawa sava savva सवा सव्वा"),
    (.5, "saade sade saadhe sadhe sadey साढ़े साढे साडे"),
    (-.25, "paune paunay pauna pone pauney पावणे पावने पौने पौना pavne paavne")
) for w in words.split()}

VALUES = {tokens(k): v for k, v in EXTRA.items()}
for table in NUM_WORDS.values():
    for n, word in table.items():
        VALUES[tokens(word)] = n
        if word.isascii():
            VALUES[tokens(word.replace("aa", "a").replace("oo", "u").replace("ee", "i"))] = n
for table in _HINTS.values():
    VALUES.update({tokens(k): v for k, v in table.items()})
for value, synonyms in ALIASES.items():
    VALUES.update({tokens(w): value for w in synonyms.split()})
for word in ("ek sau", "एक सौ", "एक शंभर", "one hundred", "oka vanda", "ఒక వంద"):
    VALUES[tokens(word)] = 100
for word in ("one half", "a half", "one quarter", "three quarter", "three fourths", "teen pav", "तीन पाव"):
    VALUES[tokens(word)] = .75 if word.startswith(("three", "teen", "तीन")) else .5 if "half" in word else .25

# Spoken compounds including forms written as a single word.
for lang, endings in (("kn_roman", ("ukaalu", "uvare", "umukkaalu")),
                      ("kn_native", ("ೂಕಾಲು", "ೂವರೆ", "ೂಮುಕ್ಕಾಲು")),
                      ("ta_roman", ("ekaal", "arai", "emukkaal")),
                      ("ta_native", ("ேகால்", "ரை", "ேமுக்கால்")),
                      ("te_roman", ("umpaavu", "unnara", "ummuppaavu")),
                      ("te_native", ("ుంపావు", "ున్నర", "ుమ్ముప్పావు"))):
    for n in range(1, 11):
        base = NUM_WORDS[lang][n]
        if lang.startswith("ta") and n == 1:
            base = "ஒன்று" if lang.endswith("native") else "onnu"
        if lang.startswith("te") and n == 1:
            continue
        if not base.endswith(("u", "ು", "ு", "ు")):
            continue
        for i, ending in enumerate(endings, 1):
            VALUES[tokens(base[:-1] + ending)] = n + i / 4
            if lang == "kn_roman":
                VALUES[tokens(base[:-1] + "oo" + ending[1:])] = n + i / 4

for word, value in list(VALUES.items()):
    if len(word) == 1 and value in range(1, 101):
        for prefix, delta in PREFIX.items():
            if prefix.isascii() == word[0].isascii() and word[0] in (
                    NUM_WORDS["hi_roman"][value], NUM_WORDS["hi_native"][value],
                    NUM_WORDS["mr_roman"][value], NUM_WORDS["mr_native"][value]):
                VALUES[(prefix + word[0],)] = value + delta

MAX_WIDTH = max(map(len, VALUES))


def _simple(words, start):
    if start >= len(words):
        return None
    word = words[start]
    if re.fullmatch(r"\d+(?:\.\d+)?", word):
        number = float(word)
        if math.isfinite(number):
            return number, start + 1
    if re.fullmatch(r"\d/\d", word):
        num, den = map(int, word.split("/"))
        if den in (2, 4) and 0 < num < den:
            return num / den, start + 1
    for size in range(min(MAX_WIDTH, len(words) - start), 0, -1):
        value = VALUES.get(words[start:start+size])
        if value is not None:
            return value, start + size
    return None


def match_number(words, start=0):
    """Return (value, exclusive end) at a token boundary, or None."""
    if start >= len(words):
        return None
    if words[start] in PREFIX:
        right = _simple(words, start + 1)
        if right and right[0] >= 1 and right[0] % 1 == 0:
            return right[0] + PREFIX[words[start]], right[1]
    left = _simple(words, start)
    if left and left[0] % 1 == 0 and left[1] < len(words):
        end = left[1]
        join = words[end] == "and"
        right = _simple(words, end + int(join))
        if right and 0 < right[0] < 1 and (join or "/" in words[end]):
            return left[0] + right[0], right[1]
    return left


def parse_number(text):
    """Parse a single nonnegative amount. Reject ranges, signs and trailing words."""
    text = text.strip()
    if (not text or re.search(r"^[-.]|[.-]$|\d\s*-\s*\d|(?<!\d)[./⁄]|[./⁄](?!\d)", text)
            or any(not (c.isalnum() or c.isspace() or c in "./⁄-" or unicodedata.category(c).startswith("M"))
                   for c in text)):

        return None
    words = tokens(text)
    result = match_number(words)
    return result[0] if result and result[1] == len(words) else None
