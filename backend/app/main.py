from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import APP_TITLE, APP_VERSION
from app.routers.metrics import router as metrics_router
from app.routers.room import router as room_router
from app.routers.servers import router as servers_router
from app.routers.incidents import router as incidents_router
from app.routers.health import router as health_router
from app.observability import (
    RequestContextMiddleware,
    configure_logging,
    error_logger,
)


_SAFE_DETAILS = {
    "Not authenticated", "Role is not authorized", "Insufficient permissions",
    "Cognito authentication is not configured", "Authentication mode is not supported",
    "Room not initialized", "Maximum of 12 servers reached", "Server not found",
    "Resolve active server incidents before deletion", "Incident not found",
    "An active incident already exists for this target", "Database is unavailable",
}


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


def _error_response(request: Request, status_code: int, detail: str, headers=None):
    safe_headers = {
        key: value for key, value in (headers or {}).items()
        if key.lower() in {"www-authenticate", "allow", "retry-after"}
    }
    safe_headers["X-Request-ID"] = _request_id(request)
    return JSONResponse(
        status_code=status_code,
        content={"detail": detail, "request_id": _request_id(request)},
        headers=safe_headers,
    )


def create_app() -> FastAPI:
    configure_logging()
    application = FastAPI(
        title=APP_TITLE,
        version=APP_VERSION,
        description="API de gestión de una sala de servidores simulada",
    )
    application.add_middleware(RequestContextMiddleware)

    @application.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        if detail not in _SAFE_DETAILS:
            detail = {
                401: "Not authenticated", 403: "Forbidden", 404: "Not found",
                409: "Conflict", 422: "Invalid request", 503: "Service unavailable",
            }.get(exc.status_code, "Request failed")
        return _error_response(request, exc.status_code, detail, exc.headers)

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        errors = [
            {"loc": list(error.get("loc", ())), "msg": "Invalid request value", "type": error.get("type", "value_error")}
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={"detail": errors, "request_id": _request_id(request)},
            headers={"X-Request-ID": _request_id(request)},
        )

    @application.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception):
        error_logger.exception(
            "unhandled_exception",
            extra={"request_id": _request_id(request), "method": request.method,
                   "path": request.url.path, "error_type": type(exc).__name__},
        )
        return _error_response(request, 500, "Internal server error")

    application.include_router(health_router)
    application.include_router(metrics_router)
    application.include_router(incidents_router)
    application.include_router(room_router)
    application.include_router(servers_router)
    return application


app = create_app()
