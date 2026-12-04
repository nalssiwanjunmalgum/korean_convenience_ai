"""명세 공통 구간 모델. 인덱스는 Unicode 코드 포인트 기준 0-base, 시작 포함·끝 제외."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Span(BaseModel):
    """start_idx / end_idx / error_text. strict 모드라 "221" 같은 문자열 숫자는 유형 오류(400)."""

    model_config = ConfigDict(strict=True)

    start_idx: int = Field(ge=0)
    end_idx: int = Field(ge=0)
    error_text: str
