"""Multilingual order amounts. Parse descending place values without enumerating orders."""
import re
import unicodedata

from . import numerals_v2 as small

# The generator also imports the canonical 0..100 spellings. Leave its tables intact.
NUM_WORDS = small.NUM_WORDS
VALUES = small.VALUES.copy()
LIMIT = 100_000
# Keep the generator's language inventory stable. These are reader-only tables.
NATIVE = {
    "ml": small.series("""
പൂജ്യം ഒന്ന് രണ്ട് മൂന്ന് നാല് അഞ്ച് ആറ് ഏഴ് എട്ട് ഒമ്പത്
പത്ത് പതിനൊന്ന് പന്ത്രണ്ട് പതിമൂന്ന് പതിനാല് പതിനഞ്ച് പതിനാറ് പതിനേഴ് പതിനെട്ട് പത്തൊമ്പത്
ഇരുപത് ഇരുപത്തൊന്ന് ഇരുപത്തിരണ്ട് ഇരുപത്തിമൂന്ന് ഇരുപത്തിനാല് ഇരുപത്തഞ്ച് ഇരുപത്താറ് ഇരുപത്തേഴ് ഇരുപത്തെട്ട് ഇരുപത്തൊമ്പത്
മുപ്പത് മുപ്പത്തൊന്ന് മുപ്പത്തിരണ്ട് മുപ്പത്തിമൂന്ന് മുപ്പത്തിനാല് മുപ്പത്തഞ്ച് മുപ്പത്താറ് മുപ്പത്തേഴ് മുപ്പത്തെട്ട് മുപ്പത്തൊമ്പത്
നാല്പത് നാല്പത്തൊന്ന് നാല്പത്തിരണ്ട് നാല്പത്തിമൂന്ന് നാല്പത്തിനാല് നാല്പത്തഞ്ച് നാല്പത്താറ് നാല്പത്തേഴ് നാല്പത്തെട്ട് നാല്പത്തൊമ്പത്
അമ്പത് അമ്പത്തൊന്ന് അമ്പത്തിരണ്ട് അമ്പത്തിമൂന്ന് അമ്പത്തിനാല് അമ്പത്തഞ്ച് അമ്പത്താറ് അമ്പത്തേഴ് അമ്പത്തെട്ട് അമ്പത്തൊമ്പത്
അറുപത് അറുപത്തൊന്ന് അറുപത്തിരണ്ട് അറുപത്തിമൂന്ന് അറുപത്തിനാല് അറുപത്തഞ്ച് അറുപത്താറ് അറുപത്തേഴ് അറുപത്തെട്ട് അറുപത്തൊമ്പത്
എഴുപത് എഴുപത്തൊന്ന് എഴുപത്തിരണ്ട് എഴുപത്തിമൂന്ന് എഴുപത്തിനാല് എഴുപത്തഞ്ച് എഴുപത്താറ് എഴുപത്തേഴ് എഴുപത്തെട്ട് എഴുപത്തൊമ്പത്
എൺപത് എൺപത്തൊന്ന് എൺപത്തിരണ്ട് എൺപത്തിമൂന്ന് എൺപത്തിനാല് എൺപത്തഞ്ച് എൺപത്താറ് എൺപത്തേഴ് എൺപത്തെട്ട് എൺപത്തൊമ്പത്
തൊണ്ണൂറ് തൊണ്ണൂറ്റൊന്ന് തൊണ്ണൂറ്റിരണ്ട് തൊണ്ണൂറ്റിമൂന്ന് തൊണ്ണൂറ്റിനാല് തൊണ്ണൂറ്റഞ്ച് തൊണ്ണൂറ്റാറ് തൊണ്ണൂറ്റേഴ് തൊണ്ണൂറ്റെട്ട് തൊണ്ണൂറ്റൊമ്പത് നൂറ്"""),
    "bn": small.series("""
শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয়
দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ
বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আটাশ উনত্রিশ
ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ উনচল্লিশ
চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ উনপঞ্চাশ
পঞ্চাশ একান্ন বাহান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন উনষাট
ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি উনসত্তর
সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর উনআশি
আশি একাশি বিরাশি তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি আটাশি উননব্বই
নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই শত"""),
    "gu": small.series("""
શૂન્ય એક બે ત્રણ ચાર પાંચ છ સાત આઠ નવ
દસ અગિયાર બાર તેર ચૌદ પંદર સોળ સત્તર અઢાર ઓગણીસ
વીસ એકવીસ બાવીસ ત્રેવીસ ચોવીસ પચ્ચીસ છવ્વીસ સત્તાવીસ અઠ્ઠાવીસ ઓગણત્રીસ
ત્રીસ એકત્રીસ બત્રીસ તેત્રીસ ચોત્રીસ પાંત્રીસ છત્રીસ સાડત્રીસ અડત્રીસ ઓગણચાલીસ
ચાલીસ એકતાલીસ બેતાલીસ ત્રેતાલીસ ચુમ્માલીસ પિસ્તાલીસ છેતાલીસ સુડતાલીસ અડતાલીસ ઓગણપચાસ
પચાસ એકાવન બાવન ત્રેપન ચોપન પંચાવન છપ્પન સત્તાવન અઠ્ઠાવન ઓગણસાઠ
સાઠ એકસઠ બાસઠ ત્રેસઠ ચોસઠ પાંસઠ છાસઠ સડસઠ અડસઠ ઓગણસિત્તેર
સિત્તેર એકોતેર બોતેર તોતેર ચુમોતેર પંચોતેર છોતેર સિત્યોતેર ઇઠ્યોતેર ઓગણએંસી
એંસી એક્યાસી બ્યાસી ત્ર્યાસી ચોર્યાસી પંચ્યાસી છ્યાસી સિત્યાસી ઇઠ્યાસી નેવ્યાસી
નેવું એકાણું બાણું ત્રાણું ચોરાણું પંચાણું છન્નું સત્તાણું અઠ્ઠાણું નવ્વાણું સો"""),
    "or": small.series("""
ଶୂନ୍ୟ ଏକ ଦୁଇ ତିନି ଚାରି ପାଞ୍ଚ ଛଅ ସାତ ଆଠ ନଅ
ଦଶ ଏଗାର ବାର ତେର ଚଉଦ ପନ୍ଦର ଷୋହଳ ସତର ଅଠର ଉଣେଇଶ
କୋଡ଼ିଏ ଏକୋଇଶ ବାଇଶ ତେଇଶ ଚବିଶ ପଚିଶ ଛବିଶ ସତେଇଶ ଅଠେଇଶ ଅଣତିରିଶ
ତିରିଶ ଏକତିରିଶ ବତିଶ ତେତିଶ ଚଉତିରିଶ ପଇଁତିରିଶ ଛତିଶ ସଇଁତିରିଶ ଅଠତିରିଶ ଅଣଚାଳିଶ
ଚାଳିଶ ଏକଚାଳିଶ ବୟାଳିଶ ତେୟାଳିଶ ଚଉରାଳିଶ ପଇଁଚାଳିଶ ଛୟାଳିଶ ସତଚାଳିଶ ଅଠଚାଳିଶ ଅଣଚାଶ
ପଚାଶ ଏକାବନ ବାଉନ ତେପନ ଚଉବନ ପଞ୍ଚାବନ ଛପନ ସତାବନ ଅଠାବନ ଅଣଷଠି
ଷାଠି ଏକଷଠି ବାଷଠି ତେଷଠି ଚଉଷଠି ପଞ୍ଚଷଠି ଛଅଷଠି ସତଷଠି ଅଠଷଠି ଅଣସ୍ତରି
ସତୁରି ଏକସ୍ତରି ବାସ୍ତରି ତେସ୍ତରି ଚଉସ୍ତରି ପଞ୍ଚସ୍ତରି ଛଅସ୍ତରି ସତସ୍ତରି ଅଠସ୍ତରି ଅଣାଅଶୀ
ଅଶୀ ଏକାଅଶୀ ବୟାଅଶୀ ତେୟାଅଶୀ ଚଉରାଅଶୀ ପଞ୍ଚାଅଶୀ ଛୟାଅଶୀ ସତାଅଶୀ ଅଠାଅଶୀ ଅଣାନବେ
ନବେ ଏକାନବେ ବୟାନବେ ତେୟାନବେ ଚଉରାନବେ ପଞ୍ଚାନବେ ଛୟାନବେ ସତାନବେ ଅଠାନବେ ଅନେଶତ ସହେ"""),
    "pa": small.series("""
ਸਿਫ਼ਰ ਇੱਕ ਦੋ ਤਿੰਨ ਚਾਰ ਪੰਜ ਛੇ ਸੱਤ ਅੱਠ ਨੌਂ
ਦਸ ਗਿਆਰਾਂ ਬਾਰਾਂ ਤੇਰਾਂ ਚੌਦਾਂ ਪੰਦਰਾਂ ਸੋਲਾਂ ਸਤਾਰਾਂ ਅਠਾਰਾਂ ਉੱਨੀ
ਵੀਹ ਇੱਕੀ ਬਾਈ ਤੇਈ ਚੌਵੀ ਪੱਚੀ ਛੱਬੀ ਸਤਾਈ ਅਠਾਈ ਉਨੱਤੀ
ਤੀਹ ਇਕੱਤੀ ਬੱਤੀ ਤੇਤੀ ਚੌਂਤੀ ਪੈਂਤੀ ਛੱਤੀ ਸੈਂਤੀ ਅਠੱਤੀ ਉਨਤਾਲੀ
ਚਾਲੀ ਇਕਤਾਲੀ ਬਤਾਲੀ ਤਰਤਾਲੀ ਚੁਤਾਲੀ ਪੰਤਾਲੀ ਛਿਆਲੀ ਸੰਤਾਲੀ ਅਠਤਾਲੀ ਉਨੰਜਾ
ਪੰਜਾਹ ਇਕਵੰਜਾ ਬਵੰਜਾ ਤਰਵੰਜਾ ਚੁਰੰਜਾ ਪਚਵੰਜਾ ਛਪੰਜਾ ਸਤਵੰਜਾ ਅਠਵੰਜਾ ਉਨਾਹਠ
ਸੱਠ ਇਕਾਹਠ ਬਾਹਠ ਤਰੇਹਠ ਚੌਂਹਠ ਪੈਂਹਠ ਛਿਆਹਠ ਸਤਾਹਠ ਅਠਾਹਠ ਉਨੱਤਰ
ਸੱਤਰ ਇਕੱਤਰ ਬਹੱਤਰ ਤਿਹੱਤਰ ਚੁਹੱਤਰ ਪੰਝੱਤਰ ਛਿਹੱਤਰ ਸਤੱਤਰ ਅਠੱਤਰ ਉਨਾਸੀ
ਅੱਸੀ ਇਕਾਸੀ ਬਿਆਸੀ ਤਿਰਾਸੀ ਚੁਰਾਸੀ ਪਚਾਸੀ ਛਿਆਸੀ ਸਤਾਸੀ ਅਠਾਸੀ ਨਵਾਸੀ
ਨੱਬੇ ਇਕਾਨਵੇਂ ਬਾਨਵੇਂ ਤਿਰਾਨਵੇਂ ਚੁਰਾਨਵੇਂ ਪਚਾਨਵੇਂ ਛਿਆਨਵੇਂ ਸਤਾਨਵੇਂ ਅਠਾਨਵੇਂ ਨੜਿੰਨਵੇਂ ਸੌ"""),
    "as": small.series("""
শূন্য এক দুই তিনি চাৰি পাঁচ ছয় সাত আঠ ন
দহ এঘাৰ বাৰ তেৰ চৈধ্য পোন্ধৰ ষোল সোতৰ ওঠৰ ঊনৈশ
বিশ একৈশ বাইশ তেইশ চৌবিশ পঁচিশ ছাব্বিশ সাতাইশ আঠাইশ ঊনত্ৰিশ
ত্ৰিশ একত্ৰিশ বত্ৰিশ তেত্ৰিশ চৌত্ৰিশ পঁয়ত্ৰিশ ছয়ত্ৰিশ সাতত্ৰিশ আঠত্ৰিশ ঊনচল্লিশ
চল্লিশ একচল্লিশ বিয়াল্লিশ তিয়াল্লিশ চৌৱাল্লিশ পঁয়তাল্লিশ ছয়চল্লিশ সাতচল্লিশ আঠচল্লিশ ঊনপঞ্চাশ
পঞ্চাশ একাৱন্ন বাৱন্ন তেৱন্ন চৌৱন্ন পঁচপন্ন ছাপন্ন সাতাৱন্ন আঠাৱন্ন ঊনষাঠি
ষাঠি এষষ্ঠি বাসষ্ঠি তেষষ্ঠি চৌষষ্ঠি পঁয়ষষ্ঠি ছয়ষষ্ঠি সাতষষ্ঠি আঠষষ্ঠি ঊনসত্তৰ
সত্তৰ একসত্তৰ বাসত্তৰ তেসত্তৰ চৌসত্তৰ পঁয়সত্তৰ ছয়সত্তৰ সাতসত্তৰ আঠসত্তৰ ঊনাশী
আশী একাশী বিয়াশী তিৰাশী চৌৰাশী পঁচাশী ছয়াশী সাতাশী আঠাশী ঊননব্বৈ
নব্বৈ একানব্বৈ বিৰানব্বৈ তিৰানব্বৈ চৌৰানব্বৈ পঁচানব্বৈ ছয়ানব্বৈ সাতানব্বৈ আঠানব্বৈ নিৰানব্বৈ শ"""),
}
for lang, table in NATIVE.items():
    for n, word in table.items():
        VALUES[small.tokens(word)] = n
        if lang == "ml":
            word = word.replace("നാല്പ", "നാൽപ്പ").replace("ഒമ്പത്", "ഒൻപത്")
            VALUES[small.tokens(word)] = n
            if word.endswith("്"):
                VALUES[small.tokens(word[:-1] + "ു")] = n
        elif lang in ("bn", "as"):
            VALUES[small.tokens(word.replace("ঊন", "উন"))] = n
        elif lang == "pa":
            VALUES[small.tokens(word.removesuffix("ਂ"))] = n

