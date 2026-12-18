"""Application factory, metadata, routes and error handlers.

Error handling is centralised here (one place, like Express's final
error middleware):

- ``AppError``          -> its ``http_status`` (200 for tool refusals,
                           404 for unknown tools) with the assignment's
                           ``{ok: false, error: {code, message}}`` body;
- ``RequestValidationError`` -> 200 ``invalid_request`` envelope, so
                           FastAPI's ``{"detail": ...}`` never leaks;
- ``DataError``         -> 500 with a generic message (no paths, no
                           stack traces);
- any other exception   -> 500 generic; full traceback goes to logs.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .api.routes import system as system_routes
from .api.routes import tools as tools_routes
from .core.errors import AppError, DataError, ErrorCode
from .schemas.envelope import format_validation_error

logger = logging.getLogger("alcovia")

ERROR_BODY_INTERNAL = {
    "ok": False,
    "error": {
        "code": ErrorCode.INVALID_REQUEST.value,
        "message": "An unexpected error occurred. Please try again.",
    },
}


def create_app() -> FastAPI:
    application = FastAPI(
        title="Alcovia Assignment API",
        description="Backend tools for the Alcovia assistant.",
        version="0.1.0",
    )
    application.include_router(tools_routes.router)
    application.include_router(system_routes.router)

    @application.exception_handler(AppError)
    def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        if exc.http_status >= 500:
            logger.error("AppError(%s) on %s", exc.code.value, request.url.path)
        else:
            logger.warning(
                "tool refusal code=%s path=%s message=%s",
                exc.code.value,
                request.url.path,
                exc.message,
            )
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "ok": False,
                "error": {"code": exc.code.value, "message": exc.message},
            },
        )

    @application.exception_handler(RequestValidationError)
    def handle_request_validation(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=200,
            content={
                "ok": False,
                "error": {
                    "code": ErrorCode.INVALID_REQUEST.value,
                    "message": format_validation_error(exc),
                },
            },
        )

    @application.exception_handler(DataError)
    def handle_data_error(request: Request, exc: DataError) -> JSONResponse:
        logger.error("Data error on %s: %s", request.url.path, exc)
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "error": {
                    "code": ErrorCode.INVALID_REQUEST.value,
                    "message": "The service could not read its data. Please try again.",
                },
            },
        )

    @application.exception_handler(Exception)
    def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s", request.url.path)
        return JSONResponse(status_code=500, content=ERROR_BODY_INTERNAL)

    @application.get("/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
