"""Fixed replies for greetings and thanks (no model call, nothing sent anywhere).

Only a message that CONSISTS of a known greeting/thanks phrase is treated as small talk (after removing punctuation,
emoji, letter repetition and a trailing form of address such as "ji" or "andi"). Anything longer, for example
"thanks, what is the price?", goes through the normal pipeline. The phrase lists were written by an AI assistant and
need native-speaker review. Unknown phrases are simply not recognised and handled like any other message.
"""
import re
import unicodedata

MAX_LENGTH = 40
_ADDRESS_SUFFIXES = {"nio", "lakshmi", "bot", "ji", "andi"}
_REPEATS = re.compile(r"(.)\1{2,}")

# kind -> language -> phrases (already in normalized form: lowercase, no punctuation)
PHRASES: dict[str, dict[str, set[str]]] = {
    "greeting": {
        "English": {"hi", "hii", "hello", "hey", "hey there", "hi there", "hello there", "good morning", "good afternoon", "good evening", "good day", "greetings"},
        "Hinglish": {"namaste", "namaskar", "namaskaar", "pranam"},
        "Tenglish": {"namaskaram"},
        "Hindi": {"नमस्ते", "नमस्कार", "हेलो", "हैलो", "हाय"},
        "Telugu": {"నమస్కారం", "నమస్తే", "హలో", "హాయ్"},
    },
    "thanks": {
        "English": {"thanks", "thank you", "thankyou", "thanks a lot", "thank you so much", "thanks so much", "many thanks", "thx", "ty", "thanks a ton",
                    "ok thanks", "okay thanks", "ok thank you", "okay thank you", "great thanks", "great thank you", "got it thanks", "cool thanks",
                    "perfect thanks", "thanks again", "thank you very much", "thanks for the help", "thank you for your help", "thanks for helping"},
        "Hinglish": {"shukriya", "shukriyaa", "dhanyavaad", "dhanyavad", "dhanyawad", "bahut shukriya", "bahut dhanyavaad", "bahut dhanyavad"},
        "Tenglish": {"dhanyavadalu", "dhanyavaadalu", "dhanyavadamulu", "chala thanks", "chala dhanyavadalu"},
        "Hindi": {"धन्यवाद", "शुक्रिया", "बहुत धन्यवाद", "बहुत शुक्रिया", "थैंक्स", "थैंक यू", "थैंक्यू"},
        "Telugu": {"ధన్యవాదాలు", "చాలా ధన్యవాదాలు", "థాంక్స్", "థాంక్యూ", "థాంక్ యు"},
    },
}


def normalize(text: str) -> str:
    """Lowercase, drop punctuation/symbols/emoji/control characters (letters and combining marks of every script stay)."""
    text = unicodedata.normalize("NFKC", text).lower()
    kept = "".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in text)
    kept = _REPEATS.sub(r"\1", kept)                 # "hiii" -> "hi", "thanksss" -> "thanks"
    words = kept.split()
    while len(words) > 1 and words[-1] in _ADDRESS_SUFFIXES:      # "thanks ji", "hello nio lakshmi"
        words.pop()
    return " ".join(words)


_INDEX = {phrase: (kind, language) for kind, by_language in PHRASES.items() for language, phrases in by_language.items() for phrase in phrases}


def detect_smalltalk(message: str) -> tuple[str, str] | None:
    """Return (kind, language) for a pure greeting or thanks, else None. kind is "greeting" or "thanks"."""
    if not message or len(message) > MAX_LENGTH:
        return None
    return _INDEX.get(normalize(message))
