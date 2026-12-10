"""Shared fixtures. All Excel files here are SYNTHETIC test data, never company knowledge."""
from datetime import datetime
from pathlib import Path
from typing import Callable

import openpyxl
import pytest

HEADER = ["FAQID", "Query", "Answer"]


@pytest.fixture
def make_xlsx(tmp_path: Path) -> Callable[..., Path]:
    def _make(rows: list[list], header: list | None = HEADER, name: str = "faq.xlsx", extra_sheets: list[str] | None = None) -> Path:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Sheet1"
        if header is not None:
            ws.append(header)
        for row in rows:
            ws.append(row)
        for sheet in extra_sheets or []:
            wb.create_sheet(sheet).append(["other"])
        path = tmp_path / name
        wb.save(path)
        return path

    return _make


@pytest.fixture
def good_rows() -> list[list]:
    return [
        ["T001", "Synthetic question one?", "Synthetic answer one."],
        ["T002", "Synthetic question two?", "Synthetic answer two."],
        ["T003", "Synthetic question three?", "Synthetic answer three."],
    ]


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 1, 1)


# ---------------- Phase 3 fixtures: real MiniLM, synthetic FAQ content ----------------
from app.config import Settings  # noqa: E402
from app.ingestion.models import FAQRecord  # noqa: E402


@pytest.fixture(scope="session")
def embedder():
    """The REAL MiniLM model (loaded once per test session)."""
    from app.retrieval import EmbeddingModel

    s = Settings()
    return EmbeddingModel(s.embedding_model_name, s.embedding_model_revision)


SYNTHETIC_FAQS = [
    ("S01", "How do I reset my account password?", "Synthetic: use the reset link on the sign-in page."),
    ("S02", "What payment methods are accepted?", "Synthetic: cards and bank transfer."),
    ("S03", "How long does shipping take?", "Synthetic: 3 to 5 working days.\nSecond line with ₹1,50,000 and 12.5%."),
    ("S04", "Can I return a product after purchase?", "Synthetic: yes, within 30 days."),
    ("S05", "What are the office opening hours?", "Synthetic: 9am to 6pm on weekdays."),
    ("S06", "How do I contact customer support?", "Synthetic: through the help page."),
    ("S07", "Is there a student discount?", "Synthetic: no."),
    ("S08", "How can I track my order?", "Synthetic: open the tracking page. " + "x" * 5000),
]


@pytest.fixture
def faq_records() -> list[FAQRecord]:
    return [FAQRecord(faq_id=i, query=q, answer=a) for i, q, a in SYNTHETIC_FAQS]


@pytest.fixture
def store(tmp_path):
    from app.retrieval import FAQVectorStore

    return FAQVectorStore(tmp_path / "chroma", "faq_test")


# ---------------- Phase 5 fixtures: local fake Gemini server (the REAL SDK talks to it) ----------------
import json as _json  # noqa: E402
import threading  # noqa: E402
import time as _time  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from pathlib import Path as _Path  # noqa: E402

FIXTURES = _Path(__file__).parent / "fixtures"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FakeGemini:
    """Scriptable local server. `mode` selects the behaviour; every request body is recorded."""

    def __init__(self):
        self.mode = "ok"
        self.requests: list[dict] = []
        self.headers_seen: list[dict] = []
        self.success = _json.loads((FIXTURES / "interaction_success.json").read_text())
        self.delay = 0.0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("content-length", 0)))
                outer.requests.append(_json.loads(body or b"{}"))
                outer.headers_seen.append({k.lower(): v for k, v in self.headers.items()})
                if outer.delay:
                    _time.sleep(outer.delay)
                code, payload = outer.respond()
                data = _json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def respond(self):
        err = lambda code, msg: (code, {"error": {"code": code, "message": msg, "status": "X"}})  # noqa: E731
        m = self.mode
        if m == "ok":
            return 200, self.success
        if m == "json":  # success whose text is controlled by the test
            s = _json.loads(_json.dumps(self.success))
            s["output_text"] = self.text
            return 200, s
        if m.startswith("status:"):
            code = int(m.split(":")[1])
            return err(code, getattr(self, "error_message", "simulated provider error"))
        if m == "wrong_model":
            s = _json.loads(_json.dumps(self.success)); s["model"] = "gemini-something-else"
            return 200, s
        if m == "incomplete":
            s = _json.loads(_json.dumps(self.success)); s["status"] = "in_progress"
            return 200, s
        if m == "empty":
            s = _json.loads(_json.dumps(self.success)); s["output_text"] = ""; s["steps"] = []
            return 200, s
        raise AssertionError(f"unknown mode {m}")

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fake_gemini():
    server = FakeGemini()
    yield server
    server.close()