for n, variants in {
    0: "സീറോ শূণ্য জিৰো ਜੀਰੋ ਜ਼ੀਰੋ ਸੁੰਨ",
    1: "ഒരു একটা একটি একখানা এটা এটি ଗୋଟିଏ ଗୋଟେ ଏକଟି ଗୋଟା ਇਕ",
    2: "രണ്ട দু দুটো দুটি দুইটা দুটা ଦୁଇଟି ଦୁଇଟା",
    3: "മൂന്ന তিনটে তিনটি তিনটা তিনিটা ତିନୋଟି",
    4: "চারটে চারটি চাৰিটা", 5: "পাঁচটা", 6: "ছয়টা", 9: "ഒൻപത് নৱ",
    11: "এগার", 12: "বার", 13: "তের", 14: "চোদ্দ ଚୌଦ", 15: "পনের", 16: "ষোল ଷୋଳ",
    17: "সতের", 18: "আঠার ওঠাৰ", 19: "উনৈশ", 20: "কুড়ি কুৰি",
    25: "પચીસ", 30: "ତିରିଶି", 40: "നാൽപത്", 50: "അൻപത്",
    70: "ସତ୍ତରି", 80: "എൺപതു", 90: "തൊണ്ണൂറു", 99: "ਨੜਿਨਵੇਂ ଅନେଶତେ",
    .5: "അര പകുതി അർധം আধ আধা অর্ধেক হাফ আধাখিনি અડધું અડધુ અડધો અડધી અડધા ଅଧା ଅର୍ଦ୍ଧ ਅੱਧਾ ਅੱਧੀ ਅੱਧ ਅੱਧੇ",
    .25: "കാൽ കാല് ക്വാർട്ടർ পোয়া সিকি পোৱা একচতুৰ্থাংশ પાવ પા ચોથાઈ ପାଉ ପାଦେ ଚଉଠ ਪਾਓ ਪਾਈਆ ਚੌਥਾਈ",
    100: "এশ এশো এশত", 200: "দুশো দুশ দুশত બસો",
}.items():
    for word in variants.split():
        VALUES[small.tokens(word)] = n

