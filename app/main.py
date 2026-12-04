"""FastAPI 앱 진입점. 실행: uv run uvicorn app.main:app --reload"""

from __future__ import annotations

import logging

from fastapi import FastAPI

from app.config import get_settings
from app.errors import register_error_handlers
from app.routers import ease


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    app = FastAPI(
        title="공공언어 진단·관리 AI 기능 API",
        version="0.1.0",
        description="PLD-DS-02-13 AI 기능별 API 명세서 구현. 1차 범위: 용이성 검토 API (API 2)",
    )
    register_error_handlers(app)
    app.include_router(ease.router)

    @app.get("/health", include_in_schema=False)
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
