"""FastAPI 의존성 조립. 테스트에서는 get_llm_client / get_settings 를 override 한다."""

from __future__ import annotations

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.llm.base import LLMClient
from app.llm.openai_client import OpenAICompatibleClient
from app.services.ease_review import EaseReviewService


def get_llm_client(request: Request, settings: Settings = Depends(get_settings)) -> LLMClient:
    client: LLMClient | None = getattr(request.app.state, "llm_client", None)
    if client is None:
        client = OpenAICompatibleClient(settings)
        request.app.state.llm_client = client
    return client


def get_ease_service(
    llm: LLMClient = Depends(get_llm_client),
    settings: Settings = Depends(get_settings),
) -> EaseReviewService:
    return EaseReviewService(llm, settings)
