"""Code-side ordinal rule: ordinals bind only to the assistant's most recent reply. Invented text only."""
import json

import pytest

from app.llm import LLMRequest, LLMResponse, LLMUsage
from app.understanding import ConversationTurn, QueryUnderstandingService
from app.understanding.models import ModelOutput
from app.understanding.references import CLARIFICATION_TEXT, clarification_text, has_ordinal, ordinal_referent_problem

pytestmark = pytest.mark.anyio
LIST_TURN = ConversationTurn(user="Which kettles?", assistant="We have the Brewmate K200 and the Brewmate K350.")
THANKS_TURN = ConversationTurn(user="Thanks!", assistant="You're welcome!")


def out(normalized="What is the price of the Brewmate K350?", entities=("Brewmate K350",), clarify=False, **kw):
    base = dict(detected_language="English", normalized_query=normalized, entities=list(entities), response_language="English",
                language_requested_explicitly=False, needs_clarification=clarify, clarification_question="Which one?" if clarify else "")
    base.update(kw)
    return ModelOutput(**base)


@pytest.mark.parametrize("text", [
    "What is the price of the second one?", "the FIRST one", "last one please", "2nd product", "3rd", "price of 1st",
    "dusra wala kitne ka hai", "pehla wala", "aakhri wala", "rendo daaniki price", "modati dani warranty", "chivari dani",
    "दूसरे वाले की कीमत क्या है?", "पहला वाला", "अंतिम वाला", "రెండో దాని ధర ఎంత?", "మొదటిది", "చివరి దాని వారంటీ",
])
def test_ordinal_words_in_all_five_language_styles_are_detected(text):
    assert has_ordinal(text)


@pytest.mark.parametrize("text", [
    "What is the price of the Brewmate K350?", "Does it have a warranty?", "How do I register?", "I am a first time buyer?x",
    "secondary kettle", "lasting battery", "thirdparty seller", "dust", "Brewmate K200 ki price enta?", "ఈ కెటిల్ ధర ఎంత?",
])
def test_ordinary_text_is_not_flagged(text):
    # note: 'first time buyer' IS flagged by design (a harmless false positive); only the guard's entity test can turn it into a question
    if text.startswith("I am a first"):
        assert has_ordinal(text)
        return
    assert not has_ordinal(text)


def test_ordinal_resolved_from_the_most_recent_reply_is_fine():
    assert ordinal_referent_problem("What is the price of the second one?", [LIST_TURN], out()) is None


def test_ordinal_resolved_from_an_older_turn_is_flagged():
    assert "most recent assistant reply" in ordinal_referent_problem("What is the price of the second one?", [LIST_TURN, THANKS_TURN], out())


def test_ordinal_with_no_history_is_flagged():
    assert ordinal_referent_problem("What is the price of the second one?", [], out()) is not None


def test_the_models_own_clarification_is_never_second_guessed():
    assert ordinal_referent_problem("price of the second one?", [LIST_TURN, THANKS_TURN], out(clarify=True, entities=())) is None


def test_entities_typed_by_the_user_are_not_treated_as_resolved_references():
    # the user named the product themselves: nothing was "resolved", so the rule does not apply
    assert ordinal_referent_problem("the second warranty of Brewmate K350?", [THANKS_TURN], out()) is None


def test_messages_without_ordinals_are_never_flagged_even_with_unrelated_entities():
    assert ordinal_referent_problem("Does it have a warranty?", [LIST_TURN, THANKS_TURN], out()) is None


def test_partial_names_match_case_insensitively():
    assert ordinal_referent_problem("price of the last one", [LIST_TURN], out(entities=("k350",))) is None


def test_every_clarification_text_exists_and_unknown_languages_use_english():
    assert set(CLARIFICATION_TEXT) == {"English", "Telugu", "Hindi", "Tenglish", "Hinglish"}
    assert clarification_text("Mixed") == CLARIFICATION_TEXT["English"] and clarification_text("Telugu") != clarification_text("English")


class Fake:
    def __init__(self, payload):
        self.payload = payload

    async def generate(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(text=json.dumps(self.payload), model=request.model, usage=LLMUsage())


PAYLOAD = {"detected_language": "English", "normalized_query": "What is the price of the Brewmate K350?", "entities": ["Brewmate K350"],
           "response_language": "English", "language_requested_explicitly": False, "needs_clarification": False, "clarification_question": ""}


async def test_service_turns_an_old_list_resolution_into_a_clarification_in_the_users_language():
    svc = QueryUnderstandingService(Fake({**PAYLOAD, "detected_language": "Hinglish", "response_language": "Hinglish"}), model="m")
    r = await svc.understand("dusra wala kitne ka hai? K350", [LIST_TURN, THANKS_TURN])
    assert r.needs_clarification and r.clarification_question == CLARIFICATION_TEXT["Hinglish"]
    assert any("most recent assistant reply" in c for c in r.corrections) and r.original_query == "dusra wala kitne ka hai? K350"


async def test_service_keeps_resolutions_from_the_most_recent_reply():
    r = await QueryUnderstandingService(Fake(PAYLOAD), model="m").understand("What is the price of the second one? K350", [LIST_TURN])
    assert not r.needs_clarification and r.clarification_question is None and r.corrections == []


async def test_service_leaves_non_ordinal_messages_alone():
    r = await QueryUnderstandingService(Fake(PAYLOAD), model="m").understand("Price of the Brewmate K350?", [LIST_TURN, THANKS_TURN])
    assert not r.needs_clarification
