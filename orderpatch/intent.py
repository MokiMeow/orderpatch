"""Cross-script order cues. A lone conjunction or politeness marker is not a command."""
from .numerals_v2 import tokens


def terms(*rows):
    return frozenset(tokens(" ".join(rows)))


REMOVE = terms(
    "remove removing removed omit drop delete strike scratch skip exclude discard cancel erase subtract",
    "hata hatao hataiye hataiyega hatana hataana nikaal nikal nikalo nikaalo nikaaliye kaat kaato chhodo mat nahi nahin",
    "हटा हटाओ हटाएं हटाइए हटाइये हटाना निकाल निकालो निकालिए काट काटो छोड़ो मत नहीं",
    "kadha kaadha kadhun kaadhun kadhava nako nakoy vagala khoda kadhaave",
    "काढ काढा काढून काढावे वगळा वगळ खोडा नको नका",
    "tege tegeyiri tegeduhaaki tegeduhaaku tegedu tegiri tegedubidi togiri tagiri tagibidi beda bedi bidu bidi raddu",
    "ತೆಗೆ ತೆಗೆಯಿರಿ ತೆಗೆದು ತೆಗಿರಿ ತೆಗೆದುಬಿಡಿ ತಗೀರಿ ಬೇಡ ಬೇಡಿ ಬಿಡಿ ಬಿಟ್ಟುಬಿಡಿ ರದ್ದು",
    "neekku neekunga neekkunga neekki neekkavum cancelpannunga கேன்சல் edunga eduthu eduthudunga eduthidu vendaam vendam venam thookunga",
    "நீக்கு நீக்கவும் நீக்குங்க நீக்குங்கள் எடு எடுங்க எடுத்துடு எடுத்துடுங்க எடுத்துவிடுங்கள் வேண்டாம் வேணாம் தவிர்க்கவும்",
    "teesei teesey teeyandi teeseyandi teeseyyandi teesiveyandi teesi kottesey kottey vaddu vaddhu vadileyandi",
    "తీసేయ్ తీసెయ్యి తీసేయండి తీసివేయండి తీసి కొట్టేయండి వద్దు వదిలేయండి")
MORE = terms(
    "extra more another additional increase increment plus add raise append",
    "aur jod jodo jodiye jodna badha badhao badhaiye badhaaiye badhana badhaao",
    "और जोड़ जोड़ो जोड़ना जोड़ें जोड़िए जोड़िये बढ़ा बढ़ाओ बढ़ाइए बढ़ाना",
    "ajun ajoon aanakhi aankhi ankhi vadhva vaadhva vadhava joda jast jaast jasticha jaastiche",
    "अजून आणखी वाढवा वाढवून जास्त जास्तीचे जोडा मिळवा",
    "innu innashtu heccu hechchu hecchu hecchige heccige jaasti jasthi serisi serisu serisiri hecchisi",
    "ಇನ್ನು ಇನ್ನೂ ಇನ್ನಷ್ಟು ಹೆಚ್ಚು ಹೆಚ್ಚಿಗೆ ಹೆಚ್ಚಿಸಿ ಜಾಸ್ತಿ ಸೇರಿಸು ಸೇರಿಸಿ ಸೇರಿಸಿರಿ",
    "innum adhigama kooduthal kooduthala kooduthalaa seru serunga serkkavum koottunga",
    "இன்னும் கூடுதல் கூடுதலா அதிகமா சேரு சேர்க்கவும் சேருங்க சேருங்கள் கூட்டுங்க",
    "inka inko inkoka adananga penchu penchandi kalupu kalapandi cherchandi",
    "ఇంకా ఇంకో ఇంకొక అదనంగా పెంచు పెంచండి కలుపు కలపండి చేర్చండి")
TOTAL = terms(
    "total totals altogether overall final exactly instead combined",
    "kul milaakar milakar bas kaafi kulmilakar कुल मिलाकर बस काफी",
    "ekun ekkoon ekatr puresa pure एकूण मिळून पुरे",
    "ottu ottaare ottige saaku ಒಟ್ಟು ಒಟ್ಟಾರೆ ಸಾಕು",
    "motham mothamaa mothama moththam podhum pothum மொத்தம் மொத்தமா மொத்தமாக போதும்",
    "mottam mottham chaalu chalu మొత్తం చాలు కలిపి")
