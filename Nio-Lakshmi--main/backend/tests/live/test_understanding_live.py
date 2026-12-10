"""REAL Gemini calls (synthetic text only). Skipped unless RUN_LIVE_GEMINI=1 and a key is configured.

    RUN_LIVE_GEMINI=1 pytest -m live tests/live -v
"""
import os

import pytest

from app.config import Settings
from app.llm import GeminiInteractionsClient
from app.understanding import QueryUnderstandingService
from tests.live.cases import DEV, HELDOUT, check
from tests.live.guard import GuardedClient

pytestmark = [pytest.mark.live, pytest.mark.anyio]


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def service():
    s = Settings()
    if os.environ.get("RUN_LIVE_GEMINI") != "1" or s.gemini_api_key is None or not s.gemini_normalizer_model:
        pytest.skip("live Gemini tests need RUN_LIVE_GEMINI=1, GEMINI_API_KEY and GEMINI_NORMALIZER_MODEL")
    inner = GeminiInteractionsClient(s.gemini_api_key.get_secret_value(), timeout_seconds=s.gemini_timeout_seconds, max_attempts=s.gemini_max_attempts, deadline_seconds=s.gemini_deadline_seconds)
    return QueryUnderstandingService(GuardedClient(inner), model=s.gemini_normalizer_model, thinking_level=s.gemini_normalizer_thinking_level)


@pytest.mark.parametrize("case", DEV + HELDOUT, ids=lambda c: c.id)
async def test_live_case(service, case):
    result = await service.understand(case.message, case.history)
    assert check(case, result) == []
