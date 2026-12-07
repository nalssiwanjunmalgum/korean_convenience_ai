"""API 2 용이성 검토 요청·응답 모델 ([표 7], [표 8])."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.llm.base import ReasoningEffort
from app.schemas.common import Span


class EaseReviewRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    text: str = Field(description="검토 시점의 공문 전체 문자열. 공백·줄바꿈 유지, 괄호 구간 포함 가능")
    protected_spans: list[Span] = Field(
        default_factory=list,
        description="사람이 이미 수정을 마쳐 AI가 다시 검토하지 않아야 하는 구간. 없으면 생략 또는 []",
    )
    reasoning_effort: ReasoningEffort = Field(
        default="medium", description="추론 강도: low / medium / high. 생략하면 medium"
    )


class EaseReviewResponse(BaseModel):
    """[표 8] 원형. 보호 구간·괄호 구간을 침범한 결과는 502 로 실패시키므로(D19, 2026-12-07) 응답에 침범 배열이 없다."""

    text: str = Field(description="입력 text 를 그대로 반환")
    errors: list[Span] = Field(description="보호 구간·괄호 구간과 겹치지 않는 탐지 결과. 없으면 []")