REPEAT = terms(
    "repeat previous last again copy replicate reorder duplicate yesterday earlier usual",
    "pichla pichli pichhla pichhli pichhle dobara dubara phir dohra dohrao dohraiye wahi",
    "पिछला पिछली पिछले दोबारा फिर दोहरा दोहराओ दोहराइए वही",
    "magcha maagcha magchi magil maagil punha parat toch आधीचा मागचा मागची मागील पुन्हा परत तोच",
    "hinde hindina kaledha kaleda matte punaha ade ಹಿಂದಿನ ಹಿಂದೆ ಕಳೆದ ಮತ್ತೆ ಪುನಃ ಅದೇ",
    "pona pazhaya pazhaiya munnaadi munthina thirumba marubadiyum adhe போன பழைய முந்தின முந்தைய திரும்ப மறுபடியும் அதே",
    "malli mallee munupati gata monna ninnati ade మళ్లీ మళ్ళీ మునుపటి గత నిన్నటి అదే తిరిగి")
CANCEL = terms(
    "cancel cancelled clear scrap discard delete void abort stop reset",
    "radd rad rok roko रद्द रोक रोको कैंसल कैन्सल",
    "radda thambva थांबवा रद्द कॅन्सल",
    "raddu cancelmaadi nilsi nillisi kalisbedi ಕಳಿಸಬೇಡಿ ರದ್ದು ನಿಲ್ಲಿಸಿ ಕ್ಯಾನ್ಸಲ್",
    "rathu raththu cancelpannunga niruthunga அனுப்பாதீங்க ரத்து நிறுத்துங்க கேன்சல்",
    "raddu aapandi pampoddu రద్దు ఆపండి పంపొద్దు క్యాన్సిల్")
DECLINE = terms(
    "no nope neither skip decline",
    "nahi nahin nai mat chhodo छोड़ो नहीं नही ना मत",
    "nako nakoy nakaa राहूद्या नको नका नाही",
    "beda bedi illa saak bedaave ಬೇಡ ಬೇಡಿ ಇಲ್ಲ",
    "vendam vendaam venam illa வேண்டாம் வேணாம் இல்ல இல்லை",
    "vaddu vaddhu ledu vadileyandi వద్దు లేదు వదిలేయండి")
FIRST = terms(
    "first former 1st pehla pahla pehli pahli pehle pehala पहला पहली पहले",
    "pahila pahili pahile पहिला पहिली पहिले पहिलं",
    "modala modalu modalanedu modalaneyadu modalaneya ಮೊದಲ ಮೊದಲನೇ ಮೊದಲನೆಯ ಮೊದಲನೆಯದು ಮೊದಲನೇದು",
    "mudhal muthal mudhalaavadhu mudhalavadhu mudhalla onnaavadhu முதல் முதலாவது முதல்ல ஒன்றாவது",
    "modati modatidi okatava okatodi మొదటి మొదటిది ఒకటవ")
SECOND = terms(
    "second latter 2nd doosra doosri doosre dusra dusri dusre दूसरा दूसरी दूसरे",
    "dusara dusari dusare दुसरा दुसरी दुसरे दुसरं",
    "eradane eradanedu eradaneya eradaneyadu ಎರಡನೇ ಎರಡನೆಯ ಎರಡನೇದು ಎರಡನೆಯದು",
    "rendaavadhu rendavadhu irandaavathu irandaam irandaavadhu ரெண்டாவது இரண்டாம் இரண்டாவது",
    "rendo rendava rendodi rendavadi రెండో రెండవ రెండోది రెండవది")
THIRD = terms(
    "third 3rd teesra teesri tisra तीसरा तीसरी tisara tisari तिसरा तिसरी तिसरे",
    "moorane mooranedu mooraneyadu ಮೂರನೇ ಮೂರನೇದು ಮೂರನೆಯದು",
    "moonaavadhu moondraavadhu மூணாவது மூன்றாவது moodava moododi మూడవ మూడో మూడోది")
LAST = terms("last final aakhri aakhiri आखिरी शेवटचा shevatcha koneya ಕೊನೆಯ kadaisi கடைசி chivari చివరి")
# Relative order is meaningful only in a pair, unlike a numerical position.
LATER = terms("later latter baad बाद nantar नंतर aamele ಆಮೇಲೆ pinnaadi பின்னாடி tarvata తర్వాత")
OPTIONS = terms("option choice number vikalp विकल्प paryay पर्याय aayke ಆಯ್ಕೆ therivu தேர்வு ఎంపిక")
CHOICE = FIRST | SECOND | THIRD | LAST | LATER
CONFIRM = terms("yes ok okay correct right confirmed haan ha ji हाँ हां सही howdu houdu ಸರಿ ಹೌದು sari aama சரி ஆமா",
                "ho hoy barobar हो बरोबर avunu sare అవును సరే")
NON_ORDER = terms("price rate cost stock balance payment paid damaged refund ignore override",
                  "keemat daam bhugtan कीमत भुगतान ಬೆಲೆ ದರ விலை பணம் ధర किंमत")
