import json
import re

import pytest

from app.answering import DEFAULT_MESSAGES, FallbackConfigError, FallbackMessages
from app.answering.fallback import KINDS, LANGUAGES
from app.understanding.language import script_counts


def test_english_fallback_matches_the_specification_text():
    assert FallbackMessages().get("fallback", "English") == (
        "I'm sorry, I couldn't find a confirmed answer to that question in our FAQ. Please contact our company support team for assistance."
    )


def test_all_five_languages_exist_for_both_kinds_with_the_right_script():
    for kind in KINDS:
        assert set(DEFAULT_MESSAGES[kind]) == set(LANGUAGES)
        for language, text in DEFAULT_MESSAGES[kind].items():
            tel, dev, total = script_counts(text)
            if language == "Telugu":
                assert tel / total > 0.7
            elif language == "Hindi":
                assert dev / total > 0.7
            else:
                assert tel == 0 and dev == 0, (kind, language)


def test_default_messages_contain_no_contact_details_and_make_no_promises():
    risky = re.compile(r"@|https?://|www\.|\d|ticket|submitted|we will (call|contact|email)|callback", re.IGNORECASE)
    for kind in KINDS:
        for language, text in DEFAULT_MESSAGES[kind].items():
            assert not risky.search(text), (kind, language)


def test_unknown_languages_use_english_and_unknown_kinds_fail_loudly():
    m = FallbackMessages()
    assert m.get("fallback", "Mixed") == m.get("fallback", "English") == m.get("fallback", "Other")
    with pytest.raises(KeyError):
        m.get("nonsense", "English")


def test_override_file_replaces_only_what_it_names(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"fallback": {"English": "Custom English fallback."}, "conflict": {"Hindi": "कस्टम"}}), encoding="utf-8")
    m = FallbackMessages.load(f)
    assert m.get("fallback", "English") == "Custom English fallback."
    assert m.get("conflict", "Hindi") == "कस्टम"
    assert m.get("fallback", "Telugu") == DEFAULT_MESSAGES["fallback"]["Telugu"]
    assert FallbackMessages.load(None).get("fallback", "English") == DEFAULT_MESSAGES["fallback"]["English"]


@pytest.mark.parametrize("content", [
    "not json", "[]", '{"fallback": "text"}', '{"unknown": {"English": "x"}}', '{"fallback": {"Klingon": "x"}}',
    '{"fallback": {"English": ""}}', '{"fallback": {"English": 5}}', '{"fallback": {"English": "   "}}',
])
def test_invalid_override_files_are_rejected(tmp_path, content):
    f = tmp_path / "m.json"
    f.write_text(content, encoding="utf-8")
    with pytest.raises(FallbackConfigError):
        FallbackMessages.load(f)


def test_missing_override_file_is_an_error_not_a_silent_default(tmp_path):
    with pytest.raises(FallbackConfigError):
        FallbackMessages.load(tmp_path / "does-not-exist.json")


def test_defaults_are_not_mutated_by_overrides(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"fallback": {"English": "Changed."}}), encoding="utf-8")
    FallbackMessages.load(f)
    assert DEFAULT_MESSAGES["fallback"]["English"] != "Changed."


def test_settings_resolve_the_optional_fallback_file(tmp_path):
    from app.config import BACKEND_DIR, Settings

    assert Settings().fallback_messages_file is None
    assert Settings(fallback_messages_path="x/m.json").fallback_messages_file == (BACKEND_DIR / "x/m.json").resolve()
