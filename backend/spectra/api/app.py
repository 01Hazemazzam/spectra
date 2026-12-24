"""Local HTTP interface. Validation, access control and display reduction only: no mathematics."""

import hmac
import logging
import os
import time
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from .. import __version__
from ..core import SpectraError, get_max_samples, set_max_samples
from ..experiments.store import ExperimentStore
from ..jobs import JobManager
from ..settings import Settings
from . import classifier, experiments, jobs, labs, settings, spectrum

log = logging.getLogger("spectra")
TAURI_ORIGINS = ["http://tauri.localhost", "https://tauri.localhost", "tauri://localhost"]


def _readable(errors: list[dict]) -> list[dict]:
    """Field path and message, without Pydantic's prefixes and echo of the input."""
    return [
        {
            "field": ".".join(str(p) for p in e["loc"] if p != "body"),
            "message": e["msg"].removeprefix("Value error, "),
        }
        for e in errors
    ]


class TokenRequired:
    """Plain ASGI, so progress streams pass through without buffering."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app, self.token = app, token.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            given = dict(scope["headers"]).get(b"x-spectra-token", b"")
            if not hmac.compare_digest(given, self.token):
                answer = JSONResponse({"error": {"message": "Wrong or missing token."}}, 401)
                return await answer(scope, receive, send)
        await self.app(scope, receive, send)


class ReportBugs:
    """An unexpected error becomes an answer that says so. Inside the CORS layer, otherwise the
    window could not read the answer and would call the engine offline."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        started = False

        async def watch(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, watch)
        except Exception as e:
            log.exception("Unexpected error in %s", scope.get("path"))
            if started or scope["type"] != "http":
                raise
            text = f"Internal error in the engine ({type(e).__name__}). Please report it."
            await JSONResponse({"error": {"message": text}}, 500)(scope, receive, send)


def create_app(
    token: str,
    data: Path,
    shutdown: Callable[[], None] = lambda: None,
    workers: int | None = None,
) -> FastAPI:
    if len(token) < 16:
        raise ValueError("The access token must have at least 16 characters.")
    app = FastAPI(title="SPECTRA engine", version=__version__, docs_url=None, redoc_url=None,
                  openapi_url=None)  # fmt: skip
    chosen = Settings.load(data)
    set_max_samples(chosen.max_samples)
    app.state.data = data
    app.state.settings = chosen
    app.state.store = ExperimentStore(data)
    app.state.jobs = JobManager(workers or chosen.workers)
    started = time.monotonic()

    app.add_middleware(ReportBugs)
    app.add_middleware(TokenRequired, token=token)
    # Added after the token check, so they run before it: a preflight request carries no token.
    app.add_middleware(
        CORSMiddleware, allow_origins=TAURI_ORIGINS, allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["x-spectra-token", "content-type"],
    )  # fmt: skip
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(SpectraError)
    async def on_engine_error(_: Request, e: SpectraError):
        return JSONResponse({"error": {"message": str(e)}}, 422)

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def on_invalid(_: Request, e: RequestValidationError | ValidationError):
        fields = _readable(e.errors())
        return JSONResponse({"error": {"message": fields[0]["message"], "fields": fields}}, 422)

    @app.exception_handler(OSError)
    async def on_disk(_: Request, e: OSError):
        text = f"The data folder cannot be used: {e.strerror or e}. Is the disk full or locked?"
        return JSONResponse({"error": {"message": text}}, 507)

    @app.exception_handler(MemoryError)
    async def on_memory(_: Request, e: MemoryError):
        message = "Not enough memory for this request. Use fewer samples or averages."
        return JSONResponse({"error": {"message": message}}, 413)

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "pid": os.getpid(),
            "uptime": time.monotonic() - started,
            "cpu_count": os.cpu_count(),
            "max_samples": get_max_samples(),
        }

    @app.post("/shutdown")
    def stop() -> dict:
        app.state.jobs.close()
        shutdown()
        return {"status": "stopping"}

    for part in (spectrum, jobs, labs, experiments, classifier, settings):
        app.include_router(part.router)
    return app
