class RetrievalError(Exception):
    """Base class for retrieval-layer failures."""


class EmbeddingModelError(RetrievalError):
    """The embedding model could not be loaded or does not match the expected specification."""


class IndexNotReadyError(RetrievalError):
    """No usable index exists (never built, or does not match what the caller expects)."""


class IndexBuildError(RetrievalError):
    """Building or verifying a new index failed; the previous index was left in place."""


class InconsistentResultsError(RetrievalError):
    """Two retrieval lists disagree about the content of the same FAQID (indexes built from different data)."""
