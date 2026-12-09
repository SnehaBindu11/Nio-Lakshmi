"""Predefined, configurable user messages: "no confirmed answer", "conflicting FAQ information", greetings and thanks.

Rules (PROJECT_SPEC section 7): no invented contact information; never claim that a support request was submitted.
If official support contact details are provided later, add them through the override file.
The Telugu/Hindi/Tenglish/Hinglish wording was written by an AI assistant and needs native-speaker review.
"""
import json
from pathlib import Path

LANGUAGES = ("English", "Telugu", "Hindi", "Tenglish", "Hinglish")
KINDS = ("fallback", "conflict", "greeting", "thanks")

DEFAULT_MESSAGES: dict[str, dict[str, str]] = {
    "fallback": {
        "English": "I'm sorry, I couldn't find a confirmed answer to that question in our FAQ. Please contact our company support team for assistance.",
        "Telugu": "క్షమించండి, మా FAQ లో ఆ ప్రశ్నకు ధృవీకరించిన సమాధానం నాకు కనిపించలేదు. దయచేసి సహాయం కోసం మా కంపెనీ సపోర్ట్ టీమ్‌ను సంప్రదించండి.",
        "Hindi": "क्षमा करें, मुझे हमारे FAQ में इस प्रश्न का कोई पुष्ट उत्तर नहीं मिला। कृपया सहायता के लिए हमारी कंपनी की सपोर्ट टीम से संपर्क करें।",
        "Tenglish": "Kshaminchandi, maa FAQ lo aa prashnaku nirdharinchina samadhanam naaku kanipinchaledu. Dayachesi sahayam kosam maa company support team ni sampradinchandi.",
        "Hinglish": "Maaf kijiye, mujhe hamare FAQ mein is sawaal ka koi confirmed jawab nahi mila. Kripya madad ke liye hamari company ki support team se sampark karein.",
    },
    "conflict": {
        "English": "I found information in our FAQ that doesn't agree with itself, so I can't give you a confirmed answer. Please confirm the details with our company support team.",
        "Telugu": "మా FAQ లో పరస్పరం సరిపోలని సమాచారం కనిపించింది, కాబట్టి నేను ధృవీకరించిన సమాధానం ఇవ్వలేను. దయచేసి వివరాలను మా కంపెనీ సపోర్ట్ టీమ్‌తో నిర్ధారించుకోండి.",
        "Hindi": "मुझे हमारे FAQ में ऐसी जानकारी मिली जो आपस में मेल नहीं खाती, इसलिए मैं पुष्ट उत्तर नहीं दे सकता। कृपया विवरण की पुष्टि हमारी कंपनी की सपोर्ट टीम से करें।",
        "Tenglish": "Maa FAQ lo okadaaniki okati sarigga lenatlu unna samacharam kanipinchindi, kabatti nenu nirdharinchina samadhanam ivvalenu. Dayachesi vivaralanu maa company support team tho nirdharinchukondi.",
        "Hinglish": "Mujhe hamare FAQ mein aisi jaankari mili jo aapas mein match nahi karti, isliye main confirmed jawab nahi de sakta. Kripya details ki pushti hamari company ki support team se karein.",
    },
    "greeting": {
        "English": "Hello! I'm Nio Lakshmi. You can ask me any question about our FAQ.",
        "Telugu": "నమస్కారం! నేను నియో లక్ష్మి. మా FAQ కి సంబంధించిన ఏ ప్రశ్ననైనా మీరు అడగవచ్చు.",
        "Hindi": "नमस्ते! मैं नियो लक्ष्मी हूँ। आप हमारे FAQ से जुड़ा कोई भी प्रश्न पूछ सकते हैं।",
        "Tenglish": "Namaskaram! Nenu Nio Lakshmi. Maa FAQ ki sambandhinchina e prashna ayina meeru adagavachu.",
        "Hinglish": "Namaste! Main Nio Lakshmi hoon. Aap hamare FAQ se jude koi bhi sawaal pooch sakte hain.",
    },
    "thanks": {
        "English": "You're welcome! If you have another question, just ask.",
        "Telugu": "పర్వాలేదు! మీకు మరో ప్రశ్న ఉంటే అడగండి.",
        "Hindi": "कोई बात नहीं! अगर आपका कोई और प्रश्न हो, तो बेझिझक पूछिए।",
        "Tenglish": "Parvaledu! Meeku inka e prashna unna adagandi.",
        "Hinglish": "Koi baat nahi! Agar aapka koi aur sawaal ho, toh bejhijhak poochiye.",
    },
}


class FallbackConfigError(ValueError):
    """The override file is invalid."""


class FallbackMessages:
    def __init__(self, messages: dict[str, dict[str, str]] | None = None) -> None:
        self._messages = {kind: dict(per_language) for kind, per_language in (messages or DEFAULT_MESSAGES).items()}

    def get(self, kind: str, language: str) -> str:
        """Text for `kind` ("fallback"/"conflict") in `language`; Mixed/Other/unknown languages use English."""
        per_language = self._messages[kind]
        return per_language.get(language) or per_language["English"]

    @classmethod
    def load(cls, path: Path | None) -> "FallbackMessages":
        """Defaults, optionally overridden per kind and language by a JSON file:
        {"fallback": {"English": "..."}, "conflict": {"Hindi": "..."}}"""
        merged = {kind: dict(per_language) for kind, per_language in DEFAULT_MESSAGES.items()}
        if path is None:
            return cls(merged)
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise FallbackConfigError(f"Cannot read the fallback messages file: {type(exc).__name__}") from exc
        if not isinstance(data, dict):
            raise FallbackConfigError("The fallback messages file must contain a JSON object.")
        for kind, per_language in data.items():
            if kind not in KINDS or not isinstance(per_language, dict):
                raise FallbackConfigError(f"Unknown or malformed message group '{kind}'. Allowed: {', '.join(KINDS)}.")
            for language, text in per_language.items():
                if language not in LANGUAGES:
                    raise FallbackConfigError(f"Unknown language '{language}'. Allowed: {', '.join(LANGUAGES)}.")
                if not isinstance(text, str) or not text.strip():
                    raise FallbackConfigError(f"The {kind}/{language} message must be a non-empty string.")
                merged[kind][language] = text.strip()
        return cls(merged)
