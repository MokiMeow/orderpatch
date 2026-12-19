"""Keep the buyer-facing question in the buyer's language and script.

The model sometimes writes its clarification question in a different language from the customer's message
(for example Kannada for a Hinglish message). The decision, reason and candidates are unchanged; only the
question text shown to the buyer is replaced by a short template in the message's script when the scripts differ.
"""
import unicodedata

SCRIPTS = {"DEVANAGARI": "hi", "KANNADA": "kn", "TAMIL": "ta", "TELUGU": "te"}

TEMPLATES = {
    # roman covers English and romanised Hindi/Kannada/Tamil/Telugu/Marathi messages
    "roman": {
        "ambiguous_product": "Which one do you want: {names}?",
        "not_in_catalogue": "This item is not in our list. What would you like instead?",
        "ambiguous_quantity": "How many of {names} do you want?",
        "missing_unit_conversion": "Please tell the quantity in the unit we sell {names} in.",
        "unknown_unit": "Please tell the quantity in the unit we sell {names} in.",
    },
    "hi": {
        "ambiguous_product": "इनमें से कौन सा चाहिए: {names}?",
        "not_in_catalogue": "यह आइटम हमारी सूची में नहीं है। इसकी जगह क्या चाहिए?",
        "ambiguous_quantity": "{names} कितना चाहिए?",
        "missing_unit_conversion": "{names} की मात्रा उस यूनिट में बताइए जिसमें हम बेचते हैं।",
        "unknown_unit": "{names} की मात्रा उस यूनिट में बताइए जिसमें हम बेचते हैं।",
    },
    "kn": {
        "ambiguous_product": "ಇವುಗಳಲ್ಲಿ ಯಾವುದು ಬೇಕು: {names}?",
        "not_in_catalogue": "ಈ ವಸ್ತು ನಮ್ಮ ಪಟ್ಟಿಯಲ್ಲಿ ಇಲ್ಲ. ಬದಲಿಗೆ ಏನು ಬೇಕು?",
        "ambiguous_quantity": "{names} ಎಷ್ಟು ಬೇಕು?",
        "missing_unit_conversion": "{names} ನಾವು ಮಾರುವ ಯೂನಿಟ್‌ನಲ್ಲಿ ಎಷ್ಟು ಬೇಕು ಎಂದು ತಿಳಿಸಿ.",
        "unknown_unit": "{names} ನಾವು ಮಾರುವ ಯೂನಿಟ್‌ನಲ್ಲಿ ಎಷ್ಟು ಬೇಕು ಎಂದು ತಿಳಿಸಿ.",
    },
    "ta": {
        "ambiguous_product": "இவற்றில் எது வேண்டும்: {names}?",
        "not_in_catalogue": "இந்த பொருள் எங்கள் பட்டியலில் இல்லை. அதற்கு பதிலாக என்ன வேண்டும்?",
        "ambiguous_quantity": "{names} எவ்வளவு வேண்டும்?",
        "missing_unit_conversion": "{names} நாங்கள் விற்கும் அலகில் எவ்வளவு வேண்டும் என்று சொல்லுங்கள்.",
        "unknown_unit": "{names} நாங்கள் விற்கும் அலகில் எவ்வளவு வேண்டும் என்று சொல்லுங்கள்.",
    },
    "te": {
        "ambiguous_product": "వీటిలో ఏది కావాలి: {names}?",
        "not_in_catalogue": "ఈ వస్తువు మా జాబితాలో లేదు. బదులుగా ఏమి కావాలి?",
        "ambiguous_quantity": "{names} ఎంత కావాలి?",
        "missing_unit_conversion": "{names} మేము అమ్మే యూనిట్‌లో ఎంత కావాలో చెప్పండి.",
        "unknown_unit": "{names} మేము అమ్మే యూనిట్‌లో ఎంత కావాలో చెప్పండి.",
    },
}


def script_of(text):
    """Dominant script of the letters in text: 'hi', 'kn', 'ta', 'te' or 'roman'."""
    counts = {}
    for ch in text or "":
        if not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        key = next((code for word, code in SCRIPTS.items() if name.startswith(word)), "roman")
        counts[key] = counts.get(key, 0) + 1
    return max(counts, key=counts.get) if counts else "roman"


def localise(message, question, reason, names):
    """Return question unchanged if it already matches the message's script, else a template in that script."""
    want = script_of(message)
    bare = question or ""
    for name in names:
        bare = bare.replace(name, " ")
    if question and script_of(bare) == want:
        return question
    template = TEMPLATES[want].get(reason) or TEMPLATES[want]["ambiguous_product"]
    return template.format(names=", ".join(names) if names else "")
