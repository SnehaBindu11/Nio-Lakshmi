"""3 minimal REAL Gemini calls (gemini-3.5-flash-lite, invented text only) proving that session memory really changes
what the model can resolve. Run:  RUN_LIVE_GEMINI=1 pytest -m live tests/live/test_sessions_live.py -v
No answer-model (3.8 Flash) call is made: assistant replies are recorded directly into the session."""
import os

import pytest

from app.config import Settings
from app.llm import GeminiInteractionsClient
from app.sessions import SessionManager
from app.understanding import QueryUnderstandingService
from tests.live.guard import GuardedClient

pytestmark = [pytest.mark.live, pytest.mark.anyio]
LIST_REPLY = "We sell two kettles: the Brewmate K200 and the Brewmate K350."
QUESTION = "What is the price of the second one?"


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def understanding():
    s = Settings()
    if os.environ.get("RUN_LIVE_GEMINI") != "1" or s.gemini_api_key is None or not s.gemini_normalizer_model:
        pytest.skip("live Gemini tests need RUN_LIVE_GEMINI=1, GEMINI_API_KEY and GEMINI_NORMALIZER_MODEL")
    inner = GeminiInteractionsClient(s.gemini_api_key.get_secret_value(), timeout_seconds=s.gemini_timeout_seconds,
                                     max_attempts=1, deadline_seconds=s.gemini_deadline_seconds)   # 1 attempt: spend no extra quota
    return QueryUnderstandingService(GuardedClient(inner), model=s.gemini_normalizer_model, thinking_level=s.gemini_normalizer_thinking_level,
                                     max_turns=s.max_conversation_turns)


def session_with_list():
    m = SessionManager(max_turns=10)
    sid = m.resolve(None).session_id
    m.record_turn(sid, user="Which kettles do you sell?", assistant=LIST_REPLY, faq_ids=["K00"], entities=["Brewmate K200", "Brewmate K350"])
    return m, sid


async def test_follow_up_is_resolved_from_the_session_history(understanding):
    m, sid = session_with_list()
    u = await understanding.understand(QUESTION, m.history(sid))
    assert not u.needs_clarification and "k350" in u.normalized_query.lower() and "price" in u.normalized_query.lower()


async def test_after_ten_more_turns_the_list_is_gone_and_the_model_must_ask(understanding):
    m, sid = session_with_list()
    # Neutral small talk on purpose: numbered or listed filler ("store 0", "store 1") gives the model a NEW thing that
    # "the second one" can bind to (observed live), which would test something other than the window.
    for thanks in ("Thanks!", "Great, thank you.", "Okay, noted.", "Perfect.", "Alright.", "Got it.", "Cool.", "Understood.", "Fine, thanks.", "Sounds good."):
        m.record_turn(sid, user=thanks, assistant="You're welcome!")
    assert "Which kettles do you sell?" not in [t.user for t in m.history(sid)]                     # evicted by the window
    u = await understanding.understand(QUESTION, m.history(sid))
    assert u.needs_clarification and u.clarification_question


async def test_after_a_reset_the_model_has_no_context_and_must_ask(understanding):
    m, sid = session_with_list()
    m.reset(sid)
    u = await understanding.understand(QUESTION, m.history(sid))
    assert u.needs_clarification and u.clarification_question
