import re

import pytest

from app.answering import DEFAULT_MESSAGES, FallbackMessages
from app.chat.smalltalk import PHRASES, detect_smalltalk, normalize
from app.understanding.language import script_counts


@pytest.mark.parametrize("message,kind,language", [
    ("Hi", "greeting", "English"), ("hello!", "greeting", "English"), ("HELLO", "greeting", "English"), ("Hey there 👋", "greeting", "English"),
    ("good morning", "greeting", "English"), ("Hiii!!!", "greeting", "English"), ("  hello   nio  ", "greeting", "English"), ("Hello Nio Lakshmi!", "greeting", "English"),
    ("Namaste", "greeting", "Hinglish"), ("namaskaram", "greeting", "Tenglish"), ("Namaskaram andi", "greeting", "Tenglish"),
    ("नमस्ते", "greeting", "Hindi"), ("नमस्ते!", "greeting", "Hindi"), ("హలో", "greeting", "Telugu"), ("నమస్కారం.", "greeting", "Telugu"),
    ("Thanks", "thanks", "English"), ("Thank you!", "thanks", "English"), ("thankyou", "thanks", "English"), ("Thanks a lot 🙏", "thanks", "English"),
    ("thanksss", "thanks", "English"), ("ok thanks", "thanks", "English"), ("Thanks ji", "thanks", "English"), ("thx", "thanks", "English"),
    ("Shukriya", "thanks", "Hinglish"), ("dhanyavaad!", "thanks", "Hinglish"), ("Bahut shukriya ji", "thanks", "Hinglish"),
    ("dhanyavadalu", "thanks", "Tenglish"), ("chala thanks", "thanks", "Tenglish"),
    ("धन्यवाद", "thanks", "Hindi"), ("शुक्रिया!", "thanks", "Hindi"), ("थैंक्स", "thanks", "Hindi"),
    ("ధన్యవాదాలు", "thanks", "Telugu"), ("చాలా ధన్యవాదాలు!", "thanks", "Telugu"), ("థాంక్స్", "thanks", "Telugu"),
])
def test_pure_greetings_and_thanks_are_recognised_in_all_five_language_styles(message, kind, language):
    assert detect_smalltalk(message) == (kind, language)


@pytest.mark.parametrize("message", [
    "thanks, what is the price of the K200?", "hello, is the K200 in stock?", "Hi, I need help with my order", "How do I say hello?", "thank you for nothing, that is wrong",
    "hello world program", "What does 'thanks' mean?", "good morning, when do you open?", "hi?? price", "dhanyavad par mera sawaal hai", "हेलो, कीमत क्या है?",
    "", "   ", "!!!", "🙏", "hello" + " there" * 20, "x" * 200, "hello\nWhat is the warranty?", "Thanks ji, aur ek sawaal",
])
def test_anything_that_is_not_purely_small_talk_goes_through_the_normal_pipeline(message):
    assert detect_smalltalk(message) is None


def test_detection_is_exact_not_substring_based():
    for phrases in (p for by in PHRASES.values() for p in by.values()):
        for phrase in phrases:
            assert detect_smalltalk(phrase + " price?") is None and detect_smalltalk("so " + phrase + " then") is None


def test_normalization_handles_scripts_punctuation_and_repetition():
    assert normalize("  Hello,,, NIO!!!  ") == "hello"
    assert normalize("నమస్కారం!!") == "నమస్కారం"                     # Telugu vowel signs (combining marks) are kept
    assert normalize("थैंक्यू 🙏") == "थैंक्यू"
    assert normalize("thaaaaanks") == "thanks"
    assert normalize("ji") == "ji"                                  # a lone suffix word is not stripped away


def test_every_phrase_is_stored_in_normalized_form_and_phrases_do_not_collide():
    seen = {}
    for kind, by in PHRASES.items():
        for language, phrases in by.items():
            for p in phrases:
                assert normalize(p) == p, p
                assert seen.setdefault(p, (kind, language)) == (kind, language), f"{p} appears twice"


def test_default_replies_exist_in_every_language_in_the_right_script_and_invite_a_question():
    for kind in ("greeting", "thanks"):
        assert set(DEFAULT_MESSAGES[kind]) == {"English", "Telugu", "Hindi", "Tenglish", "Hinglish"}
        for language, text in DEFAULT_MESSAGES[kind].items():
            tel, dev, total = script_counts(text)
            assert (tel > 0) == (language == "Telugu") and (dev > 0) == (language == "Hindi"), (kind, language)
            assert not re.search(r"@|https?://|www\.|\d", text), (kind, language)      # no contact details, no invented facts
            assert "?" not in text or kind == "thanks"                                  # replies invite a question, they do not ask the user one


def test_replies_can_be_overridden_with_the_same_file_as_the_fallback_messages(tmp_path):
    import json

    f = tmp_path / "m.json"
    f.write_text(json.dumps({"greeting": {"English": "Custom hello."}, "thanks": {"Hindi": "कस्टम"}}), encoding="utf-8")
    m = FallbackMessages.load(f)
    assert m.get("greeting", "English") == "Custom hello." and m.get("thanks", "Hindi") == "कस्टम"
    assert m.get("greeting", "Telugu") == DEFAULT_MESSAGES["greeting"]["Telugu"]
