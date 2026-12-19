"""FastAPI entry point. Route tests require FastAPI, unavailable in the offline build.

Live Tally, ONDC, GST and HTTP inference are unverified.
"""
import os
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from orderpatch.adapters.catalogue import MAX_BYTES
from orderpatch.core import InvalidOutput
from orderpatch.runtime import BackendError, OpenAIBackend
from server.service import MEDIA, Service


def create_app(backend=None, catalogue_dir=None):
    """Use an injected backend in tests. Production settings are server-side only."""
    if backend is None:
        backend = OpenAIBackend(os.getenv("ORDERPATCH_BASE_URL", OpenAIBackend.base_url),
                                os.getenv("ORDERPATCH_MODEL", OpenAIBackend.model),
                                os.getenv("ORDERPATCH_CONSTRAINED") == "1")
    root = catalogue_dir or os.getenv("ORDERPATCH_CATALOGUE_DIR") or Path(__file__).resolve().parents[1] / "examples"
    service = Service(backend, root)
    app = FastAPI(title="OrderPatch")

    @app.exception_handler(ValueError)
    async def bad_input(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(RecursionError)
    async def excessive_nesting(request, exc):
        return JSONResponse({"detail": "input nested too deeply"}, status_code=422)

    @app.exception_handler(OSError)
    async def file_error(request, exc):
        return JSONResponse({"detail": "catalogue unavailable"}, status_code=422)

    @app.exception_handler(BackendError)
    @app.exception_handler(InvalidOutput)
    async def model_error(request, exc):
        return JSONResponse({"detail": "backend failed or returned an invalid proposal"}, status_code=502)

    @app.get("/health")
    def health():
        return {"status": "ok", "backend": type(backend).__name__}

    @app.post("/v1/catalogue/import")
    async def catalogue(request: Request, format: str | None = None):
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_BYTES:
                return JSONResponse({"detail": "catalogue exceeds 5 MiB"}, status_code=413)
            data.extend(chunk)
        return await run_in_threadpool(service.import_data, bytes(data), format)

    @app.post("/v1/orders/propose")
    def orders(body: dict):
        return service.propose(body)

    @app.post("/v1/orders/export")
    def export(body: dict, format: str):
        return Response(content=service.export(body, format), media_type=MEDIA[format])

    return app


app = create_app()
