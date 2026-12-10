"""The guard itself is tested offline (it must work BEFORE any live run)."""
import json

import pytest

from app.llm import LLMRequest, LLMResponse, LLMUsage
from tests.live import guard

pytestmark = pytest.mark.anyio


class Inner:
    def __init__(self):
        self.calls = 0

    async def generate(self, request):
        self.calls += 1
        return LLMResponse(text="{}", model="m", usage=LLMUsage())


def req(text, system="rules"):
    return LLMRequest(model="m", system_instruction=system, input_text=text)


async def test_guard_blocks_real_faq_text_and_company_name(tmp_path, monkeypatch):
    snap = tmp_path / "snap.json"
    snap.write_text(json.dumps({"records": [{"faq_id": "X1", "query": "What is the secret widget policy today?", "answer": "The secret widget policy is confidential and internal."}]}))
    monkeypatch.setattr(guard, "SNAPSHOT", snap)
    monkeypatch.setattr(guard, "FORBIDDEN_WORDS", ("acmecorp",))   # neutral placeholder; the real list is in the untracked .env
    inner = Inner(); g = guard.GuardedClient(inner)
    for bad in ('{"user_message": "what is the SECRET widget policy today"}', "the secret widget policy is confidential and internal!", "ask AcmeCorp please"):
        with pytest.raises(guard.RealContentBlocked):
            await g.generate(req(bad))
    with pytest.raises(guard.RealContentBlocked):
        await g.generate(req("hello", system="AcmeCorp prompt"))
    assert inner.calls == 0                                     # nothing left the machine
    await g.generate(req("What is the price of the Brewmate K200?"))
    assert inner.calls == 1


async def test_guard_works_against_the_real_local_snapshot_when_present():
    g = guard.GuardedClient(Inner())
    if not guard.SNAPSHOT.exists():
        pytest.skip("no local snapshot")
    first = json.loads(guard.SNAPSHOT.read_text())["records"][0]["query"]
    with pytest.raises(guard.RealContentBlocked):
        await g.generate(req(first))


async def test_all_live_cases_pass_the_guard():
    from tests.live.cases import DEV, HELDOUT, ORDINAL
    from app.understanding.prompts import SYSTEM_INSTRUCTION, build_input

    g = guard.GuardedClient(Inner())
    for c in DEV + HELDOUT + ORDINAL:
        await g.generate(LLMRequest(model="m", system_instruction=SYSTEM_INSTRUCTION, input_text=build_input(c.message, c.history)))
    assert g.sent == len(DEV) + len(HELDOUT) + len(ORDINAL) == 65


def test_forbidden_words_come_from_the_environment_not_from_source(monkeypatch):
    monkeypatch.setenv("LIVE_GUARD_FORBIDDEN_WORDS", " Foo ,bar,, ")
    assert guard._forbidden_words() == ("foo", "bar")
    monkeypatch.delenv("LIVE_GUARD_FORBIDDEN_WORDS")
    monkeypatch.setattr(guard, "BACKEND_ENV", guard.Path("/nonexistent/.env"))
    assert guard._forbidden_words() == ()
