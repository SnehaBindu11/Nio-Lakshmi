"""Offline: the live answer cases are invented, pass the guard, and the case data is internally consistent."""
import json

import pytest

from app.answering.prompts import SYSTEM_INSTRUCTION, build_input
from app.llm import LLMRequest, LLMResponse, LLMUsage
from tests.live import guard
from tests.live.answer_cases import DEV, HELDOUT, KB

pytestmark = pytest.mark.anyio


class Inner:
    async def generate(self, request):
        return LLMResponse(text="{}", model="m", usage=LLMUsage())


async def test_every_live_answer_case_passes_the_guard():
    g = guard.GuardedClient(Inner())
    for c in DEV + HELDOUT:
        text = build_input(c.question, c.language, [KB[i] for i in c.ev], c.history)
        await g.generate(LLMRequest(model="m", system_instruction=SYSTEM_INSTRUCTION, input_text=text))
    assert g.sent == len(DEV) + len(HELDOUT) == 36


def test_case_ids_unique_and_evidence_exists():
    ids = [c.id for c in DEV + HELDOUT]
    assert len(ids) == len(set(ids))
    for c in DEV + HELDOUT:
        assert set(c.ev) <= set(KB) and set(c.cites) <= set(c.ev)


def test_kb_is_invented_not_company_content():
    blob = json.dumps([e.model_dump() for e in KB.values()]).lower()
    assert "brewmate" in blob and "airnova" in blob
