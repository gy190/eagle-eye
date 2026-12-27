import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from eagle_eye.api import auth, limit_stocks, market, stocks, users
from eagle_eye.api.errors import AppError, install_error_handlers
from eagle_eye.config import Settings, get_settings
from eagle_eye.core.data.store import MarketStore
from eagle_eye.db import init_db
from eagle_eye.logging_setup import setup_logging
from eagle_eye.schemas import HealthResponse

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)
    init_db(settings)
    store = MarketStore(settings.data_dir)

    app = FastAPI(
        title="eagle-eye",
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
    )
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.store = store
    app.include_router(auth.router, prefix="/api")
    app.include_router(users.router, prefix="/api")
    app.include_router(limit_stocks.router, prefix="/api")
    app.include_router(stocks.router, prefix="/api")
    app.include_router(market.router, prefix="/api")

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    dist = Path(settings.frontend_dist)
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise AppError("NOT_FOUND", "接口不存在", 404)
        index = dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise AppError("NOT_FOUND", "页面不存在", 404)

    return app
