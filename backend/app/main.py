from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.db.session import init_db

logger = get_logger(__name__)

_RESERVED_PREFIXES = ("api", "docs", "redoc", "openapi.json")


def _mount_spa_if_configured(app: FastAPI, dist_dir_raw: str | None) -> bool:
    """Serve built React Vite static files from FastAPI when FRONTEND_DIST_DIR is set."""
    if not dist_dir_raw:
        return False
    dist_root = Path(dist_dir_raw).resolve()
    index_file = dist_root / "index.html"
    if not index_file.is_file():
        logger.warning("FRONTEND_DIST_DIR '%s' has no index.html; SPA serving disabled.", dist_root)
        return False

    assets_dir = dist_root / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        first_segment = full_path.strip("/").split("/", 1)[0]
        if first_segment in _RESERVED_PREFIXES:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

        if full_path:
            candidate = (dist_root / full_path).resolve()
            if candidate.is_relative_to(dist_root) and candidate.is_file():
                return FileResponse(candidate)

        return FileResponse(index_file)

    logger.info("Serving frontend SPA from %s", dist_root)
    return True


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema on startup."""
    settings = get_settings()
    setup_logging(debug=settings.debug)
    init_db()
    logger.info("%s v%s started (%s)", settings.app_name, settings.app_version, settings.app_env)
    yield
    logger.info("%s shutting down.", settings.app_name)


def create_app() -> FastAPI:
    """FastAPI application factory for clean production & test wiring."""
    settings = get_settings()

    app = FastAPI(
        title=f"{settings.app_name} API",
        description=(
            "Intelligent Productivity Management System Using AI, ML, and DSA. "
            "Single-app capable backend with Argon2id + JWT authentication, SQLite/SQLAlchemy 2.0, "
            "pure-Python DSA, multilingual TF-IDF classification, and extractive PDF Document Intelligence."
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    spa_enabled = _mount_spa_if_configured(app, settings.frontend_dist_dir)
    if not spa_enabled:

        @app.get("/", tags=["System"], include_in_schema=False)
        def root() -> JSONResponse:
            return JSONResponse(
                {
                    "app": settings.app_name,
                    "version": settings.app_version,
                    "docs": "/docs",
                    "health": f"{settings.api_v1_prefix}/health",
                }
            )

    return app


app = create_app()
