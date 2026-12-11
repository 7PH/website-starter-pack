# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
import os

from fastapi import FastAPI, Request
from fastapi.concurrency import asynccontextmanager
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .constants import IS_PROD
from .helpers.db import create_db_and_tables
from .helpers.llm import init_llm
from .helpers.logging import configure_logging, get_logger, set_request_id, set_request_route
from .helpers.real_ip import RealIPMiddleware
from .helpers.security_headers import SecurityHeadersMiddleware
from .helpers.stripe import init_stripe
from .main_ext import extend_app
from .router import router as api_router
from .tasks import register_core_tasks
from .tasks._scheduler import start_scheduled_tasks, stop_scheduled_tasks

# Configure structured logging before app startup
configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting app")
    create_db_and_tables()
    init_stripe()
    init_llm()
    start_scheduled_tasks()
    yield
    stop_scheduled_tasks()
    logger.info("Stopping app")


# Create FastAPI app instance
# No API docs in prod: they list every route, and Swagger loads its assets from a CDN outside the CSP.
_docs = {} if not IS_PROD else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(debug=False, lifespan=lifespan, **_docs)

# Register scheduled tasks
register_core_tasks(app)


# Add CORS middleware.
# Dev: wildcard so a separately-running frontend can hit the API.
# Prod: same-origin by default. Set EXTRA_ALLOWED_ORIGINS (comma-separated) when
# the frontend lives on a different origin (e.g. a Capacitor mobile shell loaded
# from https://localhost or capacitor://localhost).
if not IS_PROD:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    extra_origins = [o.strip() for o in os.environ.get("EXTRA_ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if extra_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=extra_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

# Add security headers to all responses
app.add_middleware(SecurityHeadersMiddleware)

# Resolve real client IP from a trusted proxy header (see helpers/real_ip.py).
# No-op unless TRUSTED_IP_HEADER is set.
# Order contract: this must be added AFTER any middleware that wants to read
# `request.state.real_ip`, because Starlette runs add_middleware in reverse
# registration order (last added wraps outermost, runs first).
app.add_middleware(RealIPMiddleware)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """Add request ID and route to context for logging."""
    # Use X-Request-ID header if provided, otherwise generate one
    request_id = request.headers.get("X-Request-ID")
    set_request_id(request_id)
    set_request_route(request.method, request.url.path)
    response = await call_next(request)
    return response


@app.exception_handler(RequestValidationError)
async def custom_form_validation_error(request: Request, exc: RequestValidationError):
    """
    Custom handler for request validation errors.
    Reformats the Pydantic validation error messages for better readability and returns a JSON response.
    """
    reformatted_message = []
    for error in exc.errors():
        loc = error["loc"]
        msg = error["msg"]
        # Remove common request types from the error location
        filtered_loc = loc[1:] if loc[0] in ("body", "query", "path") else loc
        # Dot-notation; list items have int indexes, eg "tags.0"
        field_string = ".".join(map(str, filtered_loc))
        reformatted_message.append(f"{field_string}: {msg}")

    joined = ", ".join(reformatted_message)
    return JSONResponse(
        content={
            "error": "Validation error",
            "message": joined,  # User-friendly reformatted message
            # Same text under `detail` too: the HTTPException handler below uses `detail`, and
            # useApi's apiFetch only reads that key — without this the message built above is
            # thrown away and the user gets a generic "something went wrong".
            "detail": joined,
        },
        status_code=400,
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """
    Custom handler for HTTP exceptions.
    Returns a JSON response with the error detail and status code.
    """
    return JSONResponse(
        content={
            "error": "HTTP error",
            "detail": str(exc.detail),
        },
        status_code=exc.status_code,
        # Retry-After on 429s, WWW-Authenticate on an invalid token: both read by the frontend.
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    """
    Catch-all handler for unhandled exceptions.
    Prevents stack traces from being exposed to clients while logging
    the full error details server-side for debugging.
    """
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        content={
            "error": "Internal server error",
            "detail": "An unexpected error occurred",
        },
        status_code=500,
    )


app.include_router(api_router)

extend_app(app, api_router)