HUNDRED = frozenset("""
നൂറ് നൂറു നൂറ്റി শত শো শ સો ଶହ ଶତ ସହେ ସହ ଶହେ ਸੌ
hundred hundreds sau sou सौ shambhar shambar शंभर she शे
nooru nuru noora nura ನೂರು ನೂರ நூறு nootri nootru nootthi nootthu நூற்று
vanda vandha vandalu vandhalu vandala vandhala noota nuta వంద వందలు వందల నూరు నూట
""".split())
THOUSAND = frozenset("""
ആയിരം হাজার হাজাৰ હજાર ହଜାର ਹਜ਼ਾਰ ਹਜਾਰ
thousand thousands hazaar hazar hajaar hajar हज़ार हजार
saavira savira saavra saavirada savirada ಸಾವಿರ ಸಾವಿರದ
aayiram ayiram aayirathu ayirathu aayiraththu ஆயிரம் ஆயிரத்து
veyi veyyi vela velu vaela vaelu వెయ్యి వేయి వేలు వేల
""".split())
LAKH = frozenset("""
lakh lakhs lac lacs laakh लाख laksha laksh laksham lakshalu ಲಕ್ಷ ಲಕ್ಷದ
ilatcham latcham latsam ilaksham லட்சம் இலட்சம் లక్ష లక్షలు
""".split())
DOZEN = frozenset(unicodedata.normalize("NFKC", """
ഡസൻ ഡസന് ডজন ડઝન ଡଜନ ଡଜନ୍ ਦਰਜਨ ਡਜ਼ਨ ਡਜਨ
dozen dozens doz darjan darzan dajan dazan dozenlu दर्जन डझन डजन ಡಜನ್ ಡಜನು
டஜன் డజన్ డజను డజన్లు
""").split())
SCALES = {unicodedata.normalize("NFKC", word): scale
          for scale, forms in ((100, HUNDRED), (1000, THOUSAND), (LIMIT, LAKH), (12, DOZEN))
          for word in forms}

