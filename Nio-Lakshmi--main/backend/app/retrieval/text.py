"""Tokenisation for BM25 keyword retrieval.

TOKENIZER_ID is stored inside the persisted BM25 index; if this module's behaviour changes, bump the
id so stale indexes are detected and rebuilt.

Rules: lowercase, take Unicode word characters (letters, digits, underscore), then drop a small fixed
list of English function words. Numbers and abbreviations (e.g. "49", "sku", "mrp") are kept.

Why stopwords are removed: without it, a query such as "How can I pay?" "matches" any FAQ that begins
"How can I ..." purely on function words, creating false keyword evidence that RRF then rewards.
Evidence (2026-12-08, 42 hand-labelled queries on the real FAQ): RRF hit@1 was 38/42 with stopwords
removal and 37/42 without; hit@3 was 41 vs 42. A difference of one query is not statistically
meaningful, so this choice rests on the failure mode above and is to be re-validated on the formal
evaluation dataset. Plural folding was also tried and did not help, so it is not used.
The list deliberately keeps negations and numbers, and has no domain-specific words.
"""
import re

TOKENIZER_ID = "lower-word-stop-v1"
_TOKEN = re.compile(r"\w+", re.UNICODE)

STOPWORDS = frozenset(
    "a an the is are was were be been do does did can could i we you my our your me us to of in on for "
    "with and or if what how who whom which when why will would should it its this that there any as at by from about".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]
