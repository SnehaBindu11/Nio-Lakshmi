"""Code-side enforcement of the ordinal rule: "the second one" may only refer to items in the assistant's MOST RECENT reply.

The prompt (qu-v2) states the rule, but a live check showed the model still resolved an ordinal against a list from one
turn earlier. This module enforces the rule in the SAFE direction: when an ordinal word is present and the model resolved
it to an item that the most recent assistant reply does not mention, the result is turned into a clarification request.
It never makes the system answer where the model asked; it can only make it ask.
Ordinal vocabulary covers the five supported language styles and is deliberately small; unknown ordinal words are simply
left to the model.
"""
import re
from typing import Sequence

from app.understanding.models import ConversationTurn, ModelOutput

_ORDINAL_WORDS = (
    # English
    r"first|second|third|fourth|fifth|last|\d+\s*(?:st|nd|rd|th)",
    # Hinglish
    r"pehla|pehle|pahla|pahle|dusra|doosra|dusre|doosre|teesra|tisra|teesre|chautha|aakhri|akhri|antim",
    # Tenglish
    r"modati|modatidi|rendo|rendava|rendu|moodo|moodava|nalugo|chivari|chivarida",
    # Hindi (Devanagari)
    r"पहला|पहले|पहली|दूसरा|दूसरे|दूसरी|तीसरा|तीसरे|तीसरी|चौथा|चौथे|आखिरी|अंतिम|आख़िरी",
    # Telugu
    r"మొదటి|మొదటిది|రెండో|రెండవ|రెండవది|మూడో|మూడవ|మూడవది|నాలుగో|చివరి|చివరిది",
)
_ORDINAL = re.compile(r"(?<![\w])(?:" + "|".join(_ORDINAL_WORDS) + r")(?![\w])", re.IGNORECASE)

CLARIFICATION_TEXT = {
    "English": "Which item do you mean? Please tell me its name.",
    "Telugu": "మీరు ఏ ఐటమ్ గురించి అడుగుతున్నారు? దయచేసి దాని పేరు చెప్పండి.",
    "Hindi": "आप किस आइटम के बारे में पूछ रहे हैं? कृपया उसका नाम बताइए।",
    "Tenglish": "Meeru e item gurinchi adugutunnaru? Dayachesi daani peru cheppandi.",
    "Hinglish": "Aap kis item ke baare mein pooch rahe hain? Kripya uska naam bataiye.",
}


def has_ordinal(message: str) -> bool:
    return bool(_ORDINAL.search(message))


def _contains(text: str, item: str) -> bool:
    return item.strip().lower() in text.lower()


def ordinal_referent_problem(message: str, history: Sequence[ConversationTurn], output: ModelOutput) -> str | None:
    """Return a note if the model resolved an ordinal to something outside the most recent assistant reply, else None."""
    if output.needs_clarification or not has_ordinal(message):
        return None
    resolved = [e for e in output.entities if e.strip() and not _contains(message, e)]   # items the model brought in itself
    if not resolved:
        return None
    last_reply = history[-1].assistant if history else ""
    if all(_contains(last_reply, e) for e in resolved):
        return None
    return "ordinal resolved to an item that the most recent assistant reply does not mention -> clarification"


def clarification_text(language: str) -> str:
    return CLARIFICATION_TEXT.get(language, CLARIFICATION_TEXT["English"])