# Bengali and Assamese share a script. Accept both contracted and full forms.
for lang, suffixes in (("bn", "শো শ শত"), ("as", "শ শত"), ("gu", "સો"),
                       ("or", "ଶହ ସହ ଶତ"), ("pa", "ਸੌ")):
    for digit in range(1, 10):
        for suffix in suffixes.split():
            VALUES[small.tokens(NATIVE[lang][digit] + suffix)] = digit * 100
for word in "একহাজার একহাজাৰ એકહજાર ଏକହଜାର ਇੱਕਹਜ਼ਾਰ".split():
    VALUES[small.tokens(word)] = 1000

# Malayalam has both linked and contracted compounds, e.g. നൂറ്റിയഞ്ച് and നൂറ്റമ്പത്.
signs = dict(zip("അആഇഈഉഊഎഏഐഒഓ", ("", "ാ", "ി", "ീ", "ു", "ൂ", "െ", "േ", "ൈ", "ൊ", "ോ"), strict=True))
for h, word in enumerate("നൂറ് ഇരുനൂറ് മുന്നൂറ് നാനൂറ് അഞ്ഞൂറ് അറുനൂറ് എഴുനൂറ് എണ്ണൂറ് തൊള്ളായിരം".split(), 1):
    stem = word[:-2] + "റ്റി" if h != 9 else "തൊള്ളായിരത്തി"
    for form in (word, word[:-1] + "ു" if h != 9 else word, stem):
        VALUES[small.tokens(form)] = h * 100
    for n in range(1, 100):
        tail = NATIVE["ml"][n]
        if tail[0] in signs:
            VALUES[small.tokens(stem[:-1] + signs[tail[0]] + tail[1:])] = h * 100 + n
            tail = "യ" + signs[tail[0]] + tail[1:]
        VALUES[small.tokens(stem + tail)] = h * 100 + n

