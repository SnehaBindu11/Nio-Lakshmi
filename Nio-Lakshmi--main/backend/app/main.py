import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.answering import FallbackConfigError
from app.api.errors import register_error_handlers
from app.api.middleware import BodySizeLimitMiddleware, RequestContextMiddleware
from app.api.rate_limit import SlidingWindowLimiter
from app.api.router import api_router
from app.api.schemas import ErrorResponse
from app.api.user_messages import invalid_request_message
from app.chat import ChatPipeline
from app.chat.factory import build_pipeline
from app.config import Settings, get_settings
from app.llm import LLMConfigurationError
from app.logging_config import configure_logging
from app.retrieval import RetrievalError
from app.sessions import ensure_single_worker, run_cleanup_loop

log = logging.getLogger("nio.startup")


def create_app(settings: Settings | None = None, pipeline: ChatPipeline | None = None) -> FastAPI:
    """`pipeline` can be injected (tests); otherwise it is built from the settings at startup."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ensure_single_worker()  # refuse to start with several workers: in-memory sessions would diverge
        if app.state.pipeline is None:
            try:
                app.state.pipeline = build_pipeline(settings)
            except (LLMConfigurationError, RetrievalError, FallbackConfigError) as exc:
                # The service still starts (health reports ready=false); chat answers a friendly 503 until fixed.
                log.error("chat pipeline NOT ready: %s: %s", type(exc).__name__, exc)
        cleanup = None
        if app.state.pipeline is not None:
            cleanup = asyncio.create_task(run_cleanup_loop(app.state.pipeline.sessions, settings.session_cleanup_interval_seconds))
        yield
        if cleanup is not None:
            cleanup.cancel()

    docs = settings.docs_enabled
    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan,
                  docs_url="/docs" if docs else None, redoc_url="/redoc" if docs else None, openapi_url="/openapi.json" if docs else None)
    app.state.settings = settings
    app.state.pipeline = pipeline
    app.state.limiter = SlidingWindowLimiter(settings.rate_limit_requests, settings.rate_limit_window_seconds)

    register_error_handlers(app)

    @app.exception_handler(RequestValidationError)
    async def _invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo the submitted input back (it may contain personal text); say only that it could not be read.
        body = ErrorResponse(error_code="invalid_request", message=invalid_request_message("English"), retryable=False)
        return JSONResponse(status_code=422, content=body.model_dump())

    app.include_router(api_router)
    # Order matters: the last middleware added is the outermost, so CORS headers also appear on 413/429/5xx responses.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(RequestContextMiddleware)
    if settings.allowed_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST", "OPTIONS"],
                           allow_headers=["Content-Type"], allow_credentials=False, max_age=600, expose_headers=["X-Request-ID", "Retry-After"])
    return app


app = create_app()
