from pydantic import BaseModel, ConfigDict


class SessionInfo(BaseModel):
    """Result of resolving the session for an incoming chat request."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    created: bool             # True if a new session was started for this request
    expired_previous: bool    # True if the client sent an id that no longer exists (expired, reset by restart, or unknown)
