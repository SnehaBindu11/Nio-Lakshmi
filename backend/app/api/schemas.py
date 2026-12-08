from typing import Literal

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Body of every API error. Never contains provider text, prompts, keys or stack traces."""

    status: Literal["error"] = "error"
    error_code: str          # machine-readable, stable: ai_timeout | ai_busy | ai_unavailable | ai_invalid_response | internal_error
    message: str             # friendly text in the user's language, safe to show in the widget
    retryable: bool          # True if trying again later may work