# Compound stems change before the next digit (e.g. ಇನ್ನೂರು -> ಇನ್ನೂರ).
for scale, rows in (
    (100, (
        "ekshe donshe tinshe charshe paachshe sahashe saatshe aathshe naushe",
        "एकशे दोनशे तीनशे चारशे पाचशे सहाशे सातशे आठशे नऊशे",
        "nooru innooru munnooru naanooru ainooru aarunooru elunooru entunooru ombainooru",
        "ನೂರು ಇನ್ನೂರು ಮುನ್ನೂರು ನಾನೂರು ಐನೂರು ಆರುನೂರು ಏಳುನೂರು ಎಂಟುನೂರು ಒಂಬೈನೂರು",
        "nooru irunooru munnooru naanooru ainooru arunooru ezhunooru ennooru thollaayiram",
        "nootri irunootri munnootri naanootri ainootri arunootri ezhunootri ennootri thollaayirathu",
        "நூறு இருநூறு முந்நூறு நானூறு ஐநூறு அறுநூறு எழுநூறு எண்ணூறு தொள்ளாயிரம்",
        "நூற்று இருநூற்று முந்நூற்று நானூற்று ஐநூற்று அறுநூற்று எழுநூற்று எண்ணூற்று தொள்ளாயிரத்து",
    )),
    (1000, (
        "aayiram irandaayiram moovaayiram naangaayiram aindhaayiram aaraayiram ezhaayiram ettaayiram onbadhaayiram",
        "ஆயிரம் இரண்டாயிரம் மூவாயிரம் நான்காயிரம் ஐந்தாயிரம் ஆறாயிரம் ஏழாயிரம் எட்டாயிரம் ஒன்பதாயிரம்",
    )),
):
    for row in rows:
        for n, word in enumerate(row.split(), 1):
            variants = {word, word.replace("oo", "u").replace("aa", "a")}
            if word.endswith("ನೂರು"):
                variants.add(word[:-1])
            if word.endswith("nooru"):
                variants.update((word[:-1] + "a", word[:-2] + "tru"))
            if word.endswith("ayiram"):
                variants.add(word[:-2] + "athu")
            if word.endswith("யிரம்"):
                variants.add(word[:-2] + "த்து")
            for variant in variants:
                VALUES[(variant,)] = n * scale

