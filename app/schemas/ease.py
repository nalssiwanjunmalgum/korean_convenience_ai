"""API 2 용이성 검토 요청·응답 모델 ([표 7], [표 8])."""

from __future__ import annotations

from typing import Literal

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


OverlapType = Literal["parenthesis", "protected_span"]


class OverlappingSpan(Span):
    overlap_types: list[OverlapType] = Field(
        min_length=1,
        description="침범한 보호 종류. parenthesis=괄호, protected_span=사용자 보호 구간. 둘 다 해당하면 모두 표시",
    )


class EaseReviewResponse(BaseModel):
    text: str = Field(description="입력 text 를 그대로 반환")
    errors: list[Span] = Field(description="보호 구간·괄호 구간과 겹치지 않는 탐지 결과. 없으면 []")
    overlapping_errors: list[OverlappingSpan] = Field(
        default_factory=list,
        description="보호 구간 또는 괄호 구간을 침범한 탐지 결과. 침범해도 요청은 실패시키지 않으며, 없으면 []",
    )
