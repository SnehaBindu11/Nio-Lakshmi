"""Deterministic script-based sanity rules for the language label.

Script is a reliable signal; the model is used for everything script cannot tell (English vs Tenglish vs Hinglish).
"""
import unicodedata

TELUGU = range(0x0C00, 0x0C80)
DEVANAGARI = range(0x0900, 0x0980)
_SCRIPT_MAJORITY = 0.5


def script_counts(text: str) -> tuple[int, int, int]:
    """Return (telugu_letters, devanagari_letters, total_letters)."""
    tel = dev = total = 0
    for ch in text:
        if ch.isalpha():
            total += 1
            cp = ord(ch)
            if cp in TELUGU:
                tel += 1
            elif cp in DEVANAGARI:
                dev += 1
    return tel, dev, total


def correct_language(message: str, label: str) -> tuple[str, str | None]:
    """Fix labels that contradict the script of the message. Returns (label, correction note or None)."""
    tel, dev, total = script_counts(message)
    if total:
        if tel / total >= _SCRIPT_MAJORITY and label != "Telugu":
            return "Telugu", f"language '{label}' -> 'Telugu' (message is mostly Telugu script)"
        if dev / total >= _SCRIPT_MAJORITY and label != "Hindi":
            return "Hindi", f"language '{label}' -> 'Hindi' (message is mostly Devanagari script)"
    if label == "Telugu" and tel == 0:
        return "Tenglish", "language 'Telugu' -> 'Tenglish' (no Telugu script in the message)"
    if label == "Hindi" and dev == 0:
        return "Hinglish", "language 'Hindi' -> 'Hinglish' (no Devanagari script in the message)"
    return label, None


def ascii_digits(text: str) -> str:
    """Map digits of any script (Telugu, Devanagari, ...) to ASCII so numbers can be compared."""
    return "".join(str(unicodedata.digit(ch)) if ch.isdigit() and not ch.isascii() and unicodedata.digit(ch, None) is not None else ch for ch in text)
