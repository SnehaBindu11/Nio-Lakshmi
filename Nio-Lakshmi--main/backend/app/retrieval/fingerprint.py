import hashlib
import json

from app.ingestion.models import FAQRecord


def records_fingerprint(records: list[FAQRecord]) -> str:
    """Stable hash of the FAQ content (ids, questions, answers), independent of the Excel file bytes.

    Both retrieval indexes (ChromaDB and BM25) record this value, so a mismatch proves they were
    built from different FAQ content.
    """
    payload = json.dumps([[r.faq_id, r.query, r.answer] for r in records], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
