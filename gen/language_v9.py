"""Order frames for the v9 contrasts. Keep the historical training pools unchanged."""
from typing import NamedTuple


class Frames(NamedTuple):
    order: str
    join: str
    repeat: str
    add: tuple
    total: tuple
    picks: tuple  # first, second, last, numbered option


FRAMES = {
    "en": Frames("send {}", "and", "repeat my last order",
        ("add {m} more of {p}", "also add {m} of {p}", "{p} {m} extra", "another {m} of {p}"),
        ("{p} total {m}", "change {p} to {m}", "{p} make it {m}", "{p} not {old} but {m}"),
        ("first", "second", "last", "option {}")),
    "mixed": Frames("{} send karo", "and", "last order repeat karna",
        ("{p} extra {m} add karo", "{m} {p} bhi daalo", "{p} extra {m}", "another {m} {p} bhejo"),
        ("{p} total {m} rakho", "change {p} to {m}", "{p} final {m} karo", "{p} {old} nahi {m} karo"),
        ("pehla wala", "second wala", "last wala", "option {} lo")),
    "hi_roman": Frames("{} bhej dena", "phir", "pichhla order phir bhejo",
        ("{p} aur {m} jodo", "{m} {p} bhi daal dena", "{p} {m} extra", "{p} mein {m} aur daalo"),
        ("{p} kul {m} rakho", "{p} badal ke {m} karo", "{p} ab {m} kar do", "{p} {old} nahi {m} rakho"),
        ("pehla", "doosra", "aakhri", "vikalp {}")),
    "hi_native": Frames("{} भेज देना", "फिर", "पिछला ऑर्डर फिर भेजो",
        ("{p} और {m} जोड़ो", "{m} {p} भी डाल देना", "{p} {m} और", "{p} में {m} और डालो"),
        ("{p} कुल {m} रखो", "{p} बदल के {m} करो", "{p} अब {m} कर दो", "{p} {old} नहीं {m} रखो"),
        ("पहला", "दूसरा", "आखिरी", "विकल्प {}")),
    "kn_roman": Frames("{} kalisi", "amele", "hindina order matte kalisi",
        ("{p} innu {m} haaki", "{m} {p} kooda kalisi", "{p} extra {m} serisi", "{p} ge {m} hecchu haaki"),
        ("{p} ottu {m} maadi", "{p} badalisi {m} maadi", "{p} ella seri {m} saaku", "{p} {old} alla {m} haaki"),
        ("modalddu", "eradaneyadu", "koneya", "aayke {}")),
    "kn_native": Frames("{} ಕಳಿಸಿ", "ಆಮೇಲೆ", "ಹಿಂದಿನ ಆರ್ಡರ್ ಮತ್ತೆ ಕಳಿಸಿ",
        ("{p} ಇನ್ನೂ {m} ಹಾಕಿ", "{m} {p} ಕೂಡ ಕಳಿಸಿ", "{p} ಹೆಚ್ಚಿಗೆ {m} ಸೇರಿಸಿ", "{p} ಗೆ {m} ಹೆಚ್ಚು ಹಾಕಿ"),
        ("{p} ಒಟ್ಟು {m} ಮಾಡಿ", "{p} ಬದಲಿಸಿ {m} ಮಾಡಿ", "{p} ಎಲ್ಲಾ ಸೇರಿ {m} ಸಾಕು", "{p} {old} ಅಲ್ಲ {m} ಹಾಕಿ"),
        ("ಮೊದಲನೆಯದು", "ಎರಡನೆಯದು", "ಕೊನೆಯದು", "ಆಯ್ಕೆ {}")),
    "ta_roman": Frames("{} anuppunga", "apram", "pona order thirumba podunga",
        ("{p} innum {m} podunga", "{m} {p} kooda anuppunga", "{p} extra {m} serunga", "{p} ku {m} adhigama podunga"),
        ("{p} motham {m} podunga", "{p} maathi {m} podunga", "{p} ellam sethu {m} podhum", "{p} {old} illa {m} podunga"),
        ("mudhal", "rendaavadhu", "kadaisi", "therivu {}")),
    "ta_native": Frames("{} அனுப்புங்க", "அப்புறம்", "போன ஆர்டர் திரும்ப போடுங்க",
        ("{p} இன்னும் {m} போடுங்க", "{m} {p} கூட அனுப்புங்க", "{p} கூடுதலா {m} சேருங்க", "{p} க்கு {m} அதிகமா போடுங்க"),
        ("{p} மொத்தம் {m} போடுங்க", "{p} மாத்தி {m} போடுங்க", "{p} எல்லாம் சேர்த்து {m} போதும்", "{p} {old} இல்ல {m} போடுங்க"),
        ("முதல்", "இரண்டாவது", "கடைசி", "தேர்வு {}")),
    "mr_roman": Frames("{} pathva", "aani", "magcha order punha pathva",
        ("{p} ajun {m} taka", "{m} {p} pan pathva", "{p} extra {m} joda", "{p} aankhi {m} taka"),
        ("{p} ekun {m} kara", "{p} badlun {m} liha", "{p} ata {m} kara", "{p} {old} nahi {m} liha"),
        ("pahila", "dusara", "shevatcha", "paryay {}")),
    "mr_native": Frames("{} पाठवा", "आणि", "मागचा ऑर्डर पुन्हा पाठवा",
        ("{p} अजून {m} टाका", "{m} {p} पण पाठवा", "{p} जास्तीचे {m} जोडा", "{p} आणखी {m} टाका"),
        ("{p} एकूण {m} करा", "{p} बदलून {m} लिहा", "{p} आता {m} करा", "{p} {old} नाही {m} लिहा"),
        ("पहिला", "दुसरा", "शेवटचा", "पर्याय {}")),
    "te_roman": Frames("{} pampandi", "tarvaata", "gata order malli pampandi",
        ("{p} inka {m} veyyandi", "{m} {p} kuda pampandi", "{p} extra {m} kalapandi", "{p} inko {m} veyyandi"),
        ("{p} mottam {m} cheyyandi", "{p} maarchi {m} cheyyandi", "{p} kalipi {m} chaalu", "{p} {old} kaadu {m} veyyandi"),
        ("modatidi", "rendodi", "chivari", "option {}")),
    "te_native": Frames("{} పంపండి", "తర్వాత", "గత ఆర్డర్ మళ్లీ పంపండి",
        ("{p} ఇంకా {m} వేయండి", "{m} {p} కూడా పంపండి", "{p} అదనంగా {m} కలపండి", "{p} ఇంకో {m} వేయండి"),
        ("{p} మొత్తం {m} చేయండి", "{p} మార్చి {m} చేయండి", "{p} కలిపి {m} చాలు", "{p} {old} కాదు {m} వేయండి"),
        ("మొదటిది", "రెండోది", "చివరి", "ఎంపిక {}")),
}

# Tie, absence, quantity, unit, conversion.
QUESTIONS = {
    "mr_roman": ("Konti havi, {}?", "{} nahi, dusra brand chalel ka?", "{} kiti have?",
                 "{} kontya unit madhe?", "{} kiti nag have?"),
    "mr_native": ("कोणती हवी, {}?", "{} नाही, दुसरा ब्रँड चालेल का?", "{} किती हवे?",
                  "{} कोणत्या युनिटमध्ये?", "{} किती नग हवे?"),
    "te_roman": ("Edi kaavali, {}?", "{} ledu, vere brand kaavala?", "{} enni kaavali?",
                 "{} ye unit lo?", "{} enni pieces kaavali?"),
    "te_native": ("ఏది కావాలి, {}?", "{} లేదు, వేరే బ్రాండ్ కావాలా?", "{} ఎన్ని కావాలి?",
                  "{} ఏ యూనిట్‌లో?", "{} ఎన్ని పీసులు కావాలి?"),
}
