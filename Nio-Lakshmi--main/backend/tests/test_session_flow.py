"""Sessions wired into the real QueryUnderstandingService and AnswerService (scripted fake models, invented text).
`chat_turn` below mirrors the order of operations Phase 8 will implement; it is test code, not production code."""
import asyncio
import json
import re

import pytest

from app.answering import AnswerService, EvidenceFAQ, InvalidAnswerError
from app.llm import LLMRequest, LLMResponse, LLMTimeoutError, LLMUsage
from app.sessions import SessionManager
from app.understanding import QueryUnderstandingService

pytestmark = pytest.mark.anyio
LIST_FAQ = EvidenceFAQ(faq_id="K00", question="Which kettles do you sell?", answer="We sell the Brewmate K200 and the Brewmate K350.")
PRICE_FAQ = EvidenceFAQ(faq_id="K02", question="How much does the Brewmate K350 cost?", answer="The Brewmate K350 is priced at ₹2,299.")


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


class FakeUnderstanding:
    """Resolves 'the second one' ONLY from the last assistant message it is shown; records every request."""

    def __init__(self, fail_on=None, delay=0.0):
        self.requests, self.fail_on, self.delay = [], fail_on, delay

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(json.loads(request.input_text))
        doc = self.requests[-1]
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail_on and self.fail_on in doc["user_message"]:
            raise LLMTimeoutError("simulated")
        msg, hist = doc["user_message"], doc["conversation_history"]
        clarify, normalized, ents = False, msg, []
        if "second" in msg.lower():
            products = re.findall(r"Brewmate K\d+", hist[-1]["assistant"]) if hist else []
            if len(products) >= 2:
                normalized, ents = f"What is the price of the {products[1]}?", [products[1]]
            else:
                clarify, normalized = True, "What is the price of the second one?"
        out = {"detected_language": "English", "normalized_query": normalized, "entities": ents, "response_language": "English",
               "language_requested_explicitly": False, "needs_clarification": clarify,
               "clarification_question": "Which product do you mean?" if clarify else ""}
        return LLMResponse(text=json.dumps(out), model=request.model, usage=LLMUsage())


class FakeAnswer:
    def __init__(self, reply=None):
        self.requests, self.reply = [], reply

    async def generate(self, request: LLMRequest) -> LLMResponse:
        doc = json.loads(request.input_text)
        self.requests.append(doc)
        ev = doc["faq_evidence"][0]
        out = {"status": "answered", "answer": self.reply or ev["answer"], "used_faq_ids": [ev["faq_id"]]}
        return LLMResponse(text=json.dumps(out, ensure_ascii=False), model=request.model, usage=LLMUsage())


class Rig:
    def __init__(self, nu=None, an=None):
        self.clock = Clock()
        self.manager = SessionManager(max_turns=10, expiry_minutes=30, clock=self.clock)
        self.nu, self.an = nu or FakeUnderstanding(), an or FakeAnswer()
        self.understanding = QueryUnderstandingService(self.nu, model="m", max_turns=10)
        self.answers = AnswerService(self.an, model="gemini-3.8-flash", faq_content_allowed=True, max_turns=10)

    async def chat(self, session_id, message, evidence=(LIST_FAQ,)):
        info = self.manager.resolve(session_id)
        async with self.manager.session_lock(info.session_id):
            history = self.manager.history(info.session_id)
            u = await self.understanding.understand(message, history)
            if u.needs_clarification:
                reply, faq_ids = u.clarification_question, []
            else:
                result = await self.answers.answer(u.normalized_query, u.response_language, list(evidence), history)
                reply, faq_ids = result.answer, result.faq_ids
            self.manager.record_turn(info.session_id, user=message, assistant=reply, faq_ids=faq_ids, entities=u.entities)
        return info, reply, u


async def test_follow_up_is_resolved_from_the_previous_turn_of_the_same_session():
    r = Rig()
    info, reply, _ = await r.chat(None, "Which kettles do you sell?")
    assert reply == LIST_FAQ.answer and r.nu.requests[0]["conversation_history"] == []          # first message: empty context
    _, reply2, u2 = await r.chat(info.session_id, "What is the price of the second one?", evidence=(PRICE_FAQ,))
    assert u2.normalized_query == "What is the price of the Brewmate K350?" and not u2.needs_clarification
    ctx = r.nu.requests[1]["conversation_history"]
    assert [t["user"] for t in ctx] == ["Which kettles do you sell?"] and ctx[0]["assistant"] == LIST_FAQ.answer
    assert ctx[0]["faq_ids"] == ["K00"]                                                           # FAQ references travel with the turn
    assert r.an.requests[1]["recent_conversation"][0]["assistant"] == LIST_FAQ.answer            # and reach answer generation too


async def test_entities_from_a_turn_are_available_to_the_next_message():
    r = Rig()
    a, _, _ = await r.chat(None, "Which kettles do you sell?")
    await r.chat(a.session_id, "What is the price of the second one?", evidence=(PRICE_FAQ,))
    await r.chat(a.session_id, "Thanks, and delivery?")
    ctx = r.nu.requests[2]["conversation_history"]
    assert ctx[1]["entities"] == ["Brewmate K350"]


