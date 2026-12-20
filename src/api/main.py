"""FastAPI application entry point for CricIntel AI `/api/v1`."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.routers.analytics import router as analytics_router
from src.api.routers.coaching import router as coaching_router
from src.api.routers.discovery import router as discovery_router
from src.api.routers.explainer import router as explainer_router
from src.api.routers.exploitation import router as exploitation_router
from src.api.routers.health import router as health_router
from src.api.routers.live import router as live_router
from src.api.routers.matches import router as matches_router
from src.api.routers.matchup_finder import router as matchup_finder_router
from src.api.routers.players import router as players_router
from src.api.routers.practice import router as practice_router
from src.api.routers.simulations import router as simulations_router
from src.api.routers.strategy_lab import router as strategy_lab_router
from src.api.schemas import AppHTTPException, ErrorDetail, ErrorResponse

API_V1_PREFIX = "/api/v1"

ALLOWED_CORS_ORIGINS: list[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def _error_response(status_code: int, code: str, message: str, details: object = None) -> JSONResponse:
    """Build a standardized JSON error response."""
    body = ErrorResponse(error=ErrorDetail(code=code, message=message, details=details))
    return JSONResponse(status_code=status_code, content=body.model_dump())


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title="CricIntel AI API",
        version="0.4.1-universal",
        description=(
            "Universal multi-format cricket analytics and tactical intelligence API "
            "covering Men's & Women's Test, ODI, T20I, Hundred, major franchise leagues, "
            "and historical seasons (academic/personal)."
        ),
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.exception_handler(AppHTTPException)
    async def app_exception_handler(_request: Request, exc: AppHTTPException) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message, details=exc.details)

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "NOT_FOUND" if exc.status_code == 404 else f"HTTP_{exc.status_code}"
        detail_msg = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return _error_response(exc.status_code, code, detail_msg)

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "msg": str(err.get("msg", "Invalid value")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        return _error_response(
            422,
            "VALIDATION_ERROR",
            "Request validation failed.",
            details=sanitized,
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
        return _error_response(
            500,
            "INTERNAL_SERVER_ERROR",
            "An unexpected internal server error occurred.",
            details=None,
        )

    application.include_router(health_router, prefix=API_V1_PREFIX)
    application.include_router(discovery_router, prefix=API_V1_PREFIX)
    application.include_router(matches_router, prefix=API_V1_PREFIX)
    application.include_router(players_router, prefix=API_V1_PREFIX)
    application.include_router(analytics_router, prefix=API_V1_PREFIX)
    application.include_router(practice_router, prefix=API_V1_PREFIX)
    application.include_router(strategy_lab_router, prefix=API_V1_PREFIX)
    application.include_router(explainer_router, prefix=API_V1_PREFIX)
    application.include_router(coaching_router, prefix=API_V1_PREFIX)
    application.include_router(simulations_router, prefix=API_V1_PREFIX)
    application.include_router(live_router, prefix=API_V1_PREFIX)
    application.include_router(exploitation_router, prefix=API_V1_PREFIX)
    application.include_router(matchup_finder_router, prefix=API_V1_PREFIX)
    return application


app = create_app()