for scale, forms in ((100, "sau सौ she शे"), (1000, "hazar hazaar hajar हजार हज़ार")):
    for prefix, delta in small.PREFIX.items():
        for form in forms.split():
            if form.isascii() == prefix.isascii():
                VALUES[small.tokens(prefix + form)] = (1 + delta) * scale
    for lang in ("hi_roman", "hi_native", "mr_roman", "mr_native"):
        for n in range(1, 100 if scale == 1000 else 10):
            for form in forms.split():
                if form.isascii() == lang.endswith("roman"):
                    VALUES[small.tokens(NUM_WORDS[lang][n] + form)] = n * scale
for n, forms in {
    20: "irupadhu", 40: "naarpathu", 50: "yabhai aimbathu aimpathu",
    60: "arupathu", 70: "ezhupathu", 80: "enpathu",
    150: "dedhsau डेढ़सौ deedshe didshe दीडशे",
    250: "dhaisau ढाईसौ adichshe अडीचशे",
    300: "teenshe तीनशे moonnooru", 400: "chaarshe", 500: "pachshe ஐந்நூறு ஐந்நூற்று",
    900: "ombattunooru ಒಂಬತ್ತುನೂರು", 1000: "oruayiram",
    1500: "dedhhazaar dedhhazar", 2500: "dhaihazaar dhaihazar",
    10000: "pathaayiram பத்தாயிரம் பத்தாயிரத்து",
}.items():
    for word in forms.split():
        VALUES[small.tokens(word)] = n

# Independent initial vowels turn into dependent signs after the hundred stem.
# For example, ನೂರ + ಐವತ್ತು -> ನೂರೈವತ್ತು, நூற்று + ஐம்பது -> நூற்றைம்பது.
for lang, stems, vowels, signs in (
    ("kn_native", "ನೂರ ಇನ್ನೂರ ಮುನ್ನೂರ ನಾನೂರ ಐನೂರ ಆರುನೂರ ಏಳುನೂರ ಎಂಟುನೂರ ಒಂಬೈನೂರ",
     "ಆಇಈಉಊಎಏಐಒಓ", "ಾಿೀುೂೆೇೈೊೋ"),
    ("ta_native", "நூற்ற இருநூற்ற முந்நூற்ற நானூற்ற ஐநூற்ற அறுநூற்ற எழுநூற்ற எண்ணூற்ற தொள்ளாயிரத்த",
     "ஆஇஈஉஊஎஏஐஒஓ", "ாிீுூெேைொோ"),
):
    links = dict(zip(vowels, signs, strict=True))
    for h, stem in enumerate(stems.split(), 1):
        for n in range(1, 100):
            tail = NUM_WORDS[lang][n]
            if lang == "ta_native" and n == 1:
                tail = "ஒன்று"
            if tail[0] in links:
                tail = links[tail[0]] + tail[1:]
            elif lang == "ta_native":
                tail = "ு" + tail
            VALUES[small.tokens(stem + tail)] = h * 100 + n