async def test_another_session_cannot_use_a_first_session_context():
    r = Rig()
    a, _, _ = await r.chat(None, "Which kettles do you sell?")
    b, _, ub = await r.chat(None, "What is the price of the second one?")                          # same words, different session
    assert a.session_id != b.session_id
    assert ub.needs_clarification and ub.clarification_question == "Which product do you mean?"
    assert r.nu.requests[1]["conversation_history"] == []                                         # nothing leaked across sessions


async def test_unresolvable_reference_asks_for_clarification_and_the_exchange_is_remembered():
    r = Rig()
    info, reply, u = await r.chat(None, "What is the price of the second one?")
    assert u.needs_clarification and reply == "Which product do you mean?"
    await r.chat(info.session_id, "Which kettles do you sell?")
    ctx = r.nu.requests[1]["conversation_history"]
    assert ctx[0]["user"] == "What is the price of the second one?" and ctx[0]["assistant"] == "Which product do you mean?"
    assert ctx[0]["faq_ids"] == []                                                                # a clarification cites no FAQ


async def test_only_the_last_ten_turns_reach_both_models():
    r = Rig()
    info = None
    for i in range(12):
        info, _, _ = await r.chat(info.session_id if info else None, f"Question number {i}?")
    await r.chat(info.session_id, "And now the thirteenth?")
    for sent in (r.nu.requests[-1]["conversation_history"], r.an.requests[-1]["recent_conversation"]):
        assert [t["user"] for t in sent] == [f"Question number {i}?" for i in range(2, 12)]      # turns 0 and 1 are gone
    assert len(r.manager.history(info.session_id)) == 10


async def test_a_reference_to_an_evicted_turn_is_not_resolved():
    r = Rig()
    info, _, _ = await r.chat(None, "Which kettles do you sell?")                                  # the product list is turn 1
    for i in range(9):                                                                              # 9 fillers: the list is still turn 1 of 10
        await r.chat(info.session_id, f"Filler question {i}?", evidence=(PRICE_FAQ,))               # replies that do NOT contain the list
    assert [t.user for t in r.manager.history(info.session_id)][0] == "Which kettles do you sell?"
    await r.chat(info.session_id, "One more filler?", evidence=(PRICE_FAQ,))                       # the 11th turn pushes the list out
    assert [t.user for t in r.manager.history(info.session_id)][0] == "Filler question 0?"
    _, reply, u = await r.chat(info.session_id, "What is the price of the second one?")
    assert u.needs_clarification and reply == "Which product do you mean?"                         # the list left the window


async def test_reset_removes_the_context_from_later_messages():
    r = Rig()
    info, _, _ = await r.chat(None, "Which kettles do you sell?")
    assert r.manager.reset(info.session_id)
    _, _, u = await r.chat(info.session_id, "What is the price of the second one?")
    assert r.nu.requests[-1]["conversation_history"] == [] and u.needs_clarification


async def test_an_expired_session_starts_fresh_and_the_client_can_be_told():
    r = Rig()
    first, _, _ = await r.chat(None, "Which kettles do you sell?")
    r.clock.t += 31 * 60
    second, _, u = await r.chat(first.session_id, "What is the price of the second one?")
    assert second.expired_previous and second.session_id != first.session_id
    assert r.nu.requests[-1]["conversation_history"] == [] and u.needs_clarification


async def test_a_failed_message_leaves_no_trace_in_the_session():
    r = Rig(nu=FakeUnderstanding(fail_on="explode"))
    info, _, _ = await r.chat(None, "Which kettles do you sell?")
    with pytest.raises(LLMTimeoutError):
        await r.chat(info.session_id, "please explode")
    assert [t.user for t in r.manager.history(info.session_id)] == ["Which kettles do you sell?"]   # only the complete turn remains
    _, _, u = await r.chat(info.session_id, "What is the price of the second one?", evidence=(PRICE_FAQ,))
    assert not u.needs_clarification                                                                 # the session is still usable


async def test_previous_replies_are_context_not_facts_so_an_answer_may_not_repeat_a_history_only_number():
    r = Rig(an=FakeAnswer())
    sid = r.manager.resolve(None).session_id
    r.manager.record_turn(sid, user="How much is the K350?", assistant="The Brewmate K350 costs ₹999.")   # an earlier (wrong) reply
    await r.chat(sid, "Which kettles do you sell?")                                                  # the list is now the last reply
    r.an.reply = "The Brewmate K350 costs ₹999."                                                     # the model repeats the history number
    with pytest.raises(InvalidAnswerError, match="number"):
        await r.chat(sid, "What is the price of the second one?", evidence=(PRICE_FAQ,))
    assert len(r.manager.history(sid)) == 2                                                          # the rejected exchange was not recorded
    r.an.reply = None                                                                                # the model follows the FAQ instead
    _, reply, u = await r.chat(sid, "What is the price of the second one?", evidence=(PRICE_FAQ,))
    assert not u.needs_clarification and "2,299" in reply and "999" not in reply


async def test_messages_sent_at_the_same_time_in_one_session_are_processed_and_recorded_in_order():
    r = Rig(nu=FakeUnderstanding(delay=0.03))
    info, _, _ = await r.chat(None, "First question?")
    await asyncio.gather(r.chat(info.session_id, "Second question?"), r.chat(info.session_id, "Third question?"))
    assert [t.user for t in r.manager.history(info.session_id)] == ["First question?", "Second question?", "Third question?"]
    seen = [[t["user"] for t in req["conversation_history"]] for req in r.nu.requests]
    assert seen[-1] == ["First question?", "Second question?"]                                       # the third saw the second's result