for n in range(1, 10):
    for lang, forms in (("te_roman", ("vandalu", "vandala", "vandha")),
                        ("te_native", ("వందలు", "వందల"))):
        for form in forms:
            VALUES[(NUM_WORDS[lang][n] + form,)] = n * 100

# Only remove separators in complete thousands groups. Commas also separate order lines.
GROUPED = re.compile(r"(?<![\d.,])(?:\d{1,3},\d{3}|\d,\d{2},\d{3})(?!\d|,\d)")
SUFFIX = re.compile(r"(\d+(?:\.\d+)?)([^\d./]+)")


def ungroup(text):
    return GROUPED.sub(lambda m: m[0].replace(",", ""), text)


def tokens(text):
    return small.tokens(ungroup(text))


def _atom(words, start):
    """A digit string, simple fraction, sub-hundred number or fused multiple."""
    if start >= len(words):
        return None
    word = words[start]
    if word in SCALES:
        return SCALES[word], start + 1
    if word[0].isdecimal():
        match = SUFFIX.fullmatch(word)
        if match:
            scale = 1000 if match[2] == "k" else SCALES.get(match[2])
            if scale:
                return round(float(match[1]) * scale, 9), start + 1
        return small.match_number(words, start)
    # Before a scale, sawa means 1.25, not an offset on the scale itself.
    if start + 1 < len(words) and words[start + 1] in SCALES:
        if word == "a":
            return 1, start + 1
        if word in small.PREFIX:
            return 1 + small.PREFIX[word], start + 1
    if word in small.PREFIX and start + 1 < len(words):
        multiple = VALUES.get((words[start+1],))
        if multiple and multiple >= 100 and multiple % 100 == 0:
            place = 1000 if multiple % 1000 == 0 else 100
            return multiple + small.PREFIX[word] * place, start + 2
    value = VALUES.get((word,))
    if value is not None and value != small.VALUES.get((word,)):
        return value, start + 1
    return small.match_number(words, start)


def _group(words, start):
    part = _atom(words, start)
    if not part:
        return None
    value, end = part
    # Place indicates which smaller groups can still follow. Plain digits do
    # not license addition ("100 20" may be two separate counts).
    place = 1
    suffix = SUFFIX.fullmatch(words[start])
    if suffix and suffix[2] == "k":
        place = 1000
    elif suffix and suffix[2] in SCALES:
        place = SCALES[suffix[2]]
    elif words[start] in SCALES:
        place = SCALES[words[start]]
    elif value >= 100 and value % 100 == 0 and not words[start].isdecimal():
        place = 1000 if value % 1000 == 0 else 100
    if end < len(words):
        scale = SCALES.get(words[end])
        if scale and scale > place and place != 12 and scale != 12 and 0 < value <= 100:
            value = round(value * scale, 9)
            place = scale
            end += 1
    if value == 100 and end < len(words) and words[end] in THOUSAND:
        return LIMIT, end + 1, LIMIT
    return value, end, place


def match_number(words, start=0):
    """Return the longest amount and exclusive token end, preserving item boundaries."""
    group = _group(words, start)
    if not group:
        return None
    total, end, place = group
    while place >= 100 and end < len(words):
        i = end + (words[end] == "and")
        if i < len(words) and words[i] in DOZEN:
            break
        tail = _group(words, i)
        if not tail or tail[2] >= place or not 0 < tail[0] < place or total + tail[0] > LIMIT:
            break
        total += tail[0]
        end, place = tail[1:]
    if end < len(words):
        i = end + (words[end] == "a")
        if i < len(words) and words[i] in DOZEN and words[start] not in DOZEN:
            total *= 12
            end = i + 1
    if 0 <= total <= LIMIT:
        return total, end
    return None


def parse_number(text):
    """Parse one complete nonnegative amount, rejecting ranges and trailing text."""
    text = ungroup(text.strip())
    if (not text or re.search(r"^[-.]|[.-]$|\d\s*-\s*\d|(?<!\d)[./⁄]|[./⁄](?!\d)", text)
            or any(not (c.isalnum() or c.isspace() or c in "./⁄-" or unicodedata.category(c).startswith("M"))
                   for c in text)):
        return None
    words = tokens(text)
    result = match_number(words)
    return result[0] if result and result[1] == len(words) else None
